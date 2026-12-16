#!/usr/bin/env python3
"""Probes of the play in self-play: what the search does where a royal is free, how noisy its values
are, and how the settings of the search change both. Nothing here changes a run: the output goes to
RUN/probe (or --out).

    probe.py free 'RUN/iter/0001/games/g-*.tkg' [--out FILE.json]
    probe.py noise --run RUN [--records PATTERN] [--positions 600] [--visits 512] [--free FILE.json --out DIR]
    probe.py settings --run RUN --positions FILE.json [--net NET] [--out DIR] [--only 0,1] [--free-only]
    probe.py match --run RUN --settings 0,1,5 [--games 200]
    probe.py retrain --run RUN --name NAME [--no-selfplay-policy] [--selfplay-only] [--all-value-rows] [--target-weight W]
    probe.py target --run RUN [--records LABEL=GLOB ...]
    probe.py threat --run RUN

free: every position of the records in which a royal is free (az/src/audit.h), by how the move was
found: the root by rule (a win in 1 or 3, played without the network), or the search. For the
searches whose record keeps the detail: the prior of the capture, the share of the policy target on
it, its value and the values of the other moves the search looked at.

noise: positions searched in full are searched again with every sampled move visited `visits` times.
The difference between a move's value after 1, 2, 4, 8, 15 visits and after all of them says how much
of a value the search can trust after few visits. With --free: the positions of `free --out` that
the search decided, and the value of the capture against the other moves' after few and after all visits.

settings: the same network under the settings of SETTINGS, (a) from the positions of `free` that the
search decided, each started several times, and (b) on the same sample of an iteration's jobs.

match: the search as self-play runs it under a setting (noise, fast and full searches) against the
policy alone as a match plays it, on the openings of the matches, by the rules alone. With --opponent
search --full: a search of a match under a setting against the search of a match as it is.

retrain: the training of an iteration again, from the same network on the same rows with the same
seed, with one thing changed; the network goes to RUN/probe/retrain/NAME.

target: the policy target under a value weight of its own. The halving is played at weight 1 on the
traced values of `noise`; the target is built under each of RULES and set against the target built
from the values after 512 visits. With --records also: the share of the target on the capture, in
the searches with a free royal of those records.

threat: the real results of the held-out baseline games for positions in which a royal of the side to
move is under capture, and for positions right after a royal was lost.

The settings are options of `tk-az play` (az/src/search.h); none of them is a rule. GPU 0 only.
"""
import argparse
import collections
import csv
import glob
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import episodes as E  # noqa: E402
from tkaz import lib, records  # noqa: E402
from tkaz.archive import START_E  # noqa: E402

# name -> options added to those of the loop (later options win). The place in the list names the
# folder of a setting: add new ones at the end.
SETTINGS = [
    ("as in the run", []),
    ("value weight 1/4", ["--c-scale", "0.25"]),
    ("value weight 1/10", ["--c-scale", "0.1"]),
    ("noise 1/2", ["--gumbel", "0.5"]),
    ("no noise", ["--gumbel", "0"]),
    ("noise 1/2, value weight 1/4", ["--gumbel", "0.5", "--c-scale", "0.25"]),
    ("material in the leaf value 1/4", ["--material-blend", "0.25"]),
    ("8 candidates", ["--m", "8"]),
    ("4 candidates", ["--m", "4"]),
    ("noise 1/2, value weight 1/2", ["--gumbel", "0.5", "--c-scale", "0.5"]),
    ("noise 1/2, value weight 1/10", ["--gumbel", "0.5", "--c-scale", "0.1"]),
    ("noise 1/4, value weight 1/4", ["--gumbel", "0.25", "--c-scale", "0.25"]),
    ("no noise, value weight 1/4", ["--gumbel", "0", "--c-scale", "0.25"]),
    ("noise 1/4, value weight 1/2", ["--gumbel", "0.25", "--c-scale", "0.5"]),
    ("noise 1/4", ["--gumbel", "0.25"]),
    ("no noise, value weight 1/2", ["--gumbel", "0", "--c-scale", "0.5"]),
    # the leaf-value aid with the corrected sum (needs a build with --material-flat)
    ("noise 1/4, material in the leaf value 1/4, every royal at its ordinary value", ["--gumbel", "0.25", "--material-blend", "0.25", "--material-flat", "1"]),
    ("noise 1/4, material in the leaf value 1/8, every royal at its ordinary value", ["--gumbel", "0.25", "--material-blend", "0.125", "--material-flat", "1"]),
]


def wl(x):
    return float(x[0]) - float(x[2])


def prior_of(logits):
    fin = np.isfinite(logits)
    prior = np.where(fin, np.exp(logits - logits[fin].max()), 0)
    return prior / prior.sum()


# ---------------------------------------------------------------- positions with a free royal

def free_part(args):
    path, with_samples, first_only, noise = args
    table = NoiseTable(noise) if noise else None
    enc = lib.Encoder()
    out = []
    for game in records.read_games(path):
        n = game.moves
        if n == 0:
            continue
        s = enc.scan(game.raw, n, True, 0)
        a = s["audit"]
        idx = np.nonzero(a & lib.AUDIT_ROYAL_FREE)[0]
        if first_only:
            idx = idx[idx == 0]
        if len(idx) == 0:
            continue
        samples, _, _ = enc.replay(game.raw, idx)
        e = enc.encode(samples)
        h = game.header
        sente_first = game.start_sfen.split()[1] == "b"
        for k, t in enumerate(idx):
            p = game.plies[t]
            if p["kind"] == records.KIND_ENGINE:
                continue
            b, c = e["move_begin"][k], e["move_begin"][k + 1]
            royal = np.nonzero(e["royals_captured"][b:c] > 0)[0]
            stm = int(samples["stm"][k])
            agent = h["agent"][int(h["sente_agent"]) if (t % 2 == 0) == sente_first else 1 - int(h["sente_agent"])]
            r = {"file": path, "job": int(h["job"]), "start_kind": int(h["start_kind"]), "ply": int(t),
                 "took": bool(a[t] & lib.AUDIT_TOOK_FREE), "by_rule": bool(s["by_rule"][t]),
                 "full": bool(p["flags"] & records.PLY_FULL), "legal": int(p["legal"]),
                 "royals_mover": int(s["royals"][t][stm]), "royals_opp": int(s["royals"][t][1 - stm]),
                 "raw": wl(p["raw"]), "played": wl(p["played"]), "mix": wl(p["mix"]),
                 "still_free_two_plies_later": bool(t + 2 < n and a[t + 2] & lib.AUDIT_ROYAL_FREE),
                 "value_after": -wl(game.plies[t + 1]["raw"]) if t + 1 < len(game.plies) else None}
            if with_samples:
                r["sample"] = samples[k:k + 1].tobytes().hex()
            d = game.detail(t)
            if d is not None and len(royal) and not r["by_rule"]:
                logits, vis, _ = d
                prior = prior_of(logits)
                rank = (-prior).argsort().argsort()
                is_royal = set(int(i) for i in royal)
                pi, _ = records.improved_policy(logits, p["raw"], vis, float(agent["c_visit"]), float(agent["c_scale"]))
                r["prior_of_capture"] = float(prior[royal].sum())
                r["target_on_capture"] = float(pi[royal].sum())
                r["rank_of_capture"] = int(rank[royal].min())
                # (visits, value, prior, captures a royal, rank by prior) of every move the search looked at
                r["candidates"] = [(int(v["visits"]), wl(v["q"]), float(prior[int(v["move"])]), int(v["move"]) in is_royal,
                                    int(rank[int(v["move"])])) for v in vis if not v["proven_loss"]]
                r["rank_of_played"] = int(rank[int(p["sorted"])])
                if table:
                    r["target_by_rule"] = {name: float(rule_target(logits, p["raw"], vis, rule, table, float(agent["c_visit"]))[royal].sum())
                                           for name, rule in RULES}
            out.append(r)
    return out


def free_positions(patterns, with_samples=False, processes=32, first_only=False, noise=None):
    files = sorted(f for p in patterns for f in glob.glob(p))
    if not files:
        raise SystemExit("no record files")
    with Pool(min(processes, len(files))) as pool:
        return sum(pool.map(free_part, [(f, with_samples, first_only, noise) for f in files]), [])


def against_the_capture(rows):
    """Over searches with the detail: the values of the other moves looked at, less the capture's.
    Returns None or a dict of means over the positions."""
    out = []
    for r in rows:
        if "candidates" not in r:
            continue
        cap = [c[1] for c in r["candidates"] if c[3] and c[0] > 0]
        others = np.array([c[1] for c in r["candidates"] if not c[3] and c[0] > 0])
        if not cap or not len(others):
            continue
        cq = max(cap)
        out.append((np.median(others) - cq, (others > cq).mean(), others.max() - cq, others.std(),
                    np.mean([c[4] >= 16 for c in r["candidates"] if not c[3]])))
    if not out:
        return None
    m = np.array(out).mean(0)
    return {"positions": len(out), "median": float(m[0]), "share_above": float(m[1]), "best": float(m[2]), "spread": float(m[3]),
            "outside_first_16": float(m[4])}


def free_numbers(rows):
    """The lines of a set of positions with a free royal that the search decided."""
    s = [r for r in rows if not r["by_rule"]]
    pc = lambda g: (len(g), sum(r["took"] for r in g))
    d = [r for r in s if "candidates" in r]
    is_open = lambda r: abs(r["raw"]) <= 0.9
    out = {"searched": pc(s), "full": pc([r for r in s if r["full"]]), "fast": pc([r for r in s if not r["full"]]),
           "open": pc([r for r in s if is_open(r)]), "decided": pc([r for r in s if not is_open(r)]),
           "detail": len(d)}
    if d:
        out.update(prior_of_capture=float(np.mean([r["prior_of_capture"] for r in d])),
                   target_on_capture=float(np.mean([r["target_on_capture"] for r in d])),
                   capture_first_of_prior=sum(r["rank_of_capture"] == 0 for r in d),
                   capture_looked_at=sum(any(c[3] for c in r["candidates"]) for r in d))
        o = [r for r in d if is_open(r)]
        if o:
            out.update(open_detail=len(o), open_prior_of_capture=float(np.mean([r["prior_of_capture"] for r in o])),
                       open_target_on_capture=float(np.mean([r["target_on_capture"] for r in o])))
        out["others_all"] = against_the_capture(d)
        out["others_open"] = against_the_capture(o)
        out["others_decided"] = against_the_capture([r for r in d if not is_open(r)])
    return out


def free_summary(rows, out=sys.stdout):
    w = lambda text: out.write(text + "\n")
    pc = lambda c: "%d, taken %d (%.1f %%)" % (c[0], c[1], 100.0 * c[1] / max(1, c[0]))
    rule = [r for r in rows if r["by_rule"]]
    s = [r for r in rows if not r["by_rule"]]
    f = free_numbers(rows)
    w("positions with a free royal: " + pc((len(rows), sum(r["took"] for r in rows))))
    w("  the root decides by rule (a win in 1 or 3): " + pc((len(rule), sum(r["took"] for r in rule))))
    w("  the search decides: " + pc(f["searched"]))
    w("    full searches: " + pc(f["full"]))
    w("    fast searches: " + pc(f["fast"]))
    w("    the network's value of the root within +-0.9: " + pc(f["open"]))
    w("    the network's value of the root beyond +-0.9: " + pc(f["decided"]))
    w("    royals of the mover and of the opponent: %s" % ", ".join(
        "%d against %d: %d of %d taken" % (k[0], k[1], sum(r["took"] for r in s if (r["royals_mover"], r["royals_opp"]) == k), v)
        for k, v in sorted(collections.Counter((r["royals_mover"], r["royals_opp"]) for r in s).items())))
    miss = [r for r in s if not r["took"]]
    if miss:
        w("    not taken: %d; the royal is still free two plies later in %d" % (len(miss), sum(r["still_free_two_plies_later"] for r in miss)))
        va = [r["value_after"] - r["raw"] for r in miss if r["value_after"] is not None]
        if va:
            w("    not taken: the network's value of the position after the move, less its value of the root: mean %+.3f" % np.mean(va))
    if f["detail"]:
        w("searches with the detail kept: %d" % f["detail"])
        w("  the capture is the first move of the prior in %d, among the moves looked at in %d" % (f["capture_first_of_prior"], f["capture_looked_at"]))
        w("  prior on the capture %.3f, policy target on it %.3f" % (f["prior_of_capture"], f["target_on_capture"]))
        if "open_detail" in f:
            w("  root value within +-0.9 (%d): prior on the capture %.3f, policy target on it %.3f" % (
                f["open_detail"], f["open_prior_of_capture"], f["open_target_on_capture"]))
        for name, key in (("all", "others_all"), ("root value within +-0.9", "others_open"), ("root value beyond +-0.9", "others_decided")):
            m = f[key]
            if m:
                w("  %s (%d): value of the other moves less the capture's: median %+.3f, best %+.3f; %.0f %% of them above the capture; "
                  "spread among them %.3f; %.0f %% of them outside the prior's first 16" % (
                      name, m["positions"], m["median"], m["best"], 100 * m["share_above"], m["spread"], 100 * m["outside_first_16"]))


def free_main(a):
    rows = free_positions(a.records, with_samples=bool(a.out))
    free_summary(rows)
    if a.out:
        with open(a.out, "w") as f:
            json.dump(rows, f)


# ---------------------------------------------------------------- the noise of the values

def full_searches(path):
    """(file, offset, ply) of the plies of a record file that were searched in full."""
    out = []
    for game in records.read_games(path):
        pl = game.plies[:game.moves]
        for t in np.nonzero((pl["flags"] & records.PLY_FULL != 0) & (pl["kind"] == records.KIND_SEARCHED))[0]:
            out.append((path, game.offset, int(t)))
    return out


def noise_table(path, visits, out=sys.stdout):
    """The trace file of `tk-az play --even-visits`: how far the value of a move after few visits is from
    its value after `visits`."""
    rows = list(csv.DictReader(open(path)))
    steps = [k for k in (1, 2, 4, 8, 15, 16, 32, 64, 128, 256) if k < visits]
    last = "q%d" % visits
    data = np.array([[float(r["q%d" % k]) for k in steps] + [float(r[last]), float(r["raw"]), float(r["rank"]), float(r["job"])] for r in rows])
    data = data[np.isfinite(data).all(1)]
    q, ref, raw, rank, job = data[:, :len(steps)], data[:, len(steps)], data[:, -3], data[:, -2], data[:, -1]
    err = q - ref[:, None]
    w = lambda text: out.write(text + "\n")
    result = {"positions": int(len(np.unique(job))), "moves": int(len(data)), "visits": visits, "classes": {}}
    w("%d positions, %d sampled moves; the reference is the value after %d visits. Values from -1 (loss) to 1 (win)." % (
        result["positions"], result["moves"], visits))
    w("| Sampled moves | Moves | " + " | ".join("After %d" % k for k in steps) + " | Spread of the reference among the moves of a position |")
    w("| --- | --- | " + " | ".join("---" for _ in steps) + " | --- |")
    is_open = np.abs(raw) <= 0.9
    for name, mask in (("All", np.ones(len(data), bool)), ("Root value within ±0.9", is_open), ("Root value beyond ±0.9", ~is_open),
                       ("Within ±0.9, move inside the prior's first 16", is_open & (rank < 16)),
                       ("Within ±0.9, move outside the prior's first 16", is_open & (rank >= 16))):
        if mask.sum() < 2:
            continue
        sd = np.sqrt((err[mask] ** 2).mean(0))
        spread = [ref[mask & (job == j)].std() for j in np.unique(job[mask]) if (mask & (job == j)).sum() > 1]
        result["classes"][name] = {"moves": int(mask.sum()), "sd": dict(zip(map(str, steps), map(float, sd))),
                                   "mean": dict(zip(map(str, steps), map(float, err[mask].mean(0)))),
                                   "spread_of_reference": float(np.mean(spread)) if spread else None}
        w("| %s | %d | %s | %s |" % (name, mask.sum(), " | ".join("%.3f" % x for x in sd), "%.3f" % np.mean(spread) if spread else ""))
    return result


def noise_main(a):
    from tkaz import selfplay as sp
    import loop
    cfg = loop.config(a.run)
    out = a.out or os.path.join(a.run, "probe", "noise")
    os.makedirs(out, exist_ok=True)
    trace = os.path.join(out, "trace.csv")
    free = [r for r in json.load(open(a.free)) if not r.get("by_rule", r.get("won_at_once"))] if a.free else None
    if not os.path.exists(os.path.join(out, "done")):
        enc = lib.Encoder()
        jobs = os.path.join(out, "jobs.txt")
        if free:
            # the positions of `free --out` that the search decided, each once
            with open(jobs, "w") as f:
                for job, r in enumerate(free):
                    f.write(enc.job_line(np.frombuffer(bytes.fromhex(r["sample"]), lib.SAMPLE), job, 0, r["start_kind"], 0, 1).rstrip("\n") + "\n")
        else:
            files = sorted(glob.glob(a.records or os.path.join(a.run, "iter", "0001", "games", "g-*.tkg")))
            with Pool(min(32, len(files))) as pool:
                every = sum(pool.map(full_searches, files), [])
            rng = np.random.default_rng(cfg["seed"])
            chosen = sorted(every[i] for i in rng.choice(len(every), min(a.positions, len(every)), replace=False))
            with open(jobs, "w") as f:
                for job, (path, offset, ply) in enumerate(chosen):
                    game = records.read_game_at(path, offset)
                    sample = enc.replay(game.raw, [ply])[0]
                    f.write(enc.job_line(sample, job, 0, int(game.header["start_kind"]), 0, 1).rstrip("\n") + "\n")
        net = a.net or os.path.join(a.run, "stage_a", "main", "net.pt")
        with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
            # as the full search of self-play samples its moves; every one of them gets `visits` visits
            sp.play(os.path.join(out, "play.log"), jobs=jobs, server=server.address, threads=a.threads, slots=a.slots, seed=cfg["seed"] + 9,
                    extra=["--m", str(cfg["m"]), "--full-prob", "1", "--no-final-search", "--even-visits", str(a.visits), "--trace-q", trace,
                           "--gumbel", str(a.gumbel)])
        open(os.path.join(out, "done"), "w").write("\n")
    result = noise_table(trace, a.visits)
    if free:
        print()
        result["capture"] = capture_trace(trace, free, a.visits, open_jobs=open_jobs_of(a.open_from) if a.open_from else None)
    with open(os.path.join(out, "result.json"), "w") as f:
        json.dump(result, f, indent=1)


def open_jobs_of(path):
    """The positions of a trace that its network holds open (value within 0.9), by job."""
    return {int(r["job"]) for r in csv.DictReader(open(path)) if int(r["ply"]) == 0 and abs(float(r["raw"])) <= 0.9}


def capture_trace(path, positions, visits, out=sys.stdout, open_jobs=None):
    """The trace of positions with a free royal: the value of the capture against the values of the
    other sampled moves, after few visits and after all of them. Says whether the search passes over
    the capture because its values are noisy, or because they stay higher for other moves.
    open_jobs: the positions to count as open, so that two networks are compared on the same ones;
    None: those the traced network itself holds open."""
    enc = lib.Encoder()
    by_job = collections.defaultdict(list)
    for r in csv.DictReader(open(path)):
        if int(r["ply"]) == 0:
            by_job[int(r["job"])].append(r)
    steps = [k for k in (1, 15, 64) if k < visits] + [visits]
    acc = {name: collections.defaultdict(list) for name in ("game open", "game decided")}
    w = lambda text: out.write(text + "\n")
    for job, rows in by_job.items():
        sample = np.frombuffer(bytes.fromhex(positions[job]["sample"]), lib.SAMPLE)
        royal = set(np.nonzero(enc.encode(sample)["royals_captured"] > 0)[0].tolist())
        is_capture = np.array([int(r["move"]) in royal for r in rows])
        q = {k: np.array([float(r["q%d" % k]) for r in rows]) for k in steps}
        if not is_capture.any() or is_capture.all() or not all(np.isfinite(v).all() for v in q.values()):
            continue
        a = acc["game open" if (job in open_jobs if open_jobs is not None else abs(float(rows[0]["raw"])) <= 0.9) else "game decided"]
        a["prior"].append(float(max(float(r["prior"]) for r, c in zip(rows, is_capture) if c)))
        for k in steps:
            capture, others = q[k][is_capture].max(), q[k][~is_capture]
            a["median%d" % k].append(float(np.median(others) - capture))
            a["best%d" % k].append(float(others.max() - capture))
            a["above%d" % k].append(float((others > capture).mean()))
            a["first%d" % k].append(float(capture >= others.max()))
    result = {}
    w("| Positions with a free royal that the search decides | Positions | Prior on the capture | " + " | ".join(
        "After %d visits: the other moves' median value less the capture's, their best less the capture's, share of them above it, the capture has the best value" % k
        for k in steps) + " |")
    w("| --- | --- | --- | " + " | ".join("---" for _ in steps) + " |")
    for name, a in acc.items():
        if not a["prior"]:
            continue
        result[name] = {key: float(np.mean(v)) for key, v in a.items()}
        result[name]["positions"] = len(a["prior"])
        w("| %s | %d | %.0f %% | " % (name, len(a["prior"]), 100 * np.mean(a["prior"])) + " | ".join(
            "%+.3f, %+.3f, %.0f %%, %.0f %%" % (np.mean(a["median%d" % k]), np.mean(a["best%d" % k]), 100 * np.mean(a["above%d" % k]), 100 * np.mean(a["first%d" % k]))
            for k in steps) + " |")
    return result


# ---------------------------------------------------------------- settings of the search

# Classes of a position by its largest prior, for the question of what the noise still explores.
SHARP_EDGES = [0.0, 0.05, 0.15, 0.4, 0.9]


def sharp_part(path):
    """Of the searches with detail of a record file: how often the move played is the prior's first and
    outside its first 16; where a move has a prior above 0.9, how often it is not played; how many of
    the moves looked at, and how much of the policy target, lie outside the prior's first 16; and how
    far the policy target is from the prior (half the sum of the absolute differences). The first two
    also by the largest prior of the position (SHARP_EDGES), with the number of moves that count
    (1 / the sum of the squared priors)."""
    c = collections.Counter()
    for game in records.read_games(path):
        agent = game.header["agent"][0]
        for t in np.nonzero(game.plies["flags"] & records.PLY_DETAIL)[0]:
            p = game.plies[t]
            if p["kind"] != records.KIND_SEARCHED or p["flags"] & records.PLY_NO_MOVE:
                continue
            logits, vis, _ = game.detail(int(t))
            played = int(p["sorted"])
            rank = int((logits > logits[played]).sum())
            c["searches"] += 1
            c["first"] += rank == 0
            c["outside"] += rank >= 16
            prior = prior_of(logits)
            b = int(np.searchsorted(SHARP_EDGES, float(prior.max()), side="right")) - 1
            c["class%d" % b] += 1
            c["class%d_first" % b] += rank == 0
            c["class%d_outside" % b] += rank >= 16
            c["class%d_moves" % b] += 1.0 / float((prior ** 2).sum())
            try:
                pi, _ = records.improved_policy(logits, p["raw"], vis, float(agent["c_visit"]), float(agent["c_scale"]))
            except ValueError:          # every move with a prior is a proven loss: there is no policy target
                pi = prior
            first16 = np.argsort(-prior, kind="stable")[:16]
            looked = vis["move"][vis["proven_loss"] == 0].astype(np.int64)
            c["looked_at"] += len(looked)
            c["looked_at_outside"] += int((~np.isin(looked, first16)).sum())
            c["target_outside"] += 1.0 - float(pi[first16].sum())
            c["target_moved"] += 0.5 * float(np.abs(pi - prior).sum())
            if prior.max() > 0.9:
                c["sharp"] += 1
                c["sharp_not_played"] += played != int(prior.argmax())
    return c


def analyse(d, processes=32):
    """What the records of a setting say: its folder has free-*.tkg (starts with a free royal) and, unless
    only those were played, g-*.tkg (the sample of jobs)."""
    r = {"free": free_numbers(free_positions([os.path.join(d, "free-*.tkg")], processes=processes, first_only=True))}
    files = sorted(glob.glob(os.path.join(d, "g-*.tkg")))
    if files:
        dg = E.digest(files, os.path.join(d, "digest"), every=0, capture_every=4, processes=processes)
        with Pool(min(processes, len(files))) as pool:
            c = sum(pool.map(sharp_part, files), collections.Counter())
        ep = dg["episodes"]
        e_starts = ep["start_kind"] == START_E
        r.update(audit=E.audit_summary(dg["audit"], dg["regret"]), ranks=dict(c),
                 real_result=float((ep["end"] != records.END_TRUNCATED).mean()), since_median=E.median_since(dg["since"]),
                 e_episodes=int(e_starts.sum()), e_real_result=float(E.has_real_result(ep["end"][e_starts]).mean()) if e_starts.any() else None)
    if os.path.exists(os.path.join(d, "play.json")):
        r["play"] = json.load(open(os.path.join(d, "play.json")))
    return r


def settings_table(result, out=sys.stdout):
    w = lambda text: out.write(text + "\n")
    pc = lambda c: "%.1f %% of %d" % (100.0 * c[1] / max(1, c[0]), c[0])
    w("| Setting | Free royal taken where the search decides: full search | fast search | game open | Prior on the capture, "
      "policy target on it (game open) | Left a royal when it could keep all, per 100,000 plies | Winning capture taken | "
      "Mean regret, Pawns | A move with a prior above 0.9 is not played | Move played is the prior's first | outside its first 16 | "
      "Moves looked at outside the prior's first 16 | Policy target outside it | Policy target moved from the prior | "
      "Episodes with a real result | Plies a second |")
    w("| " + " | ".join(["---"] * 16) + " |")
    for name, _ in SETTINGS:
        if name not in result:
            continue
        r = result[name]
        f = r["free"]
        cells = [name, pc(f["full"]), pc(f["fast"]), pc(f["open"]),
                 "%.0f %%, %.0f %%" % (100 * f["open_prior_of_capture"], 100 * f["open_target_on_capture"]) if "open_detail" in f else ""]
        if "audit" in r:
            au, rk = r["audit"], r["ranks"]
            cells += ["%.1f" % (1e5 * au["left_royal_avoidable"]), "%.1f %% of %d" % (100 * au["winning_capture_taken"], au["winning_capture_positions"]),
                      "%.2f" % au["mean_regret"], "%.1f %% of %d" % (100.0 * rk.get("sharp_not_played", 0) / max(1, rk.get("sharp", 0)), rk.get("sharp", 0)),
                      "%.1f %%" % (100.0 * rk["first"] / rk["searches"]), "%.1f %%" % (100.0 * rk["outside"] / rk["searches"]),
                      "%.1f %%" % (100.0 * rk["looked_at_outside"] / max(1, rk["looked_at"])), "%.1f %%" % (100.0 * rk["target_outside"] / rk["searches"]),
                      "%.1f %%" % (100.0 * rk["target_moved"] / rk["searches"]), "%.1f %%" % (100 * r["real_result"]), "%.0f" % r.get("play", {}).get("plies_per_second", float("nan"))]
        else:
            cells += [""] * 11
        w("| " + " | ".join(cells) + " |")


def sharpness_table(result, out=sys.stdout):
    """The full searches of the sample by the largest prior of the position: what each setting still explores."""
    w = lambda text: out.write(text + "\n")
    names = [name for name, _ in SETTINGS if name in result and "ranks" in result[name]]
    edges = SHARP_EDGES + [1.0]
    w("| Setting | Endgame episodes with a real result | " + " | ".join(
        "Largest prior %s to %s: share of the searches, moves that count; move played is the prior's first, outside its first 16"
        % (edges[b], edges[b + 1]) for b in range(len(SHARP_EDGES))) + " |")
    w("| " + " | ".join(["---"] * (2 + len(SHARP_EDGES))) + " |")
    for name in names:
        rk = result[name]["ranks"]
        cells = [name, "%.1f %% of %d" % (100 * result[name]["e_real_result"], result[name]["e_episodes"]) if result[name].get("e_real_result") is not None else ""]
        for b in range(len(SHARP_EDGES)):
            n = rk.get("class%d" % b, 0)
            # (a count of zero is not in the sum of the files' counters)
            cells.append("%.1f %%, %.1f; %.1f %%, %.1f %%" % (100.0 * n / rk["searches"], rk["class%d_moves" % b] / n, 100.0 * rk.get("class%d_first" % b, 0) / n,
                                                           100.0 * rk.get("class%d_outside" % b, 0) / n) if n else "")
        w("| " + " | ".join(cells) + " |")


def settings_main(a):
    from tkaz import selfplay as sp
    import loop
    cfg = loop.config(a.run)
    out = a.out or os.path.join(a.run, "probe")
    os.makedirs(out, exist_ok=True)
    net = a.net or os.path.join(a.run, "stage_a", "main", "net.pt")
    enc = lib.Encoder()
    only = [int(x) for x in a.only.split(",")] if a.only else list(range(len(SETTINGS)))
    # (a) the positions with a free royal that the search decided, each `repeat` times
    jobs_a = os.path.join(out, "jobs_free.txt")
    if not os.path.exists(jobs_a):
        positions = [r for r in json.load(open(a.positions)) if not r.get("by_rule", r.get("won_at_once"))]
        with open(jobs_a, "w") as f:
            job = 0
            for r in positions:
                sample = np.frombuffer(bytes.fromhex(r["sample"]), lib.SAMPLE)
                for _ in range(a.repeat):
                    f.write(enc.job_line(sample, job, 0, r["start_kind"], 0, 2).rstrip("\n") + "\n")
                    job += 1
    # (b) a sample of the jobs of an iteration, without the full games
    jobs_b = os.path.join(out, "jobs_sample.txt")
    if not os.path.exists(jobs_b) and not a.free_only:
        rng = np.random.default_rng(cfg["seed"])
        lines = [x for x in open(a.jobs) if x.split()[2] != "4"]
        with open(jobs_b, "w") as f:
            f.writelines(lines[i] for i in sorted(rng.choice(len(lines), min(a.sample, len(lines)), replace=False)))
    base = ["--full-prob", str(cfg["full_prob"]), "--m", str(cfg["m"]), "--n", str(cfg["n"]), "--fast-m", str(cfg["fast_m"]),
            "--fast-n", str(cfg["fast_n"]), "--bare-royals-end"]
    todo = [k for k in only if not os.path.exists(os.path.join(out, "s%d" % k, "done"))]
    if todo:
        with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
            for k in todo:
                name, extra = SETTINGS[k]
                d = os.path.join(out, "s%d" % k)
                os.makedirs(d, exist_ok=True)
                for f in glob.glob(os.path.join(d, "*.tkg")):
                    os.remove(f)
                sp.play(os.path.join(d, "play.log"), jobs=jobs_a, server=server.address, out=os.path.join(d, "free"), threads=cfg["threads"],
                        slots=cfg["slots"], seed=cfg["seed"] + 7, extra=base + ["--no-final-search"] + extra)
                if not a.free_only:
                    output = sp.play(os.path.join(d, "play.log"), jobs=jobs_b, server=server.address, out=os.path.join(d, "g"),
                                     threads=cfg["threads"], slots=cfg["slots"], seed=cfg["seed"] + 8, extra=base + extra)
                    with open(os.path.join(d, "play.json"), "w") as f:
                        json.dump(sp.totals_of(output), f)
                open(os.path.join(d, "done"), "w").write("\n")
                print("played:", name, flush=True)
    result = {}
    for k in only:
        d = os.path.join(out, "s%d" % k)
        if os.path.exists(os.path.join(d, "done")):
            result[SETTINGS[k][0]] = dict(analyse(d, cfg["processes"]), options=SETTINGS[k][1])
    with open(os.path.join(out, "analysis.json"), "w") as f:
        json.dump(result, f, indent=1)
    settings_table(result)
    if any("ranks" in r for r in result.values()):
        print()
        sharpness_table(result)


# ---------------------------------------------------------------- the self-play search in a match

def lost_royals_part(path):
    """Of the games of a record file: how often side a (agent 0) lost a royal, by its move before the
    capture: a move that left the royal when another would have kept all, or any other move."""
    enc = lib.Encoder()
    avoidable = other = 0
    for game in records.read_games(path):
        n = game.moves
        if n < 2:
            continue
        s = enc.scan(game.raw, n, True, 0)
        sente_first = game.start_sfen.split()[1] == "b"
        a_is_sente = int(game.header["sente_agent"]) == 0
        by_a = (((np.arange(n) % 2 == 0) == sente_first) == a_is_sente)
        for t in np.nonzero((s["royals_taken"] > 0) & ~by_a)[0]:
            if t == 0:
                continue
            au = int(s["audit"][t - 1])
            if au & lib.AUDIT_LEFT_ROYAL and au & lib.AUDIT_COULD_KEEP:
                avoidable += 1
            else:
                other += 1
    return avoidable, other


def lost_royals(files, processes=32):
    with Pool(min(processes, len(files))) as pool:
        parts = pool.map(lost_royals_part, files)
    return [int(sum(x[0] for x in parts)), int(sum(x[1] for x in parts))]


def match_main(a):
    from tkaz import selfplay as sp
    import loop
    cfg = loop.config(a.run)
    out = a.out or os.path.join(a.run, "probe", "match")
    os.makedirs(out, exist_ok=True)
    net = a.net or os.path.join(a.run, "stage_a", "main", "net.pt")
    openings = sp.make_openings(os.path.join(a.run, "openings.txt"), seed=cfg["seed"])
    jobs = os.path.join(out, "openings.txt")
    lines = [x for x in open(openings) if not x.startswith("#")]
    with open(jobs, "w") as f:
        f.writelines(lines[:a.games])
    # the search of self-play: its noise, its fast and full searches; not its stop at bare royals: a match is by the rules alone
    base = ["--full-prob", "1" if a.full else str(cfg["full_prob"]), "--m", str(cfg["m"]), "--n", str(cfg["n"]), "--fast-m", str(cfg["fast_m"]),
            "--fast-n", str(cfg["fast_n"]), "--limit", str(cfg["match_limit"]), "--b-match"]
    b = {"search": "net:0", "policy": "policy:0", "baseline": "baseline"}[a.opponent]
    chosen = [int(x) for x in a.settings.split(",")]
    result_path = os.path.join(out, "result.json")
    result = json.load(open(result_path)) if os.path.exists(result_path) else {}
    todo = [k for k in chosen if SETTINGS[k][0] not in result]
    if todo:
        with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
            procs = {}
            for k in todo:
                name = "s%d" % k
                for f in glob.glob(os.path.join(out, name + "-*.tkg")):
                    os.remove(f)
                procs[k] = sp.start_play(os.path.join(out, name + ".log"), jobs=jobs, a="net:0", b=b, server=server.address,
                                         out=os.path.join(out, name), csv_path=os.path.join(out, name + ".csv"), threads=a.threads,
                                         slots=a.slots, seed=cfg["seed"] + 11, extra=base + SETTINGS[k][1])
            for k, p in procs.items():
                if p.wait() != 0:
                    raise RuntimeError("the match of setting %d failed (see %s)" % (k, os.path.join(out, "s%d.log" % k)))
                files = sorted(glob.glob(os.path.join(out, "s%d-*.tkg" % k)))
                dg = E.digest(files, os.path.join(out, "digest_s%d" % k), every=0, capture_every=4, processes=cfg["processes"])
                result[SETTINGS[k][0]] = dict(sp.finish_match(out, "s%d" % k), audit=E.audit_summary(dg["audit"], dg["regret"], agent=0),
                                              options=SETTINGS[k][1])
                with open(result_path, "w") as f:
                    json.dump(result, f, indent=1)
    for k, (name, _) in enumerate(SETTINGS):
        if name in result and "lost_royals" not in result[name]:
            result[name]["lost_royals"] = lost_royals(sorted(glob.glob(os.path.join(out, "s%d-*.tkg" % k))), cfg["processes"])
            with open(result_path, "w") as f:
                json.dump(result, f, indent=1)
    print("| Setting of side a | Won, no winner, lost against %s | Score | Free royal taken where the search decides | "
          % {"search": "the search of a match", "policy": "the policy alone", "baseline": "the baseline player"}[a.opponent] +
          "Left a royal when it could keep all, per 100,000 plies | Winning capture taken | Mean regret, Pawns | "
          "Royals lost by side a: by a move that could have kept all, otherwise | Mean plies |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    # (the audits are of side a)
    for name, _ in SETTINGS:
        if name in result:
            r, au = result[name], result[name]["audit"]
            print("| %s | %d, %d, %d | %.1f %% ± %.1f | %s of %d | %.1f | %.1f %% | %.2f | %d, %d | %.0f |" % (
                name, r["wins"], r["none"], r["losses"], 100 * r["score"], 100 * r["standard_error"],
                "%.1f %%" % (100 * au["free_royal_search_taken"]) if au["free_royal_search_taken"] is not None else "none",
                au["free_royal_search_positions"], 1e5 * au["left_royal_avoidable"], 100 * au["winning_capture_taken"], au["mean_regret"],
                r["lost_royals"][0], r["lost_royals"][1], r["mean_plies"]))


# ---------------------------------------------------------------- the policy target under another weight
#
# The value weight does two things: it chooses the move in the search, and it builds the policy target.
# The target is built again from what a record keeps, so it can have a weight of its own.

# (name, rule): one weight for all visited moves, or a weight by the visits of the move from the noise
# table, signal^2 / (signal^2 + noise^2 after that many visits), with or without the mean of the noise
# (a value after few visits is too good) taken off the value first.
RULES = [("weight 1", 1.0), ("weight 1/2", 0.5), ("weight 1/4", 0.25), ("weight 1/10", 0.1), ("by the visits of the move", "visits"),
         ("by the visits, mean removed", "visits-mean"), ("the prior", 0.0)]


class NoiseTable:
    """The result of `noise` for the open positions: the noise of a value after n visits and its mean."""

    def __init__(self, result, name="Root value within ±0.9"):
        c = result["classes"][name]
        self.visits = sorted(int(k) for k in c["sd"])
        self.sd = [c["sd"][str(k)] for k in self.visits]
        self.mean = [c["mean"][str(k)] for k in self.visits]
        self.signal = c["spread_of_reference"]

    def noise(self, visits):
        return np.interp(np.log2(np.maximum(visits, 1)), np.log2(self.visits), self.sd)

    def bias(self, visits):
        return np.interp(np.log2(np.maximum(visits, 1)), np.log2(self.visits), self.mean)

    def weight(self, visits):
        return self.signal ** 2 / (self.signal ** 2 + self.noise(visits) ** 2)


def rule_offsets(q, visits, mix, scale, rule, table):
    """What a rule adds to the logit of a visited move, the unvisited moves getting nothing: q and mix are
    win less loss, scale is c_visit + the most visits of a move."""
    if rule == "visits":
        return scale * table.weight(visits) * (q - mix) / 2
    if rule == "visits-mean":
        return scale * table.weight(visits) * (q - table.bias(visits) - mix) / 2
    return scale * float(rule) * (q - mix) / 2


def rule_target(logits, raw, visited, rule, table, c_visit=50.0):
    """records.improved_policy under a rule. With one weight for all moves it is that function."""
    pi, mix = records.improved_policy(logits, raw, visited, c_visit, 1.0)
    seen = visited[(visited["visits"] > 0) & (visited["proven_loss"] == 0)]
    x = np.asarray(logits, np.float64).copy()
    if len(seen):
        move, visits, q = seen["move"].astype(np.int64), seen["visits"].astype(np.float64), seen["q"].astype(np.float64)
        scale = c_visit + visited["visits"].max()
        x[move] += rule_offsets(q[:, 0] - q[:, 2], visits, float(mix[0] - mix[2]), scale, rule, table)
    x[visited["move"][visited["proven_loss"] != 0].astype(np.int64)] = -np.inf
    out = np.where(np.isfinite(x), np.exp(x - x[np.isfinite(x)].max()), 0.0)
    return out / out.sum()


def trace_positions(path, reference=512):
    """The positions of a trace file with all their sampled moves traced to the reference."""
    by_job = collections.defaultdict(list)
    for r in csv.DictReader(open(path)):
        by_job[int(r["job"])].append(r)
    out = []
    for job, rows in sorted(by_job.items()):
        d = {k: np.array([float(r[k]) for r in rows]) for k in ("prior", "gumbel", "q1", "q2", "q4", "q8", "q15", "q%d" % reference)}
        if all(np.isfinite(v).all() for v in d.values()) and (d["prior"] > 0).all():
            out.append(dict(d, raw=float(rows[0]["raw"]), ref=d["q%d" % reference]))
    return out


def halve(pos, m=16, c_visit=50.0, c_scale=1.0, second="q4", third="q8"):
    """The sequential halving of the search on the traced values of a position's 16 sampled moves: 16
    moves visited once, 8 three times, 4 seven times, 2 fifteen times. The trace has no value after 3 and
    7 visits: `second` and `third` name the columns taken for them. Returns the visits of every move and
    its value after them."""
    n = len(pos["prior"])
    alive = np.arange(n)
    visits, q = np.ones(n), pos["q1"].copy()
    for total, column in ((3, second), (7, third), (15, "q15")):
        if len(alive) <= 2:
            break
        score = pos["gumbel"][alive] + np.log(pos["prior"][alive]) + (c_visit + visits[alive].max()) * c_scale * (q[alive] + 1) / 2
        alive = alive[np.argsort(-score, kind="stable")[:max(2, len(alive) // 2)]]
        visits[alive], q[alive] = total, pos[column][alive]
    return visits, q


def binned_target(pos, q, visits, rule, table, c_visit=50.0):
    """The policy target over the sampled moves and, as one last entry, all the others together."""
    prior = pos["prior"]
    mix = (pos["raw"] + visits.sum() / prior.sum() * (prior * q).sum()) / (1 + visits.sum())
    x = np.append(np.log(prior) + rule_offsets(q, visits, mix, c_visit + visits.max(), rule, table), np.log(max(1e-12, 1.0 - prior.sum())))
    out = np.exp(x - x.max())
    return out / out.sum()


def trace_targets(positions, table, **halving):
    """Each rule's target, built from the values the search has, against the target of weight 1 built from
    the values after the reference visits: half the sum of the absolute differences, the cross-entropy lost
    (KL from the reference), and where the mass lies."""
    result = {}
    for name, rule in RULES + [("weight 1, values after the reference visits", "reference")]:
        c = collections.Counter()
        for pos in positions:
            visits, q = halve(pos, **halving)
            ref = binned_target(pos, pos["ref"], visits, 1.0, table)
            t = ref if rule == "reference" else binned_target(pos, q, visits, rule, table)
            c["positions"] += 1
            c["distance"] += 0.5 * float(np.abs(t - ref).sum())
            c["kl"] += float((ref * (np.log(np.maximum(ref, 1e-300)) - np.log(np.maximum(t, 1e-300)))).sum())
            c["once"] += float(t[:-1][visits == 1].sum())
            c["finalists"] += float(t[:-1][visits == visits.max()].sum())
            c["others"] += float(t[-1])
            c["best"] += float(t[int(np.argmax(ref[:-1]))])
        result[name] = {k: v / c["positions"] for k, v in c.items() if k != "positions"}
        result[name]["positions"] = c["positions"]
    return result


def trace_table(result, out=sys.stdout):
    w = lambda text: out.write(text + "\n")
    w("| Target built with | Distance from the reference | Cross-entropy lost | Mass on the moves visited once | on the two finalists | "
      "on the moves not looked at | on the reference's best move |")
    w("| --- | --- | --- | --- | --- | --- | --- |")
    for name, r in result.items():
        w("| %s | %.1f %% | %.3f | %.1f %% | %.1f %% | %.1f %% | %.1f %% |" % (
            name, 100 * r["distance"], r["kl"], 100 * r["once"], 100 * r["finalists"], 100 * r["others"], 100 * r["best"]))


def capture_table(sets, out=sys.stdout):
    """sets: (label, positions of free_positions with target_by_rule). Where the search decides: how
    often the free royal is taken (what T2 counts), and in the searches made in full the share of the
    target on its capture under every rule, next to the prior's (what training consumes)."""
    w = lambda text: out.write(text + "\n")
    names = [name for name, _ in RULES if name != "the prior"]
    w("| Searches | Free royals the search decided | Taken | Of them searched in full | Taken | Prior on the capture | " + " | ".join("Target, " + n for n in names) + " |")
    w("| --- | --- | --- | --- | --- | --- | " + " | ".join("---" for _ in names) + " |")
    result = {}
    for label, rows in sets:
        for part, sel in (("", lambda r: True), (", game open", lambda r: abs(r["raw"]) <= 0.9)):
            every = [r for r in rows if not r["by_rule"] and sel(r)]
            d = [r for r in every if "target_by_rule" in r]
            if not every:
                continue
            x = result[label + part] = dict({n: float(np.mean([r["target_by_rule"][n] for r in d])) if d else None for n in names}, positions=len(every),
                                            taken=int(sum(r["took"] for r in every)), full=len(d), full_taken=int(sum(r["took"] for r in d)),
                                            prior=float(np.mean([r["prior_of_capture"] for r in d])) if d else None,
                                            episodes=len(set((r["file"], r["job"]) for r in every)),
                                            episodes_with_a_miss=len(set((r["file"], r["job"]) for r in every if not r["took"])))
            w("| %s | %d | %d | %d | %d | %s | " % (label + part, x["positions"], x["taken"], x["full"], x["full_taken"], "%.0f %%" % (100 * x["prior"]) if d else "") +
              " | ".join("%.0f %%" % (100 * x[n]) if d else "" for n in names) + " |")
    return result


def target_main(a):
    out = os.path.join(a.run, "probe", "target")
    os.makedirs(out, exist_ok=True)
    noise = json.load(open(os.path.join(a.run, "probe", "noise", "result.json")))
    table = NoiseTable(noise)
    print("noise after 1, 3, 7, 15 visits: %s; spread among the moves %.3f; weights by the visits: %s" % (
        ", ".join("%.3f" % table.noise(k) for k in (1, 3, 7, 15)), table.signal, ", ".join("%.2f" % table.weight(k) for k in (1, 3, 7, 15))))
    result = {"weights": {str(k): float(table.weight(k)) for k in (1, 3, 7, 15)}}
    positions = trace_positions(os.path.join(a.run, "probe", "noise", "trace.csv"))
    positions = [p for p in positions if len(p["prior"]) == 16]
    for label, chosen in (("open positions", [p for p in positions if abs(p["raw"]) <= 0.9]), ("all positions", positions)):
        for how, halving in (("", {}), (", the values after 2 and 4 visits taken for 3 and 7", {"second": "q2", "third": "q4"})):
            print("\n%s: %d%s" % (label, len(chosen), how))
            result[label + how] = trace_targets(chosen, table, **halving)
            trace_table(result[label + how])
    sets = []
    for spec in a.records or []:
        label, pattern = spec.split("=", 1)
        sets.append((label, free_positions(pattern.split(","), processes=a.processes, first_only=label.endswith("starts"), noise=noise)))
    if sets:
        print()
        result["capture"] = capture_table(sets)
    with open(os.path.join(out, "result.json"), "w") as f:
        json.dump(result, f, indent=1)


# ---------------------------------------------------------------- what the baseline's games say about a royal under capture

THREAT_CLASSES = ["two royals against one, a royal under capture", "two royals against one, none under capture",
                  "one royal each, a royal just lost", "one royal each, otherwise",
                  "two royals each, a royal under capture", "two royals each, none under capture",
                  "one royal against two, a royal just lost"]


def threat_part(args):
    """Positions of the games of a record file by the royals of the side to move and of the other side,
    and by whether a royal of the side to move could be captured if the other side were to move (found
    with the move handed over; not asked: whether that capture is free). For each class the real
    results from the side to move: wins, games without a winner, losses. Of the positions with a royal
    under capture also: how often the side to move keeps all its royals with its move. With `keep`,
    positions of every class are returned as well (all, or two a game of the large classes), each with
    its result, for the network's value of them."""
    path, per_game, seed, keep = args
    enc = lib.Encoder()
    rng = np.random.default_rng(seed)
    c = collections.Counter()
    kept = []
    for game in records.read_games(path):
        n = game.moves
        if n < 2:
            continue
        s = enc.scan(game.raw, n, True, 0)
        first = 0 if game.start_sfen.split()[1] == "b" else 1
        stm = (np.arange(n) + first) % 2
        own, other = s["royals"][np.arange(n), stm], s["royals"][np.arange(n), 1 - stm]
        winner = int(game.header["winner"])
        result = np.where(winner < 0, 1, np.where(stm == winner, 0, 2))          # 0 win, 1 none, 2 loss of the side to move
        just_lost = np.zeros(n, bool)
        just_lost[1:] = s["royals_taken"][:-1] > 0

        def count(name, plies):
            for t in plies:
                c[(name, int(result[t]))] += 1
            if keep and len(plies):
                chosen = np.sort(np.asarray(plies))
                samples, _, _ = enc.replay(game.raw, chosen)
                kept.extend((name, int(result[t]), samples[k:k + 1].tobytes()) for k, t in enumerate(chosen))
        count(THREAT_CLASSES[2], np.nonzero((own == 1) & (other == 1) & just_lost)[0])
        quiet = np.nonzero((own == 1) & (other == 1) & ~just_lost)[0]
        count(THREAT_CLASSES[3], rng.choice(quiet, min(per_game, len(quiet)), replace=False))
        count(THREAT_CLASSES[6], np.nonzero((own == 1) & (other == 2) & just_lost)[0])
        for against, under, free in ((1, THREAT_CLASSES[0], THREAT_CLASSES[1]), (2, THREAT_CLASSES[4], THREAT_CLASSES[5])):
            plies = np.nonzero((own == 2) & (other == against))[0]
            if len(plies) > per_game:
                plies = np.sort(rng.choice(plies, per_game, replace=False))
            if len(plies) == 0:
                continue
            samples, _, _ = enc.replay(game.raw, plies)
            if not np.array_equal(samples["stm"], stm[plies]):
                raise RuntimeError("the side to move of a replayed position")
            handed = samples.copy()
            handed["stm"] = 1 - handed["stm"]
            e = enc.encode(handed)
            for k, t in enumerate(plies):
                threatened = bool((e["royals_captured"][e["move_begin"][k]:e["move_begin"][k + 1]] > 0).any())
                c[(under if threatened else free, int(result[t]))] += 1
                if keep and (threatened or k < 2):
                    kept.append((under if threatened else free, int(result[t]), samples[k:k + 1].tobytes()))
                left = bool(s["audit"][t] & lib.AUDIT_LEFT_ROYAL)
                if threatened:
                    c[(under, "kept all")] += not left
                if left and not s["audit"][t] & lib.AUDIT_COULD_KEEP:
                    c["no move keeps all"] += 1
                    c["no move keeps all, under capture"] += threatened
    return (c, kept) if keep else c


def values_of(net_path, samples, batch_size=256):
    """The network's value (win less loss, from the side to move) of positions. GPU 0."""
    import torch
    import torch.nn.functional as F
    from tkaz import gpu, model, server as server_mod, train
    device = gpu.require_one_gpu()
    ck = torch.load(net_path, map_location="cpu", weights_only=False)
    net = model.Net(model.Config(**ck["config"]), server_mod.tables_of(lib.Encoder())).to(device)
    net.load_state_dict(ck["state"])
    net.eval()
    enc = lib.Encoder(threads=16)
    out = []
    with torch.no_grad():
        for a in range(0, len(samples), batch_size):
            batch, _ = train.to_torch(enc.encode(samples[a:a + batch_size]), None, device)
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                value = F.softmax(net(batch)["value"].float(), 1).cpu().numpy()
            out.append(value[:, 0] - value[:, 2])
    return np.concatenate(out)


def threat_main(a):
    files = sorted(glob.glob(os.path.join(a.run, "baseline", "games", "c00-*.tkg")))[:a.files]
    with Pool(min(a.processes, len(files))) as pool:
        parts = pool.map(threat_part, [(f, a.per_game, k, bool(a.net)) for k, f in enumerate(files)])
    c = sum((p[0] if a.net else p for p in parts), collections.Counter())
    seen = {}
    if a.net:
        kept = [x for p in parts for x in p[1]]
        value = values_of(a.net, np.frombuffer(b"".join(x[2] for x in kept), lib.SAMPLE))
        for name in THREAT_CLASSES:
            sel = np.array([x[0] == name for x in kept])
            if sel.any():
                res = 1.0 - np.array([x[1] for x in kept])[sel]
                seen[name] = (int(sel.sum()), float(value[sel].mean()), float(res.mean()))
    print("%d files of the held-out baseline games. Check of the test: of %d positions in which no move keeps every royal, "
          "a royal is under capture in %d." % (len(files), c["no move keeps all"], c["no move keeps all, under capture"]))
    print("| Position, from the side to move | Positions | Won | No winner | Lost | Mean result (win 1, loss -1) | Keeps all royals with its move | "
          "Positions given to the network | Its mean value | Their mean result |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    result = {}
    for name in THREAT_CLASSES:
        w, d, l = c[(name, 0)], c[(name, 1)], c[(name, 2)]
        n = w + d + l
        if n == 0:
            continue
        result[name] = {"positions": n, "won": w, "none": d, "lost": l, "mean": (w - l) / n, "kept_all": c.get((name, "kept all")), "network": seen.get(name)}
        print("| %s | %d | %.1f %% | %.1f %% | %.1f %% | %+.3f | %s | %s |" % (name, n, 100 * w / n, 100 * d / n, 100 * l / n, (w - l) / n,
                                                                         "%.1f %%" % (100 * c[(name, "kept all")] / n) if (name, "kept all") in c else "",
                                                                         "%d | %+.3f | %+.3f" % seen[name] if name in seen else " | | "))
    out = os.path.join(a.run, "probe", "threat.json")
    with open(out, "w") as f:
        json.dump(result, f, indent=1)


# ---------------------------------------------------------------- the training of an iteration, changed

def spared_rows(files):
    """Of the plies searched in full (the rows of an iteration): those at which a royal is free and the
    search decides, and those right after such a royal was not taken."""
    enc = lib.Encoder()
    free = after = rows_ = 0
    for path in files:
        for game in records.read_games(path):
            n = game.moves
            if n == 0:
                continue
            s = enc.scan(game.raw, n, True, 0)
            pl = game.plies[:n]
            full = (pl["flags"] & records.PLY_FULL != 0) & (pl["kind"] != records.KIND_ENGINE)
            open_free = (s["audit"] & lib.AUDIT_ROYAL_FREE != 0) & (s["by_rule"] == 0)
            spared = open_free & (s["audit"] & lib.AUDIT_TOOK_FREE == 0)
            rows_ += int(full.sum())
            free += int((full & open_free).sum())
            after += int((full[1:] & spared[:-1]).sum())
    return rows_, free, after


def spared_part(path):
    return spared_rows([path])


def retrain_main(a):
    import torch
    from tkaz import gpu, model, rows, server as server_mod, train
    import loop
    cfg = loop.config(a.run)
    i = a.iteration
    out = os.path.join(a.out or os.path.join(a.run, "probe", "retrain"), a.name)
    os.makedirs(out, exist_ok=True)
    d_iter = loop.iteration_dir(a.run, a.series, i)
    files = sorted(glob.glob(os.path.join(d_iter, "games", "g-*.tkg")))
    with Pool(min(32, len(files))) as pool:
        counts = np.array(pool.map(spared_part, files)).sum(0)
    print("rows of the iteration: %d; with a free royal that the search decides: %d; right after such a royal was not taken: %d" % tuple(counts), flush=True)
    device = gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    over = {}
    if a.no_selfplay_policy:
        over["selfplay_policy"] = False
    if a.all_value_rows:
        over["value_fraction"] = 1.0
    w = loop.losses_of(cfg, **over)
    net_path = loop.network_before(a.run, a.series, i)
    ck = torch.load(net_path, map_location="cpu", weights_only=False)
    net = model.Net(model.Config(**ck["config"]), server_mod.tables_of(lib.Encoder())).to(device)
    tr = train.Trainer(net, device, lr=cfg["lr"])
    tr.restore(ck)
    tr.set_lr(cfg["lr"])
    blocks = {k: rows.Block(os.path.join(loop.iteration_dir(a.run, a.series, k), "rows")) for k in range(max(1, i - cfg["window"] + 1), i + 1)
              if os.path.exists(os.path.join(loop.iteration_dir(a.run, a.series, k), "rows", "done"))}
    if a.target_weight is not None:
        # the rows of the iteration again, the policy target built with another value weight
        rows_dir = os.path.join(out, "rows")
        if not os.path.exists(os.path.join(rows_dir, "done")):
            rows.build_block("selfplay", files, rows_dir, processes=cfg["processes"], lam=cfg["lam"], lam_short=cfg["lam_short"],
                             source=cfg["value_source"], cut_average=cfg["cut_average"], target_scale=a.target_weight)
            open(os.path.join(rows_dir, "done"), "w").write("\n")
        blocks[i] = rows.Block(rows_dir)
    if a.selfplay_only:
        window, share = train.Window(), 0.0
        for b in blocks.values():
            window.add(b)
    else:
        window, share = loop.window_of(a.run, cfg, blocks)
    t0 = time.time()
    running = loop.train_on(tr, window, cfg, w, a.steps or cfg["steps"], cfg["seed"] + i, device, lambda text: print(a.name + ": " + text, flush=True))
    torch.save(tr.checkpoint({"iteration": i, "train_loss": running, "probe": a.name}), os.path.join(out, "net.pt"))
    with open(os.path.join(out, "result.json"), "w") as f:
        json.dump({"from": net_path, "steps": a.steps or cfg["steps"], "stage_a_share": share, "losses": vars(w), "train_loss": running, "target_weight": a.target_weight,
                   "rows": int(counts[0]), "rows_free_royal": int(counts[1]), "rows_after_spared": int(counts[2]), "seconds": time.time() - t0}, f, indent=1)


# ---------------------------------------------------------------- the fixed starts, and the weight of the policy target

def starts_main(a):
    """Writes RUN/free_starts.json: the positions of `free --out` that the search decided, each with
    whether the network of the trace held the game open. The loop reports the prior on the capture at
    these positions at every iteration."""
    free = [r for r in json.load(open(a.free)) if not r.get("by_rule", r.get("won_at_once"))]
    is_open = open_jobs_of(a.trace)
    data = [{"sample": r["sample"], "start_kind": r["start_kind"], "open": job in is_open} for job, r in enumerate(free)]
    path = os.path.join(a.run, "free_starts.json")
    with open(path, "w") as f:
        json.dump(data, f)
    print("%s: %d positions, %d of them open" % (path, len(data), sum(r["open"] for r in data)))


WEIGHTS = [0.25, 0.5, 1.0]


def choose_weight(lost, current):
    """The rule of training v0.3, 4.2, on one measurement alone (since 2026-12-16 the checkpoint pools its
    measurements: pool_weight). lost: {weight: the cross-entropy lost on each traced position, an
    array}; current: the weight in use. The weight changes to the one with the least mean loss only if
    that is below the current weight's by more than two standard errors of the difference, taken
    position by position. Returns (weight, the difference current less best, its standard error).
    (Until 2026-12-11 the target also had to stay within 10 points of the prior on the capture at the
    fixed starts; that number is still reported. The two standard errors are of 2026-12-12.)"""
    best = min(lost, key=lambda w: (float(np.mean(lost[w])), w))
    if best == current or current not in lost:
        return best, 0.0, 0.0
    d = np.asarray(lost[current], float) - np.asarray(lost[best], float)
    se = float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1 else float("inf")
    return (best if d.mean() > 2 * se else current), float(d.mean()), se


def weight_differences(lost, current):
    """What one measurement says of every other weight: {weight: (the cross-entropy the weight in use loses
    less what this weight loses, the standard error of that, taken position by position)}."""
    out = {}
    for w in lost:
        if w != current and current in lost:
            d = np.asarray(lost[current], float) - np.asarray(lost[w], float)
            out[w] = (float(d.mean()), float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1 else float("inf"))
    return out


def pool_weight(evidence, current):
    """The rule of training v0.3, 4.2, since 2026-12-16: the measurements of the checkpoints since the weight
    last changed are taken together. evidence: a list of {weight: (difference, standard error)} as
    weight_differences gives them, all with `current` in use. For every other weight the differences are
    pooled, each weighted by the inverse of its variance; the weight changes to the one whose pooled
    difference is the most standard errors above zero, if that is more than two. Returns (weight,
    {weight: (pooled difference, its standard error, measurements)})."""
    pooled = {}
    for w in sorted({w for e in evidence for w in e}):
        pairs = [(e[w][0], e[w][1]) for e in evidence if w in e and e[w][1] > 0 and np.isfinite(e[w][1])]
        if pairs:
            weights = np.array([1.0 / se ** 2 for _d, se in pairs])
            pooled[w] = (float(np.dot(weights, [d for d, _se in pairs]) / weights.sum()), float(1.0 / np.sqrt(weights.sum())), len(pairs))
    best = max(pooled, key=lambda w: pooled[w][0] / pooled[w][1], default=None)
    if best is not None and pooled[best][0] > 2 * pooled[best][1]:
        return best, pooled
    return current, pooled


def trace_losses(positions, table):
    """The cross-entropy lost by the target under each weight, position by position (as trace_targets has
    it in the mean): {weight: array}."""
    rules = dict(RULES)
    name = {0.25: "weight 1/4", 0.5: "weight 1/2", 1.0: "weight 1"}
    out = {w: [] for w in WEIGHTS}
    for pos in positions:
        visits, q = halve(pos)
        ref = binned_target(pos, pos["ref"], visits, 1.0, table)
        for w in WEIGHTS:
            t = binned_target(pos, q, visits, rules[name[w]], table)
            out[w].append(float((ref * (np.log(np.maximum(ref, 1e-300)) - np.log(np.maximum(t, 1e-300)))).sum()))
    return {w: np.array(v) for w, v in out.items()}


def play_starts(run, net, d, repeat=16, extra=()):
    """One move from every fixed start with a free royal, `repeat` times, under the search of self-play (and
    `extra` options of `tk-az play`). Returns the record files."""
    from tkaz import royals, selfplay as sp
    import loop
    cfg = loop.config(run)
    if not os.path.exists(os.path.join(d, "done")):
        os.makedirs(d, exist_ok=True)
        samples, _ = royals.load_starts(os.path.join(run, "free_starts.json"))
        enc = lib.Encoder()
        jobs = os.path.join(d, "jobs.txt")
        with open(jobs, "w") as f:
            for job in range(len(samples) * repeat):
                f.write(enc.job_line(samples[job // repeat], job, 0, 0, 0, 1).rstrip("\n") + "\n")
        for f in glob.glob(os.path.join(d, "*.tkg")):
            os.remove(f)
        with sp.Server({0: net}, os.path.join(d, "server.log")) as server:
            sp.play(os.path.join(d, "play.log"), jobs=jobs, server=server.address, out=os.path.join(d, "free"), threads=cfg["threads"],
                    slots=cfg["slots"], seed=cfg["seed"] + 7,
                    extra=[x for x in loop.selfplay_options(cfg) if x != "--bare-royals-end"] + ["--no-final-search"] + list(extra))
        open(os.path.join(d, "done"), "w").write("\n")
    return sorted(glob.glob(os.path.join(d, "free-*.tkg")))


def taken_main(a):
    """How often a network's search of self-play takes the free royal at the fixed starts. GPU 0."""
    from tkaz import royals
    import loop
    cfg = loop.config(a.run)
    files = play_starts(a.run, a.net, a.out, a.repeat, a.extra.split() if a.extra else ())
    _, is_open = royals.load_starts(os.path.join(a.run, "free_starts.json"))
    pos = royals.positions(files, target_scale=cfg["target_scale"], processes=cfg["processes"])
    took, full = pos["took"].astype(bool), pos["full"].astype(bool)
    in_open = is_open[pos["job"] // a.repeat]
    n = royals.numbers(pos)
    result = {"net": a.net, "extra": a.extra, "searches": int(len(pos)), "taken": int(took.sum()), "open": int(in_open.sum()),
              "open_taken": int((took & in_open).sum()), "full": int(full.sum()), "full_taken": int((took & full).sum()),
              "open_full": int((in_open & full).sum()), "open_full_taken": int((took & in_open & full).sum()),
              "prior_on_capture": n["prior_on_capture"], "target_on_capture": n["target_on_capture"]}
    json.dump(result, open(os.path.join(a.out, "taken.json"), "w"), indent=1)
    print("%s%s: the royal taken in %d of %d searches (%.1f %%); in the open starts %d of %d (%.1f %%); in full searches %d of %d, "
          "prior on the capture %.1f %%, target %.1f %%" % (a.net, " " + a.extra if a.extra else "", result["taken"], result["searches"],
          100 * result["taken"] / result["searches"], result["open_taken"], result["open"], 100 * result["open_taken"] / max(1, result["open"]),
          result["full_taken"], result["full"], 100 * n["prior_on_capture"], 100 * n["target_on_capture"]))


def weight_main(a):
    """The weight of the policy target for a network: the noise of its values on positions of `records`,
    the target under each weight against the target from the values after all visits (this decides), and
    the target on the capture at the fixed starts with a free royal (reported). Writes OUT/weight.json. GPU 0."""
    from tkaz import royals, selfplay as sp
    import loop
    cfg = loop.config(a.run)
    out = a.out
    os.makedirs(out, exist_ok=True)
    noise_main(argparse.Namespace(run=a.run, out=os.path.join(out, "noise"), records=a.records, positions=a.positions, visits=a.visits,
                                  net=a.net, threads=16, slots=6, free=None, open_from=None, gumbel=cfg["gumbel"]))
    noise = json.load(open(os.path.join(out, "noise", "result.json")))
    table = NoiseTable(noise)
    traced = [p for p in trace_positions(os.path.join(out, "noise", "trace.csv")) if len(p["prior"]) == 16 and abs(p["raw"]) <= 0.9]
    print("\nopen positions: %d" % len(traced))
    targets = trace_targets(traced, table)
    trace_table(targets)
    # the fixed starts, each `repeat` times under the search of self-play
    files = play_starts(a.run, a.net, os.path.join(out, "starts"), a.repeat)
    name = {0.25: "weight 1/4", 0.5: "weight 1/2", 1.0: "weight 1"}
    lost = {w: targets[name[w]]["kl"] for w in WEIGHTS}
    starts = {w: royals.numbers(royals.positions(files, target_scale=w, processes=cfg["processes"])) for w in WEIGHTS}
    gap = {w: starts[w]["prior_on_capture"] - starts[w]["target_on_capture"] for w in WEIGHTS}
    first = starts[WEIGHTS[0]]
    print("\nthe fixed starts: %d searches, the royal taken in %d; %d searches in full, prior on the capture %.1f %%" % (
        first["positions"], first["taken"], first["searches_with_detail"], 100 * first["prior_on_capture"]))
    print("\n| Weight of the target | Cross-entropy lost on the traces (the prior: %.3f) | Target on the capture at the starts | Below the prior |" % targets["the prior"]["kl"])
    print("| --- | --- | --- | --- |")
    for w in WEIGHTS:
        print("| %s | %.3f | %.1f %% | %.1f points |" % (w, lost[w], 100 * starts[w]["target_on_capture"], 100 * gap[w]))
    current = a.current if a.current is not None else float(cfg["target_scale"])
    by_position = trace_losses(traced, table)
    chosen, gain, gain_se = choose_weight(by_position, current)
    differences = weight_differences(by_position, current)
    print("\nthe weight in use: %s; the weight by the rule (the least cross-entropy lost, if lower by more than two standard errors): %s "
          "(the best weight loses %.4f less than the one in use, standard error %.4f)" % (current, chosen, gain, gain_se))
    with open(os.path.join(out, "weight.json"), "w") as f:
        json.dump({"weight": chosen, "weight_in_use": current, "best_less_in_use": gain, "best_less_in_use_se": gain_se,
                   "in_use_less": {str(w): list(v) for w, v in differences.items()},
                   "network": a.net, "gumbel": cfg["gumbel"], "cross_entropy_lost": {str(w): lost[w] for w in WEIGHTS},
                   "prior_loses": targets["the prior"]["kl"], "starts": {str(w): starts[w] for w in WEIGHTS},
                   "noise": {str(k): float(table.noise(k)) for k in (1, 3, 7, 15)}, "signal": float(table.signal), "open_positions": len(traced)}, f, indent=1)


# ---------------------------------------------------------------- the global inputs, in the run's positions and in the baseline's

GLOBAL_NAMES = ["mover has 1 royal", "mover has 2 royals", "mover has 3 or more", "opponent has 1 royal", "opponent has 2", "opponent has 3 or more",
                "royals of the mover under capture: 0", "1", "2 or more", "royals of the opponent under capture: 0", "1", "2 or more",
                "all royals of the mover under capture", "position seen once", "twice", "three times",
                "plies since the last capture or promotion (log)", "ply (log)", "material of the mover (log)", "material of the opponent (log)",
                "pieces of the mover / 402", "pieces of the opponent / 402", "value of the mover's pieces under capture (log)",
                "value of the opponent's pieces under capture (log)", "legal moves of the mover (log)", "legal moves of the opponent (log)"]


def inputs_of(samples, flat):
    """The 26 global inputs of positions, as the encoder sends them or with the four sums as a network with
    royal_sums = "flat" reads them."""
    import torch
    from tkaz import model, server as server_mod
    enc = lib.Encoder(threads=16)
    net = model.Net(model.Config.of_size("S", trunk="R", royal_sums="flat" if flat else "last"), server_mod.tables_of(enc))
    out = []
    for a in range(0, len(samples), 512):
        e = enc.encode(samples[a:a + 512])
        g = net.globals_of(torch.as_tensor(e["board"].astype(np.int64)), torch.as_tensor(e["planes"]), torch.as_tensor(e["global"]))
        out.append(g.numpy())
    return np.concatenate(out) if out else np.zeros((0, 26), np.float32)


def globals_main(a):
    """The means of the global inputs in four classes of positions, by the royals of the side to move and of
    the other side: a royal of the side to move was just captured, or one is under capture. Once for the
    positions of the run (the fixed starts with a free royal, after the capture and after each other move
    the search sampled there), once for the positions of the baseline's held-out games."""
    from tkaz import royals
    enc = lib.Encoder()
    samples, _ = royals.load_starts(os.path.join(a.run, "free_starts.json"))
    sampled = collections.defaultdict(set)
    for r in csv.DictReader(open(a.trace)):
        if int(r["ply"]) == 0:
            sampled[int(r["job"])].add(int(r["move"]))
    after = {"capture": [], "other": []}
    e = enc.encode(samples)
    for job in range(len(samples)):
        lo, hi = e["move_begin"][job], e["move_begin"][job + 1]
        royal = set(np.nonzero(e["royals_captured"][lo:hi] > 0)[0].tolist())
        for move in sorted(royal | sampled[job]):
            after["capture" if move in royal else "other"].append(enc.sample_after(samples[job], move))
    files = sorted(glob.glob(os.path.join(a.run, "baseline", "games", "c00-*.tkg")))[:a.files]
    with Pool(min(a.processes, len(files))) as pool:
        parts = pool.map(threat_part, [(f, a.per_game, k, True) for k, f in enumerate(files)])
    kept = [x for p in parts for x in p[1]]
    names = {(1, 1, "lost"): THREAT_CLASSES[2], (1, 2, "lost"): THREAT_CLASSES[6], (2, 1, "under"): THREAT_CLASSES[0], (2, 2, "under"): THREAT_CLASSES[4]}
    result = {}
    for flat in (False, True):
        columns = {}
        for (own, other, what), name in names.items():
            run_samples = np.concatenate(after["capture" if what == "lost" else "other"])
            g = inputs_of(run_samples, flat)
            sel = (g[:, own - 1] == 1) & (g[:, 3 + other - 1] == 1)       # the royals of the side to move and of the other side
            if what == "under":
                sel &= g[:, 6] == 0                                       # a royal of the side to move is under capture
            base = np.frombuffer(b"".join(x[2] for x in kept if x[0] == name), lib.SAMPLE)
            columns[name] = (g[sel], inputs_of(base, flat))
        key = "every royal at its ordinary value in the sums" if flat else "as the encoder sends them"
        result[key] = {name: {"run": {"positions": int(len(r)), "mean": r.mean(0).tolist(), "sd": r.std(0).tolist()},
                              "baseline": {"positions": int(len(b)), "mean": b.mean(0).tolist(), "sd": b.std(0).tolist()}} for name, (r, b) in columns.items()}
        print("\nThe global inputs, %s: mean in the run's positions, mean in the baseline's (their standard deviation there)" % key)
        print("| Input | " + " | ".join("%s: run (%d), baseline (%d)" % (n, len(r), len(b)) for n, (r, b) in columns.items()) + " |")
        print("| --- | " + " | ".join("---" for _ in columns) + " |")
        for i, label in enumerate(GLOBAL_NAMES):
            cells = []
            for n, (r, b) in columns.items():
                far = abs(r[:, i].mean() - b[:, i].mean()) / max(1e-9, b[:, i].std()) if len(r) and len(b) else 0
                cells.append("%s%.3f, %.3f (%.3f)%s" % ("**" if far > 1 else "", r[:, i].mean() if len(r) else float("nan"), b[:, i].mean(), b[:, i].std(), "**" if far > 1 else ""))
            print("| %s | " % label + " | ".join(cells) + " |")
    with open(os.path.join(a.run, "probe", "globals.json"), "w") as f:
        json.dump(result, f, indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    f = sub.add_parser("free")
    f.add_argument("records", nargs="+", help="record files (patterns)")
    f.add_argument("--out", help="write the positions, with their sample records, to this file")
    n = sub.add_parser("noise")
    n.add_argument("--run", required=True)
    n.add_argument("--records", help="pattern of the record files to draw positions from (default: iteration 1 of the series iter)")
    n.add_argument("--positions", type=int, default=600)
    n.add_argument("--free", help="the file written by `free --out`: trace its positions that the search decided, in place of a sample")
    n.add_argument("--gumbel", type=float, default=1.0, help="scale of the noise the 16 moves are sampled with (day 1 ran with 1)")
    n.add_argument("--open-from", help="with --free: a trace of the same positions by another network; its open positions are the ones counted as open")
    n.add_argument("--visits", type=int, default=512)
    n.add_argument("--net")
    n.add_argument("--out")
    n.add_argument("--threads", type=int, default=16)
    n.add_argument("--slots", type=int, default=6, help="a search of 16 moves and 512 visits keeps about 0.6 GB")
    s = sub.add_parser("settings")
    s.add_argument("--run", required=True)
    s.add_argument("--positions", required=True, help="the file written by `free --out`")
    s.add_argument("--jobs", help="the job file to sample from (default: iteration 1 of the series iter)")
    s.add_argument("--net")
    s.add_argument("--out")
    s.add_argument("--only", help="places in SETTINGS, e.g. 0,1,5")
    s.add_argument("--free-only", action="store_true", help="only the starts with a free royal")
    s.add_argument("--repeat", type=int, default=16)
    s.add_argument("--sample", type=int, default=200)
    t = sub.add_parser("target")
    t.add_argument("--run", required=True)
    t.add_argument("--records", action="append", help="LABEL=GLOB[,GLOB]: records to take the searches with a free royal from; "
                   "a label that ends in 'starts' takes the first ply of every game only")
    t.add_argument("--processes", type=int, default=32)
    st = sub.add_parser("starts")
    st.add_argument("--run", required=True)
    st.add_argument("--free", required=True, help="the file written by `free --out`")
    st.add_argument("--trace", required=True, help="the trace of `noise --free` on that file by the network whose open positions count as open")
    w = sub.add_parser("weight")
    w.add_argument("--run", required=True)
    w.add_argument("--net", required=True)
    w.add_argument("--records", required=True, help="pattern of the record files to draw the traced positions from")
    w.add_argument("--out", required=True)
    w.add_argument("--positions", type=int, default=600)
    w.add_argument("--visits", type=int, default=512)
    w.add_argument("--repeat", type=int, default=16, help="searches from every fixed start")
    w.add_argument("--current", type=float, default=None, help="the weight in use (default: target_scale of the configuration)")
    tk = sub.add_parser("taken")
    tk.add_argument("--run", required=True)
    tk.add_argument("--net", required=True)
    tk.add_argument("--out", required=True)
    tk.add_argument("--repeat", type=int, default=16)
    tk.add_argument("--extra", default=None, help="more options of `tk-az play`, in one string")
    g = sub.add_parser("globals")
    g.add_argument("--run", required=True)
    g.add_argument("--trace", required=True, help="the trace of `noise --free` on the fixed starts: its sampled moves are the other moves")
    g.add_argument("--files", type=int, default=16)
    g.add_argument("--per-game", type=int, default=60)
    g.add_argument("--processes", type=int, default=32)
    h = sub.add_parser("threat")
    h.add_argument("--run", required=True)
    h.add_argument("--files", type=int, default=16)
    h.add_argument("--per-game", type=int, default=60)
    h.add_argument("--net", help="also: the value of this network on positions of every class (GPU 0)")
    h.add_argument("--processes", type=int, default=32)
    m = sub.add_parser("match")
    m.add_argument("--run", required=True)
    m.add_argument("--settings", required=True, help="places in SETTINGS, e.g. 0,1,5")
    m.add_argument("--games", type=int, default=200)
    m.add_argument("--net")
    m.add_argument("--out")
    m.add_argument("--threads", type=int, default=8)
    m.add_argument("--slots", type=int, default=25)
    m.add_argument("--opponent", choices=["policy", "search", "baseline"], default="policy",
                   help="side b: the policy alone or the search, as a match plays them, or the baseline player")
    m.add_argument("--full", action="store_true", help="side a searches every move in full")
    t = sub.add_parser("retrain")
    t.add_argument("--run", required=True)
    t.add_argument("--series", default="iter")
    t.add_argument("--iteration", type=int, default=1)
    t.add_argument("--name", required=True)
    t.add_argument("--steps", type=int)
    t.add_argument("--out")
    t.add_argument("--no-selfplay-policy", action="store_true", help="the rows of self-play carry no policy loss")
    t.add_argument("--selfplay-only", action="store_true", help="no rows of stage A in the window")
    t.add_argument("--all-value-rows", action="store_true", help="every row carries the value loss, not a quarter")
    t.add_argument("--target-weight", type=float, help="the value weight the policy target of the iteration's rows is built with")
    a = ap.parse_args()
    if a.command == "free":
        free_main(a)
    elif a.command == "noise":
        noise_main(a)
    elif a.command == "settings":
        a.jobs = a.jobs or os.path.join(a.run, "iter", "0001", "jobs.txt")
        settings_main(a)
    elif a.command == "target":
        target_main(a)
    elif a.command == "threat":
        threat_main(a)
    elif a.command == "starts":
        starts_main(a)
    elif a.command == "weight":
        weight_main(a)
    elif a.command == "taken":
        taken_main(a)
    elif a.command == "globals":
        globals_main(a)
    elif a.command == "match":
        match_main(a)
    else:
        retrain_main(a)


if __name__ == "__main__":
    main()
