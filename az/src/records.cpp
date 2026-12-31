#include "records.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

namespace tkaz {

uint16_t toHalf(float x) {
    uint32_t b;
    std::memcpy(&b, &x, 4);
    const uint32_t sign = (b >> 16) & 0x8000u;
    const int32_t exp = int32_t((b >> 23) & 0xFF) - 127 + 15;
    uint32_t man = b & 0x7FFFFFu;
    if (((b >> 23) & 0xFF) == 0xFF) return uint16_t(sign | 0x7C00u | (man ? 0x200u : 0));      // inf, nan
    if (exp >= 31) return uint16_t(sign | 0x7C00u);                                            // too large: inf
    if (exp <= 0) {
        if (exp < -10) return uint16_t(sign);                                                  // too small: 0
        man |= 0x800000u;
        const uint32_t shift = uint32_t(14 - exp);
        uint32_t h = man >> shift;
        const uint32_t rest = man & ((1u << shift) - 1), half = 1u << (shift - 1);
        if (rest > half || (rest == half && (h & 1))) ++h;
        return uint16_t(sign | h);
    }
    uint32_t h = uint32_t(exp) << 10 | man >> 13;
    const uint32_t rest = man & 0x1FFFu;
    if (rest > 0x1000u || (rest == 0x1000u && (h & 1))) ++h;       // may carry into the exponent: still right
    return uint16_t(sign | h);
}

float fromHalf(uint16_t h) {
    const uint32_t sign = uint32_t(h & 0x8000u) << 16;
    uint32_t exp = (h >> 10) & 0x1F, man = h & 0x3FFu, b;
    if (exp == 0) {
        if (man == 0) {
            b = sign;
        } else {
            int e = -1;
            do {
                ++e;
                man <<= 1;
            } while (!(man & 0x400u));
            b = sign | uint32_t(127 - 15 - e) << 23 | (man & 0x3FFu) << 13;
        }
    } else if (exp == 31) {
        b = sign | 0x7F800000u | man << 13;
    } else {
        b = sign | (exp + 127 - 15) << 23 | man << 13;
    }
    float x;
    std::memcpy(&x, &b, 4);
    return x;
}

const char* episodeEndName(EpisodeEnd e) {
    static const char* const names[] = {"none", "royals", "repetition", "mutual-perpetual", "perpetual-check", "no-move",
                                        "move-limit", "truncated", "bare-royals"};
    return unsigned(e) < 9 ? names[unsigned(e)] : "?";
}

bool parseAgent(const std::string& text, AgentSpec& out) {
    const size_t colon = text.find(':');
    const std::string name = text.substr(0, colon);
    if (name == "net" || name == "policy") {
        out.kind = AgentKind::Search;
        if (name == "policy") out.params.n = 0;
        if (colon != std::string::npos) {
            char* endp = nullptr;
            const unsigned long id = std::strtoul(text.c_str() + colon + 1, &endp, 10);
            if (endp == text.c_str() + colon + 1 || *endp) return false;
            out.network = uint32_t(id);
        }
        return true;
    }
    if (colon != std::string::npos) return false;
    if (name == "baseline") out.kind = AgentKind::Baseline;
    else if (name == "random") out.kind = AgentKind::Random;
    else if (name == "avoid") out.kind = AgentKind::Avoid;
    else if (name == "nomate") out.kind = AgentKind::NoMate;
    else return false;
    return true;
}

void advanceContext(Context& ctx, const Move& m, const Sq* caps) {
    ++ctx.ply;
    ctx.sinceIrreversible = (m.ncap || m.promote) ? 0 : ctx.sinceIrreversible + 1;
    ctx.occurrences = 1;
    ctx.lastKnown = true;
    ctx.lastFrom = m.from;
    ctx.lastTo = m.to;
    ctx.lastCaptured.assign(caps, caps + m.ncap);
}

// ---------------------------------------------------------------- writing

namespace {

AgentRecord agentRecord(const AgentSpec& a) {
    AgentRecord r{};
    r.kind = uint8_t(a.kind);
    r.rootTest = a.params.rootTest;
    r.sampleFromImproved = a.params.sampleFromImproved;
    r.rootWins = a.params.rootWins;
    r.network = a.network;
    r.m = uint16_t(a.params.m);
    r.n = uint16_t(a.params.n);
    r.fastM = uint16_t(a.fastM);
    r.fastN = uint16_t(a.fastN);
    r.fullProb = a.fullProb;
    r.cVisit = a.params.cVisit;
    r.cScale = a.params.cScale;
    r.gumbelScale = a.params.gumbelScale;
    r.priorBoost = a.params.priorBoost;
    r.materialBlend = a.params.materialBlend;
    r.materialScale = a.params.materialFlat ? -a.params.materialScale : a.params.materialScale;
    r.rootPriorTemp = a.params.rootPriorTemp;
    return r;
}

template <class T>
void append(std::vector<uint8_t>& to, const T& x) {
    const uint8_t* p = reinterpret_cast<const uint8_t*>(&x);
    to.insert(to.end(), p, p + sizeof(T));
}

void halves(uint16_t out[3], const Wdl& v) {
    out[0] = toHalf(v.w);
    out[1] = toHalf(v.d);
    out[2] = toHalf(v.l);
}

PlyRecord plyOf(const Move* m) {
    PlyRecord p{};
    if (m) {
        p.from = uint16_t(m->from);
        p.to = uint16_t(m->to);
        for (int k = 0; k < 3; ++k) p.mid[k] = uint16_t(m->mid[k]);
        p.nLand = m->nLand;
        p.promote = m->promote;
        p.ncap = m->ncap;
    }
    p.sorted = 0xFFFF;
    return p;
}

}  // namespace

void GameRecorder::begin(const GameStart& s) {
    h_ = GameHeader{};
    h_.seed = s.seed;
    h_.job = s.job;
    h_.archiveId = s.archiveId;
    h_.startKind = s.startKind;
    h_.senteAgent = s.senteAgent;
    h_.winner = -1;
    h_.startPly = uint32_t(s.ctx.ply);
    h_.horizon = s.horizon;
    h_.moveLimit = s.moveLimit;
    h_.startSinceIrreversible = uint16_t(std::min(s.ctx.sinceIrreversible, 65535));
    h_.flags = s.flags;
    h_.flags2 = s.flags2;
    h_.lastKnown = s.ctx.lastKnown;
    h_.lastNcap = uint8_t(std::min<size_t>(s.ctx.lastCaptured.size(), 36));
    h_.lastFrom = uint16_t(s.ctx.lastFrom);
    h_.lastTo = uint16_t(s.ctx.lastTo);
    for (int k = 0; k < h_.lastNcap; ++k) h_.lastCaptured[k] = uint16_t(s.ctx.lastCaptured[size_t(k)]);
    h_.agent[0] = agentRecord(s.agent[0]);
    h_.agent[1] = agentRecord(s.agent[1]);
    startSfen_ = s.sfen;
    plies_.clear();
    pool_.clear();
    out_.clear();
}

void GameRecorder::values(PlyRecord& p, const SearchResult& r) {
    halves(p.raw, r.raw);
    halves(p.played, r.played);
    halves(p.mix, r.mix);
}

void GameRecorder::detail(PlyRecord& p, const SearchResult& r) {
    p.flags |= kPlyDetail;
    DetailHeader d{};
    d.visited = uint16_t(r.moves.size());
    d.unsafe = uint16_t(r.unsafeMoves);
    d.rootTested = uint8_t(std::min(r.rootTested, 255));
    d.rootFired = uint8_t(std::min(r.rootFired, 255));
    append(pool_, d);
    for (float x : r.logits) append(pool_, toHalf(x));
    for (const RootMove& m : r.moves) {
        VisitRecord v{};
        v.move = m.move;
        v.visits = m.visits;
        halves(v.q, m.q);
        v.provenLoss = m.provenLoss;
        append(pool_, v);
    }
    if (h_.flags & kGameNearDetail)
        for (const RootMove& m : r.moves) {
            append(pool_, toHalf(m.hasNear ? m.near : std::numeric_limits<float>::quiet_NaN()));
            append(pool_, toHalf(m.bonus));
        }
}

void GameRecorder::addSearch(const Move& m, const Sq* caps, const SearchResult& r, bool full, bool withDetail) {
    PlyRecord p = plyOf(&m);
    p.kind = uint8_t(r.kind);
    p.flags = full ? kPlyFull : 0;
    p.sorted = uint16_t(r.move);
    p.engineIndex = uint16_t(r.engineMove);
    p.legal = uint16_t(r.legalMoves);
    values(p, r);
    p.pool = uint32_t(pool_.size());
    for (int k = 0; k < m.ncap; ++k) append(pool_, uint16_t(caps[k]));
    if (withDetail && r.kind == RootKind::Searched) detail(p, r);
    plies_.push_back(p);
}

void GameRecorder::addEngine(const Move& m, const Sq* caps, int engineIndex, int legal) {
    PlyRecord p = plyOf(&m);
    p.kind = kPlyEngine;
    p.engineIndex = uint16_t(engineIndex);
    p.legal = uint16_t(legal);
    p.pool = uint32_t(pool_.size());
    for (int k = 0; k < m.ncap; ++k) append(pool_, uint16_t(caps[k]));
    plies_.push_back(p);
}

void GameRecorder::addFinal(const SearchResult& r, bool full, bool withDetail) {
    PlyRecord p = plyOf(nullptr);
    p.kind = uint8_t(r.kind);
    p.flags = uint8_t(kPlyNoMove | (full ? kPlyFull : 0));
    p.legal = uint16_t(r.legalMoves);
    values(p, r);
    p.pool = uint32_t(pool_.size());
    if (withDetail && r.kind == RootKind::Searched) detail(p, r);
    plies_.push_back(p);
}

void GameRecorder::end(EpisodeEnd e, int winner, const std::string& finalSfen) {
    h_.end = uint8_t(e);
    h_.winner = int8_t(winner);
    h_.plyCount = uint32_t(plies_.size());
    h_.poolBytes = uint32_t(pool_.size());
    h_.startSfenBytes = uint16_t(startSfen_.size());
    h_.finalSfenBytes = uint16_t(finalSfen.size());
    h_.size = uint32_t(sizeof(GameHeader) + startSfen_.size() + finalSfen.size());
    const uint32_t total = uint32_t(h_.size + plies_.size() * sizeof(PlyRecord) + pool_.size());
    out_.clear();
    out_.reserve(total + 4);
    append(out_, total);
    append(out_, h_);
    out_.insert(out_.end(), startSfen_.begin(), startSfen_.end());
    out_.insert(out_.end(), finalSfen.begin(), finalSfen.end());
    const uint8_t* p = reinterpret_cast<const uint8_t*>(plies_.data());
    out_.insert(out_.end(), p, p + plies_.size() * sizeof(PlyRecord));
    out_.insert(out_.end(), pool_.begin(), pool_.end());
}

// ---------------------------------------------------------------- reading

bool writeGameFileHeader(std::FILE* f) { return std::fwrite(kGameMagic, 1, 8, f) == 8; }

std::string readGameFileHeader(std::FILE* f) {
    char magic[8];
    if (std::fread(magic, 1, 8, f) != 8 || std::memcmp(magic, kGameMagic, 8) != 0) return "not a game record file";
    return "";
}

std::string parseGame(const uint8_t* data, size_t total, GameData& out) {
    if (total < sizeof(GameHeader)) return "a game record is cut short";
    std::memcpy(&out.h, data, sizeof(GameHeader));
    const GameHeader& h = out.h;
    const uint64_t need = uint64_t(h.size) + uint64_t(h.plyCount) * sizeof(PlyRecord) + h.poolBytes;
    if (h.size != sizeof(GameHeader) + h.startSfenBytes + h.finalSfenBytes || need != total) return "the sizes of a game record do not agree";
    const char* at = reinterpret_cast<const char*>(data) + sizeof(GameHeader);
    out.startSfen.assign(at, h.startSfenBytes);
    out.finalSfen.assign(at + h.startSfenBytes, h.finalSfenBytes);
    out.plies.resize(h.plyCount);
    std::memcpy(out.plies.data(), data + h.size, size_t(h.plyCount) * sizeof(PlyRecord));
    const uint8_t* pool = data + h.size + size_t(h.plyCount) * sizeof(PlyRecord);
    out.pool.assign(pool, data + total);
    for (const PlyRecord& p : out.plies)
        if (uint64_t(p.pool) + uint64_t(p.ncap) * 2 > out.pool.size()) return "a ply points outside the pool";
    return "";
}

int readGame(std::FILE* f, GameData& out, std::string& error) {
    uint32_t total = 0;
    const size_t got = std::fread(&total, 1, 4, f);
    if (got == 0) return 0;
    std::vector<uint8_t> buf(got == 4 ? total : 0);
    if (got != 4 || std::fread(buf.data(), 1, total, f) != total) {
        error = "a game record is cut short";
        return -1;
    }
    error = parseGame(buf.data(), buf.size(), out);
    return error.empty() ? 1 : -1;
}

Move GameData::move(size_t ply, Sq* caps) const {
    const PlyRecord& p = plies[ply];
    Move m;
    m.from = Sq(p.from);
    m.to = Sq(p.to);
    for (int k = 0; k < 3; ++k) m.mid[k] = Sq(p.mid[k]);
    m.nLand = p.nLand;
    m.promote = p.promote;
    m.ncap = p.ncap;
    m.cap = 0;
    for (int k = 0; k < p.ncap; ++k) {
        uint16_t sq;
        std::memcpy(&sq, pool.data() + p.pool + size_t(k) * 2, 2);
        caps[k] = Sq(sq);
    }
    return m;
}

bool GameData::detail(size_t ply, std::vector<float>& logits, std::vector<RootMove>& moves, DetailHeader* header) const {
    const PlyRecord& p = plies[ply];
    if (!(p.flags & kPlyDetail)) return false;
    size_t at = p.pool + size_t(p.ncap) * 2;
    DetailHeader d;
    if (at + sizeof(d) > pool.size()) return false;
    std::memcpy(&d, pool.data() + at, sizeof(d));
    at += sizeof(d);
    if (at + size_t(p.legal) * 2 + size_t(d.visited) * sizeof(VisitRecord) > pool.size()) return false;
    if (header) *header = d;
    logits.resize(p.legal);
    for (size_t i = 0; i < p.legal; ++i) {
        uint16_t h;
        std::memcpy(&h, pool.data() + at + i * 2, 2);
        logits[i] = fromHalf(h);
    }
    at += size_t(p.legal) * 2;
    moves.assign(d.visited, RootMove());
    for (size_t i = 0; i < d.visited; ++i) {
        VisitRecord v;
        std::memcpy(&v, pool.data() + at + i * sizeof(v), sizeof(v));
        moves[i].move = v.move;
        moves[i].visits = v.visits;
        moves[i].q = Wdl{fromHalf(v.q[0]), fromHalf(v.q[1]), fromHalf(v.q[2])};
        moves[i].provenLoss = v.provenLoss != 0;
    }
    at += size_t(d.visited) * sizeof(VisitRecord);
    if ((h.flags & kGameNearDetail) && at + size_t(d.visited) * 4 <= pool.size())
        for (size_t i = 0; i < d.visited; ++i) {
            uint16_t x[2];
            std::memcpy(x, pool.data() + at + i * 4, 4);
            moves[i].hasNear = !std::isnan(fromHalf(x[0]));
            moves[i].near = moves[i].hasNear ? fromHalf(x[0]) : 0.0f;
            moves[i].bonus = fromHalf(x[1]);
        }
    return true;
}

// ---------------------------------------------------------------- replay

namespace {

struct Kept {
    size_t index;
    uint32_t ply;
    Position pos;
    Context ctx;
    std::vector<uint16_t> ids;
};

}  // namespace

std::string replayGame(const GameData& g, const std::vector<uint32_t>& plies, const ReplayOptions& opt, ReplaySink& sink) {
    Position start;
    int moveNumber = 1;
    const std::string err = loadSfen(g.startSfen, start, &moveNumber);
    if (!err.empty()) return "start position: " + err;
    Game game(start);
    Context ctx;
    ctx.ply = int(g.h.startPly);
    ctx.sinceIrreversible = g.h.startSinceIrreversible;
    ctx.lastKnown = g.h.lastKnown != 0;
    ctx.lastFrom = Sq(g.h.lastFrom);
    ctx.lastTo = Sq(g.h.lastTo);
    for (int k = 0; k < g.h.lastNcap && k < 36; ++k) ctx.lastCaptured.push_back(Sq(g.h.lastCaptured[k]));

    // The moves: every ply record but a last one without a move.
    size_t moves = g.plies.size();
    const bool finalSearch = moves > 0 && (g.plies.back().flags & kPlyNoMove);
    if (finalSearch) --moves;
    for (size_t t = 0; t < moves; ++t)
        if (g.plies[t].flags & kPlyNoMove) return "a ply without a move is not the last";

    // Every piece gets a number; death[number] is the ply that captured it.
    std::vector<uint16_t> ids(NSQ, 0);
    uint16_t pieces = 0;
    for (int s = 0; s < NSQ; ++s)
        if (start.board[s]) ids[size_t(s)] = ++pieces;
    std::vector<uint32_t> death(size_t(pieces) + 1, UINT32_MAX);
    std::vector<uint32_t> royalLost[2];          // plies at which a royal of the side was captured

    std::vector<Kept> kept;
    kept.reserve(plies.size());
    size_t next = 0;
    MoveList legal;
    Sq caps[256];
    for (size_t t = 0;; ++t) {
        while (next < plies.size() && plies[next] == t) {
            Kept k;
            k.index = next;
            k.ply = uint32_t(t);
            k.pos = game.pos;
            k.ctx = ctx;
            k.ctx.occurrences = std::clamp(game.seen(game.pos).count, 1, 3);
            k.ids = ids;
            kept.push_back(std::move(k));
            ++next;
        }
        if (t == moves) break;
        const Move m = g.move(t, caps);
        if (opt.verify) {
            generateLegal(game.pos, legal);
            const PlyRecord& p = g.plies[t];
            if (legal.size() != p.legal) return "ply " + std::to_string(t) + ": the number of legal moves differs";
            if (p.engineIndex >= legal.size()) return "ply " + std::to_string(t) + ": the move index is out of range";
            const Move& e = legal[p.engineIndex];
            bool same = e.from == m.from && e.to == m.to && e.nLand == m.nLand && e.promote == m.promote && e.ncap == m.ncap;
            for (int k = 0; same && k < 3; ++k) same = k >= m.nLand - 1 || e.mid[k] == m.mid[k];
            for (int k = 0; same && k < m.ncap; ++k) same = legal.capsOf(e)[k] == caps[k];
            if (!same) return "ply " + std::to_string(t) + ": the move is not the legal move of its index";
        }
        const int before[2] = {game.pos.royals[SENTE], game.pos.royals[GOTE]};
        for (int k = 0; k < m.ncap; ++k) {
            uint16_t& id = ids[size_t(caps[k])];
            if (id) death[id] = uint32_t(t);
            id = 0;
        }
        if (m.to != m.from) {
            ids[size_t(m.to)] = ids[size_t(m.from)];
            ids[size_t(m.from)] = 0;
        }
        game.play(m, caps);
        advanceContext(ctx, m, caps);
        for (int s = 0; s < 2; ++s)
            if (game.pos.royals[s] < before[s]) royalLost[s].push_back(uint32_t(t));
        if (opt.verify)
            for (int s = 0; s < NSQ; ++s)
                if ((game.pos.board[s] != 0) != (ids[size_t(s)] != 0)) return "ply " + std::to_string(t) + ": the pieces were not followed";
    }
    if (next < plies.size()) return "a ply asked for is beyond the game";
    if (toSfen(game.pos, ctx.ply + 1) != g.finalSfen) return "the replay does not end in the final position of the record";

    const uint32_t total = uint32_t(moves);
    const bool stopped = g.h.end == uint8_t(EpisodeEnd::Truncated) || g.h.end == uint8_t(EpisodeEnd::BareRoyals) ||
                         g.h.end == uint8_t(EpisodeEnd::None);
    auto within = [&](const std::vector<uint32_t>& events, uint32_t t, int horizon) -> uint8_t {
        for (uint32_t e : events)
            if (e >= t && e < t + uint32_t(horizon)) return 1;
        return stopped && t + uint32_t(horizon) > total ? 2 : 0;
    };
    ReplayLabels lab;
    for (const Kept& k : kept) {
        const Side mover = k.pos.stm;
        lab.ply = k.ply;
        lab.result = g.h.winner < 0 ? 0 : g.h.winner == int(mover) ? 1 : -1;
        lab.end = g.h.end;
        lab.pliesToEnd = total - k.ply;
        for (int i = 0; i < 2; ++i) {
            lab.moverLosesRoyal[i] = within(royalLost[mover], k.ply, opt.royalHorizon[i]);
            lab.oppLosesRoyal[i] = within(royalLost[other(mover)], k.ply, opt.royalHorizon[i]);
        }
        const bool open = stopped && k.ply + uint32_t(opt.fateHorizon) > total;
        for (int s = 0; s < NSQ; ++s) {
            const uint16_t id = k.ids[size_t(s)];
            lab.fate[s] = !id ? 0 : death[id] < k.ply + uint32_t(opt.fateHorizon) ? 2 : open ? 3 : 1;
        }
        sink.position(k.index, k.pos, k.ctx, lab);
    }
    return "";
}

}  // namespace tkaz
