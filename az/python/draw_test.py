#!/usr/bin/env python3
"""The test of a cost of the draw by repetition in the search of self-play (SearchParams::repetitionCost;
az/REPORT_restart.md, section 30): the network of an iteration under the settings of self-play, episodes from
the initial position cut at ply 512, the same jobs and the same seed in every arm.

    P="CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 TKAZ_BUILD=az/build_open .venv/bin/python az/python/draw_test.py"
    $P play --run RUN --iteration 132       # the three arms side by side on one server (GPU)
    $P read --run RUN --iteration 132       # the numbers, from the records (CPU)
    $P judge --run RUN --iteration 132      # the limits of 30.3; nothing follows from them by itself

Arms, in RUN/probe/draw/ITERATION: `c0` (the run as it is), `c1` (a repetition without checks is worth -0.1 in
the search to the side that completes it), `c2` (-0.2). All open as the arm of the opening test that passed.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import looks  # noqa: E402
import loop  # noqa: E402
from tkaz import selfplay as sp  # noqa: E402

SERIES = "iter2"
ARMS = {"c0": 0.0, "c1": 0.1, "c2": 0.2}
LATER = 16          # (c): the mover's value this many plies after it declined, against its value where it declined
BANDS = [(-2.0, -0.2), (-0.2, -0.1), (-0.1, 0.0), (0.0, 0.1), (0.1, 2.0)]


def folder(run, iteration):
    d = os.path.join(run, "probe", "draw", "%04d" % iteration)
    os.makedirs(d, exist_ok=True)
    return d


def play_main(a):
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    out = folder(run, a.iteration)
    net = os.path.join(loop.iteration_dir(run, SERIES, a.iteration), "net.pt")
    opening = json.loads(a.opening) if a.opening else None
    options = loop.selfplay_options(cfg) + ["--mark-repetition"] + loop.opening_options(opening)
    near = loop.near_of(run, SERIES, a.iteration + 1)
    if near:
        net, _head = loop.near_net(run, SERIES, net, a.iteration, cfg)
        options += loop.near_options(near)
    options += loop.repetition_options(loop.repetition_of(run, SERIES, a.episodes_as))
    jobs = os.path.join(out, "jobs.txt")
    with open(jobs, "w") as f:
        for k in range(a.episodes):
            f.write("%d 0 1 0 %d 0 0 - startpos\n" % (k, a.horizon))
    extra = {n: options + (["--repetition-cost", str(c)] if c else []) for n, c in ARMS.items()}
    todo = [n for n in ARMS if not os.path.exists(os.path.join(out, n + ".done"))]
    with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
        procs = {n: sp.start_play(os.path.join(out, n + ".log"), jobs=jobs, a="net:0", b="net:0", server=server.address, out=os.path.join(out, n),
                                  csv_path=os.path.join(out, n + ".csv"), threads=10, slots=14, seed=cfg["seed"] * 1000 + a.iteration, extra=extra[n])
                 for n in todo}
        for n, p in procs.items():
            if p.wait() != 0:
                raise RuntimeError("the arm %s failed (see %s)" % (n, os.path.join(out, n + ".log")))
            loop.write_json(os.path.join(out, n + ".done"), {"options": extra[n], "opening": opening})
            print(n, "played", flush=True)
    return 0


def declined(g):
    """The plies at which the mover could complete a fourth occurrence and did not: (ply, its value there, its
    value LATER plies on). Later: its own search then; after the end of the episode the result for it (a win 1,
    a loss -1, no winner 0); in an episode cut before, its last search."""
    out = []
    n, v = g["plies"], g["v"]
    for t in g["could"]:
        if t == n - 1 and g["end"] in ("repetition", "mutual-perpetual", "perpetual-check"):
            continue                                    # it completed it
        if t + LATER < n:
            later = float(v[t + LATER])
        elif g["end"] == "truncated":
            own = np.arange(t, n, 2)
            if own[-1] == t:
                continue
            later = float(v[own[-1]])
        else:
            mover_is_sente = bool(g["sente"][t])
            later = 0.0 if g["winner"] < 0 else (1.0 if (g["winner"] == 0) == mover_is_sente else -1.0)
        out.append((t, float(v[t]), later))
    return out


def read_arm(out, name):
    facts = looks.facts_of(os.path.join(out, name), at=(20,))
    n = len(facts)
    rep = [g for g in facts if g["end"] == "repetition"]
    unmarked = sum(1 for g in rep if (g["plies"] - 1) not in g["could"])
    plies = [g["plies"] for g in facts]
    r = {"episodes": n, "plies": int(sum(plies)), "ends": {e: sum(1 for g in facts if g["end"] == e) for e in sorted({g["end"] for g in facts})},
         "repetition": looks.proportion(len(rep), n), "repetition_plies": looks_quartiles([g["plies"] for g in rep]),
         "repetition_last_ply_not_marked": unmarked,
         "at20": looks.different(facts, 20),
         "returns": looks.share([g["returns"] for g in facts], plies),
         "undo": looks.share([g["undo"] for g in facts], plies),
         "undo_early": looks.share([g["undo_early"] for g in facts], [g["plies_early"] for g in facts]),
         "undo_moves": int(sum(g["undo"] for g in facts)), "undo_back": int(sum(g["undo_back"] for g in facts)),
         "royal": looks.proportion(sum(1 for g in facts if g["royal"] is not None), n),
         "royal_256": looks.proportion(sum(1 for g in facts if g["royal"] is not None and g["royal"] <= 256), n),
         "royal_ply": looks_quartiles([g["royal"] for g in facts if g["royal"] is not None])}
    per = [declined(g) for g in facts]
    flat = [x for p in per for x in p]
    r["declined"] = {"plies": len(flat), "episodes": sum(1 for p in per if p),
                     "could": int(sum(len(g["could"]) for g in facts)),
                     "change": looks.share([sum(x[2] - x[1] for x in p) for p in per], [len(p) for p in per]),
                     "value_there": float(np.mean([x[1] for x in flat])) if flat else None,
                     "value_later": float(np.mean([x[2] for x in flat])) if flat else None,
                     "bands": [{"from": lo, "to": hi, "plies": sum(1 for x in flat if lo <= x[1] < hi),
                                "change": float(np.mean([x[2] - x[1] for x in flat if lo <= x[1] < hi])) if any(lo <= x[1] < hi for x in flat) else None}
                               for lo, hi in BANDS]}
    # the first ply of an episode at which the completing move was there and was not played
    first = [p[0] for p in per if p]
    r["declined"]["first"] = {"episodes": len(first), "change": [float(np.mean([x[2] - x[1] for x in first])), float(np.std([x[2] - x[1] for x in first], ddof=1) / math.sqrt(len(first)))] if len(first) > 1 else None}
    return r


def looks_quartiles(x):
    return [float(q) for q in np.percentile(x, [25, 50, 75])] if len(x) else None


def read_main(a):
    run = os.path.abspath(a.run)
    out = folder(run, a.iteration)
    result = {n: read_arm(out, n) for n in ARMS if os.path.exists(os.path.join(out, n + ".done"))}
    loop.write_json(os.path.join(out, "result.json"), result)
    pc = lambda x: "%.1f %% ± %.1f" % (100 * x[0], 100 * x[1])
    for n, r in result.items():
        d = r["declined"]
        print("== %s (c = %s): %d episodes, %d plies; ends %s" % (n, ARMS[n], r["episodes"], r["plies"], r["ends"]))
        print("   by repetition: %s; their plies (quartiles) %s; last ply not marked: %d" % (pc(r["repetition"]), r["repetition_plies"], r["repetition_last_ply_not_marked"]))
        print("   different positions at ply 20: %d of %d (the most frequent %d)" % (r["at20"]["different"], r["at20"]["episodes"], r["at20"]["most_frequent"]))
        print("   plies that return to a position the episode has seen: %s" % pc(r["returns"]))
        print("   moves that undo the mover's last: %s (the first 300 plies %s); %d moves, of them %d back into a position seen before (%.0f %%), %d one side's alone" % (
            pc(r["undo"]), pc(r["undo_early"]), r["undo_moves"], r["undo_back"], 100 * r["undo_back"] / max(1, r["undo_moves"]), r["undo_moves"] - r["undo_back"]))
        print("   a royal captured before the cut: %s; by ply 256: %s; the ply of the first (quartiles) %s" % (pc(r["royal"]), pc(r["royal_256"]), r["royal_ply"]))
        print("   the completing move was there at %d plies, not played at %d (in %d episodes): the mover's value there %s, %d plies later %s, change %s" % (
            d["could"], d["plies"], d["episodes"], "%+.3f" % d["value_there"] if d["plies"] else "-", LATER, "%+.3f" % d["value_later"] if d["plies"] else "-",
            "%+.3f ± %.3f" % tuple(d["change"]) if d["plies"] else "-"))
        print("      by the value there: " + "; ".join("%+.1f to %+.1f: %d plies, %s" % (b["from"], b["to"], b["plies"], "%+.3f" % b["change"] if b["plies"] else "-") for b in d["bands"]))
        if d["first"]["change"]:
            print("      the first such ply of an episode only (%d): change %+.3f ± %.3f" % (d["first"]["episodes"], *d["first"]["change"]))
    return 0


def judge(result):
    """The limits of az/REPORT_restart.md, 30.3, named before the test was played. Nothing follows from them by
    itself: the decision is the user's."""
    base, out = result["c0"], {}
    two = lambda x, y: 2 * math.sqrt(x[1] ** 2 + y[1] ** 2)
    for n in ("c1", "c2"):
        r, c = result[n], ARMS[n]
        d = r["declined"]
        checks = {
            "a": (r["repetition"][0] <= 0.5 * base["repetition"][0] and base["repetition"][0] - r["repetition"][0] > two(r["repetition"], base["repetition"]),
                  "episodes by repetition %.1f %%, without the cost %.1f %% (at most half of it, and lower by more than two standard errors, %.1f points)" % (
                      100 * r["repetition"][0], 100 * base["repetition"][0], 100 * two(r["repetition"], base["repetition"]))),
            "b1": (r["returns"][0] - base["returns"][0] <= two(r["returns"], base["returns"]),
                   "plies that return to a position seen %.2f %%, without %.2f %% (not higher by more than two standard errors, %.2f points)" % (
                       100 * r["returns"][0], 100 * base["returns"][0], 100 * two(r["returns"], base["returns"]))),
            "b2": (r["undo"][0] - base["undo"][0] <= two(r["undo"], base["undo"]),
                   "moves that undo %.2f %%, without %.2f %% (not higher by more than two standard errors, %.2f points)" % (
                       100 * r["undo"][0], 100 * base["undo"][0], 100 * two(r["undo"], base["undo"]))),
            "b3": (base["royal"][0] - r["royal"][0] <= two(r["royal"], base["royal"]) and base["royal_256"][0] - r["royal_256"][0] <= two(r["royal_256"], base["royal_256"]),
                   "a royal captured before the cut %.1f %%, without %.1f %%; by ply 256 %.1f %%, without %.1f %% (neither lower by more than two standard errors, %.1f and %.1f points)" % (
                       100 * r["royal"][0], 100 * base["royal"][0], 100 * r["royal_256"][0], 100 * base["royal_256"][0],
                       100 * two(r["royal"], base["royal"]), 100 * two(r["royal_256"], base["royal_256"]))),
            "c": (d["plies"] == 0 or d["change"][0] >= -c,
                  "where the completing move was not played (%d plies): the mover's value %d plies later less its value there %s (not under %+.1f)" % (
                      d["plies"], LATER, "%+.3f ± %.3f" % tuple(d["change"]) if d["plies"] else "-", -c)),
        }
        out[n] = {"passes": all(ok for ok, _t in checks.values()), "checks": {k: {"holds": bool(ok), "text": t} for k, (ok, t) in checks.items()}}
    return out


def judge_main(a):
    run = os.path.abspath(a.run)
    out = folder(run, a.iteration)
    j = judge(json.load(open(os.path.join(out, "result.json"))))
    loop.write_json(os.path.join(out, "judgement.json"), j)
    for n in ("c1", "c2"):
        print("arm %s (c = %s): %s" % (n, ARMS[n], "passes" if j[n]["passes"] else "does not pass"))
        for k, c in j[n]["checks"].items():
            print("   (%s) %s: %s" % (k, "holds" if c["holds"] else "FAILS", c["text"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name, fn in (("play", play_main), ("read", read_main), ("judge", judge_main)):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        p.add_argument("--iteration", type=int, required=True)
        p.add_argument("--episodes", type=int, default=400)
        p.add_argument("--horizon", type=int, default=512)
        p.add_argument("--opening", default=None, help='play: how the episodes open, as in the schedule, e.g. {"gumbel": 1.0, "plies": 20}')
        p.add_argument("--episodes-as", type=int, default=133, help="play: repetition in the tree as self-play of this iteration has it")
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
