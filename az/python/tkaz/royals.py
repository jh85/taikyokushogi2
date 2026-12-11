"""Free royals where the search decides, and the prior on the capture at a fixed set of starts
(docs/az_training_v0.3.md, 6.1).

A royal is free if the mover can capture it and afterwards the opponent can capture neither the
capturing piece nor a royal of the mover (az/src/audit.h). Where the capture wins the game the root
plays it by rule; everywhere else the search decides, and those positions are counted here.

These numbers are reported and stop nothing. Until 2026-12-11 they were the tripwires T2a and T2b.
Played out to real results, the capture is not the better move where the search passes over it
(az/REPORT_restart.md, section 4), so a search that passes over it is not at fault.
"""
import json
import multiprocessing

import numpy as np

from . import lib, records

# The numbers of an iteration are few, so they are also given for the newest iterations taken together:
# as many as it takes to have POOL positions, or SEARCHES searches made in full.
POOL, SEARCHES = 800, 20
OPEN = 0.9      # a game is open while the network's value of the position is within this


def prior_of(logits):
    fin = np.isfinite(logits)
    prior = np.where(fin, np.exp(logits - logits[fin].max()), 0)
    return prior / prior.sum()


def _part(args):
    """The positions of one record file: (job, ply, agent, took, full, raw value, prior on the capture,
    target on the capture); the last two are nan where the record has no detail of the search."""
    path, target_scale = args
    enc = lib.Encoder()
    out = []
    for game in records.read_games(path):
        n = game.moves
        if n == 0:
            continue
        s = enc.scan(game.raw, n, True, 0)
        a = s["audit"]
        idx = np.array([t for t in np.nonzero(a & lib.AUDIT_ROYAL_FREE)[0]
                        if game.plies[t]["kind"] != records.KIND_ENGINE and not s["by_rule"][t]], np.uint32)
        if len(idx) == 0:
            continue
        samples, _, _ = enc.replay(game.raw, idx)
        e = enc.encode(samples)
        h = game.header
        sente_first = game.start_sfen.split()[1] == "b"
        for k, t in enumerate(idx):
            t = int(t)
            p = game.plies[t]
            which = int(h["sente_agent"]) if (t % 2 == 0) == sente_first else 1 - int(h["sente_agent"])
            agent = h["agent"][which]
            b, c = e["move_begin"][k], e["move_begin"][k + 1]
            royal = np.nonzero(e["royals_captured"][b:c] > 0)[0]
            prior = target = float("nan")
            d = game.detail(t)
            if d is not None and len(royal) and p["kind"] == records.KIND_SEARCHED:
                logits, vis, _ = d
                scale = float(agent["c_scale"]) if target_scale is None else float(target_scale)
                pi, _ = enc.improved_policy(logits, p["raw"].astype(np.float32), vis, float(agent["c_visit"]), scale)
                prior, target = float(prior_of(logits)[royal].sum()), float(pi[royal].sum())
            out.append((int(h["job"]), t, which, bool(a[t] & lib.AUDIT_TOOK_FREE), bool(p["flags"] & records.PLY_FULL),
                        float(p["raw"][0]) - float(p["raw"][2]), prior, target))
    return out


POSITION = np.dtype([("job", "<u4"), ("ply", "<u4"), ("agent", "u1"), ("took", "?"), ("full", "?"), ("raw", "<f4"), ("prior", "<f4"),
                     ("target", "<f4")])


def positions(files, target_scale=None, processes=32):
    """The free royals that the search decided in the records `files`, as POSITION records. target_scale:
    the value weight the policy target is built with (None: the one the search played with)."""
    if not files:
        return np.zeros(0, POSITION)
    with multiprocessing.get_context("fork").Pool(min(processes, len(files))) as pool:
        parts = pool.map(_part, [(f, target_scale) for f in files], chunksize=1)
    rows = [r for part in parts for r in part]
    return np.array(rows, POSITION) if rows else np.zeros(0, POSITION)


def numbers(pos, agent=None):
    """What a report keeps of them."""
    if agent is not None:
        pos = pos[pos["agent"] == agent]
    detail = pos[np.isfinite(pos["prior"])]
    is_open = np.abs(pos["raw"]) <= OPEN
    episodes = {}
    for job, took in zip(pos["job"].tolist(), pos["took"].tolist()):
        episodes[job] = episodes.get(job, 0) + (0 if took else 1)
    mean = lambda x: float(x.mean()) if len(x) else None
    d_open = detail[np.abs(detail["raw"]) <= OPEN]
    return {
        "positions": int(len(pos)), "taken": int(pos["took"].sum()),
        "open": int(is_open.sum()), "open_taken": int(pos["took"][is_open].sum()),
        "full": int(pos["full"].sum()), "full_taken": int(pos["took"][pos["full"]].sum()),
        "episodes": len(episodes), "episodes_with_a_miss": sum(1 for v in episodes.values() if v),
        "most_misses_in_an_episode": max(episodes.values()) if episodes else 0,
        "searches_with_detail": int(len(detail)), "prior_on_capture": mean(detail["prior"]), "target_on_capture": mean(detail["target"]),
        "open_with_detail": int(len(d_open)), "open_prior_on_capture": mean(d_open["prior"]), "open_target_on_capture": mean(d_open["target"]),
    }


def pooled(reports, need, count, parts):
    """The newest reports taken together until `count` of them reaches `need`. Returns (the sums of the
    `parts`, the number of reports taken); reports: oldest first, each a dict of numbers() or None."""
    total = {k: 0.0 for k in parts}
    taken = 0
    for r in reversed(reports):
        if not r:
            continue
        for k in parts:
            total[k] += parts[k](r)
        taken += 1
        if total[count] >= need:
            break
    return total, taken


def reported(now, history, audit=None, reference_audit=None):
    """The lines of a report on the free royals of an iteration (`now`: numbers()) and of those before it
    (`history`: oldest first), and on the royals left when all could be kept (`audit`: the audit summary
    of the iteration, `reference_audit`: the baseline's). Returns {name: text}; nothing here stops a run."""
    out = {}
    n, k = now["positions"], now["taken"]
    reports = list(history) + [now]
    total, used = pooled(reports, POOL, "positions", {"positions": lambda r: r["positions"], "taken": lambda r: r["taken"]})
    out["free royal, the move"] = "where the search decides, a free royal is taken in %d of %d positions of this iteration (%s); the last %d iterations together: %d of %d (%s)" % (
        k, n, "%.1f %%" % (100.0 * k / n) if n else "-", used, total["taken"], total["positions"],
        "%.1f %%" % (100 * total["taken"] / total["positions"]) if total["positions"] else "-")
    total, used = pooled(reports, SEARCHES, "n", {"n": lambda r: r["searches_with_detail"],
                                                   "prior": lambda r: (r["prior_on_capture"] or 0) * r["searches_with_detail"],
                                                   "target": lambda r: (r["target_on_capture"] or 0) * r["searches_with_detail"]})
    if total["n"]:
        out["free royal, the target"] = "in %d full searches that decided a free royal (the last %d iterations), the policy target has %.1f %% on the capture and the prior %.1f %%" % (
            total["n"], used, 100 * total["target"] / total["n"], 100 * total["prior"] / total["n"])
    else:
        out["free royal, the target"] = "no full search decided a free royal"
    if audit is not None:
        per = lambda a: "%.1f" % (1e5 * a["left_royal_avoidable"]) if a.get("left_royal_avoidable") is not None else "-"
        out["a royal left"] = "a royal is left to be taken when a move could have kept all: %d times in %d plies, %s in 100,000%s" % (
            audit["left_royal_avoidable_count"], audit["plies"], per(audit),
            " (baseline: %s)" % per(reference_audit) if reference_audit else "")
    return out


# ---------------------------------------------------------------- the prior on the capture at fixed starts

def load_starts(path):
    """The fixed starts: a JSON list of {"sample": hex of a sample record, "open": bool}."""
    data = json.load(open(path))
    samples = np.frombuffer(b"".join(bytes.fromhex(r["sample"]) for r in data), lib.SAMPLE)
    return samples, np.array([bool(r["open"]) for r in data])


def prior_at_starts(net, device, samples, is_open, batch=64):
    """The network's prior on the capture of the free royal at the fixed starts: its mean over all of
    them and over the open ones."""
    import torch
    from . import train

    enc = lib.Encoder(threads=8)
    was = net.training
    net.eval()
    share = []
    with torch.no_grad():
        for a in range(0, len(samples), batch):
            e = enc.encode(samples[a:a + batch])
            b, _ = train.to_torch(e, None, device)
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                logits = net(b)["policy"].float().cpu().numpy()
            for i in range(len(e["move_begin"]) - 1):
                lo, hi = e["move_begin"][i], e["move_begin"][i + 1]
                royal = e["royals_captured"][lo:hi] > 0
                share.append(float(prior_of(logits[lo:hi].astype(np.float64))[royal].sum()))
    net.train(was)
    share = np.array(share)
    return {"positions": int(len(share)), "prior_on_capture": float(share.mean()), "open": int(is_open.sum()),
            "open_prior_on_capture": float(share[is_open].mean()) if is_open.any() else None}
