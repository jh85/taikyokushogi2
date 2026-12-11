"""Rows: the positions the trainer learns from, with their targets (docs/az_training_v0.2.md, 2 and 4).

A block is a directory of parts. A part is NAME.rows.npy (ROW records), NAME.policy.npy (the policy
targets of its rows, one after the other, as uint16) and NAME.json (what was counted while it was made).
Rows come from two sources: games of the baseline player (stage A), where the policy target is a set
of moves, and self-play records, where it is the improved policy of the search.
"""
import json
import os

import numpy as np

from . import lib, records

NSQ = lib.NSQ

ROW = np.dtype([
    ("sample", lib.SAMPLE),          # the position with its counters and the move before it
    ("source", "u1"),                # SOURCE_...
    ("flags", "u1"),                 # ROW_...
    ("start_kind", "u1"),            # of the episode: the trainer's code for the kind of start position
    ("end", "u1"),                   # how the episode ended (records.END_...)
    ("kind", "u1"),                  # of the search (records.KIND_...)
    ("mover", "u1"),                 # the agent that moved: 0 or 1
    ("pad", "u1", (2,)),
    ("game", "<u4"),                 # number of the game in its part
    ("ply", "<u4"),                  # of the episode
    ("plies_to_end", "<u4"),
    ("value", "<f4", (3,)),          # the value target: win, draw, loss for the mover
    ("short", "<f4", (3,)),          # the short-term value target
    ("boot", "<f4"),                 # weight in `value` of a value the episode was cut with
    ("raw", "<f4", (3,)),            # what the record keeps: the network's value,
    ("mix", "<f4", (3,)),            # the search's value of the position,
    ("played", "<f4", (3,)),         # and of the move played
    ("royal", "u1", (4,)),           # a royal of the mover captured within the two horizons, then of the opponent: 0 no, 1 yes, 2 not known
    ("policy_at", "<u8"),            # the policy target: policy[policy_at : policy_at + policy_n]
    ("policy_n", "<u4"),
    ("fate", "u1", (NSQ,)),          # by engine square: 0 empty, 1 not captured within the horizon, 2 captured, 3 not known
])
ROW_VALUE = 1        # stage A: one of the rows of its game that carry the value loss
ROW_POLICY = 2       # the row has a policy target
ROW_SET = 4          # ... a set of moves (sorted-list indices); otherwise one float16 per legal move
ROW_SHORT = 8        # the row has a short-term value target
SOURCE_BASELINE, SOURCE_SELFPLAY = 0, 1

_encoder = None


def encoder():
    """One encoder per process."""
    global _encoder
    if _encoder is None:
        _encoder = lib.Encoder(threads=1)
        records.check_sizes(_encoder)
    return _encoder


class Block:
    """The rows of a directory."""

    def __init__(self, path):
        self.path = path
        names = sorted(f[:-len(".rows.npy")] for f in os.listdir(path) if f.endswith(".rows.npy"))
        if not names:
            raise ValueError("%s holds no rows" % path)
        self.names = names
        self.rows = [np.load(os.path.join(path, n + ".rows.npy"), mmap_mode="r") for n in names]
        self.policy = [np.load(os.path.join(path, n + ".policy.npy"), mmap_mode="r") for n in names]
        self.meta = [json.load(open(os.path.join(path, n + ".json"))) for n in names]
        self.begin = np.cumsum([0] + [len(r) for r in self.rows])

    def __len__(self):
        return int(self.begin[-1])

    def take(self, indices):
        """(rows, the policy target of each as a uint16 array) for indices into the block."""
        indices = np.asarray(indices, np.int64)
        part = np.searchsorted(self.begin, indices, side="right") - 1
        out = np.empty(len(indices), ROW)
        policy = [None] * len(indices)
        for p in np.unique(part):
            sel = np.nonzero(part == p)[0]
            local = indices[sel] - self.begin[p]
            order = np.argsort(local, kind="stable")
            got = self.rows[p][local[order]]
            out[sel[order]] = got
            for j, row in zip(sel[order], got):
                a = int(row["policy_at"])
                policy[j] = np.array(self.policy[p][a:a + int(row["policy_n"])])
        return out, policy

    def first_games(self, games):
        """The number of rows of the first parts that together hold at most `games` games (at least one part)."""
        total, rows = 0, 0
        for p, m in enumerate(self.meta):
            if p and total + m["games"] > games:
                break
            total += m["games"]
            rows = int(self.begin[p + 1])
        return rows, total

    def column(self, name):
        return np.concatenate([np.asarray(r[name]) for r in self.rows])

    def counted(self):
        """The sums of what the parts counted."""
        out = {}
        for m in self.meta:
            for k, v in m.items():
                if isinstance(v, (int, float)):
                    out[k] = out.get(k, 0) + v
        return out


def write_part(prefix, rows, policy, meta):
    np.save(prefix + ".rows.npy", rows)
    np.save(prefix + ".policy.npy", policy)
    with open(prefix + ".json", "w") as f:
        json.dump(meta, f)


def one_hot(result):
    """W/D/L from +1, 0, -1."""
    result = np.asarray(result)
    return np.stack([result > 0, result == 0, result < 0], -1).astype(np.float32)


# ---------------------------------------------------------------- stage A: games of the baseline player

def baseline_part(path, prefix, per_game=32, value_rows=16, seed=0):
    """Rows from the baseline games of one record file. Of every game `per_game` positions, one from each
    equal stretch of it; half of them (value_rows of per_game, alternating) carry the value loss. The
    policy target is the set of moves the baseline player scores best, or the move played where its mate
    checker chose. Returns the meta of the part."""
    enc = encoder()
    rng = np.random.default_rng(seed)
    out, policy, at, games = [], [], 0, 0
    step = max(1, per_game // max(1, value_rows))
    for game in records.read_games(path):
        n = game.moves
        if n == 0:
            continue
        k = min(per_game, n)
        plies = np.unique(np.minimum(((np.arange(k) + rng.random(k)) * n / k).astype(np.int64), n - 1)).astype(np.uint32)
        samples, royal, fate = enc.replay(game.raw, plies)
        begin, index = enc.baseline_best(samples)
        r = np.zeros(len(plies), ROW)
        r["sample"] = samples
        r["source"] = SOURCE_BASELINE
        r["start_kind"] = game.header["start_kind"]
        r["end"] = game.header["end"]
        r["kind"] = game.plies["kind"][plies]
        r["mover"] = (plies % 2) ^ int(game.header["sente_agent"]) ^ (0 if game.start_sfen.split()[1] == "b" else 1)
        r["game"] = games
        r["ply"] = plies
        r["plies_to_end"] = samples["plies_to_end"]
        r["value"] = one_hot(samples["result"])
        r["royal"] = royal
        r["fate"] = fate
        flags = np.full(len(plies), ROW_POLICY | ROW_SET, np.uint8)
        flags[(np.arange(len(plies)) + int(rng.integers(step))) % step == 0] |= ROW_VALUE
        r["flags"] = flags
        for i in range(len(plies)):
            best = index[begin[i]:begin[i + 1]]
            played = int(samples["played"][i])
            if played < 0:
                raise ValueError("%s: a move without its place in the sorted list" % path)
            if played not in best:
                best = np.array([played])
            r["policy_at"][i] = at
            r["policy_n"][i] = len(best)
            policy.append(best.astype(np.uint16))
            at += len(best)
        out.append(r)
        games += 1
    rows = np.concatenate(out) if out else np.zeros(0, ROW)
    meta = {"source": "baseline", "file": os.path.basename(path), "games": games, "rows": len(rows), "per_game": per_game,
            "value_rows": int((rows["flags"] & ROW_VALUE != 0).sum())}
    write_part(prefix, rows, np.concatenate(policy) if policy else np.zeros(0, np.uint16), meta)
    return meta


# ---------------------------------------------------------------- stage B: self-play records

def top_outside(logits, moves, pi, top=16):
    """Of the moves the search sampled, how many lie outside the `top` moves with the highest prior, and
    how much of the improved policy does. Returns (sampled, of them outside, mass outside)."""
    finite = np.isfinite(logits)
    if finite.sum() <= top:
        return len(moves), 0, 0.0
    order = np.argpartition(-np.where(finite, logits, -np.inf), top - 1)
    inside = np.zeros(len(logits), bool)
    inside[order[:top]] = True
    return len(moves), int((~inside[moves]).sum()), float(pi[~inside].sum())


def selfplay_part(path, prefix, lam=1 - 1 / 128, lam_short=1 - 1 / 16, source="mix", cut_average=16, royal_horizons=(16, 64),
                  fate_horizon=16, target_scale=None, result_share=0.0):
    """Rows from the self-play records of one file: every ply whose search was recorded in full. The value
    target is the lambda-return over the values of all plies of its episode (records.value_targets), the
    short-term target the same with lam_short; at a proven root both are the exact value. The policy
    target is the improved policy, or the winning move at a proven win. target_scale: the value weight
    (c_scale) the policy target is built with; None: the one the search played with. result_share, an
    experiment: in an episode that ended with a result of the game, this share of the value target is
    that result and the rest the lambda-return. Returns the meta of the part."""
    enc = encoder()
    out, policy, at, games = [], [], 0, 0
    count = {"searched": 0, "proven": 0, "sampled": 0, "sampled_outside": 0, "mass_outside": 0.0, "root_tested": 0, "root_fired": 0,
             "unsafe": 0, "legal": 0}
    exact = {records.KIND_WIN1: (1.0, 0.0, 0.0), records.KIND_WIN3: (1.0, 0.0, 0.0), records.KIND_ALL_LOSE: (0.0, 0.0, 1.0)}
    for game in records.read_games(path):
        moves = game.moves
        h = game.header
        if moves == 0:
            continue
        pl = game.plies[:moves]
        sel = np.nonzero((pl["flags"] & records.PLY_DETAIL) != 0)[0]
        games += 1
        if len(sel) == 0:
            continue
        value, boot = records.value_targets(game, lam, source, cut_average)
        short, _ = records.value_targets(game, lam_short, source, cut_average)
        if result_share > 0 and boot[moves - 1] == 0:
            result, _ = records.value_targets(game, 1.0, source, cut_average)
            value = ((1 - result_share) * value + result_share * result).astype(np.float32)
        samples, royal, fate = enc.replay(game.raw, sel.astype(np.uint32), royal_horizons, fate_horizon)
        sente_first = game.start_sfen.split()[1] == "b"
        r = np.zeros(len(sel), ROW)
        r["sample"] = samples
        r["source"] = SOURCE_SELFPLAY
        r["start_kind"] = h["start_kind"]
        r["end"] = h["end"]
        r["kind"] = pl["kind"][sel]
        r["mover"] = (sel % 2) ^ int(h["sente_agent"]) ^ (0 if sente_first else 1)
        r["game"] = games - 1
        r["ply"] = sel
        r["plies_to_end"] = samples["plies_to_end"]
        r["value"] = value[sel]
        r["short"] = short[sel]
        r["boot"] = boot[sel]
        for name in ("raw", "mix", "played"):
            r[name] = pl[name][sel]
        r["royal"] = royal
        r["fate"] = fate
        for i, t in enumerate(sel):
            logits, visited, d = game.detail(int(t))
            kind = int(pl["kind"][t])
            flags = ROW_SHORT
            if kind == records.KIND_SEARCHED:
                agent = h["agent"][int(r["mover"][i])]
                pi, _ = enc.improved_policy(logits, pl["raw"][t].astype(np.float32), visited, float(agent["c_visit"]),
                                            float(agent["c_scale"]) if target_scale is None else float(target_scale))
                flags |= ROW_POLICY
                count["searched"] += 1
                sampled, outside, mass = top_outside(logits, visited["move"].astype(np.int64), pi)
                count["sampled"] += sampled
                count["sampled_outside"] += outside
                count["mass_outside"] += mass
                count["root_tested"] += int(d["root_tested"])
                count["root_fired"] += int(d["root_fired"])
                count["unsafe"] += int(d["unsafe"])
                count["legal"] += len(logits)
            else:
                count["proven"] += 1
                r["value"][i] = r["short"][i] = exact[kind]
                r["boot"][i] = 0
                pi = np.zeros(len(logits), np.float32)
                if kind != records.KIND_ALL_LOSE:
                    pi[int(pl["sorted"][t])] = 1
                    flags |= ROW_POLICY
            r["flags"][i] = flags
            r["policy_at"][i] = at
            r["policy_n"][i] = len(pi)
            policy.append(pi.astype(np.float16).view(np.uint16))
            at += len(pi)
        out.append(r)
    rows = np.concatenate(out) if out else np.zeros(0, ROW)
    meta = dict(count, source="selfplay", file=os.path.basename(path), games=games, rows=len(rows), lam=lam, lam_short=lam_short,
                value_source=source, cut_average=cut_average)
    write_part(prefix, rows, np.concatenate(policy) if policy else np.zeros(0, np.uint16), meta)
    return meta


def _run(job):
    kind, args, kwargs = job
    return (baseline_part if kind == "baseline" else selfplay_part)(*args, **kwargs)


def build_block(kind, files, out_dir, processes=32, **kwargs):
    """Makes a block from record files, one part per file, on several processes. Returns the metas."""
    import multiprocessing

    os.makedirs(out_dir, exist_ok=True)
    jobs = []
    for i, path in enumerate(files):
        prefix = os.path.join(out_dir, "p%04d" % i)
        kw = dict(kwargs, seed=kwargs.get("seed", 0) * 100003 + i) if kind == "baseline" else kwargs
        jobs.append((kind, (path, prefix), kw))
    with multiprocessing.get_context("fork").Pool(min(processes, max(1, len(jobs)))) as pool:
        return pool.map(_run, jobs, chunksize=1)
