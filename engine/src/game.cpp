// Game state: the end conditions of spec 6.
#include "taikyoku.h"

namespace tk {

std::string Status::text() const {
    if (!over) return "ongoing";
    if (winner < 0) return "draw repetition";
    std::string s = winner == SENTE ? "sente_wins " : "gote_wins ";
    switch (reason) {
        case EndReason::RoyalsCaptured: return s + "royals_captured";
        case EndReason::NoLegalMove: return s + "no_legal_move";
        case EndReason::PerpetualCheck: return s + "perpetual_check";
        default: return s + "?";
    }
}

Status Game::status(int hasMove) const {
    const Side x = pos.stm;
    // 1. A side without royals has lost.
    if (pos.royals[x] == 0) return Status{true, other(x), EndReason::RoyalsCaptured};
    if (pos.royals[other(x)] == 0) return Status{true, x, EndReason::RoyalsCaptured};
    // 2. Fourth occurrence of the position (board and side to move).
    auto it = seen_.find(pos.hash);
    if (it != seen_.end() && it->second.count >= 3) {
        bool all[2] = {true, true};
        for (size_t i = size_t(it->second.first); i < hist_.size(); ++i)
            if (!hist_[i].gaveCheck) all[hist_[i].mover] = false;
        if (all[SENTE] && all[GOTE]) return Status{true, -1, EndReason::MutualPerpetualDraw};
        if (all[SENTE]) return Status{true, GOTE, EndReason::PerpetualCheck};
        if (all[GOTE]) return Status{true, SENTE, EndReason::PerpetualCheck};
        return Status{true, -1, EndReason::RepetitionDraw};
    }
    // 3. The side to move has no legal move.
    if (hasMove < 0) hasMove = hasAnyMove(pos) ? 1 : 0;
    if (!hasMove) return Status{true, other(x), EndReason::NoLegalMove};
    return Status{};
}

void Game::play(const Move& m, const Sq* caps) {
    const Side mover = pos.stm;
    Seen& seen = seen_[pos.hash];
    if (seen.count == 0) seen.first = int(hist_.size());
    ++seen.count;
    hist_.push_back(Hist{pos.hash, uint8_t(mover), false});
    Undo u;
    makeMove(pos, m, caps, u);
    // A move gives check if the opponent is in check after it (spec 6).
    hist_.back().gaveCheck = canCaptureAllRoyals(pos, mover);
}

int Game::occurrencesAfter(const Move& m, const Sq* caps) {
    Undo u;
    makeMove(pos, m, caps, u);
    auto it = seen_.find(pos.hash);
    const int n = it == seen_.end() ? 0 : it->second.count;
    unmakeMove(pos, u);
    return n;
}

}  // namespace tk
