// tk-az: tools of the AlphaZero agent that need no network.
#include "players.h"
#include "samples.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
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
                     "players: random, avoid, nomate, baseline\n");
        return 2;
    }
    const std::string cmd = argv[1];
    Args a{argc - 2, argv + 2};
    if (cmd == "mobility") return mobilityMain(a);
    if (cmd == "match") return matchMain(a);
    if (cmd == "samples") return samplesMain(a);
    if (cmd == "roottest") return rootTestMain(a);
    std::fprintf(stderr, "tk-az: unknown command %s\n", cmd.c_str());
    return 2;
}
