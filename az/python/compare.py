#!/usr/bin/env python3
"""Comparisons on the first records of stage B (docs/az_training_v0.3.md, 4.1 and 9): which root value
and which horizon go into the lambda-return, and whether the piece-fate target helps.

    .venv/bin/python az/python/compare.py --run RUN --series iter --iterations 1-4

Every variant is trained from the same checkpoint (default: the network of stage A), with the same
seed and the same number of steps, on the rows of the same episodes; only the value targets differ
(or the weight of the fate loss; or, for the questions of az/REPORT_restart.md, half the target is the real
result of the episode, or the result of a play-out by the baseline player). --held record files of every iteration are held out (4 by default;
one file did not separate the variants on the first run). The variants are
scored on the held-out episodes that ended with a real result, by the measures of review 2.1: the
AUC of the value against the result in classes of the distance to the end, next to material, and the
calibration. Targets cannot be compared by their own loss: each variant has its own.

Uses GPU 0 only. Results: RUN/compare/NAME/result.json and a table on the output.
"""
import argparse
import glob
import json
import os
import shutil
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import episodes as E  # noqa: E402
from tkaz import gpu, lib, model, rows, server, train  # noqa: E402

# (name, root value, horizon of the lambda-return, weight of the fate loss, share of the value target that is
# the real result of the episode where it has one, share that is the result of a play-out by the baseline)
VARIANTS = [("mix_128", "mix", 128, 0.0, 0.0, 0.0), ("mix_32", "mix", 32, 0.0, 0.0, 0.0), ("mix_512", "mix", 512, 0.0, 0.0, 0.0),
            ("played_128", "played", 128, 0.0, 0.0, 0.0), ("played_32", "played", 32, 0.0, 0.0, 0.0), ("played_512", "played", 512, 0.0, 0.0, 0.0),
            ("mix_128_fate", "mix", 128, 0.1, 0.0, 0.0),
            ("mix_128_result", "mix", 128, 0.0, 0.5, 0.0), ("mix_128_playout", "mix", 128, 0.0, 0.0, 0.5)]


def playouts(block, out, count, threads=28, seed=20261210):
    """One play-out by the baseline player against itself from the positions of `count` rows of a block, drawn
    at random, to the end of the game by the rules. Returns (indices of the rows, the result for the mover of
    each as W/D/L). They are kept in `out`, so a second call reads them."""
    from tkaz import selfplay as sp
    path = os.path.join(out, "results.npz")
    if os.path.exists(path):
        z = np.load(path)
        return z["indices"], z["results"]
    os.makedirs(out, exist_ok=True)
    enc = lib.Encoder()
    indices = np.sort(np.random.default_rng(seed).choice(len(block), min(count, len(block)), replace=False))
    samples = block.take(indices)[0]["sample"]
    jobs = os.path.join(out, "jobs.txt")
    with open(jobs, "w") as f:
        for k, sample in enumerate(samples):
            f.write(enc.job_line(sample, k, 0, 0, 0, 10000).rstrip("\n") + "\n")
    sp.play(os.path.join(out, "play.log"), jobs=jobs, a="baseline", b="baseline", csv_path=os.path.join(out, "games.csv"), threads=threads, slots=4, seed=seed)
    results = np.zeros((len(indices), 3), np.float32)
    plies = np.zeros(len(indices), np.int32)
    for r in sp.read_csv(os.path.join(out, "games.csv")):
        k, winner = int(r["job"]), int(r["winner"])
        assert r["end"] != "truncated"
        results[k, 1 if winner < 0 else (0 if winner == int(samples["stm"][k]) else 2)] = 1
        plies[k] = int(r["plies"])
    assert (results.sum(1) == 1).all()
    np.savez(path, indices=indices, results=results, plies=plies)
    os.remove(jobs)
    return indices, results


def with_playouts(block, indices, results, share, out):
    """A copy of a block in which the rows with a play-out have `share` of their value target from it and
    the flag ROW_VALUE: the value loss is then put on these rows alone (Losses.flagged_value_rows)."""
    os.makedirs(out, exist_ok=True)
    for p, name in enumerate(block.names):
        r = np.array(block.rows[p])
        sel = (indices >= block.begin[p]) & (indices < block.begin[p + 1])
        local = indices[sel] - block.begin[p]
        r["value"][local] = (1 - share) * r["value"][local] + share * results[sel]
        r["flags"][local] |= rows.ROW_VALUE
        np.save(os.path.join(out, name + ".rows.npy"), r)
        for ext in (".policy.npy", ".json"):
            if not os.path.exists(os.path.join(out, name + ext)):
                os.symlink(os.path.abspath(os.path.join(block.path, name + ext)), os.path.join(out, name + ext))
    return rows.Block(out)


def calibration_error(table):
    """Mean absolute difference between the expected and the actual share of the points, over the rows."""
    n = sum(row[0] for row in table)
    return sum(row[0] * abs(row[1] - row[2]) for row in table if row[0]) / n if n else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--series", default="iter")
    ap.add_argument("--iterations", default="1-4")
    ap.add_argument("--name", default="first")
    ap.add_argument("--net", default=None, help="the checkpoint every variant starts from (default: stage A)")
    ap.add_argument("--steps", type=int, default=4000)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--processes", type=int, default=48)
    ap.add_argument("--variants", default=None, help="names, comma separated (default: all)")
    ap.add_argument("--keep-rows", action="store_true")
    ap.add_argument("--keep-nets", action="store_true", help="save the network of every variant as OUT/NAME.pt")
    ap.add_argument("--playout-threads", type=int, default=28)
    ap.add_argument("--playouts", type=int, default=40000, help="rows with a play-out by the baseline, for the variant that uses them")
    ap.add_argument("--prepare", action="store_true", help="build the rows and the play-outs of the chosen variants and stop (no GPU)")
    ap.add_argument("--held", type=int, default=4, help="record files of every iteration that are held out")
    a = ap.parse_args()
    run = os.path.abspath(a.run)
    lo, hi = (int(x) for x in a.iterations.split("-"))
    out = os.path.join(run, "compare", a.name)
    os.makedirs(out, exist_ok=True)
    device = gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    net_path = a.net or os.path.join(run, "stage_a", "main", "net.pt")

    train_files, held_files = [], []
    for i in range(lo, hi + 1):
        files = sorted(glob.glob(os.path.join(run, a.series, "%04d" % i, "games", "g-*.tkg")))
        assert len(files) > a.held, "iteration %d has only %d record files" % (i, len(files))
        held_files += files[-a.held:]                   # the episodes of --held worker threads
        train_files += files[:-a.held]
    import loop
    cfg = loop.config(run)
    # the policy target as the iterations themselves had it (a checkpoint may have changed the weight since)
    first_report = os.path.join(run, a.series, "%04d" % lo, "report.json")
    weight = json.load(open(first_report)).get("target_weight") if os.path.exists(first_report) else None
    common = dict(lam_short=cfg["lam_short"], cut_average=cfg["cut_average"], target_scale=weight or loop.target_weight(run, a.series, cfg))

    def block_of(name, files, source, horizon, result_share=0.0):
        path = os.path.join(out, "rows_" + name)
        if not os.path.exists(os.path.join(path, "done")):
            shutil.rmtree(path, ignore_errors=True)
            rows.build_block("selfplay", files, path, processes=a.processes, lam=1 - 1 / horizon, source=source, result_share=result_share, **common)
            open(os.path.join(path, "done"), "w").write("\n")
        return rows.Block(path)

    held = block_of("held", held_files, "mix", 128)
    held_idx = np.arange(len(held))
    held_real = E.has_real_result(held.take(held_idx)[0]["end"])
    result_path = os.path.join(out, "result.json")
    results = json.load(open(result_path)) if os.path.exists(result_path) else {}
    names = a.variants.split(",") if a.variants else [v[0] for v in VARIANTS]
    ck = torch.load(net_path, map_location="cpu", weights_only=False)
    for name, source, horizon, fate, result_share, playout_share in VARIANTS:
        if name not in names or name in results:
            continue
        block = block_of("%s_%d" % (source, horizon) + ("_result" if result_share else ""), train_files, source, horizon, result_share)
        if playout_share:
            indices, po = playouts(block, os.path.join(out, "playouts"), a.playouts, threads=a.playout_threads)
            block = with_playouts(block, indices, po, playout_share, os.path.join(out, "rows_%s_%d_playout" % (source, horizon)))
        if a.prepare:
            continue
        w = train.Losses(fate=fate, short=cfg["short_weight"], royal=cfg["royal_weight"], value_fraction=cfg["value_fraction"],
                         flagged_value_rows=bool(playout_share))
        net = model.Net(model.Config(**ck["config"]), server.tables_of(lib.Encoder())).to(device)
        tr = train.Trainer(net, device, lr=a.lr)
        tr.restore(ck)
        tr.set_lr(a.lr)
        window = train.Window()
        window.add(block)
        loader = train.Loader(window, a.batch, w, seed=1)
        for _ in range(a.steps):
            batch, targets = loader.next(device)
            tr.step(batch, targets, w)
        loader.close()
        r = train.clean(train.evaluate(net, device, held, held_idx, w, real_results=held_real))
        if a.keep_nets:
            torch.save(tr.checkpoint({"compare": a.name, "variant": name}), os.path.join(out, name + ".pt"))
        r.update(source=source, horizon=horizon, fate=fate, result_share=result_share, playout_share=playout_share, steps=a.steps, train_rows=len(block), held_rows=len(held), held_real_rows=int(held_real.sum()))
        r["real_calibration_error"] = calibration_error(r["real_calibration"]) if "real_calibration" in r else None
        results[name] = r
        json.dump(results, open(result_path + ".tmp", "w"), indent=1)
        os.replace(result_path + ".tmp", result_path)
        print(name, "done", flush=True)
        del net, tr
        torch.cuda.empty_cache()
    if a.prepare:
        return 0
    if not a.keep_rows:
        for path in glob.glob(os.path.join(out, "rows_*")):
            shutil.rmtree(path)

    f = lambda x, d=3: "-" if x is None or x != x else ("%." + str(d) + "f") % x
    keys = [("real_auc_value_64", "AUC <=64"), ("real_auc_value_256", "<=256"), ("real_auc_value_1024", "<=1024"), ("real_auc_value_more", "more"),
            ("real_auc_value", "all"), ("real_calibration_error", "calib. err."), ("loss_policy", "policy loss"), ("policy_first", "first move"),
            ("royal_auc_mover16", "royal AUC"), ("fate_auc", "fate AUC")]
    print("| variant | " + " | ".join(label for _k, label in keys) + " |")
    print("| --- |" + " --- |" * len(keys))
    for name, r in results.items():
        print("| %s | " % name + " | ".join(f(r.get(k)) for k, _l in keys) + " |")
    any_r = next(iter(results.values()), None)
    if any_r:
        print("| material | " + " | ".join(f(any_r.get(k.replace("value", "material"))) if "auc_value" in k else "" for k, _l in keys) + " |")
        print("held-out rows: %d, of them in episodes with a real result: %d" % (any_r["held_rows"], any_r["held_real_rows"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
