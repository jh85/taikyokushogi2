// Attacks and defences: facts about a position for a search or an encoder. Not rules.
#include "movegen_impl.h"

#include <bit>

namespace tk {

namespace {

// Collects the friendly squares the generator reports for one piece.
struct DefenceSink {
    static constexpr bool kDedup = false;
    std::vector<Defence>& out;
    int32_t* slot;      // per square: index in `out` of the pair of the present piece, if >= base
    int32_t base;

    bool emit(Sq, const Sq*, int, const Sq*, int) const { return false; }
    void friendly(Sq from, Sq to, int jumped) {
        const int32_t i = slot[to];
        if (i >= base) {
            if (jumped < out[size_t(i)].jumped) out[size_t(i)].jumped = uint8_t(jumped);
            return;
        }
        slot[to] = int32_t(out.size());
        out.push_back(Defence{from, to, uint8_t(jumped)});
    }
};

template <class F>
void forEachPiece(const uint64_t* rows, F&& f) {
    for (int y = 0; y < N; ++y) {
        uint64_t bits = rows[y];
        while (bits) {
            const Sq s = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
            f(s);
        }
    }
}

bool attackedBy(const Position& pos, Side attacker, Sq k) {
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.occ[attacker][y];
        while (bits) {
            const Sq s = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
            if (mayReach(pos.board[s], s, k) && attacksRoyal(pos, s, k)) return true;
        }
    }
    return false;
}

}  // namespace

void generateDefences(const Position& pos, Side side, std::vector<Defence>& out) {
    out.clear();
    int32_t slot[NSQ];
    std::fill(slot, slot + NSQ, -1);
    forEachPiece(pos.occ[side], [&](Sq s) {
        DefenceSink sink{out, slot, int32_t(out.size())};
        genPiece(pos, s, sink);
    });
}

void generateDefencesSlow(const Position& pos, Side side, std::vector<Defence>& out) {
    out.clear();
    const Piece pawn = pieceFromToken(side == SENTE ? "pa" : "PA");   // a Pawn of the other side
    Position copy = pos;
    MoveList list;
    for (int s = 0; s < NSQ; ++s) {
        if (!pos.board[s] || sideOf(pos.board[s]) != side) continue;
        for (int t = 0; t < NSQ; ++t) {
            const Piece q = pos.board[t];
            if (t == s || !q || sideOf(q) != side) continue;
            copy.remove(Sq(t));
            copy.put(Sq(t), pawn);
            list.clear();
            generatePieceMoves(copy, Sq(s), list);
            bool captures = false;
            int jumped = -1;
            for (const Move& m : list.moves) {
                const Sq* c = list.capsOf(m);
                if (std::find(c, c + m.ncap, Sq(t)) == c + m.ncap) continue;
                captures = true;
                if (m.nLand == 1 && m.to == t && (jumped < 0 || m.ncap - 1 < jumped)) jumped = m.ncap - 1;
            }
            copy.remove(Sq(t));
            copy.put(Sq(t), q);
            if (captures) out.push_back(Defence{Sq(s), Sq(t), uint8_t(jumped < 0 ? 0 : jumped)});
        }
    }
}

int attackedRoyals(const Position& pos, Side victim, Sq* out) {
    int n = 0;
    forEachPiece(pos.royalOcc[victim], [&](Sq k) {
        if (!attackedBy(pos, other(victim), k)) return;
        if (out) out[n] = k;
        ++n;
    });
    return n;
}

int attackedRoyalsSlow(const Position& pos, Side victim, Sq* out) {
    bool hit[NSQ] = {};
    MoveList list;
    for (int s = 0; s < NSQ; ++s) {
        if (!pos.board[s] || sideOf(pos.board[s]) == victim) continue;
        list.clear();
        generatePieceMoves(pos, Sq(s), list);
        for (Sq c : list.caps) hit[c] = true;
    }
    int n = 0;
    for (int k = 0; k < NSQ; ++k) {
        const Piece p = pos.board[k];
        if (!hit[k] || !p || sideOf(p) != victim || !g_info[p].royal) continue;
        if (out) out[n] = Sq(k);
        ++n;
    }
    return n;
}

void RoyalWatch::reset(const Position& base, Side victim) {
    victim_ = victim;
    squares_.clear();
    attacked_.clear();
    begin_.clear();
    cand_.clear();
    attackedNow_ = 0;
    std::fill(slot_, slot_ + NSQ, int16_t(-1));
    const Side attacker = other(victim);
    forEachPiece(base.royalOcc[victim], [&](Sq k) {
        slot_[k] = int16_t(squares_.size());
        squares_.push_back(k);
        begin_.push_back(uint32_t(cand_.size()));
        bool hit = false;
        forEachPiece(base.occ[attacker], [&](Sq s) {
            if (!mayReach(base.board[s], s, k)) return;
            cand_.push_back(s);
            if (!hit && attacksRoyal(base, s, k)) hit = true;
        });
        attacked_.push_back(hit ? 1 : 0);
        attackedNow_ += hit ? 1 : 0;
    });
    begin_.push_back(uint32_t(cand_.size()));
}

int RoyalWatch::attackedIn(const Position& pos, Sq* out) const {
    const Side attacker = other(victim_);
    int n = 0;
    forEachPiece(pos.royalOcc[victim_], [&](Sq k) {
        bool hit = false;
        const int i = slot_[k];
        if (i >= 0) {
            // The other side's pieces have not moved: one that may reach this square now did so in the
            // base position. One that is no longer there was captured.
            for (uint32_t c = begin_[size_t(i)]; c < begin_[size_t(i) + 1] && !hit; ++c) {
                const Sq s = cand_[c];
                const Piece p = pos.board[s];
                hit = p && sideOf(p) == attacker && attacksRoyal(pos, s, k);
            }
        } else {
            hit = attackedBy(pos, attacker, k);   // a royal on a new square: it moved, or it was made by promotion
        }
        if (!hit) return;
        if (out) out[n] = k;
        ++n;
    });
    return n;
}

}  // namespace tk
