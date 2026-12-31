// The Gumbel search (design 6): see search.h.
#include "search.h"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstring>
#include <limits>
#include <numeric>

namespace tkaz {

namespace {

constexpr float kNegInf = -std::numeric_limits<float>::infinity();

bool samePosition(const Position& a, const Position& b) {
    return a.hash == b.hash && a.stm == b.stm && a.pieces[SENTE] == b.pieces[SENTE] && a.pieces[GOTE] == b.pieces[GOTE] &&
           std::memcmp(a.board, b.board, sizeof(a.board)) == 0;
}

// The result of a fourth occurrence (spec 6), for the side `view`.
Wdl repetitionResult(const bool all[2], Side view) {
    if (all[SENTE] == all[GOTE]) return Wdl::draw();        // plain repetition, or both gave check throughout
    const Side loser = all[SENTE] ? SENTE : GOTE;           // perpetual check loses
    return loser == view ? Wdl::loss() : Wdl::win();
}

float valueOfCode(uint8_t code) { return std::exp2(float(code) / 16.0f) - 1.0f; }

void softmaxInPlace(const std::vector<float>& logit, std::vector<float>& out) {
    out.resize(logit.size());
    float mx = kNegInf;
    for (float x : logit) mx = std::max(mx, x);
    double sum = 0;
    for (size_t i = 0; i < logit.size(); ++i) {
        out[i] = logit[i] == kNegInf ? 0.0f : std::exp(logit[i] - mx);
        sum += out[i];
    }
    const float inv = sum > 0 ? float(1.0 / sum) : 0.0f;
    for (float& x : out) x *= inv;
}

}  // namespace

double Search::uniform() { return double(rng_->next() >> 11) * (1.0 / 9007199254740992.0); }

int Search::newNode() {
    if (used_ == nodes_.size()) nodes_.push_back(std::make_unique<Node>());
    Node& nd = *nodes_[used_];
    nd.edges.clear();
    nd.logit.clear();
    nd.prior.clear();
    nd.parent = -1;
    nd.parentMove = 0;
    nd.irreversibleIn = nd.checkIn = nd.decided = nd.expanded = false;
    nd.visits = 0;
    nd.raw = Wdl();
    nd.rootSide = true;
    nd.near = 0;
    nd.claim = false;
    return int(used_++);
}

Search::Edge* Search::findEdge(Node& nd, int move) {
    for (Edge& e : nd.edges)
        if (e.move == move) return &e;
    return nullptr;
}

int Search::occurrencesBefore(const Position& p, int parent, bool lastGaveCheck, bool allChecks[2]) const {
    int count = 0;
    allChecks[0] = allChecks[1] = true;
    bool acc[2] = {true, true};                 // over the plies between the node looked at and `p`
    if (!lastGaveCheck) acc[other(p.stm)] = false;
    int c = parent;
    bool reachesGame = true;
    while (true) {
        const Node& nc = *nodes_[size_t(c)];
        if (c == 0) break;                      // the root is the game's present position: counted below
        if (samePosition(nc.pos, p)) {
            ++count;
            allChecks[0] = acc[0];
            allChecks[1] = acc[1];
        }
        if (nc.irreversibleIn) {
            reachesGame = false;
            break;
        }
        if (!nc.checkIn) acc[other(nc.pos.stm)] = false;
        c = nc.parent;
    }
    if (reachesGame) {
        const Game::Seen s = game_->seen(p);
        if (s.count > 0) {
            count += s.count;
            allChecks[0] = acc[0] && s.allChecks[0];
            allChecks[1] = acc[1] && s.allChecks[1];
        }
    }
    return count;
}

bool Search::winIn3Exact(Position& p, const MoveList& legal, int w, bool pInGame) {
    // findWinIn3 does not look at repetition. The win stands if neither its first move nor any reply
    // can complete a fourth occurrence; the last move is a capture and cannot.
    const Move& a = legal[size_t(w)];
    if (a.ncap || a.promote) return true;       // nothing before it can occur again
    const Position start = p;
    Undo ua, ub;
    makeMove(p, a, legal.capsOf(a), ua);
    bool exact = game_->seen(p).count < 3;
    if (exact) {
        generateLegal(p, scratch2_);
        for (size_t i = 0; i < scratch2_.size() && exact; ++i) {
            const Move& b = scratch2_[i];
            if (b.ncap || b.promote) continue;
            makeMove(p, b, scratch2_.capsOf(b), ub);
            const int before = game_->seen(p).count + (!pInGame && samePosition(p, start) ? 1 : 0);
            unmakeMove(p, ub);
            exact = before < 3;
        }
    }
    unmakeMove(p, ua);
    return exact;
}

Wdl Search::fourthOccurrence(const bool all[2], Side view, Side completer) const {
    const float c = params_.repetitionCost;
    if (c > 0 && !all[SENTE] && !all[GOTE]) return view == completer ? Wdl{0, 1 - c, c} : Wdl{c, 1 - c, 0};
    return repetitionResult(all, view);
}

bool Search::decide(int node) {
    Node& nd = *nodes_[size_t(node)];
    const Side x = nd.pos.stm;
    auto set = [&](Wdl v) {
        nd.raw = v;
        nd.decided = true;
        return true;
    };
    // The rules, in the order of Game::status.
    if (nd.pos.royals[x] == 0) return set(Wdl::loss());
    if (nd.pos.royals[other(x)] == 0) return set(Wdl::win());
    nd.ctx.occurrences = 1;
    bool all[2] = {true, true};
    int before = 0;
    if (nd.parent >= 0 && !nd.irreversibleIn) {
        before = occurrencesBefore(nd.pos, nd.parent, nd.checkIn, all);
        if (before >= 3) return set(fourthOccurrence(all, x, other(x)));   // the move into the node completed it
        nd.ctx.occurrences = before + 1;
    }
    // Not a rule, but exact: the mover captures all royals with its next move.
    if (canCaptureAllRoyals(nd.pos, x)) return set(Wdl::win());
    // A convention (SearchParams::repetition 2): a position that has occurred before is not searched further.
    if (params_.repetition >= 2 && before >= 1) return set(repetitionResult(all, x));
    return false;
}

bool Search::prepare(int node) {
    Node& nd = *nodes_[size_t(node)];
    encoder_.encode(nd.pos, nd.ctx, nd.enc, &nd.legal);
    if (!safetyPass(node)) return false;
    if (params_.repetition >= 1) findClaim(node);
    return true;
}

bool Search::rootCanRepeat() {
    Node& root = *nodes_[0];
    if (game_->keptPositions() < 5) return false;      // too few positions that can occur again for a fourth occurrence
    claimPos_ = root.pos;
    for (size_t i = 0; i < root.legal.size(); ++i) {
        const Move& m = root.legal[i];
        if (m.ncap || m.promote) continue;
        Undo u;
        makeMove(claimPos_, m, root.legal.capsOf(m), u);
        const bool ends = game_->seen(claimPos_).count >= 3;
        unmakeMove(claimPos_, u);
        if (ends) return true;
    }
    return false;
}

void Search::findClaim(int node) {
    Node& nd = *nodes_[size_t(node)];
    nd.claim = false;
    // A fourth occurrence has three before it, each at least two plies after the one before: six plies
    // lie between the first and the position after the move. Positions that can occur again: those
    // the game keeps, the root, and the path to this node.
    if (node == 0) return;
    size_t depth = 0;
    for (int c = node; c != 0 && !nodes_[size_t(c)]->irreversibleIn; c = nodes_[size_t(c)]->parent) ++depth;
    if (game_->keptPositions() + depth < 5) return;
    const Side x = nd.pos.stm;
    const size_t n = nd.enc.moves();
    claimPos_ = nd.pos;
    for (size_t i = 0; i < n; ++i) {
        if (nd.logit[i] == kNegInf) continue;   // a proven loss (one that ends by a fourth occurrence is not marked)
        const Move& m = nd.legal[nd.enc.order[i]];
        if (m.ncap || m.promote) continue;
        Undo u;
        makeMove(claimPos_, m, nd.legal.capsOf(m), u);
        bool all[2];
        const bool ends = occurrencesBefore(claimPos_, node, (nd.enc.flags[i] & kFlagCheck) != 0, all) >= 3;
        unmakeMove(claimPos_, u);
        if (!ends) continue;
        const Wdl r = fourthOccurrence(all, x, x);
        if (!nd.claim || r.scalar() > nd.claimValue.scalar()) {
            nd.claim = true;
            nd.claimValue = r;
        }
        if (r.scalar() >= 1.0f) break;
    }
}

bool Search::safetyPass(int node) {
    Node& nd = *nodes_[size_t(node)];
    const size_t n = nd.enc.moves();
    if (n == 0) {                               // no legal move: the side to move has lost (spec 6)
        nd.raw = Wdl::loss();
        nd.decided = true;
        return false;
    }
    // The royal-safety pass. A move that leaves all of the mover's royals capturable with one move is a
    // proven loss and gets no prior, unless it ends the game by a fourth occurrence: then the rule decides.
    const Side us = nd.pos.stm;
    nd.logit.assign(n, 0.0f);
    size_t safe = 0;
    int unsafeCount = 0;
    for (size_t i = 0; i < n; ++i) {
        const Move& m = nd.legal[nd.enc.order[i]];
        const Sq* caps = nd.legal.capsOf(m);
        const int left = nd.pos.royals[us] - (m.ncap ? royalsAmong(nd.pos, us, caps, m.ncap) : 0);
        bool unsafe = false;
        if (left <= 0) {
            // it captures its own last royal (a win all the same if it takes all of the opponent's)
            unsafe = int(nd.enc.royalsCaptured[i]) < nd.pos.royals[other(us)];
        } else if (int(nd.enc.royalsAfter[i]) >= left) {
            // Every royal can be captured by itself. With one royal that is the test; with more, one
            // move of the opponent must take them all.
            unsafe = left == 1;
            Undo u;
            if (!unsafe) {
                makeMove(nd.pos, m, caps, u);
                unsafe = canCaptureAllRoyals(nd.pos, other(us));
                unmakeMove(nd.pos, u);
            }
            if (unsafe && left > 0 && !m.ncap && !m.promote) {
                // On a copy: occurrencesBefore compares with the positions of the path, this node's among
                // them. (Until 2026-12-31 the move was made on the node's own position, which then counted
                // as an occurrence of the position after the move at every node but the root.)
                claimPos_ = nd.pos;
                makeMove(claimPos_, m, caps, u);
                bool all[2];
                const bool ends = occurrencesBefore(claimPos_, node, (nd.enc.flags[i] & kFlagCheck) != 0, all) >= 3;
                if (ends) unsafe = false;       // judged by the repetition rule when it is visited
            }
        }
        if (unsafe) {
            nd.logit[i] = kNegInf;
            ++unsafeCount;
        } else {
            ++safe;
        }
    }
    if (node == 0) result_.unsafeMoves = unsafeCount;
    if (safe == 0) {                            // every move loses: a loss in 2
        nd.raw = Wdl::loss();
        nd.decided = true;
        return false;
    }
    return true;
}

int Search::makeChild(int parent, int move) {
    const int c = newNode();
    Node& pn = *nodes_[size_t(parent)];
    Node& nd = *nodes_[size_t(c)];
    const Move& m = pn.legal[pn.enc.order[size_t(move)]];
    const Sq* caps = pn.legal.capsOf(m);
    nd.pos = pn.pos;
    Undo u;
    makeMove(nd.pos, m, caps, u);
    nd.parent = parent;
    nd.parentMove = uint16_t(move);
    nd.rootSide = !pn.rootSide;
    nd.irreversibleIn = m.ncap > 0 || m.promote;
    nd.checkIn = (pn.enc.flags[size_t(move)] & kFlagCheck) != 0;
    nd.ctx.ply = pn.ctx.ply + 1;
    nd.ctx.sinceIrreversible = nd.irreversibleIn ? 0 : pn.ctx.sinceIrreversible + 1;
    nd.ctx.lastKnown = true;
    nd.ctx.lastFrom = m.from;
    nd.ctx.lastTo = m.to;
    nd.ctx.lastCaptured.assign(caps, caps + m.ncap);
    pn.edges.push_back(Edge{uint16_t(move), c, 0, Wdl()});
    if (decide(c)) return c;
    if (!prepare(c)) return c;
    pending_.push_back(EvalRequest{&nd.enc, c});
    return c;
}

Wdl Search::leafValue(const Node& nd, const float* valueLogits) const {
    const float mx = std::max(valueLogits[0], std::max(valueLogits[1], valueLogits[2]));
    const float e0 = std::exp(valueLogits[0] - mx), e1 = std::exp(valueLogits[1] - mx), e2 = std::exp(valueLogits[2] - mx);
    const float inv = 1.0f / (e0 + e1 + e2);
    Wdl v{e0 * inv, e1 * inv, e2 * inv};
    if (params_.materialBlend > 0) {
        const Side me = nd.pos.stm, them = other(nd.pos.stm);
        const double mine = params_.materialFlat ? v_.materialFlat(nd.pos, me) : v_.material(nd.pos, me);
        const double theirs = params_.materialFlat ? v_.materialFlat(nd.pos, them) : v_.material(nd.pos, them);
        const float t = std::tanh(float((mine - theirs) / std::max(1.0, mine + theirs)) / params_.materialScale);
        const Wdl mat = t >= 0 ? Wdl{t, 1 - t, 0} : Wdl{0, 1 + t, -t};
        const float b = params_.materialBlend;
        v = Wdl{(1 - b) * v.w + b * mat.w, (1 - b) * v.d + b * mat.d, (1 - b) * v.l + b * mat.l};
    }
    return v;
}

void Search::applyAids(Node& nd) {
    if (params_.priorBoost <= 0) return;
    // The moves the engine can name, with a weight in units of piece value.
    const Encoded& e = nd.enc;
    const size_t n = e.moves();
    work_.assign(n, 0.0f);
    int attackedNow = 0;
    for (int k = 0; k < 3; ++k)
        if (e.global[kGAttackedMover + k] > 0.5f) attackedNow = k;
    size_t cap = 0;
    double total = 0;
    for (size_t i = 0; i < n; ++i) {
        float gain = 0;
        for (; cap < e.capMove.size() && e.capMove[cap] == i; ++cap) {
            const uint16_t sq = e.capSq[cap];
            const float val = valueOfCode(e.planes[kValue][sq]);
            gain += e.board[sq] > NNOT ? val : -val;
        }
        if (!(e.flags[i] & kFlagReturning) && e.planes[kReachOpp][e.to[i]] > 0) gain -= valueOfCode(e.planes[kValue][e.from[i]]);
        float w = std::max(0.0f, gain);
        if (e.royalsCaptured[i] > 0) w += v_.lastRoyal;
        if (int(e.royalsAfter[i]) < attackedNow) w += 0.5f * v_.lastRoyal;
        if (nd.logit[i] == kNegInf) w = 0;
        work_[i] = w;
        total += w;
    }
    if (total <= 0) return;
    const float b = params_.priorBoost;
    for (size_t i = 0; i < n; ++i) {
        if (nd.logit[i] == kNegInf) continue;
        nd.prior[i] = (1 - b) * nd.prior[i] + b * float(work_[i] / total);
        nd.logit[i] = std::log(std::max(nd.prior[i], 1e-30f));
    }
}

void Search::supply(int node, const float* valueLogits, const float* moveLogits, const float* near) {
    Node& nd = *nodes_[size_t(node)];
    nd.near = near ? near[nd.rootSide ? 0 : 1] : 0.0f;
    const size_t n = nd.enc.moves();
    const float temp = node == 0 ? params_.rootPriorTemp : 1.0f;
    for (size_t i = 0; i < n; ++i)
        if (nd.logit[i] != kNegInf) nd.logit[i] = moveLogits[i] / temp;
    softmaxInPlace(nd.logit, nd.prior);
    applyAids(nd);
    nd.raw = leafValue(nd, valueLogits);
    if (nd.claim && nd.raw.scalar() < nd.claimValue.scalar()) nd.raw = nd.claimValue;
    nd.expanded = true;
    ++result_.evaluations;
}

void Search::backup(int node, Wdl value) {
    int c = node;
    ++nodes_[size_t(c)]->visits;
    while (nodes_[size_t(c)]->parent >= 0) {
        Node& cn = *nodes_[size_t(c)];
        Node& pn = *nodes_[size_t(cn.parent)];
        Edge* e = findEdge(pn, cn.parentMove);
        // the mover of this node can have at least what completing a fourth occurrence gives it
        if (cn.claim && value.scalar() < cn.claimValue.scalar()) value = cn.claimValue;
        value = value.flipped();
        ++e->visits;
        e->sum.w += value.w;
        e->sum.d += value.d;
        e->sum.l += value.l;
        ++pn.visits;
        c = cn.parent;
    }
}

bool Search::nearOf(const Node& child, float& near) const {
    if (child.decided) {                 // by the rules: a win for the root's mover is as near as can be; anything else has no nearness
        near = params_.nearWin;
        return (child.rootSide ? child.raw.w : child.raw.l) >= 1.0f;
    }
    near = child.near;
    return child.expanded;
}

float Search::nearReference(const Node& nd) const {
    const float none = std::numeric_limits<float>::quiet_NaN();
    if (params_.nearSlope <= 0 || !nd.rootSide) return none;
    if (mixValue(*nodes_[0]).scalar() < params_.nearThreshold) return none;       // the root's mover is not ahead
    nearWork_.clear();
    float near;
    for (const Edge& e : nd.edges)
        if (e.visits && nearOf(*nodes_[size_t(e.child)], near)) nearWork_.push_back(near);
    if (nearWork_.empty()) return none;
    const size_t mid = nearWork_.size() / 2;
    std::nth_element(nearWork_.begin(), nearWork_.begin() + long(mid), nearWork_.end());
    const float upper = nearWork_[mid];
    if (nearWork_.size() % 2) return upper;
    return 0.5f * (upper + *std::max_element(nearWork_.begin(), nearWork_.begin() + long(mid)));
}

float Search::nearBonus(const Node& nd, const Edge& e, float reference) const {
    float near;
    if (std::isnan(reference) || !e.visits || !nearOf(*nodes_[size_t(e.child)], near)) return 0.0f;
    const float bonus = std::clamp(params_.nearSlope * (near - reference), -params_.nearCap, params_.nearCap);
    // A capture of a royal is never held back: the nearness is not trained to compare the position
    // after it with positions in which that royal still stands to be taken.
    return nd.enc.royalsCaptured[e.move] > 0 ? std::max(bonus, 0.0f) : bonus;
}

Wdl Search::mixValue(const Node& nd) const {
    int total = 0;
    double sumP = 0, w = 0, d = 0, l = 0;
    for (const Edge& e : nd.edges) {
        if (!e.visits) continue;
        total += e.visits;
        const double p = nd.prior[e.move];
        sumP += p;
        w += p * e.sum.w / e.visits;
        d += p * e.sum.d / e.visits;
        l += p * e.sum.l / e.visits;
    }
    if (total == 0 || sumP <= 0) return nd.raw;
    const double k = double(total) / sumP, inv = 1.0 / (1 + total);
    return Wdl{float((nd.raw.w + k * w) * inv), float((nd.raw.d + k * d) * inv), float((nd.raw.l + k * l) * inv)};
}

int Search::selectInterior(const Node& nd) {
    // The deterministic rule of the method: the move whose share of the visits is furthest below its
    // share of the improved policy.
    const size_t n = nd.logit.size();
    int total = 0, most = 0;
    for (const Edge& e : nd.edges) {
        total += e.visits;
        most = std::max<int>(most, e.visits);
    }
    const float mix01 = (mixValue(nd).scalar() + 1) * 0.5f;
    work_.resize(n);
    const float base = sigma(mix01, most);
    for (size_t i = 0; i < n; ++i) work_[i] = nd.logit[i] + base;
    const bool near = params_.nearSlope > 0 && nd.rootSide;
    const float reference = near ? nearReference(nd) : 0.0f;
    for (const Edge& e : nd.edges)
        if (e.visits) {
            float q = e.sum.scalar() / e.visits;
            if (near) q += nearBonus(nd, e, reference);
            work_[e.move] = nd.logit[e.move] + sigma((q + 1) * 0.5f, most);
        }
    float mx = kNegInf;
    for (float x : work_) mx = std::max(mx, x);
    double sum = 0;
    for (size_t i = 0; i < n; ++i) {
        work_[i] = work_[i] == kNegInf ? 0.0f : std::exp(work_[i] - mx);
        sum += work_[i];
    }
    // policy share minus visit share
    const float inv = float(1.0 / sum), invTotal = 1.0f / float(1 + total);
    for (size_t i = 0; i < n; ++i) work_[i] *= inv;
    for (const Edge& e : nd.edges) work_[e.move] -= float(e.visits) * invTotal;
    int best = -1;
    float bestScore = kNegInf;
    for (size_t i = 0; i < n; ++i) {
        if (nd.logit[i] == kNegInf) continue;
        if (work_[i] > bestScore) {
            bestScore = work_[i];
            best = int(i);
        }
    }
    return best;
}

std::vector<std::pair<int, int>> Search::schedule(int candidates, int n) {
    std::vector<std::pair<int, int>> out;
    if (candidates <= 0) return out;
    if (candidates == 1) {
        out.emplace_back(1, 1);
        return out;
    }
    int phases = 0;
    while ((1 << phases) < candidates) ++phases;
    int k = candidates, used = 0;
    for (int p = 0; p < phases; ++p) {
        const int visits = std::max(1, n / (phases * k));
        if (used + k * visits > n && p > 0) break;       // the budget is spent: the ranking stands as it is
        out.emplace_back(k, visits);
        used += k * visits;
        k = std::max(2, (k + 1) / 2);
    }
    // What is left goes to the moves of the last phase.
    const int extra = (n - used) / out.back().first;
    if (extra > 0) out.back().second += extra;
    return out;
}

float Search::score(const RootMove& c, int maxVisits) const {
    const Node& root = *nodes_[0];
    float q = c.visits ? c.q.scalar() : mixValue(root).scalar();
    if (params_.nearSlope > 0 && c.visits) q += c.bonus;
    const float q01 = (q + 1) * 0.5f;
    return c.gumbel + root.logit[c.move] + sigma(q01, maxVisits);
}

void Search::sampleRoot() {
    Node& root = *nodes_[0];
    const size_t n = root.logit.size();
    // Gumbel-top-k: the moves in the order of logit + noise are a sample without replacement.
    std::vector<std::pair<float, uint16_t>> order;
    order.reserve(n);
    for (size_t i = 0; i < n; ++i) {
        if (root.logit[i] == kNegInf) continue;
        float g = 0;
        if (params_.gumbelScale > 0) {
            const double u = std::max(uniform(), 1e-300);
            g = params_.gumbelScale * float(-std::log(-std::log(u)));
        }
        order.emplace_back(g + root.logit[i], uint16_t(i));
    }
    std::stable_sort(order.begin(), order.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    cands_.clear();
    removed_.clear();
    const size_t want = params_.n <= 0 ? 1 : size_t(std::max(1, params_.m));
    const int maxTests = 2 * int(want);
    int held = 0;                               // tested moves that hold
    for (const auto& [key, i] : order) {
        if (cands_.size() == want) break;
        // The budget of the test is used up: no move enters untested while a tested move holds. The
        // search then has fewer moves than m. (Where every tested move loses, untested ones enter.)
        if (params_.rootTest && result_.rootTested >= maxTests && held > 0) break;
        RootMove c;
        c.move = i;
        c.gumbel = key - root.logit[i];
        if (params_.rootTest && result_.rootTested < maxTests) {
            // Does the opponent have a win in 3 after it? (A win in 1 is the royal-safety pass.)
            // The win must hold against repetition too (winIn3Exact). After a capture or promotion
            // nothing of the game can occur again; otherwise the game's positions count.
            const Move& m = root.legal[root.enc.order[i]];
            const Sq* caps = root.legal.capsOf(m);
            const bool irreversible = m.ncap || m.promote;
            bool fired = false;
            if (irreversible || game_->occurrencesAfter(m, caps) < 3) {
                Undo u;
                makeMove(root.pos, m, caps, u);
                if (!root.pos.gameOver()) {
                    generateLegal(root.pos, scratch_);
                    int w = -1;
                    for (int from = 0; (w = findWinIn3(root.pos, scratch_, from)) >= 0; from = w + 1)
                        if (irreversible || winIn3Exact(root.pos, scratch_, w, false)) break;
                    fired = w >= 0;
                }
                unmakeMove(root.pos, u);
            }
            ++result_.rootTested;
            if (fired) {
                ++result_.rootFired;
                c.provenLoss = true;
                c.q = Wdl::loss();
                removed_.push_back(c);
                continue;
            }
            ++held;
        }
        cands_.push_back(c);
    }
    if (cands_.empty()) {
        // Every move tested loses by force. One of them has to be played: the first of the sample.
        cands_.push_back(removed_.front());
        removed_.erase(removed_.begin());
    }
    alive_ = cands_.size();
    phases_ = schedule(int(cands_.size()), params_.n);
    if (params_.evenVisits > 0) {
        // the measurement: one phase, every move in it
        phases_.assign(1, {int(cands_.size()), params_.evenVisits});
        result_.traceMoves.clear();
        for (const RootMove& c : cands_) result_.traceMoves.push_back(c.move);
        result_.trace.assign(cands_.size() * size_t(kTraceSteps), std::numeric_limits<float>::quiet_NaN());
    }
    phase_ = 0;
    roundInPhase_ = 0;
}

// After one visit to every move still considered.
void Search::endRound() {
    ++roundInPhase_;
    if (params_.evenVisits > 0)
        for (int s = 0; s < kTraceSteps; ++s) {
            if (kTraceVisits[s] != roundInPhase_) continue;
            Node& root = *nodes_[0];
            for (size_t a = 0; a < result_.traceMoves.size(); ++a)
                if (const Edge* e = findEdge(root, result_.traceMoves[a]); e && e->visits)
                    result_.trace[a * size_t(kTraceSteps) + size_t(s)] = (e->sum.w - e->sum.l) / float(e->visits);
        }
    if (roundInPhase_ >= phases_[phase_].second) finishPhase();
}

void Search::runRounds() {
    while (!done_) {
        // One visit to every move still considered. The visits go to different subtrees.
        pending_.clear();
        waiting_.clear();
        for (size_t a = 0; a < alive_; ++a) {
            int cur = 0, move = cands_[a].move;
            while (true) {
                Node& cn = *nodes_[size_t(cur)];
                Edge* e = findEdge(cn, move);
                if (!e) {
                    const int child = makeChild(cur, move);
                    if (nodes_[size_t(child)]->decided) backup(child, nodes_[size_t(child)]->raw);
                    else waiting_.push_back(child);
                    break;
                }
                Node& ch = *nodes_[size_t(e->child)];
                if (ch.decided) {
                    backup(e->child, ch.raw);
                    break;
                }
                cur = e->child;
                move = selectInterior(ch);
            }
        }
        if (!waiting_.empty()) return;          // wait for the network
        endRound();
    }
}

void Search::finishPhase() {
    Node& root = *nodes_[0];
    int most = 0;
    for (const Edge& e : root.edges) most = std::max<int>(most, e.visits);
    const float reference = params_.nearSlope > 0 ? nearReference(root) : 0.0f;
    if (params_.nearSlope > 0) result_.nearReference = std::isnan(reference) ? 0.0f : reference;
    for (size_t a = 0; a < alive_; ++a) {
        const Edge* e = findEdge(root, cands_[a].move);
        cands_[a].visits = e ? e->visits : 0;
        if (e && e->visits) cands_[a].q = Wdl{e->sum.w / e->visits, e->sum.d / e->visits, e->sum.l / e->visits};
        if (params_.nearSlope > 0 && e && e->visits) {
            float near;
            cands_[a].hasNear = nearOf(*nodes_[size_t(e->child)], near);
            cands_[a].near = cands_[a].hasNear ? near : 0.0f;
            cands_[a].bonus = nearBonus(root, *e, reference);
        }
    }
    std::stable_sort(cands_.begin(), cands_.begin() + long(alive_),
                     [&](const RootMove& a, const RootMove& b) { return score(a, most) > score(b, most); });
    ++phase_;
    roundInPhase_ = 0;
    if (phase_ >= phases_.size()) {
        finish();
        return;
    }
    alive_ = std::min(alive_, size_t(phases_[phase_].first));
}

void Search::improvedPolicy(const std::vector<float>& logits, const Wdl& raw, const std::vector<RootMove>& moves,
                            float cVisit, float cScale, std::vector<float>& out, Wdl* mixOut) {
    std::vector<float> prior;
    softmaxInPlace(logits, prior);
    int total = 0, most = 0;
    double sumP = 0, w = 0, d = 0, l = 0;
    for (const RootMove& m : moves) {
        if (!m.visits) continue;
        total += m.visits;
        most = std::max<int>(most, m.visits);
        sumP += prior[m.move];
        w += prior[m.move] * m.q.w;
        d += prior[m.move] * m.q.d;
        l += prior[m.move] * m.q.l;
    }
    Wdl mix = raw;
    if (total > 0 && sumP > 0) {
        const double k = double(total) / sumP, inv = 1.0 / (1 + total);
        mix = Wdl{float((raw.w + k * w) * inv), float((raw.d + k * d) * inv), float((raw.l + k * l) * inv)};
    }
    if (mixOut) *mixOut = mix;
    const float scale = (cVisit + float(most)) * cScale;
    std::vector<float> x(logits.size());
    const float base = scale * (mix.scalar() + 1) * 0.5f;
    for (size_t i = 0; i < logits.size(); ++i) x[i] = logits[i] + base;
    for (const RootMove& m : moves) {
        if (m.provenLoss) x[m.move] = kNegInf;
        else if (m.visits) x[m.move] = logits[m.move] + scale * (m.q.scalar() + 1) * 0.5f;
    }
    softmaxInPlace(x, out);
}

void Search::finishExact(RootKind kind, int engineMove, Wdl value) {
    Node& root = *nodes_[0];
    result_.kind = kind;
    result_.engineMove = engineMove;
    result_.move = -1;
    for (size_t i = 0; i < root.enc.moves(); ++i)
        if (int(root.enc.order[i]) == engineMove) result_.move = int(i);
    result_.raw = result_.played = result_.mix = value;
    result_.logits.assign(root.enc.moves(), kNegInf);
    result_.logits[size_t(result_.move)] = 0;
    result_.nodes = int(used_);
    pending_.clear();
    done_ = true;
}

void Search::finish() {
    Node& root = *nodes_[0];
    result_.kind = RootKind::Searched;
    result_.raw = root.raw;
    result_.mix = mixValue(root);
    result_.logits = root.logit;
    // every sampled move with what the search saw of it
    for (RootMove& c : cands_) {
        const Edge* e = findEdge(root, c.move);
        c.visits = e ? e->visits : 0;
        if (e && e->visits) c.q = Wdl{e->sum.w / e->visits, e->sum.d / e->visits, e->sum.l / e->visits};
    }
    int chosen = 0;                              // cands_ is sorted by the final score: the survivor is first
    result_.moves = cands_;
    result_.moves.insert(result_.moves.end(), removed_.begin(), removed_.end());
    int move = cands_[size_t(chosen)].move;
    if (params_.sampleFromImproved) {
        std::vector<float> pi;
        improvedPolicy(result_.logits, result_.raw, result_.moves, params_.cVisit, params_.cScale, pi);
        double u = uniform(), acc = 0;
        for (size_t i = 0; i < pi.size(); ++i) {
            acc += pi[i];
            if (pi[i] > 0) move = int(i);
            if (u < acc) break;
        }
    }
    result_.move = move;
    result_.engineMove = root.enc.order[size_t(move)];
    result_.played = root.raw;
    if (const Edge* e = findEdge(root, move); e && e->visits)
        result_.played = Wdl{e->sum.w / e->visits, e->sum.d / e->visits, e->sum.l / e->visits};
    result_.nodes = int(used_);
    pending_.clear();
    done_ = true;
}

void Search::start(Game& game, const Context& ctx, const SearchParams& params, Rng& rng) {
    game_ = &game;
    rng_ = &rng;
    params_ = params;
    used_ = 0;
    pending_.clear();
    waiting_.clear();
    cands_.clear();
    removed_.clear();
    result_ = SearchResult();
    done_ = false;
    rootWaiting_ = false;
    const int r = newNode();
    Node& root = *nodes_[size_t(r)];
    root.pos = game.pos;
    root.ctx = ctx;
    root.ctx.occurrences = std::clamp(game.seen(root.pos).count, 1, 3);
    encoder_.encode(root.pos, root.ctx, root.enc, &root.legal);
    result_.legalMoves = int(root.enc.moves());
    if (result_.legalMoves == 0) {
        result_.kind = RootKind::NoMove;
        result_.move = result_.engineMove = -1;
        result_.raw = result_.played = result_.mix = Wdl::loss();
        result_.nodes = 1;
        done_ = true;
        return;
    }
    // Exact knowledge at the root: a win in 1, then a win in 3 that no fourth occurrence can cut short.
    if (params.rootWins) {
        int w = findWinIn1(root.pos, root.legal);
        if (w >= 0) return finishExact(RootKind::Win1, w, Wdl::win());
        for (int from = 0; (w = findWinIn3(root.pos, root.legal, from)) >= 0; from = w + 1)
            if (winIn3Exact(root.pos, root.legal, w, true)) break;
        if (w >= 0) return finishExact(RootKind::Win3, w, Wdl::win());
    }
    if (!safetyPass(0)) {
        // Every move loses. One has to be played: any.
        return finishExact(RootKind::AllLose, int(rng.below(root.legal.size())), Wdl::loss());
    }
    pending_.push_back(EvalRequest{&root.enc, 0});
    rootWaiting_ = true;
}

void Search::advance() {
    if (done_) return;
    if (rootWaiting_) {
        rootWaiting_ = false;
        ++nodes_[0]->visits;
        sampleRoot();
        if (params_.n <= 0) finish();
        else runRounds();
        return;
    }
    for (int node : waiting_) backup(node, nodes_[size_t(node)]->raw);
    waiting_.clear();
    endRound();
    runRounds();
}

}  // namespace tkaz
