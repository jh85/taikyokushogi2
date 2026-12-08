#include "encode.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <numeric>

namespace tkaz {

namespace {

const int kLimits[kSlideClasses] = {1, 2, 3, 4, 5, 7, N - 1};   // the engine stores "unlimited" as 35

struct LeapTable {
    int8_t off[kLeaps][2];
    int count = 0;
    LeapTable() {
        // The offsets that occur in the piece data, from the mover's side, sorted by (dy, dx).
        std::vector<std::pair<int, int>> all;
        for (int n = 0; n < NNOT; ++n) {
            const PieceInfo& pi = g_info[makePiece(SENTE, n)];
            for (int i = 0; i < pi.nLeap; ++i) all.emplace_back(pi.leapDy[i], pi.leapDx[i]);
        }
        std::sort(all.begin(), all.end());
        all.erase(std::unique(all.begin(), all.end()), all.end());
        count = int(all.size());
        for (int i = 0; i < count && i < kLeaps; ++i) {
            off[i][0] = int8_t(all[size_t(i)].second);
            off[i][1] = int8_t(all[size_t(i)].first);
        }
    }
    int index(int dx, int dy) const {
        for (int i = 0; i < kLeaps; ++i)
            if (off[i][0] == dx && off[i][1] == dy) return i;
        return -1;
    }
};
const LeapTable& leapTable() {
    static const LeapTable t;
    return t;
}

// The kDescOwn features of one piece, in board directions with Sente as the mover.
void describe(Piece p, float* f) {
    const PieceInfo& pi = g_info[p];
    for (int d = 0; d < 8; ++d) {
        const int lim = pi.slideLimDir[d];
        if (lim)
            for (int c = 0; c < kSlideClasses; ++c)
                if (kLimits[c] == lim) f[d * kSlideClasses + c] = 1;
        float* s = f + kDescSlides + d * 4;
        s[0] = float(pi.flyMask >> d & 1);
        s[1] = float(pi.jump3Mask >> d & 1);
        s[2] = float(pi.rangeMask >> d & 1);
        s[3] = float(pi.hookMask >> d & 1);
    }
    float* l = f + kDescSlides + kDescSpecialSlides;
    for (int i = 0; i < pi.nLeap; ++i) {
        const int k = leapTable().index(pi.leapDx[i], pi.leapDy[i]);
        if (k >= 0) l[k] = 1;
    }
    float* sp = l + kLeaps;
    sp[0] = pi.lion;
    sp[1] = pi.eagle;
    sp[2] = pi.dove;
    float* st = sp + kDescSpecial;
    st[std::min<int>(pi.tier, 4)] = 1;
    st[5] = pi.royal;
    st[6] = pi.promoted;
    st[7] = pi.canPromote;
}

inline uint8_t clip255(uint32_t v) { return uint8_t(v > 255 ? 255 : v); }
inline float log2p1(double v) { return float(std::log2(1.0 + v)); }

}  // namespace

const int8_t (*leapOffsets())[2] { return leapTable().off; }

void descriptorTable(float* out) {
    std::fill(out, out + size_t(kTokens) * kDesc, 0.0f);
    for (int id = 1; id < kTokens; ++id) {
        // Token ids are the engine's piece ids with Sente as the mover, and the engine's tables hold
        // every piece's moves in board directions: an opponent's piece is already turned.
        const Piece p = Piece(id);
        float* row = out + size_t(id) * kDesc;
        row[0] = sideOf(p) == SENTE ? 1.0f : -1.0f;
        describe(p, row + 1);
        if (g_info[p].promotedId) describe(g_info[p].promotedId, row + 1 + kDescOwn);
    }
}

uint8_t valueCode(float v) {
    const double c = std::round(16.0 * std::log2(1.0 + double(v)));
    return uint8_t(c < 0 ? 0 : c > 255 ? 255 : c);
}

void Encoder::sortMoves(const Position& pos, const MoveList& legal, Encoded& out) {
    const Side us = pos.stm;
    const size_t n = legal.size();
    // emptied squares of every move, in the frame, sorted
    capBegin_.resize(n + 1);
    sortedCaps_.clear();
    key_.resize(n);
    for (size_t i = 0; i < n; ++i) {
        const Move& m = legal[i];
        capBegin_[i] = uint32_t(sortedCaps_.size());
        const Sq* c = legal.capsOf(m);
        for (int k = 0; k < m.ncap; ++k) sortedCaps_.push_back(frameSq(us, c[k]));
        std::sort(sortedCaps_.begin() + capBegin_[i], sortedCaps_.end());
        const bool returning = m.to == m.from && !m.promote;
        const uint64_t f = returning ? 0 : uint64_t(frameSq(us, m.from)) + 1;
        const uint64_t t = returning ? 0 : uint64_t(frameSq(us, m.to)) + 1;
        const uint64_t c0 = m.ncap > 0 ? uint64_t(sortedCaps_[capBegin_[i]]) + 1 : 0;
        const uint64_t c1 = m.ncap > 1 ? uint64_t(sortedCaps_[capBegin_[i] + 1]) + 1 : 0;
        key_[i] = f << 48 | t << 36 | uint64_t(m.promote) << 35 | c0 << 22 | c1 << 9 | uint64_t(std::min<int>(m.ncap, 511));
    }
    capBegin_[n] = uint32_t(sortedCaps_.size());
    perm_.resize(n);
    std::iota(perm_.begin(), perm_.end(), 0u);
    std::sort(perm_.begin(), perm_.end(), [&](uint32_t a, uint32_t b) {
        if (key_[a] != key_[b]) return key_[a] < key_[b];
        // same start, end, promotion, first two emptied squares and number of them: compare the rest
        const Sq* ca = sortedCaps_.data() + capBegin_[a];
        const Sq* cb = sortedCaps_.data() + capBegin_[b];
        const size_t na = capBegin_[a + 1] - capBegin_[a];
        for (size_t k = 2; k < na; ++k)
            if (ca[k] != cb[k]) return ca[k] < cb[k];
        return a < b;   // not reached for a legal move list: (start, end, promotion, emptied squares) is unique
    });
    out.from.resize(n);
    out.to.resize(n);
    out.order.resize(n);
    out.flags.resize(n);
    out.ncap.resize(n);
    out.royalsCaptured.resize(n);
    out.royalsAfter.assign(n, 0);
    out.capMove.clear();
    out.capSq.clear();
    for (size_t j = 0; j < n; ++j) {
        const uint32_t i = perm_[j];
        const Move& m = legal[i];
        const bool returning = m.to == m.from && !m.promote;
        out.from[j] = returning ? kNoSquare : uint16_t(frameSq(us, m.from));
        out.to[j] = returning ? kNoSquare : uint16_t(frameSq(us, m.to));
        out.order[j] = uint16_t(i);
        out.flags[j] = uint8_t((m.promote ? kFlagPromote : 0) | (returning ? kFlagReturning : 0) |
                               (returning && !m.ncap ? kFlagPass : 0) | (m.nLand - 1) << kFlagLandingsShift);
        out.ncap[j] = m.ncap;
        out.royalsCaptured[j] = uint8_t(royalsAmong(pos, other(us), legal.capsOf(m), m.ncap));
        for (uint32_t k = capBegin_[i]; k < capBegin_[i + 1]; ++k) {
            out.capMove.push_back(uint16_t(j));
            out.capSq.push_back(uint16_t(sortedCaps_[k]));
        }
    }
}

void Encoder::encode(Position& pos, const Context& ctx, Encoded& out, MoveList* legalOut) {
    const Side us = pos.stm, them = other(us);
    const Piece* b = pos.board;
    out.mover = us;
    std::memset(out.planes, 0, sizeof(out.planes));
    std::fill(out.global, out.global + kGlobals, 0.0f);
    for (int s = 0; s < NSQ; ++s) {
        const Sq fs = frameSq(us, Sq(s));
        out.board[fs] = frameToken(us, b[s]);
        if (b[s]) out.planes[kValue][fs] = valueCode(v_.of(pos, b[s]));
    }

    // two move lists: the mover's, and the opponent's as if it were to move
    generateLegal(pos, legal_);
    generateLegalFor(pos, them, opp_);
    static thread_local uint32_t count[2][2][NSQ];   // [side][threat, reach][engine square]
    static thread_local float cheap[2][NSQ];
    std::memset(count, 0, sizeof(count));
    std::fill(cheap[0], cheap[0] + 2 * NSQ, -1.0f);
    for (int side = 0; side < 2; ++side) {
        const MoveList& l = side == 0 ? legal_ : opp_;
        for (const Move& m : l.moves) {
            const float v = v_.of(pos, b[m.from]);
            const Sq* c = l.capsOf(m);
            for (int k = 0; k < m.ncap; ++k) {
                ++count[side][0][c[k]];
                if (cheap[side][c[k]] < 0 || v < cheap[side][c[k]]) cheap[side][c[k]] = v;
            }
            if (m.to == m.from) continue;   // returns to its start: it reaches no square, and its start is arbitrary
            ++count[side][1][m.to];
            if (cheap[side][m.to] < 0 || v < cheap[side][m.to]) cheap[side][m.to] = v;
        }
    }
    double hanging[2] = {0, 0};
    for (int s = 0; s < NSQ; ++s) {
        const Sq fs = frameSq(us, Sq(s));
        out.planes[kThreatMover][fs] = clip255(count[0][0][s]);
        out.planes[kThreatOpp][fs] = clip255(count[1][0][s]);
        out.planes[kReachMover][fs] = clip255(count[0][1][s]);
        out.planes[kReachOpp][fs] = clip255(count[1][1][s]);
        if (cheap[0][s] >= 0) out.planes[kCheapMover][fs] = std::max<uint8_t>(1, valueCode(cheap[0][s]));
        if (cheap[1][s] >= 0) out.planes[kCheapOpp][fs] = std::max<uint8_t>(1, valueCode(cheap[1][s]));
        if (b[s]) {
            const Side owner = sideOf(b[s]);
            // a piece is under a capture threat if a move of the other side takes it; a range capture
            // also takes the capturer's own pieces, which is no threat by the opponent
            if (count[owner == us ? 1 : 0][0][s]) hanging[owner == us ? 0 : 1] += v_.of(pos, b[s]);
        }
    }
    // defences of both sides
    for (int side = 0; side < 2; ++side) {
        const Side who = side == 0 ? us : them;
        generateDefences(pos, who, def_);
        uint8_t* cnt = out.planes[side == 0 ? kDefMover : kDefOpp];
        uint8_t* val = out.planes[side == 0 ? kDefValueMover : kDefValueOpp];
        for (const Defence& d : def_) {
            const Sq fs = frameSq(us, d.to);
            if (cnt[fs] < 255) ++cnt[fs];
            const uint8_t code = std::max<uint8_t>(1, valueCode(v_.of(pos, b[d.from])));
            if (!val[fs] || code < val[fs]) val[fs] = code;
        }
    }
    if (ctx.lastKnown) {
        out.planes[kLastFrom][frameSq(us, ctx.lastFrom)] = 1;
        out.planes[kLastTo][frameSq(us, ctx.lastTo)] = 1;
        for (Sq c : ctx.lastCaptured) out.planes[kLastCaptured][frameSq(us, c)] = 1;
    }

    // moves, and what needs the move to be made
    sortMoves(pos, legal_, out);
    watch_.reset(pos, us);
    Undo u;
    for (size_t j = 0; j < out.moves(); ++j) {
        const Move& m = legal_[out.order[j]];
        makeMove(pos, m, legal_.capsOf(m), u);
        if (pos.royals[them] > 0 && canCaptureAllRoyals(pos, us)) out.flags[j] |= kFlagCheck;
        out.royalsAfter[j] = uint8_t(std::min(255, watch_.attackedIn(pos)));
        unmakeMove(pos, u);
    }

    // global features
    float* g = out.global;
    auto oneHot = [&](int base, int index) { g[base + std::clamp(index, 0, 2)] = 1; };
    if (pos.royals[us] > 0) oneHot(kGRoyalsMover, pos.royals[us] - 1);
    if (pos.royals[them] > 0) oneHot(kGRoyalsOpp, pos.royals[them] - 1);
    oneHot(kGAttackedMover, watch_.attackedNow());
    oneHot(kGAttackedOpp, attackedRoyals(pos, them));
    g[kGInCheck] = canCaptureAllRoyals(pos, them) ? 1.0f : 0.0f;
    oneHot(kGOccurrence, ctx.occurrences - 1);
    g[kGSinceIrreversible] = log2p1(ctx.sinceIrreversible) / 14;
    g[kGPly] = log2p1(ctx.ply) / 14;
    g[kGMaterialMover] = log2p1(v_.material(pos, us)) / 16;
    g[kGMaterialOpp] = log2p1(v_.material(pos, them)) / 16;
    g[kGPiecesMover] = float(pos.pieces[us]) / 402;
    g[kGPiecesOpp] = float(pos.pieces[them]) / 402;
    g[kGHangingMover] = log2p1(hanging[0]) / 16;
    g[kGHangingOpp] = log2p1(hanging[1]) / 16;
    g[kGMovesMover] = log2p1(double(legal_.size())) / 13;
    g[kGMovesOpp] = log2p1(double(opp_.size())) / 13;
    if (legalOut) *legalOut = legal_;
}

}  // namespace tkaz
