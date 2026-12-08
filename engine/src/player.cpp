// The random player and one self-play game.
#include "tools.h"

#include <chrono>
#include <numeric>

namespace tk {

int chooseMove(Game& game, const MoveList& legal, Rng& rng, const PlayerOptions& opt, Choice* how) {
    Position& pos = game.pos;
    if (opt.mate) {
        int i = findWinIn1(pos, legal);
        if (i >= 0) {
            if (how) *how = Choice::WinIn1;
            return i;
        }
        // A win in 3 whose first move would complete a fourfold repetition is not played: that move
        // ends the game at once ("a move that does not itself lose"). The search itself ignores repetition.
        for (int start = 0; (i = findWinIn3(pos, legal, start)) >= 0; start = i + 1) {
            if (game.occurrencesAfter(legal[i], legal.capsOf(legal[i])) < 3) {
                if (how) *how = Choice::WinIn3;
                return i;
            }
        }
    }
    if (how) *how = Choice::Random;
    const size_t n = legal.size();
    if (opt.captureBias > 0 && double(rng.next() >> 11) * 0x1.0p-53 < opt.captureBias) {
        thread_local std::vector<uint32_t> captures;
        captures.clear();
        for (size_t i = 0; i < n; ++i)
            if (legal[i].ncap) captures.push_back(uint32_t(i));
        if (!captures.empty()) return int(captures[rng.below(captures.size())]);
    }
    if (!opt.avoidLoss) return int(rng.below(n));
    // Uniform over the moves after which the opponent has no win in 1; uniform over all moves if
    // there is none. Moves are drawn without replacement until one passes.
    thread_local std::vector<uint32_t> order;
    order.resize(n);
    std::iota(order.begin(), order.end(), 0u);
    const Side us = pos.stm;
    Undo u;
    for (size_t k = 0; k < n; ++k) {
        std::swap(order[k], order[k + rng.below(n - k)]);
        const Move& m = legal[order[k]];
        makeMove(pos, m, legal.capsOf(m), u);
        const bool loses = canCaptureAllRoyals(pos, other(us));
        unmakeMove(pos, u);
        if (!loses) return int(order[k]);
    }
    return int(order[0]);
}

GameRecord playGame(uint64_t seed, const GameOptions& gopt, const PlayerOptions& opt, bool recordMoves) {
    GameRecord rec;
    rec.seed = seed;
    Position start;
    loadSfen(gopt.startSfen.empty() ? std::string_view(kStartSfen) : std::string_view(gopt.startSfen), start);
    Game game(start);
    Rng rng(seed);
    MoveList legal;
    const auto t0 = std::chrono::steady_clock::now();
    while (true) {
        generateLegal(game.pos, legal);
        const Status st = game.status(legal.size() ? 1 : 0);
        if (st.over) {
            rec.status = st;
            break;
        }
        if (gopt.adjudicateBareRoyals && bareRoyals(game.pos)) {
            rec.adjudicated = true;
            break;
        }
        if (int(game.plies()) >= gopt.limit) {
            rec.hitLimit = true;
            break;
        }
        Choice how;
        const int i = chooseMove(game, legal, rng, opt, &how);
        if (how == Choice::WinIn1) ++rec.win1;
        if (how == Choice::WinIn3) ++rec.win3;
        rec.legalMoves += long(legal.size());
        if (recordMoves) rec.moves.push_back(moveString(legal[i]));
        game.play(legal[i], legal.capsOf(legal[i]));
    }
    rec.plies = int(game.plies());
    rec.piecesLeft[SENTE] = game.pos.pieces[SENTE];
    rec.piecesLeft[GOTE] = game.pos.pieces[GOTE];
    rec.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    rec.finalSfen = toSfen(game.pos, 1 + rec.plies);
    return rec;
}

const char* endReasonName(const GameRecord& g) {
    if (g.adjudicated) return "bare_royals_adjudicated";
    if (g.hitLimit) return "move_limit";
    switch (g.status.reason) {
        case EndReason::RoyalsCaptured: return "royals_captured";
        case EndReason::RepetitionDraw: return "repetition_draw";
        case EndReason::MutualPerpetualDraw: return "mutual_perpetual_check_draw";
        case EndReason::PerpetualCheck: return "perpetual_check_loss";
        case EndReason::NoLegalMove: return "no_legal_move";
        default: return "none";
    }
}

const char* winnerName(const GameRecord& g) {
    if (g.adjudicated) return "draw";
    if (g.hitLimit) return "none";
    return g.status.winner == SENTE ? "sente" : g.status.winner == GOTE ? "gote" : "draw";
}

int trainingValue(const GameRecord& g) {
    if (g.adjudicated || g.hitLimit) return 0;   // the move limit counts as a draw in training (R8)
    return g.status.winner == SENTE ? 1 : g.status.winner == GOTE ? -1 : 0;
}

}  // namespace tk
