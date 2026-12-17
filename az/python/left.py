#!/usr/bin/env python3
"""The plies to the end of the game: a head on the frozen network, from the records (az/REPORT_restart.md,
section 18; step 0 of the remedy of 17.8). Nothing here changes a network of the series.

    P="CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/left.py"
    $P features --run RUN --net 36 --iterations 21-36          # the body's features of the network on rows of self-play
    $P head --run RUN --net 36                                 # the heads on them, and how they do on episodes held out
    $P games --run RUN --net 36 --match "label=PREFIX,..."     # along the games of a match with a lead that holds
    $P sisters --run RUN --net 36 --match "label=PREFIX"       # between the root moves of decided positions
    $P net --run RUN --net 36                                  # the network files a server answers the nearness with (step 1)
    # step 1, with a build of the search that has the bonus (TKAZ_BUILD=.../az/build_near):
    $P finish --run RUN --net 36 --set finish_iter2_0036 --arm left    # the finishing test of the checkpoint, the side ahead with the bonus
    $P on --run RUN --arm left                                         # the last positions of games at the move limit, played on with the bonus
    .venv/bin/python az/python/left.py finished --run RUN --sets finish_iter2_0036,finish_fixed_iter2_0036
    .venv/bin/python az/python/left.py played --run RUN
    .venv/bin/python az/python/left.py table --run RUN --net 36

The head: one linear layer on the 256 numbers of the network's body (the layer the value head reads),
over classes of the plies to the end of the game, spaced by the logarithm (two classes for a factor
of two). An episode that ended gives its class; an episode that was cut at its horizon gives a lower
bound: the loss is minus the logarithm of the probability of all classes from the bound up. The
number the search would use is the mean of log2(plies to the end) under the head.

Next to it, the heads the network has already: a royal of the mover's opponent captured within 16 and
within 64 plies (and of the mover). To measure their noise the same linear layer is trained anew on
the same features for these targets.

Every head is trained three times: on all episodes that are not held out, and on each half of them
(the episodes split by a hash). What two halves agree on between the root moves of one position is
signal of the features; what they do not is noise of the head.

Everything is written to RUN/probe/left.
"""
import argparse
import glob
import json
import multiprocessing
import os
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import archive as A  # noqa: E402
from tkaz import lib, records, rows  # noqa: E402

# classes of the plies to the end: [EDGES[k], EDGES[k + 1])
EDGES = np.array(sorted(set(int(round(2 ** (k / 2))) for k in range(0, 27))) + [1 << 30])
K = len(EDGES) - 1
TOP = 10000.0                                   # the move limit: the upper end of the last class
CENTERS = np.array([0.5 * (np.log2(EDGES[k]) + np.log2(min(EDGES[k + 1], TOP) - 1 if EDGES[k + 1] - EDGES[k] > 1 else EDGES[k])) for k in range(K)])
HORIZON = {A.START_O: 512, A.START_M: 512, A.START_E: 1024, A.START_FULL: 6000}
REAL_ENDS = None        # set in ends(): the ends of an episode that are an end of the game


def ends():
    global REAL_ENDS
    if REAL_ENDS is None:
        REAL_ENDS = np.array([k for k in range(len(records.END_NAMES)) if records.END_NAMES[k] != "truncated"])
    return REAL_ENDS


def class_of(plies):
    return np.clip(np.searchsorted(EDGES, np.maximum(np.asarray(plies), 1), side="right") - 1, 0, K - 1)


def out_dir(run):
    d = os.path.join(os.path.abspath(run), "probe", "left")
    os.makedirs(d, exist_ok=True)
    return d


def net_path(run, net, series="iter2"):
    import loop
    return net if os.path.exists(str(net)) else os.path.join(loop.iteration_dir(os.path.abspath(run), series, int(net)), "net.pt")


def tag_of(net):
    return ("%04d" % int(net)) if str(net).isdigit() else os.path.basename(os.path.dirname(os.path.abspath(str(net))))


# ---------------------------------------------------------------- the body's features

class Body:
    """The frozen network up to its body, and the heads it has."""

    def __init__(self, path, device=None, threads=16):
        import torch
        import loop
        self.torch = torch
        self.device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.net, _ck = loop.load_net(path, self.device)
        self.net.eval()
        self.enc = lib.Encoder(threads=threads)

    def __call__(self, samples, batch=384):
        """(h [n, 256] float16, value [n, 3] probabilities for the mover, royals [n, 4] probabilities: a royal of
        the mover is captured within 16, 64 plies, then of the opponent)."""
        torch, net = self.torch, self.net
        from tkaz import train
        hs, vs, rs = [], [], []
        with torch.inference_mode():
            for a in range(0, len(samples), batch):
                e = self.enc.encode(samples[a:a + batch])
                b, _ = train.to_torch(e, None, self.device)
                del b["moves"]
                with torch.autocast(self.device.type, dtype=torch.float16, enabled=self.device.type == "cuda"):
                    glob = net.globals_of(b["board"], b["planes"], b["global"])
                    f, _feats = net.trunk(b["board"], b["planes"], glob)
                    h = net.pooled(f, b["board"], glob)
                    v = torch.softmax(net.value(h).float(), 1)
                    r = torch.sigmoid(net.royals(h).float())
                hs.append(h.to(torch.float16).cpu().numpy())
                vs.append(v.cpu().numpy())
                rs.append(r.cpu().numpy())
        cat = lambda x, shape: np.concatenate(x) if x else np.zeros(shape, np.float32)
        return cat(hs, (0, 256)).astype(np.float16), cat(vs, (0, 3)), cat(rs, (0, 4))


META = np.dtype([("iteration", "<u2"), ("part", "<u2"), ("game", "<u4"), ("ply", "<u4"), ("plies_to_end", "<u4"), ("end", "u1"), ("start_kind", "u1"),
                 ("kind", "u1"), ("pieces", "<u2"), ("mix", "<f4"), ("royal", "u1", (4,)), ("fold", "u1")])


def fold_of(iteration, part, game):
    """0, 1: the two halves the heads are trained on; 2: held out (a fifth of the episodes)."""
    x = zlib.crc32(("%d/%d/%d" % (iteration, part, game)).encode()) % 10
    return 2 if x < 2 else x % 2


def features_main(a):
    import loop
    run = os.path.abspath(a.run)
    body = Body(net_path(run, a.net, a.series))
    lo, hi = (int(x) for x in a.iterations.split("-"))
    metas, hs, vs, rs = [], [], [], []
    for i in range(lo, hi + 1):
        block = rows.Block(os.path.join(loop.iteration_dir(run, a.series, i), "rows"))
        for p, part in enumerate(block.rows):
            if (p + i) % a.one_in:
                continue
            r = np.asarray(part)
            r = r[r["source"] == rows.SOURCE_SELFPLAY]
            m = np.zeros(len(r), META)
            m["iteration"], m["part"] = i, p
            for name in ("game", "ply", "plies_to_end", "end", "start_kind", "kind", "royal"):
                m[name] = r[name]
            m["pieces"] = (r["sample"]["board"] > 0).sum(1)
            m["mix"] = r["mix"][:, 0] - r["mix"][:, 2]
            m["fold"] = [fold_of(i, p, int(g)) for g in r["game"]]
            h, v, ro = body(r["sample"])
            metas.append(m), hs.append(h), vs.append(v), rs.append(ro)
        print("iteration %d: %d rows so far" % (i, sum(len(m) for m in metas)), flush=True)
    path = os.path.join(out_dir(run), "features_%s.npz" % tag_of(a.net))
    np.savez(path, meta=np.concatenate(metas), h=np.concatenate(hs), value=np.concatenate(vs), royals=np.concatenate(rs))
    print(path)


# ---------------------------------------------------------------- the heads

def fit(h, loss_of, outputs, epochs=40, batch=4096, lr=1e-2, seed=0, device=None, mean=None, std=None, bias=None):
    """A linear layer on standardised features, by Adam with one cycle of the rate. loss_of(logits, index) ->
    scalar. bias: where the layer's bias starts (the logits of the classes' frequencies), so that the rare
    classes do not have to be found by the rate. Returns (weight [outputs, 256], bias) for the features as
    they are (the standardisation folded in)."""
    import torch
    device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(seed)
    x = torch.as_tensor(h.astype(np.float32), device=device)
    mean = x.mean(0) if mean is None else mean
    std = x.std(0).clamp(min=1e-3) if std is None else std
    x = (x - mean) / std
    lin = torch.nn.Linear(x.shape[1], outputs).to(device)
    torch.nn.init.zeros_(lin.weight)
    torch.nn.init.zeros_(lin.bias)
    if bias is not None:
        with torch.no_grad():
            lin.bias.copy_(torch.as_tensor(np.asarray(bias, np.float32), device=device))
    opt = torch.optim.AdamW(lin.parameters(), lr=lr, weight_decay=1e-4)
    steps = epochs * ((len(x) + batch - 1) // batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps, pct_start=0.05)
    g = torch.Generator(device=device)
    g.manual_seed(seed)
    for _e in range(epochs):
        perm = torch.randperm(len(x), device=device, generator=g)
        for s in range(0, len(x), batch):
            idx = perm[s:s + batch]
            loss = loss_of(lin(x[idx]), idx)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
    w = (lin.weight / std[None, :]).detach()
    b = (lin.bias - (lin.weight * (mean / std)[None, :]).sum(1)).detach()
    return w.cpu().numpy().astype(np.float32), b.cpu().numpy().astype(np.float32)


def class_frequencies(cls, exact, rounds=50):
    """The shares of the classes over all rows when a cut row may be in any class from its own up: the
    estimate that makes what was seen most likely, by repeated counting."""
    p = np.full(K, 1.0 / K)
    n_exact = np.bincount(cls[exact], minlength=K).astype(np.float64)
    n_cut = np.bincount(cls[~exact], minlength=K).astype(np.float64)        # by the class of the bound
    for _ in range(rounds):
        tail = np.cumsum(p[::-1])[::-1]                                     # the share of the classes from k up
        counts = n_exact.copy()
        for c in range(K):
            if n_cut[c]:
                counts[c:] += n_cut[c] * p[c:] / tail[c]
        p = np.maximum(counts / counts.sum(), 1e-9)
        p /= p.sum()
    return p


def left_loss(cls, exact, device):
    """The loss of the plies to the end: an ended episode gives its class, a cut one all classes from its own up."""
    import torch
    cls = torch.as_tensor(cls.astype(np.int64), device=device)
    exact = torch.as_tensor(exact, device=device)
    above = torch.arange(K, device=device)[None, :] >= cls[:, None]          # [n, K]: the classes a cut episode allows

    def loss_of(logits, idx):
        logp = torch.log_softmax(logits, 1)
        own = logp.gather(1, cls[idx][:, None]).squeeze(1)
        tail = torch.logsumexp(logp.masked_fill(~above[idx], -1e30), 1)
        return -torch.where(exact[idx], own, tail).mean()
    return loss_of


def royal_loss(target, device):
    """The network's own loss on a royal captured within the horizons: 0 no, 1 yes, 2 not known."""
    import torch
    t = torch.as_tensor(target.astype(np.int64), device=device)

    def loss_of(logits, idx):
        y = t[idx]
        known = y < 2
        return torch.nn.functional.binary_cross_entropy_with_logits(logits[known], (y[known] == 1).float())
    return loss_of


def apply_left(head, h):
    """(m: the mean of log2(plies to the end), p [n, K])."""
    z = h.astype(np.float32) @ head["w"].T + head["b"]
    z -= z.max(1, keepdims=True)
    p = np.exp(z)
    p /= p.sum(1, keepdims=True)
    return p @ CENTERS, p


def apply_royal(head, h):
    return 1 / (1 + np.exp(-(h.astype(np.float32) @ head["w"].T + head["b"])))


def ranks(x):
    """The ranks of x from 1, equal values with their mean rank."""
    _u, inverse, counts = np.unique(np.asarray(x, np.float64), return_inverse=True, return_counts=True)
    last = np.cumsum(counts)
    return (last - (counts - 1) / 2.0)[inverse]


def spearman(x, y):
    """The rank correlation; None if it is not defined."""
    if len(x) < 3:
        return None
    a, b = ranks(x), ranks(y)
    if a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def auc(score, positive):
    from tkaz import train
    return train.auc(np.asarray(score, np.float64), np.asarray(positive, bool))


def concordance(m, plies, exact, pairs=400000, seed=0):
    """Of pairs of rows whose order by the plies to the end is known (the shorter one ended), the share the head orders alike."""
    rng = np.random.default_rng(seed)
    i, j = rng.integers(len(m), size=pairs), rng.integers(len(m), size=pairs)
    known = ((plies[i] < plies[j]) & exact[i]) | ((plies[j] < plies[i]) & exact[j])
    i, j = i[known], j[known]
    right = (m[i] < m[j]) == (plies[i] < plies[j])
    return float(right.mean()), int(known.sum())


def head_main(a):
    import torch
    run = os.path.abspath(a.run)
    d, tag = out_dir(run), tag_of(a.net)
    z = np.load(os.path.join(d, "features_%s.npz" % tag))
    meta, h = z["meta"], z["h"]
    exact = np.isin(meta["end"], ends())
    plies = meta["plies_to_end"].astype(np.int64)
    cls = class_of(plies)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    heads = {}
    for name, sel in (("all", meta["fold"] < 2), ("half0", meta["fold"] == 0), ("half1", meta["fold"] == 1)):
        idx = np.nonzero(sel)[0]
        w, b = fit(h[idx], left_loss(cls[idx], exact[idx], device), K, seed=a.seed, device=device, bias=np.log(class_frequencies(cls[idx], exact[idx])))
        heads["left_" + name] = {"w": w, "b": b}
        rate = np.array([np.clip((meta["royal"][idx][:, k] == 1).sum() / max(1, (meta["royal"][idx][:, k] < 2).sum()), 1e-4, 1 - 1e-4) for k in range(4)])
        w, b = fit(h[idx], royal_loss(meta["royal"][idx], device), 4, seed=a.seed, device=device, bias=np.log(rate / (1 - rate)))
        heads["royal_" + name] = {"w": w, "b": b}
        print("trained on %s: %d rows" % (name, len(idx)), flush=True)
    np.savez(os.path.join(d, "heads_%s.npz" % tag), edges=EDGES, centers=CENTERS, **{"%s_%s" % (n, k): v for n, x in heads.items() for k, v in x.items()})

    # ---- how the heads do on the episodes held out
    held = meta["fold"] == 2
    hm, hh, hp, he = meta[held], h[held], plies[held], exact[held]
    m, p = apply_left(heads["left_all"], hh)
    m0, _ = apply_left(heads["left_half0"], hh)
    m1, _ = apply_left(heads["left_half1"], hh)
    r_net = z["royals"][held]
    r_all = apply_royal(heads["royal_all"], hh)
    out = {"network": net_path(run, a.net, a.series), "rows": int(len(meta)), "rows_trained_on": int((meta["fold"] < 2).sum()), "rows_held_out": int(held.sum()),
           "episodes_held_out": int(len(np.unique(hm["iteration"].astype(np.int64) * 1000000000 + hm["part"].astype(np.int64) * 1000000 + hm["game"]))), "ended": float(he.mean()), "classes": K,
           "edges": [int(x) for x in EDGES[:-1]]}
    ended = he
    logp = np.log2(np.maximum(hp, 1))
    conc, pairs = concordance(m, hp, he)
    out["order"] = {
        "spearman_ended": spearman(m[ended], logp[ended]), "concordance": conc, "pairs": pairs,
        "spearman_ended_pieces": spearman(hm["pieces"][ended], logp[ended]), "concordance_pieces": concordance(hm["pieces"].astype(float), hp, he)[0],
        "spearman_ended_value": spearman(-np.abs(hm["mix"][ended]), logp[ended]), "concordance_value": concordance(-np.abs(hm["mix"]).astype(float), hp, he)[0],
        "spearman_ended_royal64": spearman(-np.maximum(r_net[ended, 1], r_net[ended, 3]), logp[ended]),
        "concordance_royal64": concordance(-np.maximum(r_net[:, 1], r_net[:, 3]).astype(float), hp, he)[0],
        "halves_agree": float(np.corrcoef(m0, m1)[0, 1]), "rmse_log2_ended": float(np.sqrt(np.mean((m[ended] - logp[ended]) ** 2)))}
    # by the real plies to the end (ended episodes): what the head says
    out["by_real_plies"] = []
    for lo, hi in ((1, 16), (16, 64), (64, 256), (256, 1024), (1024, 100000)):
        s = ended & (hp >= lo) & (hp < hi)
        if s.any():
            out["by_real_plies"].append({"from": lo, "to": hi, "rows": int(s.sum()), "plies_by_the_head": [float(2 ** x) for x in np.percentile(m[s], [25, 50, 75])],
                                         "royal64_of_either": float(np.maximum(r_net[s, 1], r_net[s, 3]).mean())})
    # calibration: the game ends within X plies, on the rows that have X plies left before the horizon of their episode
    horizon = np.array([HORIZON.get(int(k), 0) for k in hm["start_kind"]])
    out["within"] = []
    for x in (16, 64, 256, 512):
        s = (hm["ply"].astype(np.int64) + x <= horizon)
        if s.sum() < 100:
            continue
        said = p[:, EDGES[:-1] < x].sum(1)          # the classes that begin under x (the class that holds x counts in part: see the edges)
        yes = he & (hp < x)
        row = {"plies": x, "rows": int(s.sum()), "ends": float(yes[s].mean()), "said": float(said[s].mean()), "auc": auc(said[s], yes[s]), "bins": []}
        for blo, bhi in ((0, 0.05), (0.05, 0.2), (0.2, 0.5), (0.5, 0.8), (0.8, 1.01)):
            b = s & (said >= blo) & (said < bhi)
            if b.any():
                row["bins"].append({"said_from": blo, "said_to": bhi, "rows": int(b.sum()), "said": float(said[b].mean()), "ends": float(yes[b].mean())})
        out["within"].append(row)
    # decided positions (the search's value 0.9 or more for a side): the same order
    dec = np.abs(hm["mix"]) >= 0.9
    out["decided"] = {"rows": int(dec.sum()), "ended": float(he[dec].mean()), "spearman_ended": spearman(m[dec & ended], logp[dec & ended]),
                      "concordance": concordance(m[dec], hp[dec], he[dec])[0], "concordance_pieces": concordance(hm["pieces"][dec].astype(float), hp[dec], he[dec])[0],
                      "concordance_royal64": concordance(-np.maximum(r_net[dec, 1], r_net[dec, 3]).astype(float), hp[dec], he[dec])[0]}
    # the royal heads: the network's own against the same layer trained anew
    known = hm["royal"] < 2
    out["royal_heads"] = {name: {"auc_network": auc(r_net[known[:, k], k], hm["royal"][known[:, k], k] == 1), "auc_trained_anew": auc(r_all[known[:, k], k], hm["royal"][known[:, k], k] == 1),
                                 "rate": float((hm["royal"][known[:, k], k] == 1).mean()), "correlation": float(np.corrcoef(r_net[:, k], r_all[:, k])[0, 1])}
                          for k, name in enumerate(("mover_16", "mover_64", "opponent_16", "opponent_64"))}
    json.dump(out, open(os.path.join(d, "head_%s.json" % tag), "w"), indent=1)
    head_table(out)


def head_table(out):
    o = out["order"]
    print("\n%d rows (%d held out, in %d episodes; %.0f %% of the held-out rows are in an episode that ended)" % (
        out["rows"], out["rows_held_out"], out["episodes_held_out"], 100 * out["ended"]))
    print("\n| Predictor of the plies to the end, on episodes held out | Rank correlation with the real plies (ended episodes) | Pairs with a known order that it orders right |")
    print("| --- | --- | --- |")
    for name, key in (("The head", ""), ("Pieces on the board", "_pieces"), ("The search's value, its size", "_value"), ("The network's head: a royal captured within 64 plies", "_royal64")):
        print("| %s | %.3f | %.1f %% |" % (name, o["spearman_ended" + key], 100 * o["concordance" + key]))
    print("\nThe two halves' heads agree with a correlation of %.3f; error of the head on ended episodes: %.2f in log2 (a factor of %.1f)." % (
        o["halves_agree"], o["rmse_log2_ended"], 2 ** o["rmse_log2_ended"]))
    print("\n| Real plies to the end | Rows | Plies by the head, median (quartiles) | A royal captured within 64 plies, by the network's head |")
    print("| --- | --- | --- | --- |")
    for r in out["by_real_plies"]:
        q = r["plies_by_the_head"]
        print("| %d to %d | %d | %.0f (%.0f to %.0f) | %.2f |" % (r["from"], r["to"] - 1, r["rows"], q[1], q[0], q[2], r["royal64_of_either"]))
    print("\n| The game ends within | Rows with that many plies before their horizon | It does | The head says | AUC | " + " | ".join("said %.2f to %.2f" % b for b in ((0, 0.05), (0.05, 0.2), (0.2, 0.5), (0.5, 0.8), (0.8, 1.0))) + " |")
    print("| --- |" + " --- |" * 9)
    for r in out["within"]:
        bins = {b["said_from"]: b for b in r["bins"]}
        print("| %d plies | %d | %.1f %% | %.1f %% | %.3f | %s |" % (r["plies"], r["rows"], 100 * r["ends"], 100 * r["said"], r["auc"], " | ".join(
            "%.0f %% (%d)" % (100 * bins[k]["ends"], bins[k]["rows"]) if k in bins else "-" for k in (0, 0.05, 0.2, 0.5, 0.8))))
    dd = out["decided"]
    print("\nDecided positions (the search's value 0.9 or more for a side): %d rows, %.0f %% in an episode that ended; rank correlation %.3f; pairs ordered right: the head %.1f %%, pieces %.1f %%, royal within 64 %.1f %%." % (
        dd["rows"], 100 * dd["ended"], dd["spearman_ended"], 100 * dd["concordance"], 100 * dd["concordance_pieces"], 100 * dd["concordance_royal64"]))
    print("\n| A royal captured | Rate | AUC of the network's head | of the layer trained anew | Correlation of the two |")
    print("| --- | --- | --- | --- | --- |")
    for name, r in out["royal_heads"].items():
        print("| %s | %.1f %% | %.3f | %.3f | %.3f |" % (name.replace("_", ", within "), 100 * r["rate"], r["auc_network"], r["auc_trained_anew"], r["correlation"]))


def load_heads(run, net):
    z = np.load(os.path.join(out_dir(run), "heads_%s.npz" % tag_of(net)))
    return {n: {"w": z[n + "_w"], "b": z[n + "_b"]} for n in ("left_all", "left_half0", "left_half1", "royal_all", "royal_half0", "royal_half1")}


# ---------------------------------------------------------------- along the games of a match with a lead that holds

ALONG = np.dtype([("match", "u1"), ("game", "<u4"), ("limit", "?"), ("won", "?"), ("ahead_is_a", "?"), ("since_lead", "<u4"), ("to_end", "<u4"), ("lead_plies", "<u4"),
                  ("pieces", "<u2"), ("value", "<f4")])


def along_file(args):
    """Of every game of the file with a lead that holds (limit.lead_of): up to `per_game` positions after the
    lead began at which the side ahead moves, evenly spaced. Returns (ALONG records, their samples)."""
    import limit
    path, match, file_index, per_game = args
    enc = rows.encoder()
    recs, samples = [], []
    for game_index, game in enumerate(records.read_games(path), 100000 * file_index):
        h, n = game.header, game.moves
        if n == 0:
            continue
        sente_first = game.start_sfen.split()[1] == "b"
        sente_agent = int(h["sente_agent"])
        t = np.arange(n)
        agent_of = np.where((t % 2 == 0) == sente_first, sente_agent, 1 - sente_agent)
        plies = game.plies[:n]
        mover = plies["mix"][:, 0].astype(np.float64) - plies["mix"][:, 2].astype(np.float64)
        lead_from, lead_side = limit.lead_of(np.where(agent_of == 0, mover, -mover))
        if lead_from is None:
            continue
        winner = int(h["winner"])
        won_by = -1 if winner < 0 else (sente_agent if winner == 0 else 1 - sente_agent)
        idx = np.nonzero((t >= lead_from) & (agent_of == lead_side) & (plies["kind"] == records.KIND_SEARCHED))[0]
        if not len(idx):
            continue
        idx = np.unique(idx[np.linspace(0, len(idx) - 1, min(per_game, len(idx))).astype(np.int64)]).astype(np.uint32)
        sm, _r, _f = enc.replay(game.raw, idx)
        r = np.zeros(len(idx), ALONG)
        r["match"], r["game"], r["limit"], r["won"], r["ahead_is_a"] = match, game_index, records.END_NAMES[int(h["end"])] == "move-limit", won_by == lead_side, lead_side == 0
        r["since_lead"], r["to_end"], r["lead_plies"] = idx - lead_from, n - idx, n - lead_from
        r["pieces"], r["value"] = (sm["board"] > 0).sum(1), mover[idx]
        recs.append(r), samples.append(sm)
    if not recs:
        return np.zeros(0, ALONG), np.zeros(0, lib.SAMPLE)
    return np.concatenate(recs), np.concatenate(samples)


SINCE = [(0, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 100000)]
TO_WIN = [(1, 16), (16, 64), (64, 256), (256, 1024), (1024, 4096), (4096, 100000)]


def along_summary(r, m, royal):
    """r: ALONG records; m: the head's mean log2 plies to the end; royal [n, 2]: a royal of the mover's opponent
    (the side behind) is captured within 16, within 64 plies, by the network's head."""
    out = {"positions": int(len(r)), "games": int(len(np.unique(r["game"]))), "won": int(len(np.unique(r["game"][r["won"]]))), "at_the_limit": int(len(np.unique(r["game"][r["limit"]])))}
    won, lim = r["won"], r["limit"]
    logw = np.log2(np.maximum(r["to_end"], 1))
    scores = {"left": m, "royal16": -royal[:, 0], "royal64": -royal[:, 1], "pieces": r["pieces"].astype(float)}       # each: higher means farther from the end
    out["won_order"] = {k: spearman(v[won], logw[won]) for k, v in scores.items()}
    # within a game: does the number fall as the lead goes on
    out["within_game"] = {}
    for k, v in scores.items():
        rho = {"won": [], "limit": []}
        first_last = {"won": [], "limit": []}
        for g in np.unique(r["game"]):
            s = r["game"] == g
            if s.sum() < 8 or not (r["won"][s][0] or r["limit"][s][0]):
                continue
            key = "won" if r["won"][s][0] else "limit"
            x = spearman(r["since_lead"][s], v[s])
            if x is not None and x == x:
                rho[key].append(x)
            q = max(1, int(s.sum()) // 4)
            first_last[key].append((float(np.mean(v[s][:q])), float(np.mean(v[s][-q:]))))
        out["within_game"][k] = {key: {"games": len(rho[key]), "falls": float(np.mean(np.array(rho[key]) < 0)) if rho[key] else None,
                                       "rank_correlation": float(np.median(rho[key])) if rho[key] else None,
                                       "first_quarter": float(np.median([a for a, _b in first_last[key]])) if first_last[key] else None,
                                       "last_quarter": float(np.median([b for _a, b in first_last[key]])) if first_last[key] else None} for key in rho}
    out["by_plies_to_the_win"] = []
    for lo, hi in TO_WIN:
        s = won & (r["to_end"] >= lo) & (r["to_end"] < hi)
        if s.any():
            out["by_plies_to_the_win"].append({"from": lo, "to": hi, "positions": int(s.sum()), "plies_by_the_head": [float(2 ** x) for x in np.percentile(m[s], [25, 50, 75])],
                                               "royal16": float(royal[s, 0].mean()), "royal64": float(royal[s, 1].mean()), "pieces": float(np.median(r["pieces"][s]))})
    # at equal time since the lead began: the games that are won later, and the games that reach the limit
    out["won_or_limit"] = []
    for lo, hi in SINCE:
        s = (r["since_lead"] >= lo) & (r["since_lead"] < hi)
        a, b = s & won, s & lim
        if a.sum() < 20 or b.sum() < 20:
            continue
        row = {"from": lo, "to": hi, "won_positions": int(a.sum()), "limit_positions": int(b.sum()), "won_plies_to_the_win": float(np.median(r["to_end"][a]))}
        for k, v in scores.items():
            row[k] = {"won": float(np.median(v[a])), "limit": float(np.median(v[b])), "auc": auc(v[a | b], lim[a | b])}
        out["won_or_limit"].append(row)
    return out


def games_main(a):
    import limit
    run = os.path.abspath(a.run)
    d, tag = out_dir(run), tag_of(a.net)
    heads = load_heads(run, a.net)
    body = Body(net_path(run, a.net, a.series))
    result = {}
    for k, (label, (prefix, *_rest)) in enumerate(limit.parse_matches(a.match)):
        files = sorted(glob.glob(prefix + "-*.tkg"))
        with multiprocessing.Pool(min(24, len(files))) as pool:
            parts = pool.map(along_file, [(f, k, i, a.per_game) for i, f in enumerate(files)], chunksize=1)
        r, samples = np.concatenate([x for x, _s in parts]), np.concatenate([s for _x, s in parts])
        h, _v, royals = body(samples)
        m, _p = apply_left(heads["left_all"], h)
        np.savez(os.path.join(d, "along_%s_%s.npz" % (tag, label.replace(" ", "_"))), r=r, m=m, royals=royals)
        result[label] = along_summary(r, m, royals[:, 2:4])
        print("%s: %d positions of %d games" % (label, len(r), result[label]["games"]), flush=True)
    json.dump(result, open(os.path.join(d, "games_%s.json" % tag), "w"), indent=1)
    games_table(result)


def games_table(result):
    names = {"left": "The head: plies to the end", "royal16": "The network's head: a royal of the side behind captured within 16 plies", "royal64": "within 64 plies", "pieces": "Pieces on the board"}
    f3 = lambda x: "-" if x is None or x != x else "%.2f" % x
    for label, x in result.items():
        print("\n**%s**: %d positions at which the side ahead moves, of %d games with a lead that holds (%d won by the side ahead, %d at the move limit)\n" % (
            label, x["positions"], x["games"], x["won"], x["at_the_limit"]))
        print("| | Rank correlation with the plies to the win, games won | Within a game it falls as the lead goes on: games won | games at the limit | Median rank correlation with the plies since the lead: won | at the limit |")
        print("| --- | --- | --- | --- | --- | --- |")
        for k, name in names.items():
            w = x["within_game"][k]
            pc = lambda v: "-" if v is None else "%.0f %%" % (100 * v)
            # for the royal heads the score is minus the probability: a "fall" of the score is a rise of the probability
            print("| %s | %s | %s of %d | %s of %d | %s | %s |" % (name, f3(x["won_order"][k]), pc(w["won"]["falls"]), w["won"]["games"], pc(w["limit"]["falls"]), w["limit"]["games"],
                                                             f3(w["won"]["rank_correlation"]), f3(w["limit"]["rank_correlation"])))
        print("\n| Real plies to the win | Positions | Plies by the head, median (quartiles) | A royal of the side behind captured within 16 plies | within 64 | Pieces, median |")
        print("| --- | --- | --- | --- | --- | --- |")
        for r in x["by_plies_to_the_win"]:
            q = r["plies_by_the_head"]
            print("| %d to %d | %d | %.0f (%.0f to %.0f) | %.2f | %.2f | %.0f |" % (r["from"], r["to"] - 1, r["positions"], q[1], q[0], q[2], r["royal16"], r["royal64"], r["pieces"]))
        print("\n| Plies since the lead began | Positions: games won later, at the limit | The games won: plies to the win, median | Plies by the head: won, at the limit | AUC | Royal within 64: won, at the limit | AUC | Pieces: won, at the limit | AUC |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in x["won_or_limit"]:
            print("| %d to %d | %d, %d | %.0f | %.0f, %.0f | %.2f | %.2f, %.2f | %.2f | %.0f, %.0f | %.2f |" % (
                r["from"], r["to"] - 1, r["won_positions"], r["limit_positions"], r["won_plies_to_the_win"], 2 ** r["left"]["won"], 2 ** r["left"]["limit"], r["left"]["auc"],
                -r["royal64"]["won"], -r["royal64"]["limit"], r["royal64"]["auc"], r["pieces"]["won"], r["pieces"]["limit"], r["pieces"]["auc"]))


# ---------------------------------------------------------------- between the root moves of decided positions

SISTER = np.dtype([("position", "<u4"), ("game", "<u4"), ("move", "<u2"), ("played", "?"), ("visits", "<u2"), ("q", "<f4"), ("logit", "<f4"), ("prior", "<f4"),
                   ("royal_capture", "?"), ("capture", "?"), ("since_lead", "<u4"), ("to_end", "<u4"), ("won", "?"), ("limit", "?"), ("root_value", "<f4"), ("c_visit", "<f4")])


def sisters_file(args):
    """Decided positions of the file's games (after the lead began, the side ahead to move, a search in full):
    up to `per_game` of each game, and for each the positions after every root move the search looked at.
    Returns (SISTER records, the samples after the moves, the samples of the positions themselves)."""
    import limit
    from tkaz import royals as R
    path, file_index, per_game, seed, ahead = args
    enc = rows.encoder()
    rng = np.random.default_rng(seed * 1000 + file_index)
    recs, after, roots = [], [], []
    position = 100000 * file_index
    for game_index, game in enumerate(records.read_games(path), 100000 * file_index):
        h, n = game.header, game.moves
        if n == 0:
            continue
        sente_first = game.start_sfen.split()[1] == "b"
        sente_agent = int(h["sente_agent"])
        t = np.arange(n)
        agent_of = np.where((t % 2 == 0) == sente_first, sente_agent, 1 - sente_agent)
        plies = game.plies[:n]
        mover = plies["mix"][:, 0].astype(np.float64) - plies["mix"][:, 2].astype(np.float64)
        lead_from, lead_side = limit.lead_of(np.where(agent_of == 0, mover, -mover))
        if lead_from is None or (ahead is not None and lead_side != ahead):
            continue
        winner = int(h["winner"])
        won_by = -1 if winner < 0 else (sente_agent if winner == 0 else 1 - sente_agent)
        idx = np.nonzero((t >= lead_from) & (agent_of == lead_side) & (plies["kind"] == records.KIND_SEARCHED))[0]
        if not len(idx):
            continue
        idx = np.sort(rng.choice(idx, min(per_game, len(idx)), replace=False)).astype(np.uint32)
        sm, _r, _f = enc.replay(game.raw, idx)
        e = enc.encode(sm)
        for k, ply in enumerate(idx):
            ply = int(ply)
            d = game.detail(ply)
            if d is None:
                continue
            logits, visits, _head = d
            seen = [v for v in visits if int(v["visits"]) > 0]
            if len(seen) < 4:
                continue
            prior = R.prior_of(logits)
            b = e["move_begin"][k]
            which = sente_agent if ((ply % 2 == 0) == sente_first) else 1 - sente_agent
            r = np.zeros(len(seen), SISTER)
            for j, v in enumerate(seen):
                mv = int(v["move"])
                r[j]["move"], r[j]["visits"], r[j]["q"] = mv, int(v["visits"]), float(v["q"][0]) - float(v["q"][2])
                r[j]["logit"], r[j]["prior"] = float(logits[mv]), float(prior[mv])
                r[j]["royal_capture"], r[j]["capture"] = bool(e["royals_captured"][b + mv] > 0), bool(e["ncap"][b + mv] > 0)
                r[j]["played"] = mv == int(plies["sorted"][ply])
                after.append(enc.sample_after(sm[k], mv)[0])
            r["position"], r["game"], r["since_lead"], r["to_end"] = position, game_index, ply - lead_from, n - ply
            r["won"], r["limit"], r["root_value"] = won_by == lead_side, records.END_NAMES[int(h["end"])] == "move-limit", mover[ply]
            r["c_visit"] = float(h["agent"][which]["c_visit"])
            recs.append(r)
            roots.append(sm[k])
            position += 1
    if not recs:
        return np.zeros(0, SISTER), np.zeros(0, lib.SAMPLE), np.zeros(0, lib.SAMPLE)
    return np.concatenate(recs), np.array(after, lib.SAMPLE), np.array(roots, lib.SAMPLE)


def centred(x, position):
    """x less its mean over the moves of its position."""
    _u, inv = np.unique(position, return_inverse=True)
    mean = np.bincount(inv, x) / np.bincount(inv)
    return x - mean[inv]


def agreement(x0, x1, position):
    """Between the root moves of one position: the correlation of two heads' numbers, each less its mean over the
    position, pooled over the positions; the standard deviation that both carry (signal) and the rest of one head's."""
    a, b = centred(x0, position), centred(x1, position)
    cov = float(np.mean(a * b))
    va, vb = float(np.mean(a * a)), float(np.mean(b * b))
    return {"correlation": cov / np.sqrt(va * vb) if va > 0 and vb > 0 else None, "sd_signal": float(np.sqrt(max(cov, 0.0))),
            "sd_noise": float(np.sqrt(max(0.5 * (va + vb) - cov, 0.0))), "sd": float(np.sqrt(0.5 * (va + vb)))}


def sisters_summary(r, x):
    """r: SISTER records; x: {name: the number of each head at the position after the move}, each with the sense
    "higher is nearer to the end": minus the log2 plies of the left heads, the probability of the royal heads."""
    pos = r["position"]
    _u, inv = np.unique(pos, return_inverse=True)
    n_pos = int(inv.max()) + 1 if len(r) else 0
    out = {"positions": n_pos, "moves": int(len(r)), "games": int(len(np.unique(r["game"]))), "moves_a_position": float(len(r) / max(1, n_pos))}
    q = r["q"].astype(np.float64)
    out["value"] = {"sd_between_moves": float(np.sqrt(np.mean(centred(q, pos) ** 2))),
                    "best_less_median": float(np.median([np.max(q[inv == k]) - np.median(q[inv == k]) for k in range(n_pos)]))}
    out["heads"] = {}
    for name, (full, h0, h1) in x.items():
        g = agreement(h0, h1, pos)
        c = centred(full, pos)
        played = r["played"]
        rank, lowest, gap, cost_q, logit_gap = [], [], [], [], []
        for k in range(n_pos):
            s = np.nonzero(inv == k)[0]
            if not played[s].any():
                continue
            order = np.argsort(-full[s])                 # the nearest first
            p = int(np.nonzero(played[s][order])[0][0])
            rank.append(p / max(1, len(s) - 1))
            lowest.append(p == 0)
            best = s[order[0]]
            mine = s[np.nonzero(played[s])[0][0]]
            gap.append(float(full[best] - full[mine]))
            cost_q.append(float(q[mine] - q[best]))
            # what the search's score would have to give the nearest move to choose it: in logits, and as a value
            scale = float(r["c_visit"][mine]) + float(r["visits"][s].max())
            logit_gap.append(float(r["logit"][mine] - r["logit"][best]) + scale * 0.5 * float(q[mine] - q[best]))
        out["heads"][name] = {
            "halves": g, "sd_between_moves": float(np.sqrt(np.mean(c ** 2))),
            "range": float(np.median([np.ptp(full[inv == k]) for k in range(n_pos)])),
            "with_value": float(np.corrcoef(c, centred(q, pos))[0, 1]), "with_prior": float(np.corrcoef(c, centred(r["logit"].astype(np.float64), pos))[0, 1]),
            "royal_capture_less_others": float(np.mean(c[r["royal_capture"]])) if r["royal_capture"].any() else None,
            "capture_less_others": float(np.mean(c[r["capture"]])) if r["capture"].any() else None,
            "played_rank": float(np.mean(rank)), "played_is_nearest": float(np.mean(lowest)), "nearest_less_played": [float(v) for v in np.percentile(gap, [25, 50, 75])],
            "value_of_played_less_nearest": [float(v) for v in np.percentile(cost_q, [25, 50, 75])],
            "score_of_played_less_nearest_logits": [float(v) for v in np.percentile(logit_gap, [25, 50, 75])]}
    return out


def sisters_main(a):
    import limit
    run = os.path.abspath(a.run)
    d, tag = out_dir(run), tag_of(a.net)
    heads = load_heads(run, a.net)
    body = Body(net_path(run, a.net, a.series))
    result = {}
    for label, (prefix, *_rest) in limit.parse_matches(a.match):
        files = sorted(glob.glob(prefix + "-*.tkg"))
        with multiprocessing.Pool(min(24, len(files))) as pool:
            parts = pool.map(sisters_file, [(f, i, a.per_game, a.seed, None if a.ahead < 0 else a.ahead) for i, f in enumerate(files)], chunksize=1)
        r = np.concatenate([p[0] for p in parts])
        after = np.concatenate([p[1] for p in parts])
        h, _v, royals = body(after)
        left = {k: -apply_left(heads["left_" + k], h)[0] for k in ("all", "half0", "half1")}
        royal = {k: apply_royal(heads["royal_" + k], h) for k in ("all", "half0", "half1")}
        # after the move the side behind is to move: "a royal of the mover" is a royal of the side behind
        x = {"left": (left["all"], left["half0"], left["half1"]),
             "royal16_network": (royals[:, 0], royal["half0"][:, 0], royal["half1"][:, 0]), "royal64_network": (royals[:, 1], royal["half0"][:, 1], royal["half1"][:, 1]),
             "royal16_anew": (royal["all"][:, 0], royal["half0"][:, 0], royal["half1"][:, 0]), "royal64_anew": (royal["all"][:, 1], royal["half0"][:, 1], royal["half1"][:, 1])}
        np.savez(os.path.join(d, "sisters_%s_%s.npz" % (tag, label.replace(" ", "_"))), r=r, royals=royals, **{"left_" + k: v for k, v in left.items()},
                 **{"royal_" + k: v for k, v in royal.items()})
        result[label] = sisters_summary(r, x)
        result[label]["network_and_anew"] = {"royal16": float(np.corrcoef(centred(royals[:, 0], r["position"]), centred(royal["all"][:, 0], r["position"]))[0, 1]),
                                             "royal64": float(np.corrcoef(centred(royals[:, 1], r["position"]), centred(royal["all"][:, 1], r["position"]))[0, 1])}
        print("%s: %d positions, %d moves" % (label, result[label]["positions"], result[label]["moves"]), flush=True)
    json.dump(result, open(os.path.join(d, "sisters_%s.json" % tag), "w"), indent=1)
    sisters_table(result)


def sisters_table(result):
    names = {"left": "The head: log2 of the plies to the end (less is nearer)", "royal16_network": "The network's head: a royal of the side behind captured within 16 plies",
             "royal64_network": "The network's head: within 64 plies", "royal16_anew": "The same layer trained anew: within 16 plies", "royal64_anew": "trained anew: within 64 plies"}
    for label, x in result.items():
        print("\n**%s**: %d decided positions of %d games, %.1f root moves looked at in each. The search's value of the moves: standard deviation between the moves of a position %.4f; the best less the median %.4f.\n" % (
            label, x["positions"], x["games"], x["moves_a_position"], x["value"]["sd_between_moves"], x["value"]["best_less_median"]))
        print("| | Between the moves of a position: standard deviation | Range, median | The two halves' heads agree (correlation) | Standard deviation both carry | of one half alone | "
              "Correlation with the search's value | with the prior's logit | A capture of a royal less the other moves | Any capture less the others | "
              "The move played is the nearest | Its place among the moves (0 nearest, 1 farthest) | The nearest move less the move played | "
              "The search's value of the played less the nearest | Its score less the nearest's, in logits |")
        print("| --- |" + " --- |" * 14)
        for k, name in names.items():
            v = x["heads"][k]
            g = v["halves"]
            q3 = lambda t, dgt=2: ("%." + str(dgt) + "f (%." + str(dgt) + "f to %." + str(dgt) + "f)") % (t[1], t[0], t[2])
            fo = lambda t, dgt=3: "-" if t is None else ("%+." + str(dgt) + "f") % t
            print("| %s | %.3f | %.3f | %.2f | %.3f | %.3f | %+.2f | %+.2f | %s | %s | %.0f %% | %.2f | %s | %s | %s |" % (
                name, v["sd_between_moves"], v["range"], g["correlation"], g["sd_signal"], g["sd_noise"], v["with_value"], v["with_prior"], fo(v["royal_capture_less_others"]),
                fo(v["capture_less_others"]), 100 * v["played_is_nearest"], v["played_rank"], q3(v["nearest_less_played"]), q3(v["value_of_played_less_nearest"], 3),
                q3(v["score_of_played_less_nearest_logits"])))
        print("\nBetween the moves of a position the network's royal heads and the layer trained anew agree with a correlation of %.2f (16 plies) and %.2f (64 plies)." % (
            x["network_and_anew"]["royal16"], x["network_and_anew"]["royal64"]))


# ---------------------------------------------------------------- the networks of step 1

def net_main(a):
    """Writes the network with the head over the plies to the end (RUN/probe/left/net_TAG_left.pt), and the
    same network with one of its royal heads as its nearness (net_TAG_royal64.pt, net_TAG_royal16.pt): what
    the server answers a search that plays with the bonus for the nearer win. The weights of the network
    are those of the series; nothing else of it changes."""
    import torch
    run = os.path.abspath(a.run)
    d, tag = out_dir(run), tag_of(a.net)
    ck = torch.load(net_path(run, a.net, a.series), map_location="cpu", weights_only=False)
    heads = load_heads(run, a.net)
    state = dict(ck["state"])
    for mode in ("royal64", "royal16"):
        torch.save({"config": dict(ck["config"]), "state": state, "near": mode, "of": net_path(run, a.net, a.series)}, os.path.join(d, "net_%s_%s.pt" % (tag, mode)))
    state = dict(state)
    state["left.weight"] = torch.as_tensor(heads["left_all"]["w"])
    state["left.bias"] = torch.as_tensor(heads["left_all"]["b"])
    state["left_centers"] = torch.as_tensor(CENTERS.astype(np.float32))
    path = os.path.join(d, "net_%s_left.pt" % tag)
    torch.save({"config": dict(ck["config"], left_classes=K), "state": state, "near": "left", "of": net_path(run, a.net, a.series), "edges": [int(x) for x in EDGES[:-1]]}, path)
    # the file answers as the features said
    from tkaz import server
    z = np.load(os.path.join(d, "features_%s.npz" % tag))
    net = server.load_checkpoint(lib.Encoder(), path)
    with torch.inference_mode():
        h = torch.as_tensor(z["h"][:2000].astype(np.float32))
        near = net.nearness({"left": net.left(h), "value": h[:, :3]}).numpy()
    m, _p = apply_left(heads["left_all"], z["h"][:2000])
    print("%s: the head of the file and of the features differ by at most %.4f in log2" % (path, float(np.abs(-near[:, 0] - m).max())))


# ---------------------------------------------------------------- step 2: the head of a network of the series

SERIES_ROWS = 200000        # rows the head of a network of the series is fitted on, drawn evenly over all its episodes
# Step 0 took whole parts, one in four: 1,000,000 rows of 5,000 episodes. The rows of one episode say nearly the
# same thing, so what counts is the number of episodes: one row in 16 of the same episodes (50,000 rows) orders
# 84.7 % of the held-out pairs where all rows order 84.2 % (2026-12-17). 200,000 rows over all parts of 16
# iterations are four times the episodes of step 0 at a fifth of its cost.


def near_file(net_file):
    """Where the network with its head is kept: next to the network, net.pt -> net_near.pt."""
    return os.path.splitext(net_file)[0] + "_near.pt"


def series_rows(run, series, upto, window, target=SERIES_ROWS, seed=0):
    """Rows of the self-play of the `window` iterations up to `upto`, drawn evenly from every part: (meta, samples)."""
    import loop
    blocks = [(i, rows.Block(os.path.join(loop.iteration_dir(run, series, i), "rows"))) for i in range(max(1, upto - window + 1), upto + 1)
              if os.path.exists(os.path.join(loop.iteration_dir(run, series, i), "rows", "done"))]
    total = sum(len(b) for _i, b in blocks)
    if not total:
        raise RuntimeError("no rows of the series %s up to iteration %d to fit the head on" % (series, upto))
    step = max(1, total // target)
    metas, samples = [], []
    for i, block in blocks:
        for p, part in enumerate(block.rows):
            r = np.asarray(part[(seed + i + p) % step::step])
            r = r[r["source"] == rows.SOURCE_SELFPLAY]
            m = np.zeros(len(r), META)
            m["iteration"], m["part"] = i, p
            for name in ("game", "ply", "plies_to_end", "end", "start_kind", "kind", "royal"):
                m[name] = r[name]
            m["pieces"] = (r["sample"]["board"] > 0).sum(1)
            m["mix"] = r["mix"][:, 0] - r["mix"][:, 2]
            m["fold"] = [fold_of(i, p, int(g)) for g in r["game"]]
            metas.append(m), samples.append(np.array(r["sample"]))
    return np.concatenate(metas), np.concatenate(samples), [i for i, _b in blocks]


def order_numbers(meta, m, m0, m1, r_net):
    """What the head says about the order of held-out rows (the numbers of az/REPORT_restart.md, 18.3): m, m0, m1
    are the mean of log2(plies) by the head on all training episodes and on each half; r_net the network's
    royal heads."""
    plies = meta["plies_to_end"].astype(np.int64)
    exact = np.isin(meta["end"], ends())
    logp = np.log2(np.maximum(plies, 1))
    conc, pairs = concordance(m, plies, exact)
    dec = np.abs(meta["mix"]) >= 0.9
    royal = -np.maximum(r_net[:, 1], r_net[:, 3]).astype(float)
    return {"rows_held_out": int(len(meta)), "ended": float(exact.mean()),
            "episodes_held_out": int(len(np.unique(meta["iteration"].astype(np.int64) * 1000000000 + meta["part"].astype(np.int64) * 1000000 + meta["game"]))),
            "spearman_ended": spearman(m[exact], logp[exact]), "concordance": conc, "pairs": pairs,
            "concordance_pieces": concordance(meta["pieces"].astype(float), plies, exact)[0], "concordance_royal64": concordance(royal, plies, exact)[0],
            "halves_agree": float(np.corrcoef(m0, m1)[0, 1]), "rmse_log2_ended": float(np.sqrt(np.mean((m[exact] - logp[exact]) ** 2))),
            "decided": {"rows": int(dec.sum()), "concordance": concordance(m[dec], plies[dec], exact[dec])[0] if dec.sum() > 100 else None,
                        "concordance_pieces": concordance(meta["pieces"][dec].astype(float), plies[dec], exact[dec])[0] if dec.sum() > 100 else None,
                        "concordance_royal64": concordance(royal[dec], plies[dec], exact[dec])[0] if dec.sum() > 100 else None,
                        "halves_agree": float(np.corrcoef(m0[dec], m1[dec])[0, 1]) if dec.sum() > 100 else None}}


def series_head(run, series, net_file, upto, window=16, out_path=None, log=print, device=None, target=SERIES_ROWS):
    """The head over the plies to the end of one network of a series, fitted on the frozen network: one linear
    layer on the 256 numbers of its body, as in step 0, on rows of the self-play of the `window` iterations up to
    `upto`. A fifth of the episodes is held out and gives the numbers. Writes the network with the head
    (near_file(net_file), what the server answers a search with the bonus from) and its numbers next to it
    (.json), and returns the numbers. Nothing of the network changes."""
    import time
    import torch
    t0 = time.time()
    run = os.path.abspath(run)
    out_path = out_path or near_file(net_file)
    meta, samples, iterations = series_rows(run, series, upto, window, target)
    body = Body(net_file, device=device)
    h, _v, r_net = body(samples)
    device = body.device
    del body
    if device.type == "cuda":
        torch.cuda.empty_cache()
    t1 = time.time()
    plies = meta["plies_to_end"].astype(np.int64)
    exact = np.isin(meta["end"], ends())
    cls = class_of(plies)
    heads = {}
    for name, sel in (("all", meta["fold"] < 2), ("half0", meta["fold"] == 0), ("half1", meta["fold"] == 1)):
        idx = np.nonzero(sel)[0]
        w, b = fit(h[idx], left_loss(cls[idx], exact[idx], device), K, device=device, bias=np.log(class_frequencies(cls[idx], exact[idx])))
        heads[name] = {"w": w, "b": b}
    held = meta["fold"] == 2
    m, m0, m1 = (apply_left(heads[n], h[held])[0] for n in ("all", "half0", "half1"))
    numbers = dict(order_numbers(meta[held], m, m0, m1, r_net[held]), network=net_file, series=series, iterations=[int(iterations[0]), int(iterations[-1])], rows=int(len(meta)),
                   rows_trained_on=int((meta["fold"] < 2).sum()), classes=K, seconds_features=t1 - t0, seconds=time.time() - t0)
    ck = torch.load(net_file, map_location="cpu", weights_only=False)
    state = dict(ck["state"])
    state["left.weight"] = torch.as_tensor(heads["all"]["w"])
    state["left.bias"] = torch.as_tensor(heads["all"]["b"])
    state["left_centers"] = torch.as_tensor(CENTERS.astype(np.float32))
    torch.save({"config": dict(ck["config"], left_classes=K), "state": state, "near": "left", "of": net_file, "edges": [int(x) for x in EDGES[:-1]], "numbers": numbers}, out_path + ".tmp")
    os.replace(out_path + ".tmp", out_path)
    json.dump(numbers, open(os.path.splitext(out_path)[0] + ".json", "w"), indent=1)
    log("the head over the plies to the end of %s: %d rows of iterations %d to %d, %s" % (net_file, numbers["rows"], iterations[0], iterations[-1], series_head_text(numbers)))
    return numbers


def series_head_text(n):
    d = n["decided"]
    return "on %d held-out episodes it orders %.1f %% of the pairs (pieces %.1f %%), in decided positions %s; the halves agree %.2f; %.0f s" % (
        n["episodes_held_out"], 100 * n["concordance"], 100 * n["concordance_pieces"], "-" if d["concordance"] is None else "%.1f %%" % (100 * d["concordance"]), n["halves_agree"], n["seconds"])


def series_main(a):
    """The head of one network, by hand: left.py series --run RUN --net 36 [--out FILE]."""
    run = os.path.abspath(a.run)
    path = net_path(run, a.net, a.series)
    upto = a.upto if a.upto is not None else int(a.net)
    series_head(run, a.series, path, upto, a.window, a.out)


# ---------------------------------------------------------------- step 1: the search with the bonus for the nearer win

ARMS = {"left": 0.0, "royal64": 1.0, "royal16": 1.0}        # the nearness of a win by the rules (SearchParams::nearWin)
# The bonus on the value (win less loss) for one unit of nearness: the cap of 0.03 is reached at twice the
# standard deviation that two heads trained on different episodes both carry between the root moves of a
# decided position (0.143 in log2 of the plies; 0.026 in the probability of a royal within 64 plies). Named
# before the test (az/REPORT_restart.md, 18.8) and not fitted.
SLOPES = {"left": 0.1, "royal64": 0.6, "royal16": 0.6}
CAP = 0.03
SEED_FINISH, SEED_ON = 20261212, 20261216                   # the seeds of the arms without the bonus (endings.py finish, limit.py play)


def near_options(a):
    """The options of `tk-az play` for the bonus; arm "none": the same search without it."""
    if a.arm == "none":
        return []
    slope = SLOPES[a.arm] if a.slope is None else a.slope
    return ["--near-slope", str(slope), "--near-cap", str(a.cap), "--near-threshold", str(a.threshold), "--near-win", str(ARMS[a.arm])]


def needs_bonus():
    """The search must be a build that has the bonus (TKAZ_BUILD names its folder)."""
    import subprocess
    from tkaz import selfplay as sp
    r = subprocess.run([sp.TK_AZ], capture_output=True, text=True)
    if "--near-slope" not in r.stdout + r.stderr:
        raise SystemExit("%s has no bonus for the nearer win: set TKAZ_BUILD to the folder of a build that has it" % sp.TK_AZ)


def finish_main(a):
    """The finishing test of the checkpoint (endings.py finish: positions the search values at 0.9 or more for a
    side, the baseline as the defender, cut after 2,048 plies) with the search of self-play as the side ahead
    playing with the bonus. --set: the folder of the test in RUN/probe/endings, which has the positions and the
    two arms without the bonus (the search, and the baseline as the side ahead).
    --defender net: the defender is the network of the set with the same search and without the bonus in every
    arm (the server answers it with a nearness of zero); the files are fin_SET_ARM_net.*."""
    import loop
    from tkaz import selfplay as sp
    needs_bonus()
    run = os.path.abspath(a.run)
    cfg = loop.config(run)
    d, tag = out_dir(run), tag_of(a.net)
    src = os.path.join(run, "probe", "endings", a.set)
    what = json.load(open(os.path.join(src, "what.json")))
    by_net = a.defender == "net"
    name = "fin_%s_%s%s" % (a.set, a.arm, "_net" if by_net else "")
    csv_path = os.path.join(d, name + ".csv")
    if not os.path.exists(csv_path):
        net = what["net"] if a.arm == "none" else (a.net_file or os.path.join(d, "net_%s_%s.pt" % (tag, a.arm)))
        for f in glob.glob(os.path.join(d, name + "-*.tkg")):
            os.remove(f)
        with sp.Server({0: net, 1: what["net"]} if by_net else {0: net}, os.path.join(d, name + ".server.log")) as server:
            out = sp.play(os.path.join(d, name + ".log"), server=server.address, jobs=os.path.join(src, "search_search.jobs.txt" if by_net else "search_baseline.jobs.txt"),
                          a="net:0", b="net:1" if by_net else "baseline",
                          csv_path=csv_path + ".tmp", out=os.path.join(d, name), threads=cfg["threads"], slots=cfg["slots"], seed=SEED_FINISH,
                          extra=list(what["options"]) + near_options(a))
        os.replace(csv_path + ".tmp", csv_path)
        json.dump({"net": net, "options": list(what["options"]) + near_options(a), "set": a.set, "arm": a.arm, "defender": a.defender},
                  open(os.path.join(d, name + ".json"), "w"))
        print(name + ": " + out.strip().splitlines()[0], flush=True)
    finish_table(run, [a.set], a.defender)


WITHIN = (128, 512, 1024, 2048)


def finish_arm(positions, path):
    """Per position: the result for the side ahead (1 won, 0 no winner, -1 lost, 2 cut) and the plies."""
    import endings
    from tkaz import selfplay as sp
    games = {int(r["job"]): r for r in sp.read_csv(path)}
    res = np.array([{None: 2, 1: 1, 0: 0, -1: -1}[endings.result_for(games[j], p["leader"])] for j, p in enumerate(positions)])
    return res, np.array([int(games[j]["plies"]) for j in range(len(positions))])


def finish_summary(run, sets, defender="baseline"):
    """The arms of the finishing test on the positions of `sets` together and on each: how often the side ahead
    wins within so many plies, and the differences position by position. defender "net": the arms played
    against the network as the defender (fin_SET_ARM_net.csv), the search without the bonus and with it."""
    run = os.path.abspath(run)
    d = out_dir(run)
    arms, of_set = {}, []
    for k, name in enumerate(sets):
        src = os.path.join(run, "probe", "endings", name)
        positions = json.load(open(os.path.join(src, "positions.json")))["positions"]
        of_set += [k] * len(positions)
        if defender == "net":
            paths = {arm: os.path.join(d, "fin_%s_%s_net.csv" % (name, arm)) for arm in ["none"] + list(ARMS)}
        else:
            paths = {"baseline": os.path.join(src, "baseline_baseline.csv"), "search": os.path.join(src, "search_baseline.csv")}
            paths.update({arm: os.path.join(d, "fin_%s_%s.csv" % (name, arm)) for arm in ["none"] + list(ARMS)})
        for arm, path in paths.items():
            if os.path.exists(path):
                arms.setdefault(arm, {})[k] = finish_arm(positions, path)
    of_set = np.array(of_set)
    out = {"sets": list(sets), "defender": defender, "positions": int(len(of_set)), "arms": {}, "differences": {}, "not_won": {}}
    full = {}
    for arm, parts in arms.items():
        if len(parts) != len(sets):
            continue                      # not played on every set
        res, plies = np.concatenate([parts[k][0] for k in range(len(sets))]), np.concatenate([parts[k][1] for k in range(len(sets))])
        full[arm] = (res, plies)
        groups = [("all", np.ones(len(res), bool))] + [(name, of_set == k) for k, name in enumerate(sets)] if len(sets) > 1 else [("all", np.ones(len(res), bool))]
        out["arms"][arm] = {}
        for g, sel in groups:
            won = sel & (res == 1)
            n = int(sel.sum())
            out["arms"][arm][g] = {"positions": n, "wins": float(won.sum() / n), "loses": float((sel & (res == -1)).sum() / n), "no_winner": float((sel & (res == 0)).sum() / n),
                                   "cut": float((sel & (res == 2)).sum() / n), "within": {str(w): float((won & (plies <= w)).sum() / n) for w in WITHIN},
                                   "plies_of_wins": [float(x) for x in np.percentile(plies[won], [25, 50, 75])] if won.any() else None,
                                   "mean_plies": float(plies[sel].mean())}
    def difference(x, y, sel, w):
        a = ((full[x][0] == 1) & (full[x][1] <= w)).astype(float)[sel] - ((full[y][0] == 1) & (full[y][1] <= w)).astype(float)[sel]
        return {"difference": float(a.mean()), "standard_error": float(a.std(ddof=1) / np.sqrt(len(a)))}
    groups = [("all", np.ones(len(of_set), bool))] + ([(name, of_set == k) for k, name in enumerate(sets)] if len(sets) > 1 else [])
    for x in full:
        for y in ("baseline", "search", "none"):
            if y in full and x != y and x not in ("baseline", "search"):
                out["differences"]["%s less %s" % (x, y)] = {g: {str(w): difference(x, y, sel, w) for w in WITHIN} for g, sel in groups}
    # the positions the side ahead loses or does not win by a decision (lost or no winner), and those it does not
    # win at all (the cut ones too), against the search without the bonus, position by position
    for x in full:
        if "none" in full and x not in ("baseline", "search", "none"):
            def less(of):
                a = of(full[x][0]).astype(float) - of(full["none"][0]).astype(float)
                return {g: {"with": int(of(full[x][0])[sel].sum()), "without": int(of(full["none"][0])[sel].sum()), "difference": float(a[sel].mean()),
                            "standard_error": float(a[sel].std(ddof=1) / np.sqrt(sel.sum()))} for g, sel in groups}
            out["not_won"]["%s less none" % x] = {"lost_or_no_winner": less(lambda r: (r == -1) | (r == 0)), "not_won": less(lambda r: r != 1)}
    if "search" in full and "baseline" in full:
        out["differences"]["search less baseline"] = {g: {str(w): difference("search", "baseline", sel, w) for w in WITHIN} for g, sel in groups}
    # the plies of the games both arms win, position by position
    out["plies_where_both_win"] = {}
    for x in full:
        for y in ("baseline", "search") + (("none",) if defender == "net" else ()):
            if y in full and x != y and x not in ("baseline", "search"):
                both = (full[x][0] == 1) & (full[y][0] == 1)
                if both.any():
                    r = np.log2(np.maximum(full[x][1][both], 1) / np.maximum(full[y][1][both], 1))
                    out["plies_where_both_win"]["%s over %s" % (x, y)] = {"positions": int(both.sum()), "median_ratio": float(2 ** np.median(r)), "mean_log2_ratio": float(r.mean()),
                                                                           "standard_error": float(r.std(ddof=1) / np.sqrt(len(r))), "shorter": float((r < 0).mean())}
    return out


ARM_NAMES = {"baseline": "the baseline", "search": "the search (the checkpoint's run)", "none": "the search, played again", "left": "the search with the bonus by the plies to the end",
             "royal64": "the search with the bonus by a royal within 64 plies", "royal16": "the search with the bonus by a royal within 16 plies"}


def finish_table(run, sets, defender="baseline"):
    s = finish_summary(run, sets, defender)
    by_net = defender == "net"
    json.dump(s, open(os.path.join(out_dir(run), "finish_%s%s.json" % ("+".join(sets), "_net" if by_net else "")), "w"), indent=1)
    pc = lambda x: "%.1f %%" % (100 * x)
    ARM_NAMES = dict(globals()["ARM_NAMES"], none="the search without the bonus") if by_net else globals()["ARM_NAMES"]
    if not s["arms"]:
        print("no arm is played on every set")
        return
    for g in next(iter(s["arms"].values())):
        print("\n**%s** (%d positions)\n" % ("the positions of %s" % " and ".join(sets) if g == "all" else g, next(iter(s["arms"].values()))[g]["positions"]))
        print("| The side ahead, against %s as the defender | Wins | within 128 plies | within 512 | within 1,024 | Loses | No winner | Cut at 2,048 | Plies of the wins, median (quartiles) |" % ("the same network without the bonus" if by_net else "the baseline"))
        print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for arm in ARM_NAMES:
            if arm in s["arms"]:
                r = s["arms"][arm][g]
                q = r["plies_of_wins"]
                print("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (ARM_NAMES[arm], pc(r["wins"]), pc(r["within"]["128"]), pc(r["within"]["512"]), pc(r["within"]["1024"]), pc(r["loses"]),
                                                                    pc(r["no_winner"]), pc(r["cut"]), "-" if not q else "%.0f (%.0f to %.0f)" % (q[1], q[0], q[2])))
        print("\n| Position by position, wins within | 512 plies | 1,024 | 2,048 |")
        print("| --- | --- | --- | --- |")
        for name, dd in s["differences"].items():
            x, y = name.split(" less ")
            print("| %s less %s | %s |" % (ARM_NAMES[x], ARM_NAMES[y], " | ".join("%+.1f ± %.1f points" % (100 * dd[g][w]["difference"], 100 * dd[g][w]["standard_error"]) for w in ("512", "1024", "2048"))))
        for name, r in s["not_won"].items():
            x = name.split(" less ")[0]
            for key, text in (("lost_or_no_winner", "lost or without a winner"), ("not_won", "not won by the cut")):
                q = r[key][g]
                print("\n%s, positions %s: %d against %d without the bonus, %+.1f ± %.1f points" % (ARM_NAMES[x], text, q["with"], q["without"], 100 * q["difference"], 100 * q["standard_error"]))
    if s["plies_where_both_win"]:
        print("\n| Where both win, the plies of the first over the second | Positions | Median ratio | Mean of log2 of the ratio | The first is shorter |")
        print("| --- | --- | --- | --- | --- |")
        for name, r in s["plies_where_both_win"].items():
            x, y = name.split(" over ")
            print("| %s over %s | %d | %.2f | %+.2f ± %.2f | %.0f %% |" % (ARM_NAMES[x], ARM_NAMES[y], r["positions"], r["median_ratio"], r["mean_log2_ratio"], r["standard_error"], 100 * r["shorter"]))


def on_main(a):
    """The last positions of games at the move limit (limit.py play: RUN/probe/limit/on_*.jobs.txt, the two
    networks of each match in the same colours, the settings of a match) played on with the bonus: both
    networks answer with the nearness of the arm, and the bonus acts for the side that is ahead."""
    import limit
    from tkaz import selfplay as sp
    needs_bonus()
    run = os.path.abspath(a.run)
    d, src = out_dir(run), limit.out_dir(run)
    networks, plan = {}, []
    for path in sorted(glob.glob(os.path.join(src, "on_*.json"))):
        name = os.path.basename(path)[3:-5]
        head = json.load(open(path))
        ids = []
        for net in head["nets"]:
            mine = os.path.join(d, "net_%s_%s.pt" % (tag_of(os.path.basename(os.path.dirname(net))), a.arm))
            if not os.path.exists(mine):
                raise SystemExit("%s is missing: left.py net --net %s" % (mine, os.path.basename(os.path.dirname(net))))
            networks.setdefault(mine, len(networks))
            ids.append(networks[mine])
        start = max(int(np.frombuffer(bytes.fromhex(g["sample"]), lib.SAMPLE)[0]["ply"]) for g in head["games"])
        plan.append((name, os.path.join(src, "on_%s.jobs.txt" % name), ids, start + head["more"]))
    todo = [p for p in plan if not os.path.exists(os.path.join(d, "on_%s_%s.csv" % (a.arm, p[0])))]
    if todo:
        with sp.Server({i: path for path, i in networks.items()}, os.path.join(d, "on_%s.server.log" % a.arm)) as server:
            procs = []
            for name, jobs, ids, limit_ply in todo:
                prefix = os.path.join(d, "on_%s_%s" % (a.arm, name))
                for f in glob.glob(prefix + "-*.tkg"):
                    os.remove(f)
                procs.append((name, prefix, sp.start_play(prefix + ".log", jobs=jobs, a="net:%d" % ids[0], b="net:%d" % ids[1], server=server.address, out=prefix,
                                                          csv_path=prefix + ".csv.tmp", threads=10, slots=20, seed=SEED_ON,
                                                          extra=["--match", "--limit", str(limit_ply)] + near_options(a))))
            for name, prefix, p in procs:
                if p.wait() != 0:
                    raise RuntimeError("the play of %s failed (see %s.log)" % (name, prefix))
                os.replace(prefix + ".csv.tmp", prefix + ".csv")
    json.dump({"arm": a.arm, "options": near_options(a)}, open(os.path.join(d, "on_%s.json" % a.arm), "w"))
    on_table(run)


def lead_lost(prefix, jobs):
    """From the records of a play-on (PREFIX-*.tkg): for every job whether the side `jobs[job]` (the agent that
    was ahead at the start: 0 or 1) at some time has a mean value over 200 plies under 0.5, and its lowest."""
    import limit
    out = {}
    for path in sorted(glob.glob(prefix + "-*.tkg")):
        for game in records.read_games(path):
            h, n = game.header, game.moves
            job = int(h["job"])
            if job not in jobs or n < limit.ROLL:
                continue
            sente_first = game.start_sfen.split()[1] == "b"
            sente_agent = int(h["sente_agent"])
            t = np.arange(n)
            agent_of = np.where((t % 2 == 0) == sente_first, sente_agent, 1 - sente_agent)
            mover = game.plies[:n]["mix"][:, 0].astype(np.float64) - game.plies[:n]["mix"][:, 2].astype(np.float64)
            v = np.where(agent_of == jobs[job], mover, -mover)
            c = np.concatenate([[0.0], np.cumsum(v)])
            roll = (c[limit.ROLL:] - c[:-limit.ROLL]) / limit.ROLL
            out[job] = float(roll.min())
    return out


def on_summary(run):
    import limit
    from tkaz import selfplay as sp
    run = os.path.abspath(run)
    d, src = out_dir(run), limit.out_dir(run)
    rows_of = {}
    for path in sorted(glob.glob(os.path.join(src, "on_*.json"))):
        name = os.path.basename(path)[3:-5]
        head = json.load(open(path))
        arms = {"none": os.path.join(src, "on_%s" % name)}
        arms.update({arm: os.path.join(d, "on_%s_%s" % (arm, name)) for arm in ARMS})
        ahead = {}
        for job, g in enumerate(head["games"]):
            # led at 0.9 or more: both searches value it so for the same side (limit.kind_of, the 40 positions of 17.3)
            ahead[job] = (0 if limit.value_of(g) > 0 else 1) if limit.kind_of(g) == "lead" else None
        for arm, prefix in arms.items():
            if not os.path.exists(prefix + ".csv"):
                continue
            games = {int(r["job"]): r for r in sp.read_csv(prefix + ".csv")}
            low = lead_lost(prefix, {j: s for j, s in ahead.items() if s is not None})
            for job, g in enumerate(head["games"]):
                r = games[job]
                winner = int(r["winner"])
                won_by = -1 if winner < 0 else (int(r["sente_agent"]) if winner == 0 else 1 - int(r["sente_agent"]))
                v = limit.value_of(g)
                rows_of.setdefault(arm, []).append({"match": name, "job": job, "kind": limit.kind_of(g), "ahead": ahead[job], "leans": None if v is None else (0 if v > 0 else 1),
                                                    "more": int(r["plies"]), "end": r["end"], "won_by": won_by, "lowest": low.get(job)})
    n_all = len(rows_of.get("none", []))
    out = {"positions": n_all, "arms": {}, "differences": {}}
    for arm, rec in rows_of.items():
        if len(rec) != n_all:
            continue
        def part(sel):
            dec = [x for x in sel if x["won_by"] >= 0]
            led = [x for x in sel if x["ahead"] is not None]
            return {"games": len(sel), "decided": len(dec), "within": {str(w): sum(1 for x in dec if x["more"] <= w) for w in (1000, 2000, 4000, 10000)},
                    "for_the_side_the_searches_leaned_to": sum(1 for x in dec if x["leans"] is not None and x["won_by"] == x["leans"]),
                    "against_it": sum(1 for x in dec if x["leans"] is not None and x["won_by"] != x["leans"]),
                    "plies_of_decided": limit.quartiles([x["more"] for x in dec]), "led": len(led), "led_won": sum(1 for x in led if x["won_by"] == x["ahead"]),
                    "led_lost_game": sum(1 for x in led if x["won_by"] == 1 - x["ahead"]),
                    "led_value_under_half": sum(1 for x in led if x["lowest"] is not None and x["lowest"] < 0.5),
                    "led_won_within": {str(w): sum(1 for x in led if x["won_by"] == x["ahead"] and x["more"] <= w) for w in (1000, 2000, 4000, 10000)},
                    "ends": {e: sum(1 for x in sel if x["end"] == e) for e in sorted(set(x["end"] for x in sel))}}
        out["arms"][arm] = {"all": part(rec), "by_kind": {k: part([x for x in rec if x["kind"] == k]) for k, _t in limit.KINDS}, "games": rec}
    base = rows_of.get("none")
    for arm, rec in rows_of.items():
        if arm == "none" or len(rec) != n_all:
            continue
        out["differences"][arm] = {}
        for w in (1000, 2000, 4000, 10000):
            x = np.array([float(r["won_by"] >= 0 and r["more"] <= w) for r in rec]) - np.array([float(r["won_by"] >= 0 and r["more"] <= w) for r in base])
            out["differences"][arm][str(w)] = {"difference": float(x.mean()), "standard_error": float(x.std(ddof=1) / np.sqrt(len(x))), "more": int((x > 0).sum()), "fewer": int((x < 0).sum())}
    return out


def on_table(run):
    s = on_summary(run)
    json.dump(s, open(os.path.join(out_dir(run), "on.json"), "w"), indent=1)
    names = {"none": "without the bonus", "left": "with the bonus by the plies to the end", "royal64": "with the bonus by a royal within 64 plies", "royal16": "by a royal within 16 plies"}
    print("\n| %d last positions of games at the move limit, played on | Decided | within 1,000 plies more | 2,000 | 4,000 | 10,000 | For the side the searches leaned to | Against it | Plies more of the decided, median (quartiles) | "
          "Led at 0.9: games | won | won within 2,000 | the game lost | the value under 0.5 at some time | Other ends |" % s["positions"])
    print("| --- |" + " --- |" * 14)
    for arm, name in names.items():
        if arm not in s["arms"]:
            continue
        r = s["arms"][arm]["all"]
        q = r["plies_of_decided"]
        print("| %s | %d | %d | %d | %d | %d | %d | %d | %s | %d | %d | %d | %d | %d | %s |" % (
            name, r["decided"], r["within"]["1000"], r["within"]["2000"], r["within"]["4000"], r["within"]["10000"], r["for_the_side_the_searches_leaned_to"], r["against_it"],
            "-" if not q else "{:,.0f} ({:,.0f} to {:,.0f})".format(q[1], q[0], q[2]), r["led"], r["led_won"], r["led_won_within"]["2000"], r["led_lost_game"], r["led_value_under_half"],
            ", ".join("%s %d" % kv for kv in r["ends"].items() if kv[0] != "royals")))
    if s["differences"]:
        print("\n| Position by position, decided within | 1,000 plies more | 2,000 | 4,000 | 10,000 |")
        print("| --- | --- | --- | --- | --- |")
        for arm, dd in s["differences"].items():
            print("| %s less without | %s |" % (names[arm], " | ".join("%+.1f ± %.1f points (%d more, %d fewer)" % (100 * dd[w]["difference"], 100 * dd[w]["standard_error"], dd[w]["more"], dd[w]["fewer"])
                                                                   for w in ("1000", "2000", "4000", "10000"))))


def table_main(a):
    d, tag = out_dir(a.run), tag_of(a.net)
    for name, f in (("head", head_table), ("games", games_table), ("sisters", sisters_table)):
        path = os.path.join(d, "%s_%s.json" % (name, tag))
        if os.path.exists(path):
            f(json.load(open(path)))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("features")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--net", required=True, help="an iteration of the series, or the path of a network")
    p.add_argument("--iterations", default="21-36")
    p.add_argument("--one-in", type=int, default=4, help="of the parts of an iteration's rows, one in this many")
    p = sub.add_parser("head")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--net", required=True)
    p.add_argument("--seed", type=int, default=20261216)
    p = sub.add_parser("games")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--net", required=True)
    p.add_argument("--match", required=True, help="label=PREFIX of the record files, comma separated")
    p.add_argument("--per-game", type=int, default=40)
    p = sub.add_parser("sisters")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--net", required=True)
    p.add_argument("--match", required=True, help="label=PREFIX of the record files, comma separated")
    p.add_argument("--per-game", type=int, default=12)
    p.add_argument("--ahead", type=int, default=-1, help="only positions in which this agent is the side ahead (0: a, the first network of the match; default: either)")
    p.add_argument("--seed", type=int, default=20261216)
    p = sub.add_parser("net")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--net", required=True)
    p = sub.add_parser("series")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--net", required=True, help="an iteration of the series, or the file of a network")
    p.add_argument("--upto", type=int, default=None, help="the last iteration whose rows are used (default: the network's own)")
    p.add_argument("--window", type=int, default=16)
    p.add_argument("--out", default=None, help="where the network with the head is written (default: next to the network, net_near.pt)")
    for name in ("finish", "on"):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        p.add_argument("--series", default="iter2")
        p.add_argument("--arm", required=True, choices=["none"] + list(ARMS), help="what the nearness of a win is; none: the same search without the bonus")
        p.add_argument("--slope", type=float, default=None, help="the bonus on the value (win less loss) for one unit of nearness (default: SLOPES of the arm)")
        p.add_argument("--cap", type=float, default=CAP, help="the bonus at most")
        p.add_argument("--threshold", type=float, default=0.9, help="the root's value from which its mover counts as ahead")
        if name == "finish":
            p.add_argument("--net", required=True, help="the iteration whose network plays the side ahead")
            p.add_argument("--net-file", default=None, help="the network with its nearness that plays the side ahead (default: RUN/probe/left/net_TAG_ARM.pt)")
            p.add_argument("--set", required=True, help="the folder of the finishing test in RUN/probe/endings")
            p.add_argument("--defender", default="baseline", choices=["baseline", "net"], help="who defends: the baseline, or the network of the set with the same search and no bonus")
    p = sub.add_parser("finished")
    p.add_argument("--run", required=True)
    p.add_argument("--sets", required=True, help="the folders of the finishing test, comma separated: their positions are taken together")
    p.add_argument("--defender", default="baseline", choices=["baseline", "net"])
    p = sub.add_parser("played")
    p.add_argument("--run", required=True)
    p = sub.add_parser("table")
    p.add_argument("--run", required=True)
    p.add_argument("--net", required=True)
    a = ap.parse_args()
    return {"features": features_main, "head": head_main, "games": games_main, "sisters": sisters_main, "net": net_main, "series": series_main, "table": table_main, "finish": finish_main, "on": on_main,
            "finished": lambda a: finish_table(a.run, a.sets.split(","), a.defender), "played": lambda a: on_table(a.run)}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
