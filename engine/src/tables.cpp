// Piece tables, built from the generated data in piece_data.inc.
#include "taikyoku.h"

#include <cstring>
#include <stdexcept>

namespace tk {

void initMoveGenTables();   // movegen.cpp

namespace {

struct NotationData {
    const char* code;
    const char* kindName;
    int promoted;
    int promotesTo;
    int tier;
    int royal;
    int lion;
    int special;
    unsigned char slide[8];
    int fly, jump3, rangecap, hook;
    int firstLeap, nLeaps;
};
struct ForcedRow {
    const char* code;
    const char* sente;
    const char* gote;
};

#include "piece_data.inc"

bool g_forced[NPIECE][NSQ];
int g_codeIndex[26 * 26];   // two upper-case letters -> unpromoted notation, or -1
bool g_ready = false;

}  // namespace

// A Sente piece's (right, forward) is (+x, -y) on the board.
const int kDx[8] = {0, 0, -1, 1, -1, 1, -1, 1};
const int kDy[8] = {-1, 1, 0, 0, -1, -1, 1, 1};
const int kOpposite[8] = {1, 0, 3, 2, 7, 6, 5, 4};
const int kPerp[8][2] = {{2, 3}, {2, 3}, {0, 1}, {0, 1}, {5, 6}, {4, 7}, {4, 7}, {5, 6}};

int8_t g_edge[8][NSQ];
int16_t g_delta[8];
bool g_zone[2][NSQ];
PieceInfo g_info[NPIECE];

int notationCount() { return kNotations; }
const char* const kStartSfen = kStartSfenData;

static bool mobileAlone(Piece p, Sq s) {
    // On an empty board a piece has a move exactly if the first square of one of its moves is on the board.
    const PieceInfo& pi = g_info[p];
    if (pi.lion) return true;   // a neighbour is always on the board
    for (int i = 0; i < pi.nSlide; ++i)
        if (g_edge[pi.slideDir[i]][s] >= 1) return true;
    for (int i = 0; i < pi.nFly; ++i)
        if (g_edge[pi.flyDir[i]][s] >= 1) return true;
    for (int i = 0; i < pi.nJump3; ++i)
        if (g_edge[pi.jump3Dir[i]][s] >= 1) return true;
    for (int i = 0; i < pi.nRange; ++i)
        if (g_edge[pi.rangeDir[i]][s] >= 1) return true;
    for (int i = 0; i < pi.nHook; ++i)
        if (g_edge[pi.hookDir[i]][s] >= 1) return true;
    for (int i = 0; i < pi.nLeap; ++i) {
        int x = sqX(s) + pi.leapDx[i], y = sqY(s) + pi.leapDy[i];
        if (x >= 0 && x < N && y >= 0 && y < N) return true;
    }
    // The Wooden dove's continuation starts from a leap, and the Free eagle's sequences start
    // on a square its slides also reach, so neither adds a case.
    return false;
}

bool mustPromote(Piece p, Sq s) { return g_forced[p][s]; }

void initTables() {
    if (g_ready) return;
    if (kNotations != NNOT) throw std::logic_error("piece_data.inc: wrong number of notations");
    for (int d = 0; d < 8; ++d) {
        g_delta[d] = int16_t(kDy[d] * N + kDx[d]);
        for (int s = 0; s < NSQ; ++s) {
            int x = sqX(Sq(s)), y = sqY(Sq(s)), n = 0;
            while (true) {
                x += kDx[d];
                y += kDy[d];
                if (x < 0 || x >= N || y < 0 || y >= N) break;
                ++n;
            }
            g_edge[d][s] = int8_t(n);
        }
    }
    for (int s = 0; s < NSQ; ++s) {
        g_zone[SENTE][s] = sqY(Sq(s)) < ZONE;
        g_zone[GOTE][s] = sqY(Sq(s)) >= N - ZONE;
    }
    for (int& c : g_codeIndex) c = -1;
    for (int n = 0; n < kUnpromoted; ++n) {
        const char* c = kNotationData[n].code;
        g_codeIndex[(c[0] - 'A') * 26 + (c[1] - 'A')] = n;
    }
    for (int side = 0; side < 2; ++side) {
        for (int n = 0; n < kNotations; ++n) {
            const NotationData& nd = kNotationData[n];
            PieceInfo& pi = g_info[makePiece(Side(side), n)];
            pi = PieceInfo();
            pi.side = uint8_t(side);
            pi.tier = uint8_t(nd.tier);
            pi.royal = nd.royal != 0;
            pi.promoted = nd.promoted != 0;
            pi.canPromote = nd.promotesTo >= 0;
            pi.promotedId = nd.promotesTo >= 0 ? makePiece(Side(side), nd.promotesTo) : Piece(0);
            pi.lion = nd.lion != 0;
            pi.dove = nd.special == 1;
            pi.eagle = nd.special == 2;
            pi.multi = pi.lion || pi.eagle;
            pi.kindName = nd.kindName;
            auto boardDir = [&](int ownerDir) { return side == SENTE ? ownerDir : kOpposite[ownerDir]; };
            for (int i = 0; i < 8; ++i) {
                if (nd.slide[i]) {
                    pi.slideDir[pi.nSlide] = uint8_t(boardDir(i));
                    pi.slideLim[pi.nSlide] = uint8_t(nd.slide[i] == 255 ? N - 1 : nd.slide[i]);
                    pi.slideLimDir[boardDir(i)] = pi.slideLim[pi.nSlide];
                    ++pi.nSlide;
                }
                if (nd.fly >> i & 1) pi.flyDir[pi.nFly++] = uint8_t(boardDir(i)), pi.flyMask |= uint8_t(1 << boardDir(i));
                if (nd.jump3 >> i & 1) pi.jump3Dir[pi.nJump3++] = uint8_t(boardDir(i)), pi.jump3Mask |= uint8_t(1 << boardDir(i));
                if (nd.rangecap >> i & 1) pi.rangeDir[pi.nRange++] = uint8_t(boardDir(i)), pi.rangeMask |= uint8_t(1 << boardDir(i));
                if (nd.hook >> i & 1) pi.hookDir[pi.nHook++] = uint8_t(boardDir(i)), pi.hookMask |= uint8_t(1 << boardDir(i));
            }
            if (nd.nLeaps > 8) throw std::logic_error("piece_data.inc: too many leaps");
            for (int i = 0; i < nd.nLeaps; ++i) {
                int r = kLeaps[nd.firstLeap + i][0], f = kLeaps[nd.firstLeap + i][1];
                pi.leapDx[pi.nLeap] = int8_t(side == SENTE ? r : -r);
                pi.leapDy[pi.nLeap] = int8_t(side == SENTE ? -f : f);
                ++pi.nLeap;
            }
            pi.eagleDiagForward = uint8_t((1 << boardDir(4)) | (1 << boardDir(5)));
            int k = 0;
            if (pi.promoted) pi.token[k++] = '+';
            pi.token[k++] = char(side == SENTE ? nd.code[0] : nd.code[0] - 'A' + 'a');
            pi.token[k++] = char(side == SENTE ? nd.code[1] : nd.code[1] - 'A' + 'a');
            pi.token[k] = 0;
        }
    }
    for (int p = 1; p < NPIECE; ++p)
        for (int s = 0; s < NSQ; ++s)
            g_forced[p][s] = !g_info[p].promoted && !mobileAlone(Piece(p), Sq(s));
    initMoveGenTables();
    g_ready = true;
}

namespace {
struct Init {
    Init() { initTables(); }
} g_init;
}  // namespace

Piece pieceFromToken(std::string_view tok) {
    bool promoted = !tok.empty() && tok[0] == '+';
    if (promoted) tok.remove_prefix(1);
    if (tok.size() != 2) return 0;
    Side side;
    int a, b;
    if (tok[0] >= 'A' && tok[0] <= 'Z' && tok[1] >= 'A' && tok[1] <= 'Z') {
        side = SENTE;
        a = tok[0] - 'A';
        b = tok[1] - 'A';
    } else if (tok[0] >= 'a' && tok[0] <= 'z' && tok[1] >= 'a' && tok[1] <= 'z') {
        side = GOTE;
        a = tok[0] - 'a';
        b = tok[1] - 'a';
    } else {
        return 0;
    }
    int n = g_codeIndex[a * 26 + b];
    if (n < 0) return 0;
    if (!promoted) return makePiece(side, n);
    int pn = kNotationData[n].promotesTo;
    return pn < 0 ? Piece(0) : makePiece(side, pn);
}

// The forced-promotion table of the JSON, for the tests.
int forcedJsonRows() { return int(sizeof(kForcedJson) / sizeof(kForcedJson[0])); }
void forcedJsonRow(int i, const char*& code, const char*& sente, const char*& gote) {
    code = kForcedJson[i].code;
    sente = kForcedJson[i].sente;
    gote = kForcedJson[i].gote;
}
// The Free eagle's landing sequences, for the move generator.
int eagleSequences(bool diagForward, const char* const*& out) {
    if (diagForward) {
        out = kEagleDiagForward;
        return int(sizeof(kEagleDiagForward) / sizeof(kEagleDiagForward[0]));
    }
    out = kEagleOther;
    return int(sizeof(kEagleOther) / sizeof(kEagleOther[0]));
}

}  // namespace tk
