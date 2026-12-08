// Text tools on top of the engine core: the formats of golden/README.md, the checker for golden/,
// the random player and the self-play experiment.
#pragma once

#include "taikyoku.h"

#include <cstdio>
#include <iosfwd>
#include <string>
#include <vector>

namespace tk {

// The block `taikyoku golden` prints for one SFEN line: sfen, check, moves, one line per legal move.
std::vector<std::string> goldenBlock(const std::string& sfenLine);
// sfen, aliases, one line per valid string that is not canonical.
std::vector<std::string> stringsBlock(const std::string& sfenLine);
// lines[0] is an SFEN, the rest are move strings: start, status, one line per ply, final.
std::vector<std::string> gameBlock(const std::vector<std::string>& lines);

struct VerifyResult {
    long positions = 0, moves = 0, aliases = 0, rejects = 0, games = 0, plies = 0, sfens = 0, perfts = 0;
    long mismatches = 0;
};
// Checks a file in one of the formats of golden/ against the engine. Reports mismatches to `err`.
VerifyResult verifyGolden(std::istream& in, int maxPerftDepth, std::FILE* err);

// ---------------------------------------------------------------- random player (player.cpp)

enum class Choice { WinIn1, WinIn3, Random };

struct PlayerOptions {
    bool mate = true;          // play a win in 1 or a win in 3 when there is one
    bool avoidLoss = false;    // avoid moves after which the opponent has a win in 1, if another move exists
    double captureBias = 0.0;  // probability of choosing among capturing moves only (position sampling)
};

// Chooses a move for the side to move of `game`. `legal` must be its legal moves and not empty.
int chooseMove(Game& game, const MoveList& legal, Rng& rng, const PlayerOptions& opt, Choice* how = nullptr);

struct GameRecord {
    uint64_t seed = 0;
    int plies = 0;
    Status status;
    bool hitLimit = false;
    long win1 = 0, win3 = 0;      // moves chosen as a win in 1 / a win in 3
    long legalMoves = 0;          // summed over the plies played
    double seconds = 0;
    int piecesLeft[2] = {0, 0};   // pieces on the board at the end, Sente and Gote
    std::vector<std::string> moves;   // filled only if requested
    std::string finalSfen;
};

// One game from the initial position, both sides played by chooseMove.
GameRecord playGame(uint64_t seed, int limit, const PlayerOptions& opt, bool recordMoves);
const char* endReasonName(const GameRecord& g);
const char* winnerName(const GameRecord& g);

int selfplayMain(int argc, char** argv);   // the experiment (selfplay.cpp)

}  // namespace tk
