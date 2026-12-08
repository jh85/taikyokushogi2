// The C interface of the encoder, for Python (ctypes): az/python/tkaz/lib.py.
#include "players.h"
#include "samples.h"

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
// 5 squares, 6 number of leap offsets.
int tkaz_info(int what) {
    switch (what) {
        case 0: return kTokens;
        case 1: return kDesc;
        case 2: return kPlanes;
        case 3: return kGlobals;
        case 4: return int(sizeof(Sample));
        case 5: return NSQ;
        case 6: return kLeaps;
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

}  // extern "C"
