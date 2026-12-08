// Move generation (spec 3 to 5, 7.5), check detection (spec 6) and perft.
#include "movegen_impl.h"

#include <algorithm>
#include <bit>
#include <cstring>

namespace tk {

int eagleSequences(bool diagForward, const char* const*& out);   // tables.cpp
void initMoveGenTables();

EagleSeq g_eagleSeq[2][40];
int g_eagleCount[2];
uint64_t g_reach[NPIECE][kReachWords];

namespace {

// ---------------------------------------------------------------- per-thread scratch

// Groups moves by resulting position (spec 7.5). Open addressing, emptied by raising `gen`.
struct ClassTable {
    struct Slot {
        uint64_t k0, k1;
        uint32_t idx;
        uint32_t gen;
    };
    std::vector<Slot> slots;
    uint32_t gen = 1;
    size_t used = 0;

    ClassTable() : slots(1024, Slot{0, 0, 0, 0}) {}
    void reset() {
        used = 0;
        if (++gen == 0) {
            for (Slot& s : slots) s.gen = 0;
            gen = 1;
        }
    }
    uint32_t* find(uint64_t k0, uint64_t k1, bool& inserted) {
        if (used * 2 >= slots.size()) grow();
        const size_t mask = slots.size() - 1;
        size_t i = size_t(splitmix64(k0 ^ (k1 * 0x9E3779B97F4A7C15ULL))) & mask;
        while (true) {
            Slot& s = slots[i];
            if (s.gen != gen) {
                s = Slot{k0, k1, 0, gen};
                ++used;
                inserted = true;
                return &s.idx;
            }
            if (s.k0 == k0 && s.k1 == k1) {
                inserted = false;
                return &s.idx;
            }
            i = (i + 1) & mask;
        }
    }
    void grow() {
        std::vector<Slot> old;
        old.swap(slots);
        slots.assign(old.size() * 2, Slot{0, 0, 0, 0});
        const size_t mask = slots.size() - 1;
        for (const Slot& s : old) {
            if (s.gen != gen) continue;
            size_t i = size_t(splitmix64(s.k0 ^ (s.k1 * 0x9E3779B97F4A7C15ULL))) & mask;
            while (slots[i].gen == gen) i = (i + 1) & mask;
            slots[i] = s;
        }
    }
};

struct Scratch {
    Stamps stamps;
    MoveList tmp;
    ClassTable perPiece, returning;
    std::vector<MoveList> perftLists;
};
thread_local Scratch t_scratch;

}  // namespace

Stamps& stamps() { return t_scratch.stamps; }

namespace {

// Appends the moves to a list, with the promotion choices of spec 4.
struct ListSink {
    static constexpr bool kDedup = true;
    MoveList& out;
    Piece p;
    const PieceInfo& pi;

    bool emit(Sq from, const Sq* land, int n, const Sq* caps, int ncap) {
        Move m;
        m.from = from;
        m.to = land[n - 1];
        for (int i = 0; i + 1 < n; ++i) m.mid[i] = land[i];
        m.nLand = uint8_t(n);
        m.promote = 0;
        m.ncap = uint8_t(ncap);
        m.cap = uint32_t(out.caps.size());
        out.caps.insert(out.caps.end(), caps, caps + ncap);
        if (pi.canPromote) {
            // A move can promote if one of its steps starts or ends in the zone: the start square or
            // any landing. Jumped squares, slid-over squares and the corner of a hook move do not count.
            bool eligible = g_zone[pi.side][from];
            for (int i = 0; i < n; ++i) eligible |= g_zone[pi.side][land[i]];
            if (eligible) {
                if (!mustPromote(p, m.to)) out.moves.push_back(m);
                m.promote = 1;
                out.moves.push_back(m);
                return false;
            }
        }
        out.moves.push_back(m);
        return false;
    }
};

struct AnySink {
    static constexpr bool kDedup = false;
    bool emit(Sq, const Sq*, int, const Sq*, int) const { return true; }
};

// Canonical order of spec 7.5: fewer landings first, then the string in ASCII order.
bool earlier(const Move& a, const Move& b) {
    if (a.nLand != b.nLand) return a.nLand < b.nLand;
    return moveString(a) < moveString(b);
}

}  // namespace

void initMoveGenTables() {
    for (int which = 0; which < 2; ++which) {
        const char* const* seqs = nullptr;
        const int n = eagleSequences(which == 1, seqs);
        g_eagleCount[which] = n;
        for (int i = 0; i < n; ++i) {
            EagleSeq& e = g_eagleSeq[which][i];
            e.len = uint8_t(std::strlen(seqs[i]));
            e.maxDist = 0;
            for (int k = 0; k < e.len; ++k) {
                e.dist[k] = uint8_t(seqs[i][k] - '0');
                e.maxDist = std::max(e.maxDist, e.dist[k]);
            }
        }
    }
    std::memset(g_reach, 0, sizeof(g_reach));
    for (int p = 1; p < NPIECE; ++p) {
        const PieceInfo& pi = g_info[p];
        auto ray = [&](int d, int limit) {
            for (int k = 1; k <= limit; ++k) setReach(Piece(p), k * kDx[d], k * kDy[d]);
        };
        for (int i = 0; i < pi.nSlide; ++i) ray(pi.slideDir[i], pi.slideLim[i]);
        for (int i = 0; i < pi.nFly; ++i) ray(pi.flyDir[i], N - 1);
        for (int i = 0; i < pi.nJump3; ++i) ray(pi.jump3Dir[i], N - 1);
        for (int i = 0; i < pi.nRange; ++i) ray(pi.rangeDir[i], N - 1);
        for (int i = 0; i < pi.nLeap; ++i) setReach(Piece(p), pi.leapDx[i], pi.leapDy[i]);
        for (int i = 0; i < pi.nHook; ++i) {
            const int d = pi.hookDir[i];
            for (int a = 1; a < N; ++a) {
                setReach(Piece(p), a * kDx[d], a * kDy[d]);
                for (int j = 0; j < 2; ++j) {
                    const int d2 = kPerp[d][j];
                    for (int c = 1; c < N; ++c) setReach(Piece(p), a * kDx[d] + c * kDx[d2], a * kDy[d] + c * kDy[d2]);
                }
            }
        }
        if (pi.lion)
            for (int dy = -2; dy <= 2; ++dy)
                for (int dx = -2; dx <= 2; ++dx)
                    if (dx || dy) setReach(Piece(p), dx, dy);
        if (pi.dove)
            for (int d = 4; d < 8; ++d) ray(d, 5);
        if (pi.eagle)
            for (int d = 0; d < 8; ++d) ray(d, 4);
    }
}

void generatePieceMoves(const Position& pos, Sq s, MoveList& out) {
    const Piece p = pos.board[s];
    ListSink sink{out, p, g_info[p]};
    genPiece(pos, s, sink);
}

bool hasAnyMove(const Position& pos) {
    AnySink sink;
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.occ[pos.stm][y];
        while (bits) {
            const int x = std::countr_zero(bits);
            bits &= bits - 1;
            if (genPiece(pos, makeSq(x, y), sink)) return true;
        }
    }
    return false;
}

// The legal moves of `side` in `pos`, as if it were to move.
static void generateLegalOf(const Position& pos, Side side, MoveList& out, std::vector<Alias>* aliases) {
    out.clear();
    if (aliases) aliases->clear();
    if (pos.gameOver()) return;
    Scratch& sc = t_scratch;
    bool anyMulti = false;
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.occ[side][y];
        while (bits) {
            const int x = std::countr_zero(bits);
            bits &= bits - 1;
            const Sq s = makeSq(x, y);
            const Piece p = pos.board[s];
            const PieceInfo& pi = g_info[p];
            if (!pi.multi) {
                // One landing per move: different strings give different positions, nothing to merge.
                ListSink sink{out, p, pi};
                genPiece(pos, s, sink);
                continue;
            }
            // Lion-move pieces and the Free eagle: several landing sequences can give the same position.
            // Two moves give the same position exactly if
            //   both return to their start square without promoting and empty the same squares
            //   (then the moving piece does not matter: decision G6), or
            //   they have the same start, end, promotion flag and emptied squares.
            if (!anyMulti) {
                sc.returning.reset();
                anyMulti = true;
            }
            sc.perPiece.reset();
            sc.tmp.clear();
            ListSink sink{sc.tmp, p, pi};
            genPiece(pos, s, sink);
            for (const Move& c : sc.tmp.moves) {
                const Sq* cc = sc.tmp.capsOf(c);
                auto append = [&]() {
                    Move m = c;
                    m.cap = uint32_t(out.caps.size());
                    out.caps.insert(out.caps.end(), cc, cc + c.ncap);
                    return m;
                };
                if (c.ncap > 4) {   // not produced by any kind in the data; kept as its own move
                    out.moves.push_back(append());
                    continue;
                }
                Sq sorted[4] = {0, 0, 0, 0};
                for (int i = 0; i < c.ncap; ++i) {   // insertion sort of at most 4 squares
                    int j = i;
                    for (; j > 0 && sorted[j - 1] > cc[i]; --j) sorted[j] = sorted[j - 1];
                    sorted[j] = cc[i];
                }
                uint64_t k1 = 0;
                for (int i = 0; i < c.ncap; ++i) k1 |= uint64_t(sorted[i] + 1) << (16 * i);
                const bool returning = c.to == c.from && !c.promote;
                const uint64_t k0 = returning ? 0 : (uint64_t(c.to) | uint64_t(c.promote) << 16);
                bool inserted;
                uint32_t* idx = (returning ? sc.returning : sc.perPiece).find(k0, k1, inserted);
                if (inserted) {
                    *idx = uint32_t(out.moves.size());
                    out.moves.push_back(append());
                } else if (earlier(c, out.moves[*idx])) {
                    if (aliases) aliases->push_back(Alias{out.moves[*idx], *idx});
                    out.moves[*idx] = append();
                } else if (aliases) {
                    aliases->push_back(Alias{c, *idx});
                }
            }
        }
    }
}

void generateLegal(const Position& pos, MoveList& out, std::vector<Alias>* aliases) {
    generateLegalOf(pos, pos.stm, out, aliases);
}

void generateLegalFor(const Position& pos, Side side, MoveList& out, std::vector<Alias>* aliases) {
    generateLegalOf(pos, side, out, aliases);
}

// Direction index of a step (sx, sy) with components in {-1, 0, 1}; -1 for (0, 0).
static const int8_t kDirOfStep[3][3] = {{4, 0, 5}, {2, -1, 3}, {6, 1, 7}};   // [sy + 1][sx + 1]

bool attacksRoyal(const Position& pos, Sq s, Sq k) {
    const Piece* b = pos.board;
    const PieceInfo& pi = g_info[b[s]];
    const int dx = sqX(k) - sqX(s), dy = sqY(k) - sqY(s);
    const int adx = dx < 0 ? -dx : dx, ady = dy < 0 ? -dy : dy;
    // lion move: a direct leap to any of the 24 squares within two
    if (pi.lion && adx <= 2 && ady <= 2) return true;
    for (int i = 0; i < pi.nLeap; ++i)
        if (pi.leapDx[i] == dx && pi.leapDy[i] == dy) return true;
    if (dx == 0 || dy == 0 || adx == ady) {
        // on a line: slide, flying slide, range capture, first leg of a hook move, Wooden dove
        const int n = adx > ady ? adx : ady;
        const int d = kDirOfStep[(dy > 0) - (dy < 0) + 1][(dx > 0) - (dx < 0) + 1];
        const int bit = 1 << d;
        if (pi.flyMask & bit) return true;
        // A royal is tier 4: a range capture takes it only directly, with nothing jumped before it.
        const bool clearPath = pi.slideLimDir[d] >= n || ((pi.rangeMask | pi.hookMask) & bit);
        const bool jump3 = pi.jump3Mask & bit;
        const bool dove = pi.dove && d >= 4 && n >= 4 && n <= 5;
        if (clearPath || jump3 || dove) {
            int between = 0, betweenFrom3 = 0;
            Sq t = s;
            for (int i = 1; i < n; ++i) {
                t = Sq(t + g_delta[d]);
                if (b[t]) {
                    ++between;
                    if (i >= 3) ++betweenFrom3;
                }
            }
            if (clearPath && between == 0) return true;
            if (jump3 && between <= 3) return true;
            // Wooden dove: over the 1st and 2nd square, then the 3rd (and 4th) must be empty
            if (dove && betweenFrom3 == 0) return true;
        }
    }
    // hook move with a corner: a >= 1 squares along d1 to an empty corner, then c >= 1 squares at right angles
    for (int m = pi.hookMask; m; m &= m - 1) {
        const int d1 = std::countr_zero(unsigned(m));
        const int diag = d1 >= 4 ? 2 : 1;
        const int a2 = dx * kDx[d1] + dy * kDy[d1];
        if (a2 < diag || a2 % diag) continue;
        const int a = a2 / diag;
        if (a > g_edge[d1][s]) continue;
        for (int j = 0; j < 2; ++j) {
            const int d2 = kPerp[d1][j];
            const int c2 = dx * kDx[d2] + dy * kDy[d2];
            if (c2 < diag || c2 % diag) continue;
            const int c = c2 / diag;
            bool ok = true;
            Sq t = s;
            for (int i = 0; i < a && ok; ++i) {
                t = Sq(t + g_delta[d1]);
                ok = b[t] == 0;
            }
            if (!ok) break;   // the first leg is blocked: the other side of the corner fails too
            for (int i = 1; i < c && ok; ++i) {
                t = Sq(t + g_delta[d2]);
                ok = b[t] == 0;
            }
            if (ok) return true;
        }
    }
    // Free eagle: its slides are covered above; the landing sequences go through the generator
    if (pi.eagle && adx <= 4 && ady <= 4) {
        AttackSink sink{&k, 1};
        return genPiece(pos, s, sink);
    }
    return false;
}

int royalsAmong(const Position& pos, Side victim, const Sq* sqs, int n) {
    int count = 0;
    for (int i = 0; i < n; ++i)
        if (pos.royalOcc[victim][sqY(sqs[i])] >> sqX(sqs[i]) & 1) ++count;
    return count;
}

bool canCaptureAllRoyals(const Position& pos, Side attacker) {
    const Side victim = other(attacker);
    const int nr = pos.royals[victim];
    if (nr == 0) return false;
    if (nr > 4) return false;   // no move captures more than 4 pieces of which all could be royals
    Sq targets[4];
    int nt = 0;
    for (int y = 0; y < N && nt < nr; ++y) {
        uint64_t bits = pos.royalOcc[victim][y];
        while (bits) {
            targets[nt++] = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
        }
    }
    if (nr == 1) {
        const Sq k = targets[0];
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
    // Two or more royals can be captured in one move only by a lion move or by the Free eagle (spec 6).
    AttackSink sink{targets, nt};
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.multiOcc[attacker][y];
        while (bits) {
            const Sq s = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
            bool possible = true;
            for (int i = 0; i < nt && possible; ++i) possible = mayReach(pos.board[s], s, targets[i]);
            if (possible && genPiece(pos, s, sink)) return true;
        }
    }
    return false;
}

bool canCaptureAllRoyalsSlow(const Position& pos, Side attacker) {
    const Side victim = other(attacker);
    if (pos.royals[victim] == 0) return false;
    MoveList list;
    for (int s = 0; s < NSQ; ++s) {
        if (!pos.board[s] || sideOf(pos.board[s]) != attacker) continue;
        list.clear();
        generatePieceMoves(pos, Sq(s), list);
        for (const Move& m : list.moves)
            if (royalsAmong(pos, victim, list.capsOf(m), m.ncap) == pos.royals[victim]) return true;
    }
    return false;
}

static uint64_t perftRec(Position& pos, int depth, int level) {
    Scratch& sc = t_scratch;
    if (sc.perftLists.size() <= size_t(level)) sc.perftLists.resize(level + 1);
    generateLegal(pos, sc.perftLists[level]);
    if (depth == 1) return sc.perftLists[level].size();
    uint64_t total = 0;
    Undo u;
    for (size_t i = 0; i < sc.perftLists[level].size(); ++i) {
        const MoveList& list = sc.perftLists[level];   // perftLists may have been resized below
        const Move m = list[i];
        makeMove(pos, m, list.capsOf(m), u);
        total += perftRec(pos, depth - 1, level + 1);
        unmakeMove(pos, u);
    }
    return total;
}

uint64_t perft(Position& pos, int depth) {
    if (depth <= 0) return 1;
    return perftRec(pos, depth, 0);
}

}  // namespace tk
