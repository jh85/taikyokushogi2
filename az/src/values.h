// Piece values: a table by piece, with two values for a royal.
#pragma once

#include "taikyoku.h"

#include <string>

namespace tkaz {

using namespace tk;

struct PieceValues {
    float base[NPIECE] = {};   // by piece; for a royal: its value while its side has another royal
    float lastRoyal = 0;       // value of a side's only royal
    std::string source;        // the file it was read from

    // Reads the table written by scripts/make_values.py. Returns "" on success, otherwise the reason.
    std::string load(const std::string& path);
    float of(Piece p) const { return base[p]; }
    // The value of the piece `p` of `pos`: a side's last royal counts more.
    float of(const Position& pos, Piece p) const {
        return g_info[p].royal && pos.royals[sideOf(p)] == 1 ? lastRoyal : base[p];
    }
    // Sum over the pieces of a side.
    double material(const Position& pos, Side side) const;
    // The same with every royal at the value it has next to another royal: a sum that falls when a side
    // loses one of two royals.
    double materialFlat(const Position& pos, Side side) const;
};

}  // namespace tkaz
