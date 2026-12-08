#!/usr/bin/env python3
"""The table of the probe runs: az/data/runs/*/result.json as Markdown.

Usage: python3 az/scripts/summarize_probes.py [RUN ...] > az/data/probes.md
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUNS = os.path.join(ROOT, "az", "data", "runs")
ORDER = ["R", "H_offset", "H_embed", "H_none", "T", "R_noplanes", "R_nophi", "H_noplanes", "H_nophi"]
WHAT = {
    "R": "residual blocks only", "H_offset": "attention after every 4th block, offset bias",
    "H_embed": "the same, position embedding on queries and keys", "H_none": "the same, no position information in the attention",
    "T": "transformer, 128 wide, 6 layers", "R_noplanes": "R without the engine planes", "R_nophi": "R without the move features",
    "H_noplanes": "H (offset bias) without the engine planes", "H_nophi": "H (offset bias) without the move features",
}


def load(names):
    out = []
    for n in names:
        p = os.path.join(RUNS, n, "result.json")
        if os.path.exists(p):
            out.append(json.load(open(p)))
    return out


def table(runs, title, cols, note=None):
    print("### " + title)
    print()
    if note:
        print(note)
        print()
    print("| run | " + " | ".join(c[0] for c in cols) + " |")
    print("| --- |" + " --- |" * len(cols))
    for r in runs:
        cells = []
        for _label, key, fmt in cols:
            v = r["test"].get(key)
            cells.append("" if v is None else fmt % (100 * v if fmt.endswith("%%") else v))
        print("| %s | %s |" % (r["name"], " | ".join(cells)))
    print()


def main():
    names = sys.argv[1:] or ORDER
    runs = load(names)
    if not runs:
        sys.exit("no results in " + RUNS)
    t = runs[0]["test"]
    print("# Probe runs of Phase 0")
    print()
    print("Made by `az/scripts/run_probes.sh` and `az/scripts/summarize_probes.py`. Every network is of size S (128 wide;")
    print("8 blocks, or 6 transformer layers), trained from scratch on the same sample files for the same time on one RTX 3090,")
    print("all tasks together, and scored on games it has not seen. One run each: differences of a point or two are within what")
    print("another seed would give.")
    print()
    print("| run | what | parameters | minutes | positions trained on | positions per second | peak memory |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for r in runs:
        print("| %s | %s | %.2f M | %.0f | %.2f M | %.0f | %.1f GiB |" % (
            r["name"], WHAT.get(r["name"], ""), r["parameters"] / 1e6, r["train_minutes"], r["positions"] / 1e6,
            r["positions_per_second"], r["peak_memory_gib"]))
    print()
    table(runs, "Tactics: does the mover have a win in 3?", [
        ("AUC", "tactics/tactic_auc", "%.4f"), ("accuracy", "tactics/tactic_acc", "%.1f %%"),
        ("a winning move is the top move", "tactics/policy_win3_top1", "%.1f %%"),
        ("in the top 16", "tactics/policy_win3_top16", "%.1f %%"),
        ("probability on winning moves", "tactics/policy_win3_mass", "%.1f %%")],
        "%d positions of random games, a third of them with a win in 3 and no win in 1 (exact labels from `findWinIn3`). "
        "The policy columns are over the positions with a win. Guessing gives an accuracy of 66.7 %%." % t.get("tactics/tactic_n", 0))
    table(runs, "Policy: the baseline player's best moves", [
        ("top move is one of them", "baseline/policy_baseline_top1", "%.1f %%"),
        ("probability on them", "baseline/policy_baseline_mass", "%.1f %%"),
        ("at most 4 best moves: top move is one", "baseline/policy_sharp_top1", "%.1f %%"),
        ("one in the top 16", "baseline/policy_sharp_top16", "%.1f %%"),
        ("probability on them", "baseline/policy_sharp_mass", "%.1f %%")],
        "%d positions of games of the baseline player against itself. The target is the set of moves the player scores best "
        "(it plays one of them at random): %.0f %% of the legal moves on average, so a uniform guess scores that. The last three "
        "columns are over the %d positions with at most 4 best moves, where there is something to find." % (
            t.get("baseline/policy_baseline_top1_n", 0), 100 * t.get("baseline/policy_baseline_chance", 0),
            t.get("baseline/policy_sharp_top1_n", 0)))
    table(runs, "Value: the winner, from the last 100 plies of a won game", [
        ("random games: accuracy", "random/value_acc", "%.1f %%"), ("cross-entropy", "random/value_ce", "%.3f"),
        ("random against avoid: accuracy", "random_avoid/value_acc", "%.1f %%"), ("cross-entropy", "random_avoid/value_ce", "%.3f"),
        ("baseline games: accuracy", "baseline/value_acc", "%.1f %%"), ("cross-entropy", "baseline/value_ce", "%.3f")],
        "%d, %d and %d positions. Guessing gives 50 %% and a cross-entropy of 0.693." % (
            t.get("random/value_acc_n", 0), t.get("random_avoid/value_acc_n", 0), t.get("baseline/value_acc_n", 0)))
    table(runs, "Short horizons, on games of the baseline player", [
        ("material over 16 plies: R²", "baseline/material16_r2", "%.3f"), ("over 64 plies: R²", "baseline/material64_r2", "%.3f"),
        ("mover loses a royal within 16: AUC", "baseline/royal_mover16_auc", "%.3f"), ("within 64", "baseline/royal_mover64_auc", "%.3f"),
        ("opponent loses a royal within 16: AUC", "baseline/royal_opp16_auc", "%.3f"), ("within 64", "baseline/royal_opp64_auc", "%.3f")],
        "%d positions. R² is the share of the variance of the (log-scaled) change in material balance that the network explains. "
        "A royal of the mover is captured within 16 plies in %.1f %% of the positions and within 64 in %.1f %%." % (
            t.get("baseline/short_n", 0), 100 * t.get("baseline/royal_mover16_rate", 0), 100 * t.get("baseline/royal_mover64_rate", 0)))
    # learning curves
    keys = [("tactics AUC", "tactics/tactic_auc"), ("win-in-3 top move", "tactics/policy_win3_top1"), ("baseline, at most 4 best moves: top move is one", "baseline/policy_sharp_top1"),
            ("value accuracy on random games", "random/value_acc")]
    print("### Over time")
    print()
    print("On the first 4,000 positions of each test file, every 5 minutes of training.")
    print()
    for label, key in keys:
        times = sorted({round(h["minutes"]) for r in runs for h in r.get("history", [])})
        if not times:
            continue
        print("| %s | " % label + " | ".join("%d min" % m for m in times) + " |")
        print("| --- |" + " --- |" * len(times))
        for r in runs:
            by = {round(h["minutes"]): h.get(key) for h in r.get("history", [])}
            print("| %s | " % r["name"] + " | ".join("" if by.get(m) is None else "%.3f" % by[m] for m in times) + " |")
        print()


if __name__ == "__main__":
    main()
