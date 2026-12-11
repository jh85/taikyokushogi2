#!/usr/bin/env python3
"""What the capture of a free royal is worth, by real results (az/REPORT_restart.md, section 4).

At the open fixed starts (RUN/free_starts.json) two positions are played out many times: the one after
the capture of the free royal, and the one after the other sampled move that a trace values best after
all its visits. The players are the baseline against itself and the search of self-play against
itself. The table sets the mean result of the side that had the choice next to the network's values of
the two positions.

    .venv/bin/python az/python/truth.py positions --run RUN --trace RUN/probe/noise_free/trace.csv
    .venv/bin/python az/python/truth.py baseline --run RUN [--repeat 100] [--cut 4000]
    .venv/bin/python az/python/truth.py search --run RUN --name stage_a --net NET [--repeat 4] [--cut 2048] [--extra "..."]
    .venv/bin/python az/python/truth.py table --run RUN --nets stage_a=NET,after_2=NET
    .venv/bin/python az/python/truth.py calibration --run RUN --series iter2 --iterations 1-2

Changes nothing of a run; writes to RUN/probe/truth. `search` and `table` use GPU 0.
"""
import argparse
import collections
import csv
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import lib, royals  # noqa: E402
from tkaz import selfplay as sp  # noqa: E402

KINDS = ("capture", "other")


def out_dir(run):
    d = os.path.join(run, "probe", "truth")
    os.makedirs(d, exist_ok=True)
    return d


def positions_main(a):
    """The two positions of every open start: after the capture, and after the other sampled move with the
    best value after all visits of the trace."""
    enc = lib.Encoder()
    samples, is_open = royals.load_starts(os.path.join(a.run, "free_starts.json"))
    rows = collections.defaultdict(list)
    for r in csv.DictReader(open(a.trace)):
        if int(r["ply"]) == 0:
            rows[int(r["job"])].append(r)
    e = enc.encode(samples)
    out = []
    for job in range(len(samples)):
        if not is_open[job] or not rows[job]:
            continue
        lo, hi = e["move_begin"][job], e["move_begin"][job + 1]
        royal = set(np.nonzero(e["royals_captured"][lo:hi] > 0)[0].tolist())
        q = "q%d" % a.visits
        captures = [r for r in rows[job] if int(r["move"]) in royal and np.isfinite(float(r[q]))]
        others = [r for r in rows[job] if int(r["move"]) not in royal and np.isfinite(float(r[q]))]
        if not captures or not others:
            continue
        cap = max(captures, key=lambda r: float(r["prior"]))
        oth = max(others, key=lambda r: float(r[q]))
        g = e["global"][job]
        entry = {"start": job, "mover": int(samples[job]["stm"]), "royals": [int(np.argmax(g[0:3])) + 1, int(np.argmax(g[3:6])) + 1],
                 "pieces": [int(round(float(g[20]) * 402)), int(round(float(g[21]) * 402))], "root_value": float(cap["raw"])}
        for kind, r in (("capture", cap), ("other", oth)):
            child = enc.sample_after(samples[job], int(r["move"]))
            entry[kind] = {"move": int(r["move"]), "prior": float(r["prior"]), "q1": float(r["q1"]), "q": float(r[q]),
                           "sample": child.tobytes().hex()}
        out.append(entry)
    path = os.path.join(out_dir(a.run), "positions.json")
    json.dump(out, open(path, "w"))
    print("%s: %d open starts with a capture and another sampled move" % (path, len(out)))


def load_positions(run):
    return json.load(open(os.path.join(out_dir(run), "positions.json")))


def write_jobs(run, path, repeat, cut):
    """One job for every position, kind and repetition. Returns [(position index, kind)] by job."""
    enc = lib.Encoder()
    index = []
    with open(path, "w") as f:
        for i, p in enumerate(load_positions(run)):
            for kind in KINDS:
                sample = np.frombuffer(bytes.fromhex(p[kind]["sample"]), lib.SAMPLE)
                for _ in range(repeat):
                    f.write(enc.job_line(sample, len(index), 0, 3, 0, cut).rstrip("\n") + "\n")
                    index.append((i, kind))
    return index


def results_of(run, name):
    """The results of the play-outs of one player (several folders joined by +): by position and kind, the
    result of each play-out for the side that had the choice (1 win, -1 loss, 0 no winner; None when the
    play-out was cut)."""
    positions = load_positions(run)
    res = collections.defaultdict(list)
    plies = collections.defaultdict(list)
    for folder in name.split("+"):
        d = os.path.join(out_dir(run), folder)
        index = json.load(open(os.path.join(d, "index.json")))
        for r in sp.read_csv(os.path.join(d, "games.csv")):
            i, kind = index[int(r["job"])]
            mover = positions[i]["mover"]
            winner = int(r["winner"])
            value = None if r["end"] == "truncated" else (0 if winner < 0 else (1 if winner == mover else -1))
            res[(i, kind)].append(value)
            plies[(i, kind)].append(int(r["plies"]))
    return res, plies


def baseline_main(a):
    d = os.path.join(out_dir(a.run), "baseline")
    os.makedirs(d, exist_ok=True)
    jobs = os.path.join(d, "jobs.txt")
    json.dump(write_jobs(a.run, jobs, a.repeat, a.cut), open(os.path.join(d, "index.json"), "w"))
    for f in glob.glob(os.path.join(d, "*.tkg")):
        os.remove(f)
    out = sp.play(os.path.join(d, "play.log"), jobs=jobs, a="baseline", b="baseline", out=os.path.join(d, "g"), csv_path=os.path.join(d, "games.csv"),
                  threads=a.threads, slots=4, seed=a.seed)
    print(out.strip().splitlines()[0])


def search_main(a):
    import loop
    cfg = loop.config(a.run)
    d = os.path.join(out_dir(a.run), a.name)
    os.makedirs(d, exist_ok=True)
    jobs = os.path.join(d, "jobs.txt")
    json.dump(write_jobs(a.run, jobs, a.repeat, a.cut), open(os.path.join(d, "index.json"), "w"))
    for f in glob.glob(os.path.join(d, "*.tkg")):
        os.remove(f)
    extra = loop.selfplay_options(cfg) + (a.extra.split() if a.extra else [])
    with sp.Server({0: a.net}, os.path.join(d, "server.log")) as server:
        out = sp.play(os.path.join(d, "play.log"), jobs=jobs, a="net:0", b="net:0", server=server.address, out=os.path.join(d, "g"),
                      csv_path=os.path.join(d, "games.csv"), threads=cfg["threads"], slots=cfg["slots"], seed=a.seed, extra=extra)
    json.dump({"net": a.net, "options": extra, "repeat": a.repeat, "cut": a.cut}, open(os.path.join(d, "what.json"), "w"))
    print(out.strip().splitlines()[0])


def summary(run, name, select=None):
    """Means over the positions (each position counts once, by the mean of its play-outs that reached a real
    result), for the capture, the other move and their difference, with standard errors over positions."""
    res, plies = results_of(run, name)
    positions = load_positions(run)
    per = {k: [] for k in KINDS}
    diff, reached, length = [], {k: [] for k in KINDS}, {k: [] for k in KINDS}
    every = {k: [] for k in KINDS}       # all play-outs
    diff_all = []                        # by position, a cut play-out counted as no winner
    for i in range(len(positions)):
        if select is not None and not select(positions[i]):
            continue
        m = {}
        for kind in KINDS:
            v = res.get((i, kind), [])
            if not v:
                continue
            real = [x for x in v if x is not None]
            reached[kind].append(len(real) / len(v))
            length[kind].append(float(np.mean(plies[(i, kind)])))
            if real:
                m[kind] = float(np.mean(real))
                per[kind].append(m[kind])
        if len(m) == 2:
            diff.append(m["capture"] - m["other"])
        if all(res.get((i, kind)) for kind in KINDS):
            for kind in KINDS:
                every[kind] += res[(i, kind)]
            diff_all.append(float(np.mean([x or 0 for x in res[(i, "capture")]]) - np.mean([x or 0 for x in res[(i, "other")]])))
    se = lambda x: float(np.std(x, ddof=1) / np.sqrt(len(x))) if len(x) > 1 else float("nan")
    mean = lambda x: float(np.mean(x)) if len(x) else float("nan")
    shares = {k: {"play_outs": len(v), "win": mean([x == 1 for x in v]), "loss": mean([x == -1 for x in v]), "none": mean([x == 0 for x in v]),
                  "cut": mean([x is None for x in v])} for k, v in every.items()}
    return {"all_positions": len(diff_all), "shares": shares, "difference_cut_as_none": mean(diff_all), "difference_cut_as_none_se": se(diff_all),
            "positions": len(diff), "capture": mean(per["capture"]), "capture_se": se(per["capture"]), "other": mean(per["other"]),
            "other_se": se(per["other"]), "difference": mean(diff), "difference_se": se(diff),
            "capture_better": mean([d > 0 for d in diff]), "other_better": mean([d < 0 for d in diff]),
            "reached": {k: mean(reached[k]) for k in KINDS}, "plies": {k: mean(length[k]) for k in KINDS}}


def table_main(a):
    import probe
    positions = load_positions(a.run)
    nets = dict(x.split("=", 1) for x in a.nets.split(",")) if a.nets else {}
    children = {k: np.frombuffer(b"".join(bytes.fromhex(p[k]["sample"]) for p in positions), lib.SAMPLE) for k in KINDS}
    result = {"positions": len(positions), "values": {}, "play": {}}
    # the network's value of the two positions, for the side that had the choice (the child is the other side's move)
    for name, path in nets.items():
        v = {k: -probe.values_of(path, children[k]) for k in KINDS}
        result["values"][name] = {"capture": float(v["capture"].mean()), "other": float(v["other"].mean()),
                                  "difference": float((v["capture"] - v["other"]).mean()),
                                  "difference_se": float((v["capture"] - v["other"]).std(ddof=1) / np.sqrt(len(positions))),
                                  "capture_higher": float((v["capture"] > v["other"]).mean()), "per_position": {k: v[k].tolist() for k in KINDS}}
    q = {k: np.array([p[k]["q"] for p in positions]) for k in KINDS}
    result["values"]["the trace, after all visits"] = {"capture": float(q["capture"].mean()), "other": float(q["other"].mean()),
                                                        "difference": float((q["capture"] - q["other"]).mean()),
                                                        "difference_se": float((q["capture"] - q["other"]).std(ddof=1) / np.sqrt(len(positions))),
                                                        "capture_higher": float((q["capture"] > q["other"]).mean())}
    if a.players:
        players, folders = zip(*(x.split("=", 1) for x in a.players.split(",")))
    else:
        players = folders = [n for n in sorted(os.listdir(out_dir(a.run))) if os.path.exists(os.path.join(out_dir(a.run), n, "games.csv"))]
    folder_of = dict(zip(players, folders))
    classes = {"all": None, "two royals against one before the capture": lambda p: p["royals"] == [2, 1],
               "two against two": lambda p: p["royals"] == [2, 2], "one against one": lambda p: p["royals"] == [1, 1],
               "one against two": lambda p: p["royals"] == [1, 2],
               "the side with the choice has fewer than 30 pieces": lambda p: p["pieces"][0] < 30,
               "30 pieces or more": lambda p: p["pieces"][0] >= 30}
    for name in players:
        result["play"][name] = {c: summary(a.run, folder_of[name], sel) for c, sel in classes.items()}
    print("%d open starts. Values and results are for the side that had the choice: 1 a win, -1 a loss.\n" % len(positions))
    print("| The network's value of the position | After the capture | After the other move | Difference | The capture is valued higher |")
    print("| --- | --- | --- | --- | --- |")
    for name, v in result["values"].items():
        print("| %s | %+.3f | %+.3f | %+.3f ± %.3f | %.0f %% |" % (name, v["capture"], v["other"], v["difference"], v["difference_se"], 100 * v["capture_higher"]))
    for c in classes:
        rows = [(name, result["play"][name][c]) for name in players if result["play"][name][c]["all_positions"]]
        if not rows:
            continue
        print("\n%s (%d positions)\n" % (c, rows[0][1]["all_positions"]))
        print("| Played out by | Play-outs of each position | After the capture: won, lost, no winner, cut | After the other move | "
              "Won less lost, capture less other (a cut counts as no winner) |")
        print("| --- | --- | --- | --- | --- |")
        for name, s in rows:
            sh = s["shares"]
            cell = lambda k: "%.1f %%, %.1f %%, %.1f %%, %.1f %%" % (100 * sh[k]["win"], 100 * sh[k]["loss"], 100 * sh[k]["none"], 100 * sh[k]["cut"])
            print("| %s | %d | %s | %s | %+.3f ± %.3f |" % (name, sh["capture"]["play_outs"] // max(1, s["all_positions"]), cell("capture"), cell("other"),
                                                           s["difference_cut_as_none"], s["difference_cut_as_none_se"]))
        print("\nOnly the play-outs that reached a result:\n")
        print("| Played out by | Mean result after the capture | After the other move | Difference | Positions where the capture does better, worse | "
              "Play-outs with a real result: capture, other | Mean plies: capture, other |")
        print("| --- | --- | --- | --- | --- | --- | --- |")
        for name, s in rows:
            print("| %s | %+.3f ± %.3f | %+.3f ± %.3f | %+.3f ± %.3f | %.0f %%, %.0f %% | %.0f %%, %.0f %% | %.0f, %.0f |" % (
                name, s["capture"], s["capture_se"], s["other"], s["other_se"], s["difference"], s["difference_se"], 100 * s["capture_better"],
                100 * s["other_better"], 100 * s["reached"]["capture"], 100 * s["reached"]["other"], s["plies"]["capture"], s["plies"]["other"]))
    json.dump(result, open(os.path.join(out_dir(a.run), "result.json"), "w"), indent=1)


PIECE_CLASSES = [(0, 60, "fewer than 60 pieces on the board"), (60, 150, "60 to 149"), (150, 10000, "150 or more")]


def calibration_main(a):
    """From the rows of iterations alone: the network's value and the search's value of a position against
    the real result of its episode, by the royals of both sides and by the number of pieces on the board.
    Endgame episodes that ended with a result of the game."""
    from tkaz import archive as A, episodes as E, rows
    lo, hi = (int(x) for x in a.iterations.split("-"))
    enc = lib.Encoder(threads=24)
    acc = collections.defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0, 0.0])      # the last two: rows of cut episodes, their network value
    for i in range(lo, hi + 1):
        block = rows.Block(os.path.join(a.run, a.series, "%04d" % i, "rows"))
        for b in range(0, len(block), 8192):
            r, _ = block.take(np.arange(b, min(len(block), b + 8192)))
            r = r[r["start_kind"] == A.START_E]
            if len(r) == 0:
                continue
            real = E.has_real_result(r["end"])
            g = enc.encode(r["sample"])["global"]
            own, other = np.argmax(g[:, 0:3], 1) + 1, np.argmax(g[:, 3:6], 1) + 1
            pieces = np.rint((g[:, 20] + g[:, 21]) * 402).astype(int)
            raw, mix, result = r["raw"][:, 0] - r["raw"][:, 2], r["mix"][:, 0] - r["mix"][:, 2], r["sample"]["result"].astype(float)
            for k in range(len(r)):
                c = next(n for lo_, hi_, n in PIECE_CLASSES if lo_ <= pieces[k] < hi_)
                for key in ((int(own[k]), int(other[k]), c), (int(own[k]), int(other[k]), "all")):
                    t = acc[key]
                    if real[k]:
                        t[0] += 1; t[1] += raw[k]; t[2] += mix[k]; t[3] += result[k]
                    else:
                        t[4] += 1; t[5] += raw[k]
    out = {}
    print("Endgame episodes of iterations %s of %s that ended with a result of the game; rows searched in full." % (a.iterations, a.series))
    print("Values and results are for the side to move: 1 a win, -1 a loss.\n")
    print("| Royals of the side to move, of the other side | Pieces | Rows | The network's value | The search's value | Real result | Network less result | "
          "Rows of the class in episodes that were cut | The network's value there |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for (own, other) in ((2, 2), (2, 1), (1, 2), (1, 1)):
        for c in [n for _l, _h, n in PIECE_CLASSES] + ["all"]:
            n, raw, mix, result, cut, cut_raw = acc[(own, other, c)]
            if n == 0:
                continue
            out["%d v %d, %s" % (own, other, c)] = {"rows": int(n), "network": float(raw / n), "search": float(mix / n), "result": float(result / n),
                                                    "cut_rows": int(cut), "cut_network": float(cut_raw / cut) if cut else None}
            print("| %d, %d | %s | %d | %+.3f | %+.3f | %+.3f | %+.3f | %.0f %% | %s |" % (
                own, other, c, n, raw / n, mix / n, result / n, (raw - result) / n, 100 * cut / (cut + n), "%+.3f" % (cut_raw / cut) if cut else ""))
    json.dump(out, open(os.path.join(out_dir(a.run), "calibration_%s_%s.json" % (a.series, a.iterations)), "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("positions")
    p.add_argument("--run", required=True)
    p.add_argument("--trace", required=True)
    p.add_argument("--visits", type=int, default=512)
    b = sub.add_parser("baseline")
    b.add_argument("--run", required=True)
    b.add_argument("--repeat", type=int, default=100)
    b.add_argument("--cut", type=int, default=4000)
    b.add_argument("--threads", type=int, default=24)
    b.add_argument("--seed", type=int, default=20261210)
    s = sub.add_parser("search")
    s.add_argument("--run", required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--net", required=True)
    s.add_argument("--repeat", type=int, default=4)
    s.add_argument("--cut", type=int, default=2048)
    s.add_argument("--seed", type=int, default=20261210)
    s.add_argument("--extra", default=None, help="more options of `tk-az play`, in one string")
    t = sub.add_parser("table")
    t.add_argument("--run", required=True)
    t.add_argument("--nets", default=None, help="name=path of the networks whose values are shown, comma separated")
    t.add_argument("--players", default=None, help="label=folder[+folder] of the play-outs to show, comma separated (default: every folder)")
    c = sub.add_parser("calibration")
    c.add_argument("--run", required=True)
    c.add_argument("--series", default="iter2")
    c.add_argument("--iterations", default="1-2")
    a = ap.parse_args()
    return {"calibration": calibration_main, "positions": positions_main, "baseline": baseline_main, "search": search_main, "table": table_main}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
