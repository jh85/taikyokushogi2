#!/usr/bin/env python3
"""The daily checkpoint of a series (docs/az_training_v0.3.md, 6.2, as of 2026-12-14).

    P="CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/checkpoint.py"
    $P run --run RUN --series iter2 --iteration 24 --previous 12 [--games 200] [--stage-a] [--publish]
    .venv/bin/python az/python/checkpoint.py report --run RUN --series iter2 --iteration 24

1. `--games` games of the search with the network of the iteration against the search with the network
   of the previous checkpoint: the measure of progress. Alongside, on the same server: 50 games against
   the baseline as the check against collapse, and with --stage-a the match against the network of
   stage A, the fixed yardstick.
2. From the records of the first match: where the games are won (where.py) and the royal audit of the
   two networks.
3. The weight of the policy target for the iterations that follow, by the rule of 4.2.
4. Finishing: from positions of the iteration that the search values at 0.90 or more for a side, the
   search and the baseline as the side ahead against the baseline as the defender. Condition (2') of
   3.3 reads this.
   The same on the fixed set (since 2026-12-16): the 400 positions of iteration 12, at every checkpoint,
   so that only the side ahead changes. This is the guard against a network that cannot finish: if
   condition (2') does not hold on the fixed set, `run` ends with exit code 3 and the run stops.
5. Games that do not end (since 2026-12-16), from the records of the first match: the games at the
   move limit, the games with a lead that holds and the plies from the lead to the win, and the
   positions in which a royal can be taken (the prior on the capture, whether the search looks at it).
   Where the series plays with the bonus for the nearer win (the schedule's "near", since 2026-12-17) the
   matches are played with it on both sides, each network with its own head over the plies to the end; the
   finishing tests of 4 stay without it and are played once more with it, as a reported number; and the
   leads lost in the first match are a guard: above LEADS_LOST of the first leads `run` ends with exit
   code 3.
6. The iterations since the previous checkpoint, side by side, from their reports.

Writes ITER/checkpoint2/result.json and az/checkpoints/SERIES_ITER.md; with --publish the latter is
committed and pushed. Every part is kept as it is done, so a checkpoint that was interrupted goes on
where it stopped.
"""
import argparse
import glob
import json
import math
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import loop  # noqa: E402
from tkaz import episodes as E  # noqa: E402
from tkaz import selfplay as sp  # noqa: E402

BASELINE_GAMES = 50
FIXED = "finish"        # the folder in RUN/probe/endings with the fixed set of the finishing test: 400 positions of iteration 12
# The guard on leads lost in a match played with the bonus for the nearer win: of the games in which a side
# comes to a first lead (the mean value over 200 plies 0.9 or more), the share it loses. Named on 2026-12-17
# before the first such match: without the bonus 1 of 150, 1 of 164 and 2 of 151 in the three matches.
LEADS_LOST = 0.03
# Since 2026-12-31 the guard counts over the last two checkpoints together and needs at least this many first
# leads in them: at 3 % one match of 100 games fires on 2 lost leads whenever fewer than 67 games have a lead.
LEADS_LEAST = 100


def paths(run, series, iteration):
    d_iter = loop.iteration_dir(run, series, iteration)
    out = os.path.join(d_iter, "checkpoint2")
    os.makedirs(out, exist_ok=True)
    return d_iter, out, os.path.join(out, "result.json")


def openings_part(run, cfg, out, name, games):
    openings = sp.make_openings(os.path.join(run, "openings.txt"), seed=cfg["seed"])
    part = os.path.join(out, "openings_%s.txt" % name)
    with open(part, "w") as f:
        f.write("".join([line for line in open(openings) if not line.startswith("#")][:games]))
    return part


def weight_evidence_path(run, series):
    return os.path.join(run, series, "target_weight_evidence.json")


def weight_by_the_rule(run, series, entry):
    """Adds one measurement of the weight to the evidence of the series and applies the rule of 4.2 to the
    measurements since the weight last changed (or since the network changed its size). entry: iteration,
    network, weight_in_use, in_use_less {weight: [difference, standard error]}. Returns (weight, pooled)."""
    import probe
    path = weight_evidence_path(run, series)
    evidence = json.load(open(path)) if os.path.exists(path) else []
    evidence = [e for e in evidence if "reset" in e or (e["iteration"], e.get("network")) != (entry["iteration"], entry.get("network"))] + [entry]
    since = []
    for e in evidence:
        since = [] if "reset" in e else since + [e]
    current = entry["weight_in_use"]
    since = [e for e in since if e["weight_in_use"] == current]
    weight, pooled = probe.pool_weight([{float(w): tuple(v) for w, v in e["in_use_less"].items()} for e in since], current)
    if weight != current:
        evidence.append({"reset": "the weight changes from %s to %s after iteration %d" % (current, weight, entry["iteration"])})
    loop.write_json(path, evidence)
    return weight, {str(w): list(v) for w, v in pooled.items()}, [e["iteration"] for e in since]


def run_main(a):
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    d_iter, out, result_path = paths(run, a.series, a.iteration)
    net = os.path.join(d_iter, "net.pt")
    previous = os.path.join(loop.iteration_dir(run, a.series, a.previous), "net.pt")
    result = json.load(open(result_path)) if os.path.exists(result_path) else {"series": a.series, "iteration": a.iteration, "network": net}
    save = lambda: loop.write_json(result_path, result)

    # ---- 1. the matches, on one server
    matches = {"previous": ("net:0", "net:1", a.games), "baseline": ("net:0", "baseline", a.baseline_games)}
    if a.stage_a:
        matches["stage_a"] = ("net:0", "net:2", a.stage_a_games or a.games)
    todo = [n for n in matches if n not in result]
    if todo:
        networks = {0: net, 1: previous}
        if a.stage_a:
            networks[2] = loop.stage_a_net(run)
        # the bonus for the nearer win is part of how the agents play once self-play has it: both sides, each
        # network with its own head (fitted on the rows up to its own iteration; a network from outside the
        # series on those up to this one)
        near = None if a.no_near else loop.near_of(run, a.series, a.iteration)
        extra = []
        if near:
            from tkaz import gpu
            loop.needs_bonus()
            device, heads = gpu.require_one_gpu(), {}
            for k, upto, label in ((0, a.iteration, "network"), (1, a.previous, "previous"), (2, a.iteration, "stage_a")):
                if k in networks:
                    networks[k], heads[label] = loop.near_net(run, a.series, networks[k], upto, cfg, lambda text: loop.say(run, "checkpoint %s %d: %s" % (a.series, a.iteration, text)), device)
            import torch
            torch.cuda.empty_cache()
            extra = loop.near_options(near)
            result["near"] = dict(near, heads=heads)
            save()
        # repetition in the tree is part of how the agents play once self-play has it: both sides
        repetition = loop.repetition_of(run, a.series, a.iteration)
        extra = extra + loop.repetition_options(repetition)
        result["repetition"] = repetition
        save()
        import time
        t0 = time.time()
        with sp.Server(networks, os.path.join(out, "server.log")) as server:
            procs = {n: sp.match(server, matches[n][0], matches[n][1], openings_part(run, cfg, out, n, matches[n][2]), out, n, threads=10, slots=20,
                                 seed=cfg["seed"], limit=cfg["match_limit"], wait=False, extra=extra) for n in todo}
            for n, p in procs.items():
                if p.wait() != 0:
                    raise RuntimeError("the match %s failed (see %s)" % (n, os.path.join(out, n + ".log")))
                result[n] = {"score": sp.finish_match(out, n), "games": matches[n][2]}
                if n == "previous":
                    result[n].update(iteration=a.previous, network=previous)
                save()
        result["minutes_of_matches"] = (time.time() - t0) / 60
        save()
    for n in matches:
        s = result[n]["score"]
        loop.say(run, "checkpoint %s %d: against %s %d won, %d without a winner, %d lost of %d: %.1f %% ± %.1f" % (
            a.series, a.iteration, {"previous": "the network of iteration %d" % a.previous, "baseline": "the baseline", "stage_a": "the network of stage A"}[n],
            s["wins"], s["none"], s["losses"], s["games"], 100 * s["score"], 100 * s["standard_error"]))

    # ---- 2. where the games are won, and the audit of the two networks
    if "where" not in result:
        import where
        result["where"] = {n: where.summary(where.games_of(os.path.join(out, n))) for n in matches if n != "baseline"}
        save()
    if "audit" not in result:
        d = E.digest(sorted(glob.glob(os.path.join(out, "previous-*.tkg"))), os.path.join(out, "digest_previous"), every=0, capture_every=4, processes=cfg["processes"])
        result["audit"] = {"network": E.audit_summary(d["audit"], d["regret"], agent=0), "previous": E.audit_summary(d["audit"], d["regret"], agent=1)}
        save()

    # ---- 3. the weight of the policy target
    if not a.no_weight and "target_weight" not in result:
        w_out = os.path.join(out, "weight")
        loop.run_probe("probe.py", ["weight", "--run", run, "--net", net, "--records", os.path.join(d_iter, "games", "g-*.tkg"), "--out", w_out,
                                    "--current", str(loop.target_weight(run, a.series, cfg))], os.path.join(out, "weight.log"))
        w = json.load(open(os.path.join(w_out, "weight.json")))
        # the rule: the measurements of the checkpoints since the last change, taken together
        w["weight_alone"] = w["weight"]
        w["weight"], w["pooled"], w["pooled_over"] = weight_by_the_rule(run, a.series, {
            "iteration": a.iteration, "network": net, "weight_in_use": w["weight_in_use"], "in_use_less": w["in_use_less"]})
        result["target_weight"] = w
        save()
        if w["weight"] != w["weight_in_use"]:
            loop.write_json(os.path.join(run, a.series, "target_weight.json"), {"weight": w["weight"], "measured_at_iteration": a.iteration, "network": net})
        loop.say(run, "checkpoint %s %d: the weight of the policy target from here on: %s (in use %s; over the checkpoints %s together: %s)" % (
            a.series, a.iteration, w["weight"], w["weight_in_use"], ", ".join(str(i) for i in w["pooled_over"]),
            "; ".join("%s loses %.4f ± %.4f less" % (k, v[0], v[1]) for k, v in w["pooled"].items())))

    # ---- 4. finishing against the baseline as the defender
    if not a.no_finish and "finishing" not in result:
        import endings
        name = "finish_%s_%04d" % (a.series, a.iteration)
        log = os.path.join(out, "finish.log")
        if not os.path.exists(os.path.join(run, "probe", "endings", name, "positions.json")):
            loop.run_probe("endings.py", ["leads", "--run", run, "--series", a.series, "--iteration", str(a.iteration), "--name", name,
                                          "--positions", str(a.finish_positions)], log)
        loop.run_probe("endings.py", ["finish", "--run", run, "--name", name, "--net", net, "--arms", "search_baseline,baseline_baseline"], log)
        result["finishing"] = endings.finish_summary(run, name)
        save()
        c = result["finishing"]["search_less_baseline_against_the_baseline"][1024]
        loop.say(run, "checkpoint %s %d: from positions the search calls won, against the baseline as the defender the search wins %.1f %% within 1,024 plies, the baseline %.1f %%: "
                      "%+.1f ± %.1f points; condition (2') %s" % (a.series, a.iteration, 100 * c["search"], 100 * c["baseline"], 100 * c["difference"], 100 * c["standard_error"],
                                                                 "holds" if result["finishing"]["condition_2"] else "does not hold"))

    # ---- 4b. the same on the fixed set: the guard against a network that cannot finish
    fixed = os.path.join(run, "probe", "endings", a.fixed)
    if not a.no_finish and "finishing_fixed" not in result and os.path.exists(os.path.join(fixed, "positions.json")):
        import endings
        name = "finish_fixed_%s_%04d" % (a.series, a.iteration)
        d = endings.out_dir(run, name)
        # the positions, and the baseline's own play-outs from them: played once, the same at every checkpoint
        for n in ("positions.json", "baseline_baseline.csv"):
            if not os.path.exists(os.path.join(d, n)) and os.path.exists(os.path.join(fixed, n)):
                shutil.copy(os.path.join(fixed, n), os.path.join(d, n))
        loop.run_probe("endings.py", ["finish", "--run", run, "--name", name, "--net", net, "--arms", "search_baseline,baseline_baseline"], os.path.join(out, "finish.log"))
        result["finishing_fixed"] = dict(endings.finish_summary(run, name), positions_of_iteration=json.load(open(os.path.join(d, "positions.json")))["iteration"])
        save()
        c = result["finishing_fixed"]["search_less_baseline_against_the_baseline"][1024]
        loop.say(run, "checkpoint %s %d: from the fixed positions (of iteration %d) the search wins %.1f %% within 1,024 plies against the baseline as the defender, the baseline %.1f %%: "
                      "%+.1f ± %.1f points; condition (2') %s" % (a.series, a.iteration, result["finishing_fixed"]["positions_of_iteration"], 100 * c["search"], 100 * c["baseline"],
                                                                 100 * c["difference"], 100 * c["standard_error"], "holds" if result["finishing_fixed"]["condition_2"] else "does not hold"))

    # ---- 4c. with the bonus for the nearer win, where the series plays with it: both sets once more, reported
    if not a.no_finish and result.get("near") and "finishing_near" not in result and "finishing" in result:
        import left
        near, net_near = result["near"], left.near_file(net)
        sets = ["finish_%s_%04d" % (a.series, a.iteration)] + (["finish_fixed_%s_%04d" % (a.series, a.iteration)] if "finishing_fixed" in result else [])
        for name in sets:
            loop.run_probe("left.py", ["finish", "--run", run, "--series", a.series, "--net", str(a.iteration), "--net-file", net_near, "--set", name, "--arm", "left",
                                       "--slope", str(near["slope"]), "--cap", str(near["cap"]), "--threshold", str(near["threshold"])], os.path.join(out, "finish.log"))
        result["finishing_near"] = {name: finishing_near(left.finish_summary(run, [name])) for name in sets}
        save()
        for name, x in result["finishing_near"].items():
            loop.say(run, "checkpoint %s %d: %s with the bonus for the nearer win: the search wins %.1f %% within 1,024 plies, %+.1f ± %.1f points against the search without it, %+.1f ± %.1f against the baseline; loses %d" % (
                a.series, a.iteration, name, 100 * x["within_1024"], 100 * x["less_search"][0], 100 * x["less_search"][1], 100 * x["less_baseline"][0], 100 * x["less_baseline"][1], x["lost"]))

    # ---- 5. games that do not end, from the records of the first match
    if "limit" not in result:
        result["limit"] = games_that_do_not_end(os.path.join(out, "previous"))
        save()
    x = result["limit"]
    if x.get("leads_lost"):
        ll = x["leads_lost"]
        loop.say(run, "checkpoint %s %d: a first lead in %d of %d games against the network of iteration %d: the side ahead wins %d, loses %d, %d without a winner%s" % (
            a.series, a.iteration, ll["leads"], ll["games"], a.previous, ll["won"], ll["lost"], ll["no_winner"],
            "; played with the bonus for the nearer win, the guard stops the run above %.0f %% lost over the last two checkpoints together (at least %d first leads)" % (100 * LEADS_LOST, LEADS_LEAST) if result.get("near") else ""))
    if x.get("no_winner"):
        nw = x["no_winner"]
        loop.say(run, "checkpoint %s %d: %d of %d games against the network of iteration %d have no winner; %d of them are led at 0.9 or more at the end (%s)" % (
            a.series, a.iteration, nw["no_winner"], nw["games"], a.previous, nw["led_at_the_end"], "; ".join("%s: %d of %d" % (k, v[1], v[0]) for k, v in sorted(nw["ends"].items())) or "none"))
    loop.say(run, "checkpoint %s %d: %d of %d games against the network of iteration %d are at the move limit; a lead that holds in %d, won in %d, lost in %d; plies from the lead to the win %s" % (
        a.series, a.iteration, x["at_the_limit"], x["games"], a.previous, x["leads"]["with_a_lead"], x["leads"].get("won", 0), x["leads"].get("lost", 0),
        quartiles(x["leads"].get("plies_to_the_win"))))

    # ---- 5b. a royal that can be taken, in the self-play of the period: what follows when it is taken and when not (2026-12-20)
    import limit
    if "taken" not in result:
        iterations = list(range(a.previous + 1, a.iteration + 1))
        t = limit.taken_of(limit.taken_files(run, a.series, iterations))
        result["taken"] = dict(limit.taken_numbers(t), iterations=[iterations[0], iterations[-1]])
        save()
    x = result["taken"]["room"]["classes"]
    loop.say(run, "checkpoint %s %d: a royal that can be taken in self-play of iterations %d to %d, %d positions the search decides, taken in %.1f %%; the first of every episode with %d plies left or more, "
                  "won when taken less when not: %s" % (a.series, a.iteration, *result["taken"]["iterations"], result["taken"]["all"]["positions"], 100 * (result["taken"]["all"]["took"] or 0), limit.TAKEN_ROOM,
                                                         "; ".join("%s %+.1f ± %.1f" % (name, 100 * c["first"]["won_taken_less_not"][0], 100 * c["first"]["won_taken_less_not"][1])
                                                                   for name, c in x.items() if "won_taken_less_not" in c["first"])))

    if "by_repetition" not in result:
        try:
            result["by_repetition"] = {n: by_repetition(os.path.join(out, n)) for n in matches if n != "baseline"}
            save()
        except Exception as e:                                  # a look at the records: it does not stop a checkpoint
            loop.say(run, "checkpoint %s %d: the games by repetition could not be read (%s)" % (a.series, a.iteration, e))

    # ---- 6. the report
    path = write_report(run, a.series, a.iteration)
    loop.say(run, "checkpoint %s %d: report in %s" % (a.series, a.iteration, path))
    if a.publish:
        publish(run, path, "az: checkpoint of series %s after iteration %d" % (a.series, a.iteration))
    reason = stop_reason(result)
    if reason:
        loop.say(run, "checkpoint %s %d: %s" % (a.series, a.iteration, reason))
        return 3
    return 0


def by_repetition(prefix):
    """The games of a match (record files PREFIX-*.tkg) that end by repetition: who completes the fourth
    occurrence (agent 0 is the network of the checkpoint), at which value of its search at that ply, and the
    mean of each side's own last 20 searches, each for itself (az/REPORT_restart.md, 28.4)."""
    import numpy as np
    from tkaz import records
    games, out = 0, []
    for path in sorted(glob.glob(prefix + "-*.tkg")):
        for g in records.read_games(path):
            games += 1
            h, n = g.header, g.moves
            if records.END_NAMES[int(h["end"])] != "repetition" or n < 4:
                continue
            sente_moves = ((n - 1) % 2 == 0) == (g.start_sfen.split()[1] == "b")
            sa = int(h["sente_agent"])
            p = g.plies[:n]
            v = p["mix"][:, 0].astype(float) - p["mix"][:, 2].astype(float)
            out.append({"job": int(h["job"]), "plies": n, "completed_by": sa if sente_moves else 1 - sa, "value_at_the_ply": float(v[n - 1]),
                        "completer_value": float(np.mean(v[n - 1::-2][:20])), "other_value": float(np.mean(v[n - 2::-2][:20]))})
    return {"games": games, "list": sorted(out, key=lambda m: m["plies"])}


def leads_lost_together(result, before=None):
    """The guard on leads lost (2026-12-31): the first leads and those lost in the match of this checkpoint and
    of the checkpoint before it together, if that one was played with the bonus too: (lost, leads, checkpoints counted)."""
    ll = result.get("limit", {}).get("leads_lost") if result.get("near") else None
    if not ll:
        return 0, 0, 0
    lost, leads, n = ll["lost"], ll["leads"], 1
    lb = (before or {}).get("limit", {}).get("leads_lost") if (before or {}).get("near") else None
    if lb:
        lost, leads, n = lost + lb["lost"], leads + lb["leads"], 2
    return lost, leads, n


def stop_reason(result, before=None):
    """Why a run stops on this checkpoint by what the checkpoint itself measures, or None: condition (2') on
    the fixed set of the finishing test (2026-12-16), and the leads lost in the matches played with the bonus,
    over this checkpoint and the one before (`before`, its result) together. The match below 45 % is read by days.py."""
    fixed = result.get("finishing_fixed")
    if fixed and not fixed["condition_2"]:
        c = {int(k): v for k, v in fixed["search_less_baseline_against_the_baseline"].items()}[1024]
        return "condition (2') does not hold on the fixed positions of the finishing test: within 1,024 plies the search wins %.1f %%, the baseline %.1f %% (%+.1f ± %.1f points)" % (
            100 * c["search"], 100 * c["baseline"], 100 * c["difference"], 100 * c["standard_error"])
    lost, leads, n = leads_lost_together(result, before)
    if leads >= LEADS_LEAST and lost > LEADS_LOST * leads:
        return "leads lost in the matches played with the bonus for the nearer win, the last %d checkpoints together: %d of %d first leads (%.1f %%), above %.0f %%" % (
            n, lost, leads, 100 * lost / leads, 100 * LEADS_LOST)
    return None


def finishing_near(s):
    """From left.finish_summary of one set: the search with the bonus as the side ahead against the baseline as the
    defender, next to the search without it and the baseline (the checkpoint's own runs of the set)."""
    arm = s["arms"]["left"]["all"]
    d = lambda other: [s["differences"]["left less " + other]["all"]["1024"][k] for k in ("difference", "standard_error")]
    return {"positions": arm["positions"], "wins": arm["wins"], "within_1024": arm["within"]["1024"], "within_512": arm["within"]["512"], "cut": arm["cut"],
            "lost": int(round(arm["loses"] * arm["positions"])), "no_winner": int(round(arm["no_winner"] * arm["positions"])), "plies_of_wins": arm["plies_of_wins"],
            "search_within_1024": s["arms"]["search"]["all"]["within"]["1024"], "baseline_within_1024": s["arms"]["baseline"]["all"]["within"]["1024"],
            "less_search": d("search"), "less_baseline": d("baseline")}


def games_that_do_not_end(prefix, processes=24):
    """From the records of a match (PREFIX-*.tkg; agent a is the network of the checkpoint): the games at the
    move limit and what they are, the games with a lead that holds and the plies from the lead to the win
    (limit.py games), and the positions in which the mover can take a royal, for each of the two networks
    in decided positions and in the others (limit.py captures). No GPU."""
    import limit
    games = limit.games_of(prefix, processes)
    s = limit.games_summary(games)
    out = {"games": s["games"], "at_the_limit": s["at_the_limit"], "ends": s["ends"],
           "kinds": {k: v["games"] for k, v in s.get("kinds", {}).items()}, "pieces": s.get("pieces"), "leads": limit.leads_summary(games)}
    led = [g for g in games if g.get("lead_from") is not None]
    # the score of the network if a game at the move limit with a lead that holds counted for the side ahead
    at_limit_led = lambda g: g["won_by"] < 0 and g["end"] == "move-limit" and g.get("lead_side") is not None
    out["score_if_leads_count"] = sum(1.0 if g["won_by"] == 0 or (at_limit_led(g) and g["lead_side"] == 0) else 0.0 if g["won_by"] == 1 or at_limit_led(g) else 0.5
                                      for g in games) / max(1, len(games))
    out["at_the_limit_with_a_lead"] = sum(1 for g in led if g["end"] == "move-limit")
    out["leads_lost"] = limit.leads_lost(games)
    out["no_winner"] = limit.no_winner(games)
    c = limit.captures_of(sorted(glob.glob(prefix + "-*.tkg")), False, processes=processes)
    keep = ("positions", "games", "by_rule", "by_rule_took", "searched", "took", "prior", "first_by_prior", "among_the_16_by_prior", "looked_at", "took_when_looked_at",
            "q_capture_less_other", "all_values_high", "took_when_all_high", "target_less_prior")
    out["captures"] = {}
    for agent, name in ((0, "network"), (1, "previous")):
        sel = c[c["group"] == agent]
        out["captures"][name] = {part: {k: v for k, v in limit.captures_summary(x).items() if k in keep} for part, x in (("decided", sel[sel["decided"]]), ("not_decided", sel[~sel["decided"]]))}
    return out


def publish(run, path, message):
    """Commits the report and pushes it. A failure is logged and does not stop the run."""
    try:
        for command in (["git", "add", path], ["git", "commit", "-q", "-m", message, "--", path], ["git", "push", "-q", "origin", "HEAD"]):
            if command[1] == "commit" and subprocess.run(["git", "diff", "--cached", "--quiet", "--", path], cwd=ROOT).returncode == 0:
                continue        # the page is in the repository as it is: a checkpoint that was run again
            r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
            if r.returncode != 0:
                raise RuntimeError("%s: %s" % (" ".join(command[:2]), (r.stderr or r.stdout).strip()))
        loop.say(run, "the report is committed and pushed")
    except Exception as e:      # the checkpoint itself is done; the report stays in the working tree
        loop.say(run, "the report could not be published (%s); it is in %s" % (e, path))


# ---------------------------------------------------------------- the report

def f(x, d=3):
    return "-" if x is None or (isinstance(x, float) and x != x) else ("%." + str(d) + "f") % x


def pct(x, d=0):
    return "-" if x is None else ("%." + str(d) + "f %%") % (100 * x)


def quartiles(x, d=0):
    return "-" if not x else ("%s (%s to %s)" % tuple(("{:,.%df}" % d).format(v) for v in (x[1], x[0], x[2])))


LIMIT_KINDS = [("lead", "Both searches value it at 0.9 or more for one side"), ("thin", "Fewer than 50 pieces, no such lead"),
               ("fought", "50 pieces or more, no such lead, a capture or promotion in the last 1,000 plies"), ("still", "50 pieces or more, no such lead, none in the last 1,000 plies")]


def fixed_history(run, series, iteration):
    """[(iteration, the finishing test on the fixed set)] of the checkpoints of the series up to this one,
    and first the test the fixed set comes from (its own iteration)."""
    out = []
    origin = os.path.join(run, "probe", "endings", FIXED)
    if os.path.exists(os.path.join(origin, "what.json")) and os.path.exists(os.path.join(origin, "search_baseline.csv")):
        import endings
        out.append((json.load(open(os.path.join(origin, "positions.json")))["iteration"], endings.finish_summary(run, FIXED)))
    for d in sorted(glob.glob(os.path.join(run, series, "[0-9]" * 4, "checkpoint2", "result.json"))):
        x = json.load(open(d))
        if x["iteration"] <= iteration and "finishing_fixed" in x and x["iteration"] not in [i for i, _x in out]:
            out.append((x["iteration"], x["finishing_fixed"]))
    return out


def write_report(run, series, iteration, folder=None):
    run = os.path.abspath(run)
    d_iter, out, result_path = paths(run, series, iteration)
    r = json.load(open(result_path))
    prev = r["previous"]["iteration"]
    L = []
    add = L.append
    add("# Checkpoint of series %s after iteration %d" % (series, iteration))
    add("")
    add("Written by `az/python/checkpoint.py` when the checkpoint was done; the numbers are in")
    add("`RUN/%s/%04d/checkpoint2/result.json`. Nothing here is a reading: it is the record." % (series, iteration))
    add("")
    add("## Matches")
    add("")
    add("The search on both sides, 64 simulations a move, the openings with both colours, the rules alone.")
    add("")
    add("| Against | Games | Won | No winner | Lost | Score | Mean plies | Ends |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- |")
    names = {"previous": "the network of iteration %d" % prev, "baseline": "the baseline", "stage_a": "the network of stage A"}
    for n in ("previous", "baseline", "stage_a"):
        if n in r:
            s = r[n]["score"]
            add("| %s | %d | %d | %d | %d | %.1f %% ± %.1f | %s | %s |" % (names[n], s["games"], s["wins"], s["none"], s["losses"], 100 * s["score"], 100 * s["standard_error"],
                                                                 "{:,.0f}".format(s["mean_plies"]), ", ".join("%s %d" % kv for kv in sorted(s["ends"].items()))))
    if "minutes_of_matches" in r:
        add("")
        add("The matches ran side by side on one server and took %.0f minutes." % r["minutes_of_matches"])
    s = r["previous"]["score"]
    add("")
    if s["standard_error"] > 0:
        add("Against the network of iteration %d the score is %.1f %% ± %.1f: %.1f standard errors %s an even score." % (
            prev, 100 * s["score"], 100 * s["standard_error"], abs(s["score"] - 0.5) / s["standard_error"], "above" if s["score"] >= 0.5 else "below"))
    if "repetition" in r:
        add("")
        add("**Repetition in the tree.** %s" % (
            "Both sides of every match search with %s (`REPORT_restart.md`, section 28), as self-play does from the iteration the schedule names; "
            "the baseline does not search. The checkpoints up to iteration 132 were played without it on either side." % (
                {1: "arm A, the claim of a fourth occurrence", 2: "arm B, a position that has occurred before counts as its fourth occurrence"}[r["repetition"]])
            if r["repetition"] else "Neither side of the matches searches with repetition in the tree."))
    else:
        add("")
        add("**Repetition in the tree.** Neither side of the matches searches with it (the checkpoint is from before it was built).")
    for n in ("previous", "stage_a"):
        br = (r.get("by_repetition") or {}).get(n)
        if not br:
            continue
        rows = br["list"]
        mine = [m for m in rows if m["completed_by"] == 0]
        add("")
        add("**Games by repetition against %s:** %d of %d; the network of the checkpoint completes %d of them, the other side %d. "
            "The value is the completing side's own search, for itself: at the ply that completes the fourth occurrence, and the mean of its last 20 searches; "
            "the other side's is the mean of its last 20, for itself." % (names[n], len(rows), br["games"], len(mine), len(rows) - len(mine)))
        if rows:
            add("")
            add("| Game | Plies | Completed by | Its value at that ply | Its last 20 searches | The other side's last 20 |")
            add("| --- | --- | --- | --- | --- | --- |")
            for m in rows:
                add("| %d | %d | %s | %+.2f | %+.2f | %+.2f |" % (m["job"], m["plies"], "the network of the checkpoint" if m["completed_by"] == 0 else "the other side",
                                                                m["value_at_the_ply"], m["completer_value"], m["other_value"]))
            under = [m for m in rows if m["value_at_the_ply"] < 0]
            add("")
            add("Completed at a value under zero: %d of %d; at -0.2 or lower: %d." % (len(under), len(rows), sum(1 for m in rows if m["value_at_the_ply"] <= -0.2)))
    if "where" in r:
        add("")
        add("## Where the games are won")
        add("")
        add("From the records of the matches (`where.py`); a is the network of iteration %d." % iteration)
        add("")
        add("| Match | A royal falls | First royal falls at ply, median (quartiles) | Pieces on the board then | a takes the first royal | After a takes it: a wins, no winner, b wins (games) | After b takes it: b wins, no winner, a wins (games) | Plies from the fall to the end: a took it | b took it | a's score if both converted alike | if both took it equally often |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for n, w in r["where"].items():
            ta, tb = w["after_a_takes_first"], w["after_b_takes_first"]
            share, games = w["a_takes_first"], w["games_with_a_fall"]
            se = math.sqrt(share * (1 - share) / games) if games and share is not None else None
            add("| against %s | %s | %s | %s | %s ± %s of %d | %s, %s, %s (%d) | %s, %s, %s (%d) | %s | %s | %s | %s |" % (
                names[n], pct(w["a_royal_falls"]), quartiles(w["first_fall_ply"]), quartiles(w["pieces_at_fall"]), pct(share, 1), f(100 * se, 1) if se is not None else "-", games,
                pct(ta["taker_wins"]), pct(ta["no_winner"]), pct(ta["taker_loses"]), ta["games"], pct(tb["taker_wins"]), pct(tb["no_winner"]), pct(tb["taker_loses"]), tb["games"],
                quartiles(ta["plies_after"]), quartiles(tb["plies_after"]), pct(w.get("score_if_equal_conversion")), pct(w.get("score_if_equal_first_royal"))))
    if "audit" in r:
        add("")
        add("## The two networks in the match, from the records")
        add("")
        add("| Network | Royals left when all could be kept, per 100,000 plies | Free royals taken where the search decides | Winning captures taken | Mean loss of a capture, pawns |")
        add("| --- | --- | --- | --- | --- |")
        for n, label in (("network", "iteration %d" % iteration), ("previous", "iteration %d" % prev)):
            x = r["audit"][n]
            add("| %s | %.1f | %s of %d | %s of %s | %s |" % (label, 1e5 * x["left_royal_avoidable"], pct(x.get("free_royal_search_taken")), x.get("free_royal_search_positions", 0),
                                                       pct(x["winning_capture_taken"], 1), "{:,}".format(x["winning_capture_positions"]), f(x["mean_regret"])))
    if "finishing" in r:
        fi = r["finishing"]
        add("")
        add("## Finishing, and condition (2′)")
        add("")
        add("%d positions of iteration %d that the search values at %.2f or more for a side (%d of its %s episodes have one), played out with the baseline as the defender, cut after %s plies." % (
            fi["positions"], iteration, fi["value"], fi["episodes_with_a_lead"], "{:,}".format(fi["episodes"]), "{:,}".format(fi["cut"])))
        add("")
        add("| The side ahead | Wins | within 512 plies | within 1,024 | Loses | Cut | Plies of the wins, median (quartiles) |")
        add("| --- | --- | --- | --- | --- | --- | --- |")
        for n in ("search_baseline", "baseline_baseline"):
            x = fi["arms"][n]["all"]
            w = {int(k): v for k, v in x["ahead_wins_within"].items()}
            add("| %s | %s | %s | %s | %s | %s | %s |" % (fi["arms"][n]["ahead"], pct(x["ahead_wins"]), pct(w[512]), pct(w[1024]), pct(x["ahead_loses"]), pct(x["cut"]), quartiles(x["plies_of_wins"])))
        c = {int(k): v for k, v in fi["search_less_baseline_against_the_baseline"].items()}
        add("")
        add("The search less the baseline, position by position: " + "; ".join("within %s plies %+.1f ± %.1f points" % ("{:,}".format(w), 100 * c[w]["difference"], 100 * c[w]["standard_error"]) for w in sorted(c)) + ".")
        add("**Condition (2′)** (within 1,024 plies, not lower by more than two standard errors) **%s.**" % ("holds" if fi["condition_2"] else "does not hold"))
    if "finishing_fixed" in r:
        fi = r["finishing_fixed"]
        add("")
        add("### The fixed set")
        add("")
        add("The same %d positions at every checkpoint (of iteration %d; the baseline's play-outs from them are played once), so that only the side ahead changes. "
            "If condition (2′) does not hold here, the run stops." % (fi["positions"], fi["positions_of_iteration"]))
        add("")
        add("| After iteration | The search wins | within 512 plies | within 1,024 | Loses | Cut | Plies of the wins, median (quartiles) | The baseline within 1,024 | The search less the baseline within 1,024 | Condition (2′) |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for i, x in fixed_history(run, series, iteration):
            arm = x["arms"]["search_baseline"]["all"]
            w = {int(k): v for k, v in arm["ahead_wins_within"].items()}
            c = {int(k): v for k, v in x["search_less_baseline_against_the_baseline"].items()}[1024]
            add("| %d | %s | %s | %s | %s | %s | %s | %s | %+.1f ± %.1f points | %s |" % (
                i, pct(arm["ahead_wins"], 1), pct(w[512], 1), pct(w[1024], 1), pct(arm["ahead_loses"], 1), pct(arm["cut"], 1), quartiles(arm["plies_of_wins"]),
                pct(c["baseline"], 1), 100 * c["difference"], 100 * c["standard_error"], "holds" if x["condition_2"] else "**does not hold**"))
    if "limit" in r:
        x, le = r["limit"], r["limit"]["leads"]
        add("")
        add("## Games that do not end")
        add("")
        add("From the records of the match against the network of iteration %d (`limit.py`). A lead that holds: the mean value of the searches over 200 plies is 0.9 or more for a side "
            "and never again under 0.5 for it. The number of games at the move limit is the measure of whether the side ahead learns to finish." % prev)
        add("")
        add("| Games at the move limit | of them with a lead that holds | Games with a lead that holds | The side ahead wins | loses | No winner | Plies from the lead to the win, median (quartiles) | "
            "Won within 1,000 plies of the lead; 2,000; 4,000 | At the limit: plies since the lead began | The score if a lead at the limit counted as a win |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        if le.get("with_a_lead"):
            add("| **%d of %d** (%s) | %d | %d | %d | %d | %d | %s | %s | %s | %s |" % (
                x["at_the_limit"], x["games"], pct(x["at_the_limit"] / max(1, x["games"]), 1), x["at_the_limit_with_a_lead"], le["with_a_lead"], le["won"], le["lost"], le["no_winner"],
                quartiles(le["plies_to_the_win"]), "; ".join(str(le["won_within"][k]) for k in ("1000", "2000", "4000")), quartiles(le["plies_at_the_limit"]), pct(x["score_if_leads_count"], 1)))
        else:
            add("| **%d of %d** (%s) | 0 | 0 | - | - | - | - | - | - | %s |" % (x["at_the_limit"], x["games"], pct(x["at_the_limit"] / max(1, x["games"]), 1), pct(x["score_if_leads_count"], 1)))
        add("")
        add("What the games at the limit are at their end: " + "; ".join("%s: %d" % (text[0].lower() + text[1:], x["kinds"].get(name, 0)) for name, text in LIMIT_KINDS) + ".")
        nw = x.get("no_winner")
        if nw:
            add("")
            add("**The games without a winner, and how many of them are led at the end**%s. Led at the end: the mean value of the searches over the last 200 plies is 0.9 or more for one side. "
                "Of %d games %d have no winner; **%d of them are led at the end** (%s)%s. In the matches without the bonus it was 29 of 60 games without a winner (200 games, iteration 36 "
                "against 24), 13 of 25 (100 games, the M against iteration 36) and 20 of 38 (100 games, iteration 40 against 36): a remedy that works in whole games brings both numbers down." % (
                    ", in a match played with the bonus for the nearer win on both sides" if r.get("near") else "", nw["games"], nw["no_winner"], nw["led_at_the_end"],
                    "; ".join("%s: %d of %d" % (k.replace("move-limit", "at the move limit").replace("repetition", "by repetition"), v[1], v[0]) for k, v in sorted(nw["ends"].items())) or "none",
                    "; for the network of the checkpoint %d, for the other %d; the side behind has %s pieces" % (nw["by_a"], nw["led_at_the_end"] - nw["by_a"], quartiles(nw["behind_pieces"]))
                    if nw["led_at_the_end"] else ""))
        add("")
        add("**A royal that can be taken.** The positions of the match in which the mover can take a royal; decided: the mover is the side with the lead that holds. "
            "The numbers from the prior on are of the positions the search decides (not the root by its rule).")
        add("")
        add("| Network | Positions (games) | Of them the search decides | Prior on the capture, median (quartiles) | First by prior | Looked at by the search | Taken | The capture less the best other move, median | All moves at 0.9 or more: taken |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for n, label in (("network", "iteration %d" % iteration), ("previous", "iteration %d" % prev)):
            for part, text in (("decided", "decided"), ("not_decided", "not decided")):
                c = x["captures"][n][part]
                if not c.get("searched"):
                    add("| %s, %s | %d | 0 | - | - | - | - | - | - |" % (label, text, c["positions"]))
                    continue
                add("| %s, %s | %d (%d) | %d | %s | %s | %s | %s | %s | %s |" % (
                    label, text, c["positions"], c["games"], c["searched"], "%.2f (%.2f to %.2f)" % (c["prior"][1], c["prior"][0], c["prior"][2]), pct(c["first_by_prior"]),
                    pct(c["looked_at"], 1), pct(c["took"]), "-" if not c.get("q_capture_less_other") else "%+.2f" % c["q_capture_less_other"][1], pct(c.get("took_when_all_high"))))
        p = os.path.join(loop.iteration_dir(run, series, iteration), "report.json")
        starts = json.load(open(p)).get("prior_at_starts", {}).get("after") if os.path.exists(p) else None
        if starts:
            add("")
            add("The prior on the capture of the free royal at the %d fixed starts after this iteration: %s (in the %d open ones %s)." % (
                starts["positions"], f(starts["prior_on_capture"]), starts["open"], f(starts["open_prior_on_capture"])))
    near_reports = []
    for i in range(prev + 1, iteration + 1):
        p = os.path.join(loop.iteration_dir(run, series, i), "report.json")
        if os.path.exists(p):
            near_reports.append(json.load(open(p)))
    if r.get("near") or any(rep.get("near") or rep.get("leads") for rep in near_reports) or r.get("limit", {}).get("leads_lost"):
        add("")
        add("## The bonus for the nearer win, and the leads lost")
        add("")
        with_bonus = [rep["iteration"] for rep in near_reports if rep.get("near")]
        if with_bonus:
            n0 = next(rep["near"] for rep in near_reports if rep.get("near"))
            add("Self-play has played with the bonus **since iteration %d** (%d of the %d iterations since the previous checkpoint): in the choice of the move only, where the root is valued at %s "
                "or more for its mover, %s on the value for a factor of two in the plies to the end by the network's head, at most %s, never against the capture of a royal. "
                "The policy target is built without it; the records keep the nearness of the root moves." % (
                    n0["since"], len(with_bonus), len(near_reports), n0["threshold"], n0["slope"], n0["cap"]))
        else:
            add("Self-play of these iterations was played without the bonus.")
        if r.get("near"):
            add("The matches of this checkpoint are played with the bonus on both sides, each network with its own head.")
        else:
            add("The matches of this checkpoint are played without the bonus.")
        heads = [("iteration %d, in the match" % iteration if k == "network" else "iteration %d, in the match" % prev if k == "previous" else "stage A, in the match", h)
                 for k, h in (r.get("near") or {}).get("heads", {}).items()]
        heads += [("the network that played iteration %d" % rep["iteration"], rep["near"]["head"]) for rep in near_reports if rep.get("near") and rep["near"].get("head")]
        if heads:
            add("")
            add("**The heads over the plies to the end**, each fitted on its frozen network and measured on episodes held out (the numbers of `REPORT_restart.md`, 18.3).")
            add("")
            add("| Head of | Rows, of iterations | Held-out episodes | Pairs it orders right | by the pieces | In decided positions | by the pieces there | The two halves agree | there |")
            add("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
            for label, h in heads:
                d = h.get("decided", {})
                add("| %s | %d, %d to %d | %d | %s | %s | %s | %s | %s | %s |" % (label, h["rows"], h["iterations"][0], h["iterations"][1], h["episodes_held_out"], pct(h["concordance"], 1),
                                                                         pct(h["concordance_pieces"], 1), pct(d.get("concordance"), 1), pct(d.get("concordance_pieces"), 1), f(h["halves_agree"], 2), f(d.get("halves_agree"), 2)))
        ll = r.get("limit", {}).get("leads_lost")
        if ll:
            add("")
            add("**Leads lost in the match** against the network of iteration %d. A first lead: the mean value of the searches over 200 plies is 0.9 or more for a side for the first time, "
                "whether it holds or not. Of %d games %d have one: the side ahead wins %d, **loses %d** (%s), %d have no winner. Without the bonus it was 1 of 150, 1 of 164 and 2 of 151.%s" % (
                    prev, ll["games"], ll["leads"], ll["won"], ll["lost"], pct(ll["rate"], 1), ll["no_winner"],
                    " The guard on matches played with the bonus stops the run above %s of the first leads of the last two checkpoints together, with at least %d of them (since 2026-12-31; until then of one match)." % (pct(LEADS_LOST), LEADS_LEAST) if r.get("near") else ""))
        if any(rep.get("leads") for rep in near_reports):
            add("")
            add("**Leads in self-play.** A lead: the first searched position of an episode valued at 0.9 or more for a side. T9 stops the run when, with the bonus, more than %s of the "
                "leads that have a winner are lost in an iteration with at least %d such leads, or more than %s over four iterations together (since 2026-12-18; until then it counted "
                "among all leads, 1.5 %% and 1.0 %%). Among leads with a winner it was 0.77 %% without the bonus. The count among all leads is reported and has no limit." % (
                    pct(loop.report.T9_ONE, 1), loop.report.T9_LEAST, pct(loop.report.T9_FOUR, 1)))
            add("")
            add("| Iteration | The bonus | Episodes | with a lead | The side ahead wins | loses | of the leads | of those with a winner | Cut at the horizon |")
            add("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
            for rep in near_reports:
                le = rep.get("leads")
                if le:
                    add("| %d | %s | %d | %d | %d | %d | %s | %s | %d (%s) |" % (rep["iteration"], "yes" if rep.get("near") else "no", le["episodes"], le["leads"], le["won"], le["lost"],
                                                                         pct(le["lost"] / max(1, le["leads"]), 2), pct(le["lost"] / max(1, le["won"] + le["lost"]), 2), le["cut"], pct(le["cut"] / max(1, le["leads"]))))
        if r.get("finishing_near"):
            add("")
            add("**Finishing with the bonus.** The finishing tests above are played without the bonus, so that they stay what they were and the guard on the fixed set means what it meant. "
                "The same positions with the bonus, the baseline as the defender:")
            add("")
            add("| Positions | The search with the bonus wins | within 512 plies | within 1,024 | The search without it, within 1,024 | The baseline | With less without | With less the baseline | Loses | Cut at 2,048 | Plies of the wins, median (quartiles) |")
            add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
            for name, x in r["finishing_near"].items():
                add("| %s | %s | %s | %s | %s | %s | %+.1f ± %.1f points | %+.1f ± %.1f points | %d | %s | %s |" % (
                    "the fixed set" if "fixed" in name else "of iteration %d" % iteration, pct(x["wins"], 1), pct(x["within_512"], 1), pct(x["within_1024"], 1), pct(x["search_within_1024"], 1),
                    pct(x["baseline_within_1024"], 1), 100 * x["less_search"][0], 100 * x["less_search"][1], 100 * x["less_baseline"][0], 100 * x["less_baseline"][1], x["lost"], pct(x["cut"], 1),
                    quartiles(x["plies_of_wins"])))
    if "taken" in r:
        import limit
        t = r["taken"]
        add("")
        add("## A royal that can be taken, in self-play: what follows when it is taken and when it is not")
        add("")
        add("From the records of self-play of iterations %d to %d (`limit.py taken`): the positions in which the mover can take a royal and the search decides the move (not played by rule), "
            "%d in all, **taken in %s**. The value is the search's, for the mover; a position at 0.9 or more is decided. Of every episode the first such position in each class of value, so that "
            "the rows of a class are of different episodes; won: the mover wins the episode within its horizon. What is compared is what the search chose and not a trial: where it does not "
            "take, it may have had a better move." % (t["iterations"][0], t["iterations"][1], t["all"]["positions"], "-" if t["all"]["took"] is None else pct(t["all"]["took"], 1)))
        for title, key in (("All such positions", "all"), ("With %d plies or more left to the horizon of the episode, so that it has room to end" % limit.TAKEN_ROOM, "room")):
            add("")
            add("%s (%d, taken in %s):" % (title, t[key]["positions"], "-" if t[key]["took"] is None else pct(t[key]["took"], 1)))
            add("")
            for line in limit.taken_lines(t[key], "first"):
                add(line)
    if "target_weight" in r:
        w = r["target_weight"]
        add("")
        add("## The weight of the policy target")
        add("")
        add("Cross-entropy lost by the target under each weight: " + ", ".join("%s: %s" % (k, f(v, 4)) for k, v in sorted(w["cross_entropy_lost"].items(), key=lambda kv: float(kv[0]))) + ".")
        if "pooled" in w:
            add("In use %s. Less than it, at this checkpoint: %s. Over the checkpoints since the weight last changed (after iterations %s) together: %s. "
                "By the rule (a change only if the pooled difference is above two standard errors) the weight from here on is **%s**." % (
                    w["weight_in_use"], "; ".join("%s loses %s ± %s" % (k, f(v[0], 4), f(v[1], 4)) for k, v in sorted(w["in_use_less"].items())),
                    ", ".join(str(i) for i in w["pooled_over"]), "; ".join("%s loses %s ± %s" % (k, f(v[0], 4), f(v[1], 4)) for k, v in sorted(w["pooled"].items())), w["weight"]))
        elif w.get("weight_in_use") is not None:
            add("In use %s; the best weight loses %s ± %s less. By the rule (a change only above two standard errors) the weight from here on is **%s**." % (
                w["weight_in_use"], f(w.get("best_less_in_use"), 4), f(w.get("best_less_in_use_se"), 4), w["weight"]))
    # the iterations since the previous checkpoint
    reports = []
    for i in range(prev + 1, iteration + 1):
        p = os.path.join(loop.iteration_dir(run, series, i), "report.json")
        if os.path.exists(p):
            reports.append(json.load(open(p)))
    if reports:
        add("")
        add("## The iterations since the previous checkpoint")
        add("")
        add("| Iteration | Mix | Minutes | Episodes with a real result | E episodes with a real result | T4 | Endgame starts born | Value loss on unseen rows (constant) | AUC of the value against real results, 257 to 1,024 plies before the end | more than 1,024 | Under the floor, in a row | Policy alone against the baseline | Royals left when all could be kept, per 100,000 plies | Tripwires fired |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for rep in reports:
            ep = rep["episodes"]
            real = sum(int(round(v["episodes"] * v.get("real_result", 0))) for v in ep.values() if isinstance(v, dict) and "episodes" in v)
            births = rep.get("archive", {}).get("added", {}).get("births")
            far = rep.get("far_from_the_end", {})
            fired = [k for k, v in rep["tripwires"].items() if v["fired"]]
            add("| %d | %s | %.0f | %d | %s | %s | %s | %s (%s) | %s | %s | %s | %s | %.1f | %s |" % (
                rep["iteration"], rep.get("mix", "B1"), rep["seconds"] / 60, real, pct(ep.get("E", {}).get("real_result")), pct(rep["t4"]["share"]),
                "-" if births is None else births, f(rep["unseen"]["loss_value"], 4), f(rep["unseen"]["value_constant"], 4),
                f(rep["unseen"].get("real_auc_value_1024")), f(rep["unseen"].get("real_auc_value_more")), far.get("in_a_row", "-"),
                pct(rep["policy_match"]["score"], 1), 1e5 * rep["audit"]["all"]["left_royal_avoidable"], ", ".join(fired) or "none"))
        # the floors the rule for going back to B1 judged these iterations by: those of day 1, or named for the series since an iteration
        floors = []
        for rep in reports:
            far = rep.get("far_from_the_end", {})
            if far.get("floor") and (not floors or floors[-1][1] != far.get("floor_since")):
                floors.append((rep["iteration"], far.get("floor_since"), far["floor"]))
        for first, since, floor in floors:
            add("")
            add("The floor for the value far from the end%s: %s (257 to 1,024 plies before the end), %s (more than 1,024). Three iterations in a row under it send the mix back to B1; "
                "iterations counted under another floor are left out." % (
                    " of day 1" if since is None else ", named for the series from iteration %d on" % since, *("no floor" if floor.get(k) is None else f(floor[k]) for k in ("1024", "more"))))
    path = os.path.join(folder or os.path.join(ROOT, "az", "checkpoints"), "%s_%04d.md" % (series, iteration))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as out_file:
        out_file.write("\n".join(L) + "\n")
    return path


def report_main(a):
    print(write_report(a.run, a.series, a.iteration))
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--iteration", type=int, required=True)
    p.add_argument("--previous", type=int, required=True, help="the iteration of the previous checkpoint")
    p.add_argument("--games", type=int, default=200, help="against the network of the previous checkpoint")
    p.add_argument("--stage-a", action="store_true", help="also a match against the network of stage A")
    p.add_argument("--stage-a-games", type=int, default=0, help="its games (default: as --games)")
    p.add_argument("--baseline-games", type=int, default=BASELINE_GAMES)
    p.add_argument("--finish-positions", type=int, default=400)
    p.add_argument("--no-weight", action="store_true")
    p.add_argument("--no-finish", action="store_true")
    p.add_argument("--no-near", action="store_true", help="the matches without the bonus for the nearer win, also where the series plays with it")
    p.add_argument("--fixed", default=FIXED, help="the folder in RUN/probe/endings with the fixed set of the finishing test")
    p.add_argument("--publish", action="store_true", help="commit the report and push it")
    p = sub.add_parser("report")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--iteration", type=int, required=True)
    a = ap.parse_args()
    return {"run": run_main, "report": report_main}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
