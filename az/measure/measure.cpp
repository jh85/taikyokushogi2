// Measurements for the review of the AlphaZero design (docs/az_design_review.md).
// A separate program on top of the engine library. It changes nothing in the engine.
//
//   az-measure [--games N] [--stress-games M] [--threads T] [--sample K] [--seed S] [--limit L]
//
// Part 1 plays games and counts, for every position before a move: the number of legal moves, the
// captured squares of the moves, the royals of the side to move, and whether the tuple
// (start, end, promotion flag, emptied squares) is different for every legal move.
//   plain   the engine's random player with the 3-ply mate checker
//   avoid   the same with --avoid
//   quiet   stress: no mate checker, uniform over the moves that capture nothing
//   quiet+  stress: the same, and half of the time only promoting moves
// Part 2 times, on one thread and on positions sampled from part 1, the operations the design
// needs per position. Output: Markdown on stdout.
#include "movegen_impl.h"   // mayReach, attacksRoyal: internal to the engine, used for one timing only
#include "taikyoku.h"
#include "tools.h"

#include <algorithm>
#include <atomic>
#include <bit>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

using namespace tk;

namespace {

constexpr int kHist = 1 << 15;       // legal-move counts above this are clamped (none occurs)
constexpr int kBucketPlies = 250;
constexpr int kBuckets = 13;         // the last one holds every later ply

struct Variant {
    const char* name;
    bool mate, avoid, quiet, promoteBias;
    int limit;
};

struct Stats {
    std::vector<uint64_t> hist = std::vector<uint64_t>(kHist, 0);
    uint64_t positions = 0, sumMoves = 0;
    uint32_t maxMoves = 0;
    std::string maxSfen;
    int maxPly = 0;
    uint64_t bucketN[kBuckets] = {}, bucketSum[kBuckets] = {};
    uint32_t bucketMax[kBuckets] = {};
    uint64_t ncapHist[8] = {};            // moves by number of emptied squares, 7 = seven or more
    uint64_t multiLand = 0, promoting = 0, returning = 0, passes = 0;
    uint64_t sumCaps = 0;
    uint32_t maxCapsPool = 0, maxNcap = 0;
    uint64_t royals[2][5] = {};           // [mover, opponent][number of royals]
    uint64_t sumPieces = 0;
    uint64_t inCheck = 0;
    uint64_t canTakeRoyal = 0, canTakeAll = 0;   // positions: the mover can capture a royal / all royals
    uint64_t firstLossGames = 0, firstLossPly = 0, afterFirstLoss = 0, firstTakerWon = 0, decidedAfterLoss = 0;
    uint64_t tupleChecked = 0, tupleCollisions = 0;
    uint64_t aliasChecked = 0, aliasPositionsAmbiguous = 0, returningSeen = 0, returningAmbiguous = 0;
    uint64_t games = 0, plies = 0, atLimit = 0, decided = 0, draws = 0;
    std::vector<Position> sample;
    uint64_t sampleSeen = 0;

    void merge(const Stats& o) {
        for (int i = 0; i < kHist; ++i) hist[i] += o.hist[i];
        positions += o.positions;
        sumMoves += o.sumMoves;
        if (o.maxMoves > maxMoves) {
            maxMoves = o.maxMoves;
            maxSfen = o.maxSfen;
            maxPly = o.maxPly;
        }
        for (int i = 0; i < kBuckets; ++i) {
            bucketN[i] += o.bucketN[i];
            bucketSum[i] += o.bucketSum[i];
            bucketMax[i] = std::max(bucketMax[i], o.bucketMax[i]);
        }
        for (int i = 0; i < 8; ++i) ncapHist[i] += o.ncapHist[i];
        multiLand += o.multiLand;
        promoting += o.promoting;
        returning += o.returning;
        passes += o.passes;
        sumCaps += o.sumCaps;
        maxCapsPool = std::max(maxCapsPool, o.maxCapsPool);
        maxNcap = std::max(maxNcap, o.maxNcap);
        for (int s = 0; s < 2; ++s)
            for (int i = 0; i < 5; ++i) royals[s][i] += o.royals[s][i];
        sumPieces += o.sumPieces;
        inCheck += o.inCheck;
        canTakeRoyal += o.canTakeRoyal;
        canTakeAll += o.canTakeAll;
        firstLossGames += o.firstLossGames;
        firstLossPly += o.firstLossPly;
        afterFirstLoss += o.afterFirstLoss;
        firstTakerWon += o.firstTakerWon;
        decidedAfterLoss += o.decidedAfterLoss;
        tupleChecked += o.tupleChecked;
        tupleCollisions += o.tupleCollisions;
        aliasChecked += o.aliasChecked;
        aliasPositionsAmbiguous += o.aliasPositionsAmbiguous;
        returningSeen += o.returningSeen;
        returningAmbiguous += o.returningAmbiguous;
        games += o.games;
        plies += o.plies;
        atLimit += o.atLimit;
        decided += o.decided;
        draws += o.draws;
        sample.insert(sample.end(), o.sample.begin(), o.sample.end());
        sampleSeen += o.sampleSeen;
    }
};

// The tuple the design's policy head sees for a move: start, end, promotion flag, emptied squares.
struct Tuple {
    Sq from, to;
    uint8_t promote, ncap;
    Sq caps[40];
    bool operator<(const Tuple& o) const {
        if (from != o.from) return from < o.from;
        if (to != o.to) return to < o.to;
        if (promote != o.promote) return promote < o.promote;
        if (ncap != o.ncap) return ncap < o.ncap;
        return std::lexicographical_compare(caps, caps + ncap, o.caps, o.caps + o.ncap);
    }
    bool operator==(const Tuple& o) const {
        return from == o.from && to == o.to && promote == o.promote && ncap == o.ncap &&
               std::equal(caps, caps + ncap, o.caps);
    }
};

void record(Stats& st, const Position& pos, const MoveList& legal, int ply, Rng& rng, size_t sampleCap,
            std::vector<Alias>& aliases, MoveList& scratch) {
    const uint32_t n = uint32_t(legal.size());
    ++st.positions;
    st.sumMoves += n;
    ++st.hist[std::min<uint32_t>(n, kHist - 1)];
    if (n > st.maxMoves) {
        st.maxMoves = n;
        st.maxSfen = toSfen(pos, ply + 1);
        st.maxPly = ply;
    }
    const int b = std::min(ply / kBucketPlies, kBuckets - 1);
    ++st.bucketN[b];
    st.bucketSum[b] += n;
    st.bucketMax[b] = std::max(st.bucketMax[b], n);
    int mostRoyals = 0;
    for (const Move& m : legal.moves) {
        ++st.ncapHist[std::min<int>(m.ncap, 7)];
        st.maxNcap = std::max<uint32_t>(st.maxNcap, m.ncap);
        if (m.ncap) mostRoyals = std::max(mostRoyals, royalsAmong(pos, other(pos.stm), legal.capsOf(m), m.ncap));
        if (m.nLand > 1) ++st.multiLand;
        if (m.promote) ++st.promoting;
        if (m.from == m.to) {
            ++st.returning;
            if (m.ncap == 0 && !m.promote) ++st.passes;
        }
    }
    st.sumCaps += legal.caps.size();
    st.maxCapsPool = std::max<uint32_t>(st.maxCapsPool, uint32_t(legal.caps.size()));
    ++st.royals[0][std::min(pos.royals[pos.stm], 4)];
    ++st.royals[1][std::min(pos.royals[other(pos.stm)], 4)];
    st.sumPieces += uint64_t(pos.pieces[0] + pos.pieces[1]);
    if (inCheck(pos, pos.stm)) ++st.inCheck;
    if (mostRoyals > 0) ++st.canTakeRoyal;
    if (mostRoyals == pos.royals[other(pos.stm)]) ++st.canTakeAll;

    if (st.positions % 8 == 0) {   // is the tuple different for every legal move?
        thread_local std::vector<Tuple> tuples;
        tuples.clear();
        for (const Move& m : legal.moves) {
            Tuple t{};
            t.from = m.from;
            t.to = m.to;
            t.promote = m.promote;
            t.ncap = m.ncap;
            std::copy(legal.capsOf(m), legal.capsOf(m) + m.ncap, t.caps);
            std::sort(t.caps, t.caps + t.ncap);
            tuples.push_back(t);
        }
        std::sort(tuples.begin(), tuples.end());
        ++st.tupleChecked;
        for (size_t i = 1; i < tuples.size(); ++i)
            if (tuples[i] == tuples[i - 1]) {
                ++st.tupleCollisions;
                break;
            }
    }
    if (st.positions % 32 == 0) {
        // A move that returns to its start without promoting is the same move whichever piece makes
        // it (decision G6). Count those for which another piece could make it: their start square
        // is then a choice of the canonical order, not a property of the move.
        generateLegal(pos, scratch, &aliases);
        thread_local std::vector<uint8_t> otherFrom;
        otherFrom.assign(scratch.size(), 0);
        for (const Alias& a : aliases) {
            const Move& c = scratch[a.canonical];
            if (c.from == c.to && !c.promote && a.move.from != c.from) otherFrom[a.canonical] = 1;
        }
        ++st.aliasChecked;
        bool any = false;
        for (size_t i = 0; i < scratch.size(); ++i) {
            const Move& c = scratch[i];
            if (c.from != c.to || c.promote) continue;
            ++st.returningSeen;
            if (otherFrom[i]) {
                ++st.returningAmbiguous;
                any = true;
            }
        }
        if (any) ++st.aliasPositionsAmbiguous;
    }
    // reservoir sample of positions for the timings
    ++st.sampleSeen;
    if (st.sample.size() < sampleCap) {
        st.sample.push_back(pos);
    } else {
        const uint64_t j = rng.below(st.sampleSeen);
        if (j < sampleCap) st.sample[size_t(j)] = pos;
    }
}

int chooseQuiet(const MoveList& legal, Rng& rng, bool promoteBias) {
    thread_local std::vector<uint32_t> quiet, promo;
    quiet.clear();
    promo.clear();
    for (size_t i = 0; i < legal.size(); ++i) {
        if (legal[i].ncap) continue;
        quiet.push_back(uint32_t(i));
        if (legal[i].promote) promo.push_back(uint32_t(i));
    }
    if (promoteBias && !promo.empty() && (rng.next() & 1)) return int(promo[rng.below(promo.size())]);
    if (!quiet.empty()) return int(quiet[rng.below(quiet.size())]);
    return int(rng.below(legal.size()));
}

void playOne(const Variant& v, uint64_t seed, Stats& st, size_t sampleCap) {
    Position start;
    loadSfen(kStartSfen, start);
    Game game(start);
    Rng rng(seed), sampler(splitmix64(seed ^ 0x5A17ULL));
    MoveList legal, scratch;
    std::vector<Alias> aliases;
    PlayerOptions opt;
    opt.mate = v.mate;
    opt.avoidLoss = v.avoid;
    const int startRoyals[2] = {start.royals[0], start.royals[1]};
    int firstLoss = -1, firstTaker = -1;   // ply after which a side first has fewer royals, and the other side
    while (true) {
        if (firstLoss < 0)
            for (int side = 0; side < 2; ++side)
                if (game.pos.royals[side] < startRoyals[side]) {
                    firstLoss = int(game.plies());
                    firstTaker = side ^ 1;
                }
        generateLegal(game.pos, legal);
        const Status s = game.status(legal.size() ? 1 : 0);
        if (s.over) {
            if (s.winner >= 0) ++st.decided;
            else ++st.draws;
            if (firstLoss >= 0 && s.winner >= 0) {
                ++st.decidedAfterLoss;
                st.afterFirstLoss += uint64_t(int(game.plies()) - firstLoss);
                if (s.winner == firstTaker) ++st.firstTakerWon;
            }
            break;
        }
        if (int(game.plies()) >= v.limit) {
            ++st.atLimit;
            break;
        }
        record(st, game.pos, legal, int(game.plies()), sampler, sampleCap, aliases, scratch);
        const int i = v.quiet ? chooseQuiet(legal, rng, v.promoteBias) : chooseMove(game, legal, rng, opt);
        game.play(legal[i], legal.capsOf(legal[i]));
    }
    ++st.games;
    st.plies += game.plies();
    if (firstLoss >= 0) {
        ++st.firstLossGames;
        st.firstLossPly += uint64_t(firstLoss);
    }
}

Stats runVariant(const Variant& v, int games, int threads, uint64_t seed, size_t sampleTotal) {
    std::vector<Stats> per(threads);
    std::atomic<int> next{0};
    std::vector<std::thread> pool;
    const size_t cap = std::max<size_t>(1, sampleTotal / size_t(threads));
    for (int t = 0; t < threads; ++t)
        pool.emplace_back([&, t] {
            for (int g; (g = next.fetch_add(1)) < games;)
                playOne(v, splitmix64(seed * 0x9E3779B97F4A7C15ULL + uint64_t(g)), per[t], cap);
        });
    for (auto& th : pool) th.join();
    Stats all;
    for (const Stats& s : per) all.merge(s);
    return all;
}

uint32_t percentile(const std::vector<uint64_t>& hist, uint64_t total, double q) {
    const uint64_t want = uint64_t(q * double(total));
    uint64_t acc = 0;
    for (int i = 0; i < kHist; ++i) {
        acc += hist[i];
        if (acc > want) return uint32_t(i);
    }
    return kHist - 1;
}

double seconds() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// ---------------------------------------------------------------- part 2: timings

struct Planes {
    uint16_t threat[2][NSQ];
    uint16_t reach[2][NSQ];
};

inline void accumulate(const MoveList& list, uint16_t* threat, uint16_t* reach) {
    for (const Move& m : list.moves) {
        ++reach[m.to];
        const Sq* c = list.capsOf(m);
        for (int i = 0; i < m.ncap; ++i) ++threat[c[i]];
    }
}

struct OpTime {
    const char* name;
    double usPerPosition = 0;
    double nsPerMove = 0;
};

template <class F>
double bestOf(int reps, F&& f) {
    double best = 1e300;
    for (int r = 0; r < reps; ++r) {
        const double t0 = seconds();
        f();
        best = std::min(best, seconds() - t0);
    }
    return best;
}

void timings(const char* name, std::vector<Position>& sample) {
    const size_t n = sample.size();
    MoveList legal, oppList;
    std::vector<MoveList> lists(n);
    uint64_t totalMoves = 0;
    for (size_t i = 0; i < n; ++i) {
        generateLegal(sample[i], lists[i]);
        totalMoves += lists[i].size();
    }
    volatile uint64_t sink = 0;
    const int reps = 3;

    const double tGen = bestOf(reps, [&] {
        uint64_t s = 0;
        for (size_t i = 0; i < n; ++i) {
            generateLegal(sample[i], legal);
            s += legal.size();
        }
        sink = sink + s;
    });
    static Planes planes;
    const double tPlanes = bestOf(reps, [&] {
        uint64_t s = 0;
        for (size_t i = 0; i < n; ++i) {
            Position& pos = sample[i];
            generateLegal(pos, legal);
            pos.stm = other(pos.stm);   // the opponent's moves in the same position
            generateLegal(pos, oppList);
            pos.stm = other(pos.stm);
            std::memset(&planes, 0, sizeof(planes));
            accumulate(legal, planes.threat[0], planes.reach[0]);
            accumulate(oppList, planes.threat[1], planes.reach[1]);
            s += planes.threat[0][i % NSQ] + planes.reach[1][i % NSQ] + oppList.size();
        }
        sink = sink + s;
    });
    const double tMake = bestOf(reps, [&] {
        uint64_t s = 0;
        Undo u;
        for (size_t i = 0; i < n; ++i) {
            Position& pos = sample[i];
            const MoveList& l = lists[i];
            for (const Move& m : l.moves) {
                makeMove(pos, m, l.capsOf(m), u);
                s += pos.hash & 1;
                unmakeMove(pos, u);
            }
        }
        sink = sink + s;
    });
    std::vector<double> perPos(n);
    uint64_t unsafeMoves = 0, positionsWithUnsafe = 0, positionsAllUnsafe = 0;
    const double tSafety = bestOf(reps, [&] {
        uint64_t s = 0, pw = 0, pa = 0;
        Undo u;
        for (size_t i = 0; i < n; ++i) {
            Position& pos = sample[i];
            const MoveList& l = lists[i];
            const Side us = pos.stm;
            const double t0 = seconds();
            uint64_t bad = 0;
            for (const Move& m : l.moves) {
                makeMove(pos, m, l.capsOf(m), u);
                bad += canCaptureAllRoyals(pos, other(us)) ? 1 : 0;
                unmakeMove(pos, u);
            }
            perPos[i] = seconds() - t0;
            s += bad;
            if (bad) ++pw;
            if (bad == l.size()) ++pa;
        }
        unsafeMoves = s;
        positionsWithUnsafe = pw;
        positionsAllUnsafe = pa;
        sink = sink + s;
    });
    uint64_t checkingMoves = 0;
    const double tBoth = bestOf(reps, [&] {
        uint64_t s = 0, c = 0;
        Undo u;
        for (size_t i = 0; i < n; ++i) {
            Position& pos = sample[i];
            const MoveList& l = lists[i];
            const Side us = pos.stm;
            for (const Move& m : l.moves) {
                makeMove(pos, m, l.capsOf(m), u);
                s += canCaptureAllRoyals(pos, other(us)) ? 1 : 0;
                c += canCaptureAllRoyals(pos, us) ? 1 : 0;   // the move gives check
                unmakeMove(pos, u);
            }
        }
        checkingMoves = c;
        sink = sink + s + c;
    });
    // After every legal move: how many of the mover's royals could the opponent capture (one at a
    // time)? First by a loop over all pieces of the opponent, then with the candidates listed once
    // per position: the pieces that may reach a royal's square at all. Both are exact.
    auto opponentAttacks = [](const Position& pos, Side opp, Sq k) {
        for (int y = 0; y < N; ++y) {
            uint64_t bits = pos.occ[opp][y];
            while (bits) {
                const Sq s = makeSq(std::countr_zero(bits), y);
                bits &= bits - 1;
                if (mayReach(pos.board[s], s, k) && attacksRoyal(pos, s, k)) return true;
            }
        }
        return false;
    };
    auto royalSquares = [](const Position& pos, Side side, Sq* out) {
        int k = 0;
        for (int y = 0; y < N; ++y) {
            uint64_t bits = pos.royalOcc[side][y];
            while (bits) {
                out[k++] = makeSq(std::countr_zero(bits), y);
                bits &= bits - 1;
            }
        }
        return k;
    };
    uint64_t hangPlain = 0, hangFast = 0, movesHangingAny = 0, positionsHangingNow = 0;
    const double tAnyRoyal = bestOf(reps, [&] {
        uint64_t total = 0, any = 0;
        Undo u;
        Sq rs[8];
        for (size_t i = 0; i < n; ++i) {
            Position& pos = sample[i];
            const MoveList& l = lists[i];
            const Side us = pos.stm;
            for (const Move& m : l.moves) {
                makeMove(pos, m, l.capsOf(m), u);
                const int nr = royalSquares(pos, us, rs);
                int c = 0;
                for (int r = 0; r < nr; ++r) c += opponentAttacks(pos, other(us), rs[r]) ? 1 : 0;
                unmakeMove(pos, u);
                total += uint64_t(c);
                any += c ? 1 : 0;
            }
        }
        hangPlain = total;
        movesHangingAny = any;
        sink = sink + total;
    });
    const double tAnyRoyalFast = bestOf(reps, [&] {
        uint64_t total = 0, now = 0;
        Undo u;
        Sq rs[8], rs2[8];
        std::vector<Sq> cand[8];
        for (size_t i = 0; i < n; ++i) {
            Position& pos = sample[i];
            const MoveList& l = lists[i];
            const Side us = pos.stm, opp = other(us);
            const int nr = royalSquares(pos, us, rs);
            bool hangingNow = false;
            for (int r = 0; r < nr; ++r) {
                cand[r].clear();
                for (int y = 0; y < N; ++y) {
                    uint64_t bits = pos.occ[opp][y];
                    while (bits) {
                        const Sq s = makeSq(std::countr_zero(bits), y);
                        bits &= bits - 1;
                        if (mayReach(pos.board[s], s, rs[r])) cand[r].push_back(s);
                    }
                }
                for (Sq s : cand[r])
                    if (attacksRoyal(pos, s, rs[r])) hangingNow = true;
            }
            now += hangingNow ? 1 : 0;
            for (const Move& m : l.moves) {
                bool royalMoved = false;
                for (int r = 0; r < nr; ++r) royalMoved |= rs[r] == m.from;
                makeMove(pos, m, l.capsOf(m), u);
                int c = 0;
                if (royalMoved || pos.royals[us] != nr) {   // a royal moved (or the mover took its own): no list for the new square
                    const int nr2 = royalSquares(pos, us, rs2);
                    for (int r = 0; r < nr2; ++r) c += opponentAttacks(pos, opp, rs2[r]) ? 1 : 0;
                } else {
                    for (int r = 0; r < nr; ++r)
                        for (Sq s : cand[r]) {
                            const Piece q = pos.board[s];
                            if (q && sideOf(q) == opp && attacksRoyal(pos, s, rs[r])) {
                                ++c;
                                break;
                            }
                        }
                }
                unmakeMove(pos, u);
                total += uint64_t(c);
            }
        }
        hangFast = total;
        positionsHangingNow = now;
        sink = sink + total;
    });
    if (hangPlain != hangFast) {
        std::fprintf(stderr, "error: the two per-royal passes disagree (%llu, %llu)\n", (unsigned long long)hangPlain,
                     (unsigned long long)hangFast);
        std::exit(1);
    }
    uint64_t win1 = 0, win3 = 0;
    const double tMate = bestOf(reps, [&] {
        uint64_t a = 0, b = 0;
        for (size_t i = 0; i < n; ++i) {
            Position& pos = sample[i];
            if (findWinIn1(pos, lists[i]) >= 0) ++a;
            else if (findWinIn3(pos, lists[i]) >= 0) ++b;
        }
        win1 = a;
        win3 = b;
        sink = sink + a + b;
    });
    // "Defended" without a generator change: for every piece of the mover, the number of its other
    // pieces that could capture on that square, by the engine's one-attacker test.
    uint64_t defendedPieces = 0, ownPieces = 0;
    const double tDefended = bestOf(reps, [&] {
        uint64_t d = 0, own = 0;
        Sq sq[NSQ];
        for (size_t i = 0; i < n; ++i) {
            const Position& pos = sample[i];
            int k = 0;
            for (int s = 0; s < NSQ; ++s)
                if (pos.board[s] && sideOf(pos.board[s]) == pos.stm) sq[k++] = Sq(s);
            own += uint64_t(k);
            for (int a = 0; a < k; ++a) {
                int count = 0;
                for (int b = 0; b < k; ++b)
                    if (a != b && mayReach(pos.board[sq[b]], sq[b], sq[a]) && attacksRoyal(pos, sq[b], sq[a])) ++count;
                d += count ? 1 : 0;
            }
        }
        defendedPieces = d;
        ownPieces = own;
        sink = sink + d;
    });

    // split of the safety pass by the royals of the side to move
    double sumBy[2] = {0, 0};
    uint64_t nBy[2] = {0, 0}, movesBy[2] = {0, 0};
    for (size_t i = 0; i < n; ++i) {
        const int k = sample[i].royals[sample[i].stm] == 1 ? 0 : 1;
        sumBy[k] += perPos[i];
        ++nBy[k];
        movesBy[k] += lists[i].size();
    }
    std::vector<double> sorted = perPos;
    std::sort(sorted.begin(), sorted.end());
    auto q = [&](double f) { return sorted.empty() ? 0.0 : sorted[std::min(n - 1, size_t(f * double(n)))] * 1e6; };

    const double dn = double(n), dm = double(totalMoves);
    std::printf("\n### Timings on positions of `%s`\n\n", name);
    std::printf("%zu positions, %.0f legal moves per position on average. One thread; best of %d passes.\n\n", n, dm / dn, reps);
    std::printf("| operation | microseconds per position | nanoseconds per legal move |\n| --- | --- | --- |\n");
    auto row = [&](const char* what, double t) {
        std::printf("| %s | %.1f | %.1f |\n", what, t / dn * 1e6, t / dm * 1e9);
    };
    row("one legal move list (`generateLegal`)", tGen);
    row("two move lists (mover, and the opponent with the side to move switched) and the four count planes of 3.2", tPlanes);
    row("make and unmake of every legal move", tMake);
    row("royal-safety pass: make, `canCaptureAllRoyals` for the opponent, unmake, for every legal move", tSafety);
    row("the same pass with a second test: does the move give check", tBoth);
    row("per-royal pass: after every legal move, the number of the mover's royals that could be captured", tAnyRoyal);
    row("the same with the possible attackers of each royal listed once per position (same counts)", tAnyRoyalFast);
    row("`findWinIn1`, then `findWinIn3` if there is none", tMate);
    row("\"defended\" by pairwise attack tests (no generator change), mover's pieces only", tDefended);
    std::printf("\n- Royal-safety pass per position: median %.0f, 90 %% %.0f, 99 %% %.0f, maximum %.0f microseconds.\n", q(0.5), q(0.9),
                q(0.99), sorted.empty() ? 0.0 : sorted.back() * 1e6);
    for (int k = 0; k < 2; ++k)
        if (nBy[k])
            std::printf("- Mover has %s: %llu positions, %.1f microseconds per position, %.0f ns per move.\n",
                        k == 0 ? "one royal" : "two or three royals", (unsigned long long)nBy[k], sumBy[k] / double(nBy[k]) * 1e6,
                        sumBy[k] / double(movesBy[k]) * 1e9);
    std::printf("- Moves that leave all of the mover's royals capturable: %.3f %% of the legal moves; %.2f %% of the positions have at least one, %.3f %% have nothing else.\n",
                100.0 * double(unsafeMoves) / dm, 100.0 * double(positionsWithUnsafe) / dn, 100.0 * double(positionsAllUnsafe) / dn);
    std::printf("- Moves that leave at least one of the mover's royals capturable: %.2f %% of the legal moves. A royal of the mover can be captured as the position stands in %.2f %% of the positions.\n",
                100.0 * double(movesHangingAny) / dm, 100.0 * double(positionsHangingNow) / dn);
    std::printf("- Moves that give check: %.3f %% of the legal moves.\n", 100.0 * double(checkingMoves) / dm);
    std::printf("- Positions with a win in 1: %.2f %%; with a win in 3 and no win in 1: %.2f %%.\n", 100.0 * double(win1) / dn,
                100.0 * double(win3) / dn);
    std::printf("- Mover's pieces that another of its pieces could recapture on: %.1f %% of %.0f pieces per position.\n",
                100.0 * double(defendedPieces) / double(ownPieces), double(ownPieces) / dn);
}

}  // namespace

int main(int argc, char** argv) {
    int games = 2000, stressGames = 500, threads = int(std::thread::hardware_concurrency()), limit = kDefaultMoveLimit;
    size_t sampleTotal = 20000;
    uint64_t seed = 1;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto value = [&]() -> const char* { return i + 1 < argc ? argv[++i] : "0"; };
        if (a == "--games") games = std::atoi(value());
        else if (a == "--stress-games") stressGames = std::atoi(value());
        else if (a == "--threads") threads = std::atoi(value());
        else if (a == "--sample") sampleTotal = size_t(std::atoll(value()));
        else if (a == "--seed") seed = std::strtoull(value(), nullptr, 10);
        else if (a == "--limit") limit = std::atoi(value());
        else {
            std::fprintf(stderr, "usage: az-measure [--games N] [--stress-games M] [--threads T] [--sample K] [--seed S] [--limit L]\n");
            return 2;
        }
    }
    if (threads < 1) threads = 1;
    initTables();
    const Variant variants[4] = {
        {"plain", true, false, false, false, limit},
        {"avoid", true, true, false, false, limit},
        {"quiet", false, false, true, false, 4000},
        {"quiet+", false, false, true, true, 4000},
    };
    {
        Position start;
        loadSfen(kStartSfen, start);
        std::printf("# Engine measurements for the AlphaZero design review\n\n");
        std::printf("Written by `az/measure/measure.cpp` (`az-measure --games %d --stress-games %d --sample %zu --seed %llu`).\n", games,
                    stressGames, sampleTotal, (unsigned long long)seed);
        std::printf("Initial position: %d + %d pieces, %d + %d royals.\n", start.pieces[0], start.pieces[1], start.royals[0],
                    start.royals[1]);
        std::printf("\n## 1. Legal moves per position\n\n");
        std::printf("`plain`: the engine's random player with the 3-ply mate checker. `avoid`: the same with `--avoid`.\n");
        std::printf("`quiet`: no mate checker, uniform over the moves that capture nothing, 4,000 plies. `quiet+`: the same,\n");
        std::printf("and half of the time only promoting moves. The last two are stress tests: nothing is traded.\n");
    }
    std::vector<Stats> all;
    std::vector<double> wall;
    for (const Variant& v : variants) {
        const double t0 = seconds();
        all.push_back(runVariant(v, v.quiet ? stressGames : games, threads, seed + uint64_t(&v - variants) * 1000003ULL, sampleTotal));
        wall.push_back(seconds() - t0);
        std::fprintf(stderr, "%s: %llu games, %.1f s\n", v.name, (unsigned long long)all.back().games, wall.back());
    }
    std::printf("\n| | plain | avoid | quiet | quiet+ |\n| --- | --- | --- | --- | --- |\n");
    auto line = [&](const char* what, auto f) {
        std::printf("| %s |", what);
        for (const Stats& s : all) std::printf(" %s |", f(s).c_str());
        std::printf("\n");
    };
    auto num = [](double x, int digits = 0) {
        char buf[64];
        std::snprintf(buf, sizeof buf, "%.*f", digits, x);
        return std::string(buf);
    };
    line("games", [&](const Stats& s) { return num(double(s.games)); });
    line("positions", [&](const Stats& s) { return num(double(s.positions)); });
    line("games decided / drawn / at the limit", [&](const Stats& s) {
        return num(double(s.decided)) + " / " + num(double(s.draws)) + " / " + num(double(s.atLimit));
    });
    line("pieces on the board, mean", [&](const Stats& s) { return num(double(s.sumPieces) / double(s.positions), 0); });
    line("legal moves, mean", [&](const Stats& s) { return num(double(s.sumMoves) / double(s.positions), 0); });
    for (double qq : {0.5, 0.9, 0.99, 0.999, 0.9999}) {
        char label[64];
        std::snprintf(label, sizeof label, "legal moves, %g %%", qq * 100);
        line(label, [&](const Stats& s) { return num(percentile(s.hist, s.positions, qq)); });
    }
    line("legal moves, maximum", [&](const Stats& s) { return num(s.maxMoves) + " (ply " + num(s.maxPly) + ")"; });
    line("positions with more than 2,048 / 4,096 moves", [&](const Stats& s) {
        uint64_t a = 0, b = 0;
        for (int i = 2049; i < kHist; ++i) a += s.hist[i];
        for (int i = 4097; i < kHist; ++i) b += s.hist[i];
        return num(100.0 * double(a) / double(s.positions), 3) + " % / " + num(100.0 * double(b) / double(s.positions), 4) + " %";
    });
    line("emptied squares per position (the pooled list), mean", [&](const Stats& s) { return num(double(s.sumCaps) / double(s.positions), 1); });
    line("emptied squares per position, maximum", [&](const Stats& s) { return num(s.maxCapsPool); });
    line("emptied squares of one move, maximum", [&](const Stats& s) { return num(s.maxNcap); });
    line("moves that capture nothing", [&](const Stats& s) { return num(100.0 * double(s.ncapHist[0]) / double(s.sumMoves), 2) + " %"; });
    line("moves that empty 1 / 2 / 3 or more squares", [&](const Stats& s) {
        uint64_t more = 0;
        for (int i = 3; i < 8; ++i) more += s.ncapHist[i];
        return num(100.0 * double(s.ncapHist[1]) / double(s.sumMoves), 2) + " / " + num(100.0 * double(s.ncapHist[2]) / double(s.sumMoves), 3) + " / " +
               num(100.0 * double(more) / double(s.sumMoves), 4) + " %";
    });
    line("moves with more than one landing", [&](const Stats& s) { return num(100.0 * double(s.multiLand) / double(s.sumMoves), 2) + " %"; });
    line("promoting moves", [&](const Stats& s) { return num(100.0 * double(s.promoting) / double(s.sumMoves), 2) + " %"; });
    line("moves that return to their start, per position", [&](const Stats& s) { return num(double(s.returning) / double(s.positions), 2); });
    line("positions with a pass", [&](const Stats& s) { return num(100.0 * double(s.passes) / double(s.positions), 1) + " %"; });
    line("mover has 1 / 2 / 3 royals", [&](const Stats& s) {
        return num(100.0 * double(s.royals[0][1]) / double(s.positions), 1) + " / " + num(100.0 * double(s.royals[0][2]) / double(s.positions), 1) + " / " +
               num(100.0 * double(s.royals[0][3]) / double(s.positions), 1) + " %";
    });
    line("mover in check (all its royals can be captured)", [&](const Stats& s) { return num(100.0 * double(s.inCheck) / double(s.positions), 2) + " %"; });
    line("mover can capture a royal / all royals", [&](const Stats& s) {
        return num(100.0 * double(s.canTakeRoyal) / double(s.positions), 2) + " / " + num(100.0 * double(s.canTakeAll) / double(s.positions), 2) + " %";
    });
    line("games in which a royal is captured; mean ply of the first capture", [&](const Stats& s) {
        return num(double(s.firstLossGames)) + "; " + num(double(s.firstLossPly) / double(std::max<uint64_t>(1, s.firstLossGames)), 0);
    });
    line("decided games: mean plies from the first royal capture to the end", [&](const Stats& s) {
        return num(double(s.afterFirstLoss) / double(std::max<uint64_t>(1, s.decidedAfterLoss)), 1);
    });
    line("decided games won by the side that captured the first royal", [&](const Stats& s) {
        return num(100.0 * double(s.firstTakerWon) / double(std::max<uint64_t>(1, s.decidedAfterLoss)), 1) + " %";
    });
    line("positions checked for equal tuples / with two moves of equal tuple", [&](const Stats& s) {
        return num(double(s.tupleChecked)) + " / " + num(double(s.tupleCollisions));
    });
    line("returning moves (no promotion) another piece could make instead", [&](const Stats& s) {
        return num(100.0 * double(s.returningAmbiguous) / double(std::max<uint64_t>(1, s.returningSeen)), 1) + " % of " + num(double(s.returningSeen));
    });
    line("positions with such a move", [&](const Stats& s) {
        return num(100.0 * double(s.aliasPositionsAmbiguous) / double(std::max<uint64_t>(1, s.aliasChecked)), 1) + " % of " + num(double(s.aliasChecked));
    });

    std::printf("\nMean and maximum of the number of legal moves by ply:\n\n| plies | plain | avoid | quiet | quiet+ |\n| --- | --- | --- | --- | --- |\n");
    for (int b = 0; b < kBuckets; ++b) {
        bool any = false;
        for (const Stats& s : all) any |= s.bucketN[b] > 0;
        if (!any) continue;
        if (b == kBuckets - 1) std::printf("| %d and later |", b * kBucketPlies);
        else std::printf("| %d to %d |", b * kBucketPlies, (b + 1) * kBucketPlies - 1);
        for (const Stats& s : all) {
            if (s.bucketN[b]) std::printf(" %.0f, %u (%llu) |", double(s.bucketSum[b]) / double(s.bucketN[b]), s.bucketMax[b], (unsigned long long)s.bucketN[b]);
            else std::printf(" |");
        }
        std::printf("\n");
    }
    std::printf("\n(mean, maximum, and the number of positions in brackets)\n");

    std::printf("\nShare of positions by number of legal moves:\n\n| legal moves | plain | avoid | quiet | quiet+ |\n| --- | --- | --- | --- | --- |\n");
    for (int lo = 0; lo < kHist; lo += 500) {
        bool any = false;
        std::string rowText;
        for (const Stats& s : all) {
            uint64_t c = 0;
            for (int i = lo; i < std::min(lo + 500, kHist); ++i) c += s.hist[i];
            any |= c > 0;
            rowText += " " + num(100.0 * double(c) / double(s.positions), 3) + " % |";
        }
        if (any) std::printf("| %d to %d |%s\n", lo, lo + 499, rowText.c_str());
    }
    std::printf("\nPositions with the most legal moves:\n\n");
    for (size_t i = 0; i < all.size(); ++i)
        std::printf("- `%s`, %u moves at ply %d: `%s`\n", variants[i].name, all[i].maxMoves, all[i].maxPly, all[i].maxSfen.c_str());

    std::printf("\n## 2. Cost per position\n\nAMD Ryzen Threadripper 2990WX, one thread, the machine otherwise idle.\n");
    for (size_t i = 0; i < all.size(); ++i) {
        if (i == 3) continue;   // quiet+ adds nothing to the timings
        timings(variants[i].name, all[i].sample);
    }
    return 0;
}
