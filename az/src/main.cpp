// tk-az: the command-line tools of the AlphaZero agent's C++ side.
#include "players.h"
#include "samples.h"
#include "worker.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using namespace tkaz;

namespace {

struct Args {
    int argc;
    char** argv;
    int i = 0;
    bool next(std::string& a) {
        if (i >= argc) return false;
        a = argv[i++];
        return true;
    }
    const char* value(const std::string& a) {
        if (i >= argc) {
            std::fprintf(stderr, "%s needs a value\n", a.c_str());
            std::exit(2);
        }
        return argv[i++];
    }
};

uint64_t gameSeed(uint64_t seed, long k) { return splitmix64(seed * 0x9E3779B97F4A7C15ULL + uint64_t(k)); }

template <class F>
void parallelFor(long n, int threads, F&& f) {
    std::atomic<long> next{0};
    std::vector<std::thread> pool;
    for (int t = 0; t < threads; ++t)
        pool.emplace_back([&, t]() {
            while (true) {
                const long k = next.fetch_add(1);
                if (k >= n) return;
                f(k, t);
            }
        });
    for (std::thread& th : pool) th.join();
}

std::string defaultValues() { return "az/data/piece_values.tsv"; }

// ---------------------------------------------------------------- mobility

// For every notation: how many squares a piece of it can move to where it stands, averaged over the
// positions of games; and the same on an empty board, averaged over all squares.
int mobilityMain(Args a) {
    long games = 400;
    int every = 20, threads = int(std::thread::hardware_concurrency()), limit = 3000;
    uint64_t seed = 1;
    std::string players = "random", valuesPath;
    std::string opt;
    while (a.next(opt)) {
        if (opt == "--games") games = std::atol(a.value(opt));
        else if (opt == "--every") every = std::atoi(a.value(opt));
        else if (opt == "--seed") seed = std::strtoull(a.value(opt), nullptr, 10);
        else if (opt == "--threads") threads = std::atoi(a.value(opt));
        else if (opt == "--limit") limit = std::atoi(a.value(opt));
        else if (opt == "--player") players = a.value(opt);
        else if (opt == "--values") valuesPath = a.value(opt);
        else {
            std::fprintf(stderr, "mobility: unknown option %s\n", opt.c_str());
            return 2;
        }
    }
    PieceValues values;
    if (players == "baseline") {
        const std::string err = values.load(valuesPath.empty() ? defaultValues() : valuesPath);
        if (!err.empty()) {
            std::fprintf(stderr, "%s\n", err.c_str());
            return 1;
        }
    }
    struct Acc {
        std::vector<uint64_t> samples = std::vector<uint64_t>(NNOT, 0), dest = std::vector<uint64_t>(NNOT, 0);
    };
    std::vector<Acc> acc(size_t(std::max(threads, 1)));
    std::atomic<long> positions{0};
    parallelFor(games, std::max(threads, 1), [&](long k, int t) {
        std::unique_ptr<Player> player = makePlayer(players, &values);
        if (!player) {
            std::fprintf(stderr, "mobility: unknown player %s\n", players.c_str());
            std::exit(2);
        }
        Position start;
        loadSfen(kStartSfen, start);
        Game game(start);
        Rng rng(gameSeed(seed, k));
        MoveList legal, one;
        std::vector<uint32_t> stamp(NSQ, 0);
        uint32_t cur = 0;
        const int phase = int(rng.below(uint64_t(every)));
        for (int ply = 0; ply < limit; ++ply) {
            generateLegal(game.pos, legal);
            if (game.status(legal.size() ? 1 : 0).over) break;
            if (ply % every == phase) {
                for (int s = 0; s < NSQ; ++s) {
                    const Piece p = game.pos.board[s];
                    if (!p) continue;
                    one.clear();
                    generatePieceMoves(game.pos, Sq(s), one);
                    ++cur;
                    uint64_t d = 0;
                    for (const Move& m : one.moves) {
                        if (m.to == s || stamp[size_t(m.to)] == cur) continue;
                        stamp[size_t(m.to)] = cur;
                        ++d;
                    }
                    acc[size_t(t)].samples[size_t(notationOf(p))] += 1;
                    acc[size_t(t)].dest[size_t(notationOf(p))] += d;
                }
                positions.fetch_add(1);
            }
            const int i = player->choose(game, legal, rng);
            game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
        }
    });
    std::printf("# In-situ mobility: %ld positions from %ld games of the player \"%s\" (seed %llu, every %d plies).\n",
                positions.load(), games, players.c_str(), static_cast<unsigned long long>(seed), every);
    std::printf("# dest: squares other than its own that the piece can move to; empty: the same on an empty board, over all squares.\n");
    std::printf("token\tkind\tpromoted\troyal\tsamples\tdest_mean\tempty_mean\n");
    MoveList one;
    std::vector<uint32_t> stamp(NSQ, 0);
    uint32_t cur = 0;
    for (int n = 0; n < NNOT; ++n) {
        const Piece p = makePiece(SENTE, n);
        uint64_t samples = 0, dest = 0;
        for (const Acc& x : acc) {
            samples += x.samples[size_t(n)];
            dest += x.dest[size_t(n)];
        }
        uint64_t squares = 0, emptyDest = 0;
        for (int s = 0; s < NSQ; ++s) {
            Position pos;
            pos.put(Sq(s), p);
            one.clear();
            generatePieceMoves(pos, Sq(s), one);
            ++cur;
            for (const Move& m : one.moves) {
                if (m.to == s || stamp[size_t(m.to)] == cur) continue;
                stamp[size_t(m.to)] = cur;
                ++emptyDest;
            }
            ++squares;
        }
        std::printf("%s\t%s\t%d\t%d\t%llu\t%.4f\t%.4f\n", g_info[p].token, g_info[p].kindName, g_info[p].promoted ? 1 : 0,
                    g_info[p].royal ? 1 : 0, static_cast<unsigned long long>(samples),
                    samples ? double(dest) / double(samples) : 0.0, double(emptyDest) / double(squares));
    }
    return 0;
}

// ---------------------------------------------------------------- match

int matchMain(Args a) {
    long games = 100, first = 0;
    int threads = int(std::thread::hardware_concurrency()), limit = kDefaultMoveLimit;
    uint64_t seed = 1;
    std::string nameA = "baseline", nameB = "random", csvPath, recordsPath, valuesPath;
    std::string opt;
    while (a.next(opt)) {
        if (opt == "--games") games = std::atol(a.value(opt));
        else if (opt == "--first") first = std::atol(a.value(opt));
        else if (opt == "--seed") seed = std::strtoull(a.value(opt), nullptr, 10);
        else if (opt == "--threads") threads = std::atoi(a.value(opt));
        else if (opt == "--limit") limit = std::atoi(a.value(opt));
        else if (opt == "--a") nameA = a.value(opt);
        else if (opt == "--b") nameB = a.value(opt);
        else if (opt == "--csv") csvPath = a.value(opt);
        else if (opt == "--records") recordsPath = a.value(opt);
        else if (opt == "--values") valuesPath = a.value(opt);
        else {
            std::fprintf(stderr, "match: unknown option %s\n", opt.c_str());
            return 2;
        }
    }
    threads = std::max(threads, 1);
    PieceValues values;
    if (nameA == "baseline" || nameB == "baseline") {
        const std::string err = values.load(valuesPath.empty() ? defaultValues() : valuesPath);
        if (!err.empty()) {
            std::fprintf(stderr, "%s\n", err.c_str());
            return 1;
        }
    }
    if (!makePlayer(nameA, &values) || !makePlayer(nameB, &values)) {
        std::fprintf(stderr, "match: players are random, avoid, nomate, baseline\n");
        return 2;
    }
    std::FILE* csv = csvPath.empty() ? stdout : std::fopen(csvPath.c_str(), "w");
    std::FILE* recs = recordsPath.empty() ? nullptr : std::fopen(recordsPath.c_str(), "w");
    if (!csv || (!recordsPath.empty() && !recs)) {
        std::fprintf(stderr, "match: cannot write the output\n");
        return 1;
    }
    // Game k: A plays Sente if k is even. Lines are written in game order.
    std::fprintf(csv, "game,seed,sente,gote,limit,plies,end_reason,winner,winner_player,first_royal_ply,first_royal_by,"
                      "royal_captures,pieces_sente,pieces_gote,seconds\n");
    std::vector<std::string> lines(static_cast<size_t>(games)), records(static_cast<size_t>(games));
    std::vector<char> ready(static_cast<size_t>(games), 0);
    std::mutex mu;
    long written = 0, done = 0;
    long winsA = 0, winsB = 0, drawn = 0, limited = 0, pliesSum = 0;
    const auto t0 = std::chrono::steady_clock::now();
    parallelFor(games, threads, [&](long j, int) {
        const long k = first + j;
        std::unique_ptr<Player> pa = makePlayer(nameA, &values), pb = makePlayer(nameB, &values);
        const bool aSente = k % 2 == 0;
        const MatchRecord r = playMatchGame(gameSeed(seed, k), aSente ? *pa : *pb, aSente ? *pb : *pa, limit, recs != nullptr);
        const int res = r.result();
        const char* winner = r.hitLimit ? "none" : res > 0 ? "sente" : res < 0 ? "gote" : "draw";
        const char* winnerPlayer = res == 0 ? "-" : ((res > 0) == aSente ? "a" : "b");
        std::string caps;
        for (const RoyalCapture& c : r.royalCaptures) {
            if (!caps.empty()) caps += ';';
            caps += std::to_string(c.ply) + (c.by == SENTE ? ":s:" : ":g:") + std::to_string(c.left);
        }
        char buf[512];
        std::snprintf(buf, sizeof(buf), "%ld,%llu,%s,%s,%d,%d,%s,%s,%s,%d,%s,%s,%d,%d,%.3f\n", k + 1,
                      static_cast<unsigned long long>(r.seed), (aSente ? nameA : nameB).c_str(), (aSente ? nameB : nameA).c_str(),
                      limit, r.plies, r.endReason(), winner, winnerPlayer, r.royalCaptures.empty() ? 0 : r.royalCaptures[0].ply,
                      r.royalCaptures.empty() ? "-" : (r.royalCaptures[0].by == SENTE ? "sente" : "gote"), caps.empty() ? "-" : caps.c_str(),
                      r.piecesLeft[SENTE], r.piecesLeft[GOTE], r.seconds);
        std::string rec;
        if (recs) {
            rec = r.startSfen + "\n";
            for (const std::string& m : r.moves) rec += m + "\n";
            rec += "\n";
        }
        std::lock_guard<std::mutex> lock(mu);
        lines[size_t(j)] = buf;
        records[size_t(j)] = std::move(rec);
        ready[size_t(j)] = 1;
        while (written < games && ready[size_t(written)]) {
            std::fputs(lines[size_t(written)].c_str(), csv);
            if (recs) std::fputs(records[size_t(written)].c_str(), recs);
            std::string().swap(records[size_t(written)]);
            ++written;
        }
        ++done;
        pliesSum += r.plies;
        if (r.hitLimit) ++limited;
        else if (res == 0) ++drawn;
        else if ((res > 0) == aSente) ++winsA;
        else ++winsB;
        if (done % 50 == 0 || done == games) {
            const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            std::fprintf(stderr, "%ld/%ld games, %.0f s: %s %ld, %s %ld, draws %ld, limit %ld, mean %ld plies\n", done, games, sec,
                         nameA.c_str(), winsA, nameB.c_str(), winsB, drawn, limited, pliesSum / done);
        }
    });
    if (csv != stdout) std::fclose(csv);
    if (recs) std::fclose(recs);
    return 0;
}

// ---------------------------------------------------------------- samples

int samplesMain(Args a) {
    SampleOptions o;
    o.threads = int(std::thread::hardware_concurrency());
    std::string out, valuesPath, opt;
    while (a.next(opt)) {
        if (opt == "--games") o.games = std::atol(a.value(opt));
        else if (opt == "--first") o.first = std::atol(a.value(opt));
        else if (opt == "--seed") o.seed = std::strtoull(a.value(opt), nullptr, 10);
        else if (opt == "--threads") o.threads = std::atoi(a.value(opt));
        else if (opt == "--limit") o.limit = std::atoi(a.value(opt));
        else if (opt == "--a") o.a = a.value(opt);
        else if (opt == "--b") o.b = a.value(opt);
        else if (opt == "--rate") o.rate = std::atof(a.value(opt));
        else if (opt == "--tail") o.tail = std::atoi(a.value(opt));
        else if (opt == "--tail-rate") o.tailRate = std::atof(a.value(opt));
        else if (opt == "--tactics") o.tactics = true;
        else if (opt == "--out") out = a.value(opt);
        else if (opt == "--values") valuesPath = a.value(opt);
        else {
            std::fprintf(stderr, "samples: unknown option %s\n", opt.c_str());
            return 2;
        }
    }
    if (out.empty()) {
        std::fprintf(stderr, "samples: --out FILE is required\n");
        return 2;
    }
    PieceValues values;
    const std::string err = values.load(valuesPath.empty() ? defaultValues() : valuesPath);
    if (!err.empty()) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 1;
    }
    if (!makePlayer(o.a, &values) || !makePlayer(o.b, &values)) {
        std::fprintf(stderr, "samples: players are random, avoid, nomate, baseline\n");
        return 2;
    }
    const long n = writeSamples(o, values, out);
    if (n < 0) {
        std::fprintf(stderr, "samples: cannot write %s\n", out.c_str());
        return 1;
    }
    std::fprintf(stderr, "%ld samples of %zu bytes in %s\n", n, sizeof(Sample), out.c_str());
    return 0;
}

// ---------------------------------------------------------------- roottest

// How often does the root test of the design (6.2) fire? On the positions of a sample file, 16 legal
// moves are drawn, once uniformly and once from the moves the baseline player scores best, and each
// is tested: does it leave all of the mover's royals capturable (the royal-safety pass), and if not,
// does the opponent then have a win in 3?
int rootTestMain(Args a) {
    std::string in, valuesPath, opt;
    int threads = 8, sample = 16;
    long limit = 0;
    uint64_t seed = 1;
    while (a.next(opt)) {
        if (opt == "--samples") in = a.value(opt);
        else if (opt == "--threads") threads = std::atoi(a.value(opt));
        else if (opt == "--moves") sample = std::atoi(a.value(opt));
        else if (opt == "--limit") limit = std::atol(a.value(opt));
        else if (opt == "--seed") seed = std::strtoull(a.value(opt), nullptr, 10);
        else if (opt == "--values") valuesPath = a.value(opt);
        else {
            std::fprintf(stderr, "roottest: unknown option %s\n", opt.c_str());
            return 2;
        }
    }
    PieceValues values;
    const std::string err = values.load(valuesPath.empty() ? defaultValues() : valuesPath);
    if (!err.empty()) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 1;
    }
    std::FILE* f = in.empty() ? nullptr : std::fopen(in.c_str(), "rb");
    SampleFileHeader head{};
    if (!f || std::fread(&head, sizeof(head), 1, f) != 1 || std::memcmp(head.magic, kSampleMagic, 8) != 0 ||
        head.recordSize != sizeof(Sample)) {
        std::fprintf(stderr, "roottest: --samples FILE must name a sample file\n");
        return 2;
    }
    std::vector<Sample> samples(head.count);
    const size_t got = std::fread(samples.data(), sizeof(Sample), samples.size(), f);
    std::fclose(f);
    samples.resize(got);
    if (limit > 0 && size_t(limit) < samples.size()) samples.resize(size_t(limit));

    struct Tally {
        long positions = 0, moves = 0, unsafe = 0, lossIn3 = 0, positionsFired = 0, positionsAllSafe = 0;
        double seconds = 0;
    };
    Tally total[2];
    std::mutex mu;
    std::atomic<size_t> next{0};
    auto work = [&]() {
        Tally t[2];
        BaselinePlayer player(values);
        Position pos;
        Context ctx;
        MoveList legal, reply;
        std::vector<uint32_t> best, pool;
        while (true) {
            const size_t i = next.fetch_add(1);
            if (i >= samples.size()) break;
            sampleToPosition(samples[i], pos, ctx);
            generateLegal(pos, legal);
            if (legal.size() == 0) continue;
            Rng rng(splitmix64(seed * 0x9E3779B97F4A7C15ull + i));
            player.bestSet(pos, legal, best);
            for (int mode = 0; mode < 2; ++mode) {
                pool.clear();
                if (mode == 0)
                    for (size_t k = 0; k < legal.size(); ++k) pool.push_back(uint32_t(k));
                else
                    pool = best;
                const size_t take = std::min(pool.size(), size_t(sample));
                for (size_t k = 0; k < take; ++k) std::swap(pool[k], pool[k + rng.below(pool.size() - k)]);
                bool fired = false, anyUnsafe = false;
                const auto t0 = std::chrono::steady_clock::now();
                for (size_t k = 0; k < take; ++k) {
                    const Move& m = legal[pool[k]];
                    Undo u;
                    makeMove(pos, m, legal.capsOf(m), u);
                    ++t[mode].moves;
                    if (pos.royals[pos.stm] > 0) {      // the move did not end the game
                        if (canCaptureAllRoyals(pos, pos.stm)) {
                            ++t[mode].unsafe;
                            anyUnsafe = true;
                        } else {
                            generateLegal(pos, reply);
                            if (findWinIn3(pos, reply) >= 0) {
                                ++t[mode].lossIn3;
                                fired = true;
                            }
                        }
                    }
                    unmakeMove(pos, u);
                }
                t[mode].seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
                ++t[mode].positions;
                t[mode].positionsFired += fired;
                t[mode].positionsAllSafe += !anyUnsafe;
            }
        }
        std::lock_guard<std::mutex> lock(mu);
        for (int mode = 0; mode < 2; ++mode) {
            total[mode].positions += t[mode].positions;
            total[mode].moves += t[mode].moves;
            total[mode].unsafe += t[mode].unsafe;
            total[mode].lossIn3 += t[mode].lossIn3;
            total[mode].positionsFired += t[mode].positionsFired;
            total[mode].positionsAllSafe += t[mode].positionsAllSafe;
            total[mode].seconds += t[mode].seconds;
        }
    };
    std::vector<std::thread> pool;
    for (int k = 0; k < std::max(1, threads); ++k) pool.emplace_back(work);
    for (std::thread& th : pool) th.join();
    std::printf("file\tdrawn_from\tpositions\tmoves_tested\tunsafe_moves\tloss_in_3_moves\tpositions_with_a_loss_in_3\t"
                "positions_with_an_unsafe_move\tms_per_position\n");
    for (int mode = 0; mode < 2; ++mode) {
        const Tally& t = total[mode];
        std::printf("%s\t%s\t%ld\t%ld\t%ld\t%ld\t%ld\t%ld\t%.3f\n", in.c_str(), mode == 0 ? "all legal moves" : "the baseline player's best moves",
                    t.positions, t.moves, t.unsafe, t.lossIn3, t.positionsFired, t.positions - t.positionsAllSafe,
                    t.positions ? 1e3 * t.seconds / double(t.positions) : 0.0);
    }
    return 0;
}

// ---------------------------------------------------------------- play: self-play and matches

// Start positions for matches: the position after `plies` plies of a game between engine players.
int jobsMain(Args a) {
    long count = 100;
    int plies = 40, horizon = 0;
    uint64_t seed = 1;
    bool pairs = false;
    std::string player = "random", out, valuesPath, opt;
    while (a.next(opt)) {
        if (opt == "--count") count = std::atol(a.value(opt));
        else if (opt == "--plies") plies = std::atoi(a.value(opt));
        else if (opt == "--horizon") horizon = std::atoi(a.value(opt));
        else if (opt == "--seed") seed = std::strtoull(a.value(opt), nullptr, 10);
        else if (opt == "--player") player = a.value(opt);
        else if (opt == "--pairs") pairs = true;
        else if (opt == "--out") out = a.value(opt);
        else if (opt == "--values") valuesPath = a.value(opt);
        else {
            std::fprintf(stderr, "jobs: unknown option %s\n", opt.c_str());
            return 2;
        }
    }
    PieceValues values;
    const std::string err = values.load(valuesPath.empty() ? defaultValues() : valuesPath);
    if (!err.empty() || out.empty()) {
        std::fprintf(stderr, "%s\n", err.empty() ? "jobs: --out FILE is needed" : err.c_str());
        return 2;
    }
    std::unique_ptr<Player> p = makePlayer(player, &values);
    if (!p) {
        std::fprintf(stderr, "jobs: unknown player %s\n", player.c_str());
        return 2;
    }
    std::FILE* f = std::fopen(out.c_str(), "w");
    if (!f) {
        std::fprintf(stderr, "cannot write %s\n", out.c_str());
        return 1;
    }
    std::fprintf(f, "# %ld start positions after %d plies of %s against itself, seed %llu%s\n", count, plies, player.c_str(),
                 static_cast<unsigned long long>(seed), pairs ? ", each with both colours" : "");
    MoveList legal;
    uint32_t id = 0;
    long tries = 0;
    for (long k = 0; k < count; ++tries) {
        if (tries > 100 * count + 1000) {
            std::fprintf(stderr, "jobs: the games end before ply %d\n", plies);
            return 1;
        }
        Position start;
        loadSfen(kStartSfen, start);
        Game game(start);
        Rng rng(gameSeed(seed, tries));
        Job job;
        bool over = false;
        for (int ply = 0; ply < plies && !over; ++ply) {
            generateLegal(game.pos, legal);
            over = game.status(legal.size() ? 1 : 0).over;
            if (over) break;
            const int i = p->choose(game, legal, rng);
            const Move m = legal[size_t(i)];
            game.play(m, legal.capsOf(m));
            advanceContext(job.ctx, m, legal.capsOf(m));
        }
        generateLegal(game.pos, legal);
        if (over || game.status(legal.size() ? 1 : 0).over) continue;
        job.archiveId = uint32_t(k);
        job.horizon = uint32_t(horizon);
        job.sfen = toSfen(game.pos, job.ctx.ply + 1);
        for (int colour = 0; colour < (pairs ? 2 : 1); ++colour) {
            job.id = id++;
            job.senteAgent = uint8_t(colour);
            std::fprintf(f, "%s\n", jobLine(job).c_str());
        }
        ++k;
    }
    std::fclose(f);
    std::printf("%u jobs written to %s\n", id, out.c_str());
    return 0;
}

int playMain(Args a) {
    WorkerOptions w;
    w.threads = int(std::thread::hardware_concurrency());
    SearchParams sp;
    int fastM = 4, fastN = 8, horizon = 0;
    float fullProb = 1;
    long games = 0;
    bool alternate = false, bMatch = false;
    int bRepetition = -1;
    std::string agentName[2] = {"net", "net"}, jobsPath, server, standIn, csv, valuesPath, opt;
    std::string tablePath = "engine/data/bare_royals.tkbr";
    BareRoyalTable table;
    while (a.next(opt)) {
        if (opt == "--jobs") jobsPath = a.value(opt);
        else if (opt == "--games") games = std::atol(a.value(opt));
        else if (opt == "--alternate") alternate = true;
        else if (opt == "--horizon") horizon = std::atoi(a.value(opt));
        else if (opt == "--out") w.recordPrefix = a.value(opt);
        else if (opt == "--csv") csv = a.value(opt);
        else if (opt == "--server") server = a.value(opt);
        else if (opt == "--stand-in") standIn = a.value(opt);
        else if (opt == "--a") agentName[0] = a.value(opt);
        else if (opt == "--b") agentName[1] = a.value(opt);
        else if (opt == "--m") sp.m = std::atoi(a.value(opt));
        else if (opt == "--n") sp.n = std::atoi(a.value(opt));
        else if (opt == "--fast-m") fastM = std::atoi(a.value(opt));
        else if (opt == "--fast-n") fastN = std::atoi(a.value(opt));
        else if (opt == "--full-prob") fullProb = float(std::atof(a.value(opt)));
        else if (opt == "--gumbel") sp.gumbelScale = float(std::atof(a.value(opt)));
        else if (opt == "--c-visit") sp.cVisit = float(std::atof(a.value(opt)));
        else if (opt == "--c-scale") sp.cScale = float(std::atof(a.value(opt)));
        else if (opt == "--root-test") sp.rootTest = std::atoi(a.value(opt)) != 0;
        else if (opt == "--root-wins") sp.rootWins = std::atoi(a.value(opt)) != 0;
        else if (opt == "--prior-boost") sp.priorBoost = float(std::atof(a.value(opt)));
        else if (opt == "--material-blend") sp.materialBlend = float(std::atof(a.value(opt)));
        else if (opt == "--material-scale") sp.materialScale = float(std::atof(a.value(opt)));
        else if (opt == "--material-flat") sp.materialFlat = std::atoi(a.value(opt)) != 0;
        else if (opt == "--root-temp") sp.rootPriorTemp = float(std::atof(a.value(opt)));
        else if (opt == "--sample-improved") sp.sampleFromImproved = std::atoi(a.value(opt)) != 0;
        else if (opt == "--match") {
            // The settings of a match: no noise, every move searched in full, no aids.
            sp.gumbelScale = 0;
            fullProb = 1;
            sp.priorBoost = sp.materialBlend = 0;
            sp.rootPriorTemp = 1;
            sp.sampleFromImproved = false;
        }
        else if (opt == "--limit") w.moveLimit = std::atoi(a.value(opt));
        else if (opt == "--bare-royals-end") w.endAtBareRoyals = true;       // a training option, not a rule
        else if (opt == "--bare-royals-table") tablePath = a.value(opt);
        else if (opt == "--no-final-search") w.finalSearch = false;
        else if (opt == "--fast-detail") w.recordFastDetail = true;
        else if (opt == "--even-visits") sp.evenVisits = std::atoi(a.value(opt));    // a measurement, not a search
        // a test, off by default: the bonus for the nearer win (SearchParams::nearSlope)
        else if (opt == "--near-slope") sp.nearSlope = float(std::atof(a.value(opt)));
        else if (opt == "--near-cap") sp.nearCap = float(std::atof(a.value(opt)));
        else if (opt == "--near-threshold") sp.nearThreshold = float(std::atof(a.value(opt)));
        else if (opt == "--near-win") sp.nearWin = float(std::atof(a.value(opt)));
        // repetition in the tree (SearchParams::repetition): 1 the claim of a fourth occurrence, 2 also a
        // position that has occurred before counts as its fourth occurrence. --b-repetition: of agent b alone
        else if (opt == "--repetition") sp.repetition = std::atoi(a.value(opt));
        else if (opt == "--b-repetition") bRepetition = std::atoi(a.value(opt));
        // a test for self-play (SearchParams::repetitionCost): a draw by repetition is worth -C in the search to the side that completes it
        else if (opt == "--repetition-cost") sp.repetitionCost = float(std::atof(a.value(opt)));
        // training options for the opening of the episodes from the initial position (WorkerOptions::openGumbel, openPriorPlies)
        else if (opt == "--mark-repetition") w.markRepetition = true;       // a measurement
        else if (opt == "--open-gumbel") w.openGumbel = float(std::atof(a.value(opt)));
        else if (opt == "--open-gumbel-plies") w.openGumbelPlies = std::atoi(a.value(opt));
        else if (opt == "--open-prior-plies") w.openPriorPlies = std::atoi(a.value(opt));
        else if (opt == "--trace-q") w.tracePath = a.value(opt);
        else if (opt == "--b-match") bMatch = true;
        else if (opt == "--threads") w.threads = std::atoi(a.value(opt));
        else if (opt == "--slots") w.slots = std::atoi(a.value(opt));
        else if (opt == "--seed") w.seed = std::strtoull(a.value(opt), nullptr, 10);
        else if (opt == "--values") valuesPath = a.value(opt);
        else {
            std::fprintf(stderr, "play: unknown option %s\n", opt.c_str());
            return 2;
        }
    }
    PieceValues values;
    const std::string err = values.load(valuesPath.empty() ? defaultValues() : valuesPath);
    if (!err.empty()) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return 2;
    }
    if (w.endAtBareRoyals) {
        std::string terr;
        if (!table.load(tablePath, &terr)) {
            std::fprintf(stderr, "play: the bare-royal table: %s (engine/scripts/run_bare_royals.sh writes it)\n", terr.c_str());
            return 2;
        }
        w.bareRoyalTable = &table;
    }
    bool network = false;
    for (int k = 0; k < 2; ++k) {
        AgentSpec& g = w.agent[k];
        g.params = sp;
        g.fastM = fastM;
        g.fastN = fastN;
        g.fullProb = fullProb;
        if (k == 1 && bMatch) {
            // Agent b plays as in a match whatever the options before say: the search's own settings,
            // no noise, every move in full, no aids. So a self-play search can meet a match player.
            g.params = SearchParams();
            g.params.gumbelScale = 0;
            g.fullProb = 1;
        }
        if (k == 1 && bRepetition >= 0) g.params.repetition = bRepetition;
        if (!parseAgent(agentName[k], g)) {      // "policy" sets n = 0
            std::fprintf(stderr, "play: unknown agent %s (net[:ID], policy[:ID], baseline, random, avoid, nomate)\n", agentName[k].c_str());
            return 2;
        }
        network |= g.kind == AgentKind::Search;
    }
    if ((jobsPath.empty()) == (games <= 0) || (network && server.empty() == standIn.empty())) {
        std::fprintf(stderr, "play: give --jobs FILE or --games N, and for a network agent --server HOST:PORT or --stand-in NAME\n");
        return 2;
    }
    std::vector<Job> jobs;
    if (!jobsPath.empty()) {
        const std::string jerr = readJobs(jobsPath, jobs);
        if (!jerr.empty()) {
            std::fprintf(stderr, "%s\n", jerr.c_str());
            return 2;
        }
    } else {
        for (long k = 0; k < games; ++k) {
            Job j;
            j.id = uint32_t(k);
            j.horizon = uint32_t(horizon);
            j.senteAgent = uint8_t(alternate ? k & 1 : 0);
            jobs.push_back(j);
        }
    }
    std::vector<GameSummary> sum;
    WorkerTotals t;
    const EvaluatorFactory make = server.empty() ? standInEvaluator(standIn.empty() ? "uniform" : standIn) : socketEvaluator(server, values);
    const std::string werr = runWorker(w, values, jobs, make, sum, &t);
    if (!werr.empty()) {
        std::fprintf(stderr, "play: %s\n", werr.c_str());
        return 1;
    }
    if (!csv.empty()) {
        std::FILE* f = std::fopen(csv.c_str(), "w");
        if (!f) {
            std::fprintf(stderr, "cannot write %s\n", csv.c_str());
            return 1;
        }
        std::fprintf(f, "job,sente_agent,end,winner,plies,searches,full,win1,win3,all_lose,root_tested,root_fired,evaluations\n");
        for (const GameSummary& g : sum)
            std::fprintf(f, "%u,%d,%s,%d,%u,%u,%u,%u,%u,%u,%u,%u,%llu\n", g.job, int(g.senteAgent), episodeEndName(g.end), g.winner, g.plies,
                         g.searches, g.full, g.byKind[1], g.byKind[2], g.byKind[3], g.rootTested, g.rootFired,
                         static_cast<unsigned long long>(g.evaluations));
        std::fclose(f);
    }
    // Results for agent a.
    long ends[9] = {0}, wdl[2][3] = {{0, 0, 0}, {0, 0, 0}};      // by the colour of a: win, no winner, loss
    for (const GameSummary& g : sum) {
        ++ends[int(g.end)];
        const int colour = g.senteAgent == 0 ? 0 : 1;                  // 0: a played Sente
        const int aSide = colour == 0 ? 0 : 1;
        ++wdl[colour][g.winner < 0 ? 1 : g.winner == aSide ? 0 : 2];
    }
    std::printf("%llu games, %llu plies, %.1f s: %.0f plies/s", static_cast<unsigned long long>(t.games),
                static_cast<unsigned long long>(t.plies), t.seconds, double(t.plies) / std::max(t.seconds, 1e-9));
    if (t.searches)
        std::printf("; %llu searches, %llu evaluations (%.0f/s) in %llu frames (%.1f positions each)",
                    static_cast<unsigned long long>(t.searches), static_cast<unsigned long long>(t.evaluations),
                    double(t.evaluations) / std::max(t.seconds, 1e-9), static_cast<unsigned long long>(t.frames),
                    double(t.evaluations) / double(std::max<uint64_t>(t.frames, 1)));
    std::printf("\nends:");
    for (int e = 0; e < 9; ++e)
        if (ends[e]) std::printf(" %s %ld", episodeEndName(EpisodeEnd(e)), ends[e]);
    std::printf("\n");
    if (t.rootTested)
        std::printf("root test: %llu moves tested, %llu removed (%.2f %%)\n", static_cast<unsigned long long>(t.rootTested),
                    static_cast<unsigned long long>(t.rootFired), 100.0 * double(t.rootFired) / double(t.rootTested));
    const long n = long(sum.size()), wins = wdl[0][0] + wdl[1][0], none = wdl[0][1] + wdl[1][1], losses = wdl[0][2] + wdl[1][2];
    const double score = (double(wins) + 0.5 * double(none)) / double(std::max(n, 1L));
    const double var = (double(wins) * (1 - score) * (1 - score) + double(none) * (0.5 - score) * (0.5 - score) +
                        double(losses) * score * score) / double(std::max(n, 1L));
    std::printf("%s against %s: %ld won, %ld without winner, %ld lost; score %.1f %% +- %.1f (95 %%)\n", agentName[0].c_str(),
                agentName[1].c_str(), wins, none, losses, 100 * score, 196 * std::sqrt(var / double(std::max(n, 1L))));
    std::printf("  as Sente: %ld / %ld / %ld, as Gote: %ld / %ld / %ld\n", wdl[0][0], wdl[0][1], wdl[0][2], wdl[1][0], wdl[1][1], wdl[1][2]);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    initTables();
    if (argc < 2) {
        std::fprintf(stderr,
                     "usage: tk-az mobility [--games N] [--every K] [--seed S] [--player NAME] [--limit L] [--threads T]\n"
                     "       tk-az match [--a NAME] [--b NAME] [--games N] [--first K] [--seed S] [--limit L] [--threads T]\n"
                     "                   [--csv FILE] [--records FILE] [--values FILE]\n"
                     "       tk-az samples --out FILE [--a NAME] [--b NAME] [--games N] [--first K] [--seed S] [--limit L]\n"
                     "                     [--rate R] [--tail T] [--tail-rate R] [--tactics] [--threads T] [--values FILE]\n"
                     "       tk-az roottest --samples FILE [--moves K] [--limit N] [--threads T] [--seed S] [--values FILE]\n"
                     "       tk-az jobs --out FILE [--count N] [--plies P] [--player NAME] [--pairs] [--horizon H] [--seed S]\n"
                     "       tk-az play (--jobs FILE | --games N [--alternate] [--horizon H]) [--a AGENT] [--b AGENT]\n"
                     "                  (--server HOST:PORT | --stand-in uniform|hash) [--out PREFIX] [--csv FILE] [--match]\n"
                     "                  [--m 16] [--n 64] [--fast-m 4] [--fast-n 8] [--full-prob 1] [--gumbel 1] [--c-visit 50]\n"
                     "                  [--c-scale 1] [--root-test 1] [--root-wins 1] [--prior-boost 0] [--material-blend 0]\n"
                     "                  [--material-scale 0.1] [--material-flat 0] [--root-temp 1] [--sample-improved 0] [--limit L]\n"
                     "                  [--bare-royals-end [--bare-royals-table FILE]] [--no-final-search] [--fast-detail]\n"
                     "                  [--b-match] [--even-visits K --trace-q FILE] [--threads T] [--slots G] [--seed S]\n"
                     "                  [--near-slope X --near-cap X --near-threshold X --near-win X]   (a test: the bonus for the nearer win)\n"
                     "                  [--repetition 0|1|2] [--b-repetition 0|1|2]   (repetition in the tree; of agent b alone)\n"
                     "                  [--repetition-cost C]   (a test for self-play: a draw by repetition is worth -C in the search to the side that completes it)\n"
                     "                  [--open-gumbel X --open-gumbel-plies K] [--open-prior-plies K]   (training options: the opening of the episodes from the initial position)\n"
                     "                  [--mark-repetition]   (a measurement: the record marks the plies at which the mover could complete a fourth occurrence)\n"
                     "players: random, avoid, nomate, baseline\n"
                     "agents: net[:ID] (the network with the search), policy[:ID] (the network's policy alone), or a player\n");
        return 2;
    }
    const std::string cmd = argv[1];
    Args a{argc - 2, argv + 2};
    if (cmd == "mobility") return mobilityMain(a);
    if (cmd == "match") return matchMain(a);
    if (cmd == "samples") return samplesMain(a);
    if (cmd == "roottest") return rootTestMain(a);
    if (cmd == "jobs") return jobsMain(a);
    if (cmd == "play") return playMain(a);
    std::fprintf(stderr, "tk-az: unknown command %s\n", cmd.c_str());
    return 2;
}
