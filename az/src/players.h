// Players that need no network: the engine's two random players and the baseline player.
#pragma once

#include "tools.h"
#include "values.h"

#include <memory>
#include <string>
#include <vector>

namespace tkaz {

class Player {
public:
    virtual ~Player() = default;
    // Index of the chosen move. `legal` is the legal move list of game.pos and is not empty.
    virtual int choose(Game& game, const MoveList& legal, Rng& rng) = 0;
};

// "random": uniform, with the mate checker (win in 1, win in 3). "avoid": the same, and it avoids
// moves after which the opponent has a win in 1. "nomate": uniform. "baseline": see below.
// Returns null for an unknown name. `values` is needed by "baseline" only and must outlive the player.
std::unique_ptr<Player> makePlayer(const std::string& name, const PieceValues* values);

// The baseline player: one ply, the engine's exact knowledge and the piece values, no network.
//   1. A win in 1 or a win in 3 is played (the mate checker of the random players).
//   2. Otherwise every legal move gets a score
//        gain - loss
//      gain: the value of the enemy pieces it captures, minus the value of its own pieces it captures
//            (a range capture takes both), plus the value gained by promoting;
//      loss: the largest of
//            - the moved piece, if the opponent can capture it on its destination after the move:
//              all of its value if no other piece of the mover could recapture there, else its
//              value less that of the cheapest attacker (nothing if that is not positive);
//            - the same for the most exposed other piece of the mover, by the attacks and defences
//              of the position before the move;
//            - a royal, if the opponent can capture one after the move (RoyalWatch); the last-royal
//              value if it can capture all of them.
//   3. It plays one of the moves with the best score, chosen uniformly.
// One ply and no exchange search: it does not see that a capture opens a line, and it counts a
// defender only if that piece could capture on the square as the board stands after the move.
struct BaselineInfo {
    bool mate = false;          // step 1 chose the move
    float best = 0;             // the best score
    int candidates = 0;         // number of moves with it
};

class BaselinePlayer : public Player {
public:
    explicit BaselinePlayer(const PieceValues& values) : v_(values) {}
    int choose(Game& game, const MoveList& legal, Rng& rng) override { return choose(game, legal, rng, nullptr); }
    int choose(Game& game, const MoveList& legal, Rng& rng, BaselineInfo* info);
    // The scores of step 2 for every legal move (the mate checker is not asked).
    void score(Position& pos, const MoveList& legal, std::vector<float>& out);
    // The moves of step 2 with the best score (indices into `legal`): the player plays one of them
    // at random. Returns the best score.
    float bestSet(Position& pos, const MoveList& legal, std::vector<uint32_t>& out);

private:
    const PieceValues& v_;
    MoveList opp_;
    std::vector<Defence> defMine_;
    std::vector<float> scores_;
    std::vector<uint32_t> bestMoves_;
    RoyalWatch watch_;
};

// ---------------------------------------------------------------- games between two players

struct RoyalCapture {
    int ply;          // the ply that captured it, counted from 1
    Side by;
    int left;         // royals the other side has left
};

struct MatchRecord {
    uint64_t seed = 0;
    int plies = 0;
    Status status;
    bool hitLimit = false;
    std::vector<RoyalCapture> royalCaptures;
    int piecesLeft[2] = {0, 0};
    double seconds = 0;
    std::string startSfen, finalSfen;
    std::vector<std::string> moves;   // filled only if requested
    // +1 Sente won, -1 Gote won, 0 draw or move limit
    int result() const { return hitLimit ? 0 : status.winner == SENTE ? 1 : status.winner == GOTE ? -1 : 0; }
    const char* endReason() const;
};

// One game from `start` (the initial position if empty). The rules end it, or the move limit.
MatchRecord playMatchGame(uint64_t seed, Player& sente, Player& gote, int limit, bool recordMoves,
                          const std::string& startSfen = std::string());

}  // namespace tkaz
