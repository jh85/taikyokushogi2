#!/usr/bin/env python3
"""Probes of the play in self-play: what the search does where a royal is free, how noisy its values
are, and how the settings of the search change both. Nothing here changes a run: the output goes to
RUN/probe (or --out).

    probe.py free 'RUN/iter/0001/games/g-*.tkg' [--out FILE.json]
    probe.py noise --run RUN [--records PATTERN] [--positions 600] [--visits 512]
    probe.py settings --run RUN --positions FILE.json [--net NET] [--out DIR] [--only 0,1] [--free-only]
    probe.py match --run RUN --settings 0,1,5 [--games 200]
    probe.py retrain --run RUN --name NAME [--no-selfplay-policy] [--selfplay-only] [--all-value-rows]

free: every position of the records in which a royal is free (az/src/audit.h), by how the move was
found: the root by rule (a win in 1 or 3, played without the network), or the search. For the
searches whose record keeps the detail: the prior of the capture, the share of the policy target on
it, its value and the values of the other moves the search looked at.

noise: positions searched in full are searched again with every sampled move visited `visits` times.
The difference between a move's value after 1, 2, 4, 8, 15 visits and after all of them says how much
of a value the search can trust after few visits.

settings: the same network under the settings of SETTINGS, (a) from the positions of `free` that the
search decided, each started several times, and (b) on the same sample of an iteration's jobs.

match: the search as self-play runs it under a setting (noise, fast and full searches) against the
policy alone as a match plays it, on the openings of the matches, by the rules alone. With --opponent
search --full: a search of a match under a setting against the search of a match as it is.

retrain: the training of an iteration again, from the same network on the same rows with the same
seed, with one thing changed; the network goes to RUN/probe/retrain/NAME.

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
]


def wl(x):
    return float(x[0]) - float(x[2])


def prior_of(logits):
    fin = np.isfinite(logits)
    prior = np.where(fin, np.exp(logits - logits[fin].max()), 0)
    return prior / prior.sum()


# ---------------------------------------------------------------- positions with a free royal

def free_part(args):
    path, with_samples, first_only = args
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
            out.append(r)
    return out


def free_positions(patterns, with_samples=False, processes=32, first_only=False):
    files = sorted(f for p in patterns for f in glob.glob(p))
    if not files:
        raise SystemExit("no record files")
    with Pool(min(processes, len(files))) as pool:
        return sum(pool.map(free_part, [(f, with_samples, first_only) for f in files]), [])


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
    if not os.path.exists(os.path.join(out, "done")):
        files = sorted(glob.glob(a.records or os.path.join(a.run, "iter", "0001", "games", "g-*.tkg")))
        with Pool(min(32, len(files))) as pool:
            every = sum(pool.map(full_searches, files), [])
        rng = np.random.default_rng(cfg["seed"])
        chosen = sorted(every[i] for i in rng.choice(len(every), min(a.positions, len(every)), replace=False))
        enc = lib.Encoder()
        jobs = os.path.join(out, "jobs.txt")
        with open(jobs, "w") as f:
            for job, (path, offset, ply) in enumerate(chosen):
                game = records.read_game_at(path, offset)
                sample = enc.replay(game.raw, [ply])[0]
                f.write(enc.job_line(sample, job, 0, int(game.header["start_kind"]), 0, 1).rstrip("\n") + "\n")
        net = a.net or os.path.join(a.run, "stage_a", "main", "net.pt")
        with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
            # as the full search of self-play samples its moves; every one of them gets `visits` visits
            sp.play(os.path.join(out, "play.log"), jobs=jobs, server=server.address, threads=a.threads, slots=a.slots, seed=cfg["seed"] + 9,
                    extra=["--m", str(cfg["m"]), "--full-prob", "1", "--no-final-search", "--even-visits", str(a.visits), "--trace-q", trace])
        open(os.path.join(out, "done"), "w").write("\n")
    result = noise_table(trace, a.visits)
    with open(os.path.join(out, "result.json"), "w") as f:
        json.dump(result, f, indent=1)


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
    b = "net:0" if a.opponent == "search" else "policy:0"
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
          % ("the search of a match" if a.opponent == "search" else "the policy alone") +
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
        json.dump({"from": net_path, "steps": a.steps or cfg["steps"], "stage_a_share": share, "losses": vars(w), "train_loss": running,
                   "rows": int(counts[0]), "rows_free_royal": int(counts[1]), "rows_after_spared": int(counts[2]), "seconds": time.time() - t0}, f, indent=1)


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
    m = sub.add_parser("match")
    m.add_argument("--run", required=True)
    m.add_argument("--settings", required=True, help="places in SETTINGS, e.g. 0,1,5")
    m.add_argument("--games", type=int, default=200)
    m.add_argument("--net")
    m.add_argument("--out")
    m.add_argument("--threads", type=int, default=8)
    m.add_argument("--slots", type=int, default=25)
    m.add_argument("--opponent", choices=["policy", "search"], default="policy", help="side b: the policy alone, or the search, as a match plays them")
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
    a = ap.parse_args()
    if a.command == "free":
        free_main(a)
    elif a.command == "noise":
        noise_main(a)
    elif a.command == "settings":
        a.jobs = a.jobs or os.path.join(a.run, "iter", "0001", "jobs.txt")
        settings_main(a)
    elif a.command == "match":
        match_main(a)
    else:
        retrain_main(a)


if __name__ == "__main__":
    main()
