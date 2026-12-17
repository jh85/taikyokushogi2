// Tests of the game records, their replay and the worker, with stand-ins for the network.
// Run from the repository root.
#include "audit.h"
#include "worker.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <limits>
#include <map>
#include <string>
#include <thread>
#include <vector>

using namespace tkaz;

static int g_checks = 0, g_failures = 0;
#define CHECK(cond)                                                                              \
    do {                                                                                         \
        ++g_checks;                                                                              \
        if (!(cond) && ++g_failures <= 30) std::printf("FAILED %s:%d: %s\n", __FILE__, __LINE__, #cond); \
    } while (0)

static std::string g_dir;

static std::string sfenOf(Side stm, const std::vector<std::pair<const char*, const char*>>& pieces, int moveNumber = 1) {
    Position pos;
    for (const auto& [sq, tok] : pieces) {
        Sq s;
        const bool ok = parseSquare(sq, s);
        const Piece p = pieceFromToken(tok);
        if (!ok || !p || pos.board[s]) {
            std::printf("bad placement %s %s\n", sq, tok);
            std::exit(2);
        }
        pos.put(s, p);
    }
    pos.stm = stm;
    pos.hash = pos.computeHash();
    return toSfen(pos, moveNumber);
}

static std::map<uint32_t, GameData> readAll(const std::string& prefix, int threads) {
    std::map<uint32_t, GameData> out;
    for (int t = 0; t < threads; ++t) {
        const std::string path = prefix + "-" + std::to_string(t) + ".tkg";
        std::FILE* f = std::fopen(path.c_str(), "rb");
        CHECK(f != nullptr);
        if (!f) continue;
        CHECK(readGameFileHeader(f).empty());
        GameData g;
        std::string error;
        int r;
        while ((r = readGame(f, g, error)) == 1) {
            CHECK(!out.count(g.h.job));
            out[g.h.job] = g;
        }
        CHECK(r == 0);
        if (r < 0) std::printf("%s: %s\n", path.c_str(), error.c_str());
        std::fclose(f);
    }
    return out;
}

static bool sameGame(const GameData& a, const GameData& b) {
    return std::memcmp(&a.h, &b.h, sizeof(a.h)) == 0 && a.startSfen == b.startSfen && a.finalSfen == b.finalSfen &&
           a.plies.size() == b.plies.size() && std::memcmp(a.plies.data(), b.plies.data(), a.plies.size() * sizeof(PlyRecord)) == 0 &&
           a.pool == b.pool;
}

struct Collect : ReplaySink {
    std::vector<Position> pos;
    std::vector<Context> ctx;
    std::vector<ReplayLabels> labels;
    void position(size_t index, const Position& p, const Context& c, const ReplayLabels& l) override {
        if (pos.size() <= index) {
            pos.resize(index + 1);
            ctx.resize(index + 1);
            labels.resize(index + 1);
        }
        pos[index] = p;
        ctx[index] = c;
        labels[index] = l;
    }
};

static std::vector<uint32_t> allPlies(const GameData& g) {
    std::vector<uint32_t> p;
    for (uint32_t t = 0; t < g.plies.size(); ++t) p.push_back(t);
    return p;
}

static void testHalf() {
    CHECK(toHalf(0.0f) == 0 && toHalf(1.0f) == 0x3C00 && toHalf(-2.0f) == 0xC000 && toHalf(0.5f) == 0x3800);
    CHECK(toHalf(65504.0f) == 0x7BFF && toHalf(1e6f) == 0x7C00 && toHalf(-1e6f) == 0xFC00);
    CHECK(toHalf(std::numeric_limits<float>::infinity()) == 0x7C00 && toHalf(-std::numeric_limits<float>::infinity()) == 0xFC00);
    CHECK(toHalf(0.1f) == 0x2E66 && toHalf(1.0f / 3) == 0x3555);
    CHECK(toHalf(5.9604645e-8f) == 0x0001 && toHalf(1e-9f) == 0 && toHalf(6.1035156e-5f) == 0x0400);
    CHECK(std::isnan(fromHalf(toHalf(std::nanf("")))));
    // every half comes back as itself
    int bad = 0;
    for (uint32_t h = 0; h < 65536; ++h) {
        const float x = fromHalf(uint16_t(h));
        if (std::isnan(x)) continue;
        bad += toHalf(x) != h;
    }
    CHECK(bad == 0);
    // rounding to nearest: the error is at most half a step
    Rng rng(3);
    for (int k = 0; k < 20000; ++k) {
        const float x = (float(rng.below(2000001)) - 1000000.0f) / 37000.0f;
        const uint16_t h = toHalf(x);
        const float back = fromHalf(h), up = fromHalf(uint16_t(h + 1)), down = fromHalf(uint16_t(h - 1));
        CHECK(std::fabs(back - x) <= std::fabs(up - x) + 1e-12f && std::fabs(back - x) <= std::fabs(down - x) + 1e-12f);
    }
}

static void testJobs() {
    Job a;
    a.id = 7;
    a.archiveId = 99;
    a.startKind = 2;
    a.senteAgent = 1;
    a.horizon = 256;
    a.ctx.ply = 1234;
    a.ctx.sinceIrreversible = 17;
    a.ctx.lastKnown = true;
    parseSquare("19jj", a.ctx.lastFrom);
    parseSquare("3b", a.ctx.lastTo);
    Sq sq;
    parseSquare("3b", sq);
    a.ctx.lastCaptured.push_back(sq);
    parseSquare("4c", sq);
    a.ctx.lastCaptured.push_back(sq);
    a.sfen = sfenOf(GOTE, {{"19jj", "KI"}, {"19a", "ki"}, {"19e", "RO"}}, 1235);
    Job b;
    b.id = 8;
    const std::string path = g_dir + "/jobs.txt";
    {
        std::ofstream out(path);
        out << "# a comment\n" << jobLine(a) << "\n\n" << jobLine(b) << "\n";
    }
    std::vector<Job> back;
    CHECK(readJobs(path, back).empty() && back.size() == 2);
    if (back.size() != 2) return;
    CHECK(jobLine(back[0]) == jobLine(a) && jobLine(back[1]) == jobLine(b));
    CHECK(back[0].ctx.lastCaptured.size() == 2 && back[0].ctx.lastCaptured[1] == sq && back[0].sfen == a.sfen && back[1].sfen.empty());
    {
        std::ofstream out(path);
        out << "1 2 3 0 5 6 7 - not an sfen\n";
    }
    back.clear();
    CHECK(!readJobs(path, back).empty());
}

// The same jobs give the same games however the threads and slots are arranged, and every game
// replays, with all checks, to its final position.
static void testDeterminism(const PieceValues& v) {
    std::vector<Job> jobs;
    for (uint32_t k = 0; k < 10; ++k) {
        Job j;
        j.id = 100 + k;
        j.horizon = 12 + k;
        j.senteAgent = uint8_t(k & 1);
        jobs.push_back(j);
    }
    WorkerOptions w;
    for (AgentSpec& a : w.agent) {
        a.params.n = 16;
        a.params.m = 8;
        a.fullProb = 0.5f;
    }
    w.agent[1].network = 3;
    w.seed = 11;
    std::vector<GameSummary> s1, s2, s3;
    WorkerTotals t1, t2;
    w.threads = 1;
    w.slots = 1;
    w.recordPrefix = g_dir + "/det1";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), s1, &t1).empty());
    w.threads = 3;
    w.slots = 4;
    w.recordPrefix = g_dir + "/det2";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), s2, &t2).empty());
    const auto g1 = readAll(g_dir + "/det1", 1), g2 = readAll(g_dir + "/det2", 3);
    CHECK(g1.size() == 10 && g2.size() == 10);
    CHECK(t1.games == 10 && t1.plies == t2.plies && t1.evaluations == t2.evaluations && t1.frames > t2.frames);
    long fullPlies = 0, fastPlies = 0;
    for (const auto& [id, g] : g1) {
        const auto it = g2.find(id);
        CHECK(it != g2.end() && sameGame(g, it->second));
        CHECK(g.h.end == uint8_t(EpisodeEnd::Truncated) && g.h.horizon == 12 + (id - 100) && g.plies.size() == g.h.horizon + 1);
        CHECK(g.h.agent[1].network == 3 && g.h.agent[0].n == 16 && g.h.senteAgent == ((id - 100) & 1) && g.h.seed == 11);
        CHECK((g.plies.back().flags & kPlyNoMove) && (g.plies.back().flags & kPlyFull));
        Collect sink;
        ReplayOptions ro;
        ro.verify = true;
        const std::string err = replayGame(g, allPlies(g), ro, sink);
        CHECK(err.empty());
        if (!err.empty()) std::printf("replay: %s\n", err.c_str());
        CHECK(sink.pos.size() == g.plies.size());
        std::vector<float> logits, pi;
        std::vector<RootMove> moves;
        for (size_t t = 0; t < sink.pos.size(); ++t) {
            const PlyRecord& p = g.plies[t];
            CHECK(sink.ctx[t].ply == int(t) && sink.labels[t].pliesToEnd == g.h.horizon - t && sink.labels[t].result == 0);
            CHECK(sink.ctx[t].lastKnown == (t > 0));
            CHECK(p.kind == uint8_t(RootKind::Searched));
            ((p.flags & kPlyFull) ? fullPlies : fastPlies) += 1;
            CHECK(bool(p.flags & kPlyDetail) == bool(p.flags & kPlyFull));
            if (!g.detail(t, logits, moves)) continue;
            // What the trainer does: the improved policy and the value of the position from the record.
            int visits = 0;
            for (const RootMove& m : moves) visits += m.visits;
            CHECK(logits.size() == p.legal && moves.size() == 8 && visits == 16);
            Wdl mix;
            const Wdl raw{fromHalf(p.raw[0]), fromHalf(p.raw[1]), fromHalf(p.raw[2])};
            Search::improvedPolicy(logits, raw, moves, 50, 1, pi, &mix);
            CHECK(std::fabs(mix.w - fromHalf(p.mix[0])) < 2e-3f && std::fabs(mix.l - fromHalf(p.mix[2])) < 2e-3f);
            double sum = 0;
            for (float x : pi) sum += x;
            CHECK(std::fabs(sum - 1) < 1e-4);
            if (!(p.flags & kPlyNoMove)) CHECK(pi[p.sorted] > 0);
        }
    }
    CHECK(fullPlies > 40 && fastPlies > 40);
    // another seed: other games
    w.seed = 12;
    w.recordPrefix = g_dir + "/det3";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), s3).empty());
    const auto g3 = readAll(g_dir + "/det3", 3);
    int same = 0;
    for (const auto& [id, g] : g1) same += g3.count(id) && g.finalSfen == g3.at(id).finalSfen;
    CHECK(same < 3);
}

// The bonus for the nearer win: the records keep the nearness of the root moves that were looked at.
static void testNearRecords(const PieceValues& v) {
    std::vector<Job> jobs;
    for (uint32_t k = 0; k < 4; ++k) {
        Job j;
        j.id = 300 + k;
        j.horizon = 10;
        jobs.push_back(j);
    }
    WorkerOptions w;
    for (AgentSpec& a : w.agent) {
        a.params.n = 16;
        a.params.m = 8;
        a.fullProb = 0.5f;
    }
    w.seed = 11;
    w.threads = 2;
    w.slots = 2;
    std::vector<GameSummary> s;
    w.recordPrefix = g_dir + "/near0";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), s).empty());
    for (AgentSpec& a : w.agent) {
        a.params.nearSlope = 0.1f;
        a.params.nearCap = 0.03f;
        a.params.nearThreshold = -2;         // every root counts as ahead: the bonus always acts
    }
    w.recordPrefix = g_dir + "/near1";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), s).empty());
    const auto g0 = readAll(g_dir + "/near0", 2), g1 = readAll(g_dir + "/near1", 2);
    CHECK(g0.size() == 4 && g1.size() == 4);
    long details = 0, bonuses = 0;
    for (const auto& [id, g] : g0) {
        CHECK(!(g.h.flags & (kGameNearBonus | kGameNearDetail)));
        std::vector<float> logits;
        std::vector<RootMove> moves;
        for (size_t t = 0; t < g.plies.size(); ++t)
            if (g.detail(t, logits, moves))
                for (const RootMove& m : moves) CHECK(!m.hasNear && m.near == 0 && m.bonus == 0);
    }
    for (const auto& [id, g] : g1) {
        CHECK((g.h.flags & kGameNearBonus) && (g.h.flags & kGameNearDetail));
        Collect sink;
        ReplayOptions ro;
        ro.verify = true;
        CHECK(replayGame(g, allPlies(g), ro, sink).empty());
        std::vector<float> logits, pi;
        std::vector<RootMove> moves;
        for (size_t t = 0; t < g.plies.size(); ++t) {
            if (!g.detail(t, logits, moves)) continue;
            ++details;
            std::vector<float> nears;
            for (const RootMove& m : moves) {
                CHECK(m.visits > 0 && m.hasNear && m.near >= 0 && m.near < 1);
                nears.push_back(m.near);
            }
            std::sort(nears.begin(), nears.end());
            const float median = nears.size() % 2 ? nears[nears.size() / 2] : 0.5f * (nears[nears.size() / 2 - 1] + nears[nears.size() / 2]);
            for (const RootMove& m : moves) {
                const float rule = std::clamp(0.1f * (m.near - median), -0.03f, 0.03f);
                CHECK(std::fabs(m.bonus - rule) < 1e-3f);
                bonuses += m.bonus != 0;
            }
            // the values of the record are without the bonus: the trainer's value of the position is the record's
            Wdl mix;
            const PlyRecord& p = g.plies[t];
            const Wdl raw{fromHalf(p.raw[0]), fromHalf(p.raw[1]), fromHalf(p.raw[2])};
            Search::improvedPolicy(logits, raw, moves, 50, 1, pi, &mix);
            CHECK(std::fabs(mix.w - fromHalf(p.mix[0])) < 2e-3f && std::fabs(mix.l - fromHalf(p.mix[2])) < 2e-3f);
        }
    }
    CHECK(details > 10 && bonuses > 5 * details);
}

// Games that end by the rules, and the labels of their positions.
static void testEndings(const PieceValues& v) {
    std::vector<Job> jobs;
    Job j;
    // 0: Sente takes the last royal at once.
    j.id = 0;
    j.sfen = sfenOf(SENTE, {{"19jj", "KI"}, {"19a", "ki"}, {"19e", "RO"}, {"5e", "pa"}});
    jobs.push_back(j);
    // 1 to 6: two royals each and a rook each; the search (it knows nothing but the exact part)
    // against the uniform random player, which leaves its royals to be taken.
    for (uint32_t k = 1; k <= 6; ++k) {
        j.id = k;
        j.senteAgent = uint8_t(k & 1);
        j.sfen = sfenOf(k & 1 ? GOTE : SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"19a", "ki"}, {"30a", "cp"}, {"30e", "RO"}, {"7ff", "ro"}});
        jobs.push_back(j);
    }
    // 7: the limit of the whole game is two plies away.
    j.id = 7;
    j.senteAgent = 0;
    j.sfen.clear();
    j.ctx.ply = 9998;
    jobs.push_back(j);
    WorkerOptions w;
    w.threads = 2;
    w.slots = 3;
    w.agent[0].params.n = 16;
    CHECK(parseAgent("nomate", w.agent[1]));
    w.recordPrefix = g_dir + "/end";
    std::vector<GameSummary> sum;
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    const auto games = readAll(g_dir + "/end", 2);
    CHECK(games.size() == 8);
    if (games.size() != 8) return;
    {
        const GameData& g = games.at(0);
        CHECK(g.plies.size() == 1 && g.h.end == uint8_t(EpisodeEnd::RoyalsCaptured) && g.h.winner == 0);
        CHECK(g.plies[0].kind == uint8_t(RootKind::Win1) && fromHalf(g.plies[0].raw[0]) == 1 && g.plies[0].ncap == 1);
        CHECK(sum[0].end == EpisodeEnd::RoyalsCaptured && sum[0].winner == 0 && sum[0].plies == 1 && sum[0].byKind[1] == 1);
        Collect sink;
        ReplayOptions ro;
        ro.verify = true;
        CHECK(replayGame(g, {0, 1}, ro, sink).empty() && sink.labels.size() == 2);
        const ReplayLabels& l = sink.labels[0];
        CHECK(l.result == 1 && l.pliesToEnd == 1 && l.end == uint8_t(EpisodeEnd::RoyalsCaptured));
        CHECK(l.oppLosesRoyal[0] == 1 && l.oppLosesRoyal[1] == 1 && l.moverLosesRoyal[0] == 0 && l.moverLosesRoyal[1] == 0);
        Sq king, rook, own, pawn, empty;
        parseSquare("19a", king);
        parseSquare("19e", rook);
        parseSquare("19jj", own);
        parseSquare("5e", pawn);
        parseSquare("1a", empty);
        CHECK(l.fate[king] == 2 && l.fate[rook] == 1 && l.fate[own] == 1 && l.fate[pawn] == 1 && l.fate[empty] == 0);
        // the last position: Gote to move has lost; the rook stands where the king was
        CHECK(sink.labels[1].result == -1 && sink.labels[1].pliesToEnd == 0 && sink.labels[1].fate[king] == 1 && sink.labels[1].fate[rook] == 0);
        CHECK(sink.pos[1].royals[GOTE] == 0 && sink.ctx[1].lastKnown && sink.ctx[1].lastFrom == rook && sink.ctx[1].lastTo == king &&
              sink.ctx[1].lastCaptured.size() == 1 && sink.ctx[1].sinceIrreversible == 0);
    }
    int decided = 0;
    for (uint32_t k = 1; k <= 6; ++k) {
        const GameData& g = games.at(k);
        Collect sink;
        ReplayOptions ro;
        ro.verify = true;
        std::vector<uint32_t> plies = allPlies(g);
        plies.push_back(uint32_t(g.plies.size()));
        const std::string err = replayGame(g, plies, ro, sink);
        CHECK(err.empty());
        if (!err.empty()) {
            std::printf("replay of game %u: %s\n", k, err.c_str());
            continue;
        }
        CHECK(g.h.end >= 1 && g.h.end <= 6 && sum[k].plies == g.plies.size());
        if (std::getenv("TKAZ_SHOW")) std::printf("game %u: %s after %zu plies, winner %d\n", k, episodeEndName(EpisodeEnd(g.h.end)), g.plies.size(), int(g.h.winner));
        if (g.h.end == uint8_t(EpisodeEnd::RoyalsCaptured)) {
            ++decided;
            CHECK(g.h.winner == (g.h.senteAgent == 0 ? 0 : 1));       // the search won
            CHECK(g.h.winner >= 0 && sink.pos.back().royals[1 - g.h.winner] == 0 && sink.pos.back().royals[g.h.winner] > 0);
            // every position: the result is the winner's, seen by the mover; royal labels agree with the board
            for (size_t t = 0; t + 1 < sink.pos.size(); ++t) {
                const Side mover = sink.pos[t].stm;
                CHECK(sink.labels[t].result == (int(mover) == g.h.winner ? 1 : -1));
                const size_t to = std::min(t + 16, sink.pos.size() - 1);
                CHECK((sink.labels[t].moverLosesRoyal[0] == 1) == (sink.pos[to].royals[mover] < sink.pos[t].royals[mover]));
                CHECK((sink.labels[t].oppLosesRoyal[0] == 1) == (sink.pos[to].royals[other(mover)] < sink.pos[t].royals[other(mover)]));
                CHECK(sink.labels[t].moverLosesRoyal[0] != 2 && sink.labels[t].oppLosesRoyal[1] != 2);
                // fate against the boards: pieces now, less those captured in the next 16 plies
                int alive = 0, taken = 0;
                for (int s = 0; s < NSQ; ++s) {
                    alive += sink.labels[t].fate[s] == 1;
                    taken += sink.labels[t].fate[s] == 2;
                    CHECK((sink.labels[t].fate[s] != 0) == (sink.pos[t].board[s] != 0) && sink.labels[t].fate[s] != 3);
                }
                CHECK(alive == sink.pos[to].pieces[0] + sink.pos[to].pieces[1] && alive + taken == sink.pos[t].pieces[0] + sink.pos[t].pieces[1]);
            }
        }
    }
    std::printf("endings: %d of 6 games decided by royals\n", decided);
    CHECK(decided == 6);
    {
        const GameData& g = games.at(7);
        CHECK(g.h.end == uint8_t(EpisodeEnd::MoveLimit) && g.h.winner == -1 && g.plies.size() == 2 && g.h.startPly == 9998);
        Collect sink;
        CHECK(replayGame(g, {0}, ReplayOptions(), sink).empty());
        // the limit is a result of the game: nothing is left open
        CHECK(sink.labels[0].moverLosesRoyal[0] == 0 && sink.labels[0].fate[0] != 3 && sink.ctx[0].ply == 9998);
    }
}

// The options: truncation with and without the last search, what a cut leaves open, engine players,
// the policy alone, the stop at bare royals.
static void testOptions(const PieceValues& v) {
    std::vector<Job> jobs(1);
    jobs[0].horizon = 6;
    WorkerOptions w;
    w.agent[0].params.n = 8;
    w.agent[0].params.m = 4;
    w.agent[1] = w.agent[0];
    std::vector<GameSummary> sum;
    w.recordPrefix = g_dir + "/opt1";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), sum).empty());
    w.finalSearch = false;
    w.recordPrefix = g_dir + "/opt2";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), sum).empty());
    {
        // the measurement of the values: a line for every sampled move of every search, none without it
        WorkerOptions tr = w;
        tr.recordPrefix.clear();
        tr.tracePath = g_dir + "/trace.csv";
        tr.agent[0].params.evenVisits = tr.agent[1].params.evenVisits = 2;
        CHECK(runWorker(tr, v, jobs, standInEvaluator("hash"), sum).empty());
        std::ifstream in(tr.tracePath);
        std::string line;
        std::vector<std::string> lines;
        while (std::getline(in, line)) lines.push_back(line);
        CHECK(lines.size() == 1 + 4 * size_t(sum[0].searches) && sum[0].searches == 6 && lines[0].rfind("job,ply,legal,raw,move,rank,prior,gumbel,captures,q1,q2,q4,", 0) == 0);
        for (size_t i = 1; i < lines.size(); ++i) {
            CHECK(std::count(lines[i].begin(), lines[i].end(), ',') == 8 + kTraceSteps);
            const size_t q4 = lines[i].find(",nan");
            CHECK(q4 != std::string::npos && std::count(lines[i].begin(), lines[i].begin() + long(q4), ',') == 10);
        }
        tr.agent[0].params.evenVisits = tr.agent[1].params.evenVisits = 0;
        CHECK(runWorker(tr, v, jobs, standInEvaluator("hash"), sum).empty());
        std::ifstream none(tr.tracePath);
        lines.clear();
        while (std::getline(none, line)) lines.push_back(line);
        CHECK(lines.size() == 1);
    }
    const GameData a = readAll(g_dir + "/opt1", 1).at(0), b = readAll(g_dir + "/opt2", 1).at(0);
    CHECK(a.plies.size() == 7 && b.plies.size() == 6 && a.finalSfen == b.finalSfen && (a.h.flags & kGameFinalSearch) && !(b.h.flags & kGameFinalSearch));
    CHECK(std::memcmp(a.plies.data(), b.plies.data(), 6 * sizeof(PlyRecord)) == 0);
    {
        Collect sink;
        CHECK(replayGame(a, {0, 6}, ReplayOptions(), sink).empty());
        // nothing was captured in six plies and the episode was cut: not known
        CHECK(sink.labels[0].moverLosesRoyal[0] == 2 && sink.labels[0].oppLosesRoyal[1] == 2 && sink.labels[0].result == 0);
        int open = 0, taken = 0;
        for (int s = 0; s < NSQ; ++s) {
            open += sink.labels[0].fate[s] == 3;
            taken += sink.labels[0].fate[s] == 2;
        }
        CHECK(open == sink.pos[1].pieces[0] + sink.pos[1].pieces[1] && open + taken == sink.pos[0].pieces[0] + sink.pos[0].pieces[1]);
        ReplayOptions ro;
        ro.fateHorizon = 6;
        ro.royalHorizon[0] = 6;
        Collect known;
        CHECK(replayGame(a, {0}, ro, known).empty());
        CHECK(known.labels[0].moverLosesRoyal[0] == 0 && known.labels[0].moverLosesRoyal[1] == 2 && known.labels[0].fate[0] != 3);
        std::vector<uint32_t> beyond = {8};
        CHECK(!replayGame(a, beyond, ReplayOptions(), sink).empty());
    }
    // a damaged record is refused
    {
        GameData bad = a;
        bad.finalSfen = b.startSfen;
        Collect sink;
        CHECK(!replayGame(bad, {0}, ReplayOptions(), sink).empty());
        bad = a;
        bad.plies[2].engineIndex ^= 1;
        ReplayOptions ro;
        ro.verify = true;
        CHECK(!replayGame(bad, {0}, ro, sink).empty());
        bad = a;
        bad.plies[2].legal += 1;
        CHECK(!replayGame(bad, {0}, ro, sink).empty());
    }
    // the baseline player against the policy alone, both colours
    jobs.assign(2, Job());
    jobs[1].id = 1;
    jobs[1].senteAgent = 1;
    jobs[0].horizon = jobs[1].horizon = 9;
    w = WorkerOptions();
    CHECK(parseAgent("baseline", w.agent[0]) && parseAgent("policy:2", w.agent[1]) && !parseAgent("net:x", w.agent[1]) && !parseAgent("queen", w.agent[1]));
    w.agent[1].params.gumbelScale = 0;
    w.recordPrefix = g_dir + "/opt3";
    CHECK(runWorker(w, v, jobs, standInEvaluator("hash"), sum).empty());
    const auto games = readAll(g_dir + "/opt3", 1);
    CHECK(games.size() == 2);
    for (const auto& [id, g] : games) {
        CHECK(g.h.agent[0].kind == uint8_t(AgentKind::Baseline) && g.h.agent[1].n == 0 && g.h.agent[1].network == 2);
        // job 0: the policy plays Gote and is to move after nine plies, so the last position is searched
        const bool policyLast = id == 0;
        CHECK(g.plies.size() == (policyLast ? 10u : 9u));
        for (size_t t = 0; t < 9; ++t) {
            const bool engine = (t % 2 == 0) == (id == 0);
            CHECK((g.plies[t].kind == kPlyEngine) == engine);
            if (!engine) CHECK(g.plies[t].kind == uint8_t(RootKind::Searched) && g.plies[t].sorted != 0xFFFF);
        }
        Collect sink;
        ReplayOptions ro;
        ro.verify = true;
        CHECK(replayGame(g, {0}, ro, sink).empty());
    }
    // the policy alone without noise plays the move with the highest logit; one evaluation per move
    CHECK(sum[0].evaluations == sum[0].searches && sum[1].evaluations == sum[1].searches);
    // only royals left: the option stops the episode, and it is off by default
    jobs.assign(1, Job());
    jobs[0].sfen = sfenOf(SENTE, {{"19jj", "KI"}, {"19a", "ki"}});
    jobs[0].horizon = 4;
    w = WorkerOptions();
    w.agent[0].params.n = w.agent[1].params.n = 8;
    w.recordPrefix = g_dir + "/opt4";
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    CHECK(sum[0].end == EpisodeEnd::Truncated && sum[0].plies == 4);
    w.endAtBareRoyals = true;
    CHECK(!runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());      // it needs the table
    static BareRoyalTable table;
    if (!table.loaded()) table.generate(int(std::thread::hardware_concurrency()), nullptr);
    w.bareRoyalTable = &table;
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    CHECK(sum[0].end == EpisodeEnd::BareRoyals && sum[0].plies == 0 && sum[0].winner == -1);        // a draw by the table
    const GameData bare = readAll(g_dir + "/opt4", 1).at(0);
    CHECK(bare.plies.empty() && (bare.h.flags & kGameBareRoyalsEnd) && bare.finalSfen == bare.startSfen);
    // the table's winner is the record's: the mover captures at once, or is captured
    jobs[0].sfen = sfenOf(SENTE, {{"19b", "KI"}, {"19a", "ki"}});
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    CHECK(sum[0].end == EpisodeEnd::BareRoyals && sum[0].plies == 0 && sum[0].winner == 0);
    jobs[0].sfen = sfenOf(GOTE, {{"19b", "KI"}, {"19a", "ki"}});
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    CHECK(sum[0].end == EpisodeEnd::BareRoyals && sum[0].winner == 1);
    // two royals against one: the table does not cover it, and the episode goes on
    jobs[0].sfen = sfenOf(SENTE, {{"19jj", "KI"}, {"20jj", "CP"}, {"19a", "ki"}});
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    CHECK(sum[0].end == EpisodeEnd::Truncated && sum[0].plies == 4);
    // the mover has no legal move: it has lost
    jobs[0].sfen = sfenOf(SENTE, {{"1a", "KI"}, {"2a", "GB"}, {"1b", "PA"}, {"2b", "PA"}, {"30jj", "ki"}, {"30ii", "go"}});
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    CHECK(sum[0].end == EpisodeEnd::NoLegalMove && sum[0].winner == 1 && sum[0].plies == 0);
    CHECK(parseAgent("random", w.agent[0]) && parseAgent("random", w.agent[1]));
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    CHECK(sum[0].end == EpisodeEnd::NoLegalMove && sum[0].winner == 1 && sum[0].plies == 0);
    w.agent[0] = w.agent[1] = AgentSpec();
    // a job the engine refuses, a stand-in that does not exist
    jobs[0].sfen = "nonsense";
    CHECK(!runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    jobs[0].sfen.clear();
    CHECK(!runWorker(w, v, jobs, standInEvaluator("nothing"), sum).empty());
}

// ---------------------------------------------------------------- the scan of a record

// A record of one position and one move of it, chosen by `pick`, cut after the move.
template <class Pick>
static GameData oneMove(const std::string& sfen, Pick pick, EpisodeEnd end = EpisodeEnd::Truncated, int winner = -1) {
    Position pos;
    CHECK(loadSfen(sfen, pos).empty());
    MoveList legal;
    generateLegal(pos, legal);
    int index = -1;
    for (size_t i = 0; i < legal.size() && index < 0; ++i)
        if (pick(pos, legal[i], legal.capsOf(legal[i]))) index = int(i);
    CHECK(index >= 0);
    GameStart st;
    st.sfen = sfen;
    st.horizon = 1;
    st.agent[0].kind = st.agent[1].kind = AgentKind::NoMate;
    GameRecorder rec;
    rec.begin(st);
    const Move m = legal[size_t(index)];
    rec.addEngine(m, legal.capsOf(m), index, int(legal.size()));
    Game game(pos);
    game.play(m, legal.capsOf(m));
    rec.end(end, winner, toSfen(game.pos, 2));
    GameData g;
    CHECK(parseGame(rec.bytes().data() + 4, rec.bytes().size() - 4, g).empty());
    return g;
}

static void testScan(const PieceValues& v) {
    Sq a10, a11, e10;
    parseSquare("10a", a10);
    parseSquare("11a", a11);
    parseSquare("10e", e10);
    auto takes = [](Sq target) {
        return [target](const Position&, const Move& m, const Sq* caps) {
            if (m.promote) return false;
            for (int k = 0; k < m.ncap; ++k)
                if (caps[k] == target) return true;
            return false;
        };
    };
    auto kingStep = [](const Position& pos, const Move& m, const Sq*) { return g_info[pos.board[m.from]].royal && m.ncap == 0 && pos.board[m.from] == pieceFromToken("KI"); };
    ScanOptions royal;
    royal.royalAudit = true;
    std::vector<PlyScan> s;
    // a free royal: the Rook takes the Crown prince and nothing can take the Rook
    const std::string free = sfenOf(SENTE, {{"19jj", "KI"}, {"10e", "RO"}, {"19a", "ki"}, {"10a", "cp"}});
    CHECK(scanGame(oneMove(free, takes(a10)), v, royal, s).empty());
    CHECK(s.size() == 1 && s[0].audit == (kAuditRoyalCapturable | kAuditRoyalFree | kAuditTookFree));
    CHECK(s[0].byRule == 0);          // the King is left: the search would decide, the root has no win by rule
    CHECK(s[0].royalsTaken == 1 && s[0].captures == 1 && s[0].royals[0] == 1 && s[0].royals[1] == 2 && s[0].pieces[0] == 2);
    CHECK(std::isnan(s[0].regret) && std::isnan(s[0].captureMargin));
    // ... and is not taken
    CHECK(scanGame(oneMove(free, kingStep), v, royal, s).empty());
    CHECK(s[0].audit == (kAuditRoyalCapturable | kAuditRoyalFree) && s[0].royalsTaken == 0);
    // the last royal, free: an engine player's ply in a position the root decides by rule (a win in 1)
    const std::string lastRoyal = sfenOf(SENTE, {{"19jj", "KI"}, {"10e", "RO"}, {"10a", "cp"}});
    CHECK(scanGame(oneMove(lastRoyal, takes(a10), EpisodeEnd::RoyalsCaptured, 0), v, royal, s).empty());
    CHECK(s[0].audit == (kAuditRoyalCapturable | kAuditRoyalFree | kAuditTookFree) && s[0].byRule == 1);
    // not free: the King next to it takes the Rook back
    const std::string guarded = sfenOf(SENTE, {{"19jj", "KI"}, {"10e", "RO"}, {"11a", "ki"}, {"10a", "cp"}});
    CHECK(scanGame(oneMove(guarded, takes(a10)), v, royal, s).empty());
    CHECK(s[0].audit == kAuditRoyalCapturable && s[0].royalsTaken == 1);
    // a royal left where it can be taken, when stepping aside was possible; and when the mover left nothing
    const std::string attacked = sfenOf(SENTE, {{"19jj", "KI"}, {"10jj", "CP"}, {"19a", "ki"}, {"10a", "ro"}});
    CHECK(scanGame(oneMove(attacked, kingStep), v, royal, s).empty());
    CHECK(s[0].audit == (kAuditLeftRoyal | kAuditCouldKeep));
    auto princeAside = [](const Position& pos, const Move& m, const Sq*) {
        return pos.board[m.from] == pieceFromToken("CP") && m.to % N != m.from % N && !m.promote;
    };
    CHECK(scanGame(oneMove(attacked, princeAside), v, royal, s).empty());
    CHECK(s[0].audit == 0);
    CHECK(s[0].byRule == 0);
    // the scan without the audit says nothing about royals
    CHECK(scanGame(oneMove(free, takes(a10)), v, ScanOptions(), s).empty());
    CHECK(s[0].audit == 0 && s[0].royalsTaken == 1);
    // the capture audit: a Rook that nothing defends can be taken by a Rook
    ScanOptions capture;
    capture.captureEvery = 1;
    const std::string hanging = sfenOf(SENTE, {{"19jj", "KI"}, {"10e", "RO"}, {"30a", "ki"}, {"10a", "ro"}});
    // (the best move takes it and promotes; taking without promoting scores below promoting without taking)
    auto takesAndPromotes = [a10](const Position&, const Move& m, const Sq* caps) { return m.promote && m.ncap == 1 && caps[0] == a10; };
    CHECK(scanGame(oneMove(hanging, takesAndPromotes), v, capture, s).empty());
    CHECK(s[0].audit == (kAuditScored | kAuditWinningCapture | kAuditTookWinning) && s[0].regret == 0 && s[0].captureMargin >= 1);
    CHECK(scanGame(oneMove(hanging, takes(a10)), v, capture, s).empty());
    CHECK(s[0].audit == (kAuditScored | kAuditWinningCapture) && s[0].regret > 1);
    CHECK(scanGame(oneMove(hanging, kingStep), v, capture, s).empty());
    CHECK(s[0].audit == (kAuditScored | kAuditWinningCapture) && s[0].regret >= 1);
    // on whole games: the counters follow the moves, and the material is the table's
    std::vector<Job> jobs(4);
    for (uint32_t k = 0; k < 4; ++k) jobs[k].id = k;
    WorkerOptions w;
    w.agent[0].kind = AgentKind::Baseline;
    w.agent[1].kind = AgentKind::NoMate;
    w.threads = 4;
    w.recordPrefix = g_dir + "/scan";
    std::vector<GameSummary> sum;
    CHECK(runWorker(w, v, jobs, standInEvaluator("uniform"), sum).empty());
    ScanOptions all;
    all.royalAudit = true;
    all.captureEvery = 16;
    for (const auto& [id, g] : readAll(g_dir + "/scan", 4)) {
        CHECK(scanGame(g, v, all, s).empty());
        CHECK(s.size() == sum[id].plies && !s.empty());
        int lost[2] = {0, 0}, free = 0, took = 0, scored = 0;
        for (size_t t = 0; t < s.size(); ++t) {
            const int mover = int(t % 2);
            lost[1 - mover] += s[t].royalsTaken;
            if (t + 1 < s.size()) {
                CHECK(s[t + 1].sinceIrreversible == (s[t].captures || s[t].promoted ? 0 : s[t].sinceIrreversible + 1));
                CHECK(s[t + 1].royals[1 - mover] == s[t].royals[1 - mover] - s[t].royalsTaken || s[t].promoted);
            }
            free += (s[t].audit & kAuditRoyalFree) != 0;
            took += (s[t].audit & kAuditTookFree) != 0;
            scored += (s[t].audit & kAuditScored) != 0;
            CHECK(!(s[t].audit & kAuditTookFree) || s[t].royalsTaken > 0);
            CHECK(!(s[t].audit & kAuditRoyalFree) || (s[t].audit & kAuditRoyalCapturable));
            // the baseline player (Sente here) plays one of its best moves, but for the mate checker's
            if ((s[t].audit & kAuditScored) && mover == 0) CHECK(s[t].regret >= 0);
            if ((s[t].audit & kAuditScored) && mover == 0 && !(s[t].audit & kAuditRoyalCapturable)) CHECK(s[t].regret < 1e-3f || t + 3 >= s.size());
        }
        CHECK(scored == int((s.size() + 15) / 16));
        CHECK(std::fabs(s[0].material[0] - s[0].material[1]) < 0.01f && s[0].material[0] > 2000 && s[0].pieces[0] == 402 && s[0].royals[0] == 2);
        CHECK(took <= free);
        if (g.h.end == uint8_t(EpisodeEnd::RoyalsCaptured)) CHECK(lost[1 - g.h.winner] >= 2);
    }
}

int main() {
    initTables();
    PieceValues v;
    const std::string err = v.load("az/data/piece_values.tsv");
    if (!err.empty()) {
        std::printf("%s (run the tests from the repository root)\n", err.c_str());
        return 2;
    }
    const char* base = std::getenv("TMPDIR");
    std::string dir = std::string(base && *base ? base : "/tmp") + "/tkaz-worker-XXXXXX";
    if (!mkdtemp(dir.data())) {
        std::printf("cannot make a directory for the test files\n");
        return 2;
    }
    g_dir = dir;
    const auto t0 = std::chrono::steady_clock::now();
    auto lap = [&](const char* name) {
        if (std::getenv("TKAZ_SHOW")) std::printf("%s: %.1f s\n", name, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
    };
    testHalf();
    testJobs();
    lap("jobs");
    testDeterminism(v);
    lap("determinism");
    testNearRecords(v);
    lap("nearness in the records");
    testEndings(v);
    lap("endings");
    testOptions(v);
    lap("options");
    testScan(v);
    lap("scan");
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    if (!g_failures) {
        const std::string cmd = "rm -rf '" + g_dir + "'";
        if (std::system(cmd.c_str()) != 0) std::printf("could not remove %s\n", g_dir.c_str());
    }
    return g_failures ? 1 : 0;
}
