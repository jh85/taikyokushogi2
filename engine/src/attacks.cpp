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

}  // namespace tk
