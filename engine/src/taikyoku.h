// Taikyoku Shogi engine core: board, pieces, moves, move generation, game state.
// Rules: taikyoku_spec_en.md (revision of 2026-12-07, with the decisions G6-G8).
#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace tk {

constexpr int N = 36;              // board is N x N
constexpr int NSQ = N * N;
constexpr int ZONE = 11;           // ranks in the promotion zone
constexpr int NNOT = 404;          // notations per side: 209 unpromoted + 195 promoted
constexpr int NPIECE = 1 + 2 * NNOT;

// A square is y * N + x, with x = 36 - file (0 is file 36) and y = rank - 1 (0 is rank a).
// This is the order in which SFEN writes the board. Sente moves towards y = 0.
using Sq = int16_t;
// A piece is 0 (empty), 1 + notation for Sente, 1 + NNOT + notation for Gote.
using Piece = uint16_t;

enum Side : int { SENTE = 0, GOTE = 1 };

inline Side other(Side s) { return Side(s ^ 1); }
inline Side sideOf(Piece p) { return p > NNOT ? GOTE : SENTE; }
inline int notationOf(Piece p) { return (p - 1) % NNOT; }
inline Piece makePiece(Side s, int notation) { return Piece(1 + notation + (s == GOTE ? NNOT : 0)); }
inline int sqX(Sq s) { return s % N; }
inline int sqY(Sq s) { return s / N; }
inline Sq makeSq(int x, int y) { return Sq(y * N + x); }

// Board directions. Index i is the owner direction i (F B L R FL FR BL BR) of a Sente piece;
// a Gote piece's owner direction i is board direction kOpposite[i].
extern const int kDx[8], kDy[8];
extern const int kOpposite[8];
extern const int kPerp[8][2];          // the two directions at right angles
extern int8_t g_edge[8][NSQ];          // squares available from a square in a direction
extern int16_t g_delta[8];             // square index step of a direction
extern bool g_zone[2][NSQ];            // promotion zone of a side

struct PieceInfo {
    uint8_t side = 0;
    uint8_t tier = 0;
    bool royal = false;
    bool promoted = false;
    bool canPromote = false;
    bool lion = false;      // has the lion move (5.2)
    bool eagle = false;     // Free eagle (5.6)
    bool dove = false;      // Wooden dove (5.5)
    bool multi = false;     // lion || eagle: can land more than once in a move
    Piece promotedId = 0;   // the piece it becomes, 0 if it cannot promote
    // all directions below are board directions
    uint8_t nSlide = 0, slideDir[8] = {}, slideLim[8] = {};
    uint8_t nFly = 0, flyDir[8] = {};
    uint8_t nJump3 = 0, jump3Dir[8] = {};
    uint8_t nRange = 0, rangeDir[8] = {};
    uint8_t nHook = 0, hookDir[8] = {};
    uint8_t nLeap = 0;
    int8_t leapDx[8] = {}, leapDy[8] = {};
    // the same by direction, for the check test
    uint8_t slideLimDir[8] = {};    // 0: no slide in that direction
    uint8_t flyMask = 0, jump3Mask = 0, rangeMask = 0, hookMask = 0;
    uint8_t eagleDiagForward = 0;   // mask of the two directions that are diagonally forward
    char token[4] = {};             // as written in SFEN: "LI", "+li", ...
    const char* kindName = "";      // English name of the kind it moves as
};

extern PieceInfo g_info[NPIECE];

// Builds all tables. Called automatically before main; safe to call again.
void initTables();

// True if an unpromoted piece `p` on `s` has no move on an otherwise empty board (spec 4):
// a move of `p` to `s` that can promote must promote, and SFEN refuses `p` on `s`.
bool mustPromote(Piece p, Sq s);

// ---------------------------------------------------------------- text

std::string squareName(Sq s);                       // "19jj"
bool parseSquare(std::string_view text, Sq& out);
Piece pieceFromToken(std::string_view token);       // 0 if not a piece
int notationCount();

// ---------------------------------------------------------------- position

struct Position {
    Piece board[NSQ];
    uint64_t occ[2][N];        // occupied squares of a side, one word per rank (bit x)
    uint64_t multiOcc[2][N];   // its lion-move pieces and Free eagles
    uint64_t royalOcc[2][N];   // its royals
    int royals[2];
    int pieces[2];
    Side stm;
    uint64_t hash;             // Zobrist: notation, side and square of every piece, and the side to move

    Position() { clear(); }
    void clear();
    void put(Sq s, Piece p);
    void remove(Sq s);
    bool gameOver() const { return royals[0] == 0 || royals[1] == 0; }
    uint64_t computeHash() const;   // from scratch; equals `hash`
};

uint64_t zobristPiece(Piece p, Sq s);
extern const uint64_t kZobristSide;

// Reads an SFEN (spec 7.1, 7.3). Returns "" on success, otherwise the reason it was refused.
// A position in which a side has no royal is refused unless allowTerminal is set (decision G8).
std::string loadSfen(std::string_view text, Position& pos, int* moveNumber = nullptr, bool allowTerminal = false);
std::string boardSfen(const Position& pos);
std::string rankSfen(const Position& pos, int y);
std::string toSfen(const Position& pos, int moveNumber);
extern const char* const kStartSfen;

// ---------------------------------------------------------------- moves

struct Move {
    Sq from = 0;
    Sq to = 0;           // the last landing
    Sq mid[3] = {};      // earlier landings (lion move, Free eagle), nLand - 1 of them
    uint8_t nLand = 1;
    uint8_t promote = 0;
    uint8_t ncap = 0;    // captured squares, stored in the list's pool at `cap`
    uint32_t cap = 0;
};

struct MoveList {
    std::vector<Move> moves;
    std::vector<Sq> caps;
    void clear() { moves.clear(); caps.clear(); }
    size_t size() const { return moves.size(); }
    const Move& operator[](size_t i) const { return moves[i]; }
    const Sq* capsOf(const Move& m) const { return caps.data() + m.cap; }
};

// A valid string that is not canonical, and the index of the move it denotes.
struct Alias {
    Move move;
    uint32_t canonical;
};

std::string moveString(const Move& m);
// Squares the move empties other than its start, sorted by name, comma separated; "-" if none.
std::string capturesString(const Move& m, const Sq* caps);

struct Undo {
    Sq from, to;
    Piece moved;
    uint8_t ncap;
    Sq capSq[40];        // a range capture removes at most 35 pieces
    Piece capPiece[40];
};

void makeMove(Position& pos, const Move& m, const Sq* caps, Undo& u);
void unmakeMove(Position& pos, const Undo& u);

// The legal moves of the side to move: each move once, in its canonical form (spec 7.5).
// Empty if the game is over (a side has no royal; decision G7). The order depends only on the position.
// With `aliases`, also every other valid string and the move it denotes.
void generateLegal(const Position& pos, MoveList& out, std::vector<Alias>* aliases = nullptr);
// The same list for `side`, as if it were to move: generateLegal(pos, ...) is generateLegalFor(pos, pos.stm, ...).
// For the other side it is what generateLegal gives in the position with only the side to move changed.
void generateLegalFor(const Position& pos, Side side, MoveList& out, std::vector<Alias>* aliases = nullptr);
// Every valid move of the piece on `s`, route variants and promotion variants included.
void generatePieceMoves(const Position& pos, Sq s, MoveList& out);
// True if the side to move has at least one move (it does not look at royals).
bool hasAnyMove(const Position& pos);

// True if `attacker` could capture all royals of the other side with one move (spec 6).
// False if the other side has no royal. Does not depend on the side to move.
bool canCaptureAllRoyals(const Position& pos, Side attacker);
inline bool inCheck(const Position& pos, Side s) { return canCaptureAllRoyals(pos, other(s)); }
// The same by definition, through full move generation. For tests.
bool canCaptureAllRoyalsSlow(const Position& pos, Side attacker);
// Number of royals of `victim` standing on the given squares.
int royalsAmong(const Position& pos, Side victim, const Sq* sqs, int n);

// ---------------------------------------------------------------- attacks and defences (attacks.cpp)
// Facts about a position for a search or an encoder. They are not rules, and nothing above uses them.

// The piece of `side` on `from` defends the piece of `side` on `to`: it has a move that would capture
// on `to` if an enemy piece of the lowest tier (a Pawn) stood there in place of the piece that does.
// This is what the generator can say without playing an exchange out. It is not a promise of a
// recapture: the piece that captures on `to` may be of a tier a range capture cannot take, no piece
// behind the first is seen through, and the capture itself may open or close a line.
struct Defence {
    Sq from, to;
    // If `from` gets there only by a range capture: the least number of other pieces, of either side,
    // that it would take with it. 0 otherwise.
    uint8_t jumped;
};
// Every such pair of `side`, each once, grouped by `from` in board order. Does not depend on the side to move.
void generateDefences(const Position& pos, Side side, std::vector<Defence>& out);
// The same by definition: the square is given to an enemy Pawn and the moves are generated. For tests.
void generateDefencesSlow(const Position& pos, Side side, std::vector<Defence>& out);

// The royals of `victim` that the other side could capture with one move, each royal by itself (the
// rules ask for all royals at once: canCaptureAllRoyals). Returns their number; with `out`, their
// squares in board order (room for pos.royals[victim]). Does not depend on the side to move.
int attackedRoyals(const Position& pos, Side victim, Sq* out = nullptr);
// The same through full move generation. For tests.
int attackedRoyalsSlow(const Position& pos, Side victim, Sq* out = nullptr);

// The same question about many positions that differ from one base position only by moves of
// `victim`: the pieces of the other side that may reach a royal's square at all are listed once.
class RoyalWatch {
public:
    RoyalWatch() = default;
    RoyalWatch(const Position& base, Side victim) { reset(base, victim); }
    void reset(const Position& base, Side victim);
    int royals() const { return int(squares_.size()); }        // of `victim` in the base position
    Sq square(int i) const { return squares_[size_t(i)]; }     // in board order
    bool attacked(int i) const { return attacked_[size_t(i)]; }
    int attackedNow() const { return attackedNow_; }
    // `pos` must be the base position after any number of moves of `victim` and none of the other
    // side. Returns attackedRoyals(pos, victim, out).
    int attackedIn(const Position& pos, Sq* out = nullptr) const;

private:
    Side victim_ = SENTE;
    int attackedNow_ = 0;
    std::vector<Sq> squares_;
    std::vector<uint8_t> attacked_;
    std::vector<uint32_t> begin_;      // candidates of royal i: cand_[begin_[i] .. begin_[i + 1])
    std::vector<Sq> cand_;
    int16_t slot_[NSQ];                // index of the royal that stood on a square in the base position, or -1
};

// Finds the move a string denotes (any valid string). Returns its index in `legal`, or -1.
int findMove(const MoveList& legal, const std::vector<Alias>& aliases, std::string_view text);

uint64_t perft(Position& pos, int depth);

// ---------------------------------------------------------------- game

enum class EndReason { None, RoyalsCaptured, RepetitionDraw, MutualPerpetualDraw, PerpetualCheck, NoLegalMove, MoveLimit };

struct Status {
    bool over = false;
    int winner = -1;                    // SENTE, GOTE, or -1 (draw, or not over)
    EndReason reason = EndReason::None;
    std::string text() const;           // as in golden/games.txt
};

// A game with its history (spec 6). The starting position counts as its first occurrence.
//
// Repetition is exact. The Zobrist hash only selects candidates; an earlier position counts as an
// occurrence of the present one only if the side to move and the whole board are equal. A capture
// or a promotion cannot be undone, so no position before the last such move can occur again: the
// game keeps the positions since that move only, and looks back only that far.
class Game {
public:
    // Replaces the hash that selects the candidates. For tests: a bad hash must not change any result.
    using HashFn = uint64_t (*)(const Position&);

    Position pos;
    explicit Game(const Position& start, HashFn hashFn = nullptr) : pos(start), hashFn_(hashFn) {}
    // State of the game. `hasMove`: whether the side to move has a legal move (pass -1 to let it find out).
    Status status(int hasMove = -1) const;
    void play(const Move& m, const Sq* caps);
    size_t plies() const { return plies_; }
    bool lastGaveCheck() const { return lastGaveCheck_; }
    // Number of earlier occurrences of the position that `m` leads to. Exact.
    int occurrencesAfter(const Move& m, const Sq* caps);

    // Read-only query for a search that goes on from this game and keeps its own path.
    // The positions of this game that can still occur again are those since the last capture or
    // promotion, the present one included. `count` is how many of them equal `p` (side to move and
    // whole board). allChecks[s] says whether every ply of side s gave check, from the oldest of
    // them up to the present position (true if s made no ply there, or if count is 0).
    // status() ends the game by repetition exactly if seen(pos).count is 4.
    struct Seen {
        int count = 0;
        bool allChecks[2] = {true, true};
    };
    Seen seen(const Position& p) const;

    // Number of positions kept: those before each ply since the last capture or promotion.
    size_t keptPositions() const { return kept_.size(); }
    // Number of full position comparisons made so far.
    uint64_t comparisons() const { return comparisons_; }

private:
    struct Kept {
        uint64_t key;       // hash of the position before the ply
        int32_t prev;       // the kept position before this one with the same key, or -1
        uint8_t stm;        // side to move in that position; it made the ply
        bool gaveCheck;     // the ply gave check
    };
    uint64_t keyOf(const Position& p) const { return hashFn_ ? hashFn_(p) : p.hash; }
    bool sameAsKept(const Position& p, int32_t i) const;
    // Earlier occurrences of `p` among the kept positions; `first` is the oldest of them.
    int occurrences(const Position& p, int32_t* first) const;

    HashFn hashFn_;
    size_t plies_ = 0;
    bool lastGaveCheck_ = false;
    int perPosition_ = 0;                          // pieces on the board in the kept positions
    std::vector<Kept> kept_;
    std::vector<uint32_t> packed_;                 // perPosition_ entries (square << 16 | piece) per kept position
    std::unordered_map<uint64_t, int32_t> last_;   // key -> the most recent kept position with it
    mutable uint64_t comparisons_ = 0;
};

// The rule-level move limit in plies: the default wherever the engine plays a game by itself
// (self-play, replay of a seed). A game that reaches it ends without a winner. The replay of a
// given move record (`game`) has no limit, like the Lean model.
constexpr int kDefaultMoveLimit = 10000;

// True if neither side has a piece other than royals (and both have a royal). The rules do not
// end the game here. A training option may: see GameOptions::adjudicateBareRoyals in tools.h.
inline bool bareRoyals(const Position& pos) {
    return pos.royals[SENTE] > 0 && pos.royals[GOTE] > 0 && pos.pieces[SENTE] == pos.royals[SENTE] &&
           pos.pieces[GOTE] == pos.royals[GOTE];
}

// ---------------------------------------------------------------- mate search (mate.cpp)

// Index of the first legal move that captures all of the opponent's royals, or -1.
int findWinIn1(const Position& pos, const MoveList& legal);
// Index of the first legal move from `start` on that wins in 3 (see REPORT.md for the definition), or -1.
// `pos` is changed and restored. Repetition is not looked at.
int findWinIn3(Position& pos, const MoveList& legal, int start = 0);
// The same by brute force over full move lists. For tests.
int findWinIn3Slow(Position& pos, const MoveList& legal, int start = 0);

// ---------------------------------------------------------------- random numbers

// xoshiro256**, seeded through splitmix64. The same seed gives the same sequence on every platform.
class Rng {
public:
    explicit Rng(uint64_t seed);
    uint64_t next();
    uint64_t below(uint64_t n);   // uniform in [0, n), unbiased
private:
    uint64_t s_[4];
};

uint64_t splitmix64(uint64_t x);

}  // namespace tk
