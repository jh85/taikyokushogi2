// The encoder: a position as the network sees it (docs/az_design_v0.2.md, sections 3 and 5.1).
// This is the one production encoder. az/python/reference_encoder.py is a slow second
// implementation for the tests.
#pragma once

#include "values.h"

#include <cstdint>
#include <vector>

namespace tkaz {

// Everything is in the mover's frame: the board is turned by 180 degrees when Gote is to move, so
// that the side to move always plays towards rank index 0, and the colours are swapped.
// A square of the frame is y * 36 + x as in the engine; for Gote to move it is 1295 - square.
inline Sq frameSq(Side mover, Sq s) { return mover == SENTE ? s : Sq(NSQ - 1 - s); }
// Square tokens: 0 empty, 1 + notation for the mover's pieces, 1 + 404 + notation for the opponent's.
inline uint16_t frameToken(Side mover, Piece p) {
    if (!p) return 0;
    return uint16_t(1 + notationOf(p) + (sideOf(p) == mover ? 0 : NNOT));
}

// ---------------------------------------------------------------- piece descriptors (3.1)

// The descriptor of a token: how the piece moves, seen from the mover. Directions are in the order
// F B L R FL FR BL BR of the mover's frame.
constexpr int kSlideClasses = 7;                     // limits 1 2 3 4 5 7 unlimited
constexpr int kLeaps = 20;
constexpr int kDescSlides = 8 * kSlideClasses;       // 56
constexpr int kDescSpecialSlides = 8 * 4;            // flying slide, ~3, range capture, hook move
constexpr int kDescSpecial = 3;                      // lion move, Free eagle, Wooden dove
constexpr int kDescStatus = 8;                       // tier (5), royal, promoted, can promote
constexpr int kDescOwn = kDescSlides + kDescSpecialSlides + kLeaps + kDescSpecial + kDescStatus;   // 119
constexpr int kDesc = 1 + 2 * kDescOwn;              // owner flag, the piece, the piece it promotes to
constexpr int kTokens = 1 + 2 * NNOT;                // 809
// Fills kTokens * kDesc floats. Row 0 (empty) is zero.
void descriptorTable(float* out);
// The 20 leap offsets (dx, dy) of the frame, in the order of the descriptor.
const int8_t (*leapOffsets())[2];

// ---------------------------------------------------------------- planes (3.2)

enum Plane : int {
    kThreatMover,    // number of the mover's moves that capture the piece on this square (255 at most)
    kThreatOpp,      // the same for the opponent, as if it were to move
    kCheapMover,     // value code of the mover's cheapest piece with a move that captures or lands here; 0: none
    kCheapOpp,
    kReachMover,     // number of the mover's moves that end here (moves that return to their start do not count)
    kReachOpp,
    kDefMover,       // on a square with a piece of the mover: how many of its other pieces defend it (engine: Defence)
    kDefValueMover,  // value code of the cheapest of them; 0: none
    kDefOpp,
    kDefValueOpp,
    kLastFrom,       // the move that led here: its start, its end, the squares it emptied. All zero if not known
    kLastTo,
    kLastCaptured,
    kValue,          // value code of the piece on the square (a side's last royal has its own value)
    kPlanes
};
// A value v is sent as round(16 * log2(1 + v)), at most 255.
uint8_t valueCode(float v);

// ---------------------------------------------------------------- global features (3.3)

enum Global : int {
    kGRoyalsMover = 0,        // one-hot: 1, 2, 3 or more royals
    kGRoyalsOpp = 3,
    kGAttackedMover = 6,      // one-hot: 0, 1, 2 or more of its royals can be captured as the position stands
    kGAttackedOpp = 9,
    kGInCheck = 12,           // all of the mover's royals can be captured with one move
    kGOccurrence = 13,        // one-hot: first, second, third occurrence of the position
    kGSinceIrreversible = 16, // log2(1 + plies since the last capture or promotion) / 14
    kGPly = 17,               // log2(1 + ply) / 14
    kGMaterialMover = 18,     // log2(1 + material) / 16, royals included
    kGMaterialOpp = 19,
    kGPiecesMover = 20,       // pieces / 402
    kGPiecesOpp = 21,
    kGHangingMover = 22,      // log2(1 + value of its pieces under a capture threat) / 16
    kGHangingOpp = 23,
    kGMovesMover = 24,        // log2(1 + legal moves) / 13
    kGMovesOpp = 25,
    kGlobals = 26
};

// ---------------------------------------------------------------- the legal move list (5.1)

constexpr uint16_t kNoSquare = NSQ;     // start and end of a move that returns to its start without promoting
enum MoveFlag : uint8_t {
    kFlagPromote = 1,
    kFlagReturning = 2,     // returns to its start without promoting: the pass, or a capture without moving
    kFlagPass = 4,          // returning and captures nothing
    kFlagCheck = 8,         // gives check: after it the mover could capture all royals of the opponent
    kFlagLandingsShift = 4  // bits 4 and 5: number of landings minus one
};

// What is known about the game beyond the position.
struct Context {
    int occurrences = 1;          // of this position so far, this one included (1, 2 or 3)
    int sinceIrreversible = 0;    // plies since the last capture or promotion
    int ply = 0;                  // plies played in the game
    bool lastKnown = false;       // false at the start of a game and for a position from an archive
    Sq lastFrom = 0, lastTo = 0;  // engine squares
    std::vector<Sq> lastCaptured;
};

struct Encoded {
    Side mover = SENTE;
    uint16_t board[NSQ];
    uint8_t planes[kPlanes][NSQ];
    float global[kGlobals];
    // The legal moves, sorted by (returning first, start, end, promotion, emptied squares) in the
    // mover's frame. `order[i]` is the index of move i in the engine's generateLegal list.
    std::vector<uint16_t> from, to, order;
    std::vector<uint8_t> flags;
    std::vector<uint8_t> ncap;             // squares it empties besides its start
    std::vector<uint8_t> royalsCaptured;   // royals of the opponent among them
    std::vector<uint8_t> royalsAfter;      // royals of the mover that can be captured after the move
    // The emptied squares of all moves, pooled: move index and square, grouped by move.
    std::vector<uint16_t> capMove, capSq;
    size_t moves() const { return from.size(); }
};

class Encoder {
public:
    explicit Encoder(const PieceValues& values) : v_(values) {}
    // `pos` is changed and restored. With `legalOut`, also the engine's legal move list.
    void encode(Position& pos, const Context& ctx, Encoded& out, MoveList* legalOut = nullptr);
    // The moves only: the sorted list, without the per-move tests (flags kFlagCheck and royalsAfter stay 0).
    void sortMoves(const Position& pos, const MoveList& legal, Encoded& out);

private:
    const PieceValues& v_;
    MoveList legal_, opp_;
    std::vector<Defence> def_;
    std::vector<uint32_t> perm_;
    std::vector<uint64_t> key_;
    std::vector<Sq> sortedCaps_;
    std::vector<uint32_t> capBegin_;
    RoyalWatch watch_;
};

}  // namespace tkaz
