#!/usr/bin/env python3
"""The network's move scorer and its helpers against slow loops. Runs on the CPU.

    .venv/bin/python az/python/tests/test_model.py
"""
import gzip
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tkaz import data, lib, model  # noqa: E402

failures = 0


def check(cond, what):
    global failures
    if not cond:
        failures += 1
        print("FAILED:", what)


def positions(enc, count):
    """Positions of the golden games, spread over a file."""
    path = os.path.join(lib.ROOT, "golden", "positions-games-01.txt.gz")
    sfens = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("sfen "):
                sfens.append(line[5:].strip())
    step = max(1, len(sfens) // count)
    recs = np.concatenate([enc.sample_from_sfen(s) for s in sfens[::step][:count]])
    return recs


def slow_scores(net, f, board, mv):
    """score_moves without the move features, one move at a time."""
    q, k, qp, kp, qc, kc = (lin(f) for lin in (net.q, net.k, net.qp, net.kp, net.qc, net.kc))
    kbar = net.kbar(f.mean(1)).reshape(f.shape[0], 3, -1)
    out = []
    caps = {}
    for m, sq in zip(mv["cap_move"].tolist(), mv["cap_sq"].tolist()):
        caps.setdefault(m, []).append(sq)
    for i in range(len(mv["batch"])):
        b, s, t, fl = int(mv["batch"][i]), int(mv["from"][i]), int(mv["to"][i]), int(mv["flags"][i])
        returning = bool(fl & lib.FLAG_RETURNING)
        check(returning == (s == lib.NO_SQUARE) and returning == (t == lib.NO_SQUARE), "a returning move has no squares")
        if returning:
            x = (net.u[0] * kbar[b, 0]).sum()
            for sq in caps.get(i, []):
                x = x + (net.u[2] * kc[b, sq]).sum()
        else:
            x = (q[b, s] * k[b, t]).sum()
            if fl & lib.FLAG_PROMOTE:
                x = x + (qp[b, s] * kp[b, t]).sum()
            for sq in caps.get(i, []):
                x = x + (qc[b, s] * kc[b, sq]).sum()
        out.append(x)
    return torch.stack(out)


def main():
    torch.manual_seed(1)
    enc = lib.Encoder(threads=4)
    value, last_royal = enc.value_table()
    tables = {"descriptor": enc.descriptor_table(), "value": value, "last_royal": last_royal, "promotion": enc.promotion_table()}
    recs = positions(enc, 6)
    e = enc.encode(recs)
    batch, labels = data.to_torch(recs, e, torch.device("cpu"))
    mv = batch["moves"]
    n = len(recs)
    print("%d positions, %d moves, %d emptied squares" % (n, len(mv["from"]), len(mv["cap_sq"])))

    # the royal flag and the owner flag of the descriptor table
    net = model.Net(model.Config.of_size("S", trunk="R"), tables).eval()
    royal_tokens = sorted(int(i) for i in net.royal.nonzero().squeeze(1))
    names = [l.split("\t") for l in open(os.path.join(lib.ROOT, "az", "data", "piece_values.tsv"), encoding="utf-8")
             if not l.startswith("#") and not l.startswith("token\t") and not l.startswith("last_royal")]
    expect = sorted([1 + i for i, r in enumerate(names) if r[4] == "royal"] + [405 + i for i, r in enumerate(names) if r[4] == "royal"])
    check(royal_tokens == expect, "royal tokens %s, expected %s" % (royal_tokens, expect))
    check(bool(net.mine[1:405].all()) and not bool(net.mine[405:].any()), "owner flag")

    # log-softmax over the moves of each position
    logits = torch.randn(len(mv["from"]), dtype=torch.float32)
    got = model.segment_log_softmax(logits, mv["batch"], n)
    begin = e["move_begin"]
    for i in range(n):
        want = torch.log_softmax(logits[begin[i]:begin[i + 1]], 0)
        check(torch.allclose(got[begin[i]:begin[i + 1]], want, atol=1e-5), "log-softmax of position %d" % i)

    for trunk, kw in (("R", {}), ("H", {"attn_pos": "offset"}), ("H", {"attn_pos": "embed"}), ("T", {"t_layers": 2})):
        net = model.Net(model.Config.of_size("S", trunk=trunk, **kw), tables).eval()
        # give the zero-initialised parts weights, or the test sees nothing of them
        with torch.no_grad():
            for p in net.parameters():
                if float(p.abs().sum()) == 0:
                    p.normal_(0, 0.05)
        with torch.no_grad():
            f, feats = net.trunk(batch["board"], batch["planes"], batch["global"])
            net.cfg.use_phi = False
            fast = net.score_moves(f, feats, batch["board"], mv)
            slow = slow_scores(net, f, batch["board"], mv)
            check(torch.allclose(fast, slow, atol=1e-3, rtol=1e-3), "%s %s: move scores against the loop (max difference %.2e)" % (
                trunk, kw, float((fast - slow).abs().max())))
            net.cfg.use_phi = True
            out = net(batch)
            check(all(torch.isfinite(v).all() for v in out.values()), "%s: finite outputs" % trunk)
            # a position gives the same outputs alone as in a batch
            for i in (0, n - 1):
                one, _ = data.to_torch(recs[i:i + 1], enc.encode(recs[i:i + 1]), torch.device("cpu"))
                o = net(one)
                check(torch.allclose(o["policy"], out["policy"][begin[i]:begin[i + 1]], atol=2e-3, rtol=2e-3), "%s %s: policy of position %d alone (%.2e)" % (
                    trunk, kw, i, float((o["policy"] - out["policy"][begin[i]:begin[i + 1]]).abs().max())))
                check(torch.allclose(o["value"][0], out["value"][i], atol=2e-3, rtol=2e-3), "%s %s: value of position %d alone" % (trunk, kw, i))
        # the move features: spot checks against the encoder's arrays
        phi = net.move_features(feats, batch["board"], mv)
        check(phi.shape == (len(mv["from"]), model.PHI), "phi has %d columns" % model.PHI)
        check(torch.equal(phi[:, 12], mv["royals_captured"].float()), "phi: royals captured")
        check(torch.equal(phi[:, 17], (mv["flags"] & lib.FLAG_PROMOTE).bool().float()), "phi: promotion")
    # phi: value taken, by a loop, on the first position
    net = model.Net(model.Config.of_size("S", trunk="R"), tables).eval()
    with torch.no_grad():
        _, feats = net.trunk(batch["board"], batch["planes"], batch["global"])
        phi = net.move_features(feats, batch["board"], mv)
    codes = e["planes"][:, 13].astype(np.float64)
    took = np.zeros(len(e["from"]))
    lost = np.zeros(len(e["from"]))
    pos_of = np.repeat(np.arange(n), np.diff(begin))
    for m, sq in zip(e["cap_move"], e["cap_sq"]):
        v = 2.0 ** (codes[pos_of[m], sq] / 16) - 1
        if e["board"][pos_of[m], sq] > lib.NNOT:
            took[m] += v
        else:
            lost[m] += v
    check(np.allclose(phi[:, 0].numpy(), np.log2(1 + took) / 12, atol=1e-4), "phi: value taken")
    check(np.allclose(phi[:, 1].numpy(), np.log2(1 + lost) / 12, atol=1e-4), "phi: own value lost")
    print("%d failures" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
