// What a game record says about every one of its plies, for the reports of the training method
// (docs/az_training_v0.2.md, 6.1): material, the royal audit and the capture audit.
#pragma once

#include "records.h"

namespace tkaz {

#pragma pack(push, 1)
struct PlyScan {
    float material[2];             // of Sente and of Gote before the move: piece values, royals included
    uint16_t pieces[2];
    uint8_t royals[2];
    uint16_t sinceIrreversible;    // plies since the last capture or promotion, before the move
    uint8_t captures;              // pieces the move captured
    uint8_t royalsTaken;           // royals of the opponent among them
    uint8_t promoted;
    uint8_t audit;                 // kAudit...
    float regret;                  // the baseline's best score less the score of the move played; NaN: not asked
    float captureMargin;           // the best score of a capture less the best score of a move that captures
                                   // nothing; NaN: not asked, or there is no capture or nothing else
    uint8_t byRule;                // set only where a royal is free: the root decides this position by rule
                                   // (kAuditRoyalFree below)
    uint8_t reserved[3];
};
#pragma pack(pop)

// The royal audit. A royal is free if the mover can capture it and, after the capture, the opponent can
// capture neither the capturing piece nor a royal of the mover.
constexpr uint8_t kAuditRoyalCapturable = 1;   // the mover can capture a royal
constexpr uint8_t kAuditRoyalFree = 2;         // ... a free one
constexpr uint8_t kAuditTookFree = 4;          // the move played captures a free royal
constexpr uint8_t kAuditLeftRoyal = 8;         // after the move played the opponent can capture a royal of the mover
constexpr uint8_t kAuditCouldKeep = 16;        // ... and another move would have left none capturable
// The capture audit, by the baseline player's score of a move (players.h). A capture is winning if it
// scores at least one Pawn above the best move that captures nothing.
constexpr uint8_t kAuditWinningCapture = 32;   // there is a winning capture
constexpr uint8_t kAuditTookWinning = 64;      // the move played is one
constexpr uint8_t kAuditScored = 128;          // the capture audit was done on this ply
// PlyScan::byRule. Where a royal is free there are two kinds of position. The root decides by rule: it
// has a win in 1 or in 3 and plays it without the network. Or the search decides. For a searched ply
// the record says which (its RootKind); for an engine player's ply the position does (findWinIn1,
// findWinIn3, without the search's look at repetition).

struct ScanOptions {
    bool royalAudit = false;       // needs the legal moves of every ply
    int captureEvery = 0;          // the capture audit on every k-th ply of the episode; 0: never
};

// One PlyScan per move of the record. Returns "" or what is wrong.
std::string scanGame(const GameData& game, const PieceValues& values, const ScanOptions& opt, std::vector<PlyScan>& out);

}  // namespace tkaz
