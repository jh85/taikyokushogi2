#!/usr/bin/env python3
"""Statistics of a match CSV written by `tk-az match`, as Markdown.

Usage: python3 az/scripts/summarize_games.py CSV [CSV ...]
"""
import csv
import math
import sys


def pct(sorted_values, q):
    if not sorted_values:
        return 0
    return sorted_values[min(len(sorted_values) - 1, int(q * len(sorted_values)))]


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def summarize(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    n = len(rows)
    names = sorted({r["sente"] for r in rows} | {r["gote"] for r in rows})
    a = rows[0]["sente"]                      # game 1: player A has Sente
    b = rows[0]["gote"]
    limit = int(rows[0]["limit"])
    out = []
    out.append("## %s against %s" % (a, b))
    out.append("")
    out.append("%d games from the initial position, colours alternating, move limit %d plies. File: `%s`." % (n, limit, path))
    out.append("")
    wins_a = sum(1 for r in rows if r["winner_player"] == "a")
    wins_b = sum(1 for r in rows if r["winner_player"] == "b")
    limited = sum(1 for r in rows if r["end_reason"] == "move_limit")
    draws = n - wins_a - wins_b - limited
    lo, hi = wilson(wins_a, n)
    out.append("| | games | share of all games |")
    out.append("| --- | --- | --- |")
    if a == b:
        s_wins = sum(1 for r in rows if r["winner"] == "sente")
        g_wins = sum(1 for r in rows if r["winner"] == "gote")
        out.append("| won by Sente | %d | %.1f %% |" % (s_wins, 100 * s_wins / n))
        out.append("| won by Gote | %d | %.1f %% |" % (g_wins, 100 * g_wins / n))
    else:
        out.append("| won by %s | %d | %.1f %% (95 %%: %.1f to %.1f) |" % (a, wins_a, 100 * wins_a / n, 100 * lo, 100 * hi))
        out.append("| won by %s | %d | %.1f %% |" % (b, wins_b, 100 * wins_b / n))
    out.append("| drawn by the rules | %d | %.1f %% |" % (draws, 100 * draws / n))
    out.append("| stopped by the move limit | %d | %.1f %% |" % (limited, 100 * limited / n))
    out.append("")
    reasons = {}
    for r in rows:
        reasons[r["end_reason"]] = reasons.get(r["end_reason"], 0) + 1
    out.append("End reasons: " + ", ".join("`%s` %d" % kv for kv in sorted(reasons.items(), key=lambda kv: -kv[1])) + ".")
    out.append("")

    def dist(label, values):
        v = sorted(values)
        if not v:
            return "| %s | 0 | | | | | | | |" % label
        return "| %s | %d | %.0f | %d | %d | %d | %d | %d | %d |" % (
            label, len(v), sum(v) / len(v), v[0], pct(v, 0.10), pct(v, 0.50), pct(v, 0.90), pct(v, 0.99), v[-1])

    out.append("| plies | games | mean | least | 10 % | median | 90 % | 99 % | most |")
    out.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    out.append(dist("all games", [int(r["plies"]) for r in rows]))
    decided = [r for r in rows if r["winner_player"] in ("a", "b")]
    out.append(dist("won games", [int(r["plies"]) for r in decided]))
    if a != b:
        out.append(dist("games won by " + a, [int(r["plies"]) for r in rows if r["winner_player"] == "a"]))
        out.append(dist("games won by " + b, [int(r["plies"]) for r in rows if r["winner_player"] == "b"]))
    first = [r for r in rows if r["first_royal_by"] != "-"]
    out.append(dist("ply of the first royal capture", [int(r["first_royal_ply"]) for r in first]))
    after = [int(r["plies"]) - int(r["first_royal_ply"]) for r in first if r["winner_player"] in ("a", "b")]
    out.append(dist("from the first royal capture to the end, won games", after))
    out.append("")
    took = sum(1 for r in first if r["winner"] == r["first_royal_by"])
    dec_first = sum(1 for r in first if r["winner_player"] in ("a", "b"))
    out.append("- A royal was captured in %d games (%.1f %%). In the won games among them, the side that captured the first royal won %d of %d (%.1f %%)."
               % (len(first), 100 * len(first) / n, took, dec_first, 100 * took / max(dec_first, 1)))
    caps = [0 if r["royal_captures"] == "-" else r["royal_captures"].count(";") + 1 for r in rows]
    out.append("- Royals captured per game: mean %.2f; games with 2, 3, 4 or more: %d, %d, %d."
               % (sum(caps) / n, sum(1 for c in caps if c == 2), sum(1 for c in caps if c == 3), sum(1 for c in caps if c >= 4)))
    out.append("- Pieces left at the end, both sides together: mean %.0f, least %d."
               % (sum(int(r["pieces_sente"]) + int(r["pieces_gote"]) for r in rows) / n,
                  min(int(r["pieces_sente"]) + int(r["pieces_gote"]) for r in rows)))
    lim_rows = [r for r in rows if r["end_reason"] == "move_limit"]
    if lim_rows:
        out.append("- The %d games at the limit: %d with no royal captured, %d with one, %d with more; pieces left %.0f on average."
                   % (len(lim_rows), sum(1 for r in lim_rows if r["royal_captures"] == "-"),
                      sum(1 for r in lim_rows if r["royal_captures"] != "-" and ";" not in r["royal_captures"]),
                      sum(1 for r in lim_rows if ";" in r["royal_captures"]),
                      sum(int(r["pieces_sente"]) + int(r["pieces_gote"]) for r in lim_rows) / len(lim_rows)))
    # histogram of lengths
    edges = [0, 250, 500, 1000, 1500, 2000, 3000, 4000, 6000, 8000, limit, limit + 1]
    out.append("")
    out.append("| plies | " + " | ".join(("%d to %d" % (edges[i], edges[i + 1] - 1)) if edges[i + 1] <= limit else "%d" % limit for i in range(len(edges) - 1)) + " |")
    out.append("| --- |" + " --- |" * (len(edges) - 1))
    counts = [sum(1 for r in rows if edges[i] <= int(r["plies"]) < edges[i + 1]) for i in range(len(edges) - 1)]
    out.append("| games | " + " | ".join(str(c) for c in counts) + " |")
    secs = sum(float(r["seconds"]) for r in rows)
    plies = sum(int(r["plies"]) for r in rows)
    out.append("")
    out.append("Time: %.2f ms per ply on one thread (%d plies)." % (1000 * secs / max(plies, 1), plies))
    out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(summarize(p))
