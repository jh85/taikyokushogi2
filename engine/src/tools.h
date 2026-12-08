// Text tools on top of the engine core: the formats of golden/README.md, the checker for golden/,
// the random player and the self-play experiment.
#pragma once

#include "taikyoku.h"

#include <cstdio>
#include <iosfwd>
#include <string>
#include <utility>
#include <vector>

namespace tk {

// The block `taikyoku golden` prints for one SFEN line: sfen, check, moves, one line per legal move.
std::vector<std::string> goldenBlock(const std::string& sfenLine);
// sfen, aliases, one line per valid string that is not canonical.
std::vector<std::string> stringsBlock(const std::string& sfenLine);
// lines[0] is an SFEN, the rest are move strings: start, status, one line per ply, final.
std::vector<std::string> gameBlock(const std::vector<std::string>& lines);

// perft(pos, depth) for depth >= 1, split by the first move: the canonical string of every legal
// move in ASCII order, with the count below it. The counts add up to perft(pos, depth).
std::vector<std::pair<std::string, uint64_t>> perftDivide(const Position& pos, int depth, int threads);

struct VerifyResult {
    long positions = 0, moves = 0, aliases = 0, rejects = 0, games = 0, plies = 0, sfens = 0, perfts = 0;
    long mismatches = 0;
};
// Checks a file in one of the formats of golden/ against the engine. Reports mismatches to `err`.
// Perft lines deeper than maxPerftDepth are skipped; the counts are made on `threads` threads.
VerifyResult verifyGolden(std::istream& in, int maxPerftDepth, std::FILE* err, int threads = 1);

// ---------------------------------------------------------------- random player (player.cpp)

enum class Choice { WinIn1, WinIn3, Random };

struct PlayerOptions {
    bool mate = true;          // play a win in 1 or a win in 3 when there is one
    bool avoidLoss = false;    // avoid moves after which the opponent has a win in 1, if another move exists
    double captureBias = 0.0;  // probability of choosing among capturing moves only (position sampling)
};

// Chooses a move for the side to move of `game`. `legal` must be its legal moves and not empty.
int chooseMove(Game& game, const MoveList& legal, Rng& rng, const PlayerOptions& opt, Choice* how = nullptr);

// How a self-play game is run. None of this is a rule of the spec.
struct GameOptions {
    int limit = kDefaultMoveLimit;       // move limit in plies; a game that reaches it has no winner
    // Training option, off by default: a game in which neither side has any piece other than royals
    // is ended at once as a draw. By the rules such a game goes on (until a fourfold repetition).
    bool adjudicateBareRoyals = false;
    std::string startSfen;               // empty: the initial position
};

struct GameRecord {
    uint64_t seed = 0;
    int plies = 0;
    Status status;
    bool hitLimit = false;
    bool adjudicated = false;     // ended as a draw by GameOptions::adjudicateBareRoyals
    long win1 = 0, win3 = 0;      // moves chosen as a win in 1 / a win in 3
    long legalMoves = 0;          // summed over the plies played
    double seconds = 0;
    int piecesLeft[2] = {0, 0};   // pieces on the board at the end, Sente and Gote
    std::vector<std::string> moves;   // filled only if requested
    std::string finalSfen;
};

// One game, both sides played by chooseMove. The rules are applied first (royals captured,
// repetition, no legal move), then the adjudication if it is on, then the move limit.
GameRecord playGame(uint64_t seed, const GameOptions& gopt, const PlayerOptions& opt, bool recordMoves);
// What the records say (CSV, replay): the end reason, and the winner as "sente", "gote", "draw"
// or, for a game stopped by the move limit, "none". The limit is not a rule, so the records keep
// it apart from the draws.
const char* endReasonName(const GameRecord& g);
const char* winnerName(const GameRecord& g);

// What training gets: the value of the finished game for Sente, +1 (Sente won), -1 (Gote won)
// or 0 (draw). A game stopped by the move limit counts as a draw here (decision R8), and so does
// a game ended by GameOptions::adjudicateBareRoyals. The record still tells them apart:
// endReasonName is "move_limit" and winnerName is "none" for the first.
int trainingValue(const GameRecord& g);
// The same for the side given.
inline int trainingValue(const GameRecord& g, Side side) { return side == SENTE ? trainingValue(g) : -trainingValue(g); }

int selfplayMain(int argc, char** argv);   // the experiment (selfplay.cpp)

}  // namespace tk
