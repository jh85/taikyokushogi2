// Samples: positions of games with what the game says about them, for the probes of Phase 0 and
// for supervised training. A file is a header and fixed-size records; az/python/tkaz/data.py reads it.
#pragma once

#include "encode.h"
#include "players.h"

#include <cstdio>
#include <string>

namespace tkaz {

#pragma pack(push, 1)
struct Sample {
    uint16_t board[NSQ];           // engine piece ids on engine squares
    uint8_t stm;                   // 0 Sente, 1 Gote
    uint8_t occurrences;           // of the position in its game so far, this one included
    uint16_t sinceIrreversible;    // plies since the last capture or promotion
    uint32_t ply;                  // plies played before this position
    uint32_t game;                 // number of the game in its run
    uint8_t lastKnown;             // the move that led here (engine squares); 0 in the first position
    uint8_t lastNcap;
    uint16_t lastFrom, lastTo;
    uint16_t lastCaptured[36];
    // ---- labels
    int8_t result;                 // of the game for the mover: +1 won, -1 lost, 0 neither
    uint8_t endKind;               // 0 decided, 1 drawn by the rules, 2 stopped by the move limit
    uint32_t pliesToEnd;
    uint8_t moverPlayer;           // 0 random, 1 avoid, 2 nomate, 3 baseline
    uint8_t stratum;               // 0 uniform, 1 last plies of a game, 2 a win in 3, 3 no win in 3 (drawn for the tactics probe)
    int16_t played;                // the move played, as its index in the encoder's sorted list
    uint16_t legal;                // number of legal moves
    uint8_t win1;                  // the mover can capture all royals now
    uint8_t win3;                  // the mover has a win in 3 and no win in 1
    uint8_t win3Count;             // number of first moves that win in 3 (255 at most)
    uint8_t reserved;
    int16_t win3Moves[8];          // the first of them, as indices in the sorted list; -1 beyond
    float material[2];             // change of (mover's material - opponent's), royals not counted, over the next 16 and 64 plies
    uint8_t moverLosesRoyal[2];    // a royal of the mover is captured within the next 16 / 64 plies
    uint8_t oppLosesRoyal[2];      // the same for the opponent
    uint8_t horizonReached[2];     // the game went on for at least 16 / 64 more plies
    uint8_t pad[2];
};
#pragma pack(pop)

constexpr char kSampleMagic[8] = {'T', 'K', 'S', 'A', 'M', 'P', '0', '1'};
struct SampleFileHeader {
    char magic[8];
    uint32_t recordSize;
    uint32_t reserved;
    uint64_t count;
};

// The position and the context of a sample.
void sampleToPosition(const Sample& s, Position& pos, Context& ctx);
// A sample with the position of an SFEN and nothing else. Returns "" or the reason the SFEN was refused.
std::string sampleFromSfen(const std::string& sfen, Sample& out);

struct SampleOptions {
    std::string a = "baseline", b = "baseline";
    long games = 100, first = 0;
    uint64_t seed = 1;
    int limit = kDefaultMoveLimit;
    int threads = 1;
    double rate = 0.02;       // a ply is sampled with this probability (stratum 0)
    int tail = 100;           // the last plies of a won game ...
    double tailRate = 0.1;    // ... are sampled with this probability (stratum 1)
    bool tactics = false;     // instead: every position with a win in 3, and for each two without (strata 2 and 3)
};
// Plays the games and writes the samples. Returns the number written, or -1.
long writeSamples(const SampleOptions& opt, const PieceValues& values, const std::string& path);

}  // namespace tkaz
