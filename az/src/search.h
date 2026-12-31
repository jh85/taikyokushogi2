// The search: Gumbel AlphaZero with the engine's exact knowledge in the tree
// (docs/az_design_v0.3.md, section 6).
//
// A search belongs to one move of one game. It does not call the network itself: it names the
// positions it needs evaluated, the caller evaluates the positions of many games in one batch and
// hands the answers back. All visits of one round go to different root moves, so they can wait
// for the network together.
#pragma once

#include "encode.h"

#include <cstdint>
#include <memory>
#include <utility>
#include <vector>

namespace tkaz {

// Probabilities of win, draw and loss for the side to move of a position.
struct Wdl {
    float w = 0, d = 0, l = 0;
    float scalar() const { return w - l; }
    Wdl flipped() const { return Wdl{l, d, w}; }       // the same result seen by the other side
    static Wdl win() { return Wdl{1, 0, 0}; }
    static Wdl draw() { return Wdl{0, 1, 0}; }
    static Wdl loss() { return Wdl{0, 0, 1}; }
};

struct SearchParams {
    int m = 16;                  // root moves sampled
    // Simulations. 0: no tree; the move is the first of the root sample (the policy alone: its best
    // move without noise, a draw from it with noise).
    int n = 64;
    // A win in 1 and a win in 3 at the root are played at once. Off only to measure a network alone.
    bool rootWins = true;
    // The Gumbel method's weight of a value against a prior logit: sigma(q) = (cVisit + most visits
    // of a move) * cScale * q, with q in [0, 1] (0 a loss, 1 a win).
    float cVisit = 50, cScale = 1;
    // Scale of the Gumbel noise at the root. 0: the m moves with the highest prior, the same search
    // every time (matches).
    float gumbelScale = 1;
    // The root test of the sampled moves: a move after which the opponent has a win in 3 is a proven
    // loss, is not searched and gets no share of the improved policy. At most 2 m moves are tested;
    // after that no untested move is sampled while a tested move holds (2026-12-24).
    bool rootTest = true;

    // ---- Aids for self-play (design 6.4). None of them is a part of the method, all are off by
    // default, and matches never use them. A game record says which were on.
    // A share of the prior goes to the moves the engine can name: captures of royals, captures that
    // win material by the exchange feature, moves that take a royal out of capture.
    float priorBoost = 0;
    // The value of a leaf is (1 - materialBlend) * network + materialBlend * material, where material
    // is tanh of the material balance as a share of all material, divided by materialScale.
    float materialBlend = 0, materialScale = 0.1f;
    // The material of that aid with every royal at its ordinary value. Without it a side's last royal
    // counts ten times as much, and taking one of two royals raises the material of the side that lost it.
    bool materialFlat = false;
    // The root prior is softmax(logits / rootPriorTemp).
    float rootPriorTemp = 1;
    // The move played is drawn from the improved policy over all moves, not the survivor of the halving.
    bool sampleFromImproved = false;

    // ---- A test (az/REPORT_restart.md, section 18): a bonus for the nearer win. Off by default (nearSlope
    // 0); not a part of the method, and not on in self-play or in a match of the series. With its
    // answer for a position the network then gives two more numbers: how near a win is for the mover
    // and for the opponent (higher is nearer; Search::supply). Where the root's value (v_mix, win less
    // loss) is nearThreshold or more for its mover, a move of the root, and of every node below it at
    // which the root's mover moves, counts with
    //     min(nearCap, max(-nearCap, nearSlope * (nearness after the move - the median of it over
    //                                             the node's moves that were looked at)))
    // added to its value (win less loss), in the choice of the move only: the values that are
    // recorded and the improved policy are without it. The nearness after a move is the network's
    // number for the position the move leads to, for the root's mover. Sister moves are compared
    // with each other and not with the node's own number: that one is of a position with the other
    // side to move, and differs from its moves' by more than they differ among themselves. A move
    // that wins by the rules has the nearness nearWin; one whose position is decided otherwise by
    // the rules has none and no bonus. The bonus of a move that captures a royal is not negative.
    float nearSlope = 0, nearCap = 0, nearThreshold = 0.9f, nearWin = 0;

    // ---- Repetition in the tree (az/REPORT_restart.md, section 28). 0: as before, only a real fourth
    // occurrence ends a line. The rule of the game is the same in every case.
    // 1 (arm A, exact): at a node below the root whose mover has a move that completes a fourth
    //   occurrence, the mover can have the result the rule gives for it, so every result that passes
    //   through the node counts at least that for its mover, and so does the node's own value.
    // 2 (arm B, a convention, on top of 1): a position below the root that has occurred before, in the
    //   game since the last capture or promotion or on the path, is not searched further: it counts
    //   as what the rule would give if it were the fourth occurrence (a draw, or the loss of a side
    //   that gave check throughout).
    int repetition = 0;
    // ---- A test for self-play (az/REPORT_restart.md, section 30): what a draw by repetition is worth
    // in the search. 0: the rule's draw. c > 0: a fourth occurrence without checks (a plain draw by
    // the rule) counts in the tree as a draw for a share 1 - c and as a loss for the share c for the
    // side whose move completes it, and as the win for that share for the other side: win less loss
    // is -c for the side that completes. So a move that completes the repetition, at the root or
    // below it, and with SearchParams::repetition the claim of one, are worth -c to their mover. The
    // rule of the game and the result of a game that ends so are not touched; a repetition by checks
    // and the convention of repetition 2 keep the rule's result. Never on in a match.
    float repetitionCost = 0;

    // ---- A measurement, not a search (az/python/probe.py), and never on in self-play or a match.
    // Every sampled move gets this many visits and none is dropped; n is ignored. The result then
    // has the value of every sampled move after kTraceVisits visits (SearchResult::trace). 0: off.
    int evenVisits = 0;
};

// The numbers of visits after which SearchParams::evenVisits keeps the value of a root move.
constexpr int kTraceVisits[] = {1, 2, 4, 8, 15, 16, 32, 64, 128, 256, 512, 1024};
constexpr int kTraceSteps = int(sizeof(kTraceVisits) / sizeof(kTraceVisits[0]));

// What the search says about one root move it looked at.
struct RootMove {
    uint16_t move = 0;           // index in the sorted list
    uint16_t visits = 0;
    Wdl q;                       // mean result of its visits, for the mover of the root
    float gumbel = 0;            // its noise
    bool provenLoss = false;     // by the root test: the opponent has a win in 3 after it. Not visited
    // With SearchParams::nearSlope: the nearness of a win for the root's mover after the move, and
    // the bonus its value had in the choice (0 where the root's mover is not ahead).
    // hasNear: the position after the move has a nearness (it was evaluated, or is a win by the rules).
    float near = 0, bonus = 0;
    bool hasNear = false;
};

enum class RootKind : uint8_t {
    Searched = 0,        // priors from the network, moves chosen by the search
    Win1 = 1,            // the mover captures all royals: played at once
    Win3 = 2,            // the mover has a win in 3: its first move is played at once
    AllLose = 3,         // every move leaves all of the mover's royals capturable: a loss in 2
    NoMove = 4           // the mover has no legal move and has lost (spec 6); move is -1
};

struct SearchResult {
    RootKind kind = RootKind::Searched;
    int move = -1;               // the move to play: index in the sorted list
    int engineMove = -1;         // the same move in the engine's legal list
    int legalMoves = 0;
    int unsafeMoves = 0;         // moves that leave all of the mover's royals capturable (and end nothing)
    Wdl raw;                     // the network's value of the root. Exact for the kinds other than Searched
    Wdl played;                  // mean result of the visits of the move played (raw if it has none)
    Wdl mix;                     // the root value the method completes with: raw mixed with the visited moves
    std::vector<float> logits;   // of every legal move, sorted list order; -inf for a move with no prior
    std::vector<RootMove> moves; // the sampled moves, and those the root test removed
    int rootTested = 0, rootFired = 0;
    // With SearchParams::evenVisits: traceMoves[i] is a sampled move (sorted list) and
    // trace[i * kTraceSteps + s] its mean result, win less loss for the mover, after kTraceVisits[s]
    // visits (NaN: it did not get that many).
    std::vector<uint16_t> traceMoves;
    std::vector<float> trace;
    int evaluations = 0;         // positions sent to the network
    int nodes = 0;
    float nearReference = 0;     // with SearchParams::nearSlope: the median nearness of the root's moves at the last ranking
};

// One position the search wants evaluated.
struct EvalRequest {
    const Encoded* enc = nullptr;
    int node = -1;               // to hand back with the answer
};

class Search {
public:
    Search(const PieceValues& values, Encoder& encoder) : v_(values), encoder_(encoder) {}

    // Starts the search of the present position of `game`. `ctx` is the context of that position
    // (ctx.occurrences is recomputed from the game). The game must not be over by royals or repetition and must not change
    // until the search is done. `rng` is used during the search and must outlive it.
    void start(Game& game, const Context& ctx, const SearchParams& params, Rng& rng);
    bool done() const { return done_; }
    // The positions to evaluate before the search can go on. Empty exactly if done().
    const std::vector<EvalRequest>& pending() const { return pending_; }
    // The answer for one pending position: three value logits (win, draw, loss for its side to move)
    // and one logit per move of its sorted list. With SearchParams::nearSlope also `near`: how near
    // a win is for its side to move and for the other side (two numbers; higher is nearer).
    void supply(int node, const float* valueLogits, const float* moveLogits, const float* near = nullptr);
    // Whether the answers have to come with the nearness (SearchParams::nearSlope is on).
    bool wantsNear() const { return params_.nearSlope > 0; }
    // After every pending position was supplied.
    void advance();
    const SearchResult& result() const { return result_; }
    // The engine's legal move list of the root, and the sorted list.
    const MoveList& rootLegal() const { return nodes_[0]->legal; }
    const Encoded& rootEncoded() const { return nodes_[0]->enc; }
    // A measurement: whether the mover of the root has a legal move that completes a fourth occurrence
    // (one that neither captures nor promotes). Only while the game is as it was at start().
    bool rootCanRepeat();

    // The visit schedule of sequential halving: for `candidates` moves and n simulations, how many
    // moves are considered in each phase and how many visits each of them gets there.
    static std::vector<std::pair<int, int>> schedule(int candidates, int n);
    // The improved policy of the method over a list of logits, given the visited moves: softmax of
    // logit + sigma(completed q). A move with logit -inf gets 0. Written to `out`.
    static void improvedPolicy(const std::vector<float>& logits, const Wdl& raw, const std::vector<RootMove>& moves,
                               float cVisit, float cScale, std::vector<float>& out, Wdl* mixOut = nullptr);

private:
    struct Edge {
        uint16_t move;        // sorted index in the parent
        int32_t child;
        uint16_t visits = 0;
        Wdl sum;              // of the results, for the parent's mover
    };
    struct Node {
        Position pos;
        Encoded enc;
        MoveList legal;
        Context ctx;
        std::vector<float> logit, prior;
        std::vector<Edge> edges;
        Wdl raw;                 // the network's value, or the exact value of a decided node
        int32_t parent = -1;
        uint16_t parentMove = 0;
        bool irreversibleIn = false, checkIn = false;   // the move that led here captured or promoted; gave check
        bool decided = false;    // an ending by the rules, or a proven result: never expanded
        bool expanded = false;   // has priors
        int visits = 0;          // simulations through this node
        bool rootSide = true;    // the mover of the node is the mover of the root
        float near = 0;          // the network's nearness of a win for the root's mover (SearchParams::nearSlope)
        // SearchParams::repetition: the mover has a move that completes a fourth occurrence, and the
        // best result the rule gives it for one.
        bool claim = false;
        Wdl claimValue;
    };

    int newNode();
    // Makes the child of `parent` by its sorted move `move` and decides what can be decided without
    // the network. Returns the node. If it needs the network it is added to pending_.
    int makeChild(int parent, int move);
    // The exact result of the position of a node if the game is over there by the rules or the mover
    // has all royals of the opponent capturable. Returns true and sets raw.
    bool decide(int node);
    // Encodes a node and applies the royal-safety pass. Returns false if it is then decided.
    bool prepare(int node);
    bool safetyPass(int node);
    // SearchParams::repetition: sets claim and claimValue of a node that is prepared and not decided.
    void findClaim(int node);
    // The result of a fourth occurrence for the side `view`, completed by a move of `completer`: the
    // rule's, or with SearchParams::repetitionCost what the search counts for it.
    Wdl fourthOccurrence(const bool all[2], Side view, Side completer) const;
    // Whether the win in 3 by move `w` of `legal` in `p` holds against repetition. pInGame: `p` is the
    // game's present position (else it follows it by one ply that did not capture or promote).
    bool winIn3Exact(Position& p, const MoveList& legal, int w, bool pInGame);
    // Earlier occurrences of the position `p`, which is reached from node `parent` by a ply that did
    // not capture or promote: among that node and the nodes above it, and in the game before the root.
    // allChecks[s]: every ply of side s gave check, from the oldest of them to `p`.
    int occurrencesBefore(const Position& p, int parent, bool lastGaveCheck, bool allChecks[2]) const;
    void applyAids(Node& nd);
    Wdl leafValue(const Node& nd, const float* valueLogits) const;
    void backup(int node, Wdl value);
    int selectInterior(const Node& nd);
    Wdl mixValue(const Node& nd) const;
    Edge* findEdge(Node& nd, int move);
    void sampleRoot();
    void runRounds();
    void endRound();
    void finishPhase();
    void finish();
    void finishExact(RootKind kind, int engineMove, Wdl value);
    float score(const RootMove& c, int maxVisits) const;
    // The bonus for the nearer win (see SearchParams). nearOf: the nearness of a win for the root's
    // mover in the position of node `child`, if it has one. nearReference: what the moves of `nd`
    // are compared with, the median over its moves that were looked at; NaN where no bonus is given
    // (the option is off, the other side moves at `nd`, or the root's mover is not ahead).
    // nearBonus: on the value of the move of edge `e` of `nd`.
    bool nearOf(const Node& child, float& near) const;
    float nearReference(const Node& nd) const;
    float nearBonus(const Node& nd, const Edge& e, float reference) const;
    float sigma(float q01, int maxVisits) const { return (params_.cVisit + float(maxVisits)) * params_.cScale * q01; }
    double uniform();

    const PieceValues& v_;
    Encoder& encoder_;
    Game* game_ = nullptr;
    Rng* rng_ = nullptr;
    SearchParams params_;
    std::vector<std::unique_ptr<Node>> nodes_;     // nodes_[0] is the root; the first used_ are in use
    size_t used_ = 0;
    std::vector<EvalRequest> pending_;
    std::vector<int> waiting_;        // leaves of the round that wait for the network
    bool done_ = true;
    bool rootWaiting_ = false;
    SearchResult result_;
    // sequential halving
    std::vector<RootMove> cands_;     // the sampled moves; the first alive_ are still considered
    std::vector<RootMove> removed_;   // moves the root test removed
    size_t alive_ = 0;
    std::vector<std::pair<int, int>> phases_;
    size_t phase_ = 0;
    int roundInPhase_ = 0;
    MoveList scratch_, scratch2_;
    Position claimPos_;
    std::vector<float> work_;
    mutable std::vector<float> nearWork_;
};

}  // namespace tkaz
