#include "players.h"

#include "movegen_impl.h"   // mayReach, attacksRoyal, genPiece: the engine's one-attacker tests

#include <algorithm>
#include <bit>
#include <chrono>
#include <limits>

namespace tkaz {

namespace {

class EnginePlayer : public Player {
public:
    explicit EnginePlayer(const PlayerOptions& opt) : opt_(opt) {}
    int choose(Game& game, const MoveList& legal, Rng& rng) override { return chooseMove(game, legal, rng, opt_); }

private:
    PlayerOptions opt_;
};

const float kNone = std::numeric_limits<float>::infinity();

// For every square: the cheapest piece that can get there, and the cheapest standing elsewhere.
struct Cheapest {
    float v1[NSQ], v2[NSQ];
    Sq from1[NSQ];
    void clear() {
        std::fill(v1, v1 + NSQ, kNone);
        std::fill(v2, v2 + NSQ, kNone);
        std::fill(from1, from1 + NSQ, Sq(-1));
    }
    void add(Sq x, Sq from, float v) {
        if (from == from1[x]) {
            v1[x] = std::min(v1[x], v);
        } else if (v < v1[x]) {
            v2[x] = v1[x];
            v1[x] = v;
            from1[x] = from;
        } else if (v < v2[x]) {
            v2[x] = v;
        }
    }
    float any(Sq x) const { return v1[x]; }
    float otherThan(Sq x, Sq from) const { return from1[x] == from ? v2[x] : v1[x]; }
};

}  // namespace

std::unique_ptr<Player> makePlayer(const std::string& name, const PieceValues* values) {
    PlayerOptions opt;
    if (name == "random") return std::make_unique<EnginePlayer>(opt);
    if (name == "avoid") {
        opt.avoidLoss = true;
        return std::make_unique<EnginePlayer>(opt);
    }
    if (name == "nomate") {
        opt.mate = false;
        return std::make_unique<EnginePlayer>(opt);
    }
    if (name == "baseline" && values) return std::make_unique<BaselinePlayer>(*values);
    return nullptr;
}

// True if the piece on `s` could capture a piece standing on `k` with one move. Exact: for a piece
// with a range capture the generator is asked, for every other piece the engine's direct test.
static bool attacks(const Position& pos, Sq s, Sq k) {
    const Piece p = pos.board[s];
    if (!mayReach(p, s, k)) return false;
    if (g_info[p].nRange) {
        AttackSink sink{&k, 1};
        return genPiece(pos, s, sink);
    }
    return attacksRoyal(pos, s, k);
}

void BaselinePlayer::score(Position& pos, const MoveList& legal, std::vector<float>& out) {
    const Side us = pos.stm, them = other(us);
    const Piece* b = pos.board;
    out.assign(legal.size(), 0.0f);

    // What an attacked piece stands to lose: all of it if nothing defends it, else the difference
    // to the cheapest attacker.
    auto exposure = [&](float value, float attacker, bool defended) {
        if (attacker == kNone) return 0.0f;
        return defended ? std::max(0.0f, value - attacker) : value;
    };

    // The pieces of ours that are under attack as the position stands, the royals aside (they are
    // judged after the move). The two most exposed are kept: one of them may be the piece that moves.
    static thread_local Cheapest oppTakes, weDefend;
    oppTakes.clear();
    weDefend.clear();
    generateLegalFor(pos, them, opp_);
    for (const Move& m : opp_.moves) {
        const float v = v_.of(pos, b[m.from]);
        const Sq* c = opp_.capsOf(m);
        for (int i = 0; i < m.ncap; ++i)
            if (sideOf(b[c[i]]) == us) oppTakes.add(c[i], m.from, v);
    }
    generateDefences(pos, us, defMine_);
    for (const Defence& d : defMine_) weDefend.add(d.to, d.from, v_.of(pos, b[d.from]));
    float worst1 = 0, worst2 = 0;
    Sq worstSq = -1;
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.occ[us][y] & ~pos.royalOcc[us][y];
        while (bits) {
            const Sq s = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
            const float e = exposure(v_.of(pos, b[s]), oppTakes.any(s), weDefend.any(s) != kNone);
            if (e > worst1) {
                worst2 = worst1;
                worst1 = e;
                worstSq = s;
            } else if (e > worst2) {
                worst2 = e;
            }
        }
    }

    watch_.reset(pos, us);
    static const int kingNotation = notationOf(pieceFromToken("KI"));
    const Piece king = makePiece(us, kingNotation);
    Undo u;
    for (size_t i = 0; i < legal.size(); ++i) {
        const Move& m = legal[i];
        const Sq* c = legal.capsOf(m);
        const Piece mover = b[m.from];
        const bool moverRoyal = g_info[mover].royal;
        float gain = 0;
        bool worstGone = false;
        for (int k = 0; k < m.ncap; ++k) {
            const Piece q = b[c[k]];
            gain += sideOf(q) == us ? -v_.of(pos, q) : v_.of(pos, q);
            if (c[k] == worstSq) worstGone = true;
        }
        float value = v_.of(pos, mover);
        if (m.promote) {
            const float pv = v_.of(g_info[mover].promotedId);
            gain += pv - value;
            value = pv;
        }
        // the most valuable other piece under attack
        const float lossRest = (worstSq == m.from && m.to != m.from) || worstGone ? worst2 : worst1;

        makeMove(pos, m, c, u);
        // the moved piece on its destination, in the position after the move
        float lossMoved = 0;
        if (!moverRoyal && value > lossRest) {
            float attacker = kNone;
            for (int y = 0; y < N; ++y) {
                uint64_t bits = pos.occ[them][y];
                while (bits) {
                    const Sq s = makeSq(std::countr_zero(bits), y);
                    bits &= bits - 1;
                    const float av = v_.of(pos, b[s]);
                    if (av < attacker && attacks(pos, s, m.to)) attacker = av;
                }
            }
            if (attacker != kNone) {
                bool defended = false;
                for (int y = 0; y < N && !defended; ++y) {
                    uint64_t bits = pos.occ[us][y];
                    while (bits && !defended) {
                        const Sq s = makeSq(std::countr_zero(bits), y);
                        bits &= bits - 1;
                        defended = s != m.to && attacks(pos, s, m.to);
                    }
                }
                lossMoved = exposure(value, attacker, defended);
            }
        }
        // royals, exactly
        float lossRoyal = 0;
        const int attacked = watch_.attackedIn(pos);
        if (attacked > 0) {
            lossRoyal = v_.of(pos, king);   // one royal, by the number left
            if (attacked == pos.royals[us] && canCaptureAllRoyals(pos, them)) lossRoyal = v_.lastRoyal;
        }
        unmakeMove(pos, u);
        out[i] = gain - std::max(lossRoyal, std::max(lossMoved, lossRest));
    }
}

float BaselinePlayer::bestSet(Position& pos, const MoveList& legal, std::vector<uint32_t>& out) {
    score(pos, legal, scores_);
    float best = -kNone;
    for (float s : scores_) best = std::max(best, s);
    out.clear();
    const float eps = 1e-4f * std::max(1.0f, std::abs(best));
    for (size_t k = 0; k < scores_.size(); ++k)
        if (scores_[k] >= best - eps) out.push_back(uint32_t(k));
    return best;
}

int BaselinePlayer::choose(Game& game, const MoveList& legal, Rng& rng, BaselineInfo* info) {
    Position& pos = game.pos;
    if (info) *info = BaselineInfo{};
    int i = findWinIn1(pos, legal);
    if (i < 0) {
        for (int start = 0; (i = findWinIn3(pos, legal, start)) >= 0; start = i + 1)
            if (game.occurrencesAfter(legal[size_t(i)], legal.capsOf(legal[size_t(i)])) < 3) break;
    }
    if (i >= 0) {
        if (info) info->mate = true;
        return i;
    }
    const float best = bestSet(pos, legal, bestMoves_);
    if (info) {
        info->best = best;
        info->candidates = int(bestMoves_.size());
    }
    return int(bestMoves_[rng.below(bestMoves_.size())]);
}

const char* MatchRecord::endReason() const {
    if (hitLimit) return "move_limit";
    switch (status.reason) {
        case EndReason::RoyalsCaptured: return "royals_captured";
        case EndReason::RepetitionDraw: return "repetition_draw";
        case EndReason::MutualPerpetualDraw: return "mutual_perpetual_check_draw";
        case EndReason::PerpetualCheck: return "perpetual_check_loss";
        case EndReason::NoLegalMove: return "no_legal_move";
        default: return "none";
    }
}

MatchRecord playMatchGame(uint64_t seed, Player& sente, Player& gote, int limit, bool recordMoves,
                          const std::string& startSfen) {
    MatchRecord rec;
    rec.seed = seed;
    Position start;
    loadSfen(startSfen.empty() ? std::string_view(kStartSfen) : std::string_view(startSfen), start);
    rec.startSfen = toSfen(start, 1);
    Game game(start);
    Rng rng(seed);
    MoveList legal;
    const auto t0 = std::chrono::steady_clock::now();
    while (true) {
        generateLegal(game.pos, legal);
        const Status st = game.status(legal.size() ? 1 : 0);
        if (st.over) {
            rec.status = st;
            break;
        }
        if (int(game.plies()) >= limit) {
            rec.hitLimit = true;
            break;
        }
        const Side by = game.pos.stm;
        const int i = (by == SENTE ? sente : gote).choose(game, legal, rng);
        const int before = game.pos.royals[other(by)];
        if (recordMoves) rec.moves.push_back(moveString(legal[size_t(i)]));
        game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
        for (int r = game.pos.royals[other(by)]; r < before; ++r)
            rec.royalCaptures.push_back(RoyalCapture{int(game.plies()), by, game.pos.royals[other(by)]});
    }
    rec.plies = int(game.plies());
    rec.piecesLeft[SENTE] = game.pos.pieces[SENTE];
    rec.piecesLeft[GOTE] = game.pos.pieces[GOTE];
    rec.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    rec.finalSfen = toSfen(game.pos, 1 + rec.plies);
    return rec;
}

}  // namespace tkaz
