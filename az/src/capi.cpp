// The C interface of the encoder, for Python (ctypes): az/python/tkaz/lib.py.
#include "audit.h"
#include "players.h"
#include "samples.h"
#include "worker.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <memory>
#include <string>
#include <thread>
#include <vector>

using namespace tkaz;

namespace {

PieceValues g_values;
bool g_ready = false;
std::string g_error;

struct Batch {
    int threads = 1;
    std::vector<Encoded> items;
};

}  // namespace

extern "C" {

// Loads the piece values. Returns 0, or 1 with tkaz_error() set.
int tkaz_init(const char* valuesPath) {
    initTables();
    g_error = g_values.load(valuesPath);
    g_ready = g_error.empty();
    return g_ready ? 0 : 1;
}

const char* tkaz_error() { return g_error.c_str(); }

// Sizes: 0 tokens, 1 descriptor features, 2 planes, 3 global features, 4 bytes of a sample record,
// 5 squares, 6 number of leap offsets; bytes of the parts of a game record: 7 header, 8 agent, 9 ply,
// 10 detail header, 11 visited move; 12 bytes of a PlyScan.
int tkaz_info(int what) {
    switch (what) {
        case 0: return kTokens;
        case 1: return kDesc;
        case 2: return kPlanes;
        case 3: return kGlobals;
        case 4: return int(sizeof(Sample));
        case 5: return NSQ;
        case 6: return kLeaps;
        case 7: return int(sizeof(GameHeader));
        case 8: return int(sizeof(AgentRecord));
        case 9: return int(sizeof(PlyRecord));
        case 10: return int(sizeof(DetailHeader));
        case 11: return int(sizeof(VisitRecord));
        case 12: return int(sizeof(PlyScan));
        default: return -1;
    }
}

void tkaz_descriptor_table(float* out) { descriptorTable(out); }

// kLeaps pairs (dx, dy) in the mover's frame.
void tkaz_leap_offsets(int8_t* out) { std::memcpy(out, leapOffsets(), size_t(kLeaps) * 2); }

// The value of every token (kTokens floats; a royal: its value while its side has another), then the
// last-royal value.
void tkaz_value_table(float* out) {
    out[0] = 0;
    for (int id = 1; id < kTokens; ++id) out[id] = g_values.of(Piece(id));
    out[kTokens] = g_values.lastRoyal;
}

// For every token: the token of the piece it promotes to, 0 if it cannot promote (kTokens int32).
void tkaz_promotion_table(int32_t* out) {
    out[0] = 0;
    for (int id = 1; id < kTokens; ++id) out[id] = g_info[Piece(id)].promotedId;
}

// Fills a sample record with the position of an SFEN. Returns 0, or 1 with tkaz_error() set.
int tkaz_sample_from_sfen(const char* sfen, void* sampleOut) {
    Sample s;
    g_error = sampleFromSfen(sfen, s);
    if (!g_error.empty()) return 1;
    std::memcpy(sampleOut, &s, sizeof(s));
    return 0;
}

void* tkaz_batch_new(int threads) {
    Batch* b = new Batch;
    b->threads = threads < 1 ? 1 : threads;
    return b;
}

void tkaz_batch_free(void* h) { delete static_cast<Batch*>(h); }

// Encodes n sample records (at `samples`, `stride` bytes apart). Returns the number of moves of all
// positions together; *caps gets the number of (move, emptied square) pairs.
long tkaz_batch_encode(void* h, const void* samples, long n, long stride, long* caps) {
    Batch& b = *static_cast<Batch*>(h);
    b.items.resize(size_t(n));
    std::atomic<long> next{0};
    auto work = [&]() {
        Encoder enc(g_values);
        Position pos;
        Context ctx;
        Sample s;
        while (true) {
            const long i = next.fetch_add(1);
            if (i >= n) return;
            std::memcpy(&s, static_cast<const char*>(samples) + i * stride, sizeof(Sample));
            sampleToPosition(s, pos, ctx);
            enc.encode(pos, ctx, b.items[size_t(i)]);
        }
    };
    const int threads = int(std::min<long>(b.threads, n));
    if (threads <= 1) {
        work();
    } else {
        std::vector<std::thread> pool;
        for (int t = 0; t < threads; ++t) pool.emplace_back(work);
        for (std::thread& th : pool) th.join();
    }
    long moves = 0, pairs = 0;
    for (const Encoded& e : b.items) {
        moves += long(e.moves());
        pairs += long(e.capSq.size());
    }
    if (caps) *caps = pairs;
    return moves;
}

// The moves the baseline player scores best on each of n sample positions (its step 2: the mate
// checker is not asked), as indices of the encoder's sorted move list, ascending. begin gets n + 1
// offsets into out. Returns the number of indices of all positions together; if that is more
// than `cap`, nothing is written to out and the call is to be repeated with more room.
long tkaz_baseline_best(const void* samples, long n, long stride, int threads, int64_t* begin, int32_t* out, long cap) {
    std::vector<std::vector<int32_t>> sets{size_t(n)};
    std::atomic<long> next{0};
    auto work = [&]() {
        Encoder enc(g_values);
        BaselinePlayer player(g_values);
        Position pos;
        Context ctx;
        Sample s;
        MoveList legal;
        Encoded e;
        std::vector<uint32_t> best;
        std::vector<int32_t> sortedIndex;
        while (true) {
            const long i = next.fetch_add(1);
            if (i >= n) return;
            std::memcpy(&s, static_cast<const char*>(samples) + i * stride, sizeof(Sample));
            sampleToPosition(s, pos, ctx);
            generateLegal(pos, legal);
            if (legal.size() == 0) continue;
            enc.sortMoves(pos, legal, e);
            sortedIndex.resize(legal.size());
            for (size_t q = 0; q < legal.size(); ++q) sortedIndex[e.order[q]] = int32_t(q);
            player.bestSet(pos, legal, best);
            std::vector<int32_t>& set = sets[size_t(i)];
            for (uint32_t k : best) set.push_back(sortedIndex[k]);
            std::sort(set.begin(), set.end());
        }
    };
    const int count = int(std::min<long>(threads < 1 ? 1 : threads, n));
    std::vector<std::thread> pool;
    for (int t = 0; t < count; ++t) pool.emplace_back(work);
    for (std::thread& th : pool) th.join();
    long total = 0;
    for (long i = 0; i < n; ++i) {
        begin[i] = total;
        total += long(sets[size_t(i)].size());
    }
    begin[n] = total;
    if (total > cap) return total;
    for (long i = 0; i < n; ++i) std::memcpy(out + begin[i], sets[size_t(i)].data(), sets[size_t(i)].size() * sizeof(int32_t));
    return total;
}

// Copies the last batch out. board: n * 1296 uint16; planes: n * kPlanes * 1296 uint8; global:
// n * kGlobals float; moveBegin: n + 1 int64 (moves of position i are [moveBegin[i], moveBegin[i + 1]));
// per move: from, to (uint16; 1296 for a returning move), flags, ncap, royalsCaptured, royalsAfter
// (uint8), order (uint16: index in the engine's list); per pair: capMove (int64, index into the
// moves of the whole batch), capSq (uint16). A null pointer skips that array.
void tkaz_batch_fetch(void* h, uint16_t* board, uint8_t* planes, float* global, int64_t* moveBegin, uint16_t* from,
                      uint16_t* to, uint8_t* flags, uint8_t* ncap, uint8_t* royalsCaptured, uint8_t* royalsAfter,
                      uint16_t* order, int64_t* capMove, uint16_t* capSq) {
    const Batch& b = *static_cast<Batch*>(h);
    int64_t m = 0, c = 0;
    for (size_t i = 0; i < b.items.size(); ++i) {
        const Encoded& e = b.items[i];
        const size_t n = e.moves();
        if (board) std::memcpy(board + i * NSQ, e.board, sizeof(e.board));
        if (planes) std::memcpy(planes + i * size_t(kPlanes) * NSQ, e.planes, sizeof(e.planes));
        if (global) std::memcpy(global + i * kGlobals, e.global, sizeof(e.global));
        if (moveBegin) moveBegin[i] = m;
        if (from) std::memcpy(from + m, e.from.data(), n * 2);
        if (to) std::memcpy(to + m, e.to.data(), n * 2);
        if (flags) std::memcpy(flags + m, e.flags.data(), n);
        if (ncap) std::memcpy(ncap + m, e.ncap.data(), n);
        if (royalsCaptured) std::memcpy(royalsCaptured + m, e.royalsCaptured.data(), n);
        if (royalsAfter) std::memcpy(royalsAfter + m, e.royalsAfter.data(), n);
        if (order) std::memcpy(order + m, e.order.data(), n * 2);
        for (size_t k = 0; k < e.capSq.size(); ++k) {
            if (capMove) capMove[c] = m + e.capMove[k];
            if (capSq) capSq[c] = e.capSq[k];
            ++c;
        }
        m += int64_t(n);
    }
    if (moveBegin) moveBegin[b.items.size()] = m;
}

// ---------------------------------------------------------------- the server protocol

// The checksum of the piece values that the handshake compares.
uint32_t tkaz_value_checksum() { return valueChecksum(g_values); }

// The last batch as a request frame, as the worker sends it. Returns its size; if that is more than
// `cap`, nothing is written.
long tkaz_batch_pack(void* h, uint32_t network, uint8_t* out, long cap) {
    const Batch& b = *static_cast<Batch*>(h);
    std::vector<const Encoded*> items;
    for (const Encoded& e : b.items) items.push_back(&e);
    std::vector<uint8_t> frame;
    packRequest(network, items, frame);
    if (long(frame.size()) <= cap) std::memcpy(out, frame.data(), frame.size());
    return long(frame.size());
}

// ---------------------------------------------------------------- game records, for the trainer

namespace {

struct SampleSink : ReplaySink {
    const GameData* game = nullptr;
    Sample* samples = nullptr;
    uint8_t* royal = nullptr;
    uint8_t* fate = nullptr;
    Encoder enc{g_values};
    Encoded sorted;
    MoveList legal;
    void position(size_t index, const Position& pos, const Context& ctx, const ReplayLabels& l) override {
        Sample& s = samples[index];
        std::memset(&s, 0, sizeof(s));
        for (int i = 0; i < NSQ; ++i) s.board[i] = pos.board[i];
        s.stm = uint8_t(pos.stm);
        s.occurrences = uint8_t(ctx.occurrences);
        s.sinceIrreversible = uint16_t(std::min(ctx.sinceIrreversible, 65535));
        s.ply = uint32_t(ctx.ply);
        s.game = game->h.job;
        s.lastKnown = ctx.lastKnown;
        s.lastNcap = uint8_t(std::min<size_t>(ctx.lastCaptured.size(), 36));
        s.lastFrom = uint16_t(ctx.lastFrom);
        s.lastTo = uint16_t(ctx.lastTo);
        for (int k = 0; k < s.lastNcap; ++k) s.lastCaptured[k] = uint16_t(ctx.lastCaptured[size_t(k)]);
        s.result = l.result;
        s.endKind = l.end;
        s.pliesToEnd = l.pliesToEnd;
        s.played = -1;
        for (int16_t& m : s.win3Moves) m = -1;
        if (l.ply < game->plies.size()) {
            const PlyRecord& p = game->plies[l.ply];
            s.legal = p.legal;
            if (p.sorted != 0xFFFF) {
                s.played = int16_t(p.sorted);
            } else if (!(p.flags & kPlyNoMove)) {
                // an engine player's move: its place in the encoder's order
                generateLegal(pos, legal);
                enc.sortMoves(pos, legal, sorted);
                for (size_t q = 0; q < sorted.order.size(); ++q)
                    if (sorted.order[q] == p.engineIndex) s.played = int16_t(q);
            }
        }
        if (royal) {
            royal[index * 4 + 0] = l.moverLosesRoyal[0];
            royal[index * 4 + 1] = l.moverLosesRoyal[1];
            royal[index * 4 + 2] = l.oppLosesRoyal[0];
            royal[index * 4 + 3] = l.oppLosesRoyal[1];
        }
        if (fate) std::memcpy(fate + index * NSQ, l.fate, NSQ);
    }
};

}  // namespace

// Replays one game record (its bytes without the size in front) and gives the positions before the
// plies asked for (ascending; the number of plies played is the last position), as sample records
// that tkaz_batch_encode takes. In a sample: result (of the episode for the mover), endKind (the
// EpisodeEnd of the record), pliesToEnd, played (sorted index; -1 if not known), legal, game (job id);
// the other label fields are 0. royal: n * 4 bytes (a royal of the mover captured within the two
// horizons, then of the opponent: 0 no, 1 yes, 2 not known); fate: n * 1296 bytes (0 empty, 1 the
// piece is not captured within the horizon, 2 it is, 3 not known). Null pointers skip them.
// With verify the legal moves of every ply are generated and compared with the record.
// Returns 0, or 1 with tkaz_error() set.
int tkaz_replay(const uint8_t* record, long size, const uint32_t* plies, long n, int royalHorizon1, int royalHorizon2, int fateHorizon,
                int verify, void* samplesOut, uint8_t* royalOut, uint8_t* fateOut) {
    GameData g;
    g_error = parseGame(record, size_t(size), g);
    if (!g_error.empty()) return 1;
    ReplayOptions opt;
    opt.royalHorizon[0] = royalHorizon1;
    opt.royalHorizon[1] = royalHorizon2;
    opt.fateHorizon = fateHorizon;
    opt.verify = verify != 0;
    SampleSink sink;
    sink.game = &g;
    sink.samples = static_cast<Sample*>(samplesOut);
    sink.royal = royalOut;
    sink.fate = fateOut;
    g_error = replayGame(g, std::vector<uint32_t>(plies, plies + n), opt, sink);
    return g_error.empty() ? 0 : 1;
}

// What a game record says about every ply (src/audit.h): one PlyScan per move, `cap` of them at most.
// royalAudit: the royal audit; captureEvery: the capture audit on every k-th ply (0: never).
// Returns the number of moves of the record (nothing is written if that is more than `cap`), or -1 with
// tkaz_error() set. It may be called from several threads at once, but then the error text is not reliable.
long tkaz_scan(const uint8_t* record, long size, int royalAudit, int captureEvery, void* out, long cap) {
    GameData g;
    std::string err = parseGame(record, size_t(size), g);
    std::vector<PlyScan> scan;
    if (err.empty()) {
        ScanOptions opt;
        opt.royalAudit = royalAudit != 0;
        opt.captureEvery = captureEvery;
        err = scanGame(g, g_values, opt, scan);
    }
    if (!err.empty()) {
        g_error = err;
        return -1;
    }
    if (long(scan.size()) <= cap && !scan.empty()) std::memcpy(out, scan.data(), scan.size() * sizeof(PlyScan));
    return long(scan.size());
}

// The value of the bare-royal table for the positions of n sample records: 0 draw, +n the mover wins in
// n plies, -n it loses; 32767 if the table does not cover the position. Returns 0, or 1 with tkaz_error()
// set if the table cannot be loaded.
int tkaz_bare_royals(const char* tablePath, const void* samples, long n, long stride, int16_t* out) {
    static BareRoyalTable table;
    static std::string loadedPath;
    if (loadedPath != tablePath) {
        std::string err;
        if (!table.load(tablePath, &err)) {
            g_error = err;
            return 1;
        }
        loadedPath = tablePath;
    }
    Position pos;
    Context ctx;
    Sample s;
    for (long i = 0; i < n; ++i) {
        std::memcpy(&s, static_cast<const char*>(samples) + i * stride, sizeof(Sample));
        sampleToPosition(s, pos, ctx);
        int value = 0;
        out[i] = table.probe(pos, value) ? int16_t(value) : int16_t(32767);
    }
    return 0;
}

// The line of a job file that starts an episode from the position of a sample record, with its ply
// counters and last move (src/worker.h). Returns its length; if that is not less than `cap`, nothing is
// written.
long tkaz_sample_job(const void* sample, uint32_t id, uint32_t archiveId, int startKind, int senteAgent, uint32_t horizon, char* out,
                     long cap) {
    Sample s;
    std::memcpy(&s, sample, sizeof(s));
    Position pos;
    Job job;
    sampleToPosition(s, pos, job.ctx);
    job.id = id;
    job.archiveId = archiveId;
    job.startKind = uint8_t(startKind);
    job.senteAgent = uint8_t(senteAgent);
    job.horizon = horizon;
    job.sfen = toSfen(pos, job.ctx.ply + 1);
    const std::string line = jobLine(job);
    if (long(line.size()) < cap) std::memcpy(out, line.c_str(), line.size() + 1);
    return long(line.size());
}

// The position after a move: the sample record at `sample` with the move at index `sorted` of the encoder's
// sorted list made, its ply counters and last move carried over. The labels of the new record are zero, and
// the position counts as seen once. Returns 0, or 1 if the position has no such move.
int tkaz_sample_after(const void* sample, int sorted, void* out) {
    Sample s;
    std::memcpy(&s, sample, sizeof(s));
    Position pos;
    Context ctx;
    sampleToPosition(s, pos, ctx);
    Encoder enc(g_values);
    Encoded e;
    MoveList legal;
    generateLegal(pos, legal);
    enc.sortMoves(pos, legal, e);
    if (sorted < 0 || size_t(sorted) >= e.moves()) return 1;
    const Move m = legal[e.order[size_t(sorted)]];
    const std::vector<Sq> caps(legal.capsOf(m), legal.capsOf(m) + m.ncap);
    advanceContext(ctx, m, caps.data());
    Undo u;
    makeMove(pos, m, caps.data(), u);
    Sample o;
    std::memset(&o, 0, sizeof(o));
    for (int i = 0; i < NSQ; ++i) o.board[i] = pos.board[i];
    o.stm = uint8_t(pos.stm);
    o.occurrences = 1;
    o.sinceIrreversible = uint16_t(std::min(ctx.sinceIrreversible, 65535));
    o.ply = uint32_t(ctx.ply);
    o.game = s.game;
    o.lastKnown = 1;
    o.lastNcap = uint8_t(std::min<size_t>(caps.size(), 36));
    o.lastFrom = uint16_t(ctx.lastFrom);
    o.lastTo = uint16_t(ctx.lastTo);
    for (int k = 0; k < o.lastNcap; ++k) o.lastCaptured[k] = uint16_t(caps[size_t(k)]);
    o.played = -1;
    std::memcpy(out, &o, sizeof(o));
    return 0;
}

// The improved policy of a searched position, as the search computes it (Search::improvedPolicy).
// logits: one per legal move; raw: the network's value (3); the moves the search looked at: sorted
// index, visits, value (3 each), removed by the root test. pi gets `legal` numbers, mix 3.
void tkaz_improved_policy(const float* logits, long legal, const float* raw, const uint16_t* move, const uint16_t* visits, const float* q,
                          const uint8_t* provenLoss, long count, float cVisit, float cScale, float* pi, float* mix) {
    const std::vector<float> l(logits, logits + legal);
    std::vector<RootMove> moves{size_t(count)};
    for (long i = 0; i < count; ++i) {
        moves[size_t(i)].move = move[i];
        moves[size_t(i)].visits = visits[i];
        moves[size_t(i)].q = Wdl{q[3 * i], q[3 * i + 1], q[3 * i + 2]};
        moves[size_t(i)].provenLoss = provenLoss[i] != 0;
    }
    std::vector<float> out;
    Wdl m;
    Search::improvedPolicy(l, Wdl{raw[0], raw[1], raw[2]}, moves, cVisit, cScale, out, &m);
    std::memcpy(pi, out.data(), size_t(legal) * sizeof(float));
    mix[0] = m.w;
    mix[1] = m.d;
    mix[2] = m.l;
}

}  // extern "C"
