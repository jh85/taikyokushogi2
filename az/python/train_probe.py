#!/usr/bin/env python3
"""Phase 0 probes: train one network on the sample files for a fixed time and score it on games it has not seen.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/train_probe.py --name H --trunk H --minutes 30

Tasks (docs/az_design_v0.2.md, section 8), all trained together:
  value     the winner of a decided game, from positions in its last 100 plies
  tactics   does the mover have a win in 3 (and no win in 1)
  policy    the moves that win in 3 on those positions; the moves the baseline player scores best on its positions
  material  the change of the material balance over the next 16 and 64 plies, on games of the baseline player
  royals    is a royal of the mover / of the opponent captured within 16 and 64 plies, on the same games
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import data, gpu, lib, model  # noqa: E402

SAMPLES = os.path.join(lib.ROOT, "az", "data", "samples")
RUNS = os.path.join(lib.ROOT, "az", "data", "runs")


def losses(out, labels, n):
    """The five losses of a batch; a loss without any sample for it is zero."""
    zero = out["value"].sum() * 0
    r = {}
    m = labels["value_mask"]
    r["value"] = F.cross_entropy(out["value"][m].float(), labels["value_target"][m]) if m.any() else zero
    m = labels["tactic_mask"]
    r["tactic"] = F.binary_cross_entropy_with_logits(out["tactic"][m].float(), labels["tactic_target"][m]) if m.any() else zero
    m = labels["short_mask"]
    if m.any():
        r["material"] = F.smooth_l1_loss(out["material"][m].float(), labels["material_target"][m], beta=0.1) * 10
        r["royals"] = F.binary_cross_entropy_with_logits(out["royals"][m].float(), labels["royal_target"][m])
    else:
        r["material"], r["royals"] = zero, zero
    if len(labels["policy_index"]):
        # minus the log of the probability on the target set
        logp = model.segment_log_softmax(out["policy"], out["policy_batch"], n)
        mass = torch.zeros(n, device=logp.device).index_add(0, labels["policy_pos"], logp[labels["policy_index"]].exp())
        r["policy"] = -mass[labels["policy_kind"] > 0].clamp_min(1e-30).log().mean()
    else:
        r["policy"] = zero
    return r


def auc(score, target):
    """Area under the ROC curve; 0.5 if a class is missing."""
    score, target = np.asarray(score, np.float64), np.asarray(target) > 0.5
    pos, neg = int(target.sum()), int((~target).sum())
    if pos == 0 or neg == 0:
        return 0.5
    order = np.argsort(score, kind="stable")
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    s = score[order]
    # average ranks over ties
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j + 1] == s[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + j + 2) / 2
        i = j + 1
    return float((ranks[target].sum() - pos * (pos + 1) / 2) / (pos * neg))


@torch.no_grad()
def evaluate(net, enc, device, files, batch_size, limit):
    """Scores on the test files. Returns a flat dict of numbers."""
    net.eval()
    acc = {}

    def add(key, values):
        acc.setdefault(key, []).append(np.asarray(values))

    for name, path in files.items():
        for recs, e, best in data.batches_of(data.Source(path), batch_size, enc, limit):
            batch, labels = data.to_torch(recs, e, device, best)
            with torch.autocast("cuda", dtype=torch.float16):
                out = net(batch)
            n = len(recs)
            mb = batch["moves"]["batch"]
            lab = {k: v.cpu().numpy() for k, v in labels.items()}
            m = lab["value_mask"]
            if m.any():
                logp = F.log_softmax(out["value"].float(), 1).cpu().numpy()[m]
                tgt = lab["value_target"][m]
                add(name + "/value_ce", -logp[np.arange(len(tgt)), tgt])
                add(name + "/value_acc", (logp[:, 0] > logp[:, 2]) == (tgt == 0))
            m = lab["tactic_mask"]
            if m.any():
                add(name + "/tactic_score", out["tactic"].float().cpu().numpy()[m])
                add(name + "/tactic_target", lab["tactic_target"][m])
            m = lab["short_mask"]
            if m.any():
                add(name + "/material_pred", out["material"].float().cpu().numpy()[m])
                add(name + "/material_target", lab["material_target"][m])
                add(name + "/royal_score", out["royals"].float().cpu().numpy()[m])
                add(name + "/royal_target", lab["royal_target"][m])
            if len(lab["policy_index"]):
                logits = out["policy"].float()
                # rank of the best target move of each position among its moves
                target = torch.zeros_like(logits, dtype=torch.bool)
                target[labels["policy_index"]] = True
                best_target = torch.full((n,), -1e30, device=device).scatter_reduce(0, mb[target], logits[target], "amax")
                better = torch.zeros(n, device=device).index_add(0, mb, (logits > best_target[mb]).float())
                logp = model.segment_log_softmax(logits, mb, n)
                mass = torch.zeros(n, device=device).index_add(0, mb[target], logp[target].exp())
                counts = lab["move_counts"]
                sel = lab["policy_kind"] == 2
                if sel.any():
                    add(name + "/policy_baseline_chance", lab["policy_size"][sel] / counts[sel])
                for kind, label in ((1, "win3"), (2, "baseline"), (3, "sharp")):
                    # sharp: the baseline player's positions with at most 4 best moves
                    sel = (lab["policy_kind"] == 2) & (lab["policy_size"] <= 4) if kind == 3 else lab["policy_kind"] == kind
                    if sel.any():
                        rank = better.cpu().numpy()[sel]
                        add("%s/policy_%s_top1" % (name, label), rank < 1)
                        add("%s/policy_%s_top16" % (name, label), rank < 16)
                        add("%s/policy_%s_mass" % (name, label), mass.cpu().numpy()[sel])
    res = {}
    cat = {k: np.concatenate(v) for k, v in acc.items()}
    for k, v in cat.items():
        base = k.rsplit("/", 1)[0]
        if k.endswith(("_ce", "_acc", "_top1", "_top16", "_mass", "_chance")):
            res[k] = float(v.mean())
            res[k + "_n"] = int(len(v))
        elif k.endswith("/tactic_score"):
            t = cat[base + "/tactic_target"]
            res[base + "/tactic_auc"] = auc(v, t)
            res[base + "/tactic_acc"] = float(((v > 0) == (t > 0.5)).mean())
            res[base + "/tactic_n"] = int(len(v))
        elif k.endswith("/material_pred"):
            t = cat[base + "/material_target"]
            for h, hn in enumerate(("16", "64")):
                res["%s/material%s_r2" % (base, hn)] = float(1 - ((v[:, h] - t[:, h]) ** 2).mean() / max(t[:, h].var(), 1e-9))
            res[base + "/short_n"] = int(len(v))
        elif k.endswith("/royal_score"):
            t = cat[base + "/royal_target"]
            for h, hn in enumerate(("mover16", "mover64", "opp16", "opp64")):
                res["%s/royal_%s_auc" % (base, hn)] = auc(v[:, h], t[:, h])
                res["%s/royal_%s_rate" % (base, hn)] = float(t[:, h].mean())
    net.train()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--trunk", default="H", choices=["R", "H", "T"])
    ap.add_argument("--size", default="S", choices=list(model.SIZES))
    ap.add_argument("--attn-pos", default="offset", choices=["offset", "embed", "none"])
    ap.add_argument("--t-layers", type=int, default=6)
    ap.add_argument("--no-planes", action="store_true")
    ap.add_argument("--no-phi", action="store_true")
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--eval-limit", type=int, default=None)
    ap.add_argument("--eval-every", type=float, default=0, help="also evaluate every so many minutes")
    ap.add_argument("--samples", default=SAMPLES, help="directory of the sample files")
    args = ap.parse_args()
    device = gpu.require_one_gpu()
    torch.manual_seed(args.seed)
    torch.backends.cudnn.benchmark = True

    enc = lib.Encoder(threads=24)
    value, last_royal = enc.value_table()
    tables = {"descriptor": enc.descriptor_table(), "value": value, "last_royal": last_royal, "promotion": enc.promotion_table()}
    cfg = model.Config.of_size(args.size, trunk=args.trunk, attn_pos=args.attn_pos, t_layers=args.t_layers,
                               use_planes=not args.no_planes, use_phi=not args.no_phi)
    net = model.Net(cfg, tables).to(device)
    params = sum(p.numel() for p in net.parameters())
    f = lambda n: os.path.join(args.samples, n + ".bin")
    sources = [data.Source(f("baseline_train"), 0.5), data.Source(f("random_train"), 0.12), data.Source(f("random_avoid_train"), 0.08),
               data.Source(f("tactics_train"), 0.3)]
    tests = {"baseline": f("baseline_test"), "random": f("random_test"), "random_avoid": f("random_avoid_test"), "tactics": f("tactics_test")}
    loader = data.Loader(sources, args.batch, seed=args.seed)
    decay = [p for n, p in net.named_parameters() if p.ndim > 1]
    rest = [p for n, p in net.named_parameters() if p.ndim <= 1]
    opt = torch.optim.AdamW([{"params": decay, "weight_decay": 0.01}, {"params": rest, "weight_decay": 0.0}], lr=args.lr)
    scaler = torch.amp.GradScaler("cuda")
    out_dir = os.path.join(RUNS, args.name)
    os.makedirs(out_dir, exist_ok=True)
    log = open(os.path.join(out_dir, "log.txt"), "w")

    def say(text):
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    say("%s: trunk %s size %s, %d parameters, %s" % (args.name, args.trunk, args.size, params, json.dumps(net.config_dict())))
    budget = args.minutes * 60
    t0 = time.time()
    step, seen, train_time = 0, 0, 0.0
    running = {}
    history = []
    next_eval = args.eval_every * 60 if args.eval_every else float("inf")
    while True:
        elapsed = train_time
        if elapsed >= budget:
            break
        t1 = time.time()
        frac = elapsed / budget
        lr = args.lr * min(1.0, (step + 1) / 300) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * frac)))
        for g in opt.param_groups:
            g["lr"] = lr
        batch, labels = loader.next(device)
        n = batch["board"].shape[0]
        with torch.autocast("cuda", dtype=torch.float16):
            out = net(batch)
        out["policy_batch"] = batch["moves"]["batch"]
        ls = losses(out, labels, n)
        loss = sum(ls.values())
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
        scaler.step(opt)
        scaler.update()
        step += 1
        seen += n
        for k, v in ls.items():
            v = float(v.detach())
            running[k] = 0.98 * running.get(k, v) + 0.02 * v
        if step % 100 == 0:
            torch.cuda.synchronize()
        train_time += time.time() - t1
        if step % 500 == 0:
            say("step %d, %.1f min, %d positions (%.0f/s), lr %.2e, " % (step, train_time / 60, seen, seen / train_time, lr) +
                ", ".join("%s %.3f" % kv for kv in sorted(running.items())))
        if train_time >= next_eval:
            next_eval += args.eval_every * 60
            r = evaluate(net, enc, device, tests, 256, args.eval_limit or 4000)
            r["minutes"] = train_time / 60
            history.append(r)
            say("eval at %.1f min: " % (train_time / 60) + json.dumps({k: round(v, 4) for k, v in r.items() if not k.endswith("_n")}))
    loader.close()
    final = evaluate(net, enc, device, tests, 256, args.eval_limit)
    result = {"name": args.name, "args": vars(args), "config": net.config_dict(), "parameters": params, "steps": step, "positions": seen,
              "train_minutes": train_time / 60, "positions_per_second": seen / max(train_time, 1e-9),
              "wall_minutes": (time.time() - t0) / 60, "peak_memory_gib": torch.cuda.max_memory_allocated() / 2**30,
              "train_loss": running, "test": final, "history": history}
    json.dump(result, open(os.path.join(out_dir, "result.json"), "w"), indent=1)
    torch.save({"config": net.config_dict(), "state": net.state_dict(), "tables": tables}, os.path.join(out_dir, "net.pt"))
    say("final: " + json.dumps({k: round(v, 4) for k, v in final.items() if not k.endswith("_n")}))


if __name__ == "__main__":
    main()
