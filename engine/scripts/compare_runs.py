#!/usr/bin/env python3
"""Compare two runs of the game-length experiment that used the same seeds.

    python3 engine/scripts/compare_runs.py BASE.csv NEW.csv

BASE is a run with a higher move limit and no adjudication, NEW a run of the same games with
a lower limit and/or `--adjudicate-bare-royals`. A game is the same in both runs move for move
until one of them stops it, so the games can be compared one by one. Prints Markdown:

  * the game lengths of BASE, of BASE as if it had been cut at NEW's limit, and of NEW;
  * for every game, how it ended in BASE (cut at NEW's limit) and how it ended in NEW.

Percentiles are nearest-rank, as in analyze_games.py.
"""
import collections
import csv
import math
import sys


def load(path):
    with open(path, newline="") as f:
        rows = {int(r["game"]): r for r in csv.DictReader(f)}
    for r in rows.values():
        r["plies"] = int(r["plies"])
        r["limit"] = int(r["limit"])
    return rows


def percentile(s, p):
    return s[max(1, math.ceil(p / 100.0 * len(s))) - 1]


def column(name, lengths, undecided, at_limit):
    s = sorted(lengths)
    n = len(s)
    return [name, "{:,}".format(n), "{:,}".format(sum(s)), "{:,.1f}".format(sum(s) / n), "{:,}".format(percentile(s, 50)),
            "{:,}".format(percentile(s, 90)), "{:,}".format(percentile(s, 99)), "{:,}".format(percentile(s, 99.9)),
            "{:,}".format(s[-1]), "{:,} ({:.3f} %)".format(at_limit, 100.0 * at_limit / n),
            "{:,} ({:.3f} %)".format(undecided, 100.0 * undecided / n)]


def main():
    base, new = load(sys.argv[1]), load(sys.argv[2])
    assert set(base) == set(new), "the two runs do not hold the same games"
    for g in base:
        assert base[g]["seed"] == new[g]["seed"], "game %d has different seeds" % g
    cap = next(iter(new.values()))["limit"]
    base_limit = next(iter(base.values()))["limit"]
    assert cap <= base_limit

    def capped(r):  # (plies, end reason) of a BASE game if the limit had been `cap`
        if r["plies"] > cap or (r["plies"] == cap and r["end_reason"] == "move_limit"):
            return cap, "move_limit"
        return r["plies"], r["end_reason"]

    decided = {"royals_captured", "perpetual_check_loss", "no_legal_move"}
    cols = [
        column("base run (limit %s)" % "{:,}".format(base_limit), [r["plies"] for r in base.values()],
               sum(1 for r in base.values() if r["end_reason"] not in decided),
               sum(1 for r in base.values() if r["end_reason"] == "move_limit")),
        column("base run, cut at %s" % "{:,}".format(cap), [capped(r)[0] for r in base.values()],
               sum(1 for r in base.values() if capped(r)[1] not in decided),
               sum(1 for r in base.values() if capped(r)[1] == "move_limit")),
        column("new run (limit %s)" % "{:,}".format(cap), [r["plies"] for r in new.values()],
               sum(1 for r in new.values() if r["end_reason"] not in decided),
               sum(1 for r in new.values() if r["end_reason"] == "move_limit")),
    ]
    labels = ["", "games", "plies in all", "mean", "median", "90th percentile", "99th percentile", "99.9th percentile",
              "maximum", "games at the limit", "games without a winner"]
    print("| " + " | ".join([labels[0]] + [c[0] for c in cols]) + " |")
    print("| --- | --- | --- | --- |")
    for i in range(1, len(labels)):
        print("| " + " | ".join([labels[i]] + [c[i] for c in cols]) + " |")
    print()

    trans = collections.Counter()
    saved = collections.defaultdict(list)
    at = collections.defaultdict(list)
    inconsistent = 0
    for g, b in base.items():
        n = new[g]
        bp, br = capped(b)
        key = (br, n["end_reason"])
        trans[key] += 1
        saved[key].append(bp - n["plies"])
        at[key].append(n["plies"])
        # A game can only differ by ending earlier in NEW, through the adjudication.
        if (bp, br) != (n["plies"], n["end_reason"]) and not (n["end_reason"] == "bare_royals_adjudicated" and n["plies"] <= bp):
            inconsistent += 1
    print("| end in the base run, cut at %s | end in the new run | games | plies in the new run (min / median / max) | "
          "plies saved (sum) |" % "{:,}".format(cap))
    print("| --- | --- | --- | --- | --- |")
    for (br, nr), c in sorted(trans.items(), key=lambda kv: -kv[1]):
        a = sorted(at[(br, nr)])
        print("| %s | %s | %s | %s / %s / %s | %s |" % (br, nr, "{:,}".format(c), "{:,}".format(a[0]),
              "{:,}".format(percentile(a, 50)), "{:,}".format(a[-1]), "{:,}".format(sum(saved[(br, nr)]))))
    print()
    print("Games whose length or end differs in a way the adjudication cannot explain: %d." % inconsistent)
    return 1 if inconsistent else 0


if __name__ == "__main__":
    sys.exit(main())
