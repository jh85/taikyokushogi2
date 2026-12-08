// Endgame table of the bare royals: every position with exactly one royal on each side and no
// other piece, solved exactly by retrograde analysis. It is a tool for search and analysis, in
// the spirit of an endgame tablebase. It is not a rule of the spec and nothing in the engine's
// play uses it.
//
// The moves come from the engine's own generator (generateLegal), so the table follows the spec:
// the royals' moves, optional promotion of the Crown prince in the zone (spec 4), and the rule
// that a royal may move to a square where it can be captured (spec 6).
//
// What the table does not know is the history of a game. Its values are for play that starts in
// the position; see REPORT.md for what repetition and the perpetual-check rule can and cannot
// change.
#pragma once

#include "taikyoku.h"

#include <cstdio>
#include <string>
#include <vector>

namespace tk {

class BareRoyalTable {
public:
    // The royals by behaviour. The King KI and the promoted Crown prince +CP move alike (2 squares
    // in 8 directions) and cannot promote: one class. The Crown prince CP and the promoted Drunk
    // elephant +DE move alike (1 square in 8 directions), but CP can promote to +CP in the zone
    // and +DE cannot: two classes.
    enum RoyalClass { KingLike = 0, CrownPrince = 1, PromotedElephant = 2 };
    static constexpr int kClasses = 3;
    static constexpr size_t kEntries = size_t(kClasses) * kClasses * NSQ * NSQ * 2;

    // One byte per position:
    //   0        draw: neither side can force the capture of the other royal
    //   n odd    the side to move wins: it can force the capture in n plies (1: it captures now)
    //   n even   the side to move loses: the other side captures its royal in n plies at the latest
    //   255      not a position (both royals on the same square)
    static constexpr uint8_t kDraw = 0, kNone = 255, kMaxDtm = 254;

    static int classOf(Piece p);                       // -1 if p is not a royal
    static Piece representative(int cls, Side side);   // KI, CP or +DE of that side
    static const char* className(int cls);
    static size_t index(int clsSente, int clsGote, Sq sente, Sq gote, Side stm) {
        return (((size_t(clsSente) * kClasses + size_t(clsGote)) * NSQ + size_t(sente)) * NSQ + size_t(gote)) * 2 +
               size_t(stm);
    }
    struct Key {
        int clsSente, clsGote;
        Sq sente, gote;
        Side stm;
    };
    static Key keyOf(size_t index);
    // True if `pos` has exactly one royal on each side and no other piece; then `index` is its entry.
    static bool indexOf(const Position& pos, size_t& index);
    // The position of an entry (which must not be kNone).
    static void setPosition(size_t index, Position& pos);

    bool loaded() const { return !data_.empty(); }
    uint8_t raw(size_t index) const { return data_[index]; }
    int maxDtm() const { return maxDtm_; }
    // The value for the side to move: 0 draw, +n it wins in n plies, -n it loses in n plies.
    static int valueOf(uint8_t raw) { return raw == kDraw ? 0 : (raw & 1) ? int(raw) : -int(raw); }
    // False if the table does not cover `pos`.
    bool probe(const Position& pos, int& value) const;

    // Solves all positions. Progress goes to `log` (may be null).
    void generate(int threads, std::FILE* log);
    // Checks every entry against the entries of the positions after its moves, with positions read
    // from SFEN text and moves made on the board: a win in n has a move to a loss in n - 1 and none
    // to a shorter loss, a loss in n has only moves to wins and the longest is n - 1, a draw has no
    // move to a loss and at least one to a draw. These conditions determine the table. Returns the
    // number of entries that fail.
    uint64_t verify(int threads, std::FILE* log) const;

    // File: 64-byte header, then kEntries bytes in index order. Header, little-endian:
    //   0  char[8]  "TKBRTB01"
    //   8  uint32   board size (36)
    //  12  uint32   number of classes (3)
    //  16  uint32   largest distance in the table
    //  20  uint64   number of entries
    //  28  uint64   FNV-1a (64 bit) of the entries
    //  36  zero
    bool save(const std::string& path, std::string* error) const;
    bool load(const std::string& path, std::string* error);

private:
    std::vector<uint8_t> data_;
    int maxDtm_ = 0;
};

int tablebaseMain(int argc, char** argv);   // the `tb` commands (tbtool.cpp)

}  // namespace tk
