#!/usr/bin/env python3
"""Stage A of the training method (docs/az_training_v0.2.md, 2): pre-training on games of the baseline player.

    az/scripts/make_baseline_games.sh RUN/baseline/games                       # the games, as records
    .venv/bin/python az/python/pretrain.py rows --run RUN                      # rows: one block per chunk of games
    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/pretrain.py curve --run RUN --name g25k --games 25000
    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/pretrain.py train --run RUN

The first chunk (c00) is held out: no run trains on it. `curve` trains for a fixed time on the first
GAMES games of the other chunks, with a cosine schedule, and scores the network on the held-out games.
`train` is the pre-training itself: all other chunks, the held-out loss measured every --every minutes;
when it has not improved twice in a row the learning rate is divided by 3, and after the third such
division, or after --max-hours, the run stops. The checkpoint with the lowest held-out loss is RUN/stage_a/net.pt.
"""
import argparse
import glob
import json
import math
import os
import sys
import time

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import gpu, lib, model, rows, server, train  # noqa: E402

HELD_OUT = "c00"


def chunks_of(run):
    """The chunks whose games are complete (their CSV is written last)."""
    return sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(run, "baseline", "games", "c*.csv")))


def rows_main(a):
    for c in chunks_of(a.run):
        out = os.path.join(a.run, "baseline", "rows", c)
        if os.path.exists(os.path.join(out, "done")):
            continue
        files = sorted(glob.glob(os.path.join(a.run, "baseline", "games", c + "-*.tkg")))
        t0 = time.time()
        metas = rows.build_block("baseline", files, out, processes=a.processes, per_game=a.per_game, value_rows=a.value_rows,
                                 seed=int(c[1:]) + 1)
        open(os.path.join(out, "done"), "w").write("%d games, %d rows\n" % (sum(m["games"] for m in metas), sum(m["rows"] for m in metas)))
        print("%s: %d games, %d rows, %.0f s" % (c, sum(m["games"] for m in metas), sum(m["rows"] for m in metas), time.time() - t0), flush=True)


def blocks_of(run, exclude=()):
    base = os.path.join(run, "baseline", "rows")
    names = sorted(d for d in os.listdir(base) if os.path.exists(os.path.join(base, d, "done")) and d not in exclude)
    return [(n, rows.Block(os.path.join(base, n))) for n in names]


def window_of(blocks, games=None):
    """A window over the first `games` games of the blocks (all of them if None). Returns (window, games)."""
    w = train.Window()
    total = 0
    for _name, b in blocks:
        if games is not None and total >= games:
            break
        if games is None:
            limit, g = len(b), sum(m["games"] for m in b.meta)
        else:
            limit, g = b.first_games(games - total)
        w.add(b, limit=limit)
        total += g
    return w, total


def held_out_loss(r, w):
    """The loss the length of stage A is set by: policy, value and royal losses on the held-out rows with
    their weights, the value loss on all of them. The fate loss is left out: it is an aid, and a run
    with it and a run without it are compared and stopped by the same number."""
    return w.policy * r["loss_policy"] + w.value * r["loss_value"] + w.royal * r["loss_royal"]


def make_net(a, device):
    enc = lib.Encoder()
    cfg = model.Config.of_size(a.size, trunk=a.trunk, royal_sums=a.royal_sums)
    torch.manual_seed(a.seed)
    return model.Net(cfg, server.tables_of(enc)).to(device)


def short(r):
    keys = ["loss_policy", "loss_value", "value_constant", "loss_royal", "loss_fate", "policy_first", "policy_first_sharp", "policy_mass_sharp",
            "real_auc_value", "real_auc_material", "real_auc_value_64", "real_auc_value_256", "real_auc_value_1024", "real_auc_value_more",
            "royal_auc_mover16", "royal_auc_opp16", "royal_auc_mover64", "royal_auc_opp64", "fate_auc"]
    return json.dumps({k: round(r[k], 4) for k in keys if r.get(k) is not None})


def train_main(a, curve):
    device = gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    w = train.Losses(fate=a.fate, flagged_value_rows=True, short=0.0, epsilon=a.epsilon)
    held = rows.Block(os.path.join(a.run, "baseline", "rows", HELD_OUT))
    held_idx = np.sort(np.random.default_rng(7).choice(len(held), min(a.eval_rows, len(held)), replace=False))
    blocks = blocks_of(a.run, exclude=(HELD_OUT,))
    window, games = window_of(blocks, a.games if curve else None)
    out_dir = os.path.join(a.run, "stage_a", ("curve_" + a.name) if curve else a.name)
    os.makedirs(out_dir, exist_ok=True)
    log = open(os.path.join(out_dir, "log.txt"), "a")

    def say(text):
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    net = make_net(a, device)
    tr = train.Trainer(net, device, lr=a.lr)
    say("%s: %d games, %d rows, trunk %s size %s, %d parameters, losses %s" % (
        out_dir, games, window.rows(), a.trunk, a.size, sum(p.numel() for p in net.parameters()), json.dumps(w.__dict__)))
    loader = train.Loader(window, a.batch, w, seed=a.seed)
    history, running = [], {}
    t_train, seen = 0.0, 0
    budget = (a.minutes if curve else a.max_hours * 60) * 60
    by_steps = curve and a.steps
    if by_steps:
        budget = float("inf")       # the run is as long as its steps, whatever else the machine does meanwhile
    next_eval = float("inf") if by_steps else a.every * 60
    lr, best, bad, cuts = a.lr, None, 0, 0
    while t_train < budget and not (by_steps and tr.steps >= a.steps):
        t1 = time.time()
        warm = min(1.0, (tr.steps + 1) / 300)
        if curve:
            done = tr.steps / a.steps if by_steps else t_train / budget
            tr.set_lr(a.lr * warm * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * done))))
        else:
            tr.set_lr(lr * warm)
        batch, targets = loader.next(device)
        ls = tr.step(batch, targets, w)
        seen += batch["board"].shape[0]
        for k, v in ls.items():
            running[k] = 0.98 * running.get(k, v) + 0.02 * v
        if tr.steps % 100 == 0:
            torch.cuda.synchronize()
        t_train += time.time() - t1
        if tr.steps % 500 == 0:
            say("step %d, %.1f min, %d rows (%.0f/s), lr %.2e, " % (tr.steps, t_train / 60, seen, seen / t_train, tr.lr) +
                ", ".join("%s %.4f" % kv for kv in sorted(running.items())))
        if t_train >= next_eval or t_train >= budget or (by_steps and tr.steps >= a.steps):
            next_eval += a.every * 60
            r = train.evaluate(net, device, held, held_idx, w)
            r.update(minutes=t_train / 60, steps=tr.steps, rows_trained=seen, lr=tr.lr, held_out_loss=held_out_loss(r, w),
                     train_loss={k: round(v, 4) for k, v in running.items()})
            history.append(train.clean(r))
            say("held out at %.1f min: loss %.4f %s" % (t_train / 60, r["held_out_loss"], short(r)))
            json.dump({"args": vars(a), "games": games, "rows": window.rows(), "history": history}, open(os.path.join(out_dir, "result.json"), "w"), indent=1)
            if not curve:
                torch.save(tr.checkpoint({"minutes": t_train / 60}), os.path.join(out_dir, "last.pt"))
                if best is None or r["held_out_loss"] < best - 1e-4:
                    best, bad = r["held_out_loss"], 0
                    torch.save(tr.checkpoint({"minutes": t_train / 60, "held_out": train.clean(r)}), os.path.join(out_dir, "net.pt"))
                else:
                    bad += 1
                    if bad >= 2:
                        cuts += 1
                        bad = 0
                        if cuts > 3:
                            say("the held-out loss has stopped improving: the run ends")
                            break
                        lr /= 3
                        say("learning rate divided by 3: %.2e" % lr)
    loader.close()
    if curve:
        torch.save(tr.checkpoint(), os.path.join(out_dir, "net.pt"))
    say("done: %d steps, %d rows, %.1f minutes of training" % (tr.steps, seen, t_train / 60))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("rows")
    p.add_argument("--run", required=True)
    p.add_argument("--per-game", type=int, default=32)
    p.add_argument("--value-rows", type=int, default=16)
    p.add_argument("--processes", type=int, default=32)
    for name in ("curve", "train"):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        p.add_argument("--name", default="main" if name == "train" else None, required=name == "curve")
        p.add_argument("--games", type=int, default=None, help="curve: train on this many games")
        p.add_argument("--minutes", type=float, default=20)
        p.add_argument("--steps", type=int, default=0, help="curve: this many steps in place of --minutes, the schedule over the steps")
        p.add_argument("--royal-sums", default="last", choices=["last", "flat"],
                       help="the value of a royal in the material and hanging sums of the global features (tkaz/model.py)")
        p.add_argument("--max-hours", type=float, default=4)
        p.add_argument("--every", type=float, default=20, help="minutes of training between two scores on the held-out games")
        p.add_argument("--eval-rows", type=int, default=40000)
        p.add_argument("--trunk", default="R")
        p.add_argument("--size", default="S")
        p.add_argument("--batch", type=int, default=256)
        p.add_argument("--lr", type=float, default=1e-3)
        p.add_argument("--fate", type=float, default=0.0)
        p.add_argument("--epsilon", type=float, default=0.1)
        p.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if a.cmd == "rows":
        rows_main(a)
    else:
        train_main(a, a.cmd == "curve")


if __name__ == "__main__":
    main()
