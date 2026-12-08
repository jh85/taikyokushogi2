// The `tb` commands: build, check and question the bare-royal endgame table (tablebase.h).
#include "tablebase.h"
#include "tools.h"

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace tk {

namespace {

using Table = BareRoyalTable;

int tbUsage() {
    std::fprintf(stderr,
                 "usage: taikyoku-engine tb generate FILE [--threads T]   solve the bare-royal endings and write the table\n"
                 "       taikyoku-engine tb verify FILE [--threads T]     check every entry against the entries after its moves\n"
                 "       taikyoku-engine tb stats FILE [--threads T]      the statistics of the table, as Markdown\n"
                 "       taikyoku-engine tb playout FILE [--draws N] [--plies P] [--seed S]\n"
                 "                                                        play wins and draws out with the game rules\n"
                 "       taikyoku-engine tb probe FILE SFEN               value of one position and a line of best play\n"
                 "       taikyoku-engine tb records FILE RECORDS|-        follow move records (the format of `game`) through the table\n");
    return 2;
}

bool loadTable(const char* path, Table& tb) {
    std::string error;
    if (tb.load(path, &error)) return true;
    std::fprintf(stderr, "tb: %s\n", error.c_str());
    return false;
}

const char* option(int argc, char** argv, const char* name, const char* fallback) {
    for (int i = 0; i + 1 < argc; ++i)
        if (std::strcmp(argv[i], name) == 0) return argv[i + 1];
    return fallback;
}

template <class Fn>
void parallelUnits(int units, int threads, Fn fn) {
    std::atomic<int> next{0};
    auto worker = [&](int thread) {
        for (int u; (u = next.fetch_add(1)) < units;) fn(u, thread);
    };
    std::vector<std::thread> pool;
    for (int t = 1; t < threads; ++t) pool.emplace_back(worker, t);
    worker(0);
    for (auto& t : pool) t.join();
}

std::string withCommas(uint64_t n) {
    std::string s = std::to_string(n);
    for (int i = int(s.size()) - 3; i > 0; i -= 3) s.insert(size_t(i), ",");
    return s;
}

const char* shortClass(int cls) {
    static const char* const names[Table::kClasses] = {"King-like", "CP", "+DE"};
    return names[cls];
}

// What the value means, for a reader: "draw", "Sente wins in 3", ...
std::string valueText(uint8_t raw, Side stm) {
    if (raw == Table::kDraw) return "draw";
    const Side winner = (raw & 1) ? stm : other(stm);
    return std::string(winner == SENTE ? "Sente" : "Gote") + " wins in " + std::to_string(int(raw));
}

// A move of the side to move in a table position, and where it leads.
struct Succ {
    Move move;
    Sq cap = 0;            // the captured square, if `capture`
    bool capture = false;  // it captures the other royal: the game is over
    bool check = false;    // it gives check (the mover could capture the other royal with its next move)
    size_t child = 0;      // the entry after the move, if not `capture`
};

void successors(Position& pos, MoveList& legal, std::vector<Succ>& out) {
    out.clear();
    generateLegal(pos, legal);
    const Side mover = pos.stm;
    Undo u;
    for (size_t i = 0; i < legal.size(); ++i) {
        Succ s;
        s.move = legal[i];
        if (s.move.ncap) s.cap = legal.capsOf(s.move)[0];
        makeMove(pos, legal[i], legal.capsOf(legal[i]), u);
        s.capture = pos.gameOver();
        if (!s.capture) {
            Table::indexOf(pos, s.child);
            s.check = canCaptureAllRoyals(pos, mover);
        }
        unmakeMove(pos, u);
        out.push_back(s);
    }
}

// The move of best play in a decided position: the winner takes the shortest win (the first such
// move in the order of the move list), the loser the longest defence.
int bestMove(const Table& tb, uint8_t raw, const std::vector<Succ>& succ) {
    int best = -1;
    for (size_t i = 0; i < succ.size(); ++i) {
        if (raw == 1) {
            if (succ[i].capture) return int(i);
        } else if (!succ[i].capture && tb.raw(succ[i].child) == raw - 1) {
            return int(i);
        }
    }
    return best;
}

std::string lineOfBestPlay(const Table& tb, Position pos) {
    std::string out;
    MoveList legal;
    std::vector<Succ> succ;
    Undo u;
    while (true) {
        size_t idx;
        if (pos.gameOver() || !Table::indexOf(pos, idx)) break;
        const uint8_t raw = tb.raw(idx);
        if (raw == Table::kDraw) break;
        successors(pos, legal, succ);
        const int i = bestMove(tb, raw, succ);
        if (i < 0) return out + " (table inconsistent)";
        if (!out.empty()) out += ' ';
        out += moveString(succ[size_t(i)].move);
        makeMove(pos, succ[size_t(i)].move, &succ[size_t(i)].cap, u);
    }
    return out;
}

int edgeDistance(Sq s) { return std::min(std::min(sqX(s), N - 1 - sqX(s)), std::min(sqY(s), N - 1 - sqY(s))); }
// 0 in a corner square; otherwise the larger of the distances to the two nearest edges.
int cornerDistance(Sq s) { return std::max(std::min(sqX(s), N - 1 - sqX(s)), std::min(sqY(s), N - 1 - sqY(s))); }
Sq mirrorFiles(Sq s) { return makeSq(N - 1 - sqX(s), sqY(s)); }
Sq rotate(Sq s) { return Sq(NSQ - 1 - s); }

// ---------------------------------------------------------------- stats

int cmdStats(const Table& tb, int threads) {
    const int nv = tb.maxDtm() + 1;
    const int tables = Table::kClasses * Table::kClasses;
    // count[table][stm][value]
    std::vector<uint64_t> count(size_t(tables) * 2 * size_t(nv), 0);
    auto at = [&](int cs, int cg, int stm, int v) -> uint64_t& {
        return count[(size_t(cs * Table::kClasses + cg) * 2 + size_t(stm)) * size_t(nv) + size_t(v)];
    };
    uint64_t mirrorDiffers = 0, rotationDiffers = 0;
    for (size_t idx = 0; idx < Table::kEntries; ++idx) {
        const uint8_t r = tb.raw(idx);
        if (r == Table::kNone) continue;
        const Table::Key k = Table::keyOf(idx);
        ++at(k.clsSente, k.clsGote, k.stm, r);
        // The rules do not tell left from right, and they treat the two sides alike after a half turn of the board.
        if (tb.raw(Table::index(k.clsSente, k.clsGote, mirrorFiles(k.sente), mirrorFiles(k.gote), k.stm)) != r) ++mirrorDiffers;
        if (tb.raw(Table::index(k.clsGote, k.clsSente, rotate(k.gote), rotate(k.sente), other(k.stm))) != r) ++rotationDiffers;
    }

    std::printf("# The bare-royal endings\n\n");
    std::printf("Every position with exactly one royal on each side and no other piece, solved by retrograde\n"
                "analysis with the engine's move generator. Written by `taikyoku-engine tb stats`.\n\n");
    std::printf("%s entries: %d pairs of royal classes x %d x %d squares x 2 sides to move, of which %s are\n"
                "positions (the two royals on different squares). Largest distance in the table: %d plies.\n\n",
                withCommas(Table::kEntries).c_str(), tables, NSQ, NSQ,
                withCommas(uint64_t(tables) * NSQ * (NSQ - 1) * 2).c_str(), tb.maxDtm());
    std::printf("Royal classes: King-like is `KI` or `+CP` (2 squares in 8 directions, cannot promote); `CP` is the\n"
                "Crown prince (1 square, can promote to `+CP` on a move that starts or ends in its promotion zone);\n"
                "`+DE` is the promoted Drunk elephant (1 square, cannot promote).\n\n");
    std::printf("Distance: plies until the capture, with the capture itself as 1. An odd distance is a win for the\n"
                "side to move, an even one a loss for it.\n\n");

    std::printf("## Results by pair of royals and side to move\n\n");
    std::printf("| Sente | Gote | to move | positions | Sente wins | Gote wins | draws |");
    for (int v = 1; v < nv; ++v) std::printf(" distance %d |", v);
    std::printf(" wins in 3 or more |\n| --- | --- | --- | --- | --- | --- | --- |");
    for (int v = 1; v < nv; ++v) std::printf(" --- |");
    std::printf(" --- |\n");
    uint64_t total[3] = {0, 0, 0}, totalByValue[256] = {};
    for (int cs = 0; cs < Table::kClasses; ++cs)
        for (int cg = 0; cg < Table::kClasses; ++cg)
            for (int stm = 0; stm < 2; ++stm) {
                uint64_t wins[2] = {0, 0}, positions = 0, chase = 0;
                for (int v = 0; v < nv; ++v) {
                    const uint64_t n = at(cs, cg, stm, v);
                    positions += n;
                    totalByValue[v] += n;
                    if (v == 0) continue;
                    wins[(v & 1) ? stm : 1 - stm] += n;
                    if ((v & 1) && v >= 3) chase += n;
                }
                total[0] += wins[0];
                total[1] += wins[1];
                total[2] += at(cs, cg, stm, 0);
                std::printf("| %s | %s | %s | %s | %s | %s | %s |", shortClass(cs), shortClass(cg), stm == SENTE ? "Sente" : "Gote",
                            withCommas(positions).c_str(), withCommas(wins[0]).c_str(), withCommas(wins[1]).c_str(),
                            withCommas(at(cs, cg, stm, 0)).c_str());
                for (int v = 1; v < nv; ++v) std::printf(" %s |", withCommas(at(cs, cg, stm, v)).c_str());
                std::printf(" %s |\n", withCommas(chase).c_str());
            }
    std::printf("\nAll pairs together: %s wins for Sente, %s for Gote, %s draws.", withCommas(total[0]).c_str(),
                withCommas(total[1]).c_str(), withCommas(total[2]).c_str());
    for (int v = 1; v < nv; ++v) std::printf(" Distance %d: %s.", v, withCommas(totalByValue[v]).c_str());
    std::printf("\n\n");

    std::printf("Symmetry, as a check of the table: positions whose value differs from the value of the position\n"
                "mirrored left to right: %s. Positions whose value differs from the value of the position turned by\n"
                "180 degrees with the two sides exchanged: %s.\n\n",
                withCommas(mirrorDiffers).c_str(), withCommas(rotationDiffers).c_str());

    // ---- the decided positions that are not an immediate capture
    std::printf("## The positions decided in more than one ply\n\n");
    struct Decided {
        size_t idx;
        uint8_t raw;
    };
    std::vector<Decided> decided;
    for (size_t idx = 0; idx < Table::kEntries; ++idx) {
        const uint8_t r = tb.raw(idx);
        if (r != Table::kNone && r >= 2) decided.push_back({idx, r});
    }
    // where the royal that will be captured stands
    std::map<int, uint64_t> loserEdge[256], loserCorner[256];
    for (const Decided& d : decided) {
        const Table::Key k = Table::keyOf(d.idx);
        const Side loser = (d.raw & 1) ? other(k.stm) : k.stm;
        const Sq sq = loser == SENTE ? k.sente : k.gote;
        ++loserEdge[d.raw][edgeDistance(sq)];
        ++loserCorner[d.raw][cornerDistance(sq)];
    }
    std::printf("| distance | positions | the royal that is lost: distance from the nearest edge | from the nearest corner |\n");
    std::printf("| --- | --- | --- | --- |\n");
    for (int v = 2; v < nv; ++v) {
        std::string edge, corner;
        uint64_t n = 0;
        for (const auto& [d, c] : loserEdge[v]) {
            edge += (edge.empty() ? "" : ", ") + std::to_string(d) + ": " + withCommas(c);
            n += c;
        }
        for (const auto& [d, c] : loserCorner[v]) corner += (corner.empty() ? "" : ", ") + std::to_string(d) + ": " + withCommas(c);
        std::printf("| %d | %s | %s | %s |\n", v, withCommas(n).c_str(), edge.c_str(), corner.c_str());
    }
    std::printf("\nDistance from the nearest corner: 0 means the royal stands on a corner square.\n\n");

    Position pos;
    MoveList legal;
    std::vector<Succ> succ;
    std::printf("### Lost positions (the side to move must move into a capture)\n\n");
    std::printf("| Sente | Gote | to move | Sente's royal | Gote's royal | value | SFEN |\n| --- | --- | --- | --- | --- | --- | --- |\n");
    for (const Decided& d : decided) {
        if (d.raw & 1) continue;
        const Table::Key k = Table::keyOf(d.idx);
        Table::setPosition(d.idx, pos);
        std::printf("| %s | %s | %s | %s | %s | %s | `%s` |\n", shortClass(k.clsSente), shortClass(k.clsGote),
                    k.stm == SENTE ? "Sente" : "Gote", squareName(k.sente).c_str(), squareName(k.gote).c_str(),
                    valueText(d.raw, k.stm).c_str(), toSfen(pos, 1).c_str());
    }
    std::printf("\n### Won positions with a distance of 3 or more\n\n");
    std::printf("| Sente | Gote | to move | positions | winning first moves that promote | that do not promote | example | line |\n");
    std::printf("| --- | --- | --- | --- | --- | --- | --- | --- |\n");
    for (int cs = 0; cs < Table::kClasses; ++cs)
        for (int cg = 0; cg < Table::kClasses; ++cg)
            for (int stm = 0; stm < 2; ++stm) {
                uint64_t n = 0, promoting = 0, plain = 0;
                std::string example, line;
                for (const Decided& d : decided) {
                    const Table::Key k = Table::keyOf(d.idx);
                    if (!(d.raw & 1) || k.clsSente != cs || k.clsGote != cg || k.stm != stm) continue;
                    ++n;
                    Table::setPosition(d.idx, pos);
                    successors(pos, legal, succ);
                    for (const Succ& s : succ)
                        if (!s.capture && tb.raw(s.child) == d.raw - 1) ++(s.move.promote ? promoting : plain);
                    if (example.empty() || d.raw > uint8_t(std::atoi(line.c_str()))) {
                        example = toSfen(pos, 1);
                        line = std::to_string(int(d.raw)) + " plies: " + lineOfBestPlay(tb, pos);
                    }
                }
                if (!n) continue;
                std::printf("| %s | %s | %s | %s | %s | %s | `%s` | %s |\n", shortClass(cs), shortClass(cg),
                            stm == SENTE ? "Sente" : "Gote", withCommas(n).c_str(), withCommas(promoting).c_str(),
                            withCommas(plain).c_str(), example.c_str(), line.c_str());
            }

    // ---- check and the perpetual-check rule in the drawn positions
    struct Draws {
        uint64_t positions = 0, inCheck = 0, hasCheckingDraw = 0, onlyCheckingDraws = 0;
    };
    std::vector<Draws> perThread(size_t(threads) * size_t(tables) * 2);
    const int units = tables * NSQ;
    parallelUnits(units, threads, [&](int unit, int thread) {
        Position p;
        MoveList l;
        std::vector<Succ> su;
        for (size_t idx = size_t(unit) * NSQ * 2; idx < size_t(unit + 1) * NSQ * 2; ++idx) {
            if (tb.raw(idx) != Table::kDraw) continue;
            const Table::Key k = Table::keyOf(idx);
            Draws& d = perThread[(size_t(thread) * size_t(tables) + size_t(k.clsSente * Table::kClasses + k.clsGote)) * 2 + size_t(k.stm)];
            Table::setPosition(idx, p);
            successors(p, l, su);
            bool quiet = false, checking = false;
            for (const Succ& s : su) {
                if (s.capture || tb.raw(s.child) != Table::kDraw) continue;
                (s.check ? checking : quiet) = true;
            }
            ++d.positions;
            const bool checked = inCheck(p, k.stm);
            d.inCheck += checked;
            d.hasCheckingDraw += checking;
            d.onlyCheckingDraws += !quiet;
        }
    });
    std::printf("\n## Check in the drawn positions\n\n");
    std::printf("A move gives check if the mover could capture the other royal with its next move. \"Quiet\" is a move\n"
                "that does not give check. \"Keeps the draw\": the position after the move is a draw in the table.\n\n");
    std::printf("| Sente | Gote | to move | drawn positions | side to move is in check | has a checking move that keeps the draw | "
                "has no quiet move that keeps the draw |\n| --- | --- | --- | --- | --- | --- | --- |\n");
    uint64_t noQuiet = 0;
    for (int cs = 0; cs < Table::kClasses; ++cs)
        for (int cg = 0; cg < Table::kClasses; ++cg)
            for (int stm = 0; stm < 2; ++stm) {
                Draws d;
                for (int t = 0; t < threads; ++t) {
                    const Draws& x = perThread[(size_t(t) * size_t(tables) + size_t(cs * Table::kClasses + cg)) * 2 + size_t(stm)];
                    d.positions += x.positions;
                    d.inCheck += x.inCheck;
                    d.hasCheckingDraw += x.hasCheckingDraw;
                    d.onlyCheckingDraws += x.onlyCheckingDraws;
                }
                noQuiet += d.onlyCheckingDraws;
                std::printf("| %s | %s | %s | %s | %s | %s | %s |\n", shortClass(cs), shortClass(cg), stm == SENTE ? "Sente" : "Gote",
                            withCommas(d.positions).c_str(), withCommas(d.inCheck).c_str(), withCommas(d.hasCheckingDraw).c_str(),
                            withCommas(d.onlyCheckingDraws).c_str());
            }
    std::printf("\nDrawn positions in which the side to move has no quiet move that keeps the draw: %s.\n", withCommas(noQuiet).c_str());
    return 0;
}

// ---------------------------------------------------------------- play-outs

struct PlayoutCounts {
    uint64_t positions = 0, lines = 0, failures = 0;
    int longest = 0;
};

// Plays a decided position out with the game rules (Game: capture, repetition, perpetual check).
// The side that wins plays every move the table calls best; the side that loses plays every legal
// move. Every line must end with the capture of the loser's royal, after at most `raw` plies.
void playDecided(const Table& tb, Game& game, Side winner, int pliesLeft, int ply, PlayoutCounts& c) {
    const Status st = game.status();
    if (st.over) {
        ++c.lines;
        c.longest = std::max(c.longest, ply);
        if (st.reason != EndReason::RoyalsCaptured || st.winner != winner) ++c.failures;
        return;
    }
    size_t idx;
    if (pliesLeft <= 0 || !Table::indexOf(game.pos, idx)) {
        ++c.lines;
        ++c.failures;
        return;
    }
    const uint8_t raw = tb.raw(idx);
    const bool winnerToMove = game.pos.stm == winner;
    if (raw == Table::kDraw || bool(raw & 1) != winnerToMove || int(raw) > pliesLeft) {
        ++c.lines;
        ++c.failures;
        return;
    }
    MoveList legal;
    std::vector<Succ> succ;
    Position before = game.pos;
    successors(before, legal, succ);
    for (const Succ& s : succ) {
        if (winnerToMove) {
            const bool best = raw == 1 ? s.capture : (!s.capture && tb.raw(s.child) == raw - 1);
            if (!best) continue;
        }
        Game next = game;
        next.play(s.move, &s.cap);
        playDecided(tb, next, winner, pliesLeft - 1, ply + 1, c);
    }
}

int cmdPlayout(const Table& tb, long drawSamples, int maxPlies, uint64_t seed) {
    // 1. every decided position
    PlayoutCounts byValue[256];
    Position pos;
    for (size_t idx = 0; idx < Table::kEntries; ++idx) {
        const uint8_t raw = tb.raw(idx);
        if (raw == Table::kNone || raw == Table::kDraw) continue;
        Table::setPosition(idx, pos);
        Game game(pos);
        const Side winner = (raw & 1) ? pos.stm : other(pos.stm);
        ++byValue[raw].positions;
        playDecided(tb, game, winner, raw, 0, byValue[raw]);
    }
    std::printf("## Decided positions played out\n\n");
    std::printf("Every decided position of the table, played with the game rules of the engine (`Game`: capture of the\n"
                "last royal, fourfold repetition, perpetual check). The winner plays every move that the table calls\n"
                "best, the loser every legal move. A line fails if it does not end with the capture of the loser's\n"
                "royal within the distance of the table.\n\n");
    std::printf("| distance | positions | lines played | longest line (plies) | failures |\n| --- | --- | --- | --- | --- |\n");
    uint64_t failures = 0;
    for (int v = 1; v <= tb.maxDtm(); ++v) {
        std::printf("| %d | %s | %s | %d | %s |\n", v, withCommas(byValue[v].positions).c_str(), withCommas(byValue[v].lines).c_str(),
                    byValue[v].longest, withCommas(byValue[v].failures).c_str());
        failures += byValue[v].failures;
    }

    // 2. a sample of the draws
    std::printf("\n## Drawn positions played out\n\n");
    std::printf("%ld drawn positions drawn at random (seed %llu), the same number for each pair of royals. From each, two\n"
                "games of at most %d plies, one with Sente and one with Gote as the attacker. The attacker plays a move\n"
                "that does not lose, by one of three policies in turn: at random; a checking move if there is one,\n"
                "otherwise at random; the move that brings its royal nearest to the other. The defender plays, at\n"
                "random, a quiet move that keeps the draw. A game fails if the defender has no such move, if a\n"
                "position is not a draw in the table, or if the game ends in any way other than a draw by repetition\n"
                "or a loss of the attacker by its own perpetual check.\n\n",
                drawSamples, (unsigned long long)seed, maxPlies);
    Rng rng(seed);
    MoveList legal;
    std::vector<Succ> succ;
    uint64_t games = 0, plies = 0, drawFailures = 0, repetitionDraws = 0, perpetual = 0, reachedLimit = 0, attackerChecks = 0,
             defenderInCheck = 0;
    const int tables = Table::kClasses * Table::kClasses;
    for (long n = 0; n < drawSamples; ++n) {
        size_t idx;
        do {
            idx = (size_t(n % tables) * NSQ * NSQ + size_t(rng.below(uint64_t(NSQ) * NSQ))) * 2 + size_t(rng.below(2));
        } while (tb.raw(idx) != Table::kDraw);
        for (int a = 0; a < 2; ++a) {
            const Side attacker = Side(a);
            const int policy = int((n + a) % 3);
            Table::setPosition(idx, pos);
            Game game(pos);
            ++games;
            bool failed = false;
            int ply = 0;
            for (; ply < maxPlies; ++ply) {
                const Status st = game.status();
                if (st.over) {
                    if (st.reason == EndReason::RepetitionDraw) ++repetitionDraws;
                    else if (st.reason == EndReason::PerpetualCheck && st.winner == other(attacker)) ++perpetual;   // the attacker's own choice
                    else failed = true;
                    break;
                }
                size_t here;
                if (!Table::indexOf(game.pos, here) || tb.raw(here) != Table::kDraw) {
                    failed = true;
                    break;
                }
                Position p = game.pos;
                successors(p, legal, succ);
                std::vector<int> choice;
                const bool attackerToMove = game.pos.stm == attacker;
                if (attackerToMove) {
                    // moves that do not lose: the defender, to move after them, has no win
                    std::vector<int> safe, checking;
                    for (size_t i = 0; i < succ.size(); ++i) {
                        if (succ[i].capture || (tb.raw(succ[i].child) & 1)) continue;   // a capture cannot be there in a draw
                        safe.push_back(int(i));
                        if (succ[i].check) checking.push_back(int(i));
                    }
                    if (policy == 1 && !checking.empty()) {
                        choice = checking;
                    } else if (policy == 2) {
                        int bestDistance = 1 << 30;
                        const Table::Key k = Table::keyOf(here);
                        const Sq target = attacker == SENTE ? k.gote : k.sente;
                        for (int i : safe) {
                            const Sq to = succ[size_t(i)].move.to;
                            const int d = std::max(std::abs(sqX(to) - sqX(target)), std::abs(sqY(to) - sqY(target))) * 100 +
                                          std::abs(sqX(to) - sqX(target)) + std::abs(sqY(to) - sqY(target));
                            if (d < bestDistance) {
                                bestDistance = d;
                                choice.assign(1, i);
                            } else if (d == bestDistance) {
                                choice.push_back(i);
                            }
                        }
                    } else {
                        choice = safe;
                    }
                } else {
                    defenderInCheck += inCheck(game.pos, game.pos.stm);
                    for (size_t i = 0; i < succ.size(); ++i)
                        if (!succ[i].capture && !succ[i].check && tb.raw(succ[i].child) == Table::kDraw) choice.push_back(int(i));
                }
                if (choice.empty()) {
                    failed = true;
                    break;
                }
                const Succ& s = succ[size_t(choice[rng.below(choice.size())])];
                if (attackerToMove) attackerChecks += s.check;
                game.play(s.move, &s.cap);
            }
            plies += uint64_t(ply);
            reachedLimit += ply == maxPlies;
            drawFailures += failed;
        }
    }
    std::printf("| games | plies | attacker's checks | defender to move in check | ended: %d plies reached | ended: fourfold repetition, draw | "
                "ended: the attacker repeated with checks only and lost | failures |\n| --- | --- | --- | --- | --- | --- | --- | --- |\n",
                maxPlies);
    std::printf("| %s | %s | %s | %s | %s | %s | %s | %s |\n", withCommas(games).c_str(), withCommas(plies).c_str(),
                withCommas(attackerChecks).c_str(), withCommas(defenderInCheck).c_str(), withCommas(reachedLimit).c_str(),
                withCommas(repetitionDraws).c_str(), withCommas(perpetual).c_str(), withCommas(drawFailures).c_str());
    return failures || drawFailures ? 1 : 0;
}

// ---------------------------------------------------------------- probe

int cmdProbe(const Table& tb, const char* sfen) {
    Position pos;
    const std::string error = loadSfen(sfen, pos);
    if (!error.empty()) {
        std::fprintf(stderr, "tb probe: %s\n", error.c_str());
        return 1;
    }
    size_t idx;
    if (!Table::indexOf(pos, idx)) {
        std::printf("not covered: the table has the positions with exactly one royal on each side and no other piece\n");
        return 1;
    }
    const uint8_t raw = tb.raw(idx);
    std::printf("%s\n", valueText(raw, pos.stm).c_str());
    if (raw != Table::kDraw) std::printf("line %s\n", lineOfBestPlay(tb, pos).c_str());
    return 0;
}

// ---------------------------------------------------------------- records

// Follows move records through the table. One line per game, tab separated:
//   game number in the input; plies in the record; ply of the first position that the table covers
//   (-1: none); its SFEN; its value; the number of covered positions; of these, draws; decided
//   positions; the ply and value of the first decided position (-1 and "-": none); the end of the
//   record by the rules of the game.
int cmdRecords(const Table& tb, const char* path) {
    std::ifstream file;
    if (std::strcmp(path, "-") != 0) {
        file.open(path);
        if (!file) {
            std::fprintf(stderr, "tb records: cannot read %s\n", path);
            return 1;
        }
    }
    std::istream& in = std::strcmp(path, "-") == 0 ? std::cin : file;
    std::printf("game\tplies\tfirst_covered_ply\tfirst_covered_sfen\tfirst_covered_value\tcovered\tcovered_draws\tcovered_decided\t"
                "first_decided_ply\tfirst_decided_value\tfirst_decided_sfen\tend\n");
    std::string line;
    std::vector<std::string> block;
    long gameNumber = 0;
    auto finish = [&]() {
        if (block.empty()) return;
        Position start;
        if (!loadSfen(block[0], start).empty()) {
            std::fprintf(stderr, "tb records: game %ld does not start with an SFEN\n", gameNumber);
            block.clear();
            ++gameNumber;
            return;
        }
        Game game(start);
        MoveList legal;
        std::vector<Alias> aliases;
        long firstCovered = -1, covered = 0, draws = 0, decided = 0, firstDecided = -1;
        std::string firstSfen = "-", firstValue = "-", firstDecidedValue = "-", firstDecidedSfen = "-";
        size_t ply = 0;
        auto look = [&]() {
            size_t idx;
            if (game.pos.gameOver() || !Table::indexOf(game.pos, idx)) return;
            const uint8_t raw = tb.raw(idx);
            ++covered;
            if (firstCovered < 0) {
                firstCovered = long(ply);
                firstSfen = toSfen(game.pos, int(ply) + 1);
                firstValue = valueText(raw, game.pos.stm);
            }
            if (raw == Table::kDraw) {
                ++draws;
            } else {
                ++decided;
                if (firstDecided < 0) {
                    firstDecided = long(ply);
                    firstDecidedValue = valueText(raw, game.pos.stm);
                    firstDecidedSfen = toSfen(game.pos, int(ply) + 1);
                }
            }
        };
        look();
        bool bad = false;
        for (ply = 1; ply < block.size(); ++ply) {
            generateLegal(game.pos, legal, &aliases);
            const int i = findMove(legal, aliases, block[ply]);
            if (i < 0) {
                std::fprintf(stderr, "tb records: game %ld, ply %zu: %s is not a move\n", gameNumber, ply, block[ply].c_str());
                bad = true;
                break;
            }
            game.play(legal[size_t(i)], legal.capsOf(legal[size_t(i)]));
            look();
        }
        const Status st = game.status();
        if (!bad)
            std::printf("%ld\t%zu\t%ld\t%s\t%s\t%ld\t%ld\t%ld\t%ld\t%s\t%s\t%s\n", gameNumber, block.size() - 1, firstCovered,
                        firstSfen.c_str(), firstValue.c_str(), covered, draws, decided, firstDecided, firstDecidedValue.c_str(),
                        firstDecidedSfen.c_str(), st.text().c_str());
        block.clear();
        ++gameNumber;
    };
    while (std::getline(in, line)) {
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
        if (line.empty()) finish();
        else block.push_back(line);
    }
    finish();
    return 0;
}

}  // namespace

int tablebaseMain(int argc, char** argv) {
    if (argc < 2) return tbUsage();
    const std::string cmd = argv[0];
    const char* path = argv[1];
    const int threads = std::max(1, std::atoi(option(argc - 2, argv + 2, "--threads",
                                                     std::to_string(std::thread::hardware_concurrency()).c_str())));
    if (cmd == "generate") {
        Table tb;
        tb.generate(threads, stderr);
        std::string error;
        if (!tb.save(path, &error)) {
            std::fprintf(stderr, "tb: %s\n", error.c_str());
            return 1;
        }
        std::printf("wrote %s: %zu entries, largest distance %d\n", path, Table::kEntries, tb.maxDtm());
        return 0;
    }
    Table tb;
    if (!loadTable(path, tb)) return 1;
    if (cmd == "verify") return tb.verify(threads, stdout) ? 1 : 0;
    if (cmd == "stats") return cmdStats(tb, threads);
    if (cmd == "playout")
        return cmdPlayout(tb, std::atol(option(argc - 2, argv + 2, "--draws", "9000")), std::atoi(option(argc - 2, argv + 2, "--plies", "400")),
                          std::strtoull(option(argc - 2, argv + 2, "--seed", "20261208"), nullptr, 10));
    if (cmd == "probe" && argc >= 3) return cmdProbe(tb, argv[2]);
    if (cmd == "records" && argc >= 3) return cmdRecords(tb, argv[2]);
    return tbUsage();
}

}  // namespace tk
