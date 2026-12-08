// The bare-royal endgame table: generation by retrograde analysis, check, file. See tablebase.h.
#include "tablebase.h"

#include <atomic>
#include <bit>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>

namespace tk {

namespace {

const char kMagic[9] = "TKBRTB01";
constexpr size_t kHeaderSize = 64;

uint64_t fnv1a(const uint8_t* p, size_t n) {
    uint64_t h = 0xCBF29CE484222325ULL;
    for (size_t i = 0; i < n; ++i) h = (h ^ p[i]) * 0x100000001B3ULL;
    return h;
}

void putLe(uint8_t* p, uint64_t v, int bytes) {
    for (int i = 0; i < bytes; ++i) p[i] = uint8_t(v >> (8 * i));
}

uint64_t getLe(const uint8_t* p, int bytes) {
    uint64_t v = 0;
    for (int i = 0; i < bytes; ++i) v |= uint64_t(p[i]) << (8 * i);
    return v;
}

// Runs fn(unit) for unit = 0 .. units - 1 on `threads` threads.
template <class Fn>
void parallelUnits(int units, int threads, Fn fn) {
    std::atomic<int> next{0};
    auto worker = [&]() {
        for (int u; (u = next.fetch_add(1)) < units;) fn(u);
    };
    std::vector<std::thread> pool;
    for (int t = 1; t < threads; ++t) pool.emplace_back(worker);
    worker();
    for (auto& t : pool) t.join();
}

double since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

}  // namespace

int BareRoyalTable::classOf(Piece p) {
    if (p == 0 || p >= NPIECE || !g_info[p].royal) return -1;
    const PieceInfo& pi = g_info[p];
    if (pi.nSlide == 8 && pi.slideLim[0] == 2) return KingLike;
    return pi.canPromote ? CrownPrince : PromotedElephant;
}

Piece BareRoyalTable::representative(int cls, Side side) {
    static const char* const tokens[kClasses][2] = {{"KI", "ki"}, {"CP", "cp"}, {"+DE", "+de"}};
    return pieceFromToken(tokens[cls][side]);
}

const char* BareRoyalTable::className(int cls) {
    static const char* const names[kClasses] = {"King-like (KI, +CP)", "Crown prince CP", "promoted Drunk elephant +DE"};
    return names[cls];
}

BareRoyalTable::Key BareRoyalTable::keyOf(size_t index) {
    Key k;
    k.stm = Side(index & 1);
    index >>= 1;
    k.gote = Sq(index % NSQ);
    index /= NSQ;
    k.sente = Sq(index % NSQ);
    index /= NSQ;
    k.clsGote = int(index % kClasses);
    k.clsSente = int(index / kClasses);
    return k;
}

bool BareRoyalTable::indexOf(const Position& pos, size_t& index) {
    if (pos.pieces[SENTE] != 1 || pos.pieces[GOTE] != 1 || pos.royals[SENTE] != 1 || pos.royals[GOTE] != 1) return false;
    Sq sq[2] = {0, 0};
    for (int side = 0; side < 2; ++side)
        for (int y = 0; y < N; ++y)
            if (pos.royalOcc[side][y]) sq[side] = makeSq(std::countr_zero(pos.royalOcc[side][y]), y);
    index = BareRoyalTable::index(classOf(pos.board[sq[SENTE]]), classOf(pos.board[sq[GOTE]]), sq[SENTE], sq[GOTE], pos.stm);
    return true;
}

void BareRoyalTable::setPosition(size_t index, Position& pos) {
    const Key k = keyOf(index);
    pos.clear();
    pos.put(k.sente, representative(k.clsSente, SENTE));
    pos.put(k.gote, representative(k.clsGote, GOTE));
    pos.stm = k.stm;
    pos.hash = pos.computeHash();
}

bool BareRoyalTable::probe(const Position& pos, int& value) const {
    size_t idx;
    if (!loaded() || !indexOf(pos, idx)) return false;
    value = valueOf(data_[idx]);
    return true;
}

// ---------------------------------------------------------------- generation

// Pass n = 1, 2, 3, ... looks at every position that has no value yet and gives it the value n
// if it has earned it:
//   n = 1     the side to move can capture the other royal;
//   n odd     one of its moves leads to a position with the value n - 1 (the other side, to move
//             there, loses in n - 1);
//   n even    every one of its moves leads to a position that the other side wins; then the
//             longest of those wins is n - 1, or the value would have been given in an earlier pass.
// A pass that gives no value ends the analysis: no later pass could give one. What is left is a draw.
// A pass only writes the value n and only reads values below n, so the threads do not disturb
// each other.
void BareRoyalTable::generate(int threads, std::FILE* log) {
    const auto t0 = std::chrono::steady_clock::now();
    std::unique_ptr<std::atomic<uint8_t>[]> v(new std::atomic<uint8_t>[kEntries]);
    for (size_t i = 0; i < kEntries; ++i) {
        const Key k = keyOf(i);
        v[i].store(k.sente == k.gote ? kNone : kDraw, std::memory_order_relaxed);
    }
    Piece rep[kClasses][2];
    int promotedClass[kClasses][2];
    for (int c = 0; c < kClasses; ++c)
        for (int s = 0; s < 2; ++s) {
            rep[c][s] = representative(c, Side(s));
            const Piece promoted = g_info[rep[c][s]].promotedId;
            promotedClass[c][s] = promoted ? classOf(promoted) : -1;
        }
    const int units = kClasses * kClasses * NSQ;
    maxDtm_ = 0;
    for (int n = 1;; ++n) {
        if (n > kMaxDtm) {
            std::fprintf(stderr, "tablebase: a distance does not fit in one byte\n");
            std::abort();
        }
        std::atomic<uint64_t> added{0};
        parallelUnits(units, threads, [&](int unit) {
            const int cs = unit / (kClasses * NSQ), cg = unit / NSQ % kClasses;
            const Sq sente = Sq(unit % NSQ);
            const int cls[2] = {cs, cg};
            Position pos;
            MoveList legal;
            uint64_t mine = 0;
            pos.put(sente, rep[cs][SENTE]);
            for (int g = 0; g < NSQ; ++g) {
                const Sq gote = Sq(g);
                if (gote == sente) continue;
                pos.put(gote, rep[cg][GOTE]);
                for (int s = 0; s < 2; ++s) {
                    const size_t idx = index(cs, cg, sente, gote, Side(s));
                    if (v[idx].load(std::memory_order_relaxed) != kDraw) continue;
                    pos.stm = Side(s);
                    generateLegal(pos, legal);
                    if (legal.size() == 0) {
                        std::fprintf(stderr, "tablebase: a royal without a move\n");
                        std::abort();
                    }
                    bool earned = (n & 1) == 0;
                    for (size_t i = 0; i < legal.size(); ++i) {
                        const Move& m = legal[i];
                        if (m.ncap) {   // the only piece to capture is the other royal
                            earned = n == 1;
                            break;
                        }
                        if (n == 1) continue;
                        const int c = m.promote ? promotedClass[cls[s]][s] : cls[s];
                        const size_t child = s == SENTE ? index(c, cg, m.to, gote, GOTE) : index(cs, c, sente, m.to, SENTE);
                        const uint8_t w = v[child].load(std::memory_order_relaxed);
                        if (n & 1) {
                            if (w == n - 1) {
                                earned = true;
                                break;
                            }
                        } else if (!(w & 1) || w >= n) {   // not a win for the other side that was known before this pass
                            earned = false;
                            break;
                        }
                    }
                    if (earned) {
                        v[idx].store(uint8_t(n), std::memory_order_relaxed);
                        ++mine;
                    }
                }
                pos.remove(gote);
            }
            added += mine;
        });
        if (log) std::fprintf(log, "pass %d: %llu positions, %.1f s\n", n, (unsigned long long)added.load(), since(t0));
        if (added == 0) break;
        maxDtm_ = n;
    }
    data_.resize(kEntries);
    for (size_t i = 0; i < kEntries; ++i) data_[i] = v[i].load(std::memory_order_relaxed);
}

// ---------------------------------------------------------------- check

namespace {

// The SFEN of an entry, written from the key alone.
std::string sfenOfKey(const BareRoyalTable::Key& k) {
    std::string out;
    const Sq sq[2] = {k.sente, k.gote};
    const int cls[2] = {k.clsSente, k.clsGote};
    for (int y = 0; y < N; ++y) {
        if (y) out.push_back('/');
        int run = 0;
        for (int x = 0; x < N; ++x) {
            int side = -1;
            for (int s = 0; s < 2; ++s)
                if (sq[s] == makeSq(x, y)) side = s;
            if (side < 0) {
                ++run;
                continue;
            }
            if (run) out += std::to_string(run);
            run = 0;
            out += g_info[BareRoyalTable::representative(cls[side], Side(side))].token;
        }
        if (run) out += std::to_string(run);
    }
    out += k.stm == SENTE ? " b - 1" : " w - 1";
    return out;
}

}  // namespace

uint64_t BareRoyalTable::verify(int threads, std::FILE* log) const {
    std::atomic<uint64_t> failures{0}, checked{0};
    std::mutex logMutex;
    const int units = kClasses * kClasses * NSQ;
    parallelUnits(units, threads, [&](int unit) {
        Position pos;
        MoveList legal;
        Undo u;
        uint64_t done = 0;
        for (size_t idx = size_t(unit) * NSQ * 2; idx < size_t(unit + 1) * NSQ * 2; ++idx) {
            const uint8_t r = data_[idx];
            const Key k = keyOf(idx);
            if (k.sente == k.gote) {
                if (r != kNone) ++failures;
                continue;
            }
            ++done;
            const std::string sfen = sfenOfKey(k);
            std::string why;
            if (r == kNone || !loadSfen(sfen, pos).empty()) {
                why = "not a position";
            } else {
                generateLegal(pos, legal);
                bool capture = false, toDraw = false, allWins = legal.size() > 0;
                int shortestLoss = 0, longestWin = 0;   // values of the positions after the moves, for the side to move there
                for (size_t i = 0; i < legal.size(); ++i) {
                    makeMove(pos, legal[i], legal.capsOf(legal[i]), u);
                    if (pos.gameOver()) {
                        capture = true;
                    } else {
                        size_t child = 0;
                        uint8_t w = kNone;
                        if (indexOf(pos, child)) w = data_[child];
                        if (w == kNone) {
                            why = "a move leaves the table";
                        } else if (w == kDraw) {
                            toDraw = true;
                            allWins = false;
                        } else if (w & 1) {
                            longestWin = std::max(longestWin, int(w));
                        } else {
                            allWins = false;
                            if (shortestLoss == 0 || w < shortestLoss) shortestLoss = w;
                        }
                    }
                    unmakeMove(pos, u);
                }
                if (!why.empty()) {
                } else if (r == 1) {
                    if (!capture) why = "1 without a capture";
                } else if (capture) {
                    why = "a capture, but the value is not 1";
                } else if (r == kDraw) {
                    if (shortestLoss) why = "draw with a move to a lost position";
                    else if (!toDraw) why = "draw without a move to a draw";
                } else if (r & 1) {
                    if (shortestLoss != r - 1) why = "win in n: the shortest loss after a move is not n - 1";
                } else {
                    if (!allWins) why = "loss with a move that does not lose";
                    else if (longestWin != r - 1) why = "loss in n: the longest win after a move is not n - 1";
                }
            }
            if (!why.empty() && failures.fetch_add(1) < 20 && log) {
                std::lock_guard<std::mutex> lock(logMutex);
                std::fprintf(log, "FAIL %s value %d: %s\n", sfen.c_str(), int(r), why.c_str());
            }
        }
        checked += done;
    });
    if (log) std::fprintf(log, "checked %llu positions, %llu failures\n", (unsigned long long)checked.load(),
                          (unsigned long long)failures.load());
    return failures.load();
}

// ---------------------------------------------------------------- file

bool BareRoyalTable::save(const std::string& path, std::string* error) const {
    uint8_t header[kHeaderSize] = {};
    std::memcpy(header, kMagic, 8);
    putLe(header + 8, N, 4);
    putLe(header + 12, kClasses, 4);
    putLe(header + 16, uint64_t(maxDtm_), 4);
    putLe(header + 20, kEntries, 8);
    putLe(header + 28, fnv1a(data_.data(), data_.size()), 8);
    std::ofstream out(path, std::ios::binary);
    out.write(reinterpret_cast<const char*>(header), kHeaderSize);
    out.write(reinterpret_cast<const char*>(data_.data()), std::streamsize(data_.size()));
    out.close();
    if (!out) {
        if (error) *error = "cannot write " + path;
        return false;
    }
    return true;
}

bool BareRoyalTable::load(const std::string& path, std::string* error) {
    auto fail = [&](const std::string& why) {
        data_.clear();
        if (error) *error = path + ": " + why;
        return false;
    };
    std::ifstream in(path, std::ios::binary);
    if (!in) return fail("cannot read the file");
    uint8_t header[kHeaderSize];
    in.read(reinterpret_cast<char*>(header), kHeaderSize);
    if (!in || std::memcmp(header, kMagic, 8) != 0) return fail("not a bare-royal table");
    if (getLe(header + 8, 4) != N || getLe(header + 12, 4) != kClasses || getLe(header + 20, 8) != kEntries)
        return fail("made for another board or another set of classes");
    data_.resize(kEntries);
    in.read(reinterpret_cast<char*>(data_.data()), std::streamsize(kEntries));
    if (!in || in.peek() != std::ifstream::traits_type::eof()) return fail("wrong size");
    if (fnv1a(data_.data(), data_.size()) != getLe(header + 28, 8)) return fail("the checksum does not match");
    maxDtm_ = int(getLe(header + 16, 4));
    return true;
}

}  // namespace tk
