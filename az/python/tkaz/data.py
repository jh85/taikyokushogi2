"""Batches of samples for supervised training and for the probes of Phase 0."""
import os
import queue
import threading

import numpy as np
import torch

from . import lib

SLOG = 8.0      # a material change d is learned as sign(d) * log2(1 + |d|) / SLOG


class Source:
    """A sample file, the weight with which batches draw from it, and, if the file NAME.best.npz is
    there (az/scripts/make_best_sets.py), the baseline player's best moves on every position."""

    def __init__(self, path, weight=1.0, name=None):
        self.samples = lib.read_samples(path)
        self.weight = weight
        self.name = name or path
        self.best = None
        side = path[:-4] + ".best.npz"
        if os.path.exists(side):
            z = np.load(side)
            self.best = (z["begin"], z["index"])
            if len(self.best[0]) != len(self.samples) + 1:
                raise ValueError("%s does not belong to %s" % (side, path))

    def take(self, indices):
        """(records, their best sets or None)."""
        recs = np.array(self.samples[indices])
        if self.best is None:
            return recs, [None] * len(recs)
        begin, index = self.best
        return recs, [index[begin[i]:begin[i + 1]] for i in indices]


def labels_of(recs, enc, best=None):
    """The targets of a batch, as numpy arrays. recs: SAMPLE records; enc: their encoding; best: for each
    record the baseline player's best moves (sorted-list indices), or None."""
    n = len(recs)
    begin = enc["move_begin"]
    decided = recs["end_kind"] == 0
    out = {}
    # value: the winner of a decided game, asked in its last 100 plies
    out["value_target"] = np.where(recs["result"] > 0, 0, np.where(recs["result"] < 0, 2, 1)).astype(np.int64)
    out["value_mask"] = decided & (recs["plies_to_end"] <= 100)
    # tactics: does the mover have a win in 3 (positions drawn for this question only)
    tactics = recs["stratum"] >= 2
    out["tactic_target"] = recs["win3"].astype(np.float32)
    out["tactic_mask"] = tactics
    # policy: a set of target moves for a position. On the tactics positions with a win in 3, the moves
    # that win. On the baseline player's positions, the moves it scores best: it plays one of them at
    # random, and there are hundreds when nothing is to be gained (the played move alone if the mate
    # checker chose it, or if the sets are not at hand).
    idx, pos = [], []
    size = np.zeros(n, np.int64)
    for i in np.nonzero(tactics & (recs["win3"] > 0))[0]:
        moves = recs["win3_moves"][i]
        moves = moves[moves >= 0]
        idx.extend(begin[i] + moves)
        pos.extend([i] * len(moves))
        size[i] = len(moves)
    base = (~tactics) & (recs["mover_player"] == 3) & (recs["played"] >= 0)
    for i in np.nonzero(base)[0]:
        moves = best[i] if best is not None and best[i] is not None else None
        if moves is None or recs["played"][i] not in moves:
            moves = [recs["played"][i]]
        idx.extend(begin[i] + np.asarray(moves, np.int64))
        pos.extend([i] * len(moves))
        size[i] = len(moves)
    out["policy_index"] = np.asarray(idx, np.int64)
    out["policy_pos"] = np.asarray(pos, np.int64)
    out["policy_size"] = size
    out["policy_kind"] = np.where(tactics & (recs["win3"] > 0), 1, np.where(base, 2, 0)).astype(np.int64)
    # short horizons, on the games of the baseline player
    m = recs["material"].astype(np.float32)
    out["material_target"] = np.sign(m) * np.log2(1 + np.abs(m)) / SLOG
    out["royal_target"] = np.concatenate([recs["mover_loses_royal"], recs["opp_loses_royal"]], 1).astype(np.float32)
    out["short_mask"] = (~tactics) & (recs["mover_player"] == 3)
    assert len(out["value_target"]) == n
    return out


def to_torch(recs, enc, device, best=None):
    """(batch for the network, labels), on `device`."""
    t = lambda a, dtype=None: torch.as_tensor(a if dtype is None else a.astype(dtype)).to(device, non_blocking=True)
    n = len(recs)
    counts = np.diff(enc["move_begin"])
    moves = {
        "batch": t(np.repeat(np.arange(n), counts)),
        "from": t(enc["from"], np.int64), "to": t(enc["to"], np.int64),
        "flags": t(enc["flags"], np.int64), "ncap": t(enc["ncap"], np.int64),
        "royals_captured": t(enc["royals_captured"], np.int64), "royals_after": t(enc["royals_after"], np.int64),
        "cap_move": t(enc["cap_move"]), "cap_sq": t(enc["cap_sq"], np.int64),
    }
    batch = {"board": t(enc["board"], np.int64), "planes": t(enc["planes"]), "global": t(enc["global"]), "moves": moves}
    labels = {k: t(v) for k, v in labels_of(recs, enc, best).items()}
    labels["move_counts"] = t(counts)
    return batch, labels


class Loader:
    """Random batches from several sources, encoded on background threads."""

    def __init__(self, sources, batch_size, seed=0, workers=3, threads=10, prefetch=6):
        self.sources, self.batch_size = sources, batch_size
        w = np.array([s.weight for s in sources], np.float64)
        self.share = w / w.sum()
        self.q = queue.Queue(prefetch)
        self.stop = False
        self.threads = [threading.Thread(target=self._work, args=(seed + i, threads), daemon=True) for i in range(workers)]
        for th in self.threads:
            th.start()

    def _work(self, seed, threads):
        rng = np.random.default_rng(seed)
        enc = lib.Encoder(threads=threads)
        while not self.stop:
            parts = rng.multinomial(self.batch_size, self.share)
            taken = [s.take(np.sort(rng.integers(0, len(s.samples), k))) for s, k in zip(self.sources, parts) if k]
            recs = np.concatenate([r for r, _ in taken])
            best = [b for _, bs in taken for b in bs]
            self.q.put((recs, enc.encode(recs), best))

    def next(self, device):
        recs, enc, best = self.q.get()
        return to_torch(recs, enc, device, best)

    def close(self):
        self.stop = True
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass


def batches_of(source, batch_size, enc, limit=None):
    """Every sample of a source once, in order (for evaluation): (records, encoding, best sets)."""
    n = len(source.samples) if limit is None else min(limit, len(source.samples))
    for a in range(0, n, batch_size):
        recs, best = source.take(np.arange(a, min(a + batch_size, n)))
        yield recs, enc.encode(recs), best
