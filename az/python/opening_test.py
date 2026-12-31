#!/usr/bin/env python3
"""The test of a remedy for the opening of self-play (az/REPORT_restart.md, 29.4): the network of an iteration
under the settings of self-play, episodes from the initial position cut at ply 64, the same jobs and the same
seed in every arm.

    P="CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 TKAZ_BUILD=az/build_open .venv/bin/python az/python/opening_test.py"
    $P play --run RUN --iteration 132       # the four arms side by side on one server (GPU)
    $P read --run RUN --iteration 132       # the numbers, from the records (CPU)
    $P judge --run RUN --iteration 132 [--apply]

Arms, in RUN/probe/opening/ITERATION: `now` (noise 0.25 throughout), `N20` and `N30` (noise 1.0 before ply 20,
30), `P8` (plies 0 to 7 drawn from the prior without a search).
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import looks  # noqa: E402
import loop  # noqa: E402
from tkaz import selfplay as sp  # noqa: E402

SERIES = "iter2"
# what an arm is in the schedule of the series (loop.opening_options), and the ply at which its special plies end
ARMS = {"now": (None, 20), "N20": ({"gumbel": 1.0, "plies": 20}, 20), "N30": ({"gumbel": 1.0, "plies": 30}, 30), "P8": ({"prior_plies": 8}, 8)}
ORDER = ["N20", "N30", "P8"]
AFTER = 8           # Q2: the searches of this many plies after the special plies value the position they end in


def folder(run, iteration):
    d = os.path.join(run, "probe", "opening", "%04d" % iteration)
    os.makedirs(d, exist_ok=True)
    return d


def play_main(a):
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    out = folder(run, a.iteration)
    net = os.path.join(loop.iteration_dir(run, SERIES, a.iteration), "net.pt")
    options = loop.selfplay_options(cfg) + ["--fast-detail"]       # the detail of every search: the place of the move played in the prior
    near = loop.near_of(run, SERIES, a.iteration + 1)
    if near:
        net, _head = loop.near_net(run, SERIES, net, a.iteration, cfg)
        options += loop.near_options(near)
    options += loop.repetition_options(loop.repetition_of(run, SERIES, a.episodes_as))
    jobs = os.path.join(out, "jobs.txt")
    with open(jobs, "w") as f:
        for k in range(a.episodes):
            f.write("%d 0 1 0 %d 0 0 - startpos\n" % (k, a.horizon))
    todo = [n for n in ARMS if not os.path.exists(os.path.join(out, n + ".done"))]
    with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
        procs = {n: sp.start_play(os.path.join(out, n + ".log"), jobs=jobs, a="net:0", b="net:0", server=server.address, out=os.path.join(out, n),
                                  csv_path=os.path.join(out, n + ".csv"), threads=8, slots=13, seed=cfg["seed"] * 1000 + a.iteration,
                                  extra=options + loop.opening_options(ARMS[n][0])) for n in todo}
        for n, p in procs.items():
            if p.wait() != 0:
                raise RuntimeError("the arm %s failed (see %s)" % (n, os.path.join(out, n + ".log")))
            loop.write_json(os.path.join(out, n + ".done"), {"options": options + loop.opening_options(ARMS[n][0])})
            print(n, "played", flush=True)
    return 0


def after(facts, k):
    """Q2 at ply k: of every episode that goes on for AFTER plies from it, the mean value for Sente of the
    searches of those plies; the mean of its absolute value and the share beyond 0.3."""
    x = []
    for g in facts:
        if g["plies"] >= k + AFTER:
            v = np.where(g["sente"], g["v"], -g["v"])[k:k + AFTER]
            x.append(abs(float(v.mean())))
    x = np.asarray(x)
    return {"episodes": len(x), "mean_abs": float(x.mean()), "beyond": float((x > 0.3).mean())}


def read_arm(out, name):
    special = ARMS[name][1]
    facts = looks.facts_of(os.path.join(out, name), at=(20, 50), special=max(30, special))
    r = {"episodes": len(facts), "at20": looks.different(facts, 20), "at50": looks.different(facts, 50),
         "after": {str(k): after(facts, k) for k in sorted({special, 8, 20, 30})},
         "ends": {e: sum(1 for g in facts if g["end"] == e) for e in sorted({g["end"] for g in facts})},
         "undo": looks.share([g["undo"] for g in facts], [g["plies"] for g in facts]),
         "opening_plies": sorted({len(g["opening"]) for g in facts})}
    ranks = [x for g in facts for x in g["ranks"][:special] if x is not None]
    r["first"] = float(np.mean([x == 0 for x in ranks]))
    r["first_three"] = float(np.mean([x < 3 for x in ranks]))
    r["searches_ranked"] = len(ranks)
    return r


def read_main(a):
    run = os.path.abspath(a.run)
    out = folder(run, a.iteration)
    result = {n: read_arm(out, n) for n in ARMS if os.path.exists(os.path.join(out, n + ".done"))}
    loop.write_json(os.path.join(out, "result.json"), result)
    pc = lambda x: "%.1f %%" % (100 * x)
    for n, r in result.items():
        k = str(ARMS[n][1])
        print("== %s: %d episodes, ends %s; plies played with the opening's settings %s" % (n, r["episodes"], r["ends"], r["opening_plies"]))
        print("   different positions at ply 20: %d of %d (the most frequent %d); at ply 50: %d of %d (%d)" % (
            r["at20"]["different"], r["at20"]["episodes"], r["at20"]["most_frequent"], r["at50"]["different"], r["at50"]["episodes"], r["at50"]["most_frequent"]))
        print("   the position at ply %s by the %d searches after it: mean absolute value %.3f, beyond 0.3: %s (%d episodes)" % (
            k, AFTER, r["after"][k]["mean_abs"], pc(r["after"][k]["beyond"]), r["after"][k]["episodes"]))
        print("      at the other plies: " + "; ".join("%s: %.3f, %s" % (q, x["mean_abs"], pc(x["beyond"])) for q, x in r["after"].items() if q != k))
        print("   the move played in the plies before %s: the prior's first %s, among its first three %s (%d searches)" % (k, pc(r["first"]), pc(r["first_three"]), r["searches_ranked"]))
        print("   moves that undo the mover's last: %s ± %.1f" % (pc(r["undo"][0]), 100 * r["undo"][1]))
    return 0


def judge(result):
    """The limits Q1 and Q2 of az/REPORT_restart.md, 29.4, named before the test was played; the arm taken is the
    first of N20, N30, P8 that passes."""
    out = {}
    for n in ORDER:
        r = result[n]
        x = r["after"][str(ARMS[n][1])]
        checks = {
            "Q1": (r["at20"]["different"] >= 140 and r["at50"]["different"] >= 190,
                   "different positions at ply 20: %d of %d (at least 140), at ply 50: %d of %d (at least 190)" % (
                       r["at20"]["different"], r["at20"]["episodes"], r["at50"]["different"], r["at50"]["episodes"])),
            "Q2": (x["mean_abs"] <= 0.15 and x["beyond"] <= 0.15,
                   "the position where the special plies end: mean absolute value %.3f (at most 0.15), beyond 0.3: %.1f %% (at most 15 %%)" % (x["mean_abs"], 100 * x["beyond"])),
        }
        out[n] = {"passes": all(ok for ok, _t in checks.values()), "checks": {k: {"holds": bool(ok), "text": t} for k, (ok, t) in checks.items()}}
    out["arm"] = next((n for n in ORDER if out[n]["passes"]), None)
    return out


def judge_main(a):
    """Prints the judgement and, with --apply, writes the arm into the schedule of the series from the first
    iteration that has not started yet."""
    run = os.path.abspath(a.run)
    out = folder(run, a.iteration)
    j = judge(json.load(open(os.path.join(out, "result.json"))))
    for n in ORDER:
        print("arm %s: %s" % (n, "passes" if j[n]["passes"] else "does not pass"))
        for k, c in j[n]["checks"].items():
            print("   %s %s: %s" % (k, "holds" if c["holds"] else "FAILS", c["text"]))
    print("what follows: %s" % ("no arm passes: the run goes on as it is" if j["arm"] is None else "arm %s goes in" % j["arm"]))
    if a.apply and j["arm"]:
        import days
        loop.opening_options(ARMS[j["arm"]][0])                       # the run's program must have the option
        started = max(i for i in range(1, 100000) if os.path.isdir(loop.iteration_dir(run, SERIES, i)) or i == 1)
        since = started + 1
        days.set_schedule(run, "opening", since, ARMS[j["arm"]][0])
        j["since"] = since
        loop.say(run, "the opening of the episodes from the initial position: arm %s from iteration %d on (az/REPORT_restart.md, 29.4)" % (j["arm"], since))
        print("SINCE=%d" % since)
    loop.write_json(os.path.join(out, "judgement.json"), j)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name, fn in (("play", play_main), ("read", read_main), ("judge", judge_main)):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        p.add_argument("--iteration", type=int, required=True)
        p.add_argument("--episodes", type=int, default=200)
        p.add_argument("--horizon", type=int, default=64)
        p.add_argument("--episodes-as", type=int, default=133, help="play: repetition in the tree as self-play of this iteration has it")
        p.add_argument("--apply", action="store_true", help="judge: write the arm into the schedule")
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
