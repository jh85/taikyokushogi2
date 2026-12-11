// Unit tests of the AlphaZero agent's C++ side. Run from the repository root.
#include "encode.h"
#include "players.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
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

// The moves the baseline player may choose in a position, as strings.
static std::vector<std::string> bestMoves(const PieceValues& v, Position pos, bool* mate = nullptr) {
    BaselinePlayer player(v);
    Game game(pos);
    MoveList legal;
    generateLegal(game.pos, legal);
    std::vector<std::string> out;
    BaselineInfo info;
    Rng rng(1);
    for (int k = 0; k < 200; ++k) {
        const int i = player.choose(game, legal, rng, &info);
        const std::string s = moveString(legal[size_t(i)]);
        if (std::find(out.begin(), out.end(), s) == out.end()) out.push_back(s);
    }
    if (mate) *mate = info.mate;
    if (std::getenv("TKAZ_SHOW")) {
        std::printf("best %.2f mate %d:", double(info.best), info.mate ? 1 : 0);
        for (size_t k = 0; k < out.size() && k < 12; ++k) std::printf(" %s", out[k].c_str());
        std::printf("\n");
    }
    return out;
}

static float scoreOf(const PieceValues& v, Position pos, const std::string& move) {
    BaselinePlayer player(v);
    MoveList legal;
    generateLegal(pos, legal);
    std::vector<float> scores;
    player.score(pos, legal, scores);
    for (size_t i = 0; i < legal.size(); ++i)
        if (moveString(legal[i]) == move) return scores[i];
    std::printf("no move %s\n", move.c_str());
    return -12345;
}

static bool only(const std::vector<std::string>& got, const std::string& want) { return got.size() == 1 && got[0] == want; }
static bool has(const std::vector<std::string>& got, const std::string& s) { return std::find(got.begin(), got.end(), s) != got.end(); }

static void testValues(const PieceValues& v) {
    const Piece pawn = pieceFromToken("PA"), king = pieceFromToken("KI"), prince = pieceFromToken("CP");
    CHECK(v.of(pawn) > 0);
    CHECK(v.of(king) > 20 * v.of(pawn) && v.of(king) == v.of(prince));
    CHECK(v.lastRoyal > v.of(king));
    CHECK(v.of(pieceFromToken("pa")) == v.of(pawn));   // the same for both sides
    for (int n = 0; n < NNOT; ++n) {
        const Piece p = makePiece(SENTE, n);
        CHECK(v.of(p) > 0);
        if (!g_info[p].royal) CHECK(v.of(p) < v.of(king));
    }
    const Position two = build(SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"19a", "ki"}});
    CHECK(v.of(two, king) == v.of(king));
    CHECK(v.of(two, pieceFromToken("ki")) == v.lastRoyal);
    CHECK(v.material(two, SENTE) == double(v.of(king)) * 2 && v.material(two, GOTE) == double(v.lastRoyal));
    CHECK(v.materialFlat(two, SENTE) == v.material(two, SENTE) && v.materialFlat(two, GOTE) == double(v.of(king)));
}

static void testBaseline(const PieceValues& v) {
    bool mate = false;
    // Takes a royal when there are two: not a win, so the mate checker is silent and the score decides.
    {
        const Position pos = build(SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"19a", "ki"}, {"30a", "cp"}, {"19e", "RO"},
                                           {"30t", "ro"}});
        CHECK(only(bestMoves(v, pos, &mate), "19e19a+") && !mate);   // and promotes: worth more
    }
    // Takes the last royal by the mate checker.
    {
        const Position pos = build(SENTE, {{"19jj", "KI"}, {"19a", "ki"}, {"19e", "RO"}});
        CHECK(only(bestMoves(v, pos, &mate), "19e19a") && mate);
    }
    // Takes a free piece, and the more valuable of two.
    {
        const Position pos = build(SENTE, {{"1jj", "KI"}, {"2jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19t", "RO"},
                                           {"19p", "pa"}, {"10t", "ro"}});
        CHECK(only(bestMoves(v, pos, &mate), "19t10t"));
    }
    // Does not take a defended Pawn with a Rook; a Pawn does take it when a Rook stands behind it.
    {
        const Position pos = build(SENTE, {{"1jj", "KI"}, {"2jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19t", "RO"},
                                           {"19p", "pa"}, {"19a", "ro"}});
        const std::vector<std::string> got = bestMoves(v, pos);
        CHECK(!has(got, "19t19p") && got.size() > 5);
        CHECK(scoreOf(v, pos, "19t19p") < 0);
        const Position pos2 = build(SENTE, {{"1jj", "KI"}, {"2jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19q", "PA"},
                                            {"19p", "pa"}, {"19a", "ro"}, {"19z", "RO"}});
        CHECK(scoreOf(v, pos2, "19q19p") == v.of(pieceFromToken("PA")));
        const Position pos3 = build(SENTE, {{"1jj", "KI"}, {"2jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19q", "PA"},
                                            {"19p", "pa"}, {"19a", "ro"}});
        CHECK(scoreOf(v, pos3, "19q19p") == 0);   // a Pawn for a Pawn
    }
    // Moves an attacked piece out of the attack, not along its line; takes the attacker if it can.
    {
        const Position pos = build(SENTE, {{"1jj", "KI"}, {"2jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19t", "RO"},
                                           {"19a", "la"}, {"5cc", "PA"}});
        CHECK(only(bestMoves(v, pos), "19t19a+"));
        const Position pos2 = build(SENTE, {{"1jj", "KI"}, {"2jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19t", "RO"},
                                            {"19b", "la"}, {"19a", "ro"}, {"5cc", "PA"}});
        const std::vector<std::string> got2 = bestMoves(v, pos2);
        CHECK(got2.size() > 5);
        for (const std::string& s : got2) CHECK(s.rfind("19t", 0) == 0 && s.rfind("19t19", 0) != 0);
        CHECK(scoreOf(v, pos2, "19t19z") < 0 && scoreOf(v, pos2, "19t10t") == 0);
    }
    // A range capture is an attack through other pieces: the Great general on file 19 takes the Rook
    // behind a Pawn.
    {
        const Position pos = build(SENTE, {{"1jj", "KI"}, {"2jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19t", "RO"},
                                           {"19f", "gg"}, {"19m", "pa"}, {"5cc", "PA"}});
        CHECK(scoreOf(v, pos, "19t19s") < 0 && scoreOf(v, pos, "19t18t") == 0);
        for (const std::string& s : bestMoves(v, pos)) CHECK(s.rfind("19t", 0) == 0 && s.rfind("19t19", 0) != 0);
    }
    // Does not leave one of two royals capturable when it can help it.
    {
        const Position pos = build(SENTE, {{"19jj", "KI"}, {"5jj", "CP"}, {"36a", "ki"}, {"35a", "cp"}, {"19a", "ro"},
                                           {"30t", "PA"}});
        const std::vector<std::string> got = bestMoves(v, pos);
        for (const std::string& s : got) CHECK(s.rfind("19jj", 0) == 0 && s.rfind("19jj19", 0) != 0);   // the King leaves the file
        CHECK(got.size() >= 4);
    }
    // The scores are for every legal move, and the position is restored.
    {
        Position pos;
        loadSfen(kStartSfen, pos);
        const uint64_t hash = pos.hash;
        BaselinePlayer player(v);
        MoveList legal;
        generateLegal(pos, legal);
        std::vector<float> scores;
        player.score(pos, legal, scores);
        CHECK(scores.size() == legal.size() && pos.hash == hash && pos.hash == pos.computeHash());
    }
}

static void testMatchGame(const PieceValues& v) {
    auto a = makePlayer("baseline", &v), b = makePlayer("random", &v);
    CHECK(a && b && !makePlayer("nobody", &v) && !makePlayer("baseline", nullptr));
    const MatchRecord r1 = playMatchGame(7, *a, *b, 400, true);
    const MatchRecord r2 = playMatchGame(7, *a, *b, 400, true);
    CHECK(r1.plies == r2.plies && r1.moves == r2.moves && r1.finalSfen == r2.finalSfen);   // a seed gives one game
    CHECK(int(r1.moves.size()) == r1.plies && r1.plies > 0);
    // the record replays to the same position
    Position pos;
    loadSfen(r1.startSfen, pos);
    Game game(pos);
    MoveList legal;
    std::vector<Alias> aliases;
    int royalsTaken = 0;
    for (const std::string& m : r1.moves) {
        generateLegal(game.pos, legal, &aliases);
        const int i = findMove(legal, aliases, m);
        CHECK(i >= 0);
        if (i < 0) break;
        const int before = game.pos.royals[0] + game.pos.royals[1];
        game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
        royalsTaken += before - (game.pos.royals[0] + game.pos.royals[1]);
    }
    CHECK(toSfen(game.pos, 1 + r1.plies) == r1.finalSfen);
    CHECK(royalsTaken == int(r1.royalCaptures.size()));
}

// ---------------------------------------------------------------- encoder

static const int kTurn[8] = {1, 0, 3, 2, 7, 6, 5, 4};   // a direction after the half turn: F B L R FL FR BL BR

static void testDescriptors() {
    std::vector<float> t(size_t(kTokens) * kDesc);
    descriptorTable(t.data());
    auto row = [&](int id) { return t.data() + size_t(id) * kDesc; };
    for (int k = 0; k < kDesc; ++k) CHECK(row(0)[k] == 0);
    // the 20 leap offsets, closed under the half turn
    const int8_t (*leap)[2] = leapOffsets();
    std::set<std::pair<int, int>> offs;
    for (int i = 0; i < kLeaps; ++i) offs.insert({leap[i][0], leap[i][1]});
    CHECK(offs.size() == size_t(kLeaps));
    int turnedLeap[kLeaps];
    for (int i = 0; i < kLeaps; ++i) {
        turnedLeap[i] = -1;
        for (int j = 0; j < kLeaps; ++j)
            if (leap[j][0] == -leap[i][0] && leap[j][1] == -leap[i][1]) turnedLeap[i] = j;
        CHECK(turnedLeap[i] >= 0);
    }
    std::set<std::vector<float>> patterns;
    for (int n = 0; n < NNOT; ++n) {
        const Piece p = makePiece(SENTE, n);
        const PieceInfo& pi = g_info[p];
        const float* a = row(1 + n);
        const float* b = row(1 + NNOT + n);
        CHECK(a[0] == 1 && b[0] == -1);
        const float* own = a + 1;
        // every slide of the engine's table is in exactly one limit class, and nothing else is set
        for (int d = 0; d < 8; ++d) {
            float sum = 0;
            for (int c = 0; c < kSlideClasses; ++c) sum += own[d * kSlideClasses + c];
            CHECK(sum == (pi.slideLimDir[d] ? 1.0f : 0.0f));
        }
        float leaps = 0;
        for (int i = 0; i < kLeaps; ++i) leaps += own[kDescSlides + kDescSpecialSlides + i];
        CHECK(leaps == float(pi.nLeap));
        const float* st = own + kDescSlides + kDescSpecialSlides + kLeaps + kDescSpecial;
        CHECK(st[0] + st[1] + st[2] + st[3] + st[4] == 1 && st[pi.tier] == 1);
        CHECK(st[5] == float(pi.royal) && st[6] == float(pi.promoted) && st[7] == float(pi.canPromote));
        // the promoted block is the own block of the piece it promotes to, or zero
        const float* prom = own + kDescOwn;
        if (pi.promotedId) {
            CHECK(std::memcmp(prom, row(pi.promotedId) + 1, sizeof(float) * kDescOwn) == 0);
        } else {
            for (int k = 0; k < kDescOwn; ++k) CHECK(prom[k] == 0);
        }
        // the opponent's piece is the same piece after the half turn
        for (int block = 0; block < 2; ++block) {
            const float* x = a + 1 + block * kDescOwn;
            const float* y = b + 1 + block * kDescOwn;
            for (int d = 0; d < 8; ++d) {
                for (int c = 0; c < kSlideClasses; ++c) CHECK(x[d * kSlideClasses + c] == y[kTurn[d] * kSlideClasses + c]);
                for (int c = 0; c < 4; ++c) CHECK(x[kDescSlides + d * 4 + c] == y[kDescSlides + kTurn[d] * 4 + c]);
            }
            for (int i = 0; i < kLeaps; ++i)
                CHECK(x[kDescSlides + kDescSpecialSlides + i] == y[kDescSlides + kDescSpecialSlides + turnedLeap[i]]);
            for (int k = kDescSlides + kDescSpecialSlides + kLeaps; k < kDescOwn; ++k) CHECK(x[k] == y[k]);
        }
        patterns.insert(std::vector<float>(own, own + kDescSlides + kDescSpecialSlides + kLeaps + kDescSpecial));
    }
    // the design counts 224 movement patterns among the kinds; tier and status aside, the descriptors tell as many apart
    std::printf("descriptors: %d features per token, %zu distinct movement patterns\n", kDesc, patterns.size());
    CHECK(patterns.size() >= 200);
}

// The position seen from the other side: the board after a half turn, colours and side to move swapped.
static Position twinOf(const Position& pos) {
    Position t;
    for (int s = 0; s < NSQ; ++s)
        if (pos.board[s]) t.put(Sq(NSQ - 1 - s), makePiece(other(sideOf(pos.board[s])), notationOf(pos.board[s])));
    t.stm = other(pos.stm);
    t.hash = t.computeHash();
    return t;
}

static bool sameEncoding(const Encoded& a, const Encoded& b) {
    return std::memcmp(a.board, b.board, sizeof(a.board)) == 0 && std::memcmp(a.planes, b.planes, sizeof(a.planes)) == 0 &&
           std::memcmp(a.global, b.global, sizeof(a.global)) == 0 && a.from == b.from && a.to == b.to && a.flags == b.flags &&
           a.ncap == b.ncap && a.royalsCaptured == b.royalsCaptured && a.royalsAfter == b.royalsAfter && a.capMove == b.capMove &&
           a.capSq == b.capSq;
}

static void checkEncoding(const PieceValues& v, Encoder& enc, Position& pos, const Context& ctx, long& moves, long& checks,
                          long& royalMoves) {
    Encoded e, t;
    MoveList legal;
    const uint64_t hash = pos.hash;
    enc.encode(pos, ctx, e, &legal);
    CHECK(pos.hash == hash && pos.hash == pos.computeHash());
    const Side us = pos.stm, them = other(us);
    // the twin gives the same request
    Position twin = twinOf(pos);
    Context tctx = ctx;
    tctx.lastFrom = Sq(NSQ - 1 - ctx.lastFrom);
    tctx.lastTo = Sq(NSQ - 1 - ctx.lastTo);
    for (Sq& c : tctx.lastCaptured) c = Sq(NSQ - 1 - c);
    enc.encode(twin, tctx, t);
    CHECK(sameEncoding(e, t));
    CHECK(e.mover == us && t.mover == them);
    // board and value plane
    for (int s = 0; s < NSQ; ++s) {
        const Sq fs = frameSq(us, Sq(s));
        const Piece p = pos.board[s];
        CHECK(e.board[fs] == (p ? 1 + notationOf(p) + (sideOf(p) == us ? 0 : NNOT) : 0));
        CHECK(e.planes[kValue][fs] == (p ? valueCode(v.of(pos, p)) : 0));
        CHECK((e.planes[kDefMover][fs] == 0) == (e.planes[kDefValueMover][fs] == 0));
        CHECK((e.planes[kDefOpp][fs] == 0) == (e.planes[kDefValueOpp][fs] == 0));
        if (e.planes[kDefMover][fs]) CHECK(p && sideOf(p) == us);
        if (e.planes[kDefOpp][fs]) CHECK(p && sideOf(p) == them);
        if (e.planes[kThreatMover][fs] || e.planes[kReachMover][fs]) CHECK(e.planes[kCheapMover][fs] > 0);
        if (e.planes[kThreatOpp][fs] || e.planes[kReachOpp][fs]) CHECK(e.planes[kCheapOpp][fs] > 0);
        CHECK(e.planes[kLastFrom][fs] == (ctx.lastKnown && ctx.lastFrom == s ? 1 : 0));
        CHECK(e.planes[kLastTo][fs] == (ctx.lastKnown && ctx.lastTo == s ? 1 : 0));
    }
    // the move list: a permutation of the engine's list, strictly sorted, with the flags the definitions give
    const size_t n = e.moves();
    CHECK(n == legal.size() && e.order.size() == n && e.flags.size() == n && e.ncap.size() == n && e.royalsAfter.size() == n);
    std::vector<char> used(n, 0);
    std::vector<uint32_t> threat(NSQ, 0), reach(NSQ, 0);
    size_t capAt = 0;
    std::vector<uint16_t> prevKey;
    Undo u;
    for (size_t j = 0; j < n; ++j) {
        CHECK(e.order[j] < n && !used[e.order[j]]);
        if (e.order[j] >= n) break;
        used[e.order[j]] = 1;
        const Move& m = legal[e.order[j]];
        const bool returning = m.to == m.from && !m.promote;
        CHECK(e.from[j] == (returning ? kNoSquare : frameSq(us, m.from)) && e.to[j] == (returning ? kNoSquare : frameSq(us, m.to)));
        CHECK(bool(e.flags[j] & kFlagPromote) == bool(m.promote) && bool(e.flags[j] & kFlagReturning) == returning);
        CHECK(bool(e.flags[j] & kFlagPass) == (returning && m.ncap == 0));
        CHECK(((e.flags[j] >> kFlagLandingsShift) & 3) == m.nLand - 1 && e.ncap[j] == m.ncap);
        CHECK(e.royalsCaptured[j] == royalsAmong(pos, them, legal.capsOf(m), m.ncap));
        std::vector<uint16_t> caps, key = {uint16_t(returning ? 0 : 1), e.from[j], e.to[j], uint16_t(m.promote)};
        for (int k = 0; k < m.ncap; ++k) {
            caps.push_back(uint16_t(frameSq(us, legal.capsOf(m)[k])));
            ++threat[size_t(frameSq(us, legal.capsOf(m)[k]))];
        }
        if (m.to != m.from) ++reach[size_t(frameSq(us, m.to))];
        std::sort(caps.begin(), caps.end());
        for (size_t k = 0; k < caps.size(); ++k) {
            CHECK(capAt < e.capSq.size() && e.capMove[capAt] == j && e.capSq[capAt] == caps[k]);
            ++capAt;
        }
        key.insert(key.end(), caps.begin(), caps.end());
        if (j) CHECK(prevKey < key);   // sorted, and no two moves share a key
        prevKey = key;
        if (j % 5 == 0 || (e.flags[j] & kFlagCheck) || e.royalsAfter[j]) {
            makeMove(pos, m, legal.capsOf(m), u);
            CHECK(bool(e.flags[j] & kFlagCheck) == (pos.royals[them] > 0 && canCaptureAllRoyalsSlow(pos, us)));
            CHECK(e.royalsAfter[j] == attackedRoyalsSlow(pos, us));
            unmakeMove(pos, u);
        }
        ++moves;
        if (e.flags[j] & kFlagCheck) ++checks;
        if (e.royalsAfter[j]) ++royalMoves;
    }
    CHECK(capAt == e.capSq.size() && e.capMove.size() == e.capSq.size());
    for (int s = 0; s < NSQ; ++s) {
        CHECK(e.planes[kThreatMover][s] == std::min<uint32_t>(255, threat[size_t(s)]));
        CHECK(e.planes[kReachMover][s] == std::min<uint32_t>(255, reach[size_t(s)]));
    }
    // the opponent's planes are the mover's planes of the position with the other side to move, turned
    Position flipped = pos;
    flipped.stm = them;
    flipped.hash = flipped.computeHash();
    Encoded f;
    enc.encode(flipped, Context{}, f);
    for (int s = 0; s < NSQ; ++s) {
        const int r = NSQ - 1 - s;
        CHECK(e.planes[kThreatOpp][s] == f.planes[kThreatMover][r] && e.planes[kReachOpp][s] == f.planes[kReachMover][r]);
        CHECK(e.planes[kCheapOpp][s] == f.planes[kCheapMover][r] && e.planes[kDefOpp][s] == f.planes[kDefMover][r]);
        CHECK(e.planes[kDefValueOpp][s] == f.planes[kDefValueMover][r]);
    }
    // global features
    const float* g = e.global;
    CHECK(g[kGRoyalsMover + std::min(pos.royals[us], 3) - 1] == 1 && g[kGRoyalsOpp + std::min(pos.royals[them], 3) - 1] == 1);
    CHECK(g[kGAttackedMover + std::min(attackedRoyalsSlow(pos, us), 2)] == 1);
    CHECK(g[kGAttackedOpp + std::min(attackedRoyalsSlow(pos, them), 2)] == 1);
    CHECK(g[kGInCheck] == (canCaptureAllRoyalsSlow(pos, them) ? 1.0f : 0.0f));
    CHECK(g[kGOccurrence + ctx.occurrences - 1] == 1);
    float ones = 0;
    for (int k = 0; k < kGInCheck; ++k) ones += g[k];
    CHECK(ones == 4 && g[kGOccurrence] + g[kGOccurrence + 1] + g[kGOccurrence + 2] == 1);
    CHECK(g[kGPiecesMover] == float(pos.pieces[us]) / 402 && g[kGMovesOpp] == f.global[kGMovesMover]);
    CHECK(g[kGHangingMover] == f.global[kGHangingOpp] && g[kGHangingOpp] == f.global[kGHangingMover]);
    for (int k = 0; k < kGlobals; ++k) CHECK(g[k] >= 0 && g[k] <= 1.01f);
}

static void testEncoder(const PieceValues& v) {
    Encoder enc(v);
    long positions = 0, moves = 0, checks = 0, royalMoves = 0;
    Rng rng(5001);
    // random placements with any notation, small and large
    for (int i = 0; i < 120; ++i) {
        Position pos;
        const int area = i % 5 == 0 ? N : 8 + int(rng.below(10));
        auto freeSquare = [&]() {
            while (true) {
                const Sq s = makeSq(int(rng.below(uint64_t(area))), int(rng.below(uint64_t(area))));
                if (!pos.board[s]) return s;
            }
        };
        pos.put(freeSquare(), pieceFromToken("KI"));
        pos.put(freeSquare(), pieceFromToken("ki"));
        if (rng.below(2)) pos.put(freeSquare(), pieceFromToken("CP"));
        if (rng.below(2)) pos.put(freeSquare(), pieceFromToken("cp"));
        const int count = std::min(5 + int(rng.below(i % 5 == 0 ? 250 : 40)), area * area / 2);
        for (int k = 0; k < count; ++k) {
            const Piece p = makePiece(Side(rng.below(2)), int(rng.below(NNOT)));
            const Sq s = freeSquare();
            if (!mustPromote(p, s)) pos.put(s, p);
        }
        pos.stm = Side(rng.below(2));
        pos.hash = pos.computeHash();
        Context ctx;
        ctx.occurrences = 1 + int(rng.below(3));
        ctx.sinceIrreversible = int(rng.below(200));
        ctx.ply = int(rng.below(3000));
        if (rng.below(2)) {
            ctx.lastKnown = true;
            ctx.lastFrom = Sq(rng.below(NSQ));
            ctx.lastTo = Sq(rng.below(NSQ));
            ctx.lastCaptured = {Sq(rng.below(NSQ)), Sq(rng.below(NSQ))};
        }
        checkEncoding(v, enc, pos, ctx, moves, checks, royalMoves);
        ++positions;
    }
    // positions of a game of the baseline player against itself
    auto a = makePlayer("baseline", &v), b = makePlayer("baseline", &v);
    Position start;
    loadSfen(kStartSfen, start);
    Game game(start);
    MoveList legal;
    for (int ply = 0; ply < 600; ++ply) {
        generateLegal(game.pos, legal);
        if (game.status(legal.size() ? 1 : 0).over) break;
        if (ply % 40 == 0) {
            Context ctx;
            ctx.ply = ply;
            Position pos = game.pos;
            checkEncoding(v, enc, pos, ctx, moves, checks, royalMoves);
            ++positions;
        }
        const int i = (ply % 2 ? *b : *a).choose(game, legal, rng);
        game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
    }
    CHECK(positions >= 135 && moves > 30000 && checks > 100 && royalMoves > 1000);
    std::printf("encoder: %ld positions, %ld moves, %ld that give check, %ld that leave a royal capturable\n", positions, moves, checks,
                royalMoves);
}

int main() {
    initTables();
    PieceValues v;
    const std::string err = v.load("az/data/piece_values.tsv");
    if (!err.empty()) {
        std::printf("%s (run the tests from the repository root)\n", err.c_str());
        return 2;
    }
    testValues(v);
    testBaseline(v);
    testMatchGame(v);
    testDescriptors();
    testEncoder(v);
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
