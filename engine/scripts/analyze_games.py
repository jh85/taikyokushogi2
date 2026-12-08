#!/usr/bin/env python3
"""Statistics of the game-length experiment, from the CSV files `taikyoku-engine selfplay` writes.

    python3 engine/scripts/analyze_games.py [--pick FILE] NAME=FILE.csv [NAME=FILE.csv ...]

Prints Markdown. Percentiles are nearest-rank: the p-th percentile of n sorted values is the
value at position ceil(p/100 * n). With --pick, also writes the games whose move records
should be saved: one line "name which game seed plies end_reason" per game (shortest, median,
longest, and the longest that ended before the limit).
"""
import collections
import csv
import math
import sys

REASONS = [
    ("royals_captured", "all royals captured"),
    ("repetition_draw", "fourfold repetition, draw"),
    ("perpetual_check_loss", "fourfold repetition, perpetual check loses"),
    ("mutual_perpetual_check_draw", "fourfold repetition, mutual perpetual check, draw"),
    ("no_legal_move", "no legal move"),
    ("bare_royals_adjudicated", "only royals left, ended as a draw (training option)"),
    ("move_limit", "move limit reached"),
]
CANDIDATE_LIMITS = [1000, 1500, 2000, 2500, 3000, 4000, 5000, 6000, 8000, 10000, 15000, 20000, 30000, 50000]


def percentile(sorted_values, p):
    if not sorted_values:
        return float("nan")
    k = max(1, math.ceil(p / 100.0 * len(sorted_values)))
    return sorted_values[k - 1]


def fmt(x):
    return "{:,}".format(x) if isinstance(x, int) else "{:,.1f}".format(x)


def pct(a, b):
    return "{:.3f} %".format(100.0 * a / b) if b else "-"


def length_row(label, lengths):
    s = sorted(lengths)
    if not s:
        return "| %s | 0 | - | - | - | - | - | - |" % label
    return "| %s | %s | %s | %s | %s | %s | %s | %s |" % (
        label, fmt(len(s)), fmt(sum(s) / len(s)), fmt(percentile(s, 50)), fmt(percentile(s, 10)),
        fmt(percentile(s, 90)), fmt(percentile(s, 99)), fmt(s[-1]))


def histogram(rows, limit):
    """Text histogram of the games that ended; the games that reached the limit are the last line."""
    ended = sorted(r["plies"] for r in rows if r["end_reason"] != "move_limit")
    hit = len(rows) - len(ended)
    n = len(rows)
    top = percentile(ended, 99.5) if ended else 0
    width = next(w for w in (25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000, 10 ** 9) if top / w <= 30)
    nbins = int(top // width) + 1
    counts = [0] * nbins
    over = 0
    for x in ended:
        if x // width < nbins:
            counts[x // width] += 1
        else:
            over += 1
    scale = max(counts) / 60.0 if max(counts) else 1
    out = ["```", "%-15s %9s %8s" % ("plies", "games", "share")]
    for i, c in enumerate(counts):
        out.append("%6d - %-6d %9d %7.2f%% %s" % (i * width, (i + 1) * width - 1, c, 100.0 * c / n,
                                                  "#" * int(round(c / scale))))
    if nbins * width <= limit:
        out.append("%6d - %-6d %9d %7.2f%%" % (nbins * width, limit, over, 100.0 * over / n))
    out.append("%-15s %9d %7.2f%%" % ("limit reached", hit, 100.0 * hit / n))
    out.append("```")
    return "\n".join(out)


def main():
    args = sys.argv[1:]
    pick_path = None
    if args and args[0] == "--pick":
        pick_path = args[1]
        args = args[2:]
    picks = []
    for arg in args:
        name, path = arg.split("=", 1)
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            for k in ("game", "plies", "win_in_1", "win_in_3", "limit", "pieces_sente", "pieces_gote"):
                r[k] = int(r[k])
            r["seconds"] = float(r["seconds"])
            r["mean_legal_moves"] = float(r["mean_legal_moves"])
        rows.sort(key=lambda r: r["game"])
        n = len(rows)
        limit = rows[0]["limit"]
        ended = [r for r in rows if r["end_reason"] != "move_limit"]
        plies = sum(r["plies"] for r in rows)
        secs = sum(r["seconds"] for r in rows)

        print("### %s\n" % name)
        print("%s games, %s plies in all, move limit %s.\n" % (fmt(n), fmt(plies), fmt(limit)))
        print("| game length in plies | games | mean | median | p10 | p90 | p99 | max |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- |")
        print(length_row("all games", [r["plies"] for r in rows]))
        print(length_row("without the games that reached the limit", [r["plies"] for r in ended]))
        print()
        print(histogram(rows, limit))
        print()
        print("| end reason | games | share |")
        print("| --- | --- | --- |")
        count = collections.Counter(r["end_reason"] for r in rows)
        for key, label in REASONS:
            print("| %s | %s | %s |" % (label, fmt(count.get(key, 0)), pct(count.get(key, 0), n)))
        unknown = set(count) - {k for k, _ in REASONS}
        assert not unknown, unknown
        print()
        w = collections.Counter(r["winner"] for r in rows)
        print("Winner: Sente %s (%s), Gote %s (%s), draw %s (%s), unfinished %s (%s).\n" % (
            fmt(w.get("sente", 0)), pct(w.get("sente", 0), n), fmt(w.get("gote", 0)), pct(w.get("gote", 0), n),
            fmt(w.get("draw", 0)), pct(w.get("draw", 0), n), fmt(w.get("none", 0)), pct(w.get("none", 0), n)))

        w1 = sum(r["win_in_1"] for r in rows)
        w3 = sum(r["win_in_3"] for r in rows)
        g1 = sum(1 for r in rows if r["win_in_1"])
        g3 = sum(1 for r in rows if r["win_in_3"])
        g3only = sum(1 for r in rows if r["end_reason"] == "royals_captured" and r["win_in_3"])
        print("| mate checker | moves played | per 1,000 plies | games with at least one | share of games |")
        print("| --- | --- | --- | --- | --- |")
        print("| win in 1 | %s | %.3f | %s | %s |" % (fmt(w1), 1000.0 * w1 / plies, fmt(g1), pct(g1, n)))
        print("| win in 3 | %s | %.3f | %s | %s |" % (fmt(w3), 1000.0 * w3 / plies, fmt(g3), pct(g3, n)))
        print()
        print("Of the %s games that ended by capture of all royals, %s (%s) had a win in 3 played before the "
              "final capture.\n" % (fmt(count.get("royals_captured", 0)), fmt(g3only),
                                    pct(g3only, count.get("royals_captured", 0))))
        print("Time: %.3f s per game and %.0f microseconds per ply (time of one thread, all threads busy); "
              "mean number of legal moves per position %.0f.\n"
              % (secs / n, 1e6 * secs / plies, sum(r["mean_legal_moves"] * r["plies"] for r in rows) / plies))
        left = [r["pieces_sente"] + r["pieces_gote"] for r in rows]
        hit = [r for r in rows if r["end_reason"] == "move_limit"]
        print("Pieces left on the board at the end: mean %.0f, median %s." % (sum(left) / n, fmt(percentile(sorted(left), 50))), end="")
        if hit:
            hl = sorted(r["pieces_sente"] + r["pieces_gote"] for r in hit)
            print(" In the games that reached the limit: median %s, maximum %s; %s of them had only the two last royals left."
                  % (fmt(percentile(hl, 50)), fmt(hl[-1]), fmt(sum(1 for x in hl if x == 2))), end="")
        print("\n")

        print("| if the limit were | games cut off | share | plies played, relative to this run |")
        print("| --- | --- | --- | --- |")
        for lim in CANDIDATE_LIMITS:
            if lim > limit:
                continue
            cut = sum(1 for r in rows if r["plies"] >= lim and not (r["plies"] == lim and r["end_reason"] != "move_limit"))
            played = sum(min(r["plies"], lim) for r in rows)
            print("| %s | %s | %s | %.1f %% |" % (fmt(lim), fmt(cut), pct(cut, n), 100.0 * played / plies))
        print()

        by_len = sorted(rows, key=lambda r: (r["plies"], r["game"]))
        chosen = [("shortest", by_len[0]), ("median", by_len[(n - 1) // 2]), ("longest", by_len[-1])]
        if hit and ended:
            chosen.append(("longest-ended", sorted(ended, key=lambda r: (r["plies"], -r["game"]))[-1]))
        for which, r in chosen:
            picks.append("%s %s %d %s %d %s" % (name, which, r["game"], r["seed"], r["plies"], r["end_reason"]))
    if pick_path:
        with open(pick_path, "w") as f:
            f.write("\n".join(picks) + "\n")


if __name__ == "__main__":
    main()
