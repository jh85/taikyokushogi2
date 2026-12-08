// Unit tests of the AlphaZero agent's C++ side. Run from the repository root.
#include "players.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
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
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
