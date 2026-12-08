// Win in 1 and win in 3 under capture-the-royals rules.
//
//   win in 1: a legal move that captures all of the opponent's remaining royals.
//   win in 3: a legal move m, not itself a win in 1, such that every legal reply of the opponent is
//             followed by a win in 1 for us. If the opponent has no legal reply, m wins as well
//             (the side without a legal move loses). A reply that captures all of our royals
//             refutes m.
//
// Repetition is ignored: the search looks at positions, not at the history of the game.
//
// "We have a win in 1" is the same as "the opponent is in check" (spec 6), so the search is:
// for every move m, look for one reply after which the opponent is not in check (or we have no
// royal left). Almost every m is refuted by the first reply tried, which keeps the search cheap.
#include "movegen_impl.h"

#include <bit>

namespace tk {

int findWinIn1(const Position& pos, const MoveList& legal) {
    const Side them = other(pos.stm);
    const int nr = pos.royals[them];
    if (nr == 0 || !canCaptureAllRoyals(pos, pos.stm)) return -1;
    for (size_t i = 0; i < legal.size(); ++i) {
        const Move& m = legal[i];
        if (m.ncap >= nr && royalsAmong(pos, them, legal.capsOf(m), m.ncap) == nr) return int(i);
    }
    return -1;
}

namespace {

// What the search knows about the position before our move m, to test "can we capture all their
// royals" quickly after m and a reply.
struct Context {
    Side us;
    Sq royal = -1;            // their royal, if they have exactly one
    std::vector<Sq> near;     // our pieces that might reach `royal` from where they stand
    Sq moved = -1;            // where our piece landed with m
};

// After m and a reply: do we have a win in 1? (Do we have a royal, and can we capture all of theirs?)
bool weWin(const Position& pos, const Context& cx) {
    const Side us = cx.us, them = other(us);
    if (pos.royals[us] == 0) return false;
    // Fast path: they had one royal and it has not moved. Every piece of ours except the one that moved
    // stands where it stood before m, so only the pieces in `near`, and the moved piece, can reach it.
    if (cx.royal >= 0 && pos.royals[them] == 1 && (pos.royalOcc[them][sqY(cx.royal)] >> sqX(cx.royal) & 1)) {
        const Sq k = cx.royal;
        for (Sq s : cx.near) {
            const Piece p = pos.board[s];
            if (p && sideOf(p) == us && mayReach(p, s, k) && attacksRoyal(pos, s, k)) return true;
        }
        const Piece p = pos.board[cx.moved];
        return p && sideOf(p) == us && mayReach(p, cx.moved, k) && attacksRoyal(pos, cx.moved, k);
    }
    return canCaptureAllRoyals(pos, us);
}

// Receives the opponent's replies one by one and stops at the first after which we have no win in 1.
struct DefenceSink {
    static constexpr bool kDedup = false;   // a move seen twice is only tested twice
    Position& pos;
    const Context& cx;
    Piece p;
    const PieceInfo& pi;

    bool survives(Move& m, const Sq* caps, bool promote) {
        m.promote = promote;
        Undo u;
        makeMove(pos, m, caps, u);
        const bool lost = weWin(pos, cx);
        unmakeMove(pos, u);
        return !lost;
    }
    bool emit(Sq from, const Sq* land, int n, const Sq* caps, int ncap) {
        Move m;
        m.from = from;
        m.to = land[n - 1];
        m.nLand = uint8_t(n);
        m.ncap = uint8_t(ncap);
        if (pi.canPromote) {
            bool eligible = g_zone[pi.side][from];
            for (int i = 0; i < n; ++i) eligible |= g_zone[pi.side][land[i]];
            if (eligible) {
                if (!mustPromote(p, m.to) && survives(m, caps, false)) return true;
                return survives(m, caps, true);
            }
        }
        return survives(m, caps, false);
    }
};

bool pieceHasDefence(Position& pos, const Context& cx, Sq s) {
    const Piece p = pos.board[s];
    DefenceSink sink{pos, cx, p, g_info[p]};
    return genPiece(pos, s, sink);
}

// `pos`: the opponent is to move. `hint` is the square of the piece that defended last time.
bool hasDefence(Position& pos, const Context& cx, Sq& hint) {
    const Side them = pos.stm;
    if (hint >= 0 && pos.board[hint] && sideOf(pos.board[hint]) == them && pieceHasDefence(pos, cx, hint)) return true;
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.occ[them][y];
        while (bits) {
            const Sq s = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
            if (s == hint) continue;
            if (pieceHasDefence(pos, cx, s)) {
                hint = s;
                return true;
            }
        }
    }
    return false;
}

}  // namespace

int findWinIn3(Position& pos, const MoveList& legal, int start) {
    if (pos.gameOver()) return -1;
    const Side us = pos.stm, them = other(us);
    thread_local Context cx;
    cx.us = us;
    cx.royal = -1;
    cx.near.clear();
    if (pos.royals[them] == 1) {
        for (int y = 0; y < N; ++y)
            if (pos.royalOcc[them][y]) cx.royal = makeSq(std::countr_zero(pos.royalOcc[them][y]), y);
        for (int y = 0; y < N; ++y) {
            uint64_t bits = pos.occ[us][y];
            while (bits) {
                const Sq s = makeSq(std::countr_zero(bits), y);
                bits &= bits - 1;
                if (mayReach(pos.board[s], s, cx.royal)) cx.near.push_back(s);
            }
        }
    }
    Sq hint = -1;
    Undo u;
    for (size_t i = size_t(start); i < legal.size(); ++i) {
        const Move& m = legal[i];
        const Sq* caps = legal.capsOf(m);
        if (m.ncap && royalsAmong(pos, them, caps, m.ncap) == pos.royals[them]) continue;   // a win in 1
        cx.moved = m.to;
        makeMove(pos, m, caps, u);
        const bool defended = hasDefence(pos, cx, hint);
        unmakeMove(pos, u);
        if (!defended) return int(i);
    }
    return -1;
}

int findWinIn3Slow(Position& pos, const MoveList& legal, int start) {
    if (pos.gameOver()) return -1;
    const Side us = pos.stm, them = other(us);
    MoveList replies;
    Undo u, u2;
    for (size_t i = size_t(start); i < legal.size(); ++i) {
        const Move& m = legal[i];
        const Sq* caps = legal.capsOf(m);
        if (royalsAmong(pos, them, caps, m.ncap) == pos.royals[them]) continue;
        makeMove(pos, m, caps, u);
        generateLegal(pos, replies);
        bool allLose = true;
        for (const Move& r : replies.moves) {
            makeMove(pos, r, replies.capsOf(r), u2);
            const bool win1 = pos.royals[us] > 0 && canCaptureAllRoyalsSlow(pos, us);
            unmakeMove(pos, u2);
            if (!win1) {
                allLose = false;
                break;
            }
        }
        unmakeMove(pos, u);
        if (allLose) return int(i);
    }
    return -1;
}

}  // namespace tk
