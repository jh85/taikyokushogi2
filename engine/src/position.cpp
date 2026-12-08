// Position, Zobrist hash, make/unmake, SFEN, square and move text.
#include "taikyoku.h"

#include <algorithm>
#include <cstring>

namespace tk {

uint64_t splitmix64(uint64_t x) {
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
    return x ^ (x >> 31);
}

// The Zobrist key of (piece, square). The table of 808 x 1296 keys is not stored: entry i is
// splitmix64(i + constant), computed when needed, which is faster than a cache miss.
uint64_t zobristPiece(Piece p, Sq s) { return splitmix64(0x7A696B796F6B7500ULL + uint64_t(p) * NSQ + uint64_t(s)); }
const uint64_t kZobristSide = 0xD1B54A32D192ED03ULL;

void Position::clear() {
    std::memset(board, 0, sizeof(board));
    std::memset(occ, 0, sizeof(occ));
    std::memset(multiOcc, 0, sizeof(multiOcc));
    std::memset(royalOcc, 0, sizeof(royalOcc));
    royals[0] = royals[1] = 0;
    pieces[0] = pieces[1] = 0;
    stm = SENTE;
    hash = 0;
}

void Position::put(Sq s, Piece p) {
    const PieceInfo& pi = g_info[p];
    const uint64_t bit = 1ULL << sqX(s);
    const int y = sqY(s);
    board[s] = p;
    occ[pi.side][y] |= bit;
    if (pi.multi) multiOcc[pi.side][y] |= bit;
    if (pi.royal) {
        royalOcc[pi.side][y] |= bit;
        ++royals[pi.side];
    }
    ++pieces[pi.side];
    hash ^= zobristPiece(p, s);
}

void Position::remove(Sq s) {
    const Piece p = board[s];
    const PieceInfo& pi = g_info[p];
    const uint64_t bit = 1ULL << sqX(s);
    const int y = sqY(s);
    board[s] = 0;
    occ[pi.side][y] &= ~bit;
    if (pi.multi) multiOcc[pi.side][y] &= ~bit;
    if (pi.royal) {
        royalOcc[pi.side][y] &= ~bit;
        --royals[pi.side];
    }
    --pieces[pi.side];
    hash ^= zobristPiece(p, s);
}

uint64_t Position::computeHash() const {
    uint64_t h = stm == GOTE ? kZobristSide : 0;
    for (int s = 0; s < NSQ; ++s)
        if (board[s]) h ^= zobristPiece(board[s], Sq(s));
    return h;
}

void makeMove(Position& pos, const Move& m, const Sq* caps, Undo& u) {
    const Piece moved = pos.board[m.from];
    u.from = m.from;
    u.to = m.to;
    u.moved = moved;
    u.ncap = m.ncap;
    pos.remove(m.from);
    for (int i = 0; i < m.ncap; ++i) {
        u.capSq[i] = caps[i];
        u.capPiece[i] = pos.board[caps[i]];
        pos.remove(caps[i]);
    }
    pos.put(m.to, m.promote ? g_info[moved].promotedId : moved);
    pos.stm = other(pos.stm);
    pos.hash ^= kZobristSide;
}

void unmakeMove(Position& pos, const Undo& u) {
    pos.remove(u.to);
    for (int i = 0; i < u.ncap; ++i) pos.put(u.capSq[i], u.capPiece[i]);
    pos.put(u.from, u.moved);
    pos.stm = other(pos.stm);
    pos.hash ^= kZobristSide;
}

// ---------------------------------------------------------------- text

static const char* const kRankNames[N] = {"a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l",
                                          "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x",
                                          "y", "z", "aa", "bb", "cc", "dd", "ee", "ff", "gg", "hh", "ii", "jj"};

static void appendSquare(std::string& out, Sq s) {
    int file = N - sqX(s);
    if (file >= 10) out.push_back(char('0' + file / 10));
    out.push_back(char('0' + file % 10));
    out += kRankNames[sqY(s)];
}

std::string squareName(Sq s) {
    std::string out;
    appendSquare(out, s);
    return out;
}

// Reads one square at the start of `text`; returns the number of characters used, 0 if none.
static size_t readSquare(std::string_view text, Sq& out) {
    size_t i = 0;
    int file = 0;
    while (i < text.size() && text[i] >= '0' && text[i] <= '9' && i < 3) file = file * 10 + (text[i++] - '0');
    if (i == 0 || text[0] == '0' || file < 1 || file > N) return 0;
    size_t j = i;
    while (j < text.size() && text[j] >= 'a' && text[j] <= 'z') ++j;
    std::string_view r = text.substr(i, j - i);
    for (int y = 0; y < N; ++y) {
        if (r == kRankNames[y]) {
            out = makeSq(N - file, y);
            return j;
        }
    }
    return 0;
}

bool parseSquare(std::string_view text, Sq& out) { return readSquare(text, out) == text.size() && !text.empty(); }

std::string moveString(const Move& m) {
    std::string out;
    appendSquare(out, m.from);
    for (int i = 0; i + 1 < m.nLand; ++i) appendSquare(out, m.mid[i]);
    appendSquare(out, m.to);
    if (m.promote) out.push_back('+');
    return out;
}

std::string capturesString(const Move& m, const Sq* caps) {
    if (m.ncap == 0) return "-";
    std::vector<std::string> names;
    for (int i = 0; i < m.ncap; ++i) names.push_back(squareName(caps[i]));
    std::sort(names.begin(), names.end());
    std::string out;
    for (size_t i = 0; i < names.size(); ++i) {
        if (i) out.push_back(',');
        out += names[i];
    }
    return out;
}

std::string rankSfen(const Position& pos, int y) {
    std::string out;
    int run = 0;
    for (int x = 0; x < N; ++x) {
        Piece p = pos.board[makeSq(x, y)];
        if (!p) {
            ++run;
            continue;
        }
        if (run) out += std::to_string(run);
        run = 0;
        out += g_info[p].token;
    }
    if (run) out += std::to_string(run);
    return out;
}

std::string boardSfen(const Position& pos) {
    std::string out;
    for (int y = 0; y < N; ++y) {
        if (y) out.push_back('/');
        out += rankSfen(pos, y);
    }
    return out;
}

std::string toSfen(const Position& pos, int moveNumber) {
    return boardSfen(pos) + (pos.stm == SENTE ? " b - " : " w - ") + std::to_string(moveNumber);
}

static std::vector<std::string_view> split(std::string_view text, char sep) {
    std::vector<std::string_view> out;
    size_t start = 0;
    while (true) {
        size_t i = text.find(sep, start);
        if (i == std::string_view::npos) {
            out.push_back(text.substr(start));
            return out;
        }
        out.push_back(text.substr(start, i - start));
        start = i + 1;
    }
}

std::string loadSfen(std::string_view text, Position& pos, int* moveNumber, bool allowTerminal) {
    while (!text.empty() && (text.back() == '\n' || text.back() == '\r')) text.remove_suffix(1);
    std::vector<std::string_view> fields = split(text, ' ');
    if (fields.size() != 4) return "expected 4 fields, found " + std::to_string(fields.size());
    std::vector<std::string_view> ranks = split(fields[0], '/');
    if (ranks.size() != size_t(N)) return "expected 36 ranks, found " + std::to_string(ranks.size());
    pos.clear();
    for (int y = 0; y < N; ++y) {
        std::string_view r = ranks[y];
        int x = 0;
        size_t i = 0;
        const std::string where = std::string("rank ") + kRankNames[y];
        while (i < r.size()) {
            char c = r[i];
            if (c >= '0' && c <= '9') {
                if (c == '0') return where + ": leading zero in a count of empty squares";
                int n = 0;
                while (i < r.size() && r[i] >= '0' && r[i] <= '9') {
                    n = n * 10 + (r[i++] - '0');
                    if (n > N) return where + " is too long";
                }
                x += n;
                if (x > N) return where + " is too long";
                continue;
            }
            size_t len = (c == '+') ? 3 : 2;
            if (i + len > r.size()) return where + ": bad piece";
            std::string_view tok = r.substr(i, len);
            Piece p = pieceFromToken(tok);
            if (!p) return where + ": not a piece: " + std::string(tok);
            if (x >= N) return where + " is too long";
            pos.put(makeSq(x, y), p);
            ++x;
            i += len;
        }
        if (x != N) return where + " does not have 36 squares";
    }
    if (fields[1] == "b") pos.stm = SENTE;
    else if (fields[1] == "w") pos.stm = GOTE;
    else return "bad side to move";
    // The third field is always "-" and the move number is for information only (spec 7.1); neither is checked.
    if (moveNumber) {
        *moveNumber = 1;
        std::string_view f = fields[3];
        if (!f.empty() && f.size() <= 9 && std::all_of(f.begin(), f.end(), [](char ch) { return ch >= '0' && ch <= '9'; }))
            *moveNumber = std::stoi(std::string(f));
    }
    pos.hash = pos.computeHash();
    for (int s = 0; s < NSQ; ++s)
        if (pos.board[s] && mustPromote(pos.board[s], Sq(s)))
            return std::string(g_info[pos.board[s]].token) + " on " + squareName(Sq(s)) + ": promotion is forced on this square";
    if (!allowTerminal) {
        if (pos.royals[SENTE] == 0) return "Sente has no royal";
        if (pos.royals[GOTE] == 0) return "Gote has no royal";
    }
    return "";
}

int findMove(const MoveList& legal, const std::vector<Alias>& aliases, std::string_view text) {
    for (size_t i = 0; i < legal.size(); ++i)
        if (moveString(legal[i]) == text) return int(i);
    for (const Alias& a : aliases)
        if (moveString(a.move) == text) return int(a.canonical);
    return -1;
}

// ---------------------------------------------------------------- random numbers

Rng::Rng(uint64_t seed) {
    for (auto& w : s_) {
        seed = splitmix64(seed);
        w = seed;
    }
}

uint64_t Rng::next() {
    auto rotl = [](uint64_t x, int k) { return (x << k) | (x >> (64 - k)); };
    const uint64_t result = rotl(s_[1] * 5, 7) * 9;
    const uint64_t t = s_[1] << 17;
    s_[2] ^= s_[0];
    s_[3] ^= s_[1];
    s_[1] ^= s_[2];
    s_[0] ^= s_[3];
    s_[2] ^= t;
    s_[3] = rotl(s_[3], 45);
    return result;
}

uint64_t Rng::below(uint64_t n) {
    // rejection sampling: no modulo bias
    const uint64_t limit = UINT64_MAX - UINT64_MAX % n;
    uint64_t r;
    do r = next(); while (r >= limit);
    return r % n;
}

}  // namespace tk
