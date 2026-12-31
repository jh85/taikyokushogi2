#!/usr/bin/env python3
"""A look from the records (az/REPORT_restart.md, 30.5): does the zero point of the value move with the
iteration, and do the episodes by repetition follow it? For every iteration of a range, over the episodes
from the initial position (start kinds O and full): the mean of the search's value for the mover (v_mix, win
less loss) in the plies 20 to 99 where its absolute value is under 0.2, both sides together and each side,
next to the share of those episodes that end by repetition. CPU only.

    .venv/bin/python az/python/zero_point.py --run RUN --first 101 --last 132
"""
import argparse
import glob
import json
import multiprocessing
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import looks  # noqa: E402
import loop  # noqa: E402
from tkaz import records  # noqa: E402

SERIES = "iter2"
FROM, TO, LEVEL = 20, 100, 0.2


def one_file(path, FROM=FROM, TO=TO):
    # sums over the plies: [level: n, sum] and [all: n, sum], for Sente and for Gote; episodes, by repetition; per episode means
    s = np.zeros((2, 2, 2))
    episodes = rep = 0
    per = []
    for g in records.read_games(path):
        h = g.header
        if int(h["start_kind"]) not in (1, 4) or int(h["start_ply"]) != 0:
            continue
        episodes += 1
        rep += records.END_NAMES[int(h["end"])] == "repetition"
        v, sente = looks.values_of(g)
        v, sente = v[FROM:TO], sente[FROM:TO]
        searched = (g.plies[:g.moves]["kind"] == records.KIND_SEARCHED)[FROM:TO]
        level = searched & (np.abs(v) < LEVEL)
        for k, side in ((0, sente), (1, ~sente)):
            s[0, k] += (int((level & side).sum()), float(v[level & side].sum()))
            s[1, k] += (int((searched & side).sum()), float(v[searched & side].sum()))
        if level.sum() >= 10:
            per.append((float(v[level].mean()), records.END_NAMES[int(h["end"])] == "repetition"))
    return s, episodes, rep, per


def iteration(args):
    run, i, lo, hi = args
    files = sorted(glob.glob(os.path.join(loop.iteration_dir(run, SERIES, i), "games", "g-*.tkg")))
    s, episodes, rep, per = np.zeros((2, 2, 2)), 0, 0, []
    for f in files:
        a, b, c, d = one_file(f, lo, hi)
        s, episodes, rep, per = s + a, episodes + b, rep + c, per + d
    m = lambda x: float(x[..., 1].sum() / max(1, x[..., 0].sum()))
    x = np.array([p[0] for p in per])
    r = np.array([p[1] for p in per], bool)
    return {"iteration": i, "episodes": episodes, "by_repetition": rep, "level_plies": int(s[0, :, 0].sum()), "plies": int(s[1, :, 0].sum()),
            "level": {"both": m(s[0]), "sente": m(s[0, 0]), "gote": m(s[0, 1])},
            "all": {"both": m(s[1]), "sente": m(s[1, 0]), "gote": m(s[1, 1])},
            "episode_mean": float(x.mean()), "episode_sd": float(x.std(ddof=1)),
            "episode_mean_repetition": float(x[r].mean()) if r.any() else None, "episode_mean_other": float(x[~r].mean()) if (~r).any() else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--first", type=int, default=101)
    ap.add_argument("--last", type=int, default=132)
    ap.add_argument("--out", default=None)
    ap.add_argument("--plies", type=int, nargs=2, default=[FROM, TO], help="the plies of the game looked at: from, before")
    a = ap.parse_args()
    run = os.path.abspath(a.run)
    with multiprocessing.Pool(16) as pool:
        rows = pool.map(iteration, [(run, i, a.plies[0], a.plies[1]) for i in range(a.first, a.last + 1)])
    print("iteration  episodes  by repetition   level plies   mean for the mover: both   Sente    Gote   | all searched plies: both  Sente   Gote | by episode: mean, sd; those by repetition, the others")
    for r in rows:
        f = lambda x: "-" if x is None else "%+.3f" % x
        print("%6d %9d %9.1f %% %12d %18s %9s %7s   | %15s %8s %6s | %s %.3f; %s %s" % (
            r["iteration"], r["episodes"], 100 * r["by_repetition"] / max(1, r["episodes"]), r["level_plies"], f(r["level"]["both"]), f(r["level"]["sente"]),
            f(r["level"]["gote"]), f(r["all"]["both"]), f(r["all"]["sente"]), f(r["all"]["gote"]), f(r["episode_mean"]), r["episode_sd"],
            f(r["episode_mean_repetition"]), f(r["episode_mean_other"])))
    share = np.array([r["by_repetition"] / max(1, r["episodes"]) for r in rows])
    for name, key in (("level plies, both sides", ("level", "both")), ("level plies, Sente", ("level", "sente")), ("level plies, Gote", ("level", "gote")),
                      ("all searched plies, both sides", ("all", "both"))):
        x = np.array([r[key[0]][key[1]] for r in rows])
        slope = np.polyfit(x, share, 1)[0]
        print("%s: mean over the iterations %+.4f, from %+.4f to %+.4f, sd %.4f; correlation with the share by repetition %+.2f (slope %+.1f points for 0.01)" % (
            name, x.mean(), x.min(), x.max(), x.std(ddof=1), np.corrcoef(x, share)[0, 1], slope))
    if a.out:
        loop.write_json(a.out, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
