#!/usr/bin/env python3
"""Piece values refitted on games of the baseline player.

A logistic regression of the result of a decided game on the material of its positions:

    P(the mover wins) = sigmoid( sum over kinds k of w_k * (mover's pieces of kind k - opponent's)
                                 + w_second * (mover has a second royal - opponent has one) + w_move )

The weights are held near c * (mobility value) by a quadratic penalty, with c fitted first, so a
kind that is rare in the games keeps its mobility value. Output: values in units of the Pawn.
The table is a second opinion on az/data/piece_values.tsv; nothing reads it yet.

Usage: .venv/bin/python az/scripts/refit_values.py [SAMPLES.bin] [-o az/data/piece_values_refit.tsv]
"""
import argparse
import os
import sys

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "az", "python"))
from tkaz import lib  # noqa: E402

NNOT = 404


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("samples", nargs="?", default=os.path.join(ROOT, "az", "data", "samples", "baseline_train.bin"))
    ap.add_argument("-o", "--output", default=os.path.join(ROOT, "az", "data", "piece_values_refit.tsv"))
    ap.add_argument("--penalty", type=float, default=3.0)
    args = ap.parse_args()
    rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(ROOT, "az", "data", "piece_values.tsv"), encoding="utf-8")
            if not l.startswith("#") and not l.startswith("token\t")]
    last_royal = float([r for r in rows if r[0] == "last_royal"][0][1])
    rows = [r for r in rows if r[0] != "last_royal"]
    kinds = sorted({r[2] for r in rows})
    kind_of = np.array([kinds.index(r[2]) for r in rows])
    royal = np.array([r[4] == "royal" for r in rows])
    prior = np.zeros(len(kinds))
    for r in rows:
        prior[kinds.index(r[2])] = float(r[1])
    royal_kind = np.zeros(len(kinds), bool)
    royal_kind[kind_of[royal]] = True

    s = lib.read_samples(args.samples)
    keep = np.nonzero((s["end_kind"] == 0) & (s["stratum"] == 0))[0]
    X = np.zeros((len(keep), len(kinds)), np.float32)
    second = np.zeros(len(keep), np.float32)
    y = np.zeros(len(keep), np.float32)
    # token -> (kind, sign); the board holds engine ids: 1..404 Sente, 405..808 Gote
    kind_id = np.concatenate([[0], kind_of, kind_of])
    side = np.concatenate([[0], np.zeros(NNOT, int), np.ones(NNOT, int)])
    is_royal = np.concatenate([[False], royal, royal])
    for j, i in enumerate(keep):
        b = s["board"][i]
        occ = b[b > 0]
        mover = int(s["stm"][i])
        sign = np.where(side[occ] == mover, 1.0, -1.0)
        np.add.at(X[j], kind_id[occ], sign)
        roy = is_royal[occ]
        mine = int((roy & (side[occ] == mover)).sum())
        theirs = int((roy & (side[occ] != mover)).sum())
        second[j] = float(mine >= 2) - float(theirs >= 2)
        y[j] = 1.0 if s["result"][i] > 0 else 0.0
    X[:, royal_kind] = 0          # royals enter through `second` only
    games = len(np.unique(s["game"][keep]))
    Xt, st, yt = torch.tensor(X, dtype=torch.float64), torch.tensor(second, dtype=torch.float64), torch.tensor(y, dtype=torch.float64)
    pt = torch.tensor(np.where(royal_kind, 0.0, prior))

    def fit(params, loss_fn):
        opt = torch.optim.LBFGS(params, lr=1.0, max_iter=500, line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad()
            l = loss_fn()
            l.backward()
            return l
        opt.step(closure)
        return float(loss_fn().detach())

    bce = torch.nn.functional.binary_cross_entropy_with_logits
    # 1. one scale for the mobility values, a weight for the second royal, a weight for having the move
    c = torch.zeros(1, dtype=torch.float64, requires_grad=True)
    ws = torch.zeros(1, dtype=torch.float64, requires_grad=True)
    wm = torch.zeros(1, dtype=torch.float64, requires_grad=True)
    base = fit([c, ws, wm], lambda: bce(Xt @ (c * pt) + ws * st + wm, yt))
    # 2. every kind free, held near the scaled mobility value
    w = (c.detach() * pt).clone().requires_grad_(True)
    target = (c.detach() * pt)
    lam = args.penalty / len(keep)
    free = fit([w, ws, wm], lambda: bce(Xt @ w + ws * st + wm, yt) + lam * ((w - target) ** 2).sum() / max(float(c.detach() ** 2), 1e-12))
    final = float(bce(Xt @ w + ws * st + wm, yt))
    wn = w.detach().numpy()
    scale = float(c.detach())
    pawn = scale            # the unit: what the scaled mobility table calls one Pawn
    value = wn / pawn
    print('scale c = %.5f per Pawn of mobility value; fitted Pawn weight %.5f; second royal %.4f; move %.4f' % (scale, wn[kinds.index('Pawn')], float(ws), float(wm)))
    counts = np.abs(X).sum(0)
    nonroyal = ~royal_kind
    corr = np.corrcoef(np.log(prior[nonroyal]), np.log(np.clip(value[nonroyal], 1e-3, None)))[0, 1]
    with open(args.output, "w", encoding="utf-8") as out:
        out.write("# Piece values refitted on games of the baseline player. Made by az/scripts/refit_values.py.\n")
        out.write("# %d positions of %d decided games (%s). Cross-entropy: 0.6931 guessing, %.4f with the mobility values and one scale, %.4f refitted.\n"
                  % (len(keep), games, os.path.relpath(args.samples, ROOT), base, final))
        out.write("# A second royal is worth %.1f Pawns by the same regression (the table in use says %.1f); having the move, %.2f.\n"
                  % (float(ws) / pawn, float(rows[0][1]), float(wm) / pawn))
        out.write("# Correlation of log value with the mobility table over the %d kinds that are not royals: %.3f.\n" % (int(nonroyal.sum()), corr))
        out.write("kind\tvalue_refit\tvalue_mobility\tsum_of_count_differences\n")
        for k in np.argsort(-value):
            if not royal_kind[k]:
                out.write("%s\t%.3f\t%.3f\t%d\n" % (kinds[k], value[k], prior[k], counts[k]))
    print(open(args.output).read().split("kind\t")[0])
    order = [k for k in np.argsort(-value) if nonroyal[k]]
    print("highest:", ", ".join("%s %.1f (%.1f)" % (kinds[k], value[k], prior[k]) for k in order[:10]))
    print("lowest:", ", ".join("%s %.2f (%.2f)" % (kinds[k], value[k], prior[k]) for k in order[-6:]))
    print("last royal in use: %.0f" % last_royal)


if __name__ == "__main__":
    main()
