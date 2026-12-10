#include "audit.h"

#include "players.h"
#include "search.h"

#include <cmath>
#include <limits>

namespace tkaz {

namespace {

bool isRoyalOf(const Position& pos, Sq s, Side side) {
    const Piece p = pos.board[s];
    return p && sideOf(p) == side && g_info[p].royal;
}

int royalsAmong(const Position& pos, const Sq* caps, int n, Side side) {
    int count = 0;
    for (int k = 0; k < n; ++k) count += isRoyalOf(pos, caps[k], side);
    return count;
}

// After the mover's move `m` (a capture of a royal): can the opponent capture the piece that moved, or a
// royal of the mover? `pos` is changed and restored.
bool punished(Position& pos, const Move& m, const Sq* caps, MoveList& opp) {
    const Side us = pos.stm;
    Undo u;
    makeMove(pos, m, caps, u);
    bool hit = false;
    if (pos.royals[other(us)] > 0) {
        generateLegal(pos, opp);
        for (const Move& r : opp.moves) {
            const Sq* c = opp.capsOf(r);
            for (int k = 0; k < r.ncap && !hit; ++k) hit = c[k] == m.to || isRoyalOf(pos, c[k], us);
            if (hit) break;
        }
    }
    unmakeMove(pos, u);
    return hit;
}

}  // namespace

std::string scanGame(const GameData& g, const PieceValues& values, const ScanOptions& opt, std::vector<PlyScan>& out) {
    Position start;
    const std::string err = loadSfen(g.startSfen, start);
    if (!err.empty()) return "start position: " + err;
    Game game(start);
    Context ctx, prevCtx;
    ctx.ply = int(g.h.startPly);
    ctx.sinceIrreversible = g.h.startSinceIrreversible;
    size_t moves = g.plies.size();
    if (moves > 0 && (g.plies.back().flags & kPlyNoMove)) --moves;
    out.assign(moves, PlyScan{});
    const float nan = std::numeric_limits<float>::quiet_NaN();
    MoveList legal, opp;
    std::vector<float> scores;
    Encoder enc(values);
    Encoded encoded;
    BaselinePlayer baseline(values);
    Position prev;
    Sq caps[256];
    const bool ended = g.h.end >= uint8_t(EpisodeEnd::RoyalsCaptured) && g.h.end <= uint8_t(EpisodeEnd::NoLegalMove);
    for (size_t t = 0; t <= moves; ++t) {
        Position& pos = game.pos;
        const Side us = pos.stm, them = other(us);
        const bool audit = opt.royalAudit && (t < moves || !ended);
        const bool capture = opt.captureEvery > 0 && t < moves && t % size_t(opt.captureEvery) == 0;
        if (audit || capture) generateLegal(pos, legal);
        if (audit) {
            // Can the mover capture a royal? Then the move before left one capturable.
            bool capturable = false;
            for (const Move& m : legal.moves)
                if (royalsAmong(pos, legal.capsOf(m), m.ncap, them)) {
                    capturable = true;
                    break;
                }
            if (capturable && t > 0) {
                PlyScan& before = out[t - 1];
                before.audit |= kAuditLeftRoyal;
                enc.encode(prev, prevCtx, encoded);
                for (uint8_t r : encoded.royalsAfter)
                    if (r == 0) {
                        before.audit |= kAuditCouldKeep;
                        break;
                    }
            }
            if (t < moves && capturable) {
                PlyScan& s = out[t];
                s.audit |= kAuditRoyalCapturable;
                const PlyRecord& p = g.plies[t];
                if (p.engineIndex >= legal.size() || legal.size() != p.legal) return "ply " + std::to_string(t) + ": the record does not fit the legal moves";
                const Move played = legal[p.engineIndex];
                if (royalsAmong(pos, legal.capsOf(played), played.ncap, them) && !punished(pos, played, legal.capsOf(played), opp))
                    s.audit |= kAuditRoyalFree | kAuditTookFree;
                for (size_t i = 0; i < legal.size() && !(s.audit & kAuditRoyalFree); ++i) {
                    const Move m = legal[i];
                    if (royalsAmong(pos, legal.capsOf(m), m.ncap, them) && !punished(pos, m, legal.capsOf(m), opp)) s.audit |= kAuditRoyalFree;
                }
                if (s.audit & kAuditRoyalFree) {
                    if (p.kind == kPlyEngine) s.byRule = findWinIn1(pos, legal) >= 0 || findWinIn3(pos, legal) >= 0;
                    else s.byRule = p.kind == uint8_t(RootKind::Win1) || p.kind == uint8_t(RootKind::Win3);
                }
            }
        }
        if (t == moves) break;
        PlyScan& s = out[t];
        for (int sq = 0; sq < NSQ; ++sq) {
            const Piece p = pos.board[sq];
            if (p) s.material[sideOf(p)] += values.of(pos, p);
        }
        for (int side = 0; side < 2; ++side) {
            s.pieces[side] = uint16_t(pos.pieces[side]);
            s.royals[side] = uint8_t(std::min(pos.royals[side], 255));
        }
        s.sinceIrreversible = uint16_t(std::min(ctx.sinceIrreversible, 65535));
        const Move m = g.move(t, caps);
        s.captures = m.ncap;
        s.royalsTaken = uint8_t(royalsAmong(pos, caps, m.ncap, them));
        s.promoted = m.promote;
        s.regret = s.captureMargin = nan;
        if (capture) {
            const PlyRecord& p = g.plies[t];
            if (p.engineIndex >= legal.size() || legal.size() != p.legal) return "ply " + std::to_string(t) + ": the record does not fit the legal moves";
            baseline.score(pos, legal, scores);
            const float none = -std::numeric_limits<float>::infinity();
            float best = none, quiet = none, taking = none;
            for (size_t i = 0; i < legal.size(); ++i) {
                best = std::max(best, scores[i]);
                float& kind = legal[i].ncap ? taking : quiet;
                kind = std::max(kind, scores[i]);
            }
            s.audit |= kAuditScored;
            s.regret = best - scores[p.engineIndex];
            if (quiet != none && taking != none) {
                s.captureMargin = taking - quiet;
                if (taking >= quiet + 1) s.audit |= kAuditWinningCapture;
                if (legal[p.engineIndex].ncap && scores[p.engineIndex] >= quiet + 1) s.audit |= kAuditTookWinning;
            }
        }
        if (opt.royalAudit) {
            prev = pos;
            prevCtx = ctx;
            prevCtx.occurrences = 1;
        }
        game.play(m, caps);
        advanceContext(ctx, m, caps);
    }
    if (toSfen(game.pos, ctx.ply + 1) != g.finalSfen) return "the replay does not end in the final position of the record";
    return "";
}

}  // namespace tkaz
