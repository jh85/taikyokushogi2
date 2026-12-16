#!/usr/bin/env python3
"""The size of the network (design 4.2; az/REPORT_restart.md, section 12): the same trunk at two sizes,
trained from scratch on the same rows, and then played against each other.

    P="CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/size.py"
    $P train --run RUN --series iter2 --iterations 1-12 --name S --size S --steps 24000
    $P train --run RUN --series iter2 --iterations 1-12 --name M --size M --steps 24000
    $P speed --run RUN --series iter2 --iteration 12 --nets "S=S,M=M"
    $P loaded --run RUN --series iter2 --iteration 12 --nets "S=S,M=M"
    $P match --run RUN --a M --b S --games 100
    .venv/bin/python az/python/size.py table --run RUN --names S,S_seed2,M,M_time

`train`: the rows are those the window of the iteration after the last one would hold: the rows of
the iterations, each row alike, and rows of stage A for the iterations the window does not have yet.
The last --held record files of every iteration are held out (their rows are the last parts of the
block of an iteration), and chunk c00 of the baseline's games, as in stage A. The network has the
configuration of the network of stage A but for width and blocks, fresh weights, the losses of the
loop, and the schedule of the curves of stage A: 300 steps of warm-up, then a cosine from --lr to a
twentieth of it over the steps. Scored at the end, and every --every steps on the way (there the
learning rate is not yet low: these are for the shape of the curve, not for a comparison at equal
time; for that, train a network with fewer steps). Time is the time of the training steps alone,
so nothing else may use the GPU meanwhile. A training that was interrupted goes on from its last
score when the same command is given again; with --keep-best the network that is kept is the one
with the lowest held-out loss among those scores.

Results: RUN/size/NAME/{net.pt,result.json,log.txt}, RUN/size/speed.json, RUN/size/match_A_B/.
"""
import argparse
import glob
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loop  # noqa: E402
from tkaz import episodes as E  # noqa: E402
from tkaz import gpu, lib, rows, selfplay as sp  # noqa: E402

KEYS = [("loss_value", "value loss"), ("value_constant", "of a constant"), ("loss_policy", "policy loss"), ("policy_first", "first move"),
        ("real_auc_value", "AUC of the value against real results"), ("real_auc_material", "of material"),
        ("real_auc_value_64", "AUC <= 64"), ("real_auc_value_256", "<= 256"), ("real_auc_value_1024", "<= 1024"), ("real_auc_value_more", "more"),
        ("real_calibration_error", "calibration error"), ("royal_auc_mover16", "royal AUC")]


def calibration_error(table):
    """Mean distance between the value and the mean result over the bins of a calibration table, weighted by rows."""
    t = [r for r in table if r and r[0]]
    n = sum(r[0] for r in t)
    return float(sum(r[0] * abs(r[1] - r[2]) for r in t) / n) if n else None


def split(run, series, lo, hi, held):
    """({iteration: (block, rows to train on)}, [(block, rows held out)]): the last `held` parts of every block are held out."""
    training, held_out = {}, []
    for i in range(lo, hi + 1):
        b = rows.Block(os.path.join(loop.iteration_dir(run, series, i), "rows"))
        assert len(b.rows) > held, "iteration %d has only %d record files" % (i, len(b.rows))
        cut = int(b.begin[len(b.rows) - held])
        training[i] = (b, np.arange(cut))
        held_out.append((b, np.arange(cut, len(b))))
    return training, held_out


def window_of(run, cfg, training):
    """As loop.window_of, on the rows that are not held out."""
    from tkaz import train
    window = train.Window()
    for b, idx in training.values():
        window.add(b, indices=idx)
    missing = cfg["window"] - len(training)
    base = os.path.join(run, "baseline", "rows")
    stage_a = [rows.Block(os.path.join(base, n)) for n in sorted(os.listdir(base)) if n != "c00" and os.path.exists(os.path.join(base, n, "done"))]
    own = sum(len(idx) for _b, idx in training.values())
    share = 0.0
    if missing > 0 and stage_a:
        total = sum(len(b) for b in stage_a)
        for b in stage_a:
            window.add(b, weight=missing * cfg["stage_a_rows_per_iteration"] * len(b) / total)
        share = missing * cfg["stage_a_rows_per_iteration"] / (missing * cfg["stage_a_rows_per_iteration"] + own)
    return window, own, share


class Joined:
    """Rows of several blocks as one, for train.evaluate: take(indices) over the chosen rows of each."""

    def __init__(self, parts, per_part, seed):
        rng = np.random.default_rng(seed)
        self.parts = [(b, np.sort(rng.choice(idx, min(per_part, len(idx)), replace=False))) for b, idx in parts]
        self.begin = np.cumsum([0] + [len(idx) for _b, idx in self.parts])

    def __len__(self):
        return int(self.begin[-1])

    def take(self, indices):
        indices = np.asarray(indices, np.int64)
        part = np.searchsorted(self.begin, indices, side="right") - 1
        out = np.empty(len(indices), rows.ROW)
        policy = [None] * len(indices)
        for p in np.unique(part):
            sel = np.nonzero(part == p)[0]
            b, idx = self.parts[p]
            got, pol = b.take(idx[indices[sel] - self.begin[p]])
            out[sel] = got
            for j, x in zip(sel, pol):
                policy[j] = x
        return out, policy


def stage_a_window(run):
    """The rows stage A was trained on: the blocks of the baseline's games but the one held out."""
    from tkaz import train
    base = os.path.join(run, "baseline", "rows")
    window = train.Window()
    for n in sorted(os.listdir(base)):
        if n != "c00" and os.path.exists(os.path.join(base, n, "done")):
            window.add(rows.Block(os.path.join(base, n)))
    return window


def segments_of(stage_a_steps, steps, lo, hi, window):
    """The training of the series, as (first step, steps, iterations of the window or None for stage A): stage A's
    steps on its rows, then `steps` on the window of every iteration from lo to hi, in their order."""
    out, at = [(0, stage_a_steps, None)], stage_a_steps
    for i in range(lo, hi + 1):
        out.append((at, steps, (max(lo, i - window + 1), i)))
        at += steps
    return out


def train_main(a):
    import fcntl
    import torch
    from tkaz import model, server, train
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    lo, hi = (int(x) for x in a.iterations.split("-"))
    out = os.path.join(run, "size", a.name)
    os.makedirs(out, exist_ok=True)
    # one training in a folder: a second start of the same training waits for the first and finds it done
    lock = open(os.path.join(out, "lock"), "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("a training of %s is working; waiting for it" % out, flush=True)
        fcntl.flock(lock, fcntl.LOCK_EX)
    if os.path.exists(os.path.join(out, "net.pt")):
        print("%s is trained: %s" % (a.name, os.path.join(out, "net.pt")))
        return 0
    device = gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    log = open(os.path.join(out, "log.txt"), "a")

    def say(text):
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    training, held_parts = split(run, a.series, lo, hi, a.held)
    window, own, share = window_of(run, cfg, training)
    held_parts = held_parts[max(0, (a.held_from or lo) - lo):]
    held = Joined(held_parts, a.eval_rows // len(held_parts), seed=7)
    segments = None
    if a.as_the_series:
        # what the series' network was trained on, in its order: stage A's steps on the baseline's rows, then the
        # steps of every iteration on its window. Every row is passed over as often as the series passed over it.
        stage_a_steps = torch.load(loop.stage_a_net(run), map_location="cpu", weights_only=False)["steps"]
        segments = segments_of(stage_a_steps, cfg["steps"], lo, hi, cfg["window"])
        a.steps = segments[-1][0] + segments[-1][1]
    held_idx = np.arange(len(held))
    held_real = E.has_real_result(held.take(held_idx)[0]["end"])
    base = rows.Block(os.path.join(run, "baseline", "rows", "c00"))
    base_idx = np.sort(np.random.default_rng(7).choice(len(base), min(a.eval_rows, len(base)), replace=False))
    w = loop.losses_of(cfg)
    like = torch.load(loop.stage_a_net(run), map_location="cpu", weights_only=False)["config"]
    width, blocks, _attention = model.SIZES[a.size]
    config = model.Config(**dict(like, width=width, blocks=blocks, trunk=a.trunk))
    torch.manual_seed(a.seed)
    net = model.Net(config, server.tables_of(lib.Encoder())).to(device)
    tr = train.Trainer(net, device, lr=a.lr)
    say("%s: trunk %s size %s (width %d, %d blocks), %d parameters, %d steps of %d rows, seed %d; %d rows of iterations %d to %d and stage A at %.1f %% of the window; "
        "held out: %d rows of the last %d record files of every iteration (%d of them in episodes with a real result) and %d rows of the baseline's games" % (
            out, a.trunk, a.size, width, blocks, sum(p.numel() for p in net.parameters()), a.steps, a.batch, a.seed, own, lo, hi, 100 * share,
            len(held), a.held, int(held_real.sum()), len(base_idx)))

    def score():
        r = train.clean(train.evaluate(net, device, held, held_idx, w, real_results=held_real))
        r["real_calibration_error"] = calibration_error(r["real_calibration"]) if r.get("real_calibration") else None
        b = train.clean(train.evaluate(net, device, base, base_idx, w))
        b["real_calibration_error"] = calibration_error(b["real_calibration"]) if b.get("real_calibration") else None
        return {"selfplay": r, "baseline": b}

    history, running, t_train, seen, best = [], {}, 0.0, 0, None
    last_path, result_path = os.path.join(out, "last.pt"), os.path.join(out, "result.json")
    if os.path.exists(last_path) and os.path.exists(result_path):      # a training that was interrupted goes on from its last score
        ck = torch.load(last_path, map_location="cpu", weights_only=False)
        tr.restore(ck)
        history = json.load(open(result_path))["history"]
        t_train, seen, best = ck["minutes"] * 60, ck["rows_seen"], ck.get("best")
        say("taken up again at step %d (%.1f minutes of training so far)" % (tr.steps, t_train / 60))
    def loader_at(step):
        """(the loader of the rows for this step, the step at which another one is due)."""
        if segments is None:
            return train.Loader(window, a.batch, w, seed=a.seed + step), a.steps
        k, (first, n, its) = next((k, g) for k, g in enumerate(segments) if g[0] <= step < g[0] + g[1])
        if its is None:
            win, what = stage_a_window(run), "the rows of stage A"
        else:
            win, n_own, sh = window_of(run, cfg, {i: training[i] for i in range(its[0], its[1] + 1)})
            what = "the window of iteration %d (%d rows of iterations %d to %d, stage A at %.1f %%)" % (its[1], n_own, its[0], its[1], 100 * sh)
        say("from step %d: %d steps on %s" % (step, first + n - step, what))
        return train.Loader(win, a.batch, w, seed=a.seed + step), first + n

    loader, until = loader_at(tr.steps) if tr.steps < a.steps else (None, a.steps)
    while tr.steps < a.steps:
        if tr.steps >= until:
            loader.close()
            loader, until = loader_at(tr.steps)
        t1 = time.time()
        warm = min(1.0, (tr.steps + 1) / 300)
        tr.set_lr(a.lr * warm * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * tr.steps / a.steps))))
        batch, targets = loader.next(device)
        ls = tr.step(batch, targets, w)
        seen += batch["board"].shape[0]
        for k, v in ls.items():
            running[k] = 0.98 * running.get(k, v) + 0.02 * v
        if tr.steps % 100 == 0:
            torch.cuda.synchronize()
        t_train += time.time() - t1
        if tr.steps % 1000 == 0:
            say("step %d, %.1f min, %.0f rows/s, lr %.2e, " % (tr.steps, t_train / 60, seen / t_train, tr.lr) + ", ".join("%s %.4f" % kv for kv in sorted(running.items())))
        if tr.steps == a.steps or (a.every and tr.steps % a.every == 0):
            torch.cuda.synchronize()
            r = dict(score(), steps=tr.steps, minutes=t_train / 60, lr=tr.lr, rows_per_second=seen / t_train, train_loss={k: round(v, 4) for k, v in running.items()})
            history.append(r)
            say("held out at step %d, %.1f min: " % (tr.steps, t_train / 60) + "; ".join(
                "%s: " % name + ", ".join("%s %s" % (label, "-" if r[name].get(k) is None else "%.4f" % r[name][k]) for k, label in KEYS[:6])
                for name in ("selfplay", "baseline")))
            held_loss = r["selfplay"]["loss_value"] + r["selfplay"]["loss_policy"]
            is_best = best is None or held_loss < best["loss"]
            if is_best:
                best = {"loss": held_loss, "steps": tr.steps}
            loop.write_json(result_path, {
                "args": vars(a), "parameters": sum(p.numel() for p in net.parameters()), "rows": own, "stage_a_share": share, "held_rows": len(held),
                "held_real_rows": int(held_real.sum()), "peak_memory_gib": torch.cuda.max_memory_allocated() / 2 ** 30, "history": history, "best": best})
            extra = {"size": a.size, "minutes": t_train / 60, "rows_seen": seen, "best": best}
            if tr.steps < a.steps:
                torch.save(tr.checkpoint(extra), last_path + ".tmp")
                os.replace(last_path + ".tmp", last_path)
            if a.keep_best and is_best and tr.steps < a.steps:
                torch.save(tr.checkpoint(extra), os.path.join(out, "best.pt"))
    if loader is not None:
        loader.close()
    # net.pt is written last: it says that the training is done. With --keep-best it is the network with the lowest
    # held-out loss (value and policy, on the held-out rows of self-play) among the scores on the way and the end.
    final = os.path.join(out, "net.pt")
    if a.keep_best and best and best["steps"] != tr.steps and os.path.exists(os.path.join(out, "best.pt")):
        os.replace(os.path.join(out, "best.pt"), final + ".tmp")
        say("the network of step %d has the lowest held-out loss (%.4f); it is the one kept" % (best["steps"], best["loss"]))
    else:
        torch.save(tr.checkpoint({"size": a.size, "minutes": t_train / 60}), final + ".tmp")
    os.replace(final + ".tmp", final)
    for leftover in (last_path, os.path.join(out, "best.pt")):
        if os.path.exists(leftover):
            os.remove(leftover)
    say("done: %d steps, %.1f minutes of training, %.0f rows/s" % (tr.steps, t_train / 60, seen / t_train))


def net_of(run, name):
    return name if os.path.isabs(name) else os.path.join(os.path.abspath(run), "size", name, "net.pt")


def loaded_main(a):
    """Evaluations a second of the server under the load of an iteration: the whole plan of an iteration is
    started with the options and the threads of the loop, the server's count is read after --warm seconds
    and again --seconds later, and the play is stopped. (`speed` plays a part of the plan to its end; its
    last games run alone, so it does not load the server as an iteration does.)"""
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    out = os.path.join(run, "size", "speed")
    os.makedirs(out, exist_ok=True)
    d_iter = loop.iteration_dir(run, a.series, a.iteration)
    per_ply = json.load(open(os.path.join(d_iter, "report.json")))["selfplay"]["play"]
    per_ply = per_ply["evaluations"] / per_ply["plies"]
    path = os.path.join(run, "size", "loaded.json")
    result = json.load(open(path)) if os.path.exists(path) else {}
    for item in a.nets.split(","):
        label, name = item.split("=", 1)
        if label in result:
            continue
        with sp.Server({0: net_of(run, name)}, os.path.join(out, "server_loaded_%s.log" % label)) as server:
            proc = sp.start_play(os.path.join(out, "play_loaded_%s.log" % label), jobs=os.path.join(d_iter, "jobs.txt"), a="net:0", b="net:0",
                                 server=server.address, threads=cfg["threads"], slots=cfg["slots"], seed=a.seed, extra=loop.selfplay_options(cfg))
            time.sleep(a.warm)
            t0, s0 = time.time(), json.loads(server.stats())
            time.sleep(a.seconds)
            t1, s1 = time.time(), json.loads(server.stats())
            proc.kill()
            proc.wait()
        rate = (s1["positions"] - s0["positions"]) / (t1 - t0)
        result[label] = {"network": net_of(run, name), "seconds": t1 - t0, "evaluations_per_second": rate,
                         "positions_per_batch": (s1["positions"] - s0["positions"]) / max(1, s1["batches"] - s0["batches"]),
                         "share_of_time_in_the_network": (s1["seconds"] - s0["seconds"]) / (t1 - t0),
                         "evaluations_per_ply_of_the_iteration": per_ply, "plies_per_second": rate / per_ply}
        loop.write_json(path, result)
        r = result[label]
        print("%s: %.0f evaluations/s over %.0f s (%.0f positions a batch, %.0f %% of the time in the network); at the %.1f evaluations a ply of iteration %d: %.0f plies/s, %.1f million a day" % (
            label, rate, r["seconds"], r["positions_per_batch"], 100 * r["share_of_time_in_the_network"], per_ply, a.iteration, r["plies_per_second"], r["plies_per_second"] * 86400 / 1e6), flush=True)


def speed_main(a):
    """Self-play through the server with each network: the same episodes (a part of the plan of an iteration,
    drawn at random), the options and the threads of the loop. Plies and evaluations a second."""
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    out = os.path.join(run, "size", "speed")
    os.makedirs(out, exist_ok=True)
    lines = open(os.path.join(loop.iteration_dir(run, a.series, a.iteration), "jobs.txt")).read().splitlines()
    pick = np.sort(np.random.default_rng(a.seed).choice(len(lines), min(a.jobs, len(lines)), replace=False))
    jobs = os.path.join(out, "jobs.txt")
    open(jobs, "w").write("\n".join(lines[k] for k in pick) + "\n")
    path = os.path.join(run, "size", "speed.json")
    result = json.load(open(path)) if os.path.exists(path) else {}
    for item in a.nets.split(","):
        label, name = item.split("=", 1)
        if label in result:
            continue
        with sp.Server({0: net_of(run, name)}, os.path.join(out, "server_%s.log" % label)) as server:
            output = sp.play(os.path.join(out, "play_%s.log" % label), jobs=jobs, a="net:0", b="net:0", server=server.address,
                             threads=cfg["threads"], slots=cfg["slots"], seed=a.seed, extra=loop.selfplay_options(cfg))
            stats = json.loads(server.stats())
        result[label] = dict(sp.totals_of(output), network=net_of(run, name), episodes=len(pick), server_seconds=stats["seconds"],
                             positions_per_batch=stats["positions"] / max(1, stats["batches"]))
        loop.write_json(path, result)
        r = result[label]
        print("%s: %d plies in %.0f s: %.0f plies/s (%.1f million a day), %.0f evaluations/s, %.0f positions a batch" % (
            label, r["plies"], r["seconds"], r["plies_per_second"], r["plies_per_second"] * 86400 / 1e6, r["evaluations_per_second"], r["positions_per_batch"]), flush=True)


def match_main(a):
    """The search with network a against the search with network b, as the matches of the checkpoint: on the
    first openings, each with both colours, 64 simulations a move."""
    run, cfg = os.path.abspath(a.run), loop.config(a.run)
    out = os.path.join(run, "size", "match_%s_%s" % (a.a, a.b))
    os.makedirs(out, exist_ok=True)
    result_path = os.path.join(out, "result.json")
    if not os.path.exists(result_path):
        openings = sp.make_openings(os.path.join(run, "openings.txt"), seed=cfg["seed"])
        part = os.path.join(out, "openings.txt")
        open(part, "w").write("".join([line for line in open(openings) if not line.startswith("#")][:a.games]))
        t0 = time.time()
        with sp.Server({0: net_of(run, a.a), 1: net_of(run, a.b)}, os.path.join(out, "server.log")) as server:
            score = sp.match(server, "net:0", "net:1", part, out, "match", threads=10, slots=20, seed=cfg["seed"], limit=cfg["match_limit"])
        loop.write_json(result_path, {"a": net_of(run, a.a), "b": net_of(run, a.b), "score": score, "seconds": time.time() - t0})
    r = json.load(open(result_path))
    s = r["score"]
    print("%s against %s: %d won, %d without a winner, %d lost of %d: %.1f %% ± %.1f (mean %.0f plies; %.0f minutes)" % (
        a.a, a.b, s["wins"], s["none"], s["losses"], s["games"], 100 * s["score"], 100 * s["standard_error"], s["mean_plies"], r["seconds"] / 60))


def table_main(a):
    run = os.path.abspath(a.run)
    f = lambda x, d=3: "-" if x is None or x != x else ("%." + str(d) + "f") % x
    res = {n: json.load(open(os.path.join(run, "size", n, "result.json"))) for n in a.names.split(",")}
    for part, title in (("selfplay", "held-out episodes of self-play"), ("baseline", "held-out games of the baseline")):
        print("\n%s\n" % title)
        print("| Network | Size | Parameters | Steps | Minutes | Rows a second | " + " | ".join(label for _k, label in KEYS) + " |")
        print("| --- |" + " --- |" * (5 + len(KEYS)))
        for n, r in res.items():
            for h in (r["history"] if a.curve else r["history"][-1:]):
                print("| %s | %s | %.1f M | %d | %.0f | %.0f | " % (n, r["args"]["size"], r["parameters"] / 1e6, h["steps"], h["minutes"], h["rows_per_second"]) +
                      " | ".join(f(h[part].get(k)) for k, _l in KEYS) + " |")
    print("\npeak memory in training: " + ", ".join("%s %.1f GiB" % (n, r["peak_memory_gib"]) for n, r in res.items()))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("train")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--iterations", default="1-12")
    p.add_argument("--name", required=True)
    p.add_argument("--size", default="S", choices=["S", "M", "L", "XL"])
    p.add_argument("--trunk", default="R")
    p.add_argument("--steps", type=int, default=24000)
    p.add_argument("--every", type=int, default=4000, help="steps between two scores on the held-out rows (0: at the end only)")
    p.add_argument("--batch", type=int, default=256)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--held", type=int, default=4, help="record files of every iteration that are held out")
    p.add_argument("--as-the-series", action="store_true", help="the training the series' network has had, in its order: the steps of stage A on the baseline's rows, "
                   "then the steps of every iteration of --iterations on its window; --steps is then their sum")
    p.add_argument("--held-from", type=int, default=0, help="score on the held-out rows of the iterations from this one on (default: all of --iterations)")
    p.add_argument("--keep-best", action="store_true", help="keep the network with the lowest held-out loss among the scores on the way, not the last one")
    p.add_argument("--eval-rows", type=int, default=60000)
    p = sub.add_parser("speed")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--iteration", type=int, default=12)
    p.add_argument("--nets", required=True, help="label=name of a network of RUN/size (or a path), comma separated")
    p.add_argument("--jobs", type=int, default=160, help="episodes of the plan of the iteration")
    p.add_argument("--seed", type=int, default=20261212)
    p = sub.add_parser("loaded")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--iteration", type=int, default=12)
    p.add_argument("--nets", required=True, help="label=name of a network of RUN/size (or a path), comma separated")
    p.add_argument("--warm", type=float, default=90)
    p.add_argument("--seconds", type=float, default=300)
    p.add_argument("--seed", type=int, default=20261212)
    p = sub.add_parser("match")
    p.add_argument("--run", required=True)
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--games", type=int, default=100)
    p = sub.add_parser("table")
    p.add_argument("--run", required=True)
    p.add_argument("--names", required=True)
    p.add_argument("--curve", action="store_true", help="every score on the way, not the last one alone")
    a = ap.parse_args()
    {"train": train_main, "speed": speed_main, "loaded": loaded_main, "match": match_main, "table": table_main}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
