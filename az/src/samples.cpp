#include "samples.h"

#include <atomic>
#include <cstring>
#include <mutex>
#include <thread>

namespace tkaz {

void sampleToPosition(const Sample& s, Position& pos, Context& ctx) {
    pos.clear();
    for (int i = 0; i < NSQ; ++i)
        if (s.board[i]) pos.put(Sq(i), Piece(s.board[i]));
    pos.stm = Side(s.stm);
    pos.hash = pos.computeHash();
    ctx.occurrences = s.occurrences ? s.occurrences : 1;
    ctx.sinceIrreversible = s.sinceIrreversible;
    ctx.ply = int(s.ply);
    ctx.lastKnown = s.lastKnown != 0;
    ctx.lastFrom = Sq(s.lastFrom);
    ctx.lastTo = Sq(s.lastTo);
    ctx.lastCaptured.assign(s.lastCaptured, s.lastCaptured + std::min<int>(s.lastNcap, 36));
}

std::string sampleFromSfen(const std::string& sfen, Sample& out) {
    Position pos;
    int moveNumber = 1;
    const std::string err = loadSfen(sfen, pos, &moveNumber);
    if (!err.empty()) return err;
    std::memset(&out, 0, sizeof(out));
    for (int i = 0; i < NSQ; ++i) out.board[i] = pos.board[i];
    out.stm = uint8_t(pos.stm);
    out.occurrences = 1;
    out.ply = uint32_t(moveNumber > 0 ? moveNumber - 1 : 0);
    out.played = -1;
    for (int16_t& m : out.win3Moves) m = -1;
    return "";
}

namespace {

int playerCode(const std::string& name) {
    return name == "random" ? 0 : name == "avoid" ? 1 : name == "nomate" ? 2 : 3;
}

// What is kept of every position of a game until the game is over.
struct PlyState {
    Sample s;                 // board, context, mover; labels filled at the end
    uint16_t playedEngine;    // index of the move played in the engine's legal list
    float material[2];        // of Sente and Gote, royals not counted
    uint8_t royals[2];
    uint8_t win;              // 0 none, 1 win in 1, 3 win in 3 (only looked for in tactics mode)
};

double nonRoyalMaterial(const PieceValues& v, const Position& pos, Side side) {
    double sum = 0;
    for (int s = 0; s < NSQ; ++s) {
        const Piece p = pos.board[s];
        if (p && sideOf(p) == side && !g_info[p].royal) sum += v.of(p);
    }
    return sum;
}

}  // namespace

long writeSamples(const SampleOptions& opt, const PieceValues& values, const std::string& path) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) return -1;
    SampleFileHeader header{};
    std::memcpy(header.magic, kSampleMagic, 8);
    header.recordSize = sizeof(Sample);
    std::fwrite(&header, sizeof(header), 1, f);
    std::mutex mu;
    std::atomic<long> next{0};
    long written = 0, gamesDone = 0;
    auto worker = [&]() {
        std::unique_ptr<Player> pa = makePlayer(opt.a, &values), pb = makePlayer(opt.b, &values);
        Encoder enc(values);
        Encoded e;
        std::vector<PlyState> plies;
        std::vector<Sample> out;
        MoveList legal;
        while (true) {
            const long j = next.fetch_add(1);
            if (j >= opt.games) return;
            const long k = opt.first + j;
            const uint64_t seed = splitmix64(opt.seed * 0x9E3779B97F4A7C15ULL + uint64_t(k));
            const bool aSente = k % 2 == 0;
            Player& sente = aSente ? *pa : *pb;
            Player& gote = aSente ? *pb : *pa;
            Position start;
            loadSfen(kStartSfen, start);
            Game game(start);
            Rng rng(seed), pick(splitmix64(seed ^ 0x5A17E5ULL));
            plies.clear();
            Status status;
            bool hitLimit = false;
            int sinceIrreversible = 0;
            Sample last{};   // only the last-move fields are used
            while (true) {
                generateLegal(game.pos, legal);
                status = game.status(legal.size() ? 1 : 0);
                if (status.over) break;
                if (int(game.plies()) >= opt.limit) {
                    hitLimit = true;
                    break;
                }
                const Side by = game.pos.stm;
                PlyState st{};
                for (int i = 0; i < NSQ; ++i) st.s.board[i] = game.pos.board[i];
                st.s.stm = uint8_t(by);
                st.s.occurrences = uint8_t(std::min(game.seen(game.pos).count, 255));
                st.s.sinceIrreversible = uint16_t(std::min(sinceIrreversible, 65535));
                st.s.ply = uint32_t(game.plies());
                st.s.game = uint32_t(k);
                st.s.lastKnown = last.lastKnown;
                st.s.lastNcap = last.lastNcap;
                st.s.lastFrom = last.lastFrom;
                st.s.lastTo = last.lastTo;
                std::memcpy(st.s.lastCaptured, last.lastCaptured, sizeof(last.lastCaptured));
                st.s.moverPlayer = uint8_t(playerCode((by == SENTE) == aSente ? opt.a : opt.b));
                st.s.legal = uint16_t(legal.size());
                st.material[0] = float(nonRoyalMaterial(values, game.pos, SENTE));
                st.material[1] = float(nonRoyalMaterial(values, game.pos, GOTE));
                st.royals[0] = uint8_t(game.pos.royals[0]);
                st.royals[1] = uint8_t(game.pos.royals[1]);
                if (opt.tactics) {
                    if (findWinIn1(game.pos, legal) >= 0) st.win = 1;
                    else if (findWinIn3(game.pos, legal) >= 0) st.win = 3;
                }
                const int i = (by == SENTE ? sente : gote).choose(game, legal, rng);
                st.playedEngine = uint16_t(i);
                const Move& m = legal[size_t(i)];
                last.lastKnown = 1;
                last.lastFrom = uint16_t(m.from);
                last.lastTo = uint16_t(m.to);
                last.lastNcap = uint8_t(std::min<int>(m.ncap, 36));
                for (int c = 0; c < last.lastNcap; ++c) last.lastCaptured[c] = uint16_t(legal.capsOf(m)[c]);
                sinceIrreversible = (m.ncap || m.promote) ? 0 : sinceIrreversible + 1;
                plies.push_back(st);
                game.play(m, legal.capsOf(m));
            }
            const int total = int(plies.size());
            // the position after the last ply, for the horizons
            const float endMaterial[2] = {float(nonRoyalMaterial(values, game.pos, SENTE)), float(nonRoyalMaterial(values, game.pos, GOTE))};
            const uint8_t endRoyals[2] = {uint8_t(game.pos.royals[0]), uint8_t(game.pos.royals[1])};
            const int winner = hitLimit ? -1 : status.winner;
            // which plies to write
            std::vector<std::pair<int, uint8_t>> chosen;
            if (opt.tactics) {
                std::vector<int> quiet;
                for (int t = 0; t < total; ++t)
                    if (!plies[size_t(t)].win) quiet.push_back(t);
                for (int t = 0; t < total; ++t) {
                    if (plies[size_t(t)].win != 3) continue;
                    chosen.emplace_back(t, 2);
                    // one position shortly before it, and one from anywhere in the game, both without a win
                    std::vector<int> near;
                    for (int q = std::max(0, t - 30); q < t; ++q)
                        if (!plies[size_t(q)].win) near.push_back(q);
                    if (!near.empty()) chosen.emplace_back(near[pick.below(near.size())], 3);
                    if (!quiet.empty()) chosen.emplace_back(quiet[pick.below(quiet.size())], 3);
                }
            } else {
                for (int t = 0; t < total; ++t) {
                    const bool inTail = winner >= 0 && t >= total - opt.tail;
                    const double u = double(pick.next() >> 11) * 0x1.0p-53;
                    if (u < opt.rate) chosen.emplace_back(t, 0);
                    else if (inTail && u < opt.rate + opt.tailRate) chosen.emplace_back(t, 1);
                }
            }
            out.clear();
            for (const auto& [t, stratum] : chosen) {
                const PlyState& st = plies[size_t(t)];
                Sample s = st.s;
                const Side by = Side(s.stm);
                s.result = int8_t(winner < 0 ? 0 : winner == by ? 1 : -1);
                s.endKind = uint8_t(hitLimit ? 2 : winner < 0 ? 1 : 0);
                s.pliesToEnd = uint32_t(total - t);
                s.stratum = stratum;
                // the played move and the wins, in the encoder's order
                Position pos;
                Context ctx;
                sampleToPosition(s, pos, ctx);
                generateLegal(pos, legal);
                enc.sortMoves(pos, legal, e);
                std::vector<int16_t> sortedIndex(legal.size());
                for (size_t q = 0; q < legal.size(); ++q) sortedIndex[e.order[q]] = int16_t(q);
                s.played = sortedIndex[st.playedEngine];
                for (int16_t& w : s.win3Moves) w = -1;
                s.win1 = findWinIn1(pos, legal) >= 0 ? 1 : 0;
                if (!s.win1) {
                    int count = 0;
                    for (int w = 0; (w = findWinIn3(pos, legal, w)) >= 0; ++w) {
                        if (count < 8) s.win3Moves[count] = sortedIndex[size_t(w)];
                        ++count;
                    }
                    s.win3 = count ? 1 : 0;
                    s.win3Count = uint8_t(std::min(count, 255));
                }
                const int horizons[2] = {16, 64};
                for (int h = 0; h < 2; ++h) {
                    const int u = t + horizons[h];
                    const bool reached = u <= total;
                    const float* mat = u < total ? plies[size_t(u)].material : endMaterial;
                    const uint8_t* roy = u < total ? plies[size_t(u)].royals : endRoyals;
                    const float before = st.material[by] - st.material[by ^ 1];
                    s.material[h] = (mat[by] - mat[by ^ 1]) - before;
                    s.moverLosesRoyal[h] = roy[by] < st.royals[by] ? 1 : 0;
                    s.oppLosesRoyal[h] = roy[by ^ 1] < st.royals[by ^ 1] ? 1 : 0;
                    s.horizonReached[h] = reached ? 1 : 0;
                }
                out.push_back(s);
            }
            std::lock_guard<std::mutex> lock(mu);
            if (!out.empty()) std::fwrite(out.data(), sizeof(Sample), out.size(), f);
            written += long(out.size());
            if (++gamesDone % 200 == 0 || gamesDone == opt.games)
                std::fprintf(stderr, "%ld/%ld games, %ld samples\n", gamesDone, opt.games, written);
        }
    };
    std::vector<std::thread> pool;
    for (int t = 0; t < std::max(opt.threads, 1); ++t) pool.emplace_back(worker);
    for (std::thread& th : pool) th.join();
    header.count = uint64_t(written);
    std::fseek(f, 0, SEEK_SET);
    std::fwrite(&header, sizeof(header), 1, f);
    std::fclose(f);
    return written;
}

}  // namespace tkaz
