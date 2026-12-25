"""The trial of the capture of a royal (az/REPORT_restart.md, section 26; ordered on 2026-12-24).

From positions of self-play in which the mover can take a royal and a full search decided the move, two episodes
each: one begins after the capture, one after the best other move of the recorded search (the capture forbidden
at the first move). Both are then played by the search of self-play for both sides, with the same seed.

  capture_trial.py positions --run RUN --iterations 69-84      draws the positions (no GPU)
  capture_trial.py play --run RUN --net NET                    plays both arms (GPU)
  capture_trial.py table --run RUN                             the result

The size, the limits and the readings are in the report and were named before the play.
"""
import argparse
import glob
import json
import multiprocessing
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import archive as A, lib, records, rows, selfplay as sp     # noqa: E402

CLASSES = [("under 0", -1.01, 0.0, 80), ("0 to 0.5", 0.0, 0.5, 160), ("0.5 to 0.9", 0.5, 0.9, 200),
           ("0.9 to 0.97", 0.9, 0.97, 200), ("0.97 to 0.99", 0.97, 0.99, 200), ("0.99 or more", 0.99, 1.01, 200)]
GROUPS = [("decided (0.9 or more)", ["0.9 to 0.97", "0.97 to 0.99", "0.99 or more"]), ("0.5 to 0.9", ["0.5 to 0.9"]),
          ("0 to 0.5", ["0 to 0.5"]), ("under 0", ["under 0"])]
HORIZON = 1024
SEED = 20261224
ARMS = ("capture", "other")


def out_dir(run):
    d = os.path.join(os.path.abspath(run), "probe", "capture_trial")
    os.makedirs(d, exist_ok=True)
    return d


def class_of(v):
    return next(name for name, lo, hi, _n in CLASSES if lo <= v < hi)


def candidates_file(args):
    """Of a record file: the positions in which the mover can take a royal, a full search decided the move (not
    by rule) and the record names another move the search looked at."""
    path, iteration = args
    enc = rows.encoder()
    out = []
    for game_index, game in enumerate(records.read_games(path)):
        n = game.moves
        if n == 0:
            continue
        s = enc.scan(game.raw, n, True, 0)
        pl = game.plies[:n]
        v = pl["mix"][:, 0].astype(np.float64) - pl["mix"][:, 2]
        idx = np.nonzero((s["audit"] & lib.AUDIT_ROYAL_CAPTURABLE != 0) & (pl["kind"] == records.KIND_SEARCHED) & (s["by_rule"] == 0) &
                         (pl["flags"] & records.PLY_DETAIL != 0))[0].astype(np.uint32)
        if not len(idx):
            continue
        samples, _r, _f = enc.replay(game.raw, idx)
        e = enc.encode(samples)
        for j, ply in enumerate(idx):
            ply = int(ply)
            b, c = e["move_begin"][j], e["move_begin"][j + 1]
            royal = [int(x) for x in np.nonzero(e["royals_captured"][b:c] > 0)[0]]
            logits, visits, _head = game.detail(ply)
            played = int(pl["sorted"][ply])
            took = bool(s["royals_taken"][ply] > 0)
            if not royal or took != (played in royal):
                continue
            # the capture: the one played, or the one with the highest prior
            capture = played if took else max(royal, key=lambda m: logits[m])
            # the other move: the one played, or the move not taking a royal that the search visited most (then by its value)
            if took:
                others = [(int(x["visits"]), float(x["q"][0]) - float(x["q"][2]), int(x["move"])) for x in visits
                          if int(x["visits"]) > 0 and int(x["move"]) not in royal and not x["proven_loss"]]
                if not others:
                    continue
                other = max(others)[2]
            else:
                other = played
            sample = samples[j:j + 1]
            out.append({"iteration": iteration, "file": os.path.basename(path), "game": game_index, "ply": ply, "value": float(v[ply]),
                        "class": class_of(float(v[ply])), "took": took, "free": bool(s["audit"][ply] & lib.AUDIT_ROYAL_FREE),
                        "mover": int(sample["stm"][0]), "pieces": int(s["pieces"][ply].sum()),
                        "capture": enc.sample_after(sample, capture).tobytes().hex(), "other": enc.sample_after(sample, other).tobytes().hex()})
    return out


def positions_main(a):
    lo, hi = (int(x) for x in a.iterations.split("-"))
    files = [(f, i) for i in range(lo, hi + 1) for f in sorted(glob.glob(os.path.join(os.path.abspath(a.run), a.series, "%04d" % i, "games", "g-*.tkg")))]
    with multiprocessing.Pool(a.processes) as pool:
        found = [x for part in pool.map(candidates_file, files, chunksize=1) for x in part]
    rng = np.random.default_rng(SEED)
    picked, counts = [], {}
    for name, _lo, _hi, want in CLASSES:
        of_class = [x for x in found if x["class"] == name]
        # one position an episode: the first of the class
        first = {}
        for x in of_class:
            key = (x["iteration"], x["file"], x["game"])
            if key not in first or x["ply"] < first[key]["ply"]:
                first[key] = x
        pool_ = [first[k] for k in sorted(first)]
        take = [pool_[k] for k in sorted(rng.choice(len(pool_), min(want, len(pool_)), replace=False))]
        counts[name] = {"found": len(of_class), "episodes": len(pool_), "drawn": len(take), "took": sum(x["took"] for x in take)}
        picked += take
    d = out_dir(a.run)
    json.dump({"iterations": [lo, hi], "seed": SEED, "horizon": HORIZON, "classes": counts, "positions": picked}, open(os.path.join(d, "positions.json"), "w"))
    for name, c in counts.items():
        print("%-13s %6d positions in %6d episodes; drawn %d, the capture was played in %d" % (name, c["found"], c["episodes"], c["drawn"], c["took"]))


def play_main(a):
    import loop
    cfg = loop.config(a.run)
    d = out_dir(a.run)
    positions = json.load(open(os.path.join(d, "positions.json")))["positions"]
    enc = lib.Encoder()
    near = loop.near_of(a.run, a.series, a.iteration)
    extra = loop.selfplay_options(cfg) + loop.near_options(near)
    with sp.Server({0: a.net}, os.path.join(d, "server.log")) as server:
        for arm in ARMS:
            if os.path.exists(os.path.join(d, arm + ".csv")):
                continue
            jobs = os.path.join(d, arm + ".jobs.txt")
            with open(jobs, "w") as f:
                for job, p in enumerate(positions):
                    f.write(enc.job_line(np.frombuffer(bytes.fromhex(p[arm]), lib.SAMPLE), job, 0, A.START_E, 0, HORIZON).rstrip("\n") + "\n")
            out = sp.play(os.path.join(d, "play.log"), jobs=jobs, a="net:0", b="net:0", server=server.address, csv_path=os.path.join(d, arm + ".csv.tmp"),
                          threads=cfg["threads"], slots=cfg["slots"], seed=SEED, extra=extra)
            os.replace(os.path.join(d, arm + ".csv.tmp"), os.path.join(d, arm + ".csv"))
            print(arm + ": " + out.strip().splitlines()[0], flush=True)
    json.dump({"net": a.net, "options": extra, "horizon": HORIZON, "seed": SEED}, open(os.path.join(d, "what.json"), "w"))
    table_main(a)


def results(run):
    """Per position and arm: the result for the mover of the position (1 won, 0 no winner within the horizon, -1
    lost) and the plies of the episode, the first move counted."""
    d = out_dir(run)
    positions = json.load(open(os.path.join(d, "positions.json")))["positions"]
    out = {}
    for arm in ARMS:
        games = {int(r["job"]): r for r in sp.read_csv(os.path.join(d, arm + ".csv"))}
        res, plies = [], []
        for job, p in enumerate(positions):
            g = games[job]
            winner = int(g["winner"])                       # 0: Sente, 1: Gote, otherwise none
            res.append(0 if winner not in (0, 1) or g["end"] != "royals" else (1 if winner == p["mover"] else -1))
            plies.append(int(g["plies"]) + 1)
        out[arm] = (np.array(res), np.array(plies))
    return positions, out


def paired(x, y):
    """Mean of x - y and its standard error, in points."""
    d = np.asarray(x, float) - np.asarray(y, float)
    return 100 * float(d.mean()), 100 * float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1 else float("nan")


def numbers(positions, res, sel):
    c, o = res["capture"], res["other"]
    k = np.nonzero(sel)[0]
    if not len(k):
        return {"positions": 0}
    both = k[(c[0][k] > 0) & (o[0][k] > 0)]
    q = lambda x: [float(v) for v in np.percentile(x, [25, 50, 75])] if len(x) else None
    return {"positions": int(len(k)), "took": int(sum(positions[i]["took"] for i in k)),
            "capture": {"won": float((c[0][k] > 0).mean()), "lost": float((c[0][k] < 0).mean()), "none": float((c[0][k] == 0).mean()), "plies_of_wins": q(c[1][k][c[0][k] > 0])},
            "other": {"won": float((o[0][k] > 0).mean()), "lost": float((o[0][k] < 0).mean()), "none": float((o[0][k] == 0).mean()), "plies_of_wins": q(o[1][k][o[0][k] > 0])},
            "won_capture_less_other": paired(c[0][k] > 0, o[0][k] > 0), "lost_capture_less_other": paired(c[0][k] < 0, o[0][k] < 0),
            "score_capture_less_other": paired(c[0][k] / 2.0, o[0][k] / 2.0),
            "both_won": int(len(both)), "plies_capture_less_other_where_both_win": q((c[1][both] - o[1][both])) if len(both) else None}


def table_main(a):
    positions, res = results(a.run)
    cls = np.array([p["class"] for p in positions])
    took = np.array([p["took"] for p in positions])
    out = {"classes": {}, "groups": {}, "by_what_the_search_played": {}}
    for name, _lo, _hi, _n in CLASSES:
        out["classes"][name] = numbers(positions, res, cls == name)
    for name, members in GROUPS:
        sel = np.isin(cls, members)
        out["groups"][name] = numbers(positions, res, sel)
        out["by_what_the_search_played"][name] = {"took": numbers(positions, res, sel & took), "did_not": numbers(positions, res, sel & ~took)}
    d = out_dir(a.run)
    json.dump(out, open(os.path.join(d, "result.json"), "w"), indent=1)
    pc = lambda x: "%.1f %%" % (100 * x)
    pm = lambda x: "%+.1f ± %.1f" % tuple(x)
    pl = lambda x: "-" if x is None else "%.0f (%.0f to %.0f)" % (x[1], x[0], x[2])
    lines = ["| Value of the position | Positions | The capture: the mover wins | loses | no winner | The other move: wins | loses | no winner | Won, capture less other | Lost, capture less other | Plies of the wins: capture | other |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for title, part in (("", out["classes"]), ("**", out["groups"])):
        for name, x in part.items():
            if not x["positions"] or (title and name in out["classes"]):
                continue
            c, o = x["capture"], x["other"]
            lines.append("| %s%s%s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                title, name, title, x["positions"], pc(c["won"]), pc(c["lost"]), pc(c["none"]), pc(o["won"]), pc(o["lost"]), pc(o["none"]),
                pm(x["won_capture_less_other"]), pm(x["lost_capture_less_other"]), pl(c["plies_of_wins"]), pl(o["plies_of_wins"])))
    text = "\n".join(lines)
    open(os.path.join(d, "table.md"), "w").write(text + "\n")
    print(text)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("positions", "play", "table"):
        s = sub.add_parser(name)
        s.add_argument("--run", required=True)
        s.add_argument("--series", default="iter2")
    sub.choices["positions"].add_argument("--iterations", default="69-84")
    sub.choices["positions"].add_argument("--processes", type=int, default=16)
    sub.choices["play"].add_argument("--net", required=True)
    sub.choices["play"].add_argument("--iteration", type=int, default=85)
    a = p.parse_args()
    {"positions": positions_main, "play": play_main, "table": table_main}[a.cmd](a)


if __name__ == "__main__":
    main()
