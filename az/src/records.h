// Game records of self-play and matches (design 7.3): what the trainer needs to rebuild its targets,
// and enough to replay the game. az/python/tkaz/records.py reads the same bytes.
//
// A file is the magic and then game records, each: its size (u32), a GameHeader, the two SFEN strings,
// plyCount PlyRecords, and the pool (pooled variable parts of the plies).
// The pool part of a ply, at its `pool` offset: the squares its move empties (u16 each, ncap of them),
// then, if it has the detail flag, a DetailHeader, one f16 logit per legal move in the encoder's sorted
// order (-inf: no prior, a proven loss by the royal-safety pass), and the VisitRecords.
// Values are W/D/L for the side to move of the ply, as f16.
#pragma once

#include "search.h"

#include <cstdio>
#include <string>
#include <vector>

namespace tkaz {

uint16_t toHalf(float x);
float fromHalf(uint16_t h);

// How an episode ended. 1 to 6 are the engine's EndReason; the others are not results of the game.
enum class EpisodeEnd : uint8_t {
    None = 0,
    RoyalsCaptured = 1,
    RepetitionDraw = 2,
    MutualPerpetualDraw = 3,
    PerpetualCheck = 4,
    NoLegalMove = 5,
    MoveLimit = 6,       // the rule-level limit of the whole game: no winner
    Truncated = 7,       // the episode reached its horizon; the game was not over
    BareRoyals = 8       // stopped with one royal a side and nothing else, the winner by the bare-royal table:
                         // a training option, not a rule
};
const char* episodeEndName(EpisodeEnd e);

enum class AgentKind : uint8_t { Search = 0, Baseline = 1, Random = 2, Avoid = 3, NoMate = 4 };

// One side's player. Search: the network with the Gumbel search; a ply is searched with `params`
// with probability fullProb, else with fastM and fastN in their place (playout cap randomisation).
// params.n = 0 plays the policy alone.
struct AgentSpec {
    AgentKind kind = AgentKind::Search;
    uint32_t network = 0;
    SearchParams params;
    int fastM = 4, fastN = 8;
    float fullProb = 1;
};
// "net", "net:3" (network id), "policy", "policy:3", "baseline", "random", "avoid", "nomate".
// Changes kind, network and params.n only. Returns false for anything else.
bool parseAgent(const std::string& text, AgentSpec& out);

#pragma pack(push, 1)
struct AgentRecord {
    uint8_t kind;                // AgentKind
    uint8_t rootTest, sampleFromImproved, rootWins;
    uint32_t network;
    uint16_t m, n, fastM, fastN;
    float fullProb, cVisit, cScale, gumbelScale;
    // The aids. materialScale is written negative when the material of that aid counted every royal at
    // its ordinary value (SearchParams::materialFlat).
    float priorBoost, materialBlend, materialScale, rootPriorTemp;
};

struct GameHeader {
    uint32_t size;               // of this header and the two strings
    uint32_t plyCount;
    uint32_t poolBytes;
    uint64_t seed;               // of the run
    uint32_t job;                // id of the job
    uint32_t archiveId;          // of the start position, from the job
    uint8_t startKind;           // from the job: the trainer's code for the kind of start position
    uint8_t senteAgent;          // the agent that played Sente: 0 or 1
    uint8_t end;                 // EpisodeEnd
    int8_t winner;               // 0 Sente, 1 Gote, -1 nobody. After a stop at bare royals: by the table
    uint32_t startPly;           // plies of the whole game before the start position
    uint32_t horizon;            // plies the episode may last; 0: no bound
    uint32_t moveLimit;          // the rule-level limit, in plies of the whole game
    uint16_t startSinceIrreversible;
    uint8_t flags;               // kGame...
    uint8_t lastKnown;           // the move before the start position (engine squares), if known
    uint8_t lastNcap;
    uint8_t flags2;              // kGame2... (0 in the records before 2026-12-31)
    uint16_t lastFrom, lastTo;
    uint16_t lastCaptured[36];
    AgentRecord agent[2];
    uint16_t startSfenBytes, finalSfenBytes;
};
constexpr uint8_t kGameBareRoyalsEnd = 1;    // the option was on
constexpr uint8_t kGameFastDetail = 2;       // the detail of fast searches was recorded too
constexpr uint8_t kGameFinalSearch = 4;      // a truncated episode ends with a search of its last position
constexpr uint8_t kGameNearBonus = 8;        // an agent searched with the bonus for the nearer win (SearchParams::nearSlope)
// With kGameNearBonus: the detail of a search ends with two half floats for every visited move, in the
// order of the VisitRecords: the nearness of a win after the move (NaN: the position has none) and
// the bonus its value had at its last ranking. From them the policy target can be built with the
// bonus or without. (The records of the first test of the bonus have kGameNearBonus without this.)
constexpr uint8_t kGameNearDetail = 16;
// An agent searched with SearchParams::repetition 1 or more (the claim of a fourth occurrence), 2 (a
// position that has occurred before counts as its fourth occurrence in the tree).
constexpr uint8_t kGameRepetitionClaim = 32, kGameRepetitionSeen = 64;
// GameHeader::flags2. The opening of an episode from the initial position was played otherwise
// (WorkerOptions::openGumbel, openPrior; its plies have kPlyOpening); an agent searched with
// SearchParams::repetitionCost.
constexpr uint8_t kGame2OpenNoise = 1, kGame2OpenPrior = 2, kGame2RepetitionCost = 4;

struct PlyRecord {
    uint16_t from, to, mid[3];   // the move, as the engine's Move (engine squares)
    uint8_t nLand, promote, ncap;
    uint8_t kind;                // RootKind of the search; kPlyEngine: an engine player's move
    uint8_t flags;               // kPly...
    uint16_t sorted;             // index of the move in the encoder's sorted list; 0xFFFF: not known
    uint16_t engineIndex;        // index in the engine's legal list
    uint16_t legal;              // number of legal moves
    uint16_t raw[3];             // the network's value of the position
    uint16_t played[3];          // the search's value of the move played
    uint16_t mix[3];             // the search's value of the position (v_mix)
    uint32_t pool;
};
constexpr uint8_t kPlyEngine = 16;
constexpr uint8_t kPlyFull = 1;              // searched with the full settings
constexpr uint8_t kPlyDetail = 2;            // logits and visited moves are in the pool
constexpr uint8_t kPlyOpening = 8;           // played with the settings of the opening (WorkerOptions::openGumbel, openPrior)
// A measurement (WorkerOptions::markRepetition): the mover had a legal move that completes a fourth occurrence.
constexpr uint8_t kPlyCouldRepeat = 32;
constexpr uint8_t kPlyNoMove = 4;            // no move was played: the search of the last position

struct DetailHeader {
    uint16_t visited;            // VisitRecords that follow the logits
    uint16_t unsafe;             // moves without prior
    uint8_t rootTested, rootFired;
};
struct VisitRecord {
    uint16_t move;               // sorted index
    uint16_t visits;
    uint16_t q[3];
    uint8_t provenLoss;          // removed by the root test: no share of the improved policy
    uint8_t reserved;
};
#pragma pack(pop)

constexpr char kGameMagic[8] = {'T', 'K', 'G', 'A', 'M', 'E', '0', '1'};

// What a game starts from.
struct GameStart {
    uint64_t seed = 0;
    uint32_t job = 0, archiveId = 0;
    uint8_t startKind = 0, senteAgent = 0, flags = 0, flags2 = 0;
    uint32_t horizon = 0, moveLimit = 0;
    Context ctx;                 // of the start position
    std::string sfen;
    AgentSpec agent[2];
};

// Builds one game record.
class GameRecorder {
public:
    void begin(const GameStart& start);
    void markCouldRepeat() { if (!plies_.empty()) plies_.back().flags |= kPlyCouldRepeat; }
    void markOpening() { if (!plies_.empty()) plies_.back().flags |= kPlyOpening; }   // the ply just added
    void addSearch(const Move& m, const Sq* caps, const SearchResult& r, bool full, bool detail);
    void addEngine(const Move& m, const Sq* caps, int engineIndex, int legal);
    void addFinal(const SearchResult& r, bool full, bool detail);     // the search of the last position; no move
    void end(EpisodeEnd end, int winner, const std::string& finalSfen);
    // The finished record with its size in front.
    const std::vector<uint8_t>& bytes() const { return out_; }
    size_t plies() const { return plies_.size(); }

private:
    void values(PlyRecord& p, const SearchResult& r);
    void detail(PlyRecord& p, const SearchResult& r);
    GameHeader h_{};
    std::string startSfen_;
    std::vector<PlyRecord> plies_;
    std::vector<uint8_t> pool_, out_;
};

// A game record read back.
struct GameData {
    GameHeader h{};
    std::string startSfen, finalSfen;
    std::vector<PlyRecord> plies;
    std::vector<uint8_t> pool;
    // The move of a ply; its emptied squares go to `caps` (room for 255).
    Move move(size_t ply, Sq* caps) const;
    // The detail of a ply: the logits of its legal moves and the moves the search looked at, as the
    // search gave them (Search::improvedPolicy takes them). False if the ply has none.
    bool detail(size_t ply, std::vector<float>& logits, std::vector<RootMove>& moves, DetailHeader* header = nullptr) const;
};
// Writes the magic. Reads it: returns "" or what is wrong.
bool writeGameFileHeader(std::FILE* f);
std::string readGameFileHeader(std::FILE* f);
// Reads the next game. Returns 1, 0 at the end of the file, -1 with `error` set.
int readGame(std::FILE* f, GameData& out, std::string& error);
// The same from the bytes of one game record (without the size in front of it). Returns "" or what is wrong.
std::string parseGame(const uint8_t* data, size_t size, GameData& out);

// What a game says about one of its positions, for the trainer. Squares are engine squares.
struct ReplayLabels {
    uint32_t ply;                  // of the episode
    int8_t result;                 // of the episode for the mover: +1, -1, 0
    uint8_t end;                   // EpisodeEnd
    uint32_t pliesToEnd;
    // A royal of the mover / of the opponent is captured within the next H plies, for the two horizons
    // asked for: 0 no, 1 yes, 2 not known (the episode stopped, truncated or at bare royals, before H
    // more plies and none was captured until then).
    uint8_t moverLosesRoyal[2], oppLosesRoyal[2];
    // For each square: 0 empty, 1 the piece on it is still there (anywhere) after the fate horizon,
    // 2 it is captured within it, 3 not known (the episode stopped before, the piece alive).
    uint8_t fate[NSQ];
};
struct ReplayOptions {
    int royalHorizon[2] = {16, 64};
    int fateHorizon = 16;
    bool verify = false;           // also generate the legal moves of every ply and compare with the record
};
// Replays a game. For every ply in `plies` (ascending; a ply is the position before that move, and
// plyCount is the last position if a search of it was recorded) calls back with the position, its
// context and the labels. Checks the final SFEN. Returns "" or what is wrong.
struct ReplaySink {
    virtual ~ReplaySink() = default;
    virtual void position(size_t index, const Position& pos, const Context& ctx, const ReplayLabels& labels) = 0;
};
// The context after a move.
void advanceContext(Context& ctx, const Move& m, const Sq* caps);

std::string replayGame(const GameData& game, const std::vector<uint32_t>& plies, const ReplayOptions& opt, ReplaySink& sink);

}  // namespace tkaz
