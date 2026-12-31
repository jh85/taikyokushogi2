#!/usr/bin/env python3
"""Stage B of the training method (docs/az_training_v0.3.md): the archive, the baseline's own numbers,
the exit test of stage A, the iterations of self-play and training, the strength checkpoint.

    .venv/bin/python az/python/loop.py baseline --run RUN      # statistics of the baseline games; the first archive
    .venv/bin/python az/python/loop.py reference --run RUN     # the baseline's numbers for the tripwires (CPU)
    .venv/bin/python az/python/loop.py exit --run RUN          # the exit test of stage A
    .venv/bin/python az/python/loop.py iterate --run RUN --series iter --first 1 --last 12
    .venv/bin/python az/python/loop.py strength --run RUN --series iter --iteration 4        # an early reading: 100 games against stage A
    .venv/bin/python az/python/loop.py checkpoint --run RUN --series iter --iteration 12
    .venv/bin/python az/python/loop.py pieces --run RUN --series iter --iterations 1-12     # rows, episodes, archive by pieces (CPU)

The commands that use the GPU set CUDA_VISIBLE_DEVICES=0 for the processes they start and refuse to run
themselves unless exactly one GPU is visible. Every step leaves a file behind, so a command that was
interrupted can be given again. `iterate` stops with exit code 3 when a tripwire fires.
"""
import argparse
import glob
import json
import os
import shutil
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import archive as A  # noqa: E402
from tkaz import episodes as E  # noqa: E402
from tkaz import lib, pieces, records, report, rows, royals, selfplay as sp  # noqa: E402

DEFAULTS = {
    "plies": 1000000,                # of self-play in an iteration
    "steps": 4000, "batch": 256, "lr": 1e-4,
    "window": 16, "stage_a_rows_per_iteration": 250000,
    "lam": 1 - 1 / 128, "lam_short": 1 - 1 / 16, "value_source": "mix", "cut_average": 16,
    "value_fraction": 0.25, "fate_weight": 0.0, "short_weight": 0.25, "royal_weight": 0.5, "cut_weight": False,
    "mix": "B1", "horizons": {"O": 512, "M": 512, "E": 1024, "full": 6000}, "full_prob": 0.25, "m": 16, "n": 64, "fast_m": 4, "fast_n": 8,
    "gumbel": 0.25,                  # scale of the Gumbel noise at the root of self-play (matches have none)
    "target_scale": 0.25,            # the value weight the policy target is built with; the search plays with 1.
                                     # A series can have its own, set at a strength checkpoint: SERIES/target_weight.json
    "stage_a": "main",               # the pre-training whose network the series start from: RUN/stage_a/NAME/net.pt
    "exit_plies": 600000,            # of self-play in the sample of the exit test
    "threads": 12, "slots": 12, "archive_every": 8, "max_depth_m": 8, "max_depth_e": 4,
    "class_shares": A.CLASS_SHARES,
    "seed": 20261209, "seed_games_chunks": ["c01", "c02"], "seed_positions_per_phase": 8,
    "unseen_rows": 20000, "processes": 48, "match_limit": 10000,
}


def config(run):
    path = os.path.join(run, "config.json")
    cfg = dict(DEFAULTS)
    if os.path.exists(path):
        cfg.update(json.load(open(path)))
    else:
        json.dump(cfg, open(path, "w"), indent=1)
    return cfg


def write_json(path, data):
    with open(path + ".tmp", "w") as f:
        json.dump(data, f, indent=1)
    os.replace(path + ".tmp", path)


def say(run, text):
    print(text, flush=True)
    with open(os.path.join(run, "log.txt"), "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")


def stage_a_net(run):
    return os.path.join(run, "stage_a", config(run)["stage_a"], "net.pt")


def selfplay_options(cfg):
    """The options of `tk-az play` for the search of self-play."""
    return ["--full-prob", str(cfg["full_prob"]), "--m", str(cfg["m"]), "--n", str(cfg["n"]), "--fast-m", str(cfg["fast_m"]),
            "--fast-n", str(cfg["fast_n"]), "--gumbel", str(cfg["gumbel"]), "--bare-royals-end"]


def target_weight(run, series, cfg):
    """The value weight the policy target of a series is built with."""
    path = os.path.join(run, series, "target_weight.json")
    return float(json.load(open(path))["weight"]) if os.path.exists(path) else float(cfg["target_scale"])


def fixed_starts(run):
    """The fixed starts with a free royal (RUN/free_starts.json), or None."""
    path = os.path.join(run, "free_starts.json")
    return royals.load_starts(path) if os.path.exists(path) else None


def load_net(path, device):
    import torch
    from tkaz import model, server as server_mod
    ck = torch.load(path, map_location="cpu", weights_only=False)
    net = model.Net(model.Config(**ck["config"]), server_mod.tables_of(lib.Encoder())).to(device)
    net.load_state_dict(ck["state"], strict=False)
    return net, ck


# ---------------------------------------------------------------- the baseline games: statistics and the first archive

def baseline_main(a):
    run, cfg = a.run, config(a.run)
    games_dir = os.path.join(run, "baseline", "games")
    chunks = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(games_dir, "c*.csv")))
    # statistics of all games
    files = [f for c in chunks for f in sorted(glob.glob(os.path.join(games_dir, c + "-*.tkg")))]
    d = E.digest(files, os.path.join(run, "baseline", "digest"), every=0, royal_audit=False, capture_every=0, processes=cfg["processes"],
                 real_every=64)
    ep = d["episodes"]
    shares, games = report.class_shares_of_games(ep)
    e_len = (ep["plies"].astype(np.int64) - ep["first_royal"] - 1)[ep["first_royal"] >= 0]
    stats = {
        "games": int(len(ep)), "mean_plies": float(ep["plies"].mean()), "median_plies": float(np.median(ep["plies"])),
        "ends": {records.END_NAMES[int(k)]: int((ep["end"] == k).sum()) for k in np.unique(ep["end"])},
        "sente_wins": float((ep["winner"] == 0).mean()), "gote_wins": float((ep["winner"] == 1).mean()),
        "first_royal_median": float(np.median(ep["first_royal"][ep["first_royal"] >= 0])),
        "endgame_plies_median": float(np.median(e_len)), "endgame_shorter_than_32": float((e_len < 32).mean()),
        "e_class_shares_game_first": shares, "games_with_endgame": games,
        "median_since": E.median_since(d["since"].sum(0)),
        "material": report.material_scores(d["real"]),
    }
    write_json(os.path.join(run, "baseline", "stats.json"), stats)
    say(run, "baseline games: " + json.dumps({k: v for k, v in stats.items() if k != "material"}))
    # the first archive
    seed_files = [f for c in cfg["seed_games_chunks"] for f in sorted(glob.glob(os.path.join(games_dir, c + "-*.tkg")))]
    ds = E.digest(seed_files, os.path.join(run, "baseline", "seed_digest"), every=1, royal_audit=False, capture_every=0, processes=cfg["processes"],
                  real_every=1 << 20)
    rng = np.random.default_rng(cfg["seed"])
    path = os.path.join(run, "archive_seed")
    shutil.rmtree(path, ignore_errors=True)
    arc = A.Archive(path, cfg["max_depth_m"], cfg["max_depth_e"], window=cfg["window"])
    counted = arc.add(0, A.seed_candidates(ds, rng, cfg["seed_positions_per_phase"]), seed_files)
    arc.save()
    write_json(os.path.join(path, "summary.json"), {"added": counted, "summary": arc.summary()})
    say(run, "first archive: " + json.dumps(counted) + " " + json.dumps(arc.summary()))


def reference_main(a):
    """The baseline's own numbers: baseline episodes from the first archive, with the mix, the horizons
    and the options of self-play, digested by the code that digests self-play."""
    run, cfg = a.run, config(a.run)
    out = os.path.join(run, "reference")
    os.makedirs(os.path.join(out, "games"), exist_ok=True)
    arc = A.Archive(os.path.join(run, "archive_seed"), cfg["max_depth_m"], cfg["max_depth_e"], window=cfg["window"])
    rng = np.random.default_rng(cfg["seed"] + 1)
    enc = rows.encoder()
    jobs = os.path.join(out, "jobs.txt")
    count, _drawn = sp.plan(rng, arc, enc, jobs, a.plies, mix=mix_of(cfg), horizons=horizons_of(cfg), class_shares=cfg["class_shares"])
    for f in glob.glob(os.path.join(out, "games", "*.tkg")):
        os.remove(f)
    output = sp.play(os.path.join(out, "play.log"), jobs=jobs, a="baseline", b="baseline", out=os.path.join(out, "games", "g"),
                     csv_path=os.path.join(out, "games.csv"), threads=a.threads, slots=4, seed=cfg["seed"], extra=["--bare-royals-end"])
    files = sorted(glob.glob(os.path.join(out, "games", "g-*.tkg")))
    d = E.digest(files, os.path.join(out, "digest"), every=cfg["archive_every"], capture_every=4, processes=cfg["processes"])
    ref = flat_report(d, arc, cfg)
    ref["plan"] = {A.START_NAMES[k]: v for k, v in count.items()}
    ref["play"] = sp.totals_of(output)
    ref["material"] = report.material_scores(d["real"])
    write_json(os.path.join(run, "reference.json"), ref)
    say(run, "reference: " + json.dumps({k: ref[k] for k in ("episodes", "t4", "since")}))
    say(run, "reference audit: " + json.dumps(ref["audit"]["all"]))


def schedule(run, series):
    """What changes in the course of a series: SERIES/schedule.json, {"mix": {"13": "B1.5"}, "network": {"25": PATH},
    "near": {"38": {}}}. An entry holds from its iteration on."""
    path = os.path.join(run, series, "schedule.json") if series else None
    return json.load(open(path)) if path and os.path.exists(path) else {}


def scheduled(run, series, what, i, default=None):
    """The entry of the schedule for `what` that holds at iteration i (the one with the greatest iteration up to i)."""
    entries = {int(k): v for k, v in schedule(run, series).get(what, {}).items() if int(k) <= i}
    return entries[max(entries)] if entries else default


# The bonus for the nearer win in the choice of the move (training v0.3, 3.3; az/REPORT_restart.md, 18 to 20): the
# settings of the test. An entry "near" of the schedule switches it on from its iteration ({}: these settings;
# other values replace them; null switches it off again).
NEAR = {"slope": 0.1, "cap": 0.03, "threshold": 0.9, "win": 0.0}


def near_of(run, series, i):
    """The settings of the bonus for the nearer win that self-play of iteration i plays with, and the iteration
    since which it is on ("since"); None: without the bonus."""
    entries = {int(k): v for k, v in schedule(run, series).get("near", {}).items() if int(k) <= i}
    since = None
    for k in sorted(entries):
        since = None if entries[k] is None else (k if since is None else since)
    return None if since is None else dict(NEAR, **entries[max(entries)], since=since)


def floor_of(run, series, i):
    """The floors named for the rule that sends the mix back to B1 (report.far_from_the_end), as they hold at
    iteration i, and the iteration since which: the schedule's "floor", {"55": {"1024": 0.94}}. (None, None):
    none named, the floors are those of day 1. A change of size or of the search names a new floor before it acts."""
    entries = {int(k): v for k, v in schedule(run, series).get("floor", {}).items() if int(k) <= i}
    return (entries[max(entries)], max(entries)) if entries else (None, None)


def repetition_of(run, series, i):
    """Repetition in the tree (SearchParams::repetition; az/REPORT_restart.md, section 28) as self-play of
    iteration i and the matches of a checkpoint after it play: the schedule's "repetition", {"133": 1}.
    0: without; 1: the claim of a fourth occurrence; 2: also a position that has occurred before counts as its fourth."""
    return int(scheduled(run, series, "repetition", i, 0) or 0)


def repetition_options(k):
    """The options of `tk-az play` for repetition in the tree; the build must have it."""
    if not k:
        return []
    import subprocess
    r = subprocess.run([sp.TK_AZ], capture_output=True, text=True)
    if "--repetition" not in r.stdout + r.stderr:
        raise RuntimeError("%s has no repetition in the tree, and the schedule of the series asks for it: build the current source" % sp.TK_AZ)
    return ["--repetition", str(int(k))]


def opening_of(run, series, i):
    """How the episodes from the initial position open in self-play of iteration i (az/REPORT_restart.md, 29.3):
    the schedule's "opening", {"136": {"gumbel": 1.0, "plies": 20}} (the noise at the root before that ply of the
    game) or {"136": {"prior_plies": 8}} (the plies before it drawn from the prior without a search); None: as
    every other ply."""
    return scheduled(run, series, "opening", i, None)


def opening_options(opening):
    """The options of `tk-az play` for the opening; the build must have them."""
    if not opening:
        return []
    import subprocess
    r = subprocess.run([sp.TK_AZ], capture_output=True, text=True)
    if "--open-gumbel" not in r.stdout + r.stderr:
        raise RuntimeError("%s has no options for the opening, and the schedule of the series asks for them: build the current source" % sp.TK_AZ)
    out = []
    if opening.get("plies"):
        out += ["--open-gumbel", str(opening["gumbel"]), "--open-gumbel-plies", str(int(opening["plies"]))]
    if opening.get("prior_plies"):
        out += ["--open-prior-plies", str(int(opening["prior_plies"]))]
    return out


def near_options(near):
    """The options of `tk-az play` for the bonus."""
    return ["--near-slope", str(near["slope"]), "--near-cap", str(near["cap"]), "--near-threshold", str(near["threshold"]), "--near-win", str(near["win"])]


def needs_bonus():
    """The build must have the bonus for the nearer win."""
    import subprocess
    r = subprocess.run([sp.TK_AZ], capture_output=True, text=True)
    if "--near-slope" not in r.stdout + r.stderr:
        raise RuntimeError("%s has no bonus for the nearer win, and the schedule of the series asks for it: build the current source" % sp.TK_AZ)


def near_net(run, series, net_path, upto, cfg, log=print, device=None):
    """The network with its head over the plies to the end (left.series_head), fitted if it is not there yet on the
    rows of the iterations up to `upto`: (the file the server loads, the numbers of the head)."""
    import left
    path = left.near_file(net_path)
    numbers = os.path.splitext(path)[0] + ".json"
    if not (os.path.exists(path) and os.path.exists(numbers)):
        left.series_head(run, series, net_path, upto, cfg["window"], log=log, device=device)
    return path, json.load(open(numbers))


def mix_name(cfg, run=None, series=None, i=0):
    return scheduled(run, series, "mix", i, cfg["mix"])


def mix_of(cfg, run=None, series=None, i=0):
    return sp.MIXES[mix_name(cfg, run, series, i)]


def horizons_of(cfg):
    names = {v: k for k, v in A.START_NAMES.items()}
    return {names[name]: int(h) for name, h in cfg["horizons"].items()}


def flat_report(d, arc, cfg):
    """The part of a report that needs no network: from a digest and the archive its episodes started from."""
    ep = d["episodes"]
    by_id = dict(zip(arc.entries["id"].tolist(), arc.entries["since_royal"].tolist()))
    since_start = np.array([by_id.get(int(x), -1) if x else -1 for x in ep["archive_id"]])
    t4, n4 = report.t4_share(ep, since_start)
    started = since_start[(ep["start_kind"] == A.START_E) & (since_start >= 0)]
    cls = A.class_of(started)
    shares, games = report.class_shares_of_games(ep[ep["start_kind"] == A.START_FULL])
    r = {
        "episodes": report.episode_stats(ep),
        "plies": int(ep["plies"].sum()),
        "t4": {"share": t4, "episodes": n4},
        "since": {"median": E.median_since(d["since"].sum(0)),
                  "by_kind": {name: E.median_since(d["since"][k]) for k, name in A.START_NAMES.items()}},
        "audit": {"all": E.audit_summary(d["audit"], d["regret"]), "full": E.audit_summary(d["audit"], d["regret"], how=E.FULL),
                  "fast": E.audit_summary(d["audit"], d["regret"], how=E.FAST)},
        "e_starts_by_class": [float((cls == c).mean()) if len(cls) else None for c in range(len(A.CLASS_EDGES))],
        "e_classes_in_full_games": shares, "full_games_with_endgame": games,
        "real": {"all": report.real_scores(d["real"]), "full": report.real_scores(d["real"], [A.START_FULL]),
                 "E": report.real_scores(d["real"], [A.START_E])},
    }
    return r


# ---------------------------------------------------------------- matches

def exit_main(a):
    """The exit test of stage A (training v0.3, 2.1): four matches on the pre-trained network, and a sample
    of self-play under the settings of the loop."""
    run, cfg = a.run, config(a.run)
    out = os.path.join(run, a.name)
    os.makedirs(out, exist_ok=True)
    net = a.net or stage_a_net(run)
    result_path = os.path.join(out, "result.json")
    result = json.load(open(result_path)) if os.path.exists(result_path) else {"network": net, "matches": {}}
    openings = [sp.make_openings(os.path.join(run, "openings.txt"), seed=cfg["seed"]),
                sp.make_openings(os.path.join(run, "openings_2.txt"), seed=cfg["seed"] + 1)]
    names = {"search_policy": ("net:0", "policy:0"), "policy_baseline": ("policy:0", "baseline"), "search_baseline": ("net:0", "baseline"),
             "search_random": ("net:0", "random"), "search_avoid": ("net:0", "avoid")}
    todo = [n for n in names if n not in result["matches"]]
    with sp.Server({0: net}, os.path.join(out, "server.log")) as server:
        if todo:
            # all at once: the server is the limit, and the long games of one match do not leave it idle
            procs = {n: sp.match(server, names[n][0], names[n][1], openings[0], out, n, threads=10, slots=20, seed=cfg["seed"], wait=False) for n in todo}
            for n, p in procs.items():
                if p.wait() != 0:
                    raise RuntimeError("match %s failed (see %s)" % (n, os.path.join(out, n + ".log")))
                result["matches"][n] = sp.finish_match(out, n)
                write_json(result_path, result)
                say(run, "exit test, %s: %s" % (n, json.dumps(result["matches"][n])))
        first = result["matches"]["search_policy"]
        if abs(first["score"] - 0.5) <= 2 * first["standard_error"] and "search_policy_2" not in result["matches"]:
            say(run, "exit test: search against policy is within two standard errors of 50 %: another 200 games")
            result["matches"]["search_policy_2"] = sp.match(server, "net:0", "policy:0", openings[1], out, "search_policy_2", threads=10, slots=20,
                                                            seed=cfg["seed"] + 1)
            write_json(result_path, result)
    # a sample of self-play as the loop will run it, from the first archive
    sample = os.path.join(out, "selfplay")
    if "selfplay" not in result:
        os.makedirs(os.path.join(sample, "games"), exist_ok=True)
        arc = A.Archive(os.path.join(run, "archive_seed"), cfg["max_depth_m"], cfg["max_depth_e"], window=cfg["window"])
        reference = json.load(open(os.path.join(run, "reference.json")))
        mean_plies = dict(sp.MEAN_PLIES)
        for k, name in A.START_NAMES.items():
            if name in reference["episodes"]:
                mean_plies[k] = max(1.0, reference["episodes"][name]["mean_plies"])
        jobs = os.path.join(sample, "jobs.txt")
        count, _drawn = sp.plan(np.random.default_rng(cfg["seed"] + 2), arc, rows.encoder(), jobs, a.plies or cfg["exit_plies"], mix=mix_of(cfg),
                                horizons=horizons_of(cfg), mean_plies=mean_plies, class_shares=cfg["class_shares"])
        for f in glob.glob(os.path.join(sample, "games", "*.tkg")):
            os.remove(f)
        with sp.Server({0: net}, os.path.join(sample, "server.log")) as server:
            output = sp.play(os.path.join(sample, "play.log"), jobs=jobs, a="net:0", b="net:0", server=server.address,
                             out=os.path.join(sample, "games", "g"), csv_path=os.path.join(sample, "selfplay.csv"), threads=cfg["threads"],
                             slots=cfg["slots"], seed=cfg["seed"] + 2, extra=selfplay_options(cfg))
        files = sorted(glob.glob(os.path.join(sample, "games", "g-*.tkg")))
        d = E.digest(files, os.path.join(sample, "digest"), every=0, capture_every=4, processes=cfg["processes"])
        result["selfplay"] = {
            "plan": {A.START_NAMES[k]: v for k, v in count.items()}, "play": sp.totals_of(output), "options": selfplay_options(cfg),
            "episodes": report.episode_stats(d["episodes"]),
            "audit": {"all": E.audit_summary(d["audit"], d["regret"]), "full": E.audit_summary(d["audit"], d["regret"], how=E.FULL),
                      "fast": E.audit_summary(d["audit"], d["regret"], how=E.FAST)},
            "free_royal": royals.numbers(royals.positions(files, target_scale=cfg["target_scale"], processes=cfg["processes"])),
            "target_weight": cfg["target_scale"]}
        write_json(result_path, result)
        say(run, "exit test, self-play: " + json.dumps({"play": result["selfplay"]["play"], "free_royal": result["selfplay"]["free_royal"]}))
        say(run, "exit test, self-play audit: " + json.dumps(result["selfplay"]["audit"]["all"]))
    starts = fixed_starts(run)
    if starts and "prior_at_starts" not in result:
        from tkaz import gpu
        device = gpu.require_one_gpu()
        result["prior_at_starts"] = royals.prior_at_starts(load_net(net, device)[0], device, *starts)
        write_json(result_path, result)
    m = result["matches"]
    games = [m["search_policy"]] + ([m["search_policy_2"]] if "search_policy_2" in m else [])
    n = sum(g["games"] for g in games)
    pooled = sum(g["score"] * g["games"] for g in games) / n
    result["search_policy_pooled"] = {"games": n, "score": pooled}
    # the audits, on the games of the first match (agent 0 searches, agent 1 is the policy alone) and of the second
    for name in ("search_policy", "policy_baseline", "search_baseline"):
        files = sorted(glob.glob(os.path.join(out, name + "-*.tkg")))
        d = E.digest(files, os.path.join(out, "digest_" + name), every=0, capture_every=4, processes=cfg["processes"])
        result["audit_" + name] = {"agent_a": E.audit_summary(d["audit"], d["regret"], agent=0), "agent_b": E.audit_summary(d["audit"], d["regret"], agent=1)}
        result["real_" + name] = report.real_scores(d["real"])
        if name != "policy_baseline":
            result["free_royal_" + name] = royals.numbers(royals.positions(files, processes=cfg["processes"]), agent=0)
    stops = []
    # free royals where the search decides, in the matches and in the sample of self-play: reported, no stop
    in_matches = {k: sum(result["free_royal_" + name][k] for name in ("search_policy", "search_baseline")) for k in ("positions", "taken")}
    result["free_royal_matches"] = in_matches
    for where, fr in (("in the matches", in_matches), ("in self-play", result["selfplay"]["free_royal"])):
        say(run, "exit test: %s the search takes a free royal in %d of %d positions it decides (reported, no stop)" % (where, fr["taken"], fr["positions"]))
    if pooled < 0.55:
        stops.append("the search scores %.1f %% against its own policy, below 55 %%" % (100 * pooled))
    if m["search_baseline"]["score"] < 0.25:
        stops.append("the search scores %.1f %% against the baseline, below 25 %%" % (100 * m["search_baseline"]["score"]))
    for name in ("search_random", "search_avoid"):
        if m[name]["score"] < 0.90:
            stops.append("%s: %.1f %%, below 90 %%" % (name, 100 * m[name]["score"]))
    result["stops"] = stops
    write_json(result_path, result)
    say(run, "exit test: " + ("STOP: " + "; ".join(stops) if stops else "every stop condition is passed"))
    return 3 if stops else 0


def strength_main(a):
    """A reading of strength (training v0.3, 6.2): the search with the network of an iteration against the
    search with the network of stage A, or of an earlier iteration (`--against`), `--games` games on the
    first openings, each with both colours. Exit code 3 when the score is below `--stop-below`."""
    run, cfg = a.run, config(a.run)
    d_iter = iteration_dir(run, a.series, a.iteration)
    net = os.path.join(d_iter, "net.pt")
    other = stage_a_net(run) if a.against is None else os.path.join(iteration_dir(run, a.series, a.against), "net.pt")
    other_name = "the network of stage A" if a.against is None else "the network after iteration %d" % a.against
    out = os.path.join(d_iter, "strength" if a.against is None else "strength_%04d" % a.against)
    os.makedirs(out, exist_ok=True)
    result_path = os.path.join(out, "result.json")
    if not os.path.exists(result_path):
        openings = sp.make_openings(os.path.join(run, "openings.txt"), seed=cfg["seed"])
        part = os.path.join(out, "openings.txt")
        with open(part, "w") as f:
            f.write("".join([line for line in open(openings) if not line.startswith("#")][:a.games]))
        with sp.Server({0: net, 1: other}, os.path.join(out, "server.log")) as server:
            score = sp.match(server, "net:0", "net:1", part, out, "search_stage_a", threads=10, slots=20, seed=cfg["seed"])
        files = sorted(glob.glob(os.path.join(out, "search_stage_a-*.tkg")))
        d = E.digest(files, os.path.join(out, "digest"), every=0, capture_every=4, processes=cfg["processes"])
        write_json(result_path, {"network": net, "stage_a": other, "search_stage_a": score, "stop_below": a.stop_below,
                                 "audit": {"network": E.audit_summary(d["audit"], d["regret"], agent=0), "stage_a": E.audit_summary(d["audit"], d["regret"], agent=1)}})
    score = json.load(open(result_path))["search_stage_a"]
    stop = score["score"] < a.stop_below
    say(run, "strength %s %d: against %s %d won, %d without a winner, %d lost of %d: %.1f %% ± %.1f; %s" % (
        a.series, a.iteration, other_name, score["wins"], score["none"], score["losses"], score["games"], 100 * score["score"], 100 * score["standard_error"],
        "STOP: below %.0f %%" % (100 * a.stop_below) if stop else "not below %.0f %%, the run goes on" % (100 * a.stop_below)))
    return 3 if stop else 0


def run_probe(script, arguments, log_path):
    """Runs another script of this folder on GPU 0 to its end; raises if it fails."""
    import subprocess
    env = dict(os.environ, CUDA_DEVICE_ORDER="PCI_BUS_ID", CUDA_VISIBLE_DEVICES="0")
    with open(log_path, "a") as log:
        code = subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), script)] + arguments,
                               stdout=log, stderr=subprocess.STDOUT, env=env)
    if code != 0:
        raise RuntimeError("%s %s failed (see %s)" % (script, arguments[0], log_path))


def checkpoint_main(a):
    """The strength checkpoint (training v0.3, 6.2): 200 games against the baseline, the policy alone, 200
    games against the network of stage A, the weight of the policy target for the iterations that follow,
    the capture of a free royal by real results, and how near the end a position must be for the agent's
    own games to end."""
    run, cfg = a.run, config(a.run)
    series = os.path.join(run, a.series)
    net = os.path.join(series, "%04d" % a.iteration, "net.pt")
    out = os.path.join(series, "%04d" % a.iteration, "checkpoint")
    os.makedirs(out, exist_ok=True)
    openings = sp.make_openings(os.path.join(run, "openings.txt"), seed=cfg["seed"])
    result_path = os.path.join(out, "result.json")
    result = json.load(open(result_path)) if os.path.exists(result_path) else {"network": net, "stage_a": stage_a_net(run)}
    pairs = {"search_baseline": ("net:0", "baseline"), "policy_baseline": ("policy:0", "baseline"), "search_stage_a": ("net:0", "net:1")}
    todo = [n for n in pairs if n not in result]
    if todo:
        with sp.Server({0: net, 1: stage_a_net(run)}, os.path.join(out, "server.log")) as server:
            procs = {n: sp.match(server, pairs[n][0], pairs[n][1], openings, out, n, threads=10, slots=20, seed=cfg["seed"], wait=False) for n in todo}
            for n, p in procs.items():
                if p.wait() != 0:
                    raise RuntimeError("match %s failed" % n)
                result[n] = sp.finish_match(out, n)
                write_json(result_path, result)
    for name in ("search_baseline", "search_stage_a"):
        files = sorted(glob.glob(os.path.join(out, name + "-*.tkg")))
        d = E.digest(files, os.path.join(out, "digest_" + name), every=0, capture_every=4, processes=cfg["processes"])
        result["audit_" + name] = E.audit_summary(d["audit"], d["regret"], agent=0)
        result["free_royal_" + name] = royals.numbers(royals.positions(files, processes=cfg["processes"]), agent=0)
        if name == "search_baseline":
            result["audit_search"], result["real_search"] = result["audit_" + name], report.real_scores(d["real"])
    write_json(result_path, result)
    say(run, "checkpoint %s %d: " % (a.series, a.iteration) + json.dumps({k: result[k] for k in pairs}))
    # the weight of the policy target, by the rule of training v0.3, 4.2: measured on this network, for the iterations after it
    if not a.no_weight and "target_weight" not in result:
        import subprocess
        w_out = os.path.join(out, "weight")
        records_of = os.path.join(series, "%04d" % a.iteration, "games", "g-*.tkg")
        env = dict(os.environ, CUDA_DEVICE_ORDER="PCI_BUS_ID", CUDA_VISIBLE_DEVICES="0")
        with open(os.path.join(out, "weight.log"), "w") as log:
            code = subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe.py"), "weight", "--run", run, "--net", net,
                                    "--records", records_of, "--out", w_out, "--current", str(target_weight(run, a.series, cfg))],
                                   stdout=log, stderr=subprocess.STDOUT, env=env)
        if code != 0:
            raise RuntimeError("the weight of the target could not be measured (see %s)" % os.path.join(out, "weight.log"))
        w = json.load(open(os.path.join(w_out, "weight.json")))
        result["target_weight"] = w
        write_json(result_path, result)
        write_json(os.path.join(series, "target_weight.json"), {"weight": w["weight"], "measured_at_iteration": a.iteration, "network": net})
        say(run, "checkpoint %s %d: the weight of the policy target from here on: %s (cross-entropy lost %s, the best %.4f ± %.4f below the weight in use; reported: the target below the prior at the starts by %s)" % (
            a.series, a.iteration, w["weight"], json.dumps(w["cross_entropy_lost"]), w.get("best_less_in_use", 0.0), w.get("best_less_in_use_se", 0.0),
            json.dumps({k: round(v["prior_on_capture"] - v["target_on_capture"], 3) for k, v in w["starts"].items()})))
    name = "%s_%04d" % (a.series, a.iteration)
    # the capture of a free royal and the best other move, played out by the search of self-play with this
    # network (az/REPORT_restart.md, section 4): three play-outs of each position
    if not a.no_play_outs and "free_royal_play_outs" not in result and os.path.exists(os.path.join(run, "probe", "truth", "positions.json")):
        import truth
        run_probe("truth.py", ["search", "--run", run, "--name", "search_" + name, "--net", net, "--repeat", "3", "--cut", "1536"],
                  os.path.join(out, "play_outs.log"))
        thin = lambda p: p["pieces"][0] < 30
        result["free_royal_play_outs"] = {"all": truth.summary(run, "search_" + name), "fewer_than_30_pieces": truth.summary(run, "search_" + name, thin),
                                          "30_pieces_or_more": truth.summary(run, "search_" + name, lambda p: not thin(p))}
        write_json(result_path, result)
        s = result["free_royal_play_outs"]["all"]
        say(run, "checkpoint %s %d: at the open starts with a free royal, won less lost after the capture less after the other move: %+.3f ± %.3f (a cut counts as no winner; cut %.0f %% and %.0f %%)" % (
            a.series, a.iteration, s["difference_cut_as_none"], s["difference_cut_as_none_se"], 100 * s["shares"]["capture"]["cut"], 100 * s["shares"]["other"]["cut"]))
    # positions of the baseline's games 8 to 256 plies before their end, played out by the search of self-play:
    # with this network and, once, with the network of stage A
    if not a.no_play_outs and "near_the_end" not in result and os.path.exists(os.path.join(run, "probe", "endings", "near", "positions.json")):
        import endings
        players = {name: net, "stage_a": stage_a_net(run)}
        for player, path in players.items():
            if not os.path.exists(os.path.join(run, "probe", "endings", "near", player, "what.json")):
                run_probe("endings.py", ["near", "--run", run, "--name", player, "--net", path], os.path.join(out, "near_the_end.log"))
        result["near_the_end"] = {player: endings.near_summary(run, player) for player in players}
        write_json(result_path, result)
        for player in players:
            say(run, "checkpoint %s %d: positions of the baseline's games before their end, played out by the search with %s: ended %s; the same side wins %s" % (
                a.series, a.iteration, player, ", ".join("%d: %.0f %%" % (k, 100 * v["ended"]) for k, v in result["near_the_end"][player].items()),
                ", ".join("%d: %.0f %%" % (k, 100 * v["same_side_wins"]) for k, v in result["near_the_end"][player].items())))


# ---------------------------------------------------------------- an iteration

def iteration_dir(run, series, i):
    return os.path.join(run, series, "%04d" % i)


def network_before(run, series, i):
    """The network an iteration plays with and trains on from: that of the iteration before, unless the
    schedule of the series puts another one in at exactly this iteration (a change of size)."""
    other = schedule(run, series).get("network", {}).get(str(i))
    if other:
        return other
    return stage_a_net(run) if i <= 1 else os.path.join(iteration_dir(run, series, i - 1), "net.pt")


def losses_of(cfg, **other):
    from tkaz import train
    weights = dict(fate=cfg["fate_weight"], short=cfg["short_weight"], royal=cfg["royal_weight"], value_fraction=cfg["value_fraction"],
                   cut_weight=cfg["cut_weight"])
    weights.update(other)
    return train.Losses(**weights)


def window_of(run, cfg, blocks):
    """The rows an iteration trains on: the blocks of the iterations in its window ({iteration: block}), and
    rows of stage A for the iterations the window does not have yet. Returns the window and the share of
    stage A rows in it."""
    from tkaz import train
    window = train.Window()
    for b in blocks.values():
        window.add(b)
    missing = cfg["window"] - len(blocks)
    base = os.path.join(run, "baseline", "rows")
    stage_a = [rows.Block(os.path.join(base, n)) for n in sorted(os.listdir(base)) if n != "c00" and os.path.exists(os.path.join(base, n, "done"))]
    if missing > 0 and stage_a:
        total = sum(len(b) for b in stage_a)
        for b in stage_a:
            window.add(b, weight=missing * cfg["stage_a_rows_per_iteration"] * len(b) / total)
    own = sum(len(b) for b in blocks.values())
    share = missing * cfg["stage_a_rows_per_iteration"] / max(1, missing * cfg["stage_a_rows_per_iteration"] + own) if stage_a and missing > 0 else 0.0
    return window, share


def train_on(tr, window, cfg, w, steps, seed, device, log):
    """`steps` steps of the trainer on batches of the window. Returns the running means of the losses."""
    from tkaz import train
    loader = train.Loader(window, cfg["batch"], w, seed=seed)
    running = {}
    for step in range(steps):
        batch, targets = loader.next(device)
        ls = tr.step(batch, targets, w)
        for k2, v in ls.items():
            running[k2] = 0.99 * running.get(k2, v) + 0.01 * v
        if (step + 1) % 1000 == 0:
            log("step %d, " % (step + 1) + ", ".join("%s %.4f" % kv for kv in sorted(running.items())))
    loader.close()
    return running


def run_iteration(run, cfg, series, i, plies, steps, armed):
    import torch
    from tkaz import gpu, server as server_mod, train

    d_iter = iteration_dir(run, series, i)
    os.makedirs(os.path.join(d_iter, "games"), exist_ok=True)
    t_start = time.time()
    net_path = network_before(run, series, i)
    arc_path = os.path.join(run, series, "archive")
    if not os.path.exists(arc_path):
        shutil.copytree(os.path.join(run, "archive_seed"), arc_path)
    arc = A.Archive(arc_path, cfg["max_depth_m"], cfg["max_depth_e"], window=cfg["window"])
    enc = rows.encoder()
    history = [json.load(open(os.path.join(iteration_dir(run, series, k), "report.json"))) for k in range(1, i)
               if os.path.exists(os.path.join(iteration_dir(run, series, k), "report.json"))]
    reference = json.load(open(os.path.join(run, "reference.json")))
    rep = {"iteration": i, "series": series, "network": net_path, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "mix": mix_name(cfg, run, series, i)}

    # ---- self-play, and next to it the policy alone against the baseline
    jobs = os.path.join(d_iter, "jobs.txt")
    done = os.path.join(d_iter, "selfplay.json")
    # with the bonus for the nearer win the server answers from the same network with its head over the plies
    # to the end, fitted on the frozen network before it plays; the network the iteration trains from is net_path
    near = near_of(run, series, i)
    play_net, play_options = net_path, selfplay_options(cfg)
    if near and not os.path.exists(done):
        needs_bonus()
        play_net, head = near_net(run, series, net_path, i - 1, cfg, lambda text: say(run, "%s %d: %s" % (series, i, text)), gpu.require_one_gpu())
        torch.cuda.empty_cache()
        play_options = play_options + near_options(near)
        near = dict(near, network=play_net, head=head)
    repetition = repetition_of(run, series, i)
    if not os.path.exists(done):
        play_options = play_options + repetition_options(repetition) + opening_options(opening_of(run, series, i))
        arc.expire(i)
        rng = np.random.default_rng(cfg["seed"] * 1000 + i)
        mean_plies = dict(sp.MEAN_PLIES)
        for src in ([reference] + history)[-1:]:
            for k, name in A.START_NAMES.items():
                if name in src["episodes"]:
                    mean_plies[k] = max(1.0, src["episodes"][name]["mean_plies"])
        count, _drawn = sp.plan(rng, arc, enc, jobs, plies, mix=mix_of(cfg, run, series, i), horizons=horizons_of(cfg), mean_plies=mean_plies,
                                class_shares=cfg["class_shares"])
        for f in glob.glob(os.path.join(d_iter, "games", "*.tkg")):
            os.remove(f)
        openings = sp.make_openings(os.path.join(run, "openings.txt"), seed=cfg["seed"])
        with sp.Server({0: play_net}, os.path.join(d_iter, "server.log")) as server:
            pm = sp.match(server, "policy:0", "baseline", openings, d_iter, "policy_match", threads=8, slots=25, seed=cfg["seed"],
                          limit=cfg["match_limit"], wait=False)
            output = sp.play(os.path.join(d_iter, "play.log"), jobs=jobs, a="net:0", b="net:0", server=server.address,
                             out=os.path.join(d_iter, "games", "g"), csv_path=os.path.join(d_iter, "selfplay.csv"), threads=cfg["threads"],
                             slots=cfg["slots"], seed=cfg["seed"] * 1000 + i, extra=play_options)
            if pm.wait() != 0:
                raise RuntimeError("the match of the policy alone failed")
            stats = json.loads(server.stats())
        arc.save()
        write_json(done, {"plan": {A.START_NAMES[k]: v for k, v in count.items()}, "play": sp.totals_of(output),
                          "policy_match": sp.finish_match(d_iter, "policy_match"), "server": stats,
                          "seconds": time.time() - t_start, "near": near, "repetition": repetition,
                          "opening": opening_of(run, series, i)})
    selfplay = json.load(open(done))
    rep["selfplay"] = selfplay
    rep["near"] = selfplay.get("near")           # what the games were played with
    rep["repetition"] = selfplay.get("repetition", 0)
    rep["opening"] = selfplay.get("opening")
    rep["policy_match"] = dict(selfplay["policy_match"], network=net_path)
    files = sorted(glob.glob(os.path.join(d_iter, "games", "g-*.tkg")))

    # ---- what the records say
    t0 = time.time()
    if not os.path.exists(os.path.join(d_iter, "digest", "digest.npz")):
        E.digest(files, os.path.join(d_iter, "digest"), every=cfg["archive_every"], capture_every=4, seed=cfg["seed"] + i, processes=cfg["processes"])
    d = E.load(os.path.join(d_iter, "digest"))
    rep.update(flat_report(d, arc, cfg))
    weight = target_weight(run, series, cfg)
    rep["target_weight"] = weight
    rep["free_royal"] = royals.numbers(royals.positions(files, target_scale=weight, processes=cfg["processes"]))
    rows_dir = os.path.join(d_iter, "rows")
    if not os.path.exists(os.path.join(rows_dir, "done")):
        shutil.rmtree(rows_dir, ignore_errors=True)
        rows.build_block("selfplay", files, rows_dir, processes=cfg["processes"], lam=cfg["lam"], lam_short=cfg["lam_short"],
                         source=cfg["value_source"], cut_average=cfg["cut_average"], target_scale=weight)
        open(os.path.join(rows_dir, "done"), "w").write("%s\n" % weight)
    block = rows.Block(rows_dir)
    c = block.counted()
    rep["rows"] = len(block)
    rep["leads"] = report.leads_of(block)
    rep["search"] = {
        "searched_rows": c["searched"], "proven_rows": c["proven"],
        "sampled_moves_outside_top16": c["sampled_outside"] / max(1, c["sampled"]),
        "improved_policy_outside_top16": c["mass_outside"] / max(1, c["searched"]),
        "root_test_rate": c["root_fired"] / max(1, c["root_tested"]), "root_tested": c["root_tested"], "root_fired": c["root_fired"],
        "moves_without_prior": c["unsafe"] / max(1, c["legal"]),
    }
    added = os.path.join(d_iter, "archive.json")
    if not os.path.exists(added):
        counted = arc.add(i, d, files)
        arc.save()
        write_json(added, {"added": counted, "summary": arc.summary()})
    rep["archive"] = json.load(open(added))
    by_pieces = os.path.join(d_iter, "pieces.json")
    if not os.path.exists(by_pieces):
        write_json(by_pieces, pieces.report(files, arc.entries, i, cfg["window"], cfg["class_shares"], cfg["max_depth_e"], cfg["processes"]))
    rep["pieces"] = json.load(open(by_pieces))
    rep["seconds_digest"] = time.time() - t0

    # ---- the network: scores on the new rows before they are trained on, drift, training
    t0 = time.time()
    device = gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    w = losses_of(cfg)
    net, ck = load_net(net_path, device)
    tr = train.Trainer(net, device, lr=cfg["lr"])
    tr.restore(ck)
    tr.set_lr(cfg["lr"])
    starts = fixed_starts(run)
    if starts:
        rep["prior_at_starts"] = {"before": royals.prior_at_starts(net, device, *starts)}
    idx = np.sort(np.random.default_rng(i).choice(len(block), min(cfg["unseen_rows"], len(block)), replace=False))
    real = E.has_real_result(block.take(idx)[0]["end"])
    rep["unseen"] = train.clean(train.evaluate(net, device, block, idx, w, real_results=real))
    window_iters = [k for k in range(max(1, i - cfg["window"] + 1), i + 1) if os.path.exists(os.path.join(iteration_dir(run, series, k), "rows", "done"))]
    blocks = {k: (block if k == i else rows.Block(os.path.join(iteration_dir(run, series, k), "rows"))) for k in window_iters}
    rep["drift"] = report.drift(net, device, [(i - k, b) for k, b in sorted(blocks.items(), reverse=True)], seed=i)
    window, stage_a_share = window_of(run, cfg, blocks)
    rep["window"] = {"iterations": window_iters, "selfplay_rows": int(sum(len(b) for b in blocks.values())), "stage_a_share": stage_a_share}
    out_net = os.path.join(d_iter, "net.pt")
    if not os.path.exists(out_net):
        running = train_on(tr, window, cfg, w, steps, cfg["seed"] + i, device, lambda text: say(run, "%s %d: %s" % (series, i, text)))
        torch.save(tr.checkpoint({"iteration": i, "train_loss": running}), out_net + ".tmp")
        os.replace(out_net + ".tmp", out_net)
        rep["train"] = {"steps": steps, "loss": running}
    else:
        net.load_state_dict(torch.load(out_net, map_location="cpu", weights_only=False)["state"], strict=False)
    if starts:
        rep["prior_at_starts"]["after"] = royals.prior_at_starts(net, device, *starts)
    rep["seconds_network"] = time.time() - t0
    rep["seconds"] = time.time() - t_start
    del net, tr
    torch.cuda.empty_cache()

    # ---- tripwires
    # a network put in by the schedule (a change of size) begins the series of the policy alone anew for T6
    put_in = [int(k) for k in schedule(run, series).get("network", {}) if int(k) <= i]
    rep["network_since"] = max(put_in) if put_in else None
    trip = report.tripwires(rep, history, reference, rep["network_since"])
    rep["tripwires"] = {k: {"fired": bool(f), "text": text} for k, (f, text) in trip.items()}
    rep["far_from_the_end"] = report.far_from_the_end(rep, history, *floor_of(run, series, i))
    rep["reported"] = report.reported(rep, history, reference)
    rep["reported"]["value far from the end"] = rep["far_from_the_end"]["text"]
    # the opening of self-play next to the repetitions (ordered on 2026-12-31; az/REPORT_restart.md, 29 and 30)
    import looks
    o = looks.opening_of_iteration(files, processes=cfg["processes"])
    if o and o["episodes"]:
        rep["opening_positions"] = o
        rep["reported"]["the opening"] = "episodes from the initial position: %d; at ply %d in %d different positions of %d (the most frequent %d); ended by repetition %d (%.1f %%)%s" % (
            o["episodes"], o["ply"], o["different"], o["reached"], o["most_frequent"], o["by_repetition"], 100 * o["by_repetition"] / o["episodes"],
            "; opened with %s" % json.dumps(rep["opening"]) if rep.get("opening") else "")
    write_json(os.path.join(d_iter, "report.json"), rep)
    say(run, "%s %d: %s" % (series, i, summary_line(rep)))
    fired = [k for k, (f, _t) in trip.items() if f]
    for k, (f, text) in trip.items():
        say(run, "  %s%s: %s" % (k, " FIRED" if f else "", text))
    for text in list(rep["reported"].values()) + pieces.lines(rep["pieces"]):
        say(run, "  reported: " + text)
    return fired if armed else []


def pieces_main(a):
    """The report by the number of pieces (tkaz.pieces) for iterations of a series that have none yet and
    for the baseline's reference episodes; prints the classes side by side. CPU."""
    run, cfg = a.run, config(a.run)
    arc = A.Archive(os.path.join(run, a.series, "archive"), cfg["max_depth_m"], cfg["max_depth_e"], window=cfg["window"])
    columns = {}
    ref = os.path.join(run, "reference", "pieces.json")
    if not os.path.exists(ref):
        seed = A.Archive(os.path.join(run, "archive_seed"), cfg["max_depth_m"], cfg["max_depth_e"], window=cfg["window"])
        write_json(ref, pieces.report(sorted(glob.glob(os.path.join(run, "reference", "games", "g-*.tkg"))), seed.entries, 1, cfg["window"],
                                      cfg["class_shares"], cfg["max_depth_e"], cfg["processes"]))
    columns["baseline"] = json.load(open(ref))
    first, last = (int(x) for x in a.iterations.split("-"))
    for i in range(first, last + 1):
        d_iter = iteration_dir(run, a.series, i)
        path = os.path.join(d_iter, "pieces.json")
        if not os.path.exists(path):
            if not os.path.exists(os.path.join(d_iter, "archive.json")):
                continue
            write_json(path, pieces.report(sorted(glob.glob(os.path.join(d_iter, "games", "g-*.tkg"))), arc.entries, i, cfg["window"],
                                           cfg["class_shares"], cfg["max_depth_e"], cfg["processes"]))
        columns[str(i)] = json.load(open(path))
    f = lambda x, d=0: "-" if x is None else ("%." + str(d) + "f") % x
    pc = lambda x: "-" if x is None else "%.0f %%" % (100 * x)
    names = list(columns)
    tables = [("Rows of the endgame: share of the rows, of them in cut episodes", lambda r, c: "%s, %s" % (pc(r["endgame_rows"][c]["share"]), pc(r["endgame_rows"][c]["cut"]))),
              ("All rows: share, of them in cut episodes", lambda r, c: "%s, %s" % (pc(r["rows"][c]["share"]), pc(r["rows"][c]["cut"]))),
              ("E episodes by the pieces at their start: share, cut, ended without a winner, mean plies",
               lambda r, c: "%s, %s, %s, %s" % (pc(r["e_episodes"][c]["share"]), pc(r["e_episodes"][c]["cut"]), pc(r["e_episodes"][c]["no_winner"]), f(r["e_episodes"][c]["mean_plies"]))),
              ("E starts the archive offered: share of the entries, of the draws, mean depth of the chain, at the depth limit, from games of the baseline",
               lambda r, c: (lambda x: "%s, %s, %s, %s, %s" % (pc(x["share"]), pc(x["share_of_draws"]), f(x["e_depth_mean"], 2), pc(x["at_the_depth_limit"]), pc(x["from_baseline_games"])))(r["archive_e"]["drawn_from"][c])),
              ("E entries the iteration added: number, share, mean depth of the chain, median plies since the royal fell",
               lambda r, c: (lambda x: "%d, %s, %s, %s" % (x["n"], pc(x["share"]), f(x["e_depth_mean"], 2), f(x["since_royal_median"])))(r["archive_e"]["added"][c]))]
    for title, cell in tables:
        print("\n%s\n\n| Pieces on the board | %s |\n| --- |%s" % (title, " | ".join(names), " --- |" * len(names)))
        for c, cls in enumerate(pieces.NAMES):
            print("| %s | %s |" % (cls, " | ".join(cell(columns[n], c) for n in names)))


def summary_line(rep):
    f = report.fmt
    ep = rep["episodes"]
    fr, ps = rep["free_royal"], rep.get("prior_at_starts", {}).get("after")
    parts = ["%d plies in %.0f min" % (rep["plies"], rep["selfplay"]["seconds"] / 60),
             "E real %s" % f(ep.get("E", {}).get("real_result")), "T4 %s" % f(rep["t4"]["share"]),
             "free royal taken by the search %d of %d, by rule in %d" % (fr["taken"], fr["positions"], rep["audit"]["all"]["free_royal_by_rule_positions"]),
             "in %d full searches the prior on the capture %s, the target %s" % (fr["searches_with_detail"], f(fr["prior_on_capture"]), f(fr["target_on_capture"])),
             "prior on the capture at the fixed starts %s (open %s)" % ((f(ps["prior_on_capture"]), f(ps["open_prior_on_capture"])) if ps else ("-", "-")),
             "winning capture taken %s" % f(rep["audit"]["all"]["winning_capture_taken"]),
             "unseen value %s / const %s" % (f(rep["unseen"]["loss_value"], 4), f(rep["unseen"]["value_constant"], 4)),
             "AUC<=64 value %s material %s" % (f(rep["real"]["all"].get("auc_value_64")), f(rep["real"]["all"].get("auc_material_64"))),
             "policy alone %.1f %%" % (100 * rep["policy_match"]["score"]),
             "outside top16: sampled %s, policy %s" % (f(rep["search"]["sampled_moves_outside_top16"]), f(rep["search"]["improved_policy_outside_top16"]))]
    if rep.get("leads"):
        parts.append("leads lost %d of %d%s" % (rep["leads"]["lost"], rep["leads"]["leads"], ", with the bonus for the nearer win" if rep.get("near") else ""))
    return "; ".join(parts)


def iterate_main(a):
    run, cfg = a.run, config(a.run)
    for i in range(a.first, a.last + 1):
        if os.path.exists(os.path.join(iteration_dir(run, a.series, i), "report.json")) and os.path.exists(os.path.join(iteration_dir(run, a.series, i), "net.pt")):
            continue
        fired = run_iteration(run, cfg, a.series, i, a.plies or cfg["plies"], a.steps or cfg["steps"], armed=not a.unarmed)
        if fired:
            say(run, "%s %d: stopped by %s" % (a.series, i, ", ".join(fired)))
            return 3
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("baseline", "reference", "exit", "iterate", "checkpoint", "pieces", "strength"):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        if name == "reference":
            p.add_argument("--plies", type=int, default=1000000)
            p.add_argument("--threads", type=int, default=56)
        if name == "exit":
            p.add_argument("--net", default=None)
            p.add_argument("--name", default="exit", help="the folder of the test in the run")
            p.add_argument("--plies", type=int, default=None, help="of self-play in the sample (default: exit_plies of the configuration)")
        if name in ("iterate", "checkpoint", "pieces", "strength"):
            p.add_argument("--series", default="iter")
        if name == "pieces":
            p.add_argument("--iterations", default="1-12", help="first-last")
        if name == "iterate":
            p.add_argument("--first", type=int, required=True)
            p.add_argument("--last", type=int, required=True)
            p.add_argument("--plies", type=int, default=None)
            p.add_argument("--steps", type=int, default=None)
            p.add_argument("--unarmed", action="store_true", help="report the tripwires but do not stop (the throwaway iterations)")
        if name == "checkpoint":
            p.add_argument("--iteration", type=int, required=True)
            p.add_argument("--no-weight", action="store_true", help="leave the weight of the policy target as it is")
            p.add_argument("--no-play-outs", action="store_true", help="without the play-outs of the free royal and of positions near the end")
        if name == "strength":
            p.add_argument("--iteration", type=int, required=True)
            p.add_argument("--games", type=int, default=100)
            p.add_argument("--stop-below", type=float, default=0.35)
            p.add_argument("--against", type=int, default=None, help="the iteration whose network is the opponent (default: the network of stage A)")
    a = ap.parse_args()
    a.run = os.path.abspath(a.run)
    return {"baseline": baseline_main, "reference": reference_main, "exit": exit_main, "iterate": iterate_main, "checkpoint": checkpoint_main,
            "pieces": pieces_main, "strength": strength_main}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
