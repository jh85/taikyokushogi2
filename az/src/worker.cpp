#include "worker.h"

#include "players.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <limits>
#include <cstring>
#include <fstream>
#include <mutex>
#include <sstream>
#include <thread>

namespace tkaz {

// ---------------------------------------------------------------- jobs

std::string jobLine(const Job& j) {
    std::string last = "-";
    if (j.ctx.lastKnown) {
        last = squareName(j.ctx.lastFrom) + ":" + squareName(j.ctx.lastTo);
        for (size_t k = 0; k < j.ctx.lastCaptured.size(); ++k) last += (k ? "," : ":") + squareName(j.ctx.lastCaptured[k]);
    }
    std::ostringstream o;
    o << j.id << ' ' << j.archiveId << ' ' << int(j.startKind) << ' ' << int(j.senteAgent) << ' ' << j.horizon << ' ' << j.ctx.ply
      << ' ' << j.ctx.sinceIrreversible << ' ' << last << ' ' << (j.sfen.empty() ? "startpos" : j.sfen);
    return o.str();
}

std::string readJobs(const std::string& path, std::vector<Job>& out) {
    std::ifstream in(path);
    if (!in) return "cannot open " + path;
    std::string line;
    for (int number = 1; std::getline(in, line); ++number) {
        if (line.empty() || line[0] == '#') continue;
        const std::string where = path + " line " + std::to_string(number) + ": ";
        std::istringstream s(line);
        Job j;
        int kind = 0, sente = 0;
        std::string last;
        if (!(s >> j.id >> j.archiveId >> kind >> sente >> j.horizon >> j.ctx.ply >> j.ctx.sinceIrreversible >> last))
            return where + "nine fields are expected";
        if (kind < 0 || kind > 255 || sente < 0 || sente > 1 || j.ctx.ply < 0 || j.ctx.sinceIrreversible < 0) return where + "a number is out of range";
        j.startKind = uint8_t(kind);
        j.senteAgent = uint8_t(sente);
        if (last != "-") {
            std::vector<std::string> part;
            size_t at = 0;
            for (int k = 0; k < 2; ++k) {
                const size_t colon = last.find(':', at);
                part.push_back(last.substr(at, colon == std::string::npos ? colon : colon - at));
                at = colon == std::string::npos ? last.size() : colon + 1;
            }
            j.ctx.lastKnown = true;
            if (!parseSquare(part[0], j.ctx.lastFrom) || !parseSquare(part[1], j.ctx.lastTo)) return where + "bad last move";
            while (at < last.size()) {
                const size_t comma = last.find(',', at);
                Sq sq;
                if (!parseSquare(last.substr(at, comma == std::string::npos ? comma : comma - at), sq)) return where + "bad last move";
                j.ctx.lastCaptured.push_back(sq);
                at = comma == std::string::npos ? last.size() : comma + 1;
            }
            if (j.ctx.lastCaptured.size() > 36) return where + "bad last move";
        }
        std::getline(s >> std::ws, j.sfen);
        while (!j.sfen.empty() && (j.sfen.back() == '\r' || j.sfen.back() == ' ')) j.sfen.pop_back();
        if (j.sfen.empty()) return where + "nine fields are expected";
        if (j.sfen == "startpos") {
            j.sfen.clear();
        } else {
            Position pos;
            const std::string err = loadSfen(j.sfen, pos);
            if (!err.empty()) return where + err;
        }
        out.push_back(std::move(j));
    }
    return "";
}

// ---------------------------------------------------------------- stand-ins for the network

namespace {

class UniformEvaluator : public Evaluator {
public:
    std::string evaluate(uint32_t, const std::vector<const Encoded*>& batch, std::vector<float>& values, std::vector<float>& logits) override {
        size_t moves = 0;
        for (const Encoded* e : batch) moves += e->moves();
        values.assign(batch.size() * 3, 0.0f);
        logits.assign(moves, 0.0f);
        return "";
    }
};

class HashEvaluator : public Evaluator {
public:
    std::string evaluate(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<float>& values, std::vector<float>& logits) override {
        values.clear();
        logits.clear();
        for (const Encoded* e : batch) {
            uint64_t h = 1469598103934665603ULL ^ network;
            for (int s = 0; s < NSQ; ++s) h = (h ^ e->board[s]) * 1099511628211ULL;
            h = splitmix64(h ^ uint64_t(e->mover));
            auto unit = [&](uint64_t k) { return float(splitmix64(h + k) >> 40) * (1.0f / 8388608.0f) - 1.0f; };   // in [-1, 1)
            for (uint64_t k = 0; k < 3; ++k) values.push_back(unit(k));
            for (size_t i = 0; i < e->moves(); ++i) logits.push_back(2.0f * unit(3 + i));
        }
        return "";
    }
    std::string evaluateNear(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<float>& values, std::vector<float>& logits,
                             std::vector<float>& near) override {
        near.clear();
        for (const Encoded* e : batch) {
            uint64_t h = 1469598103934665603ULL ^ network;
            for (int s = 0; s < NSQ; ++s) h = (h ^ e->board[s]) * 1099511628211ULL;
            h = splitmix64(h ^ uint64_t(e->mover) ^ 0x6E656172ULL);
            for (uint64_t k = 0; k < 2; ++k) near.push_back(float(splitmix64(h + k) >> 40) * (1.0f / 16777216.0f));     // in [0, 1)
        }
        return evaluate(network, batch, values, logits);
    }
};

}  // namespace

EvaluatorFactory standInEvaluator(const std::string& name) {
    return [name](std::string& error) -> std::unique_ptr<Evaluator> {
        if (name == "uniform") return std::make_unique<UniformEvaluator>();
        if (name == "hash") return std::make_unique<HashEvaluator>();
        error = "unknown stand-in " + name;
        return nullptr;
    };
}

// ---------------------------------------------------------------- the run

namespace {

const char* const kPlayerNames[] = {"", "baseline", "random", "avoid", "nomate"};

struct Slot {
    std::unique_ptr<Game> game;
    std::unique_ptr<Search> search;
    std::unique_ptr<Player> engine[2];
    Context ctx;
    Rng rng{1};
    GameRecorder rec;
    const Job* job = nullptr;
    size_t jobIndex = 0;
    uint32_t plies = 0, network = 0;
    bool near = false;           // its search wants the nearness of a win with the answers (a test)
    bool waiting = false;        // its search has positions out
    bool last = false;           // that search is of the last position of a truncated episode
    bool full = false;
    bool opening = false;        // the episode starts from the initial position
    bool special = false;        // the search is one of the opening's (WorkerOptions::openGumbel, openPriorPlies)
    GameSummary sum;
};

struct Shared {
    Shared(const WorkerOptions& o, const PieceValues& v, const std::vector<Job>& j, std::vector<GameSummary>& s)
        : opt(o), values(v), jobs(j), summaries(s) {}
    const WorkerOptions& opt;
    const PieceValues& values;
    const std::vector<Job>& jobs;
    std::vector<GameSummary>& summaries;
    std::atomic<size_t> next{0};
    std::atomic<bool> failed{false};
    std::mutex mutex;
    std::string error;
    WorkerTotals totals;
    std::FILE* trace = nullptr;
    void fail(const std::string& what) {
        std::lock_guard<std::mutex> lock(mutex);
        if (error.empty()) error = what;
        failed = true;
    }
};

class Thread {
public:
    Thread(Shared& sh, int index) : sh_(sh), opt_(sh.opt), index_(index), encoder_(sh.values) {}

    void run(const EvaluatorFactory& make) {
        std::string error;
        bool needsNetwork = false;
        for (const AgentSpec& a : opt_.agent) needsNetwork |= a.kind == AgentKind::Search;
        if (needsNetwork) {
            evaluator_ = make(error);
            if (!evaluator_) return sh_.fail(error.empty() ? "no evaluator" : error);
        }
        if (!opt_.recordPrefix.empty()) {
            const std::string path = opt_.recordPrefix + "-" + std::to_string(index_) + ".tkg";
            file_ = std::fopen(path.c_str(), "wb");
            if (!file_ || !writeGameFileHeader(file_)) return sh_.fail("cannot write " + path);
        }
        slots_.resize(size_t(std::max(1, opt_.slots)));
        loop();
        if (file_ && std::fclose(file_) != 0) sh_.fail("cannot write the records");
        file_ = nullptr;
        std::lock_guard<std::mutex> lock(sh_.mutex);
        sh_.totals.frames += frames_;
    }

private:
    void loop() {
        std::vector<const Encoded*> batch;
        std::vector<std::pair<Slot*, int>> refs;
        std::vector<uint32_t> networks;
        std::vector<float> values, logits, near;
        while (!sh_.failed) {
            for (Slot& s : slots_)
                while (!s.job && take(s)) drive(s);
            networks.clear();
            for (Slot& s : slots_)
                if (s.waiting && std::find(networks.begin(), networks.end(), s.network) == networks.end()) networks.push_back(s.network);
            if (networks.empty()) return;        // every slot is idle and there is no job left
            for (uint32_t net : networks) {
                batch.clear();
                refs.clear();
                bool wantNear = false;
                for (Slot& s : slots_) {
                    if (!s.waiting || s.network != net) continue;
                    wantNear |= s.near;
                    for (const EvalRequest& r : s.search->pending()) {
                        batch.push_back(r.enc);
                        refs.emplace_back(&s, r.node);
                    }
                }
                const std::string err = wantNear ? evaluator_->evaluateNear(net, batch, values, logits, near) : evaluator_->evaluate(net, batch, values, logits);
                if (!err.empty()) return sh_.fail(err);
                ++frames_;
                size_t at = 0;
                for (size_t i = 0; i < batch.size(); ++i) {
                    refs[i].first->search->supply(refs[i].second, values.data() + 3 * i, logits.data() + at, wantNear ? near.data() + 2 * i : nullptr);
                    at += batch[i]->moves();
                }
            }
            for (Slot& s : slots_) {
                if (!s.waiting) continue;
                s.search->advance();
                if (!s.search->done()) continue;
                s.waiting = false;
                if (apply(s)) drive(s);
            }
        }
    }

    // Gives the slot the next job. False if there is none.
    bool take(Slot& s) {
        const size_t j = sh_.next.fetch_add(1);
        if (j >= sh_.jobs.size()) return false;
        const Job& job = sh_.jobs[j];
        Position pos;
        const std::string sfen = job.sfen.empty() ? std::string(kStartSfen) : job.sfen;
        const std::string err = loadSfen(sfen, pos);
        if (!err.empty()) {
            sh_.fail("job " + std::to_string(job.id) + ": " + err);
            return false;
        }
        s.job = &job;
        s.jobIndex = j;
        s.game = std::make_unique<Game>(pos);
        s.ctx = job.ctx;
        s.ctx.occurrences = 1;
        s.rng = Rng(splitmix64(opt_.seed * 0x9E3779B97F4A7C15ULL + job.id));
        s.plies = 0;
        s.waiting = s.last = false;
        s.sum = GameSummary();
        s.sum.job = job.id;
        s.sum.senteAgent = job.senteAgent;
        for (int a = 0; a < 2; ++a) {
            const AgentKind kind = opt_.agent[a].kind;
            if (kind == AgentKind::Search) {
                if (!s.search) s.search = std::make_unique<Search>(sh_.values, encoder_);
            } else if (!s.engine[a]) {
                s.engine[a] = makePlayer(kPlayerNames[int(kind)], &sh_.values);
            }
        }
        GameStart g;
        g.seed = opt_.seed;
        g.job = job.id;
        g.archiveId = job.archiveId;
        g.startKind = job.startKind;
        g.senteAgent = job.senteAgent;
        const bool nearBonus = opt_.agent[0].params.nearSlope > 0 || opt_.agent[1].params.nearSlope > 0;
        const int repetition = std::max(opt_.agent[0].params.repetition, opt_.agent[1].params.repetition);
        g.flags = uint8_t((opt_.endAtBareRoyals ? kGameBareRoyalsEnd : 0) | (opt_.recordFastDetail ? kGameFastDetail : 0) |
                          (opt_.finalSearch ? kGameFinalSearch : 0) | (nearBonus ? kGameNearBonus | kGameNearDetail : 0) |
                          (repetition >= 1 ? kGameRepetitionClaim : 0) | (repetition >= 2 ? kGameRepetitionSeen : 0));
        const bool cost = opt_.agent[0].params.repetitionCost > 0 || opt_.agent[1].params.repetitionCost > 0;
        s.opening = job.sfen.empty() && s.ctx.ply == 0;
        g.flags2 = uint8_t((s.opening && opt_.openGumbelPlies > 0 ? kGame2OpenNoise : 0) | (s.opening && opt_.openPriorPlies > 0 ? kGame2OpenPrior : 0) |
                           (cost ? kGame2RepetitionCost : 0));
        g.horizon = job.horizon;
        g.moveLimit = uint32_t(opt_.moveLimit);
        g.ctx = s.ctx;
        g.sfen = sfen;
        g.agent[0] = opt_.agent[0];
        g.agent[1] = opt_.agent[1];
        s.rec.begin(g);
        return true;
    }

    // Plays the game on until a search has positions out, or to its end.
    void drive(Slot& s) {
        while (true) {
            Game& game = *s.game;
            const Side stm = game.pos.stm;
            // The rules first; that the mover has no legal move is found by the move generation below.
            const Status st = game.status(1);
            if (st.over) return finish(s, EpisodeEnd(int(st.reason)), st.winner);
            if (s.ctx.ply >= opt_.moveLimit) return finish(s, EpisodeEnd::MoveLimit, -1);
            if (opt_.endAtBareRoyals) {
                int value = 0;       // for the side to move: 0 draw, +n it wins, -n it loses
                if (opt_.bareRoyalTable->probe(game.pos, value))
                    return finish(s, EpisodeEnd::BareRoyals, value > 0 ? int(stm) : value < 0 ? int(other(stm)) : -1);
            }
            const int who = stm == SENTE ? s.job->senteAgent : 1 - s.job->senteAgent;
            const AgentSpec& a = opt_.agent[who];
            const bool last = s.job->horizon && s.plies >= s.job->horizon;
            if (last && !(opt_.finalSearch && a.kind == AgentKind::Search)) return finish(s, EpisodeEnd::Truncated, -1);
            if (a.kind != AgentKind::Search) {
                generateLegal(game.pos, legal_);
                if (legal_.size() == 0) return finish(s, EpisodeEnd::NoLegalMove, int(other(stm)));
                const int i = s.engine[who]->choose(game, legal_, s.rng);
                const Move m = legal_[size_t(i)];
                const Sq* caps = legal_.capsOf(m);
                s.rec.addEngine(m, caps, i, int(legal_.size()));
                game.play(m, caps);
                advanceContext(s.ctx, m, caps);
                ++s.plies;
                continue;
            }
            s.full = last || a.fullProb >= 1 || double(s.rng.next() >> 11) * (1.0 / 9007199254740992.0) < double(a.fullProb);
            SearchParams p = a.params;
            if (!s.full) {
                p.m = a.fastM;
                p.n = a.fastN;
            }
            s.special = false;
            if (s.opening && !last && s.ctx.ply < opt_.openPriorPlies) {
                s.special = true;
                s.full = false;
                p.n = 0;
                p.gumbelScale = 1;
            } else if (s.opening && !last && s.ctx.ply < opt_.openGumbelPlies) {
                s.special = true;
                p.gumbelScale = opt_.openGumbel;
            }
            s.last = last;
            s.network = a.network;
            s.near = p.nearSlope > 0;
            s.search->start(game, s.ctx, p, s.rng);
            if (!s.search->done()) {
                s.waiting = true;
                return;
            }
            if (!apply(s)) return;
        }
    }

    // What a finished search decided. False if the game ended with it.
    bool apply(Slot& s) {
        const SearchResult& r = s.search->result();
        ++s.sum.searches;
        s.sum.full += s.full;
        ++s.sum.byKind[int(r.kind)];
        s.sum.rootTested += uint32_t(r.rootTested);
        s.sum.rootFired += uint32_t(r.rootFired);
        s.sum.evaluations += uint64_t(r.evaluations);
        const bool detail = s.full || opt_.recordFastDetail;
        if (sh_.trace && !r.traceMoves.empty()) writeTrace(s, r);
        if (r.kind == RootKind::NoMove) {
            finish(s, EpisodeEnd::NoLegalMove, int(other(s.game->pos.stm)));
            return false;
        }
        if (s.last) {
            s.rec.addFinal(r, s.full, detail);
            finish(s, EpisodeEnd::Truncated, -1);
            return false;
        }
        const MoveList& legal = s.search->rootLegal();
        const Move m = legal[size_t(r.engineMove)];
        const Sq* caps = legal.capsOf(m);
        const bool couldRepeat = opt_.markRepetition && s.search->rootCanRepeat();
        s.rec.addSearch(m, caps, r, s.full, detail);
        if (couldRepeat) s.rec.markCouldRepeat();
        if (s.special) s.rec.markOpening();
        s.game->play(m, caps);
        advanceContext(s.ctx, m, caps);
        ++s.plies;
        return true;
    }

    // The lines of a search with a trace: job, ply of the episode, legal moves, the network's value of the
    // root, then of the sampled move its place in the sorted list, its rank by the prior, its prior, its
    // noise, what it captures, and its value after kTraceVisits visits.
    void writeTrace(const Slot& s, const SearchResult& r) {
        std::vector<float> prior(r.logits.size());
        float mx = -std::numeric_limits<float>::infinity(), sum = 0;
        for (float l : r.logits) mx = std::max(mx, l);
        for (size_t i = 0; i < prior.size(); ++i) sum += prior[i] = std::isinf(r.logits[i]) ? 0.0f : std::exp(r.logits[i] - mx);
        const MoveList& legal = s.search->rootLegal();
        const Encoded& enc = s.search->rootEncoded();
        std::string text;
        char buf[128];
        for (size_t a = 0; a < r.traceMoves.size(); ++a) {
            const uint16_t move = r.traceMoves[a];
            int rank = 0;
            for (float p : prior) rank += p > prior[move];
            float gumbel = 0;
            for (const RootMove& c : r.moves)
                if (c.move == move) gumbel = c.gumbel;
            std::snprintf(buf, sizeof(buf), "%u,%u,%d,%.4f,%u,%d,%.6g,%.3f,%d", s.job->id, s.plies, r.legalMoves, double(r.raw.scalar()), unsigned(move), rank,
                          double(prior[move] / sum), double(gumbel), int(legal[enc.order[move]].ncap));
            text += buf;
            for (int k = 0; k < kTraceSteps; ++k) {
                std::snprintf(buf, sizeof(buf), ",%.5f", double(r.trace[a * size_t(kTraceSteps) + size_t(k)]));
                text += buf;
            }
            text += "\n";
        }
        std::lock_guard<std::mutex> lock(sh_.mutex);
        if (std::fputs(text.c_str(), sh_.trace) < 0) {
            if (sh_.error.empty()) sh_.error = "cannot write the trace";
            sh_.failed = true;
        }
    }

    void finish(Slot& s, EpisodeEnd end, int winner) {
        s.rec.end(end, winner, toSfen(s.game->pos, s.ctx.ply + 1));
        if (file_) {
            const std::vector<uint8_t>& b = s.rec.bytes();
            if (std::fwrite(b.data(), 1, b.size(), file_) != b.size() || std::fflush(file_) != 0) sh_.fail("cannot write the records");
        }
        s.sum.end = end;
        s.sum.winner = winner;
        s.sum.plies = s.plies;
        sh_.summaries[s.jobIndex] = s.sum;
        {
            std::lock_guard<std::mutex> lock(sh_.mutex);
            WorkerTotals& t = sh_.totals;
            ++t.games;
            t.plies += s.plies;
            t.searches += s.sum.searches;
            t.evaluations += s.sum.evaluations;
            t.rootTested += s.sum.rootTested;
            t.rootFired += s.sum.rootFired;
        }
        s.job = nullptr;
        s.waiting = false;
    }

    Shared& sh_;
    const WorkerOptions& opt_;
    int index_;
    Encoder encoder_;
    std::unique_ptr<Evaluator> evaluator_;
    std::vector<Slot> slots_;
    MoveList legal_;
    std::FILE* file_ = nullptr;
    uint64_t frames_ = 0;
};

}  // namespace

std::string runWorker(const WorkerOptions& opt, const PieceValues& values, const std::vector<Job>& jobs,
                      const EvaluatorFactory& makeEvaluator, std::vector<GameSummary>& summaries, WorkerTotals* totals) {
    static_assert(int(EndReason::MoveLimit) == int(EpisodeEnd::MoveLimit) && int(EndReason::RoyalsCaptured) == int(EpisodeEnd::RoyalsCaptured),
                  "EpisodeEnd starts with the engine's EndReason");
    for (const AgentSpec& a : opt.agent)
        if (a.kind == AgentKind::Search && (a.params.m < 1 || a.params.n < 0 || a.fastM < 1 || a.fastN < 0 || a.params.m > 65535 ||
                                            a.params.n > 65535 || a.params.evenVisits < 0 || a.params.evenVisits > 65535 ||
                                            a.params.nearSlope < 0 || a.params.nearCap < 0 || a.params.repetition < 0 || a.params.repetitionCost < 0 || a.params.repetitionCost > 1 ||
                                            a.params.repetition > 2))
            return "search settings out of range";
    if (opt.endAtBareRoyals && !(opt.bareRoyalTable && opt.bareRoyalTable->loaded())) return "the stop at bare royals needs the bare-royal table";
    summaries.assign(jobs.size(), GameSummary());
    Shared sh(opt, values, jobs, summaries);
    if (!opt.tracePath.empty()) {
        sh.trace = std::fopen(opt.tracePath.c_str(), "w");
        if (!sh.trace) return "cannot write " + opt.tracePath;
        std::string head = "job,ply,legal,raw,move,rank,prior,gumbel,captures";
        for (int v : kTraceVisits) head += ",q" + std::to_string(v);
        std::fprintf(sh.trace, "%s\n", head.c_str());
    }
    const auto t0 = std::chrono::steady_clock::now();
    const int threads = std::max(1, std::min<int>(opt.threads, int(jobs.size())));
    std::vector<std::unique_ptr<Thread>> workers;
    std::vector<std::thread> pool;
    for (int t = 0; t < threads; ++t) workers.push_back(std::make_unique<Thread>(sh, t));
    for (int t = 0; t < threads; ++t) pool.emplace_back([&, t]() { workers[size_t(t)]->run(makeEvaluator); });
    for (std::thread& th : pool) th.join();
    sh.totals.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (sh.trace && std::fclose(sh.trace) != 0 && sh.error.empty()) sh.error = "cannot write the trace";
    if (totals) *totals = sh.totals;
    return sh.error;
}

}  // namespace tkaz
