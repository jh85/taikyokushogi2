// Game state: the end conditions of spec 6.
#include "taikyoku.h"

#include <bit>
#include <cstring>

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

bool Game::sameAsKept(const Position& p, int32_t i) const {
    ++comparisons_;
    if (kept_[size_t(i)].stm != uint8_t(p.stm)) return false;
    if (p.pieces[SENTE] + p.pieces[GOTE] != perPosition_) return false;
    // Both positions have perPosition_ pieces. If every piece of the kept one stands on the same
    // square in `p`, the boards are equal.
    const uint32_t* e = packed_.data() + size_t(i) * size_t(perPosition_);
    for (int k = 0; k < perPosition_; ++k)
        if (p.board[e[k] >> 16] != Piece(e[k] & 0xFFFF)) return false;
    return true;
}

int Game::occurrences(const Position& p, int32_t* first) const {
    if (kept_.empty()) return 0;
    const auto it = last_.find(keyOf(p));
    if (it == last_.end()) return 0;
    int n = 0;
    for (int32_t i = it->second; i >= 0; i = kept_[size_t(i)].prev) {
        if (!sameAsKept(p, i)) continue;
        ++n;
        if (first) *first = i;   // the chain runs from the newest to the oldest
    }
    return n;
}

Status Game::status(int hasMove) const {
    const Side x = pos.stm;
    // 1. A side without royals has lost.
    if (pos.royals[x] == 0) return Status{true, other(x), EndReason::RoyalsCaptured};
    if (pos.royals[other(x)] == 0) return Status{true, x, EndReason::RoyalsCaptured};
    // 2. Fourth occurrence of the position (board and side to move).
    int32_t first = -1;
    if (occurrences(pos, &first) >= 3) {
        bool all[2] = {true, true};
        for (size_t i = size_t(first); i < kept_.size(); ++i)
            if (!kept_[i].gaveCheck) all[kept_[i].stm] = false;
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

Game::Seen Game::seen(const Position& p) const {
    Seen r;
    int32_t first = -1;
    r.count = occurrences(p, &first);
    for (size_t i = first < 0 ? kept_.size() : size_t(first); i < kept_.size(); ++i)
        if (!kept_[i].gaveCheck) r.allChecks[kept_[i].stm] = false;
    // The present position is not among the kept ones; no ply has been made from it.
    if (p.stm == pos.stm && p.pieces[SENTE] == pos.pieces[SENTE] && p.pieces[GOTE] == pos.pieces[GOTE] &&
        std::memcmp(p.board, pos.board, sizeof(p.board)) == 0)
        ++r.count;
    return r;
}

void Game::play(const Move& m, const Sq* caps) {
    const Side mover = pos.stm;
    const bool irreversible = m.ncap > 0 || m.promote;
    if (!irreversible) {
        // Keep the position before the ply.
        if (kept_.empty()) perPosition_ = pos.pieces[SENTE] + pos.pieces[GOTE];
        const uint64_t key = keyOf(pos);
        const int32_t index = int32_t(kept_.size());
        const auto [it, inserted] = last_.try_emplace(key, index);
        const int32_t prev = inserted ? -1 : it->second;
        it->second = index;
        kept_.push_back(Kept{key, prev, uint8_t(mover), false});
        for (int y = 0; y < N; ++y) {
            uint64_t bits = pos.occ[SENTE][y] | pos.occ[GOTE][y];
            while (bits) {
                const Sq s = makeSq(std::countr_zero(bits), y);
                bits &= bits - 1;
                packed_.push_back(uint32_t(s) << 16 | pos.board[s]);
            }
        }
    }
    Undo u;
    makeMove(pos, m, caps, u);
    ++plies_;
    // A move gives check if the opponent is in check after it (spec 6).
    lastGaveCheck_ = canCaptureAllRoyals(pos, mover);
    if (irreversible) {
        // No position up to here can occur again.
        if (!kept_.empty()) {
            kept_.clear();
            packed_.clear();
            last_.clear();
        }
    } else {
        kept_.back().gaveCheck = lastGaveCheck_;
    }
}

int Game::occurrencesAfter(const Move& m, const Sq* caps) {
    if (m.ncap > 0 || m.promote) return 0;
    Undo u;
    makeMove(pos, m, caps, u);
    const int n = occurrences(pos, nullptr);
    unmakeMove(pos, u);
    return n;
}

}  // namespace tk
