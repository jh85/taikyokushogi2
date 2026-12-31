// Tests of the Gumbel search with stand-ins for the network. Run from the repository root.
#include "search.h"
#include "players.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <string>
#include <vector>

using namespace tkaz;

static int g_checks = 0, g_failures = 0;
#define CHECK(cond)                                                                              \
    do {                                                                                         \
        ++g_checks;                                                                              \
        if (!(cond) && ++g_failures <= 30) std::printf("FAILED %s:%d: %s\n", __FILE__, __LINE__, #cond); \
    } while (0)

using Placement = std::vector<std::pair<const char*, const char*>>;

static Position build(Side stm, const Placement& pieces) {
    Position pos;
    for (const auto& [sq, tok] : pieces) {
        Sq s;
        const bool ok = parseSquare(sq, s);
        const Piece p = pieceFromToken(tok);
        if (!ok || !p || pos.board[s]) {
            std::printf("bad placement %s %s\n", sq, tok);
            std::exit(2);
        }
        pos.put(s, p);
    }
    pos.stm = stm;
    pos.hash = pos.computeHash();
    return pos;
}

// A stand-in for the network: three value logits and one logit per move.
using Net = std::function<void(const Encoded&, float value[3], std::vector<float>& logits)>;

static void uniformNet(const Encoded& e, float value[3], std::vector<float>& logits) {
    value[0] = value[1] = value[2] = 0;
    logits.assign(e.moves(), 0.0f);
}

// A value that likes royals and material, from the global features; flat prior.
static void materialNet(const Encoded& e, float value[3], std::vector<float>& logits) {
    auto count = [&](int at) { return e.global[at] > 0.5f ? 1 : e.global[at + 1] > 0.5f ? 2 : 3; };
    const float x = 2.0f * float(count(kGRoyalsMover) - count(kGRoyalsOpp)) + 8.0f * (e.global[kGMaterialMover] - e.global[kGMaterialOpp]);
    value[0] = x;
    value[1] = 0;
    value[2] = -x;
    logits.assign(e.moves(), 0.0f);
}

// One side is losing whatever the position.
static Net losingNet(Side loser) {
    return [loser](const Encoded& e, float value[3], std::vector<float>& logits) {
        const float x = e.mover == loser ? -3.0f : 3.0f;
        value[0] = x;
        value[1] = 0;
        value[2] = -x;
        logits.assign(e.moves(), 0.0f);
    };
}

static SearchResult run(Search& s, Game& game, const Context& ctx, const SearchParams& p, Rng& rng, const Net& net,
                        std::vector<int>* batches = nullptr) {
    s.start(game, ctx, p, rng);
    std::vector<float> logits;
    float value[3];
    while (!s.done()) {
        const std::vector<EvalRequest> pend = s.pending();
        if (batches) batches->push_back(int(pend.size()));
        CHECK(!pend.empty());
        if (pend.empty()) break;
        for (const EvalRequest& r : pend) {
            net(*r.enc, value, logits);
            s.supply(r.node, value, logits.data());
        }
        s.advance();
    }
    return s.result();
}

static std::string moveName(const Search& s, const SearchResult& r) { return moveString(s.rootLegal()[size_t(r.engineMove)]); }

static void testSchedule() {
    using V = std::vector<std::pair<int, int>>;
    CHECK(Search::schedule(16, 64) == (V{{16, 1}, {8, 2}, {4, 4}, {2, 8}}));
    CHECK(Search::schedule(4, 8) == (V{{4, 1}, {2, 2}}));
    CHECK(Search::schedule(16, 16) == (V{{16, 1}}));        // v0.1's setting: a one-ply search
    CHECK(Search::schedule(1, 64) == (V{{1, 1}}));
    CHECK(Search::schedule(2, 64) == (V{{2, 32}}));
    for (int c = 2; c <= 40; ++c)
        for (int n : {8, 16, 64, 200}) {
            int used = 0, last = c + 1;
            for (const auto& [k, visits] : Search::schedule(c, n)) {
                CHECK(k <= last && visits >= 1);
                last = k;
                used += k * visits;
            }
            CHECK(used <= std::max(n, c));
        }
}

static void testShape(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    Position start;
    loadSfen(kStartSfen, start);
    Game game(start);
    Rng rng(7);
    SearchParams full;
    std::vector<int> batches;
    const SearchResult r = run(s, game, Context(), full, rng, uniformNet, &batches);
    // The root, then 16 x 1, 8 x 2, 4 x 4, 2 x 8: fifteen rounds.
    CHECK(batches == (std::vector<int>{1, 16, 8, 8, 4, 4, 4, 4, 2, 2, 2, 2, 2, 2, 2, 2}));
    CHECK(r.kind == RootKind::Searched && r.legalMoves == 282 && r.evaluations == 65 && r.nodes == 65);
    int visits = 0, most = 0;
    for (const RootMove& m : r.moves) {
        visits += m.visits;
        most = std::max<int>(most, m.visits);
    }
    CHECK(r.moves.size() == 16 && visits == 64 && most == 15);
    CHECK(r.move == int(r.moves[0].move) && r.moves[0].visits == 15);
    CHECK(r.rootTested == 16 && r.rootFired == 0 && r.unsafeMoves == 0);
    CHECK(std::fabs(r.raw.w - 1.0f / 3) < 1e-6f && std::fabs(r.mix.scalar()) < 1e-6f);
    // the same seed gives the same search, another seed another sample
    Rng again(7), another(8);
    const int first = r.move;
    std::vector<uint16_t> sample;
    for (const RootMove& m : r.moves) sample.push_back(m.move);
    const SearchResult r2 = run(s, game, Context(), full, again, uniformNet);
    CHECK(r2.move == first);
    for (size_t i = 0; i < sample.size(); ++i) CHECK(r2.moves[i].move == sample[i]);
    const SearchResult r3 = run(s, game, Context(), full, another, uniformNet);
    bool differs = false;
    for (size_t i = 0; i < sample.size(); ++i) differs |= r3.moves[i].move != sample[i];
    CHECK(differs);
    // the fast search
    SearchParams fast;
    fast.m = 4;
    fast.n = 8;
    batches.clear();
    Rng rng2(9);
    const SearchResult f = run(s, game, Context(), fast, rng2, uniformNet, &batches);
    CHECK(batches == (std::vector<int>{1, 4, 2, 2}) && f.evaluations == 9);
    visits = 0;
    for (const RootMove& m : f.moves) visits += m.visits;
    CHECK(f.moves.size() == 4 && visits == 8 && f.moves[0].visits == 3);
    // without noise the sample is the head of the prior, the same every time
    SearchParams match;
    match.gumbelScale = 0;
    Rng a(1), b(2);
    const int ma = run(s, game, Context(), match, a, materialNet).move;
    const int mb = run(s, game, Context(), match, b, materialNet).move;
    CHECK(ma == mb);
}

static void testExactRoots(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    SearchParams p;
    for (Side side : {SENTE, GOTE}) {
        // The mover takes the last royal: played at once, no network.
        const Position pos = side == SENTE ? build(SENTE, {{"19jj", "KI"}, {"19a", "ki"}, {"19e", "RO"}})
                                           : build(GOTE, {{"19a", "ki"}, {"19jj", "KI"}, {"19ff", "ro"}});
        Game game(pos);
        Rng rng(3);
        s.start(game, Context(), p, rng);
        CHECK(s.done() && s.result().kind == RootKind::Win1 && s.result().evaluations == 0);
        CHECK(s.result().raw.w == 1 && s.result().played.w == 1);
        const Move& m = s.rootLegal()[size_t(s.result().engineMove)];
        game.play(m, s.rootLegal().capsOf(m));
        const Status st = game.status();
        CHECK(st.over && st.winner == side);
        int finite = 0;
        for (float x : s.result().logits) finite += std::isfinite(x);
        CHECK(finite == 1 && s.result().logits[size_t(s.result().move)] == 0);
    }
    {
        // Every move leaves the only royal capturable: a loss in 2, no network.
        const Position pos = build(SENTE, {{"1jj", "KI"}, {"1a", "ro"}, {"2a", "ro"}, {"3a", "ro"}, {"30a", "ki"}});
        Game game(pos);
        Rng rng(3);
        s.start(game, Context(), p, rng);
        CHECK(s.done() && s.result().kind == RootKind::AllLose && s.result().raw.l == 1 && s.result().evaluations == 0);
        CHECK(s.result().engineMove >= 0 && s.result().engineMove < int(s.rootLegal().size()));
    }
}

// The policy alone, the switch for the wins at the root, and a position without a legal move.
static void testModes(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    Position start;
    loadSfen(kStartSfen, start);
    Game game(start);
    SearchParams p;
    p.n = 0;
    p.gumbelScale = 0;
    const Net net = [&](const Encoded& e, float value[3], std::vector<float>& logits) {
        value[0] = 1;
        value[1] = value[2] = 0;
        logits.assign(e.moves(), 0.0f);
        logits[37] = 3;
    };
    std::vector<int> batches;
    Rng rng(1);
    const SearchResult r = run(s, game, Context(), p, rng, net, &batches);
    CHECK(batches == std::vector<int>{1} && r.kind == RootKind::Searched && r.evaluations == 1 && r.nodes == 1);
    CHECK(r.move == 37 && r.moves.size() == 1 && r.moves[0].visits == 0 && r.played.w == r.raw.w && r.mix.w == r.raw.w);
    // with noise it is a draw from the policy: the move with twenty times the prior of any other comes often, not always
    p.gumbelScale = 1;
    int hits = 0;
    for (int k = 0; k < 400; ++k) hits += run(s, game, Context(), p, rng, net).move == 37;
    const double share = std::exp(3.0) / (std::exp(3.0) + 281);
    CHECK(std::fabs(hits / 400.0 - share) < 0.06);
    // a win in 1 is not played at once if the switch is off
    const Position win = build(SENTE, {{"19jj", "KI"}, {"19a", "ki"}, {"19e", "RO"}});
    Game wg(win);
    SearchParams q;
    Rng rng2(1);
    s.start(wg, Context(), q, rng2);
    CHECK(s.done() && s.result().kind == RootKind::Win1);
    q.rootWins = false;
    const SearchResult off = run(s, wg, Context(), q, rng2, uniformNet);
    CHECK(off.kind == RootKind::Searched && off.evaluations > 1);
    // no legal move: the king in the corner behind its own pieces, which cannot move either
    const Position stuck = build(SENTE, {{"1a", "KI"}, {"2a", "GB"}, {"1b", "PA"}, {"2b", "PA"}, {"30jj", "ki"}});
    Game sg(stuck);
    MoveList legal;
    generateLegal(sg.pos, legal);
    CHECK(legal.size() == 0 && sg.status().over && sg.status().winner == GOTE);
    s.start(sg, Context(), SearchParams(), rng2);
    CHECK(s.done() && s.result().kind == RootKind::NoMove && s.result().move == -1 && s.result().raw.l == 1);
}

// With a value that counts royals and every move in the sample, the search takes one of two royals,
// for either side. A wrong sign anywhere in the backup would make it avoid the capture.
static void testTakesRoyal(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    SearchParams p;
    p.m = 400;
    p.n = 1600;
    for (Side side : {SENTE, GOTE}) {
        const Position pos = side == SENTE
            ? build(SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"19a", "ki"}, {"30a", "cp"}, {"30e", "RO"}})
            : build(GOTE, {{"19a", "ki"}, {"18a", "cp"}, {"19jj", "KI"}, {"30jj", "CP"}, {"30ff", "ro"}});
        for (uint64_t seed = 1; seed <= 3; ++seed) {
            Game game(pos);
            Rng rng(seed);
            const SearchResult r = run(s, game, Context(), p, rng, materialNet);
            CHECK(r.kind == RootKind::Searched);
            const Move& m = s.rootLegal()[size_t(r.engineMove)];
            const int before = game.pos.royals[other(side)];
            game.play(m, s.rootLegal().capsOf(m));
            CHECK(game.pos.royals[other(side)] == before - 1);
            CHECK(r.played.scalar() > r.raw.scalar());
        }
    }
}

// The royal-safety pass: moves that leave the only royal capturable have no prior and are never played.
static void testSafety(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    SearchParams p;
    const Position pos = build(SENTE, {{"19jj", "KI"}, {"18a", "ro"}, {"20a", "ro"}, {"30a", "ki"}});
    for (uint64_t seed = 1; seed <= 20; ++seed) {
        Game game(pos);
        Rng rng(seed);
        const SearchResult r = run(s, game, Context(), p, rng, uniformNet);
        CHECK(r.kind == RootKind::Searched && r.unsafeMoves > 0 && r.unsafeMoves < r.legalMoves);
        int masked = 0;
        for (size_t i = 0; i < r.logits.size(); ++i) {
            const Move& m = s.rootLegal()[s.rootEncoded().order[i]];
            Position after = pos;
            Undo u;
            makeMove(after, m, s.rootLegal().capsOf(m), u);
            const bool loses = canCaptureAllRoyals(after, GOTE);
            CHECK(loses == !std::isfinite(r.logits[i]));
            masked += loses;
        }
        CHECK(masked == r.unsafeMoves);
        CHECK(std::isfinite(r.logits[size_t(r.move)]));
        for (const RootMove& m : r.moves) CHECK(std::isfinite(r.logits[m.move]));
    }
}

// A fourth occurrence ends the game in the tree, and a move that completes one is judged by that
// rule even if it leaves the royal capturable.
static void testRepetition(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    // Sente to move could capture the king on file 10 and shuffles its rook instead.
    const Position pos = build(SENTE, {{"30jj", "KI"}, {"10f", "RO"}, {"10a", "ki"}});
    Game game(pos);
    MoveList legal;
    std::vector<Alias> aliases;
    const char* cycle[4] = {"10f10e", "10a12a", "10e10f", "12a10a"};
    for (int ply = 0; ply < 11; ++ply) {
        generateLegal(game.pos, legal, &aliases);
        const int i = findMove(legal, aliases, cycle[ply % 4]);
        CHECK(i >= 0);
        if (i < 0) return;
        game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
        CHECK(!game.status().over);
    }
    // Gote to move. 12a10a returns to the first position for the fourth time.
    Game expect = game;
    generateLegal(expect.pos, legal, &aliases);
    const int back = findMove(legal, aliases, "12a10a");
    expect.play(legal[size_t(back)], legal.capsOf(legal[size_t(back)]));
    const Status st = expect.status();
    CHECK(st.over && st.winner < 0 && st.reason == EndReason::RepetitionDraw);

    SearchParams p;
    p.m = 64;
    p.n = 256;
    p.rootTest = false;
    Rng rng(5);
    const SearchResult r = run(s, game, Context(), p, rng, losingNet(GOTE));
    CHECK(r.kind == RootKind::Searched);
    // The move is not masked although it leaves the king on the rook's file; other moves onto the file are.
    int masked = 0, repetition = -1;
    for (size_t i = 0; i < r.logits.size(); ++i) {
        const Move& m = s.rootLegal()[s.rootEncoded().order[i]];
        if (moveString(m) == "12a10a") repetition = int(i);
        masked += !std::isfinite(r.logits[i]);
    }
    CHECK(repetition >= 0 && std::isfinite(r.logits[size_t(repetition)]) && masked > 0 && masked == r.unsafeMoves);
    // Gote is losing by the stand-in value, so it takes the draw, which is exact.
    CHECK(moveName(s, r) == "12a10a");
    CHECK(r.played.d == 1 && r.played.w == 0 && r.played.l == 0);
    // The context of the root says how often the position has occurred: this one is the third time.
    CHECK(s.rootEncoded().global[kGOccurrence + 2] == 1);
}

// Repetition in the tree (SearchParams::repetition).
static const RootMove* rootMoveNamed(const Search& s, const SearchResult& r, const char* name) {
    for (const RootMove& m : r.moves)
        if (moveString(s.rootLegal()[s.rootEncoded().order[m.move]]) == name) return &m;
    return nullptr;
}

static void testRepetitionInTree(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    MoveList legal;
    std::vector<Alias> aliases;
    auto play = [&](Game& game, const char* const* cycle, int plies) {
        for (int ply = 0; ply < plies; ++ply) {
            generateLegal(game.pos, legal, &aliases);
            const int i = findMove(legal, aliases, cycle[ply % 4]);
            CHECK(i >= 0);
            if (i < 0) return false;
            game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
            CHECK(!game.status().over);
        }
        return true;
    };
    SearchParams p;
    p.m = 64;
    p.n = 512;
    p.rootTest = false;
    p.rootWins = false;
    p.gumbelScale = 0;
    // ---- Arm A, a plain repetition. Two kings and a pawn each, far apart; the kings go to and fro.
    // After ten plies Sente is to move and its position occurs for the third time. If it goes back
    // (20s20r), Gote's reply 10b10a completes a fourth occurrence: a draw Gote can have.
    {
        const Position pos = build(SENTE, {{"20r", "KI"}, {"10a", "ki"}, {"30jj", "PA"}, {"1a", "pa"}});
        const char* cycle[4] = {"20r20s", "10a10b", "20s20r", "10b10a"};
        // positions before plies 0, 4, 8 are the same; the root (before ply 10) is that of plies 2 and 6
        for (int arm = 0; arm <= 2; ++arm) {
            Game game(pos);
            if (!play(game, cycle, 10)) return;
            p.repetition = arm;
            Rng rng(7);
            const SearchResult r = run(s, game, Context(), p, rng, losingNet(GOTE));
            CHECK(r.kind == RootKind::Searched);
            const RootMove* back = rootMoveNamed(s, r, "20s20r");
            CHECK(back && back->visits > 0);
            if (!back) return;
            if (arm == 0) {
                CHECK(back->q.w > 0.5f);                    // the stand-in says Sente wins; the draw is seen only where the tree reaches it
            } else {
                CHECK(back->q.d == 1 && back->q.w == 0 && back->q.l == 0);      // exactly the draw Gote can have
                CHECK(moveName(s, r) != "20s20r");          // and Sente, ahead, does not go back
                CHECK(r.played.w > 0.5f);
            }
            // the root is not touched: its own value is the network's
            CHECK(r.raw.w > 0.9f);
        }
        // The side behind is not told to avoid anything: with Gote winning by the stand-in, the same
        // move is worth what the search finds below it, at least the draw for Gote, so not better for Sente.
        Game game(pos);
        if (!play(game, cycle, 10)) return;
        p.repetition = 1;
        Rng rng(7);
        const SearchResult r = run(s, game, Context(), p, rng, losingNet(SENTE));
        const RootMove* back = rootMoveNamed(s, r, "20s20r");
        CHECK(back && back->visits > 0 && back->q.l > 0.5f);
    }
    // ---- Arm A, a repetition by checks. Sente's rook checks the king on files 10 and 12 with every
    // move. The root is Sente's, third occurrence; after 12f10f Gote's 10a12a completes a fourth
    // occurrence in which Sente gave check throughout: Gote wins by the rule, so the move loses.
    {
        const Position pos = build(SENTE, {{"30jj", "KI"}, {"10f", "RO"}, {"12a", "ki"}});
        const char* cycle[4] = {"10f12f", "12a10a", "12f10f", "10a12a"};
        Game check(pos);
        if (!play(check, cycle, 11)) return;
        generateLegal(check.pos, legal, &aliases);
        const int last = findMove(legal, aliases, "10a12a");
        CHECK(last >= 0);
        if (last < 0) return;
        check.play(legal[size_t(last)], legal.capsOf(legal[size_t(last)]));
        const Status st = check.status();
        CHECK(st.over && st.winner == GOTE);                // the rule: the side that gave check throughout loses
        for (int arm = 0; arm <= 1; ++arm) {
            Game game(pos);
            if (!play(game, cycle, 10)) return;
            p.repetition = arm;
            Rng rng(7);
            const SearchResult r = run(s, game, Context(), p, rng, losingNet(GOTE));
            const RootMove* back = rootMoveNamed(s, r, "12f10f");
            CHECK(back != nullptr);
            if (!back || !back->visits) continue;
            if (arm == 1) {
                CHECK(back->q.l == 1 && back->q.w == 0);
                CHECK(moveName(s, r) != "12f10f");
            }
        }
    }
    // ---- Arm B. After three plies of the first cycle Gote is to move; 10b10a leads back to the
    // first position, which has occurred once. With arm B it counts as a draw and is not searched;
    // with arm A and without, it is searched and the stand-in's value stands.
    {
        const Position pos = build(SENTE, {{"20r", "KI"}, {"10a", "ki"}, {"30jj", "PA"}, {"1a", "pa"}});
        const char* cycle[4] = {"20r20s", "10a10b", "20s20r", "10b10a"};
        int nodes[3] = {0, 0, 0};
        for (int arm = 0; arm <= 2; ++arm) {
            Game game(pos);
            if (!play(game, cycle, 3)) return;
            p.repetition = arm;
            Rng rng(7);
            const SearchResult r = run(s, game, Context(), p, rng, losingNet(SENTE));
            const RootMove* back = rootMoveNamed(s, r, "10b10a");
            CHECK(back && back->visits > 0);
            if (!back) return;
            nodes[arm] = r.evaluations;
            if (arm == 2) CHECK(back->q.d == 1 && back->q.w == 0 && back->q.l == 0);
            else CHECK(back->q.w > 0.5f);                    // Gote wins by the stand-in
            if (arm == 2) CHECK(moveName(s, r) != "10b10a"); // Gote, ahead, does not go back
        }
        CHECK(nodes[0] == nodes[1]);                         // arm A changes nothing where no fourth occurrence is near
    }
}

// What a draw by repetition is worth in the search (SearchParams::repetitionCost, a test for self-play).
static void testRepetitionCost(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    MoveList legal;
    std::vector<Alias> aliases;
    auto play = [&](Game& game, const char* const* cycle, int plies) {
        for (int ply = 0; ply < plies; ++ply) {
            generateLegal(game.pos, legal, &aliases);
            const int i = findMove(legal, aliases, cycle[ply % 4]);
            CHECK(i >= 0);
            if (i < 0) return false;
            game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
            CHECK(!game.status().over);
        }
        return true;
    };
    auto near = [](float a, float b) { return std::fabs(a - b) < 1e-6f; };
    SearchParams p;
    p.m = 64;
    p.n = 512;
    p.rootTest = false;
    p.rootWins = false;
    p.gumbelScale = 0;
    p.repetitionCost = 0.25f;
    const Position pos = build(SENTE, {{"20r", "KI"}, {"10a", "ki"}, {"30jj", "PA"}, {"1a", "pa"}});
    const char* cycle[4] = {"20r20s", "10a10b", "20s20r", "10b10a"};
    // ---- At the root. After eleven plies Gote is to move and 10b10a completes the fourth occurrence.
    // The move is worth -0.25 to Gote, with the claim of arm A and without; Gote, losing by the
    // stand-in, still plays it. The game that ends so is a draw as before.
    for (int arm = 0; arm <= 1; ++arm) {
        Game game(pos);
        if (!play(game, cycle, 11)) return;
        p.repetition = arm;
        Rng rng(7);
        const SearchResult r = run(s, game, Context(), p, rng, losingNet(GOTE));
        const RootMove* back = rootMoveNamed(s, r, "10b10a");
        CHECK(back && back->visits > 0);
        if (!back) return;
        CHECK(back->q.w == 0 && near(back->q.d, 0.75f) && near(back->q.l, 0.25f));
        CHECK(moveName(s, r) == "10b10a");
        CHECK(r.raw.l > 0.9f);                              // the root's own value is the network's
        generateLegal(game.pos, legal, &aliases);
        const int i = findMove(legal, aliases, "10b10a");
        game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
        const Status st = game.status();
        CHECK(st.over && st.winner < 0 && st.reason == EndReason::RepetitionDraw);
    }
    // A side that the stand-in puts ahead of -0.25 does not play it: with Gote winning it plays on.
    {
        Game game(pos);
        if (!play(game, cycle, 11)) return;
        p.repetition = 1;
        Rng rng(7);
        const SearchResult r = run(s, game, Context(), p, rng, losingNet(SENTE));
        CHECK(moveName(s, r) != "10b10a");
    }
    // ---- Below the root, with the claim. After ten plies Sente is to move; if it goes back, Gote can
    // complete the fourth occurrence, which is worth -0.25 to Gote: the move back is worth +0.25 to Sente.
    {
        Game game(pos);
        if (!play(game, cycle, 10)) return;
        p.repetition = 1;
        Rng rng(7);
        const SearchResult r = run(s, game, Context(), p, rng, losingNet(SENTE));
        const RootMove* back = rootMoveNamed(s, r, "20s20r");
        CHECK(back && back->visits > 0);
        if (!back) return;
        // Gote wins by the stand-in, so its claim is not what counts: the move back loses for Sente.
        CHECK(back->q.l > 0.5f);
        Game game2(pos);
        if (!play(game2, cycle, 10)) return;
        Rng rng2(7);
        const SearchResult r2 = run(s, game2, Context(), p, rng2, losingNet(GOTE));
        const RootMove* back2 = rootMoveNamed(s, r2, "20s20r");
        CHECK(back2 && back2->visits > 0);
        if (!back2) return;
        // Gote loses by the stand-in and has the claim, at its cost: exactly +0.25 for Sente.
        CHECK(near(back2->q.w, 0.25f) && near(back2->q.d, 0.75f) && back2->q.l == 0);
    }
    // ---- A repetition by checks keeps the rule's result: the checking side's move back is a loss.
    {
        const Position chk = build(SENTE, {{"30jj", "KI"}, {"10f", "RO"}, {"12a", "ki"}});
        const char* cyc[4] = {"10f12f", "12a10a", "12f10f", "10a12a"};
        Game game(chk);
        if (!play(game, cyc, 10)) return;
        p.repetition = 1;
        Rng rng(7);
        const SearchResult r = run(s, game, Context(), p, rng, losingNet(GOTE));
        const RootMove* back = rootMoveNamed(s, r, "12f10f");
        CHECK(back != nullptr);
        if (back && back->visits) CHECK(back->q.l == 1 && back->q.w == 0);
    }
}

// The royal-safety pass below the root counts the occurrences exactly (2026-12-31): a move that leaves
// the royal capturable is a proven loss and has no prior unless the position after it has occurred
// three times. Here it has occurred twice, at a node below the root, and the move must not be visited.
static void testSafetyCountsExactly(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    const Position pos = build(SENTE, {{"30jj", "KI"}, {"10f", "RO"}, {"10a", "ki"}});
    Game game(pos);
    MoveList legal;
    std::vector<Alias> aliases;
    const char* cycle[4] = {"10f10e", "10a12a", "10e10f", "12a10a"};
    for (int ply = 0; ply < 6; ++ply) {
        generateLegal(game.pos, legal, &aliases);
        const int i = findMove(legal, aliases, cycle[ply % 4]);
        CHECK(i >= 0);
        if (i < 0) return;
        game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
    }
    // Sente to move; after 10e10f Gote's 12a10a puts the king on the rook's file, in a position that
    // has occurred twice (before plies 0 and 4). It loses the king and is no repetition.
    SearchParams p;
    p.m = 4;
    p.n = 256;
    p.rootTest = false;
    p.rootWins = false;
    p.gumbelScale = 0;
    Rng rng(5);
    Sq from, to;
    CHECK(parseSquare("10e", from) && parseSquare("10f", to));
    // Sente loses everywhere by the value; its prior prefers the rook's move back, so that the node after it is searched well.
    const Net net = [from, to](const Encoded& e, float value[3], std::vector<float>& logits) {
        const float x = e.mover == SENTE ? -3.0f : 3.0f;
        value[0] = x;
        value[1] = 0;
        value[2] = -x;
        logits.assign(e.moves(), 0.0f);
        if (e.mover == SENTE)
            for (size_t i = 0; i < e.moves(); ++i)
                if (e.from[i] == from && e.to[i] == to) logits[i] = 6.0f;
    };
    const SearchResult r = run(s, game, Context(), p, rng, net);
    const RootMove* m = rootMoveNamed(s, r, "10e10f");
    CHECK(m && m->visits > 60);
    // By the stand-in Sente loses everywhere (a win has 0.0025). A visit to the king's move would count a full win.
    if (m) CHECK(m->q.w < 0.01f);
}

// A win in 3 is claimed only if no fourth occurrence can cut it short: here the only one is a check
// that the opponent answers by completing the fourth occurrence, and the checking side then loses.
static void testWinIn3AndRepetition(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    SearchParams p;
    // The prince on 1q can step only onto attacked squares; the pawn on 36c gives Gote a free move.
    const Position pos = build(SENTE, {{"30jj", "KI"}, {"2x", "RO"}, {"20q", "RO"}, {"20s", "RO"}, {"10r", "RO"}, {"5u", "PA"},
                                       {"1q", "cp"}, {"36c", "pa"}});
    Game game(pos);
    MoveList legal;
    std::vector<Alias> aliases;
    const char* cycle[4] = {"10r10u", "1q1r", "10u10r", "1r1q"};
    auto play = [&](Game& g, const char* name) {
        generateLegal(g.pos, legal, &aliases);
        const int i = findMove(legal, aliases, name);
        CHECK(i >= 0);
        if (i >= 0) g.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
    };
    for (int ply = 0; ply < 10; ++ply) {
        play(game, cycle[ply % 4]);
        CHECK(!game.status().over);
        if (ply % 4 != 1) continue;
        // Sente to move, the rook on 10u: the check on 10r wins in 3, the first and the second time.
        Rng rng(1);
        s.start(game, Context(), p, rng);
        if (ply < 9) {
            CHECK(s.done() && s.result().kind == RootKind::Win3 && s.result().evaluations == 0);
            CHECK(moveString(s.rootLegal()[size_t(s.result().engineMove)]) == "10u10r");
        }
    }
    // The third time the reply 1r1q is the fourth occurrence, and Sente has given check with every move.
    Game after = game;
    play(after, "10u10r");
    play(after, "1r1q");
    const Status st = after.status();
    CHECK(st.over && st.winner == GOTE && st.reason == EndReason::PerpetualCheck);
    generateLegal(game.pos, legal);
    Position copy = game.pos;
    const int w = findWinIn3(copy, legal);
    CHECK(w >= 0 && moveString(legal[size_t(w)]) == "10u10r" && findWinIn3(copy, legal, w + 1) < 0);
    // So the search runs, and in its tree the line is a loss for Sente: after the check every move of
    // Gote but one leaves the prince capturable and has no prior, and that one is the fourth occurrence.
    // The stand-in puts the prior on the check, so that half of the visits go there.
    p.m = 2;
    p.gumbelScale = 0;
    const Encoded* rootEnc = &s.rootEncoded();
    const Net net = [&](const Encoded& e, float value[3], std::vector<float>& logits) {
        uniformNet(e, value, logits);
        if (&e != rootEnc) return;
        for (size_t i = 0; i < e.moves(); ++i)
            if (moveString(s.rootLegal()[e.order[i]]) == "10u10r") logits[i] = 5;
    };
    Rng rng(2);
    const SearchResult r = run(s, game, Context(), p, rng, net);
    CHECK(r.kind == RootKind::Searched && r.moves.size() == 2);
    CHECK(moveName(s, r) != "10u10r");
    bool found = false;
    for (const RootMove& m : r.moves)
        if (moveString(s.rootLegal()[s.rootEncoded().order[m.move]]) == "10u10r") {
            found = true;
            CHECK(m.visits == 32 && std::fabs(m.q.scalar() + 31.0f / 32) < 1e-5f);
        }
    CHECK(found);
}

static void testImprovedPolicy() {
    const float inf = std::numeric_limits<float>::infinity();
    const std::vector<float> logits = {0.0f, 1.0f, -inf, 0.5f, 0.0f};
    std::vector<RootMove> moves(3);
    moves[0].move = 1;
    moves[0].visits = 3;
    moves[0].q = Wdl{0.2f, 0.2f, 0.6f};
    moves[1].move = 3;
    moves[1].visits = 1;
    moves[1].q = Wdl{0.9f, 0.0f, 0.1f};
    moves[2].move = 4;
    moves[2].provenLoss = true;
    const Wdl raw{0.3f, 0.4f, 0.3f};
    std::vector<float> pi;
    Wdl mix;
    Search::improvedPolicy(logits, raw, moves, 50, 1, pi, &mix);
    // by hand
    const double z = 1 + std::exp(1.0) + std::exp(0.5) + 1;
    const double p1 = std::exp(1.0) / z, p3 = std::exp(0.5) / z;
    const double q1 = 0.2 - 0.6, q3 = 0.9 - 0.1;
    const double mixScalar = (0.0 + 4.0 / (p1 + p3) * (p1 * q1 + p3 * q3)) / 5.0;
    CHECK(std::fabs(mix.scalar() - mixScalar) < 1e-5);
    const double scale = 53;
    const double x0 = 0 + scale * (mixScalar + 1) / 2, x1 = 1 + scale * (q1 + 1) / 2, x3 = 0.5 + scale * (q3 + 1) / 2;
    const double mx = std::max(x0, std::max(x1, x3));
    const double e0 = std::exp(x0 - mx), e1 = std::exp(x1 - mx), e3 = std::exp(x3 - mx);
    CHECK(pi[2] == 0 && pi[4] == 0);
    CHECK(std::fabs(pi[0] - e0 / (e0 + e1 + e3)) < 1e-5 && std::fabs(pi[1] - e1 / (e0 + e1 + e3)) < 1e-5 &&
          std::fabs(pi[3] - e3 / (e0 + e1 + e3)) < 1e-5);
    double sum = 0;
    for (float x : pi) sum += x;
    CHECK(std::fabs(sum - 1) < 1e-5);
}

// The root test on positions of random games: every move it removes is a loss in 3 by the slow
// checker, and it does fire.
static void testRootTest(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    SearchParams p;
    p.n = 16;
    PlayerOptions opt;
    long tested = 0, fired = 0, searches = 0, usedUp = 0;
    MoveList legal, reply;
    for (uint64_t g = 1; g <= 12; ++g) {
        Position start;
        loadSfen(kStartSfen, start);
        Game game(start);
        Rng rng(1000 + g), srng(2000 + g);
        Context ctx;
        for (int ply = 0; ply < 1500; ++ply) {
            generateLegal(game.pos, legal);
            if (game.status(legal.size() ? 1 : 0).over) break;
            if (ply >= 300 && ply % 40 == 0) {
                ctx.ply = ply;
                const SearchResult r = run(s, game, ctx, p, srng, uniformNet);
                ++searches;
                tested += r.rootTested;
                fired += r.rootFired;
                int marked = 0;
                for (const RootMove& m : r.moves) {
                    if (!m.provenLoss) continue;
                    ++marked;
                    Position after = game.pos;
                    const Move& mv = s.rootLegal()[s.rootEncoded().order[m.move]];
                    Undo u;
                    makeMove(after, mv, s.rootLegal().capsOf(mv), u);
                    generateLegal(after, reply);
                    CHECK(findWinIn3Slow(after, reply) >= 0);
                    CHECK(m.visits == 0 && int(m.move) != r.move);
                }
                CHECK(marked == r.rootFired || r.kind != RootKind::Searched);
                // no untested move is sampled while a tested move holds
                const int heldMoves = r.rootTested - r.rootFired;
                if (r.kind == RootKind::Searched && heldMoves > 0) CHECK(int(r.moves.size()) - marked == heldMoves);
                if (r.kind == RootKind::Searched && r.rootTested >= 2 * p.m) ++usedUp;
            }
            const int i = chooseMove(game, legal, rng, opt);
            game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
        }
    }
    std::printf("root test: %ld searches, %ld moves tested, %ld removed, the budget used up in %ld\n", searches, tested, fired, usedUp);
    CHECK(searches > 100 && fired > 0);
}

// The aids: off they change nothing; the prior boost moves prior to the capture of a royal.
static void testAids(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    const Position pos = build(SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"19a", "ki"}, {"30a", "cp"}, {"30e", "RO"}, {"5e", "PA"}});
    SearchParams p;
    Game game(pos);
    Rng rng(4);
    const SearchResult r = run(s, game, Context(), p, rng, uniformNet);
    int capture = -1;
    for (size_t i = 0; i < r.logits.size(); ++i)
        if (s.rootEncoded().royalsCaptured[i] > 0) capture = int(i);
    CHECK(capture >= 0);
    const float flat = r.logits[size_t(capture)];
    CHECK(flat == 0);
    p.priorBoost = 0.5f;
    Rng rng2(4);
    const SearchResult b = run(s, game, Context(), p, rng2, uniformNet);
    double sum = 0;
    for (float x : b.logits)
        if (std::isfinite(x)) sum += std::exp(double(x));
    CHECK(std::fabs(sum - 1) < 1e-4);
    // the capture is there with and without promotion: together they get the boost
    double onCapture = 0;
    for (size_t i = 0; i < b.logits.size(); ++i)
        if (s.rootEncoded().royalsCaptured[i] > 0) onCapture += std::exp(double(b.logits[i]));
    CHECK(onCapture > 0.5 && onCapture < 0.52);
    p.priorBoost = 0;
    p.materialBlend = 0.5f;
    Rng rng3(4);
    const SearchResult mb = run(s, game, Context(), p, rng3, uniformNet);
    CHECK(mb.raw.scalar() > 0);      // Sente has the rook and a pawn more
    p.materialFlat = true;           // no side is down to one royal here: the same value
    Rng rng3f(4);
    CHECK(run(s, game, Context(), p, rng3f, uniformNet).raw.scalar() == mb.raw.scalar());
    // A temperature above 1 flattens the root prior: logits are divided by it.
    const Net peaked = [&](const Encoded& e, float value[3], std::vector<float>& logits) {
        uniformNet(e, value, logits);
        logits[0] = 4;
    };
    p = SearchParams();
    Rng rng4(4);
    const SearchResult cold = run(s, game, Context(), p, rng4, peaked);
    p.rootPriorTemp = 2;
    Rng rng5(4);
    const SearchResult warm = run(s, game, Context(), p, rng5, peaked);
    CHECK(cold.logits[0] == 4 && warm.logits[0] == 2 && warm.logits[1] == 0);
    // The move drawn from the improved policy over all moves: not always the survivor of the halving,
    // and only moves that the improved policy gives weight.
    p = SearchParams();
    p.sampleFromImproved = true;
    int other = 0;
    std::vector<float> pi;
    Rng rng6(6);
    for (int k = 0; k < 40; ++k) {
        const SearchResult r6 = run(s, game, Context(), p, rng6, uniformNet);
        Search::improvedPolicy(r6.logits, r6.raw, r6.moves, p.cVisit, p.cScale, pi);
        CHECK(pi[size_t(r6.move)] > 0 && r6.engineMove == int(s.rootEncoded().order[size_t(r6.move)]));
        other += r6.move != int(r6.moves[0].move);
    }
    CHECK(other > 5);
}

// A value that depends on the position in a fixed pseudo-random way; flat prior.
static void noisyNet(const Encoded& e, float value[3], std::vector<float>& logits) {
    uint32_t h = 2166136261u;
    for (int i = 0; i < NSQ; ++i) h = (h ^ uint32_t(e.board[i])) * 16777619u;
    h = (h ^ uint32_t(e.mover)) * 16777619u;
    const float x = float(h % 2001) / 1000.0f - 1.0f;
    value[0] = x;
    value[1] = 0;
    value[2] = -x;
    logits.assign(e.moves(), 0.0f);
}

// The measurement SearchParams::evenVisits: every sampled move gets the same visits, and its value
// after 1, 2, 4, ... of them is kept.
static void testTrace(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    Position start;
    loadSfen(kStartSfen, start);
    Game game(start);
    SearchParams even;
    even.evenVisits = 16;
    Rng rng(7);
    std::vector<int> batches;
    const SearchResult r = run(s, game, Context(), even, rng, noisyNet, &batches);
    CHECK(batches.size() == 17 && r.evaluations == 1 + 16 * 16 && r.moves.size() == 16 && r.traceMoves.size() == 16);
    CHECK(r.trace.size() == 16 * size_t(kTraceSteps) && kTraceVisits[4] == 15 && kTraceVisits[5] == 16);
    auto at = [](const SearchResult& x, uint16_t move, int step) {
        for (size_t a = 0; a < x.traceMoves.size(); ++a)
            if (x.traceMoves[a] == move) return x.trace[a * size_t(kTraceSteps) + size_t(step)];
        return 2.0f;
    };
    bool differ = false;
    for (const RootMove& m : r.moves) {
        CHECK(m.visits == 16 && std::fabs(m.q.scalar() - at(r, m.move, 5)) < 1e-6f);      // the last value kept is the result's
        CHECK(std::isnan(at(r, m.move, 6)) && std::fabs(at(r, m.move, 0)) <= 1);
        differ |= std::fabs(at(r, m.move, 0) - at(r, m.move, 5)) > 1e-3f;
    }
    CHECK(differ);
    // The first visits of a move do not depend on how many follow: a shorter measurement has the same values.
    even.evenVisits = 4;
    Rng again(7);
    const SearchResult r4 = run(s, game, Context(), even, again, noisyNet);
    for (size_t a = 0; a < 16; ++a) {
        CHECK(r4.traceMoves[a] == r.traceMoves[a]);
        for (int step = 0; step < 3; ++step) CHECK(r4.trace[a * size_t(kTraceSteps) + size_t(step)] == r.trace[a * size_t(kTraceSteps) + size_t(step)]);
        CHECK(std::isnan(r4.trace[a * size_t(kTraceSteps) + 3]));
    }
    // And they are the visits of the search itself: with the same seed it samples the same moves, and
    // the value of a move it dropped after one visit, or kept to its 15th, is the value kept here.
    Rng same(7);
    const SearchResult n = run(s, game, Context(), SearchParams(), same, noisyNet);
    int one = 0, fifteen = 0;
    for (const RootMove& m : n.moves) {
        if (m.visits == 1) one += std::fabs(m.q.scalar() - at(r, m.move, 0)) < 1e-6f;
        if (m.visits == 15) fifteen += std::fabs(m.q.scalar() - at(r, m.move, 4)) < 1e-6f;
    }
    CHECK(one == 8 && fifteen == 2 && n.traceMoves.empty() && n.trace.empty());
}

// The test of the bonus for the nearer win (SearchParams::nearSlope): the nearness comes with the answers.
static bool g_nearFlip = false;
static float nearOf(const Encoded& e, int which) {
    uint64_t h = 1469598103934665603ULL;
    for (int s = 0; s < NSQ; ++s) h = (h ^ e.board[s]) * 1099511628211ULL;
    const float x = float((h >> 20) % 1000) / 1000.0f;
    return (g_nearFlip ? 1.0f - x : x) + (which ? 0.25f : 0.0f);      // for the mover, for the opponent
}

static SearchResult runNear(Search& s, Game& game, const SearchParams& p, Rng& rng, const Net& net, bool give = true) {
    s.start(game, Context(), p, rng);
    std::vector<float> logits;
    float value[3];
    while (!s.done()) {
        const std::vector<EvalRequest> pend = s.pending();
        for (const EvalRequest& r : pend) {
            net(*r.enc, value, logits);
            const float near[2] = {nearOf(*r.enc, 0), nearOf(*r.enc, 1)};
            s.supply(r.node, value, logits.data(), give ? near : nullptr);
        }
        s.advance();
    }
    return s.result();
}

static void testNear(const PieceValues& v) {
    Encoder enc(v);
    Search s(v, enc);
    Position start;
    loadSfen(kStartSfen, start);
    // a search of one ply, no noise: every sampled move has one visit, a position at which the other side moves
    SearchParams p;
    p.gumbelScale = 0;
    p.m = 16;
    p.n = 16;
    auto same = [](const SearchResult& a, const SearchResult& b) {
        bool ok = a.move == b.move && a.moves.size() == b.moves.size() && a.mix.scalar() == b.mix.scalar();
        for (size_t i = 0; ok && i < a.moves.size(); ++i)
            ok = a.moves[i].move == b.moves[i].move && a.moves[i].visits == b.moves[i].visits && a.moves[i].q.scalar() == b.moves[i].q.scalar();
        return ok;
    };
    Game game(start);
    Rng r0(3), r1(3), r2(3), r3(3), r4(3), r5(3);
    const SearchResult plain = run(s, game, Context(), p, r0, uniformNet);
    // off: the nearness that comes with the answers changes nothing
    const SearchResult off = runNear(s, game, p, r1, uniformNet);
    CHECK(!s.wantsNear() && same(plain, off) && off.moves[0].bonus == 0);
    // on, the root's mover always "ahead": the move whose position is nearest is chosen, with the bonus the rule gives:
    // the nearness after the move less the median of the sixteen moves
    SearchParams on = p;
    on.nearSlope = 0.1f;
    on.nearCap = 1;
    on.nearThreshold = -1;
    const SearchResult a = runNear(s, game, on, r2, uniformNet);
    CHECK(s.wantsNear() && a.moves.size() == 16);
    std::vector<float> nears;
    for (const RootMove& m : a.moves) nears.push_back(m.near);
    std::sort(nears.begin(), nears.end());
    const float median = 0.5f * (nears[7] + nears[8]);
    CHECK(std::fabs(a.nearReference - median) < 1e-6f);
    float best = -1;
    bool rule = true, differ = false;
    int nearer = 0, farther = 0;
    for (const RootMove& m : a.moves) {
        best = std::max(best, m.near);
        rule &= m.visits == 1 && m.near >= 0.25f && std::fabs(m.bonus - 0.1f * (m.near - median)) < 1e-6f;       // the opponent moves there: its second number
        differ |= m.near != a.moves[0].near;
        nearer += m.bonus > 0;
        farther += m.bonus < 0;
    }
    CHECK(rule && differ && a.moves[0].near == best && a.move == int(a.moves[0].move));
    CHECK(nearer >= 1 && farther >= 1 && nearer <= 8 && farther <= 8);       // around the median: as many above as below
    // with the nearness turned round the choice is another move: the farthest of before
    g_nearFlip = true;
    Rng r7(3);
    const SearchResult t = runNear(s, game, on, r7, uniformNet);
    g_nearFlip = false;
    float worst = 2;
    uint16_t farthest = 0;
    for (const RootMove& m : a.moves)
        if (m.near < worst) {
            worst = m.near;
            farthest = m.move;
        }
    CHECK(t.move == int(farthest) && t.move != a.move);
    // the values that are recorded are without the bonus
    for (const RootMove& m : a.moves) CHECK(std::fabs(m.q.scalar()) < 1e-6f);
    // the cap
    on.nearCap = 0.001f;
    const SearchResult c = runNear(s, game, on, r3, uniformNet);
    for (const RootMove& m : c.moves) CHECK(std::fabs(m.bonus) <= 0.001f + 1e-9f);
    CHECK(c.moves[0].bonus == 0.001f);
    // the root's mover is not ahead (its value is 0, the threshold 0.5): no bonus, the same search as without
    on.nearCap = 1;
    on.nearThreshold = 0.5f;
    const SearchResult b = runNear(s, game, on, r4, uniformNet);
    CHECK(same(plain, b) && b.moves[0].bonus == 0);
    // deeper: the bonus acts inside the tree only where the root's mover moves, and the search still spends its simulations
    SearchParams deep = on;
    deep.m = 4;
    deep.n = 64;
    deep.nearThreshold = -1;
    const SearchResult d = runNear(s, game, deep, r5, uniformNet);
    int visits = 0;
    for (const RootMove& m : d.moves) visits += m.visits;
    CHECK(visits == 64 && d.kind == RootKind::Searched);
    // a visit that ends in a win by the rules for the root's mover has the nearness nearWin
    const Position pos = build(SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"30a", "ki"}, {"30e", "RO"}});
    Game won(pos);
    SearchParams w = on;
    w.rootWins = false;          // or the root would play the win at once
    w.rootTest = false;
    w.m = 400;
    w.n = 400;
    w.nearThreshold = -1;
    w.nearWin = 7;
    Rng r6(5);
    const SearchResult e = runNear(s, won, w, r6, uniformNet);
    int wins = 0;
    for (const RootMove& m : e.moves)
        if (m.visits && m.q.w >= 1.0f) {
            ++wins;
            CHECK(m.near == 7.0f);
        }
    CHECK(wins >= 1);
    const Move& m = s.rootLegal()[size_t(e.engineMove)];
    won.play(m, s.rootLegal().capsOf(m));
    CHECK(won.pos.royals[GOTE] == 0);
    // the bonus of a move that captures a royal is not negative, whatever the nearness after it
    const Position two = build(SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"19a", "ki"}, {"30a", "cp"}, {"30e", "RO"}});
    Game g2(two);
    SearchParams c2 = on;
    c2.m = 400;
    c2.n = 400;
    c2.nearThreshold = -1;
    c2.nearSlope = 10;           // with it every move is at the cap, above or below
    c2.nearCap = 0.02f;
    Rng r8(5);
    const SearchResult k = runNear(s, g2, c2, r8, uniformNet);
    const Encoded& re = s.rootEncoded();
    int captures = 0, below = 0;
    for (const RootMove& mv : k.moves) {
        if (!mv.visits) continue;
        if (re.royalsCaptured[mv.move] > 0) {
            ++captures;
            CHECK(mv.bonus >= 0);
        } else if (mv.bonus < 0) {
            ++below;
        }
    }
    CHECK(captures >= 1 && below >= 1);
}

int main() {
    initTables();
    PieceValues v;
    const std::string err = v.load("az/data/piece_values.tsv");
    if (!err.empty()) {
        std::printf("%s (run the tests from the repository root)\n", err.c_str());
        return 2;
    }
    testSchedule();
    testImprovedPolicy();
    testShape(v);
    testModes(v);
    testExactRoots(v);
    testTakesRoyal(v);
    testSafety(v);
    testRepetition(v);
    testWinIn3AndRepetition(v);
    testRepetitionInTree(v);
    testRepetitionCost(v);
    testSafetyCountsExactly(v);
    testAids(v);
    testRootTest(v);
    testTrace(v);
    testNear(v);
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
