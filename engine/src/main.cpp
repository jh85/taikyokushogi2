// Command line of the engine.
//
//   taikyoku-engine golden FILE            legal moves of every SFEN line, in the format of golden/README.md
//   taikyoku-engine strings FILE           every other valid move string with its canonical string
//   taikyoku-engine game FILE              replay games (SFEN line, then one move per line; blank line between games)
//   taikyoku-engine perft FILE DEPTH [T]   perft of the first SFEN line, with the count below every first move
//   taikyoku-engine verify FILE|- [DEPTH]  check a file of golden/ against the engine (perft up to DEPTH, default 3)
//   taikyoku-engine mate FILE [--slow]     win in 1 / win in 3 of every SFEN line
//   taikyoku-engine bench [FILE]           speed of move generation and perft (initial position, and FILE's SFENs)
//   taikyoku-engine genpos ...             SFENs sampled from random games
//   taikyoku-engine selfplay ...           the game-length experiment (CSV); move limit 10,000 plies unless --limit
//   taikyoku-engine replay SEED ...        one game of the experiment with all its moves
//
// The first four print exactly what the Lean executable `taikyoku` prints for the same command.
#include "tools.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <thread>
#include <vector>

using namespace tk;

namespace {

bool blank(const std::string& s) { return s.find_first_not_of(" \t\r\n") == std::string::npos; }

std::vector<std::string> readLines(const char* path) {
    std::ifstream in(path);
    if (!in) {
        std::fprintf(stderr, "cannot read %s\n", path);
        std::exit(1);
    }
    std::vector<std::string> out;
    std::string line;
    while (std::getline(in, line)) out.push_back(line);
    return out;
}

void printLines(const std::vector<std::string>& lines) {
    for (const std::string& l : lines) {
        std::fwrite(l.data(), 1, l.size(), stdout);
        std::fputc('\n', stdout);
    }
}

double seconds(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

int cmdPerft(const char* path, int depth, int threads) {
    const std::vector<std::string> lines = readLines(path);
    Position pos;
    if (lines.empty() || !loadSfen(lines[0], pos).empty()) {
        std::fprintf(stderr, "perft: cannot read the position\n");
        return 1;
    }
    std::printf("sfen %s\n", lines[0].c_str());
    for (int d = 1; d < depth; ++d) std::printf("perft %d %llu\n", d, (unsigned long long)perft(pos, d));
    if (depth < 1) return 0;
    MoveList legal;
    generateLegal(pos, legal);
    std::vector<std::pair<std::string, size_t>> order;
    for (size_t i = 0; i < legal.size(); ++i) order.emplace_back(moveString(legal[i]), i);
    std::sort(order.begin(), order.end());
    std::vector<uint64_t> counts(order.size());
    std::atomic<size_t> next{0};
    auto worker = [&]() {
        Position p = pos;
        Undo u;
        while (true) {
            const size_t k = next.fetch_add(1);
            if (k >= order.size()) return;
            const Move& m = legal[order[k].second];
            makeMove(p, m, legal.capsOf(m), u);
            counts[k] = perft(p, depth - 1);
            unmakeMove(p, u);
        }
    };
    std::vector<std::thread> pool;
    for (int t = 0; t < std::max(1, threads); ++t) pool.emplace_back(worker);
    for (auto& t : pool) t.join();
    uint64_t total = 0;
    for (uint64_t c : counts) total += c;
    std::printf("perft %d %llu\n", depth, (unsigned long long)total);
    for (size_t k = 0; k < order.size(); ++k)
        std::printf("divide %d %s %llu\n", depth, order[k].first.c_str(), (unsigned long long)counts[k]);
    return 0;
}

int cmdMate(const char* path, bool slow) {
    int bad = 0;
    for (const std::string& line : readLines(path)) {
        if (blank(line) || line[0] == '#') continue;
        Position pos;
        const std::string err = loadSfen(line, pos);
        std::printf("sfen %s\n", line.c_str());
        if (!err.empty()) {
            std::printf("error %s\n", err.c_str());
            continue;
        }
        MoveList legal;
        generateLegal(pos, legal);
        const int w1 = findWinIn1(pos, legal);
        const int w3 = w1 >= 0 ? -1 : findWinIn3(pos, legal);
        std::printf("win1 %s\n", w1 >= 0 ? moveString(legal[w1]).c_str() : "-");
        std::printf("win3 %s\n", w3 >= 0 ? moveString(legal[w3]).c_str() : "-");
        if (slow && w1 < 0) {
            const int ref = findWinIn3Slow(pos, legal);
            if (ref != w3) {
                ++bad;
                std::printf("MISMATCH slow search: %s\n", ref >= 0 ? moveString(legal[ref]).c_str() : "-");
            }
        }
    }
    return bad ? 1 : 0;
}

void benchPosition(const std::string& name, const std::string& sfen, int perftDepth) {
    Position pos;
    if (!loadSfen(sfen, pos).empty()) return;
    MoveList legal;
    generateLegal(pos, legal);
    const size_t n = legal.size();
    // move generation
    long reps = 0;
    auto t0 = std::chrono::steady_clock::now();
    double el = 0;
    do {
        for (int i = 0; i < 200; ++i) generateLegal(pos, legal);
        reps += 200;
        el = seconds(t0);
    } while (el < 1.0);
    const double genPerSec = reps / el;
    // check detection
    long creps = 0;
    t0 = std::chrono::steady_clock::now();
    volatile bool sink = false;
    do {
        for (int i = 0; i < 2000; ++i) sink = sink ^ canCaptureAllRoyals(pos, SENTE) ^ canCaptureAllRoyals(pos, GOTE);
        creps += 4000;
        el = seconds(t0);
    } while (el < 0.3);
    const double checkNs = el / creps * 1e9;
    // perft, repeated until it has run for half a second
    t0 = std::chrono::steady_clock::now();
    uint64_t nodes = 0, total = 0;
    double pt = 0;
    do {
        nodes = perft(pos, perftDepth);
        total += nodes;
        pt = seconds(t0);
    } while (pt < 0.5);
    // win in 3
    t0 = std::chrono::steady_clock::now();
    generateLegal(pos, legal);
    const int w3 = findWinIn3(pos, legal);
    const double mt = seconds(t0);
    std::printf("| %s | %d | %zu | %.0f | %.1f | %.0f | %d | %llu | %.1f | %.2f | %s |\n", name.c_str(),
                pos.pieces[0] + pos.pieces[1], n, genPerSec, genPerSec * n / 1e6, checkNs, perftDepth,
                (unsigned long long)nodes, total / pt / 1e6, mt * 1e3, w3 >= 0 ? "yes" : "no");
    std::fflush(stdout);
}

int cmdBench(int argc, char** argv) {
    std::printf("| position | pieces | legal moves | positions/s | M moves/s | check test (ns) | perft depth | "
                "perft nodes | M nodes/s | win-in-3 search (ms) | win in 3 |\n");
    std::printf("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n");
    benchPosition("initial", kStartSfen, 3);
    if (argc >= 1) {
        const std::vector<std::string> lines = readLines(argv[0]);
        int k = 0;
        for (const std::string& line : lines) {
            if (blank(line) || line[0] == '#') continue;
            std::string name = "position " + std::to_string(++k), sfen = line;
            const size_t tab = line.find('\t');
            if (tab != std::string::npos) {
                name = line.substr(0, tab);
                sfen = line.substr(tab + 1);
            }
            benchPosition(name, sfen, 2);
        }
    }
    return 0;
}

int cmdGenpos(int argc, char** argv) {
    long games = 10;
    int every = 20, maxPlies = 2000;
    uint64_t seed = 1;
    PlayerOptions opt;
    opt.mate = false;
    for (int i = 0; i < argc; ++i) {
        const std::string a = argv[i];
        auto value = [&]() { return i + 1 < argc ? argv[++i] : "0"; };
        if (a == "--games") games = std::atol(value());
        else if (a == "--every") every = std::atoi(value());
        else if (a == "--max-plies") maxPlies = std::atoi(value());
        else if (a == "--seed") seed = std::strtoull(value(), nullptr, 10);
        else if (a == "--mate") opt.mate = true;
        else if (a == "--capture-bias") opt.captureBias = std::atof(value());
        else {
            std::fprintf(stderr, "genpos: unknown option %s\n", a.c_str());
            return 2;
        }
    }
    for (long g = 0; g < games; ++g) {
        Position start;
        loadSfen(kStartSfen, start);
        Game game(start);
        Rng rng(splitmix64(seed * 0x9E3779B97F4A7C15ULL + uint64_t(g)));
        const int offset = int(rng.below(uint64_t(every)));
        MoveList legal;
        for (int ply = 0; ply < maxPlies; ++ply) {
            generateLegal(game.pos, legal);
            if (game.status(legal.size() ? 1 : 0).over) break;
            if (ply % every == offset) std::printf("%s\n", toSfen(game.pos, ply + 1).c_str());
            const int i = chooseMove(game, legal, rng, opt);
            game.play(legal[i], legal.capsOf(legal[i]));
        }
    }
    return 0;
}

int cmdReplay(int argc, char** argv) {
    if (argc < 1) return 2;
    const uint64_t gameSeed = std::strtoull(argv[0], nullptr, 10);
    GameOptions gopt;
    PlayerOptions opt;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--avoid") opt.avoidLoss = true;
        else if (a == "--adjudicate-bare-royals") gopt.adjudicateBareRoyals = true;
        else if (a == "--limit" && i + 1 < argc) gopt.limit = std::atoi(argv[++i]);
        else {
            std::fprintf(stderr, "replay: unknown option %s\n", a.c_str());
            return 2;
        }
    }
    const GameRecord g = playGame(gameSeed, gopt, opt, true);
    // The format `taikyoku game` reads: the starting SFEN, then one move per line.
    std::printf("%s\n", kStartSfen);
    for (const std::string& m : g.moves) std::printf("%s\n", m.c_str());
    std::fprintf(stderr, "seed %llu: %d plies, %s, winner %s, final %s\n", (unsigned long long)gameSeed, g.plies,
                 endReasonName(g), winnerName(g), g.finalSfen.c_str());
    return 0;
}

int usage() {
    std::fprintf(stderr,
                 "usage: taikyoku-engine golden|strings|game FILE\n"
                 "       taikyoku-engine perft FILE DEPTH [THREADS]\n"
                 "       taikyoku-engine verify FILE|- [MAX_PERFT_DEPTH]\n"
                 "       taikyoku-engine mate FILE [--slow]\n"
                 "       taikyoku-engine bench [FILE]\n"
                 "       taikyoku-engine genpos [--games N] [--every K] [--max-plies P] [--seed S] [--mate] [--capture-bias X]\n"
                 "       taikyoku-engine selfplay [--games N] [--first K] [--seed S] [--threads T] [--limit L] [--avoid]\n"
                 "                                [--adjudicate-bare-royals] [--no-mate] [--csv FILE]\n"
                 "       taikyoku-engine replay GAME_SEED [--avoid] [--adjudicate-bare-royals] [--limit L]\n");
    return 2;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return usage();
    const std::string cmd = argv[1];
    static char outbuf[1 << 20];
    std::setvbuf(stdout, outbuf, _IOFBF, sizeof(outbuf));
    if ((cmd == "golden" || cmd == "strings") && argc == 3) {
        for (const std::string& line : readLines(argv[2])) {
            if (blank(line)) continue;
            printLines(cmd == "golden" ? goldenBlock(line) : stringsBlock(line));
        }
        return 0;
    }
    if (cmd == "game" && argc == 3) {
        std::vector<std::string> block;
        std::vector<std::string> lines = readLines(argv[2]);
        lines.push_back("");
        for (const std::string& line : lines) {
            if (!blank(line)) {
                block.push_back(line);
                continue;
            }
            if (block.empty()) continue;
            printLines(gameBlock(block));
            std::fputc('\n', stdout);
            block.clear();
        }
        return 0;
    }
    if (cmd == "perft" && argc >= 4) return cmdPerft(argv[2], std::atoi(argv[3]), argc >= 5 ? std::atoi(argv[4]) : 1);
    if (cmd == "verify" && argc >= 3) {
        const int depth = argc >= 4 ? std::atoi(argv[3]) : 3;
        VerifyResult r;
        if (std::strcmp(argv[2], "-") == 0) {
            std::ios::sync_with_stdio(false);
            r = verifyGolden(std::cin, depth, stderr);
        } else {
            std::ifstream in(argv[2]);
            if (!in) {
                std::fprintf(stderr, "cannot read %s\n", argv[2]);
                return 1;
            }
            r = verifyGolden(in, depth, stderr);
        }
        std::printf("positions %ld, moves %ld, alias strings %ld, rejected strings %ld, games %ld, plies %ld, "
                    "sfen strings %ld, perft lines %ld, mismatches %ld\n",
                    r.positions, r.moves, r.aliases, r.rejects, r.games, r.plies, r.sfens, r.perfts, r.mismatches);
        return r.mismatches ? 1 : 0;
    }
    if (cmd == "mate" && argc >= 3) return cmdMate(argv[2], argc >= 4 && std::strcmp(argv[3], "--slow") == 0);
    if (cmd == "bench") return cmdBench(argc - 2, argv + 2);
    if (cmd == "genpos") return cmdGenpos(argc - 2, argv + 2);
    if (cmd == "selfplay") return selfplayMain(argc - 2, argv + 2);
    if (cmd == "replay") return cmdReplay(argc - 2, argv + 2);
    return usage();
}
