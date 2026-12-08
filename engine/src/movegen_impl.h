// The move generator proper, as a template over the consumer of the moves. Internal to the engine:
// included by movegen.cpp and mate.cpp only.
#pragma once

#include "taikyoku.h"

#include <algorithm>
#include <cstring>

namespace tk {

// ---------------------------------------------------------------- static tables

struct EagleSeq {
    uint8_t len;
    uint8_t dist[4];
    uint8_t maxDist;
};
extern EagleSeq g_eagleSeq[2][40];   // [0] the six other directions, [1] diagonally forward
extern int g_eagleCount[2];

// g_reach[p] has a bit for every offset (dx, dy) that piece p could land on from some square of some
// board. It is a superset, used only to skip pieces in canCaptureAllRoyals.
constexpr int kSpan = 2 * N - 1;
constexpr int kReachWords = (kSpan * kSpan + 63) / 64;
extern uint64_t g_reach[NPIECE][kReachWords];

inline int reachIndex(int dx, int dy) { return (dy + N - 1) * kSpan + (dx + N - 1); }
inline void setReach(Piece p, int dx, int dy) {
    if (dx <= -N || dx >= N || dy <= -N || dy >= N) return;
    int i = reachIndex(dx, dy);
    g_reach[p][i >> 6] |= 1ULL << (i & 63);
}
inline bool mayReach(Piece p, Sq from, Sq to) {
    int i = reachIndex(sqX(to) - sqX(from), sqY(to) - sqY(from));
    return g_reach[p][i >> 6] >> (i & 63) & 1;
}

// Stamps for removing repeated single-landing moves of one piece (movegen.cpp).
struct Stamps {
    uint32_t stamp[NSQ] = {};
    uint32_t cur = 0;
};
Stamps& stamps();

// ---------------------------------------------------------------- the generator

// Generates every way the piece on `s` can move and hands each to sink.emit(from, landings, n, captured, ncap).
// Landings are the squares landed on in order (one, except for lion and Free eagle moves); captured are the
// squares the move empties besides `from`. Promotion is the sink's business. emit returns true to stop;
// genPiece then returns true. With S::kDedup, a single-landing move to a square is emitted once.
//
// Compile-time option: a sink with a member friendly(from, to, jumped) is also told every square `to`
// that holds a piece of the mover's own side and that the piece could capture on if an enemy piece
// of the lowest tier stood there instead (see generateDefences in taikyoku.h). A pair can be reported
// more than once. `jumped` is the number of pieces a range capture would take on the way, 0 for
// every other kind of move. For a sink without that member the generator is what it was.
template <class S>
concept ReportsFriendly = requires(S& sink, Sq sq) { sink.friendly(sq, sq, 0); };

template <class S>
bool genPiece(const Position& pos, Sq s, S& sink) {
    const Piece* b = pos.board;
    const Piece p = b[s];
    const PieceInfo& pi = g_info[p];
    const int me = pi.side;
    Stamps* sc = nullptr;
    uint32_t cur = 0;
    if (S::kDedup) {
        sc = &stamps();
        if (++sc->cur == 0) {
            std::memset(sc->stamp, 0, sizeof(sc->stamp));
            sc->cur = 1;
        }
        cur = sc->cur;
    }
    auto single = [&](Sq t) -> bool {   // t is on the board and holds no friendly piece
        if (S::kDedup) {
            if (sc->stamp[t] == cur) return false;
            sc->stamp[t] = cur;
        }
        Sq cap = t;
        return sink.emit(s, &t, 1, &cap, b[t] ? 1 : 0);
    };
    auto friendly = [&](Piece q) { return q && sideOf(q) == me; };
    auto own = [&]([[maybe_unused]] Sq t, [[maybe_unused]] int jumped) {   // t holds a friendly piece
        if constexpr (ReportsFriendly<S>) sink.friendly(s, t, jumped);
    };

    // slides and steps
    for (int i = 0; i < pi.nSlide; ++i) {
        const int d = pi.slideDir[i];
        const int n = std::min<int>(pi.slideLim[i], g_edge[d][s]);
        Sq t = s;
        for (int k = 0; k < n; ++k) {
            t = Sq(t + g_delta[d]);
            const Piece q = b[t];
            if (q) {
                if (sideOf(q) != me) {
                    if (single(t)) return true;
                } else {
                    own(t, 0);
                }
                break;
            }
            if (single(t)) return true;
        }
    }
    // leaps
    for (int i = 0; i < pi.nLeap; ++i) {
        const int x = sqX(s) + pi.leapDx[i], y = sqY(s) + pi.leapDy[i];
        if (x < 0 || x >= N || y < 0 || y >= N) continue;
        const Sq t = makeSq(x, y);
        if (friendly(b[t])) {
            own(t, 0);
            continue;
        }
        if (single(t)) return true;
    }
    // flying slide over any number of pieces (~)
    for (int i = 0; i < pi.nFly; ++i) {
        const int d = pi.flyDir[i];
        Sq t = s;
        for (int k = g_edge[d][s]; k > 0; --k) {
            t = Sq(t + g_delta[d]);
            if (friendly(b[t])) {
                own(t, 0);
            } else if (single(t)) {
                return true;
            }
        }
    }
    // flying slide over at most 3 pieces (~3)
    for (int i = 0; i < pi.nJump3; ++i) {
        const int d = pi.jump3Dir[i];
        Sq t = s;
        int jumped = 0;
        for (int k = g_edge[d][s]; k > 0; --k) {
            t = Sq(t + g_delta[d]);
            const Piece q = b[t];
            if (!q) {
                if (single(t)) return true;
                continue;
            }
            if (sideOf(q) != me) {
                if (single(t)) return true;
            } else {
                own(t, 0);
            }
            if (jumped >= 3) break;
            ++jumped;
        }
    }
    // range capture (#, spec 5.1)
    for (int i = 0; i < pi.nRange; ++i) {
        const int d = pi.rangeDir[i];
        Sq t = s;
        Sq caps[N];
        int nj = 0;
        for (int k = g_edge[d][s]; k > 0; --k) {
            t = Sq(t + g_delta[d]);
            const Piece q = b[t];
            if (!q) {
                if (sink.emit(s, &t, 1, caps, nj)) return true;
            } else if (g_info[q].tier < pi.tier) {
                caps[nj] = t;
                if (sideOf(q) != me) {
                    if (sink.emit(s, &t, 1, caps, nj + 1)) return true;
                } else {
                    own(t, nj);
                }
                ++nj;
            } else {
                if (sideOf(q) != me) {
                    if (nj == 0) {
                        caps[0] = t;
                        if (sink.emit(s, &t, 1, caps, 1)) return true;
                    }
                } else if (pi.tier > 0 || nj == 0) {
                    // an enemy piece of tier 0 here would be below this piece's tier, or taken directly
                    own(t, nj);
                }
                break;
            }
        }
    }
    // hook move (^, spec 5.3): the corner is an empty square
    for (int i = 0; i < pi.nHook; ++i) {
        const int d = pi.hookDir[i];
        Sq t = s;
        for (int k = g_edge[d][s]; k > 0; --k) {
            t = Sq(t + g_delta[d]);
            const Piece q = b[t];
            if (q) {
                if (sideOf(q) != me) {
                    if (single(t)) return true;
                } else {
                    own(t, 0);
                }
                break;
            }
            if (single(t)) return true;
            for (int j = 0; j < 2; ++j) {
                const int d2 = kPerp[d][j];
                Sq u = t;
                for (int k2 = g_edge[d2][t]; k2 > 0; --k2) {
                    u = Sq(u + g_delta[d2]);
                    const Piece q2 = b[u];
                    if (q2) {
                        if (sideOf(q2) != me) {
                            if (single(u)) return true;
                        } else {
                            own(u, 0);
                        }
                        break;
                    }
                    if (single(u)) return true;
                }
            }
        }
    }
    // lion move (spec 5.2)
    if (pi.lion) {
        const int x0 = sqX(s), y0 = sqY(s);
        for (int dy = -2; dy <= 2; ++dy) {
            for (int dx = -2; dx <= 2; ++dx) {
                if (!dx && !dy) continue;
                const int x = x0 + dx, y = y0 + dy;
                if (x < 0 || x >= N || y < 0 || y >= N) continue;
                const Sq t = makeSq(x, y);
                if (friendly(b[t])) {
                    own(t, 0);   // the two-step moves below reach no other square
                    continue;
                }
                if (single(t)) return true;
            }
        }
        const int total = pos.royals[me ^ 1];
        for (int v = 0; v < 8; ++v) {
            const int ax = x0 + kDx[v], ay = y0 + kDy[v];
            if (ax < 0 || ax >= N || ay < 0 || ay >= N) continue;
            const Sq a = makeSq(ax, ay);
            const Piece qa = b[a];
            if (friendly(qa)) continue;
            // The game ends the moment the last royal is captured: no second step (spec 6).
            if (qa && total == 1 && g_info[qa].royal) continue;
            for (int w = 0; w < 8; ++w) {
                const int bx = ax + kDx[w], by = ay + kDy[w];
                if (bx < 0 || bx >= N || by < 0 || by >= N) continue;
                const Sq t = makeSq(bx, by);
                Sq land[2] = {a, t};
                Sq caps[2];
                int nc = 0;
                if (qa) caps[nc++] = a;
                if (t != s) {
                    const Piece qb = b[t];
                    if (friendly(qb)) continue;
                    if (qb) caps[nc++] = t;
                }
                if (sink.emit(s, land, 2, caps, nc)) return true;
            }
        }
    }
    // Wooden dove (spec 5.5): after the leap to the 3rd diagonal square, if it is empty, up to 2 more
    if (pi.dove) {
        for (int d = 4; d < 8; ++d) {
            if (g_edge[d][s] < 3) continue;
            Sq t = Sq(s + 3 * g_delta[d]);
            if (b[t]) continue;
            const int n = std::min<int>(2, g_edge[d][t]);
            for (int k = 0; k < n; ++k) {
                t = Sq(t + g_delta[d]);
                const Piece q = b[t];
                if (q) {
                    if (sideOf(q) != me) {
                        if (single(t)) return true;
                    } else {
                        own(t, 0);
                    }
                    break;
                }
                if (single(t)) return true;
            }
        }
    }
    // Free eagle (spec 5.6)
    if (pi.eagle) {
        const int total = pos.royals[me ^ 1];
        for (int d = 0; d < 8; ++d) {
            const int which = pi.eagleDiagForward >> d & 1;
            const int edge = g_edge[d][s];
            for (int q = 0; q < g_eagleCount[which]; ++q) {
                const EagleSeq& seq = g_eagleSeq[which][q];
                if (seq.maxDist > edge) continue;
                Sq land[4];
                Sq caps[4];
                int nc = 0, royalsTaken = 0;
                bool ok = true;
                for (int i = 0; i < seq.len && ok; ++i) {
                    const Sq t = Sq(s + seq.dist[i] * g_delta[d]);
                    land[i] = t;
                    if (seq.dist[i] != 0) {
                        const Piece pc = b[t];
                        if (friendly(pc)) {
                            ok = false;
                        } else if (pc && std::find(caps, caps + nc, t) == caps + nc) {
                            caps[nc++] = t;
                            if (g_info[pc].royal) ++royalsTaken;
                        }
                    }
                    // a sequence that goes on after the last royal is captured is not a move (spec 6)
                    if (i + 1 < seq.len && total > 0 && royalsTaken == total) ok = false;
                }
                if (!ok) {
                    if constexpr (ReportsFriendly<S>) {
                        // The sequence would be a move if the one friendly piece it meets were an enemy
                        // piece that is not a royal.
                        Sq met = -1;
                        int nc2 = 0, royals2 = 0;
                        bool ok2 = true;
                        for (int i = 0; i < seq.len && ok2; ++i) {
                            const Sq t = Sq(s + seq.dist[i] * g_delta[d]);
                            if (seq.dist[i] != 0) {
                                const Piece pc = b[t];
                                if (friendly(pc)) {
                                    if (met >= 0 && met != t) ok2 = false;
                                    met = t;
                                } else if (pc && std::find(caps, caps + nc2, t) == caps + nc2) {
                                    caps[nc2++] = t;
                                    if (g_info[pc].royal) ++royals2;
                                }
                            }
                            if (i + 1 < seq.len && total > 0 && royals2 == total) ok2 = false;
                        }
                        if (ok2 && met >= 0) own(met, 0);
                    }
                    continue;
                }
                if (seq.len == 1) {
                    if (single(land[0])) return true;
                } else if (sink.emit(s, land, seq.len, caps, nc)) {
                    return true;
                }
            }
        }
    }
    return false;
}

// Stops at a move that captures every target square.
struct AttackSink {
    static constexpr bool kDedup = false;
    const Sq* targets;
    int n;
    bool emit(Sq, const Sq*, int, const Sq* caps, int ncap) const {
        if (ncap < n) return false;
        for (int i = 0; i < n; ++i)
            if (std::find(caps, caps + ncap, targets[i]) == caps + ncap) return false;
        return true;
    }
};

// True if the piece on `s` could capture a royal standing on `k` with one move. Exact.
bool attacksRoyal(const Position& pos, Sq s, Sq k);

}  // namespace tk
