// Unit tests of the engine core. No framework: CHECK counts failures, main returns non-zero if any.
// The comparison with golden/ is done by `taikyoku-engine verify` (see CMakeLists.txt).
#include "movegen_impl.h"
#include "tablebase.h"
#include "tools.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <set>
#include <sstream>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

using namespace tk;

namespace tk {
int forcedJsonRows();
void forcedJsonRow(int i, const char*& code, const char*& sente, const char*& gote);
}  // namespace tk

static int g_checks = 0, g_failures = 0;
#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            if (++g_failures <= 30) std::printf("FAILED %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                            \
    } while (0)
#define CHECK_EQ(a, b)                                                               \
    do {                                                                             \
        ++g_checks;                                                                  \
        const auto va = (a);                                                         \
        const auto vb = (b);                                                         \
        if (!(va == vb)) {                                                           \
            if (++g_failures <= 30) {                                                \
                std::ostringstream os;                                               \
                os << va << " != " << vb;                                            \
                std::printf("FAILED %s:%d: %s == %s (%s)\n", __FILE__, __LINE__, #a, #b, os.str().c_str()); \
            }                                                                        \
        }                                                                            \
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

static bool samePosition(const Position& a, const Position& b) {
    return std::memcmp(a.board, b.board, sizeof(a.board)) == 0 && std::memcmp(a.occ, b.occ, sizeof(a.occ)) == 0 &&
           std::memcmp(a.multiOcc, b.multiOcc, sizeof(a.multiOcc)) == 0 &&
           std::memcmp(a.royalOcc, b.royalOcc, sizeof(a.royalOcc)) == 0 && a.royals[0] == b.royals[0] &&
           a.royals[1] == b.royals[1] && a.pieces[0] == b.pieces[0] && a.pieces[1] == b.pieces[1] && a.stm == b.stm &&
           a.hash == b.hash;
}

// A random placement: a King each, sometimes a Crown prince, and `count` pieces of any notation.
static Position randomPosition(Rng& rng, int count, int area) {
    Position pos;
    auto freeSquare = [&]() {
        while (true) {
            const Sq s = makeSq(int(rng.below(uint64_t(area))), int(rng.below(uint64_t(area))));
            if (!pos.board[s]) return s;
        }
    };
    pos.put(freeSquare(), pieceFromToken("KI"));
    pos.put(freeSquare(), pieceFromToken("ki"));
    if (rng.below(3) == 0) pos.put(freeSquare(), pieceFromToken("CP"));
    if (rng.below(3) == 0) pos.put(freeSquare(), pieceFromToken("cp"));
    for (int i = 0; i < count; ++i) {
        const Piece p = makePiece(Side(rng.below(2)), int(rng.below(NNOT)));
        const Sq s = freeSquare();
        if (!mustPromote(p, s)) pos.put(s, p);
    }
    pos.stm = Side(rng.below(2));
    pos.hash = pos.computeHash();
    return pos;
}

// ---------------------------------------------------------------- tables

static void testTables() {
    CHECK_EQ(notationCount(), NNOT);
    int unpromoted = 0, promoted = 0, royal = 0, cannot = 0;
    for (int n = 0; n < NNOT; ++n) {
        const PieceInfo& s = g_info[makePiece(SENTE, n)];
        const PieceInfo& g = g_info[makePiece(GOTE, n)];
        (s.promoted ? promoted : unpromoted)++;
        if (s.royal) ++royal;
        if (!s.promoted && !s.canPromote) ++cannot;
        CHECK(s.side == SENTE && g.side == GOTE);
        CHECK_EQ(pieceFromToken(s.token), makePiece(SENTE, n));
        CHECK_EQ(pieceFromToken(g.token), makePiece(GOTE, n));
        if (s.canPromote) CHECK(g_info[s.promotedId].promoted && !g_info[s.promotedId].canPromote);
        CHECK(!(s.promoted && s.canPromote));
    }
    CHECK_EQ(unpromoted, 209);
    CHECK_EQ(promoted, 195);
    CHECK_EQ(royal, 4);     // KI, CP, +CP, +DE
    CHECK_EQ(cannot, 14);   // spec 4
    CHECK(pieceFromToken("XX") == 0 && pieceFromToken("+KI") == 0 && pieceFromToken("Ki") == 0 && pieceFromToken("K") == 0);
    CHECK(g_info[pieceFromToken("+DE")].royal && g_info[pieceFromToken("+CP")].royal);
    CHECK_EQ(int(g_info[pieceFromToken("GG")].tier), 3);
    CHECK_EQ(int(g_info[pieceFromToken("+VG")].tier), 3);
    CHECK_EQ(int(g_info[pieceFromToken("+BG")].tier), 0);
}

// Forced promotion is computed from the rule (spec 4). It must equal the table of the JSON.
static void testForcedPromotion() {
    std::set<std::pair<Piece, Sq>> fromJson;
    for (int i = 0; i < forcedJsonRows(); ++i) {
        const char *code, *lists[2];
        forcedJsonRow(i, code, lists[0], lists[1]);
        for (int side = 0; side < 2; ++side) {
            std::string tok = code;
            if (side == GOTE) for (char& c : tok) c = char(c - 'A' + 'a');
            const Piece p = pieceFromToken(tok);
            CHECK(p != 0);
            std::istringstream in(lists[side]);
            std::string name;
            while (in >> name) {
                Sq s;
                CHECK(parseSquare(name, s));
                fromJson.insert({p, s});
            }
        }
    }
    CHECK_EQ(fromJson.size(), size_t(2 * 362));
    long byRule = 0;
    for (int p = 1; p < NPIECE; ++p) {
        for (int s = 0; s < NSQ; ++s) {
            const bool forced = mustPromote(Piece(p), Sq(s));
            if (forced) ++byRule;
            CHECK_EQ(forced, fromJson.count({Piece(p), Sq(s)}) == 1);
            // wherever promotion is forced it is possible: the piece can promote and the square is in its zone
            if (forced) CHECK(g_info[p].canPromote && g_zone[g_info[p].side][s]);
            // the rule itself, through the move generator: no move when alone on the board
            if (forced || (s % 97 == 0)) {
                Position pos;
                pos.put(Sq(s), Piece(p));
                pos.stm = Side(g_info[p].side);
                CHECK_EQ(hasAnyMove(pos), !forced || g_info[p].promoted);
            }
        }
    }
    CHECK_EQ(byRule, 2L * 362);
    Sq a1, a36, jj36, jj1;
    parseSquare("1a", a1);
    parseSquare("36a", a36);
    parseSquare("36jj", jj36);
    parseSquare("1jj", jj1);
    CHECK(mustPromote(pieceFromToken("RH"), a1) && mustPromote(pieceFromToken("LC"), a36));
    CHECK(mustPromote(pieceFromToken("rh"), jj36) && mustPromote(pieceFromToken("lc"), jj1));
    CHECK(!mustPromote(pieceFromToken("RH"), a36) && !mustPromote(pieceFromToken("+RH"), a1));
}

// ---------------------------------------------------------------- positions and SFEN

static void testStartAndSfen() {
    Position pos;
    int number = 0;
    CHECK(loadSfen(kStartSfen, pos, &number).empty());
    CHECK_EQ(number, 1);
    CHECK_EQ(pos.pieces[SENTE], 402);
    CHECK_EQ(pos.pieces[GOTE], 402);
    CHECK_EQ(pos.royals[SENTE], 2);
    CHECK_EQ(pos.royals[GOTE], 2);
    CHECK_EQ(toSfen(pos, 1), std::string(kStartSfen));
    CHECK_EQ(pos.hash, pos.computeHash());
    // Gote's setup is Sente's rotated by 180 degrees
    for (int s = 0; s < NSQ; ++s) {
        const Piece a = pos.board[s], b = pos.board[NSQ - 1 - s];
        CHECK((a == 0) == (b == 0));
        if (a && b) CHECK(notationOf(a) == notationOf(b) && sideOf(a) != sideOf(b));
    }
    MoveList legal;
    generateLegal(pos, legal);
    CHECK_EQ(legal.size(), size_t(282));
    pos.stm = GOTE;
    generateLegal(pos, legal);
    CHECK_EQ(legal.size(), size_t(282));
    CHECK(!inCheck(pos, SENTE) && !inCheck(pos, GOTE));

    Sq s;
    CHECK(parseSquare("19jj", s) && squareName(s) == "19jj" && sqX(s) == 17 && sqY(s) == 35);
    CHECK(parseSquare("36a", s) && s == 0);
    CHECK(!parseSquare("0a", s) && !parseSquare("37a", s) && !parseSquare("1kk", s) && !parseSquare("1", s) &&
          !parseSquare("a", s) && !parseSquare("01a", s));

    // decision G8: a position in which a side has no royal is refused, unless it is given as a final position
    const Position noGoteRoyal = build(GOTE, {{"19jj", "KI"}, {"5c", "LA"}});
    const std::string text = toSfen(noGoteRoyal, 2);
    Position back;
    CHECK(!loadSfen(text, back).empty());
    CHECK(loadSfen(text, back, nullptr, true).empty());
    CHECK(samePosition(back, noGoteRoyal));
    generateLegal(back, legal);
    CHECK_EQ(legal.size(), size_t(0));   // decision G7: the game is over, no legal moves
    CHECK_EQ(perft(back, 1), uint64_t(0));
    CHECK_EQ(perft(back, 0), uint64_t(1));
    CHECK(Game(back).status().over && Game(back).status().winner == SENTE);
}

// ---------------------------------------------------------------- make / unmake, hash, move lists

static void checkMoveLists(Position& pos, bool every) {
    MoveList legal, raw;
    std::vector<Alias> aliases;
    generateLegal(pos, legal, &aliases);
    const Position before = pos;
    Undo u;
    std::set<uint64_t> results;
    std::set<std::string> names;
    std::vector<uint64_t> hashOf(legal.size());
    for (size_t i = 0; i < legal.size(); ++i) {
        const Move& m = legal[i];
        if (!every && i % 7 != 0) {
            names.insert(moveString(m));
            continue;
        }
        makeMove(pos, m, legal.capsOf(m), u);
        CHECK_EQ(pos.hash, pos.computeHash());
        hashOf[i] = pos.hash;
        CHECK(results.insert(pos.hash).second);          // no two legal moves lead to the same position
        CHECK(pos.royals[before.stm] >= (before.royals[before.stm] ? 1 : 0));   // the mover keeps a royal
        unmakeMove(pos, u);
        CHECK(samePosition(pos, before));
        CHECK(names.insert(moveString(m)).second);
        CHECK_EQ(findMove(legal, aliases, moveString(m)), int(i));   // the canonical string reads back
    }
    if (every) {
        // every valid string leads to the position of the move it is mapped to, and that move is canonical
        MoveList one;
        for (const Alias& a : aliases) {
            const Move& c = legal[a.canonical];
            CHECK(c.nLand < a.move.nLand || (c.nLand == a.move.nLand && moveString(c) < moveString(a.move)));
            one.clear();
            generatePieceMoves(pos, a.move.from, one);
            bool found = false;
            for (const Move& r : one.moves) {
                if (moveString(r) != moveString(a.move)) continue;
                found = true;
                makeMove(pos, r, one.capsOf(r), u);
                CHECK_EQ(pos.hash, hashOf[a.canonical]);
                unmakeMove(pos, u);
            }
            CHECK(found);
        }
        // the union of all pieces' valid moves gives exactly the positions of the legal moves
        std::set<uint64_t> rawResults;
        size_t rawCount = 0;
        for (int s = 0; s < NSQ; ++s) {
            if (!pos.board[s] || sideOf(pos.board[s]) != pos.stm) continue;
            one.clear();
            generatePieceMoves(pos, Sq(s), one);
            rawCount += one.size();
            for (const Move& r : one.moves) {
                makeMove(pos, r, one.capsOf(r), u);
                rawResults.insert(pos.hash);
                unmakeMove(pos, u);
            }
        }
        CHECK(rawResults == results);
        CHECK_EQ(rawCount, legal.size() + aliases.size());
        CHECK_EQ(hasAnyMove(pos), rawCount > 0);
    }
    for (int side = 0; side < 2; ++side)
        CHECK_EQ(canCaptureAllRoyals(pos, Side(side)), canCaptureAllRoyalsSlow(pos, Side(side)));
    CHECK(samePosition(pos, before));
}

static void testRandomGames() {
    long positions = 0;
    size_t longestKept = 0;
    for (int g = 0; g < 6; ++g) {
        Position start;
        loadSfen(kStartSfen, start);
        Game game(start);
        Rng rng(1000 + uint64_t(g));
        PlayerOptions opt;
        opt.mate = false;
        opt.captureBias = g % 2 ? 0.4 : 0.0;
        MoveList legal;
        size_t sinceIrreversible = 0;
        for (int ply = 0; ply < 1500; ++ply) {
            generateLegal(game.pos, legal);
            if (game.status(legal.size() ? 1 : 0).over) break;
            if (ply % 50 == 0) {
                checkMoveLists(game.pos, ply % 250 == 0);
                ++positions;
            }
            const int i = chooseMove(game, legal, rng, opt);
            sinceIrreversible = (legal[i].ncap || legal[i].promote) ? 0 : sinceIrreversible + 1;
            game.play(legal[i], legal.capsOf(legal[i]));
            CHECK_EQ(game.pos.hash, game.pos.computeHash());
            CHECK_EQ(game.lastGaveCheck(), canCaptureAllRoyalsSlow(game.pos, other(game.pos.stm)));
            // only the positions since the last capture or promotion are kept
            CHECK_EQ(game.keptPositions(), sinceIrreversible);
            longestKept = std::max(longestKept, sinceIrreversible);
        }
    }
    CHECK(positions > 60);
    std::printf("random games: at most %zu positions kept for the repetition test\n", longestKept);
}

static void testRandomPlacements() {
    Rng rng(7);
    long checked = 0, inCheckCount = 0, withAliases = 0;
    for (int i = 0; i < 400; ++i) {
        const int area = i % 4 == 0 ? N : 8 + int(rng.below(10));
        Position pos = randomPosition(rng, 5 + int(rng.below(i % 4 == 0 ? 300 : 40)), area);
        checkMoveLists(pos, true);
        ++checked;
        if (inCheck(pos, SENTE) || inCheck(pos, GOTE)) ++inCheckCount;
        MoveList legal;
        std::vector<Alias> aliases;
        generateLegal(pos, legal, &aliases);
        if (!aliases.empty()) ++withAliases;
    }
    CHECK(checked == 400 && inCheckCount > 20 && withAliases > 20);   // the test is not vacuous
}

// The check test looks at one attacker and one royal directly (attacksRoyal). It must say exactly
// what the move generator says: some move of that piece captures the piece on the royal's square.
static void testAttacksRoyal() {
    Rng rng(2026);
    long pairs = 0, attacks = 0, byKind[5] = {};
    for (int i = 0; i < 3000; ++i) {
        const int area = i % 3 == 0 ? N : 6 + int(rng.below(20));
        const int most = std::min(i % 3 == 0 ? 400 : 60, area * area - 8);   // leave room for the royals
        Position pos = randomPosition(rng, 3 + int(rng.below(uint64_t(most))), area);
        for (int victim = 0; victim < 2; ++victim) {
            for (int k = 0; k < NSQ; ++k) {
                if (!pos.board[k] || sideOf(pos.board[k]) != victim || !g_info[pos.board[k]].royal) continue;
                for (int s = 0; s < NSQ; ++s) {
                    const Piece p = pos.board[s];
                    if (!p || sideOf(p) == victim) continue;
                    const Sq target = Sq(k);
                    AttackSink sink{&target, 1};
                    const bool slow = genPiece(pos, Sq(s), sink);
                    const bool fast = attacksRoyal(pos, Sq(s), target);
                    CHECK_EQ(fast, slow);
                    if (slow) CHECK(mayReach(p, Sq(s), target));   // the pre-filter never loses an attacker
                    ++pairs;
                    if (slow) {
                        ++attacks;
                        const PieceInfo& pi = g_info[p];
                        if (pi.nHook) ++byKind[0];
                        if (pi.nJump3) ++byKind[1];
                        if (pi.nRange) ++byKind[2];
                        if (pi.dove) ++byKind[3];
                        if (pi.eagle || pi.lion) ++byKind[4];
                    }
                }
            }
        }
    }
    std::printf("attacksRoyal: %ld attacker/royal pairs, %ld attacks (hook %ld, ~3 %ld, range %ld, dove %ld, lion/eagle %ld)\n",
                pairs, attacks, byKind[0], byKind[1], byKind[2], byKind[3], byKind[4]);
    CHECK(attacks > 5000);
    for (long c : byKind) CHECK(c > 20);
}

// ---------------------------------------------------------------- game end

static Status playOut(const Position& start, const std::vector<const char*>& moves, bool* allLegal = nullptr,
                      Game::HashFn hashFn = nullptr) {
    Game game(start, hashFn);
    MoveList legal;
    std::vector<Alias> aliases;
    if (allLegal) *allLegal = true;
    for (const char* text : moves) {
        generateLegal(game.pos, legal, &aliases);
        const int i = game.status().over ? -1 : findMove(legal, aliases, text);
        if (i < 0) {
            if (allLegal) *allLegal = false;
            break;
        }
        game.play(legal[i], legal.capsOf(legal[i]));
    }
    return game.status();
}

static std::vector<const char*> times(std::vector<const char*> cycle, int n) {
    std::vector<const char*> out;
    for (int i = 0; i < n; ++i) out.insert(out.end(), cycle.begin(), cycle.end());
    return out;
}

static void testGameEnd() {
    bool ok;
    Position start;
    loadSfen(kStartSfen, start);
    // fourfold repetition without check
    Status st = playOut(start, times({"11y11x", "11l11m", "11x11y", "11m11l"}, 3), &ok);
    CHECK(ok && st.over && st.winner == -1 && st.reason == EndReason::RepetitionDraw);
    st = playOut(start, times({"11y11x", "11l11m", "11x11y", "11m11l"}, 2), &ok);
    CHECK(ok && !st.over);
    // Sente's Lion checks with every move (by passing): Sente loses
    const Position lions = build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"18c", "LI"}, {"5t", "li"}});
    st = playOut(lions, times({"18c17c18c", "5t5s5t"}, 3), &ok);
    CHECK(ok && st.over && st.winner == GOTE && st.reason == EndReason::PerpetualCheck);
    // the same repetition with other valid strings for the pass
    st = playOut(lions, {"18c19d18c", "5t6u5t", "18c17b18c", "5t4s5t", "18c18d18c", "5t5u5t"}, &ok);
    CHECK(ok && st.over && st.winner == GOTE && st.reason == EndReason::PerpetualCheck);
    // check with only some moves: draw
    st = playOut(lions, times({"18c18d", "5t5s5t", "18d18c", "5t5s5t"}, 3), &ok);
    CHECK(ok && st.over && st.winner == -1 && st.reason == EndReason::RepetitionDraw);
    // Gote checks with every move: Gote loses
    const Position lions2 = build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"30t", "LI"}, {"19hh", "li"}});
    st = playOut(lions2, times({"30t30s30t", "19hh18hh19hh"}, 3), &ok);
    CHECK(ok && st.over && st.winner == SENTE && st.reason == EndReason::PerpetualCheck);
    // both check with every move: draw
    const Position mutual = build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"18c", "LI"}, {"19hh", "li"}});
    st = playOut(mutual, times({"18c17c18c", "19hh18hh19hh"}, 3), &ok);
    CHECK(ok && st.over && st.winner == -1 && st.reason == EndReason::MutualPerpetualDraw);
    CHECK_EQ(st.text(), std::string("draw repetition"));
    // capture of the only royal; no move after the end
    const Position lance = build(SENTE, {{"19jj", "KI"}, {"5m", "LA"}, {"5c", "ki"}});
    st = playOut(lance, {"5m5c"}, &ok);
    CHECK(ok && st.over && st.winner == SENTE && st.reason == EndReason::RoyalsCaptured);
    st = playOut(lance, {"5m5c", "19jj19ii"}, &ok);
    CHECK(!ok && st.over);
    // one of two royals captured: the game goes on
    const Position two = build(SENTE, {{"19jj", "KI"}, {"18c", "LI"}, {"17b", "ki"}, {"16a", "cp"}});
    st = playOut(two, {"18c17b"}, &ok);
    CHECK(ok && !st.over);
    st = playOut(two, {"18c17b16a"}, &ok);
    CHECK(ok && st.over && st.winner == SENTE && st.reason == EndReason::RoyalsCaptured);
    // a move cut short by the end of the game: with one royal left, the Lion's second step is not played
    const Position one = build(SENTE, {{"19jj", "KI"}, {"18c", "LI"}, {"17b", "ki"}});
    st = playOut(one, {"18c17b18c"}, &ok);
    CHECK(!ok);
    // no legal move
    const Position stuck = build(SENTE, {{"1a", "KI"}, {"2a", "+LA"}, {"1b", "PA"}, {"2b", "PA"}, {"18jj", "ki"}});
    st = Game(stuck).status();
    CHECK(st.over && st.winner == GOTE && st.reason == EndReason::NoLegalMove);
    CHECK(!hasAnyMove(stuck));
}

// ---------------------------------------------------------------- exact repetition

// Hashes that collide on purpose. With any of them the game must go exactly as with the real hash.
static uint64_t hashConstant(const Position&) { return 42; }
static uint64_t hashSideOnly(const Position& p) { return uint64_t(p.stm); }
static uint64_t hashThreeValues(const Position& p) { return p.hash % 3; }

// Plays a move given as text on a game; returns false if it is not legal.
static bool playText(Game& game, const char* text) {
    MoveList legal;
    std::vector<Alias> aliases;
    generateLegal(game.pos, legal, &aliases);
    const int i = game.status().over ? -1 : findMove(legal, aliases, text);
    if (i < 0) return false;
    game.play(legal[i], legal.capsOf(legal[i]));
    return true;
}

static int occurrencesAfterText(Game& game, const char* text) {
    MoveList legal;
    std::vector<Alias> aliases;
    generateLegal(game.pos, legal, &aliases);
    const int i = findMove(legal, aliases, text);
    return i < 0 ? -1 : game.occurrencesAfter(legal[i], legal.capsOf(legal[i]));
}

static void testExactRepetition() {
    const Game::HashFn hooks[] = {nullptr, hashConstant, hashSideOnly, hashThreeValues};
    bool ok;

    // 1. Different positions with the same hash are not a repetition. A King walks along a rank and
    //    another walks back and forth between new squares: no position occurs twice.
    for (Game::HashFn hook : hooks) {
        Game game(build(SENTE, {{"30jj", "KI"}, {"5a", "ki"}}), hook);
        const char* sente[] = {"30jj29jj", "29jj28jj", "28jj27jj", "27jj26jj", "26jj25jj", "25jj24jj"};
        const char* gote[] = {"5a6a", "6a7a", "7a8a", "8a9a", "9a10a", "10a11a"};
        for (int k = 0; k < 6; ++k) {
            CHECK(playText(game, sente[k]));
            CHECK(!game.status().over);
            CHECK(playText(game, gote[k]));
            CHECK(!game.status().over);
        }
        CHECK_EQ(game.keptPositions(), size_t(12));
        // The colliding hashes did produce candidates, and every one was refused by the comparison.
        if (hook == hashConstant) CHECK(game.comparisons() >= 12 * 11 / 2);
        if (hook == nullptr) CHECK_EQ(game.comparisons(), uint64_t(0));
    }

    // 2. The end-of-game cases of testGameEnd give the same result with every hash.
    const Position lions = build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"18c", "LI"}, {"5t", "li"}});
    const Position mutual = build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"18c", "LI"}, {"19hh", "li"}});
    Position start;
    loadSfen(kStartSfen, start);
    for (Game::HashFn hook : hooks) {
        Status st = playOut(start, times({"11y11x", "11l11m", "11x11y", "11m11l"}, 3), &ok, hook);
        CHECK(ok && st.over && st.reason == EndReason::RepetitionDraw);
        st = playOut(start, times({"11y11x", "11l11m", "11x11y", "11m11l"}, 2), &ok, hook);
        CHECK(ok && !st.over);
        st = playOut(lions, times({"18c17c18c", "5t5s5t"}, 3), &ok, hook);
        CHECK(ok && st.over && st.winner == GOTE && st.reason == EndReason::PerpetualCheck);
        st = playOut(lions, times({"18c18d", "5t5s5t", "18d18c", "5t5s5t"}, 3), &ok, hook);
        CHECK(ok && st.over && st.winner == -1 && st.reason == EndReason::RepetitionDraw);
        st = playOut(mutual, times({"18c17c18c", "19hh18hh19hh"}, 3), &ok, hook);
        CHECK(ok && st.over && st.winner == -1 && st.reason == EndReason::MutualPerpetualDraw);
    }

    // 3. A capture and a promotion empty the history, and nothing before them is looked at again.
    //    P = the starting position. Both Lions pass twice: P has occurred three times. Then the Lance
    //    captures a Pawn. The position Q after Gote's next pass needs its own four occurrences.
    for (Game::HashFn hook : hooks) {
        Game game(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"30t", "LI"}, {"5t", "li"},
                                {"10x", "LA"}, {"10m", "pa"}, {"25l", "PA"}}), hook);
        for (int k = 0; k < 2; ++k) {
            CHECK(playText(game, "30t30s30t"));
            CHECK(playText(game, "5t5s5t"));
        }
        CHECK(!game.status().over);
        CHECK_EQ(game.keptPositions(), size_t(4));
        CHECK_EQ(occurrencesAfterText(game, "30t30s30t"), 2);   // the position after the pass occurred twice
        CHECK_EQ(occurrencesAfterText(game, "10x10m"), 0);      // a capture: a new position by necessity
        CHECK(playText(game, "10x10m"));
        CHECK_EQ(game.keptPositions(), size_t(0));
        const uint64_t before = game.comparisons();
        CHECK(!game.status().over);
        CHECK_EQ(game.comparisons(), before);                   // nothing left to compare with
        // Q' = the position after the capture (Gote to move), first occurrence. Q = after Gote's pass.
        CHECK(playText(game, "5t5s5t"));                        // Q for the first time
        CHECK(playText(game, "30t30s30t"));                     // Q' for the second time
        CHECK(playText(game, "5t5s5t"));                        // Q for the second time
        CHECK_EQ(occurrencesAfterText(game, "30t30s30t"), 2);
        CHECK(playText(game, "30t30s30t"));                     // Q' for the third time
        CHECK_EQ(occurrencesAfterText(game, "5t5s5t"), 2);
        CHECK(playText(game, "5t5s5t"));                        // Q for the third time
        CHECK(!game.status().over);
        CHECK_EQ(occurrencesAfterText(game, "30t30s30t"), 3);   // this pass would be the fourth occurrence of Q'
        // A promotion instead: the history is emptied again, and the count starts again.
        CHECK_EQ(occurrencesAfterText(game, "25l25k+"), 0);
        CHECK_EQ(game.keptPositions(), size_t(5));
        CHECK(playText(game, "25l25k+"));                       // R', Gote to move: first occurrence
        CHECK_EQ(game.keptPositions(), size_t(0));
        for (int k = 0; k < 3; ++k) {
            CHECK(!game.status().over);
            CHECK(playText(game, "5t5s5t"));
            CHECK(!game.status().over);
            CHECK(playText(game, "30t30s30t"));                 // R' again
        }
        const Status st = game.status();
        CHECK(st.over && st.winner == -1 && st.reason == EndReason::RepetitionDraw);
        CHECK_EQ(game.plies(), size_t(4 + 1 + 5 + 1 + 6));
    }

    // 4. Games with many repetitions: moves drawn from the first few legal moves, so that pieces
    //    shuttle. Four games in step, one per hash; they must agree at every ply.
    Rng rng(31);
    long repetitions = 0, endedByRepetition = 0, total = 0;
    for (int g = 0; g < 40; ++g) {
        const Position p0 = g % 2 ? lions
                                  : build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"30t", "LI"}, {"5t", "li"},
                                                  {"10x", "LA"}, {"10m", "pa"}, {"25l", "PA"}, {"12c", "go"}});
        Game real(p0), g1(p0, hashConstant), g2(p0, hashSideOnly), g3(p0, hashThreeValues);
        Game* others[] = {&g1, &g2, &g3};
        MoveList legal;
        size_t sinceIrreversible = 0;
        for (int ply = 0; ply < 400; ++ply) {
            generateLegal(real.pos, legal);
            const Status st = real.status(legal.size() ? 1 : 0);
            for (Game* o : others) {
                const Status so = o->status(legal.size() ? 1 : 0);
                CHECK(so.over == st.over && so.winner == st.winner && so.reason == st.reason);
                CHECK_EQ(o->keptPositions(), real.keptPositions());
            }
            CHECK_EQ(real.keptPositions(), sinceIrreversible);
            if (st.over) {
                if (st.reason != EndReason::RoyalsCaptured && st.reason != EndReason::NoLegalMove) ++endedByRepetition;
                break;
            }
            const size_t pick = size_t(rng.below(std::min<uint64_t>(legal.size(), 2 + rng.below(2))));
            const Move m = legal[pick];
            const int occ = real.occurrencesAfter(m, legal.capsOf(m));
            for (Game* o : others) CHECK_EQ(o->occurrencesAfter(m, legal.capsOf(m)), occ);
            if (occ > 0) ++repetitions;
            sinceIrreversible = (m.ncap || m.promote) ? 0 : sinceIrreversible + 1;
            real.play(m, legal.capsOf(m));
            for (Game* o : others) o->play(m, legal.capsOf(m));
            ++total;
        }
        CHECK_EQ(real.comparisons() > 0, true);
    }
    std::printf("exact repetition: %ld plies in 40 games, %ld moves to a position seen before, %ld games ended by repetition\n",
                total, repetitions, endedByRepetition);
    CHECK(repetitions > 100 && endedByRepetition > 10);   // the comparison is not vacuous
}

// ---------------------------------------------------------------- mate search

static std::string win1(Position pos) {
    MoveList legal;
    generateLegal(pos, legal);
    const int i = findWinIn1(pos, legal);
    return i < 0 ? "-" : moveString(legal[i]);
}

static std::string win3(Position pos) {
    MoveList legal;
    generateLegal(pos, legal);
    const int fast = findWinIn3(pos, legal);
    const int slow = findWinIn3Slow(pos, legal);
    CHECK_EQ(fast, slow);
    return fast < 0 ? "-" : moveString(legal[fast]);
}

static void testMate() {
    // win in 1: capture of the only royal
    CHECK_EQ(win1(build(SENTE, {{"19jj", "KI"}, {"5m", "LA"}, {"5c", "ki"}})), std::string("5m5c"));
    // win in 1 by a Lion that captures both royals in one move
    CHECK_EQ(win1(build(SENTE, {{"19jj", "KI"}, {"3b", "LI"}, {"1a", "ki"}, {"2a", "cp"}})), std::string("3b2a1a"));
    // the Lion can take either royal but not both: no win in 1, and Gote is not in check
    {
        const Position p = build(SENTE, {{"19jj", "KI"}, {"3b", "LI"}, {"1a", "ki"}, {"5a", "cp"}});
        CHECK_EQ(win1(p), std::string("-"));
        CHECK(!inCheck(p, GOTE));
        CHECK_EQ(win3(p), std::string("-"));
    }
    // win in 1 by a Free eagle that captures two royals in a line (sequence 1-2-3 or 2-3)
    {
        const Position p = build(SENTE, {{"19jj", "KI"}, {"4a", "FE"}, {"1a", "ki"}, {"2a", "cp"}, {"3a", "pa"}});
        const std::string w = win1(p);
        CHECK(w == "4a3a2a1a" || w == "4a2a1a");
        CHECK(inCheck(p, GOTE));
    }
    // win in 3: three Rooks against a King in the corner. After 20e20a every King move can be answered
    // by capturing the King.
    const Placement rooks = {{"19jj", "KI"}, {"30b", "+GO"}, {"25c", "+GO"}, {"20e", "+GO"}, {"1a", "ki"}};
    CHECK_EQ(win1(build(SENTE, rooks)), std::string("-"));
    CHECK_EQ(win3(build(SENTE, rooks)), std::string("20e20a"));
    // the same, but Gote's Lance attacks Sente's only royal: the only defence against the mate is to
    // capture it, and that refutes every candidate
    {
        Placement p = rooks;
        p.push_back({"19t", "la"});
        CHECK_EQ(win3(build(SENTE, p)), std::string("-"));
    }
    // the same with two Sente royals side by side and a Gote Lion next to both: the Lion captures both
    {
        Placement p = rooks;
        p.push_back({"18jj", "CP"});
        p.push_back({"18ii", "li"});
        CHECK(inCheck(build(SENTE, p), SENTE));
        CHECK_EQ(win3(build(SENTE, p)), std::string("-"));
    }
    // with the Crown prince two squares away the Lion can capture only one royal: the win stands
    {
        Placement p = rooks;
        p.push_back({"16jj", "CP"});
        p.push_back({"18ii", "li"});
        CHECK(!inCheck(build(SENTE, p), SENTE));
        CHECK_EQ(win3(build(SENTE, p)), std::string("20e20a"));
    }
    // win in 3 because the opponent has no legal reply: Gote captures Sente's only mobile piece
    CHECK_EQ(win3(build(GOTE, {{"1a", "KI"}, {"2a", "+LA"}, {"1b", "PA"}, {"2b", "PA"}, {"30m", "PA"},
                               {"18jj", "ki"}, {"30f", "+go"}})),
             std::string("30f30m"));
    // win in 3 that needs a double capture: the Free eagle lines up with both boxed-in royals
    const Placement boxed = {{"19jj", "KI"}, {"4r", "FE"}, {"1a", "ki"}, {"2a", "cp"},
                             {"1b", "pa"}, {"2b", "pa"}, {"3a", "pa"}, {"3b", "pa"}};
    CHECK_EQ(win3(build(SENTE, boxed)), std::string("4r4a"));
    // with the Crown prince elsewhere the eagle threatens only one of two royals: no win
    CHECK_EQ(win3(build(SENTE, {{"19jj", "KI"}, {"4r", "FE"}, {"1a", "ki"}, {"8h", "cp"},
                                {"1b", "pa"}, {"2b", "pa"}, {"3a", "pa"}, {"3b", "pa"}})),
             std::string("-"));
    // a finished game has no win
    {
        Position p = build(GOTE, {{"19jj", "KI"}, {"5c", "LA"}});
        MoveList legal;
        generateLegal(p, legal);
        CHECK(findWinIn1(p, legal) < 0 && findWinIn3(p, legal) < 0);
    }
    // fast search against brute force on random placements crowded into a small area
    Rng rng(99);
    int wins1 = 0, wins3 = 0;
    for (int i = 0; i < 1500; ++i) {
        Position pos = randomPosition(rng, 4 + int(rng.below(14)), 6 + int(rng.below(6)));
        MoveList legal;
        generateLegal(pos, legal);
        const int w1 = findWinIn1(pos, legal);
        int slow1 = -1;
        for (size_t k = 0; k < legal.size() && slow1 < 0; ++k)
            if (royalsAmong(pos, other(pos.stm), legal.capsOf(legal[k]), legal[k].ncap) == pos.royals[other(pos.stm)])
                slow1 = int(k);
        CHECK_EQ(w1, slow1);
        if (w1 >= 0) {
            ++wins1;
            continue;
        }
        const int fast = findWinIn3(pos, legal);
        CHECK_EQ(fast, findWinIn3Slow(pos, legal));
        if (fast >= 0) ++wins3;
    }
    CHECK(wins1 > 100 && wins3 > 10);   // the comparison is not vacuous
    std::printf("mate search on 1500 random placements: %d with a win in 1, %d with a win in 3\n", wins1, wins3);
}

// ---------------------------------------------------------------- random player

static void testPlayer() {
    Rng a(42), b(42), c(43);
    bool same = true, differs = false;
    for (int i = 0; i < 1000; ++i) {
        const uint64_t x = a.next();
        same &= x == b.next();
        differs |= x != c.next();
    }
    CHECK(same && differs);
    Rng r(5);
    long counts[7] = {};
    for (int i = 0; i < 70000; ++i) ++counts[r.below(7)];
    for (long cnt : counts) CHECK(cnt > 9500 && cnt < 10500);

    for (int avoid = 0; avoid < 2; ++avoid) {
        PlayerOptions opt;
        opt.avoidLoss = avoid != 0;
        GameOptions gopt;
        gopt.limit = 400;
        const GameRecord g1 = playGame(2026, gopt, opt, true);
        const GameRecord g2 = playGame(2026, gopt, opt, true);
        const GameRecord g3 = playGame(2027, gopt, opt, true);
        CHECK(g1.moves == g2.moves && g1.finalSfen == g2.finalSfen && g1.plies == g2.plies);
        CHECK(g1.moves != g3.moves);
        CHECK(g1.plies == 400 ? g1.hitLimit : g1.status.over);
        // the record replays to the same final position
        std::vector<std::string> lines = {kStartSfen};
        lines.insert(lines.end(), g1.moves.begin(), g1.moves.end());
        const std::vector<std::string> block = gameBlock(lines);
        CHECK_EQ(block.back(), "final " + g1.finalSfen);
    }
    // a win in 1 is played when there is one, a win in 3 otherwise
    {
        Game game(build(SENTE, {{"19jj", "KI"}, {"5m", "LA"}, {"5c", "ki"}}));
        MoveList legal;
        generateLegal(game.pos, legal);
        Rng rng(1);
        Choice how;
        const int i = chooseMove(game, legal, rng, PlayerOptions(), &how);
        CHECK(how == Choice::WinIn1 && moveString(legal[i]) == "5m5c");
    }
    {
        Game game(build(SENTE, {{"19jj", "KI"}, {"30b", "+GO"}, {"25c", "+GO"}, {"20e", "+GO"}, {"1a", "ki"}}));
        MoveList legal;
        generateLegal(game.pos, legal);
        Rng rng(1);
        Choice how;
        const int i = chooseMove(game, legal, rng, PlayerOptions(), &how);
        CHECK(how == Choice::WinIn3 && moveString(legal[i]) == "20e20a");
    }
    // the optional flag: never step into a capture of the last royal when another move exists
    {
        // Sente's King on 19jj is attacked along file 19 by a Lance; most King moves stay safe, some do not
        Game game(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"19t", "la"}, {"17t", "la"}, {"5m", "GO"}}));
        MoveList legal;
        generateLegal(game.pos, legal);
        PlayerOptions opt;
        opt.avoidLoss = true;
        Rng rng(3);
        std::set<std::string> chosen;
        for (int k = 0; k < 300; ++k) {
            const int i = chooseMove(game, legal, rng, opt);
            Undo u;
            makeMove(game.pos, legal[i], legal.capsOf(legal[i]), u);
            CHECK(!canCaptureAllRoyals(game.pos, GOTE));
            unmakeMove(game.pos, u);
            chosen.insert(moveString(legal[i]));
        }
        CHECK(chosen.size() >= 3);                 // it still chooses among several moves
        CHECK(chosen.count("5m5l") == 0);          // a move that leaves the King on the attacked file
        CHECK(chosen.count("19jj17jj") == 0);      // a King move onto the other attacked file
    }
}

// The training option that ends a game with only royals left as a draw. Off by default.
static void testBareRoyalsAdjudication() {
    CHECK_EQ(GameOptions().limit, 10000);
    CHECK(!GameOptions().adjudicateBareRoyals);
    CHECK(bareRoyals(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}})));
    CHECK(bareRoyals(build(GOTE, {{"19jj", "KI"}, {"3c", "+DE"}, {"18a", "ki"}, {"9a", "cp"}, {"7m", "+cp"}})));
    CHECK(!bareRoyals(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"5m", "PA"}})));
    CHECK(!bareRoyals(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"5m", "pa"}})));
    CHECK(!bareRoyals(build(SENTE, {{"19jj", "KI"}, {"5m", "LA"}})));     // a finished game is not "bare royals"
    Position start;
    loadSfen(kStartSfen, start);
    CHECK(!bareRoyals(start));

    PlayerOptions avoid;
    avoid.avoidLoss = true;
    GameOptions off, on;
    off.limit = on.limit = 300;
    on.adjudicateBareRoyals = true;
    // Two Kings far apart: with the option the game is a draw before the first move; without it,
    // it is played to the limit (with the flag neither King moves into a capture).
    off.startSfen = on.startSfen = toSfen(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}}), 1);
    GameRecord g = playGame(1, on, avoid, true);
    CHECK(g.adjudicated && !g.hitLimit && g.plies == 0 && !g.status.over);
    CHECK_EQ(std::string(endReasonName(g)), std::string("bare_royals_adjudicated"));
    CHECK_EQ(std::string(winnerName(g)), std::string("draw"));
    g = playGame(1, off, avoid, true);
    CHECK(!g.adjudicated && g.hitLimit && g.plies == 300);
    CHECK_EQ(std::string(endReasonName(g)), std::string("move_limit"));
    // A King and a Pawn against a King: the game goes on while the Pawn is there. With the option
    // it is the same game move for move, and it stops where the first position with only royals
    // is reached, if the Pawn is captured.
    int adjudicated = 0, sameEnd = 0;
    for (uint64_t seed = 1; seed <= 40; ++seed) {
        off.startSfen = on.startSfen = toSfen(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"18c", "PA"}}), 1);
        const GameRecord a = playGame(seed, off, avoid, true);
        const GameRecord b = playGame(seed, on, avoid, true);
        CHECK(b.plies <= a.plies);
        CHECK(std::equal(b.moves.begin(), b.moves.end(), a.moves.begin()));
        if (b.adjudicated) {
            ++adjudicated;
            CHECK(b.piecesLeft[SENTE] == 1 && b.piecesLeft[GOTE] == 1 && b.plies > 0);
            // the move before it captured the Pawn: one ply earlier the position was not bare
            Position p;
            CHECK(loadSfen(b.finalSfen, p).empty() && bareRoyals(p));
        } else {
            ++sameEnd;
            CHECK(a.plies == b.plies && a.finalSfen == b.finalSfen && a.hitLimit == b.hitLimit &&
                  a.status.reason == b.status.reason && a.status.winner == b.status.winner);
        }
    }
    CHECK(adjudicated >= 5 && sameEnd >= 5);
    // The option looks at the pieces only: two Kings next to each other are adjudicated as well,
    // although the side to move could capture. Without the option the capture is played.
    on.startSfen = toSfen(build(SENTE, {{"19jj", "KI"}, {"18ii", "ki"}}), 1);
    g = playGame(3, on, PlayerOptions(), true);
    CHECK(g.adjudicated && g.plies == 0);
    on.adjudicateBareRoyals = false;
    g = playGame(3, on, PlayerOptions(), true);
    CHECK(!g.adjudicated && g.status.over && g.status.reason == EndReason::RoyalsCaptured && g.plies == 1);
}

// Decision R8: a game stopped by the move limit is recorded as "move_limit" with winner "none",
// and training gets a draw for it.
static void testTrainingValue() {
    PlayerOptions avoid;
    avoid.avoidLoss = true;
    GameOptions gopt;
    gopt.limit = 120;
    // Two Kings far apart, with the flag: nobody moves into a capture, the game reaches the limit.
    gopt.startSfen = toSfen(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}}), 1);
    GameRecord g = playGame(5, gopt, avoid, false);
    CHECK(g.hitLimit && !g.status.over && g.plies == 120);
    CHECK_EQ(std::string(endReasonName(g)), std::string("move_limit"));
    CHECK_EQ(std::string(winnerName(g)), std::string("none"));
    CHECK_EQ(trainingValue(g), 0);
    CHECK_EQ(trainingValue(g, SENTE), 0);
    CHECK_EQ(trainingValue(g, GOTE), 0);
    // The adjudication is a draw in the record and in training.
    gopt.adjudicateBareRoyals = true;
    g = playGame(5, gopt, avoid, false);
    CHECK(g.adjudicated);
    CHECK_EQ(std::string(winnerName(g)), std::string("draw"));
    CHECK_EQ(trainingValue(g), 0);
    gopt.adjudicateBareRoyals = false;
    // A decided game: the side to move captures the King next to its own.
    gopt.startSfen = toSfen(build(SENTE, {{"19jj", "KI"}, {"18ii", "ki"}}), 1);
    g = playGame(5, gopt, PlayerOptions(), false);
    CHECK(g.status.over && g.status.winner == SENTE && !g.hitLimit);
    CHECK_EQ(std::string(winnerName(g)), std::string("sente"));
    CHECK_EQ(trainingValue(g), 1);
    CHECK_EQ(trainingValue(g, SENTE), 1);
    CHECK_EQ(trainingValue(g, GOTE), -1);
    gopt.startSfen = toSfen(build(GOTE, {{"19jj", "KI"}, {"18ii", "ki"}}), 1);
    g = playGame(5, gopt, PlayerOptions(), false);
    CHECK(g.status.over && g.status.winner == GOTE);
    CHECK_EQ(trainingValue(g), -1);
    CHECK_EQ(trainingValue(g, GOTE), 1);
    // The other ends of the rules, on records made by hand.
    GameRecord r;
    r.status.over = true;
    r.status.reason = EndReason::RepetitionDraw;
    CHECK_EQ(trainingValue(r), 0);
    r.status.reason = EndReason::MutualPerpetualDraw;
    CHECK_EQ(trainingValue(r), 0);
    r.status.reason = EndReason::PerpetualCheck;
    r.status.winner = GOTE;
    CHECK_EQ(trainingValue(r), -1);
    r.status.reason = EndReason::NoLegalMove;
    r.status.winner = SENTE;
    CHECK_EQ(trainingValue(r), 1);
    // The limit comes after the rules: a game the rules end on the last ply keeps its result (R4).
    r.hitLimit = false;
    CHECK_EQ(std::string(winnerName(r)), std::string("sente"));
}

// The bare-royal table (tablebase.h): the classes of royals, the index, and the facts about the
// royals' moves that the classes rest on. The table itself is built and checked by the test
// `bare_royal_table` of CMakeLists.txt (taikyoku-engine tb generate / verify / playout).
static void testBareRoyalTableBasics() {
    using T = BareRoyalTable;
    CHECK_EQ(T::classOf(pieceFromToken("KI")), int(T::KingLike));
    CHECK_EQ(T::classOf(pieceFromToken("+CP")), int(T::KingLike));
    CHECK_EQ(T::classOf(pieceFromToken("ki")), int(T::KingLike));
    CHECK_EQ(T::classOf(pieceFromToken("+cp")), int(T::KingLike));
    CHECK_EQ(T::classOf(pieceFromToken("CP")), int(T::CrownPrince));
    CHECK_EQ(T::classOf(pieceFromToken("cp")), int(T::CrownPrince));
    CHECK_EQ(T::classOf(pieceFromToken("+DE")), int(T::PromotedElephant));
    CHECK_EQ(T::classOf(pieceFromToken("+de")), int(T::PromotedElephant));
    CHECK_EQ(T::classOf(pieceFromToken("DE")), -1);
    CHECK_EQ(T::classOf(pieceFromToken("PA")), -1);
    CHECK_EQ(T::classOf(0), -1);
    int royals = 0;
    for (int p = 1; p < NPIECE; ++p) {
        if (!g_info[p].royal) continue;
        ++royals;
        const int c = T::classOf(Piece(p));
        CHECK(c >= 0 && c < T::kClasses);
        CHECK_EQ(T::classOf(T::representative(c, Side(g_info[p].side))), c);
        CHECK_EQ(int(g_info[T::representative(c, Side(g_info[p].side))].side), int(g_info[p].side));
        // only the Crown prince promotes, and it becomes King-like
        CHECK_EQ(g_info[p].canPromote, c == T::CrownPrince);
        if (g_info[p].canPromote) CHECK_EQ(T::classOf(g_info[p].promotedId), int(T::KingLike));
    }
    CHECK_EQ(royals, 8);
    CHECK_EQ(T::kEntries, size_t(9) * 1296 * 1296 * 2);

    // The moves of a royal in a position of the table, as (destination, promotion, capture).
    auto movesOf = [](const Position& pos) {
        MoveList legal;
        generateLegal(pos, legal);
        std::set<std::tuple<int, int, int>> out;
        for (size_t i = 0; i < legal.size(); ++i) {
            CHECK(legal[i].nLand == 1 && legal[i].ncap <= 1);
            CHECK(out.insert({int(legal[i].to), int(legal[i].promote), int(legal[i].ncap)}).second);
        }
        return out;
    };
    Rng rng(77);
    const char* const tokens[2][4] = {{"KI", "+CP", "CP", "+DE"}, {"ki", "+cp", "cp", "+de"}};
    int promotions = 0, captures = 0;
    for (int n = 0; n < 4000; ++n) {
        // near each other in half of the cases, so that captures and blocked squares occur
        const Sq a = Sq(rng.below(NSQ));
        Sq b;
        do {
            b = n % 2 ? Sq(rng.below(NSQ))
                      : makeSq(std::clamp(sqX(a) + int(rng.below(7)) - 3, 0, N - 1), std::clamp(sqY(a) + int(rng.below(7)) - 3, 0, N - 1));
        } while (b == a);
        const Side stm = Side(rng.below(2));
        const Sq sq[2] = {stm == SENTE ? a : b, stm == SENTE ? b : a};   // a is the royal that moves
        for (int otherToken = 0; otherToken < 4; ++otherToken) {
            auto position = [&](int moverToken) {
                Position pos;
                pos.put(sq[stm], pieceFromToken(tokens[stm][moverToken]));
                pos.put(sq[1 - stm], pieceFromToken(tokens[1 - stm][otherToken]));
                pos.stm = stm;
                pos.hash = pos.computeHash();
                return pos;
            };
            // KI and +CP have the same moves: one class
            const auto king = movesOf(position(0));
            CHECK(king == movesOf(position(1)));
            // CP and +DE have the same moves, except that CP may also promote on a move that
            // starts or ends in its zone, a capture of the other royal included
            const auto prince = movesOf(position(2)), elephant = movesOf(position(3));
            std::set<std::tuple<int, int, int>> expected;
            for (const auto& [to, promote, cap] : elephant) {
                CHECK_EQ(promote, 0);
                expected.insert({to, 0, cap});
                if (g_zone[stm][a] || g_zone[stm][to]) expected.insert({to, 1, cap});
            }
            CHECK(prince == expected);
            promotions += int(prince.size() - elephant.size());
            for (const auto& [to, promote, cap] : king) {
                CHECK_EQ(promote, 0);
                captures += cap;
            }
            // index and position
            for (int moverToken = 0; moverToken < 4; ++moverToken) {
                const Position pos = position(moverToken);
                size_t idx = 0;
                CHECK(T::indexOf(pos, idx) && idx < T::kEntries);
                const T::Key k = T::keyOf(idx);
                CHECK(k.sente == sq[SENTE] && k.gote == sq[GOTE] && k.stm == stm);
                CHECK_EQ(k.clsSente, T::classOf(pos.board[sq[SENTE]]));
                CHECK_EQ(k.clsGote, T::classOf(pos.board[sq[GOTE]]));
                CHECK_EQ(T::index(k.clsSente, k.clsGote, k.sente, k.gote, k.stm), idx);
                Position again;
                T::setPosition(idx, again);
                size_t idx2 = 0;
                CHECK(T::indexOf(again, idx2) && idx2 == idx);
                CHECK(movesOf(again) == movesOf(pos));
            }
        }
    }
    CHECK(promotions > 1000 && captures > 1000);
    // what the table does not cover
    size_t idx = 0;
    Position start;
    loadSfen(kStartSfen, start);
    CHECK(!T::indexOf(start, idx));
    CHECK(!T::indexOf(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"5m", "PA"}}), idx));
    CHECK(!T::indexOf(build(SENTE, {{"19jj", "KI"}, {"18jj", "CP"}, {"18a", "ki"}}), idx));
    CHECK(!T::indexOf(build(SENTE, {{"19jj", "KI"}, {"5m", "PA"}}), idx));
    CHECK(T::indexOf(build(GOTE, {{"19jj", "+CP"}, {"18a", "+de"}}), idx));
    BareRoyalTable empty;
    int value = 7;
    CHECK(!empty.loaded() && !empty.probe(build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}}), value));
    std::string error;
    CHECK(!empty.load("/nonexistent/bare_royals.tkbr", &error) && !error.empty());
    CHECK_EQ(T::valueOf(0), 0);
    CHECK_EQ(T::valueOf(1), 1);
    CHECK_EQ(T::valueOf(2), -2);
    CHECK_EQ(T::valueOf(3), 3);
}

// ---------------------------------------------------------------- additions for search and encoding

static bool sameMoves(const MoveList& a, const MoveList& b) {
    if (a.size() != b.size() || a.caps != b.caps) return false;
    for (size_t i = 0; i < a.size(); ++i) {
        const Move& x = a[i];
        const Move& y = b[i];
        if (x.from != y.from || x.to != y.to || x.nLand != y.nLand || x.promote != y.promote || x.ncap != y.ncap ||
            x.cap != y.cap || moveString(x) != moveString(y))
            return false;
    }
    return true;
}

static bool sameAliases(const std::vector<Alias>& a, const std::vector<Alias>& b) {
    if (a.size() != b.size()) return false;
    for (size_t i = 0; i < a.size(); ++i)
        if (a[i].canonical != b[i].canonical || moveString(a[i].move) != moveString(b[i].move)) return false;
    return true;
}

// A few hundred positions: random placements of every density, and positions of random games.
template <class F>
static void forTestPositions(uint64_t seed, int placements, int games, F&& f) {
    Rng rng(seed);
    for (int i = 0; i < placements; ++i) {
        const int area = i % 4 == 0 ? N : 6 + int(rng.below(12));
        const int count = 5 + int(rng.below(i % 4 == 0 ? 300 : 50));
        Position pos = randomPosition(rng, std::min(count, area * area / 2), area);   // leave free squares
        f(pos);
    }
    for (int g = 0; g < games; ++g) {
        Position start;
        loadSfen(kStartSfen, start);
        Game game(start);
        PlayerOptions opt;
        opt.mate = false;
        opt.captureBias = g % 2 ? 0.5 : 0.0;
        MoveList legal;
        for (int ply = 0; ply < 1200; ++ply) {
            generateLegal(game.pos, legal);
            if (game.status(legal.size() ? 1 : 0).over) break;
            if (ply % 150 == 0) {
                Position pos = game.pos;
                f(pos);
            }
            const int i = chooseMove(game, legal, rng, opt);
            game.play(legal[i], legal.capsOf(legal[i]));
        }
    }
}

// generateLegalFor(pos, side) is generateLegal of the position with `side` to move.
static void testGenerateLegalFor() {
    long checked = 0, moves = 0;
    forTestPositions(4001, 300, 4, [&](Position& pos) {
        MoveList a, b;
        std::vector<Alias> aa, ab;
        for (int side = 0; side < 2; ++side) {
            Position copy = pos;
            copy.stm = Side(side);
            copy.hash = copy.computeHash();
            generateLegal(copy, a, &aa);
            generateLegalFor(pos, Side(side), b, &ab);
            CHECK(sameMoves(a, b));
            CHECK(sameAliases(aa, ab));
            generateLegalFor(pos, Side(side), b);   // without aliases: the same moves
            CHECK(sameMoves(a, b));
            moves += long(a.size());
        }
        ++checked;
    });
    CHECK(checked > 300 && moves > 100000);
}

static std::vector<std::tuple<int, int, int>> sortedDefences(const std::vector<Defence>& v) {
    std::vector<std::tuple<int, int, int>> r;
    for (const Defence& d : v) r.emplace_back(d.from, d.to, d.jumped);
    std::sort(r.begin(), r.end());
    return r;
}

// The generator's report of friendly squares against the definition: give the square to an enemy
// Pawn and look for a move that captures it.
static void testDefences() {
    long positions = 0, pairs = 0, withJump = 0, lists = 0;
    auto check = [&](const Position& pos) {
        std::vector<Defence> fast, slow;
        for (int side = 0; side < 2; ++side) {
            generateDefences(pos, Side(side), fast);
            generateDefencesSlow(pos, Side(side), slow);
            const auto a = sortedDefences(fast), b = sortedDefences(slow);
            CHECK(a == b);
            // each pair once, grouped by `from` in board order
            for (size_t i = 1; i < fast.size(); ++i) CHECK(fast[i - 1].from <= fast[i].from);
            for (size_t i = 1; i < a.size(); ++i)
                CHECK(std::get<0>(a[i - 1]) != std::get<0>(a[i]) || std::get<1>(a[i - 1]) != std::get<1>(a[i]));
            for (const Defence& d : fast) {
                CHECK(pos.board[d.from] && sideOf(pos.board[d.from]) == Side(side));
                CHECK(pos.board[d.to] && sideOf(pos.board[d.to]) == Side(side) && d.to != d.from);
                if (d.jumped) ++withJump;
            }
            pairs += long(fast.size());
            ++lists;
        }
        ++positions;
    };
    // Dense small boards (many blocked lines), and every special mover next to its own pieces.
    Rng rng(4002);
    const char* special[] = {"GG", "VG", "BG", "RG", "ID", "+RG", "FE", "LI", "HM", "CA", "WO", "+de"};
    for (int i = 0; i < 260; ++i) {
        const int area = 5 + int(rng.below(9));
        Position pos = randomPosition(rng, std::min(8 + int(rng.below(60)), area * area / 2), area);
        for (int k = 0; k < 4; ++k) {
            const Piece base = pieceFromToken(special[rng.below(sizeof(special) / sizeof(special[0]))]);
            if (!base) continue;
            const Piece p = makePiece(Side(rng.below(2)), notationOf(base));
            const Sq s = makeSq(int(rng.below(uint64_t(area))), int(rng.below(uint64_t(area))));
            if (!pos.board[s] && !mustPromote(p, s)) pos.put(s, p);
        }
        pos.hash = pos.computeHash();
        check(pos);
    }
    for (int i = 0; i < 6; ++i) check(randomPosition(rng, 250, N));
    Position start;
    loadSfen(kStartSfen, start);
    check(start);
    // Hand-made: Sente's Great general (tier 3) on 19jj looks up file 19 over its own pieces.
    {
        const Position pos = build(SENTE, {{"19jj", "GG"}, {"19hh", "PA"}, {"19ff", "VG"}, {"19dd", "KI"}, {"19bb", "PA"},
                                          {"1a", "ki"}});
        std::vector<Defence> d;
        generateDefences(pos, SENTE, d);
        std::set<std::tuple<std::string, std::string, int>> got;
        for (const Defence& x : d)
            if (squareName(x.from) == "19jj") got.insert({squareName(x.from), squareName(x.to), x.jumped});
        // the Pawn directly, the Vice general over the Pawn, the King over both; nothing behind the King (tier 4)
        const std::set<std::tuple<std::string, std::string, int>> want = {
            {"19jj", "19hh", 0}, {"19jj", "19ff", 1}, {"19jj", "19dd", 2}};
        CHECK(got == want);
    }
    CHECK(positions > 260 && pairs > 20000 && withJump > 100);
    std::printf("defences: %ld positions, %.1f pairs per side, %ld through a range capture over other pieces\n", positions,
                double(pairs) / double(lists), withJump);
}

static std::vector<Sq> attackedList(int n, const Sq* sq) { return std::vector<Sq>(sq, sq + n); }

// One royal at a time: the direct test, the test through move generation, and RoyalWatch after
// every legal move.
static void testAttackedRoyals() {
    long positions = 0, attackedCount = 0, afterMoves = 0, newSquare = 0, capturedCandidate = 0, afterAttacked = 0;
    forTestPositions(4003, 400, 6, [&](Position& pos) {
        std::vector<Sq> a(NSQ), b(NSQ);
        for (int side = 0; side < 2; ++side) {
            const int na = attackedRoyals(pos, Side(side), a.data());
            const int nb = attackedRoyalsSlow(pos, Side(side), b.data());
            CHECK_EQ(na, nb);
            CHECK(attackedList(na, a.data()) == attackedList(nb, b.data()));
            CHECK_EQ(attackedRoyals(pos, Side(side)), na);
            attackedCount += na;
            // all royals at once is not weaker than each by itself when there is one royal
            if (pos.royals[side] == 1) CHECK_EQ(na == 1, canCaptureAllRoyals(pos, other(Side(side))));
            if (canCaptureAllRoyals(pos, other(Side(side)))) CHECK_EQ(na, pos.royals[side]);
        }
        const Side us = pos.stm;
        RoyalWatch watch(pos, us);
        CHECK_EQ(watch.royals(), pos.royals[us]);
        CHECK_EQ(watch.attackedNow(), attackedRoyals(pos, us, a.data()));
        int listed = 0;
        for (int i = 0; i < watch.royals(); ++i) {
            CHECK(g_info[pos.board[watch.square(i)]].royal && sideOf(pos.board[watch.square(i)]) == us);
            if (watch.attacked(i)) CHECK_EQ(a[size_t(listed++)], watch.square(i));
        }
        CHECK_EQ(listed, watch.attackedNow());
        CHECK_EQ(watch.attackedIn(pos), watch.attackedNow());
        MoveList legal;
        generateLegal(pos, legal);
        const Position before = pos;
        Undo u;
        const size_t step = legal.size() > 600 ? 3 : 1;
        for (size_t i = 0; i < legal.size(); i += step) {
            const Move& m = legal[i];
            const bool royalMoves = g_info[pos.board[m.from]].royal && m.to != m.from;
            makeMove(pos, m, legal.capsOf(m), u);
            if (pos.royals[us] > 0) {
                const int nw = watch.attackedIn(pos, a.data());
                const int nf = attackedRoyals(pos, us, b.data());
                CHECK_EQ(nw, nf);
                CHECK(attackedList(nw, a.data()) == attackedList(nf, b.data()));
                if (i % 16 == 0) {
                    const int ns = attackedRoyalsSlow(pos, us, b.data());
                    CHECK_EQ(nw, ns);
                    CHECK(attackedList(nw, a.data()) == attackedList(ns, b.data()));
                }
                afterAttacked += nw;
                ++afterMoves;
                if (royalMoves || pos.royals[us] != before.royals[us]) ++newSquare;
                if (m.ncap) ++capturedCandidate;
            }
            unmakeMove(pos, u);
        }
        CHECK(samePosition(pos, before));
        ++positions;
    });
    // a watch can be used again
    {
        const Position one = build(SENTE, {{"19jj", "KI"}, {"19a", "ki"}, {"19b", "ro"}, {"5e", "CP"}});
        RoyalWatch watch(one, SENTE);
        CHECK_EQ(watch.royals(), 2);
        CHECK_EQ(watch.attackedNow(), 1);   // the Rook on 19b sees the King down the open file
        watch.reset(one, GOTE);
        CHECK_EQ(watch.royals(), 1);
        CHECK_EQ(watch.attackedNow(), 0);
    }
    CHECK(positions > 400 && attackedCount > 100 && afterMoves > 50000 && newSquare > 1000 && capturedCandidate > 1000 &&
          afterAttacked > 1000);
    std::printf("attacked royals: %ld positions, %ld positions after a move (%ld with a royal on a new square)\n", positions,
                afterMoves, newSquare);
}

// Game::seen against a plain list of the positions since the last capture or promotion.
struct SeenReference {
    std::vector<std::string> keys;   // positions, the present one last
    std::vector<int> mover;          // ply i was made from position i by mover[i] ...
    std::vector<bool> check;         // ... and gave check or not
    static std::string keyOf(const Position& p) { return boardSfen(p) + (p.stm == SENTE ? " b" : " w"); }
    void start(const Position& p) {
        keys.assign(1, keyOf(p));
        mover.clear();
        check.clear();
    }
    void played(const Position& after, Side by, bool gaveCheck, bool irreversible) {
        if (irreversible) {
            start(after);
            return;
        }
        mover.push_back(by);
        check.push_back(gaveCheck);
        keys.push_back(keyOf(after));
    }
    Game::Seen seen(const Position& p) const {
        Game::Seen r;
        const std::string k = keyOf(p);
        size_t first = keys.size();
        for (size_t i = keys.size(); i-- > 0;)
            if (keys[i] == k) {
                ++r.count;
                first = i;
            }
        for (size_t i = first; i < mover.size(); ++i)
            if (!check[i]) r.allChecks[mover[i]] = false;
        return r;
    }
};

static void checkSeen(Game& game, const SeenReference& ref, long& lookahead, long& repeats) {
    auto same = [](const Game::Seen& a, const Game::Seen& b) {
        return a.count == b.count && a.allChecks[0] == b.allChecks[0] && a.allChecks[1] == b.allChecks[1];
    };
    const Game::Seen now = game.seen(game.pos);
    CHECK(same(now, ref.seen(game.pos)));
    CHECK(now.count >= 1);
    // the rule: the fourth occurrence ends the game, with the outcome the flags give
    const Status st = game.status();
    const bool royalsLeft = game.pos.royals[0] > 0 && game.pos.royals[1] > 0;
    if (royalsLeft) {
        const bool byRepetition = st.over && (st.reason == EndReason::RepetitionDraw || st.reason == EndReason::PerpetualCheck ||
                                              st.reason == EndReason::MutualPerpetualDraw);
        CHECK_EQ(byRepetition, now.count >= 4);
        if (byRepetition) {
            ++repeats;
            const bool s = now.allChecks[SENTE], g = now.allChecks[GOTE];
            CHECK_EQ(st.reason == EndReason::MutualPerpetualDraw, s && g);
            CHECK_EQ(st.reason == EndReason::RepetitionDraw, !s && !g);
            if (s != g) CHECK(st.reason == EndReason::PerpetualCheck && st.winner == (s ? GOTE : SENTE));
        }
    }
    // one ply ahead: a search asks about positions the game has not reached
    MoveList legal;
    generateLegal(game.pos, legal);
    Position pos = game.pos;
    Undo u;
    const uint64_t comparisonsBefore = game.comparisons();
    for (size_t i = 0; i < legal.size(); i += 1 + legal.size() / 12) {
        const Move& m = legal[i];
        makeMove(pos, m, legal.capsOf(m), u);
        const Game::Seen ahead = game.seen(pos);
        CHECK(same(ahead, ref.seen(pos)));
        if (!(m.ncap || m.promote)) CHECK_EQ(ahead.count, game.occurrencesAfter(m, legal.capsOf(m)));
        unmakeMove(pos, u);
        ++lookahead;
    }
    CHECK(game.comparisons() >= comparisonsBefore);
    CHECK(samePosition(pos, game.pos));
}

static void testSeen() {
    long lookahead = 0, repeats = 0, plies = 0, withEarlier = 0;
    const Game::HashFn hooks[] = {nullptr, hashThreeValues};
    // 1. The cycles of the end-of-game tests, ply by ply.
    const Position lions = build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"18c", "LI"}, {"5t", "li"}});
    const Position mutual = build(SENTE, {{"19jj", "KI"}, {"18a", "ki"}, {"18c", "LI"}, {"19hh", "li"}});
    Position start;
    loadSfen(kStartSfen, start);
    struct Line {
        const Position* from;
        std::vector<const char*> moves;
    };
    const Line lines[] = {
        {&start, times({"11y11x", "11l11m", "11x11y", "11m11l"}, 3)},
        {&lions, times({"18c17c18c", "5t5s5t"}, 3)},
        {&lions, times({"18c18d", "5t5s5t", "18d18c", "5t5s5t"}, 3)},
        {&mutual, times({"18c17c18c", "19hh18hh19hh"}, 3)},
    };
    for (Game::HashFn hook : hooks) {
        for (const Line& line : lines) {
            Game game(*line.from, hook);
            SeenReference ref;
            ref.start(game.pos);
            checkSeen(game, ref, lookahead, repeats);
            for (const char* text : line.moves) {
                MoveList legal;
                std::vector<Alias> aliases;
                generateLegal(game.pos, legal, &aliases);
                const int i = findMove(legal, aliases, text);
                CHECK(i >= 0);
                if (i < 0) break;
                const Side by = game.pos.stm;
                const bool irreversible = legal[i].ncap || legal[i].promote;
                game.play(legal[i], legal.capsOf(legal[i]));
                ref.played(game.pos, by, game.lastGaveCheck(), irreversible);
                checkSeen(game, ref, lookahead, repeats);
                ++plies;
            }
            CHECK(game.status().over);
        }
    }
    // 2. Shuffles: few pieces, moves without capture or promotion, half of them straight back.
    Rng rng(4004);
    for (int g = 0; g < 60; ++g) {
        Position pos;
        const int area = 4 + int(rng.below(4));
        auto freeSquare = [&]() {
            while (true) {
                const Sq s = makeSq(int(rng.below(uint64_t(area))), 14 + int(rng.below(uint64_t(area))));   // outside both zones
                if (!pos.board[s]) return s;
            }
        };
        pos.put(freeSquare(), pieceFromToken("KI"));
        pos.put(freeSquare(), pieceFromToken("ki"));
        const char* extra[] = {"RO", "ro", "LI", "li", "GG", "gg", "DE", "de"};
        for (int k = 0; k < 2 + int(rng.below(3)); ++k) pos.put(freeSquare(), pieceFromToken(extra[rng.below(8)]));
        pos.stm = Side(rng.below(2));
        pos.hash = pos.computeHash();
        Game game(pos, hooks[g % 2]);
        SeenReference ref;
        ref.start(game.pos);
        std::string last[2];
        MoveList legal;
        for (int ply = 0; ply < 120; ++ply) {
            checkSeen(game, ref, lookahead, repeats);
            generateLegal(game.pos, legal);
            if (game.status(legal.size() ? 1 : 0).over) break;
            std::vector<int> quiet;
            int back = -1;
            const Side by = game.pos.stm;
            for (size_t i = 0; i < legal.size(); ++i) {
                if (legal[i].ncap || legal[i].promote) continue;
                quiet.push_back(int(i));
                const std::string name = moveString(legal[i]);
                if (!last[by].empty() && legal[i].nLand == 1 && name == squareName(legal[i].from) + last[by]) back = int(i);
            }
            if (quiet.empty()) break;
            const int i = back >= 0 && rng.below(2) ? back : quiet[rng.below(quiet.size())];
            last[by] = legal[i].nLand == 1 ? squareName(legal[i].from) : std::string();
            if (game.seen(game.pos).count > 1) ++withEarlier;
            game.play(legal[i], legal.capsOf(legal[i]));
            ref.played(game.pos, by, game.lastGaveCheck(), false);
            ++plies;
        }
    }
    CHECK(repeats >= 8 && withEarlier > 200 && lookahead > 20000);
    std::printf("seen: %ld plies, %ld positions one ply ahead, %ld games ended by repetition\n", plies, lookahead, repeats);
}

int main() {
    initTables();
    testTables();
    testForcedPromotion();
    testStartAndSfen();
    testAttacksRoyal();
    testGameEnd();
    testExactRepetition();
    testMate();
    testRandomPlacements();
    testRandomGames();
    testPlayer();
    testBareRoyalsAdjudication();
    testTrainingValue();
    testBareRoyalTableBasics();
    testGenerateLegalFor();
    testDefences();
    testAttackedRoyals();
    testSeen();
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
