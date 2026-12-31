#!/usr/bin/env python3
"""The test of repetition in the tree (az/REPORT_restart.md, section 28): the network of an iteration with the
change against itself without, under the settings of a match of the series (the bonus for the nearer win on
both sides, the same head).

    P="CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 TKAZ_BUILD=az/build_rep .venv/bin/python az/python/repetition_test.py"
    $P play --run RUN --iteration 132          # three matches side by side on one server (GPU)
    .venv/bin/python az/python/repetition_test.py read --run RUN --iteration 132      # the numbers, from the records (CPU)

Sets, in RUN/probe/repetition/ITERATION: `a` (agent a searches with SearchParams::repetition 1, the claim of a
fourth occurrence; agent b without), `b` (agent a with 2: also a position that has occurred before counts as
its fourth occurrence), 100 games each: 50 openings with both colours; `none` (neither side with it), the 50
openings once: with one network and no noise the other colour is the same game.
"""
import argparse
import glob
import json
import math
import multiprocessing
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import limit  # noqa: E402
import loop  # noqa: E402
from tkaz import records  # noqa: E402
from tkaz import selfplay as sp  # noqa: E402

SERIES = "iter2"
SETS = {"a": 1, "b": 2, "none": 0}
EARLY = 300         # the plies of a game over which the moves that undo the mover's last are also counted apart


def folder(run, iteration):
    d = os.path.join(run, "probe", "repetition", "%04d" % iteration)
    os.makedirs(d, exist_ok=True)
    return d


def play_main(a):
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    out = folder(run, a.iteration)
    near = loop.near_of(run, SERIES, a.iteration)
    net = os.path.join(loop.iteration_dir(run, SERIES, a.iteration), "net.pt")
    extra = []
    if near:
        net, _head = loop.near_net(run, SERIES, net, a.iteration, cfg)
        extra = loop.near_options(near)
    lines = [line for line in open(sp.make_openings(os.path.join(run, "openings.txt"), seed=cfg["seed"])) if not line.startswith("#")][:a.games]
    parts = {}
    for name in SETS:
        parts[name] = os.path.join(out, "openings_%s.txt" % name)
        with open(parts[name], "w") as f:
            f.write("".join(lines if name != "none" else lines[0::2]))
    todo = [n for n in SETS if not os.path.exists(os.path.join(out, n + ".done"))]
    with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
        procs = {n: sp.match(server, "net:0", "net:0", parts[n], out, n, threads=10, slots=20, seed=cfg["seed"], limit=cfg["match_limit"], wait=False,
                             extra=extra + ["--repetition", str(SETS[n]), "--b-repetition", "0"]) for n in todo}
        for n, p in procs.items():
            if p.wait() != 0:
                raise RuntimeError("the match %s failed (see %s)" % (n, os.path.join(out, n + ".log")))
            loop.write_json(os.path.join(out, n + ".done"), sp.finish_match(out, n))
            print(n, json.dumps(sp.finish_match(out, n)), flush=True)
    return 0


def moves_file(path):
    """Of every game of a record file: the moves that undo the mover's own last move, by agent, and of a game
    that ends by repetition who completes it and how the two sides value it."""
    out = []
    for g in records.read_games(path):
        h, n = g.header, g.moves
        if n < 4:
            continue
        sente_first = g.start_sfen.split()[1] == "b"
        sa = int(h["sente_agent"])
        t = np.arange(n)
        agent = np.where((t % 2 == 0) == sente_first, sa, 1 - sa)
        p = g.plies[:n]
        fr, to = p["from"].astype(int), p["to"].astype(int)
        undo = np.zeros(n, bool)
        undo[2:] = (fr[2:] == to[:-2]) & (to[2:] == fr[:-2]) & (fr[2:] != to[2:])
        v = p["mix"][:, 0].astype(float) - p["mix"][:, 2].astype(float)
        row = {"job": int(h["job"]), "plies": n, "end": records.END_NAMES[int(h["end"])],
               "undo": [int(undo[agent == k].sum()) for k in (0, 1)], "moves": [int((agent == k).sum()) for k in (0, 1)],
               "undo_early": [int(undo[:EARLY][agent[:EARLY] == k].sum()) for k in (0, 1)], "moves_early": [int((agent[:EARLY] == k).sum()) for k in (0, 1)]}
        if row["end"] == "repetition":
            k = n - 1
            row["completed_by"] = int(agent[k])
            row["completer_value"] = float(np.mean(v[k::-2][:20]))          # its own last 20 searches, for itself
            row["other_value"] = float(np.mean(v[k - 1::-2][:20]))          # the other side's, for itself
        out.append(row)
    return out


def share(x, n):
    """The share sum(x) / sum(n) and its standard error over the games (a ratio of sums)."""
    x, n = np.asarray(x, float), np.asarray(n, float)
    r = x.sum() / n.sum()
    return float(r), float(np.sqrt(((x - r * n) ** 2).sum()) / n.sum())


def paired(x0, n0, x1, n1):
    """Share of agent a less share of agent b, game by game, and its standard error."""
    d = np.asarray(x0, float) / np.maximum(1, n0) - np.asarray(x1, float) / np.maximum(1, n1)
    return float(d.mean()), float(d.std(ddof=1) / math.sqrt(len(d)))


def read_set(out, name):
    prefix = os.path.join(out, name)
    files = sorted(glob.glob(prefix + "-*.tkg"))
    games = limit.games_of(prefix)
    with multiprocessing.Pool(min(16, len(files))) as pool:
        moves = [m for part in pool.map(moves_file, files) for m in part]
    score = sp.score_of(sp.read_csv(prefix + ".csv"))
    r = {"games": len(games), "score": score, "ends": score["ends"], "plies_mean": float(np.mean([g["plies"] for g in games])),
         "plies_quartiles": limit.quartiles([g["plies"] for g in games]),
         "plies_of_decided_quartiles": limit.quartiles([g["plies"] for g in games if g["won_by"] >= 0])}
    rep = [m for m in moves if m["end"] == "repetition"]
    r["repetition"] = {"games": len(rep), "completed_by": [sum(1 for m in rep if m["completed_by"] == k) for k in (0, 1)],
                       "list": [{k: m[k] for k in ("job", "plies", "completed_by", "completer_value", "other_value")} for m in sorted(rep, key=lambda m: m["plies"])]}
    for key, x, n in (("undo", "undo", "moves"), ("undo_early", "undo_early", "moves_early")):
        r[key] = {"a": share([m[x][0] for m in moves], [m[n][0] for m in moves]), "b": share([m[x][1] for m in moves], [m[n][1] for m in moves]),
                  "a_less_b": paired([m[x][0] for m in moves], [m[n][0] for m in moves], [m[x][1] for m in moves], [m[n][1] for m in moves])}
    leads = {}
    for k, who in ((0, "a"), (1, "b")):
        led = [g for g in games if g.get("first_lead_side") == k]
        leads[who] = {"leads": len(led), "won": sum(1 for g in led if g["won_by"] == k), "lost": sum(1 for g in led if g["won_by"] == 1 - k),
                      "no_winner": sum(1 for g in led if g["won_by"] < 0)}
    r["first_leads"] = leads
    r["no_winner"] = limit.no_winner(games)
    r["move_limit"] = sum(1 for g in games if g["end"] == "move-limit")
    return r


def read_main(a):
    run = os.path.abspath(a.run)
    out = folder(run, a.iteration)
    result = {n: read_set(out, n) for n in SETS if os.path.exists(os.path.join(out, n + ".csv"))}
    loop.write_json(os.path.join(out, "result.json"), result)
    pc = lambda x: "%.1f %%" % (100 * x)
    for n, r in result.items():
        s = r["score"]
        print("== %s: %d games; agent a %d won, %d without a winner, %d lost: %s ± %.1f; ends %s" % (n, r["games"], s["wins"], s["none"], s["losses"], pc(s["score"]), 100 * s["standard_error"], r["ends"]))
        print("   by repetition %d: completed by a %d, by b %d" % (r["repetition"]["games"], *r["repetition"]["completed_by"]))
        for m in r["repetition"]["list"]:
            print("      job %d, %d plies, completed by %s at %+.2f for itself, the other side at %+.2f for itself" % (m["job"], m["plies"], "ab"[m["completed_by"]], m["completer_value"], m["other_value"]))
        for key, label in (("undo", "the whole game"), ("undo_early", "the first %d plies" % EARLY)):
            u = r[key]
            print("   moves that undo the mover's last, %s: a %s ± %.1f, b %s ± %.1f; a less b, game by game: %+.1f ± %.1f points" % (
                label, pc(u["a"][0]), 100 * u["a"][1], pc(u["b"][0]), 100 * u["b"][1], 100 * u["a_less_b"][0], 100 * u["a_less_b"][1]))
        for who in "ab":
            x = r["first_leads"][who]
            print("   first leads of %s: %d; won %d, lost %d, no winner %d" % (who, x["leads"], x["won"], x["lost"], x["no_winner"]))
        nw = r["no_winner"]
        print("   plies: mean %.0f, quartiles %s; of the games with a winner %s; at the move limit %d; without a winner %d, led at the end %d" % (
            r["plies_mean"], r["plies_quartiles"], r["plies_of_decided_quartiles"], r["move_limit"], nw["no_winner"], nw["led_at_the_end"]))
    return 0


def judge(result):
    """The limits of az/REPORT_restart.md, 28.3, named before the test was played, and what follows from them:
    {"arm": 0, 1 or 2, "a": {...}, "b": {...}, "b_wastes_fewer": ...}."""
    none = result["none"]
    p0 = none["move_limit"] / none["games"]
    out = {}
    for name in ("a", "b"):
        r = result[name]
        s, leads = r["score"], r["first_leads"]
        p1 = r["move_limit"] / r["games"]
        se = math.sqrt(p1 * (1 - p1) / r["games"] + p0 * (1 - p0) / none["games"])
        checks = {
            "P1": (r["repetition"]["completed_by"][1] <= 3, "%d games by a repetition the unchanged side completes (at most 3); the changed side completes %d" % (
                r["repetition"]["completed_by"][1], r["repetition"]["completed_by"][0])),
            "P2": (s["score"] >= 0.5 - 2 * s["standard_error"], "score %.1f %% ± %.1f (not more than two standard errors under 50 %%)" % (100 * s["score"], 100 * s["standard_error"])),
            "P3": (leads["a"]["lost"] <= leads["b"]["lost"] + 2, "first leads lost: the changed side %d of %d, the unchanged side %d of %d (at most two more)" % (
                leads["a"]["lost"], leads["a"]["leads"], leads["b"]["lost"], leads["b"]["leads"])),
            "P4": (p1 - p0 <= 2 * se, "at the move limit %d of %d, without the change %d of %d (difference %+.1f points, two standard errors %.1f)" % (
                r["move_limit"], r["games"], none["move_limit"], none["games"], 100 * (p1 - p0), 200 * se)),
        }
        out[name] = {"passes": all(ok for ok, _t in checks.values()), "checks": {k: {"holds": bool(ok), "text": t} for k, (ok, t) in checks.items()}}
    ua, ub = result["a"]["undo"]["a"], result["b"]["undo"]["a"]
    se = math.sqrt(ua[1] ** 2 + ub[1] ** 2)
    out["b_wastes_fewer"] = {"holds": bool(ua[0] - ub[0] > 2 * se),
                             "text": "moves that undo the mover's last, the changed side over the whole game: arm A %.1f %%, arm B %.1f %% (difference %+.1f points, two standard errors %.1f)" % (
                                 100 * ua[0], 100 * ub[0], 100 * (ub[0] - ua[0]), 200 * se)}
    if out["a"]["passes"] and out["b"]["passes"]:
        out["arm"] = 2 if out["b_wastes_fewer"]["holds"] else 1
    else:
        out["arm"] = 1 if out["a"]["passes"] else 2 if out["b"]["passes"] else 0
    return out


def judge_main(a):
    """Prints the judgement and, with --apply, writes the arm into the schedule of the series from --from on."""
    run = os.path.abspath(a.run)
    out = folder(run, a.iteration)
    j = judge(json.load(open(os.path.join(out, "result.json"))))
    loop.write_json(os.path.join(out, "judgement.json"), j)
    for name in ("a", "b"):
        print("arm %s: %s" % (name.upper(), "passes" if j[name]["passes"] else "does not pass"))
        for k, c in j[name]["checks"].items():
            print("   %s %s: %s" % (k, "holds" if c["holds"] else "FAILS", c["text"]))
    print("B clearly wastes fewer plies: %s: %s" % ("yes" if j["b_wastes_fewer"]["holds"] else "no", j["b_wastes_fewer"]["text"]))
    print("what follows: %s" % {0: "neither arm passes: the run goes on as it was", 1: "arm A goes in", 2: "arm B goes in"}[j["arm"]])
    if a.apply and j["arm"]:
        import days
        days.set_schedule(run, "repetition", a.since, j["arm"])
        loop.say(run, "repetition in the tree: arm %s from iteration %d on, in self-play and in the matches (az/REPORT_restart.md, section 28)" % ("AB"[j["arm"] - 1], a.since))
    print("ARM=%d" % j["arm"])
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name, fn in (("play", play_main), ("read", read_main), ("judge", judge_main)):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        p.add_argument("--iteration", type=int, required=True)
        p.add_argument("--games", type=int, default=100)
        p.add_argument("--apply", action="store_true", help="judge: write the arm into the schedule")
        p.add_argument("--since", type=int, default=133, help="judge --apply: the first iteration that plays with it")
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
