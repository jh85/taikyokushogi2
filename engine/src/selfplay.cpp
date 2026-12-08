// The game-length experiment: random player against random player, one game per thread.
#include "tools.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace tk {

int selfplayMain(int argc, char** argv) {
    long games = 100;
    long first = 0;
    uint64_t seed = 1;
    int threads = int(std::thread::hardware_concurrency());
    GameOptions gopt;
    PlayerOptions opt;
    std::string csvPath;
    for (int i = 0; i < argc; ++i) {
        const std::string a = argv[i];
        auto value = [&]() -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "selfplay: %s needs a value\n", a.c_str());
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--games") games = std::atol(value());
        else if (a == "--first") first = std::atol(value());
        else if (a == "--seed") seed = std::strtoull(value(), nullptr, 10);
        else if (a == "--threads") threads = std::atoi(value());
        else if (a == "--limit") gopt.limit = std::atoi(value());
        else if (a == "--adjudicate-bare-royals") gopt.adjudicateBareRoyals = true;
        else if (a == "--avoid") opt.avoidLoss = true;
        else if (a == "--no-mate") opt.mate = false;
        else if (a == "--csv") csvPath = value();
        else {
            std::fprintf(stderr, "selfplay: unknown option %s\n", a.c_str());
            return 2;
        }
    }
    if (threads < 1) threads = 1;
    std::FILE* csv = csvPath.empty() ? stdout : std::fopen(csvPath.c_str(), "w");
    if (!csv) {
        std::fprintf(stderr, "selfplay: cannot write %s\n", csvPath.c_str());
        return 1;
    }
    std::fprintf(csv, "game,seed,avoid_loss,limit,plies,end_reason,winner,win_in_1,win_in_3,mean_legal_moves,pieces_sente,pieces_gote,seconds,adjudicate_bare_royals\n");
    std::atomic<long> next{0}, done{0}, pliesDone{0};
    std::mutex mu;
    const auto t0 = std::chrono::steady_clock::now();
    auto worker = [&]() {
        while (true) {
            const long k = next.fetch_add(1);
            if (k >= games) return;
            const long index = first + k;
            // The seed of a game depends only on the base seed and the game's index.
            const uint64_t gameSeed = splitmix64(seed * 0x9E3779B97F4A7C15ULL + uint64_t(index));
            const GameRecord g = playGame(gameSeed, gopt, opt, false);
            std::lock_guard<std::mutex> lock(mu);
            std::fprintf(csv, "%ld,%llu,%d,%d,%d,%s,%s,%ld,%ld,%.1f,%d,%d,%.3f,%d\n", index, (unsigned long long)gameSeed,
                         opt.avoidLoss ? 1 : 0, gopt.limit, g.plies, endReasonName(g), winnerName(g), g.win1, g.win3,
                         g.plies ? double(g.legalMoves) / g.plies : 0.0, g.piecesLeft[SENTE], g.piecesLeft[GOTE], g.seconds,
                         gopt.adjudicateBareRoyals ? 1 : 0);
            std::fflush(csv);
            const long d = ++done;
            pliesDone += g.plies;
            if (d % 50 == 0 || d == games) {
                const double el = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
                std::fprintf(stderr, "%ld/%ld games, %.0f s, %.1f games/s, mean %.0f plies\n", d, games, el, d / el,
                             double(pliesDone.load()) / d);
            }
        }
    };
    std::vector<std::thread> pool;
    for (int t = 0; t < threads; ++t) pool.emplace_back(worker);
    for (auto& t : pool) t.join();
    if (csv != stdout) std::fclose(csv);
    return 0;
}

}  // namespace tk
