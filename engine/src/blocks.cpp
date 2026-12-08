// The text formats of golden/README.md, and the checker that reads golden/ back.
#include "tools.h"

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <istream>
#include <map>
#include <numeric>
#include <sstream>
#include <thread>

namespace tk {

namespace {

std::vector<std::string> words(const std::string& line) {
    std::vector<std::string> out;
    std::istringstream in(line);
    std::string w;
    while (in >> w) out.push_back(w);
    return out;
}

std::string trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

}  // namespace

std::vector<std::string> goldenBlock(const std::string& line) {
    Position pos;
    int number = 1;
    const std::string err = loadSfen(line, pos, &number);
    if (!err.empty()) return {"sfen " + line, "error " + err};
    MoveList legal;
    generateLegal(pos, legal);
    std::vector<std::string> names(legal.size());
    for (size_t i = 0; i < legal.size(); ++i) names[i] = moveString(legal[i]);
    std::vector<size_t> order(legal.size());
    std::iota(order.begin(), order.end(), size_t(0));
    std::sort(order.begin(), order.end(), [&](size_t a, size_t b) { return names[a] < names[b]; });

    std::vector<std::string> out;
    out.reserve(legal.size() + 3);
    out.push_back("sfen " + line);
    out.push_back(std::string("check ") + (inCheck(pos, SENTE) ? "1 " : "0 ") + (inCheck(pos, GOTE) ? "1" : "0"));
    out.push_back("moves " + std::to_string(legal.size()));
    std::vector<std::string> rows(N), changed(N);
    for (int y = 0; y < N; ++y) rows[y] = rankSfen(pos, y);
    const std::string tail = std::string(pos.stm == SENTE ? " w - " : " b - ") + std::to_string(number + 1);
    Undo u;
    for (size_t i : order) {
        const Move& m = legal[i];
        const Sq* caps = legal.capsOf(m);
        makeMove(pos, m, caps, u);
        uint64_t dirty = (1ULL << sqY(m.from)) | (1ULL << sqY(m.to));
        for (int k = 0; k < m.ncap; ++k) dirty |= 1ULL << sqY(caps[k]);
        std::string s = names[i];
        s += m.promote ? " 1 " : " 0 ";
        s += capturesString(m, caps);
        s += pos.royals[pos.stm] == 0 ? " 1 " : " 0 ";
        for (int y = 0; y < N; ++y) {
            if (y) s.push_back('/');
            if (dirty >> y & 1) s += rankSfen(pos, y);
            else s += rows[y];
        }
        s += tail;
        unmakeMove(pos, u);
        out.push_back(std::move(s));
    }
    return out;
}

std::vector<std::string> stringsBlock(const std::string& line) {
    Position pos;
    const std::string err = loadSfen(line, pos);
    if (!err.empty()) return {"sfen " + line, "error " + err};
    MoveList legal;
    std::vector<Alias> aliases;
    generateLegal(pos, legal, &aliases);
    std::vector<std::string> pairs;
    for (const Alias& a : aliases) pairs.push_back("alias " + moveString(a.move) + " " + moveString(legal[a.canonical]));
    std::sort(pairs.begin(), pairs.end());
    pairs.erase(std::unique(pairs.begin(), pairs.end()), pairs.end());
    std::vector<std::string> out = {"sfen " + line, "aliases " + std::to_string(pairs.size())};
    out.insert(out.end(), pairs.begin(), pairs.end());
    return out;
}

std::vector<std::string> gameBlock(const std::vector<std::string>& lines) {
    const std::string& sfen = lines[0];
    Position pos;
    int number = 1;
    const std::string err = loadSfen(sfen, pos, &number);
    if (!err.empty()) return {"start " + sfen, "error " + err};
    Game game(pos);
    std::vector<std::string> out = {"start " + sfen, "status " + game.status().text()};
    MoveList legal;
    std::vector<Alias> aliases;
    for (size_t k = 1; k < lines.size(); ++k) {
        const std::string s = trim(lines[k]);
        const std::string head = "ply " + std::to_string(k) + " " + s;
        if (game.status().over) {
            out.push_back(head + " game_over");
            break;
        }
        generateLegal(game.pos, legal, &aliases);
        const int idx = findMove(legal, aliases, s);
        if (idx < 0) {
            out.push_back(head + " illegal");
            break;
        }
        const std::string canonical = moveString(legal[idx]);
        game.play(legal[idx], legal.capsOf(legal[idx]));
        out.push_back(head + " " + canonical + (game.lastGaveCheck() ? " 1 " : " 0 ") + game.status().text());
    }
    out.push_back("final " + toSfen(game.pos, number + int(game.plies())));
    return out;
}

// ---------------------------------------------------------------- perft by first move

std::vector<std::pair<std::string, uint64_t>> perftDivide(const Position& pos, int depth, int threads) {
    MoveList legal;
    generateLegal(pos, legal);
    std::vector<std::pair<std::string, size_t>> order;
    for (size_t i = 0; i < legal.size(); ++i) order.emplace_back(moveString(legal[i]), i);
    std::sort(order.begin(), order.end());
    std::vector<uint64_t> counts(order.size());
    std::atomic<size_t> next{0};
    auto worker = [&]() {
        Position p = pos;
        Undo u;
        while (true) {
            const size_t k = next.fetch_add(1);
            if (k >= order.size()) return;
            const Move& m = legal[order[k].second];
            makeMove(p, m, legal.capsOf(m), u);
            counts[k] = perft(p, depth - 1);
            unmakeMove(p, u);
        }
    };
    std::vector<std::thread> pool;
    for (int t = 1; t < threads; ++t) pool.emplace_back(worker);
    worker();
    for (auto& t : pool) t.join();
    std::vector<std::pair<std::string, uint64_t>> out;
    for (size_t k = 0; k < order.size(); ++k) out.emplace_back(order[k].first, counts[k]);
    return out;
}

// ---------------------------------------------------------------- checker

VerifyResult verifyGolden(std::istream& in, int maxPerftDepth, std::FILE* err, int threads) {
    VerifyResult res;
    std::string line;
    Position perftPos;
    bool havePerftPos = false;
    // The counts of the perft position by depth and first move, made once per depth.
    std::map<int, std::map<std::string, uint64_t>> divided;
    auto dividedAt = [&](int depth) -> const std::map<std::string, uint64_t>& {
        auto it = divided.find(depth);
        if (it == divided.end()) {
            it = divided.emplace(depth, std::map<std::string, uint64_t>()).first;
            for (const auto& [move, n] : perftDivide(perftPos, depth, threads)) it->second[move] = n;
        }
        return it->second;
    };
    auto fail = [&](const std::string& what) {
        if (++res.mismatches <= 20) std::fprintf(err, "MISMATCH %s\n", what.c_str());
    };
    auto sameLines = [&](const std::string& id, const std::vector<std::string>& expected,
                         const std::vector<std::string>& mine) {
        if (expected == mine) return;
        size_t i = 0;
        while (i < expected.size() && i < mine.size() && expected[i] == mine[i]) ++i;
        auto cut = [](const std::string& s) { return s.size() > 90 ? s.substr(0, 90) + "..." : s; };
        fail(id + ": line " + std::to_string(i + 1) + " of " + std::to_string(expected.size()) + " (engine has " +
             std::to_string(mine.size()) + ")\n  expected: " + (i < expected.size() ? cut(expected[i]) : "<none>") +
             "\n  engine  : " + (i < mine.size() ? cut(mine[i]) : "<none>"));
    };

    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        if (line.rfind("position ", 0) == 0) {
            const std::string id = line.substr(9);
            std::vector<std::string> expected, aliasLines, rejectLines;
            std::string sfen;
            int section = 0;   // 0 moves, 1 aliases, 2 rejects
            while (std::getline(in, line) && line != "end") {
                if (line.rfind("title ", 0) == 0) continue;
                if (line.rfind("aliases ", 0) == 0) { section = 1; continue; }
                if (line.rfind("rejects ", 0) == 0) { section = 2; continue; }
                if (section == 0) {
                    if (line.rfind("sfen ", 0) == 0) sfen = line.substr(5);
                    expected.push_back(line);
                } else if (section == 1) {
                    aliasLines.push_back(line);
                } else {
                    rejectLines.push_back(line);
                }
            }
            ++res.positions;
            const std::vector<std::string> mine = goldenBlock(sfen);
            res.moves += long(mine.size() > 3 ? mine.size() - 3 : 0);
            sameLines("position " + id, expected, mine);
            if (section >= 1) {
                std::vector<std::string> sb = stringsBlock(sfen);
                sb.erase(sb.begin(), sb.begin() + std::min<size_t>(2, sb.size()));
                res.aliases += long(aliasLines.size());
                sameLines("position " + id + " (aliases)", aliasLines, sb);
                Position pos;
                MoveList legal;
                std::vector<Alias> aliases;
                if (loadSfen(sfen, pos).empty()) generateLegal(pos, legal, &aliases);
                for (const std::string& r : rejectLines) {
                    const std::vector<std::string> w = words(r);
                    ++res.rejects;
                    if (w.size() != 2 || w[0] != "reject") fail("position " + id + ": bad line " + r);
                    else if (findMove(legal, aliases, w[1]) >= 0) fail("position " + id + ": engine accepts " + w[1]);
                }
            }
        } else if (line.rfind("game ", 0) == 0) {
            const std::string id = line.substr(5);
            std::vector<std::string> expected, input;
            while (std::getline(in, line) && line != "end") {
                if (line.rfind("title ", 0) == 0) continue;
                expected.push_back(line);
                const std::vector<std::string> w = words(line);
                if (w.empty()) continue;
                if (w[0] == "start") input.push_back(line.substr(6));
                else if (w[0] == "ply" && w.size() >= 3) input.push_back(w[2]);
            }
            ++res.games;
            if (input.empty()) { fail("game " + id + ": no start line"); continue; }
            res.plies += long(input.size() - 1);
            sameLines("game " + id, expected, gameBlock(input));
        } else if (line.rfind("accept ", 0) == 0 || line.rfind("reject ", 0) == 0) {
            const bool accept = line[0] == 'a';
            Position pos;
            const std::string e = loadSfen(line.substr(7), pos);
            ++res.sfens;
            if (e.empty() != accept) fail(std::string(accept ? "refused: " : "accepted: ") + line.substr(7, 60) + " " + e);
        } else if (line.rfind("sfen ", 0) == 0) {
            havePerftPos = loadSfen(line.substr(5), perftPos).empty();
            divided.clear();
            if (!havePerftPos) fail("perft: cannot read the position");
        } else if (line.rfind("perft ", 0) == 0 || line.rfind("divide ", 0) == 0) {
            const std::vector<std::string> w = words(line);
            if (!havePerftPos || w.size() < 3) { fail("perft: bad line " + line); continue; }
            const int depth = std::stoi(w[1]);
            if (depth > maxPerftDepth) continue;
            ++res.perfts;
            if (depth < 1) { fail("perft: bad depth in " + line); continue; }
            const std::map<std::string, uint64_t>& counts = dividedAt(depth);
            if (w[0] == "perft") {
                uint64_t n = 0;
                for (const auto& [move, c] : counts) n += c;
                if (std::to_string(n) != w[2]) fail("perft " + w[1] + ": expected " + w[2] + ", engine " + std::to_string(n));
            } else {
                // the keys are the canonical strings of the legal moves, each once
                const auto it = counts.find(w[2]);
                if (it == counts.end() || w.size() < 4) { fail("divide: " + w[2] + " is not a canonical move"); continue; }
                if (std::to_string(it->second) != w[3])
                    fail("divide " + w[1] + " " + w[2] + ": expected " + w[3] + ", engine " + std::to_string(it->second));
            }
        } else {
            fail("unknown line: " + line.substr(0, 60));
        }
    }
    return res;
}

}  // namespace tk
