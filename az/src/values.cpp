#include "values.h"

#include <bit>
#include <cstdlib>
#include <fstream>
#include <sstream>

namespace tkaz {

std::string PieceValues::load(const std::string& path) {
    std::ifstream in(path);
    if (!in) return "cannot read " + path;
    bool seen[NNOT] = {};
    bool haveLast = false;
    std::string line;
    int lineNo = 0;
    while (std::getline(in, line)) {
        ++lineNo;
        if (line.empty() || line[0] == '#') continue;
        std::istringstream is(line);
        std::string token, value;
        if (!std::getline(is, token, '\t') || !std::getline(is, value, '\t'))
            return path + ":" + std::to_string(lineNo) + ": expected token<TAB>value";
        if (token == "token") continue;   // header
        char* end = nullptr;
        const double v = std::strtod(value.c_str(), &end);
        if (end == value.c_str() || v < 0) return path + ":" + std::to_string(lineNo) + ": bad value " + value;
        if (token == "last_royal") {
            lastRoyal = float(v);
            haveLast = true;
            continue;
        }
        const Piece p = pieceFromToken(token);
        if (!p || sideOf(p) != SENTE) return path + ":" + std::to_string(lineNo) + ": not a Sente piece: " + token;
        const int n = notationOf(p);
        if (seen[n]) return path + ":" + std::to_string(lineNo) + ": " + token + " given twice";
        seen[n] = true;
        base[makePiece(SENTE, n)] = float(v);
        base[makePiece(GOTE, n)] = float(v);
    }
    for (int n = 0; n < NNOT; ++n)
        if (!seen[n]) return path + ": no value for " + std::string(g_info[makePiece(SENTE, n)].token);
    if (!haveLast) return path + ": no last_royal line";
    source = path;
    return "";
}

double PieceValues::material(const Position& pos, Side side) const {
    double sum = 0;
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.occ[side][y];
        while (bits) {
            const Sq s = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
            sum += of(pos, pos.board[s]);
        }
    }
    return sum;
}

double PieceValues::materialFlat(const Position& pos, Side side) const {
    double sum = 0;
    for (int y = 0; y < N; ++y) {
        uint64_t bits = pos.occ[side][y];
        while (bits) {
            const Sq s = makeSq(std::countr_zero(bits), y);
            bits &= bits - 1;
            sum += base[pos.board[s]];
        }
    }
    return sum;
}

}  // namespace tkaz
