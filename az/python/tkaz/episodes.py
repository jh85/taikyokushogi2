"""What the reports and the archive need from the records of an iteration or of a match
(docs/az_training_v0.2.md, 6.1): one pass over every record file.

Of every episode: how it started and ended, whether anything was captured, when the first royal fell.
Of every ply: the royal audit and the capture audit by agent and kind of search, the plies since the
last capture or promotion, and, for episodes that ended with a real result, the network's value and
the material next to that result. Every `every`-th position is a candidate for the archive.
"""
import multiprocessing
import os

import numpy as np

from . import lib, records, rows

EPISODE = np.dtype([
    ("file", "<u2"), ("offset", "<u8"), ("job", "<u4"), ("archive_id", "<u4"), ("start_kind", "u1"), ("end", "u1"),
    ("winner", "i1"), ("sente_agent", "u1"), ("sente_first", "u1"), ("progress", "u1"),     # progress: something was captured or promoted
    ("plies", "<u4"), ("start_ply", "<u4"), ("horizon", "<u4"),
    ("first_royal", "<i4"),          # the ply of the episode that captured the first royal in it; -1: none
    ("searched", "<u4"), ("full", "<u4"), ("proven", "<u4"), ("network", "<u4", (2,)),
])
CANDIDATE = np.dtype([
    ("file", "<u2"), ("offset", "<u8"), ("episode", "<u4"), ("ply", "<u4"), ("true_ply", "<u4"), ("pieces", "<u2"),
    ("since_royal", "<i4"),          # plies since the first royal fell in this episode; -1: none has
    ("value", "<f4"), ("raw", "<f4"),    # W - L for the mover: the search's value of the position, the network's
    ("kind", "u1"), ("network", "<u4"),
])
# A ply of an episode that ended with a real result. value: the network's, W - L for the mover; nan for an engine player's move.
REAL = np.dtype([("value", "<f4"), ("material", "<f4"), ("plies_to_end", "<u4"), ("result", "i1"), ("start_kind", "u1"), ("agent", "u1"),
                 ("true_ply", "<u4")])

# The audit counters, by agent (0, 1) and kind of move (FAST, FULL, ENGINE).
FAST, FULL, ENGINE = 0, 1, 2
COUNTERS = ["plies", "royal_capturable", "royal_free", "took_free", "left_royal", "left_royal_avoidable", "scored", "winning_capture",
            "took_winning", "regret_pawn",       # regret_pawn: scored plies whose move is a Pawn or more below the baseline's best
            "royal_free_search", "took_free_search"]     # a free royal where the search decides, not the root by rule (az/src/audit.h)
SINCE_BINS = 4097          # plies since the last capture or promotion, 4096 and more together
START_KINDS = 8

REAL_ENDS = (records.END_ROYALS, 2, 3, 4, 5, records.END_MOVE_LIMIT, records.END_BARE_ROYALS)


def has_real_result(end):
    """The episode ended with a result of the game: by the rules, the move limit (a draw), or the bare-royal table."""
    return np.isin(end, REAL_ENDS)


def digest_part(args):
    path, file_index, out, every, royal_audit, capture_every, seed, real_every = args
    surplus = lib.last_royal_surplus()
    enc = rows.encoder()
    rng = np.random.default_rng(seed * 100003 + file_index)
    episodes, candidates, real = [], [], []
    audit = np.zeros((2, 3, len(COUNTERS)), np.int64)
    regret = np.zeros((2, 3), np.float64)
    since = np.zeros((START_KINDS, SINCE_BINS), np.int64)
    for game in records.read_games(path):
        h, moves = game.header, game.moves
        e = np.zeros(1, EPISODE)[0]
        sente_first = game.start_sfen.split()[1] == "b"
        e["file"], e["offset"], e["job"], e["archive_id"] = file_index, game.offset, h["job"], h["archive_id"]
        e["start_kind"], e["end"], e["winner"], e["sente_agent"], e["sente_first"] = h["start_kind"], h["end"], h["winner"], h["sente_agent"], sente_first
        e["plies"], e["start_ply"], e["horizon"] = moves, h["start_ply"], h["horizon"]
        e["network"] = h["agent"]["network"]
        e["first_royal"] = -1
        if moves:
            pl = game.plies[:moves]
            s = enc.scan(game.raw, moves, royal_audit, capture_every)
            t = np.arange(moves)
            sente = (t % 2 == 0) == sente_first
            agent = np.where(sente, int(h["sente_agent"]), 1 - int(h["sente_agent"]))
            how = np.where(pl["kind"] == records.KIND_ENGINE, ENGINE, np.where(pl["flags"] & records.PLY_FULL != 0, FULL, FAST))
            a = s["audit"]
            scored = (a & lib.AUDIT_SCORED) != 0
            columns = [np.ones(moves, bool), a & lib.AUDIT_ROYAL_CAPTURABLE != 0, a & lib.AUDIT_ROYAL_FREE != 0, a & lib.AUDIT_TOOK_FREE != 0,
                       a & lib.AUDIT_LEFT_ROYAL != 0, (a & lib.AUDIT_LEFT_ROYAL != 0) & (a & lib.AUDIT_COULD_KEEP != 0), scored,
                       a & lib.AUDIT_WINNING_CAPTURE != 0, a & lib.AUDIT_TOOK_WINNING != 0, scored & (np.nan_to_num(s["regret"]) >= 1),
                       (a & lib.AUDIT_ROYAL_FREE != 0) & (s["by_rule"] == 0), (a & lib.AUDIT_TOOK_FREE != 0) & (s["by_rule"] == 0)]
            for k, col in enumerate(columns):
                np.add.at(audit[:, :, k], (agent, how), col)
            np.add.at(regret, (agent[scored], how[scored]), np.minimum(s["regret"][scored], 1000.0))
            np.add.at(since[int(h["start_kind"]) % START_KINDS], np.minimum(s["since_irreversible"], SINCE_BINS - 1), 1)
            took = np.nonzero(s["royals_taken"] > 0)[0]
            e["first_royal"] = int(took[0]) if len(took) else -1
            e["progress"] = bool((s["captures"] > 0).any() or (s["promoted"] > 0).any())
            searched = pl["kind"] != records.KIND_ENGINE
            e["searched"] = int(searched.sum())
            e["full"] = int((searched & (pl["flags"] & records.PLY_FULL != 0)).sum())
            e["proven"] = int((searched & (pl["kind"] != records.KIND_SEARCHED)).sum())
            true_ply = int(h["start_ply"]) + t
            scalar = lambda name: pl[name][:, 0].astype(np.float32) - pl[name][:, 2].astype(np.float32)
            if has_real_result(int(h["end"])):
                r = np.zeros(moves, REAL)
                r["value"] = np.where(searched, scalar("raw"), np.nan)       # an engine player's move has no value
                m = lib.material_for_prediction(s["material"].astype(np.float64), s["royals"], surplus)   # every royal at its ordinary value
                r["material"] = np.where(sente, m[:, 0] - m[:, 1], m[:, 1] - m[:, 0])
                r["plies_to_end"] = moves - t
                winner = int(h["winner"])
                r["result"] = 0 if winner < 0 else np.where(sente == (winner == 0), 1, -1)
                r["start_kind"], r["agent"], r["true_ply"] = h["start_kind"], agent, true_ply
                real.append(r[::real_every] if real_every > 1 else r)
            if every > 0:
                pick = np.arange(int(rng.integers(every)), moves, every)
                c = np.zeros(len(pick), CANDIDATE)
                c["file"], c["offset"], c["episode"], c["ply"], c["true_ply"] = file_index, game.offset, len(episodes), pick, true_ply[pick]
                c["pieces"] = s["pieces"][pick].sum(1)
                c["since_royal"] = np.where((e["first_royal"] >= 0) & (pick > e["first_royal"]), pick - e["first_royal"] - 1, -1)
                c["value"], c["raw"], c["kind"] = scalar("mix")[pick], scalar("raw")[pick], pl["kind"][pick]
                c["network"] = h["agent"]["network"][agent[pick]]
                candidates.append(c)
        episodes.append(e)
    cat = lambda parts, dtype: np.concatenate(parts) if parts else np.zeros(0, dtype)
    np.savez(out, episodes=np.array(episodes, EPISODE), candidates=cat(candidates, CANDIDATE), real=cat(real, REAL), audit=audit, regret=regret,
             since=since)
    return len(episodes)


def digest(files, out_dir, every=8, royal_audit=True, capture_every=4, seed=0, processes=32, real_every=1):
    """Digests record files on several processes and joins the parts. Returns a dict of arrays: episodes,
    candidates (their `episode` is an index into episodes), real (of every real_every-th ply), audit,
    regret, since."""
    os.makedirs(out_dir, exist_ok=True)
    jobs = [(path, i, os.path.join(out_dir, "d%04d.npz" % i), every, royal_audit, capture_every, seed, real_every) for i, path in enumerate(files)]
    with multiprocessing.get_context("fork").Pool(min(processes, max(1, len(jobs)))) as pool:
        pool.map(digest_part, jobs, chunksize=1)
    parts = [np.load(j[2]) for j in jobs]
    out = {"audit": sum(p["audit"] for p in parts), "regret": sum(p["regret"] for p in parts), "since": sum(p["since"] for p in parts)}
    base, cands = 0, []
    for p in parts:
        c = p["candidates"].copy()
        c["episode"] += base
        cands.append(c)
        base += len(p["episodes"])
    out["episodes"] = np.concatenate([p["episodes"] for p in parts])
    out["candidates"] = np.concatenate(cands)
    out["real"] = np.concatenate([p["real"] for p in parts])
    for j in jobs:
        os.remove(j[2])
    np.savez(os.path.join(out_dir, "digest.npz"), **out)
    return out


def load(out_dir):
    return dict(np.load(os.path.join(out_dir, "digest.npz")))


def median_since(since):
    """The median of the plies since the last capture or promotion, from a histogram."""
    total = since.sum()
    if total == 0:
        return float("nan")
    return float(np.searchsorted(np.cumsum(since), total / 2.0))


def audit_summary(audit, regret, agent=None, how=None):
    """The audits as rates, over the agents and kinds of move asked for (default: all)."""
    a = audit[agent] if agent is not None else audit.sum(0)
    g = regret[agent] if agent is not None else regret.sum(0)
    if how is not None:
        a, g = a[how], g[how]
    else:
        a, g = a.sum(0), g.sum(0)
    c = dict(zip(COUNTERS, (int(x) for x in a)))
    rate = lambda x, y: c[x] / c[y] if c[y] else None
    split = {}
    if "royal_free_search" in c:         # a digest from before the split has no such counters
        by_rule, by_rule_taken = c["royal_free"] - c["royal_free_search"], c["took_free"] - c["took_free_search"]
        split = {"free_royal_by_rule_positions": by_rule, "free_royal_by_rule_taken": by_rule_taken / by_rule if by_rule else None,
                 "free_royal_search_positions": c["royal_free_search"], "free_royal_search_taken": rate("took_free_search", "royal_free_search")}
    return {
        "plies": c["plies"],
        "free_royal_positions": c["royal_free"], "free_royal_taken": rate("took_free", "royal_free"), **split,
        "royal_capturable_positions": c["royal_capturable"],
        "left_royal": rate("left_royal", "plies"), "left_royal_avoidable": rate("left_royal_avoidable", "plies"),
        "left_royal_avoidable_count": c["left_royal_avoidable"],
        "scored": c["scored"], "winning_capture_positions": c["winning_capture"], "winning_capture_taken": rate("took_winning", "winning_capture"),
        "mean_regret": float(g) / c["scored"] if c["scored"] else None, "regret_a_pawn_or_more": rate("regret_pawn", "scored"),
    }
