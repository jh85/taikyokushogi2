// The self-play and match worker (design 7.1): every thread steps many games together, so that the
// positions its searches need go to the network in one frame.
#pragma once

#include "records.h"
#include "tablebase.h"

#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace tkaz {

// ---------------------------------------------------------------- the network, as the worker sees it

class Evaluator {
public:
    virtual ~Evaluator() = default;
    // The network `network` on a batch of positions. values: three logits (win, draw, loss for the
    // mover) per position; logits: one per move, the positions one after the other. Returns "" or
    // what went wrong.
    virtual std::string evaluate(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<float>& values,
                                 std::vector<float>& logits) = 0;
    // The same with the nearness of a win (SearchParams::nearSlope, a test): near has two numbers per
    // position, for the mover and for the opponent; higher is nearer. An evaluator that has none
    // answers with zeros.
    virtual std::string evaluateNear(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<float>& values,
                                     std::vector<float>& logits, std::vector<float>& near) {
        near.assign(batch.size() * 2, 0.0f);
        return evaluate(network, batch, values, logits);
    }
};
using EvaluatorFactory = std::function<std::unique_ptr<Evaluator>(std::string& error)>;   // one per thread

// Stand-ins for tests and for measuring the worker alone. "uniform": all logits 0. "hash": logits
// that depend on the position only, in a fixed pseudo-random way (and so does its nearness of a win).
EvaluatorFactory standInEvaluator(const std::string& name);

// The frame of a request (az/python/tkaz/wire.py). near: one that asks for the nearness of a win too.
void packRequest(uint32_t network, const std::vector<const Encoded*>& batch, std::vector<uint8_t>& out, bool near = false);
// The checksum of the piece values in the handshake: FNV-1a over the table of tkaz_value_table.
uint32_t valueChecksum(const PieceValues& v);
// A connection to the server. `address`: host:port.
EvaluatorFactory socketEvaluator(const std::string& address, const PieceValues& values);

// ---------------------------------------------------------------- jobs

// One episode to play.
struct Job {
    uint32_t id = 0;
    uint32_t archiveId = 0;      // of the start position; kept in the record
    uint8_t startKind = 0;       // the trainer's code for the kind of start position; kept in the record
    uint8_t senteAgent = 0;      // the agent that plays Sente: 0 or 1
    uint32_t horizon = 0;        // plies the episode may last; 0: to the end of the game
    std::string sfen;            // empty: the initial position
    Context ctx;                 // of the start position: plies played, plies since the last capture or
                                 // promotion, the move before it if known
};
// A job file has one job per line:
//   id archiveId startKind senteAgent horizon ply sinceIrreversible last sfen
// last: "-" or from:to or from:to:square,square,... (the squares the move emptied), in square names;
// sfen: an SFEN (it has spaces) or "startpos". Lines that start with # are skipped.
std::string jobLine(const Job& job);
std::string readJobs(const std::string& path, std::vector<Job>& out);

// ---------------------------------------------------------------- the run

struct WorkerOptions {
    AgentSpec agent[2];
    int moveLimit = kDefaultMoveLimit;   // the rule-level limit, in plies of the whole game
    // Training option, off by default, not a rule: stop an episode when each side has exactly one royal
    // and no other piece, with the exact value of the bare-royal table as its result. It needs the table.
    bool endAtBareRoyals = false;
    const BareRoyalTable* bareRoyalTable = nullptr;
    // A truncated episode ends with a full search of its last position (not played), so that the
    // record has a value to bootstrap from.
    bool finalSearch = true;
    // Training options for the opening of self-play (az/REPORT_restart.md, 29.3), off by default, for the
    // episodes that start from the initial position only; the plies are those of the game.
    // openGumbel: the scale of the noise at the root in the plies before openGumbelPlies (after them
    // the agent's own). openPriorPlies: the plies before it are drawn from the network's prior without
    // a search (no simulations, noise 1, recorded as fast searches without detail).
    float openGumbel = 0;
    int openGumbelPlies = 0, openPriorPlies = 0;
    // A measurement: a ply at which the mover had a move that completes a fourth occurrence gets kPlyCouldRepeat.
    bool markRepetition = false;
    bool recordFastDetail = false;       // also keep logits and visited moves of the fast searches
    // For the measurement SearchParams::evenVisits: a CSV file with a line for every sampled move of
    // every search that has a trace. Empty: none.
    std::string tracePath;
    int threads = 1;
    int slots = 16;                      // games stepped together by a thread
    uint64_t seed = 1;
    std::string recordPrefix;            // records go to <prefix>-<thread>.tkg; empty: none are written
};

struct GameSummary {
    uint32_t job = 0;
    uint8_t senteAgent = 0;
    EpisodeEnd end = EpisodeEnd::None;
    int winner = -1;                     // 0 Sente, 1 Gote, -1 nobody
    uint32_t plies = 0;
    uint32_t searches = 0, full = 0;
    uint32_t byKind[5] = {0, 0, 0, 0, 0};   // RootKind of the searches
    uint32_t rootTested = 0, rootFired = 0;
    uint64_t evaluations = 0;
};

struct WorkerTotals {
    double seconds = 0;
    uint64_t games = 0, plies = 0, searches = 0, evaluations = 0, frames = 0, rootTested = 0, rootFired = 0;
};

// Plays the jobs. summaries[i] is the game of jobs[i]. Returns "" or what went wrong.
std::string runWorker(const WorkerOptions& opt, const PieceValues& values, const std::vector<Job>& jobs,
                      const EvaluatorFactory& makeEvaluator, std::vector<GameSummary>& summaries, WorkerTotals* totals = nullptr);

}  // namespace tkaz
