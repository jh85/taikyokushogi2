"""The archive of start positions (docs/az_training_v0.2.md, 3.2).

An entry points at a position of a game record (file, where the record starts, ply) and keeps what
sampling and the reports need. The position itself is rebuilt from the record when an episode is
started from it, with its ply counters and the move before it.
"""
import json
import os

import numpy as np

from . import records

ENTRY = np.dtype([
    ("id", "<u4"),               # 1 and up; 0 in a record means "no archive entry"
    ("iteration", "<i4"),        # that made it; 0: a game of the baseline player
    ("file", "<u4"),             # index into Archive.files
    ("offset", "<u8"), ("ply", "<u4"),
    ("true_ply", "<u4"),         # plies of the whole game before the position
    ("phase", "u1"),             # M or E
    ("since_royal", "<i4"),      # E: plies since the first royal fell; M: -1
    ("pieces", "<u2"),
    ("depth", "u1"),             # episodes between the entry and its source game
    ("e_depth", "u1"),           # E: episodes between it and the episode in which the first royal fell
    ("chain", "<u4"),            # the source: everything that descends from one game
    ("network", "<u4"),
    ("value", "<f4"), ("raw", "<f4"),     # W - L for the mover: the search's value of the position, the network's
])
M, E = 1, 2
# start_kind of a job and of its record
START_O, START_M, START_E, START_FULL = 1, 2, 3, 4
START_NAMES = {START_O: "O", START_M: "M", START_E: "E", START_FULL: "full"}

# Classes of E starts by the plies since the first royal fell, and their shares of the E starts: those of
# full baseline games when a game is drawn first and then one of its endgame positions.
CLASS_EDGES = [0, 32, 128, 512, 2048]
CLASS_NAMES = ["E1", "E2", "E3", "E4", "E5"]
CLASS_SHARES = [0.230, 0.187, 0.286, 0.253, 0.045]


def class_of(since_royal):
    return np.searchsorted(CLASS_EDGES, since_royal, side="right") - 1


class Archive:
    def __init__(self, path, max_depth_m=8, max_depth_e=4, value_limit=0.9, window=16):
        self.path = path
        self.max_depth_m, self.max_depth_e, self.value_limit, self.window = max_depth_m, max_depth_e, value_limit, window
        self.entries = np.zeros(0, ENTRY)
        self.files = []
        self.next_id, self.next_chain = 1, 1
        if os.path.exists(os.path.join(path, "entries.npy")):
            self.entries = np.load(os.path.join(path, "entries.npy"))
            state = json.load(open(os.path.join(path, "state.json")))
            self.files, self.next_id, self.next_chain = state["files"], state["next_id"], state["next_chain"]

    def save(self):
        os.makedirs(self.path, exist_ok=True)
        np.save(os.path.join(self.path, "entries.tmp.npy"), self.entries)
        os.replace(os.path.join(self.path, "entries.tmp.npy"), os.path.join(self.path, "entries.npy"))
        with open(os.path.join(self.path, "state.tmp"), "w") as f:
            json.dump({"files": self.files, "next_id": self.next_id, "next_chain": self.next_chain}, f)
        os.replace(os.path.join(self.path, "state.tmp"), os.path.join(self.path, "state.json"))

    def _file(self, path):
        if path not in self.files:
            self.files.append(path)
        return self.files.index(path)

    def add(self, iteration, digest, files):
        """Puts the candidates of a digest (tkaz.episodes) in. `files`: the record files the digest was made
        of, in its order. Returns what was counted: entries by phase, what was left out and why, the births."""
        ep, cand = digest["episodes"], digest["candidates"]
        file_id = np.array([self._file(os.path.abspath(f)) for f in files], np.int64)
        parents = {int(e["id"]): e for e in self.entries}
        # per episode: phase at its start, plies since the royal fell at its start, depth, chain
        n = len(ep)
        start_e = np.zeros(n, bool)
        start_since = np.zeros(n, np.int64)
        depth = np.zeros(n, np.int64)
        e_depth = np.zeros(n, np.int64)
        chain = np.zeros(n, np.int64)
        known = np.ones(n, bool)
        for i, e in enumerate(ep):
            parent = parents.get(int(e["archive_id"])) if e["archive_id"] else None
            if e["archive_id"] and parent is None:
                known[i] = False          # the start has left the archive: nothing is taken from the episode
            elif parent is None:
                chain[i] = self.next_chain
                self.next_chain += 1
            else:
                start_e[i] = parent["phase"] == E
                start_since[i] = max(int(parent["since_royal"]), 0)
                depth[i] = int(parent["depth"]) + 1
                e_depth[i] = int(parent["e_depth"]) + 1 if start_e[i] else 0
                chain[i] = int(parent["chain"])
        k = cand["episode"].astype(np.int64)
        in_e = start_e[k] | (cand["since_royal"] >= 0)
        since = np.where(start_e[k], start_since[k] + cand["ply"], cand["since_royal"])
        ed = np.where(start_e[k], e_depth[k], 0)
        proven = np.isin(cand["kind"], (records.KIND_WIN1, records.KIND_WIN3, records.KIND_ALL_LOSE, records.KIND_NO_MOVE))
        bare = cand["pieces"] <= 2
        lopsided = ~in_e & (cand["kind"] != records.KIND_ENGINE) & (np.abs(cand["value"]) > self.value_limit)
        deep = np.where(in_e, ed > self.max_depth_e, depth[k] > self.max_depth_m)
        first = (cand["true_ply"] == 0)
        keep = known[k] & ~proven & ~bare & ~lopsided & ~deep & ~first
        c = cand[keep]
        new = np.zeros(len(c), ENTRY)
        new["id"] = self.next_id + np.arange(len(c))
        self.next_id += len(c)
        new["iteration"] = iteration
        new["file"] = file_id[c["file"]]
        for name in ("offset", "ply", "true_ply", "pieces", "network", "value", "raw"):
            new[name] = c[name]
        new["phase"] = np.where(in_e[keep], E, M)
        new["since_royal"] = np.where(in_e[keep], since[keep], -1)
        new["depth"] = np.minimum(depth[k][keep], 255)
        new["e_depth"] = np.minimum(ed[keep], 255)
        new["chain"] = chain[k][keep]
        self.entries = np.concatenate([self.entries, new])
        births = (~start_e) & (ep["first_royal"] >= 0) & known
        return {"candidates": int(len(cand)), "added_m": int((new["phase"] == M).sum()), "added_e": int((new["phase"] == E).sum()),
                "left_out_proven": int((known[k] & proven).sum()), "left_out_bare": int((known[k] & bare & ~proven).sum()),
                "left_out_lopsided": int((known[k] & lopsided).sum()), "left_out_deep": int((known[k] & deep).sum()),
                "left_out_parent_gone": int((~known[k]).sum()), "births": int(births.sum()),
                "births_by_kind": {START_NAMES.get(int(s), str(int(s))): int((births & (ep["start_kind"] == s)).sum()) for s in np.unique(ep["start_kind"])}}

    def expire(self, iteration):
        """Before the self-play of `iteration`: entries of iterations more than `window` back leave."""
        self.entries = self.entries[self.entries["iteration"] >= iteration - self.window]

    def weights(self, phase):
        """(indices of the entries of a phase, the weight of each: one over the entries of its chain in the phase)."""
        idx = np.nonzero(self.entries["phase"] == phase)[0]
        _, inverse, counts = np.unique(self.entries["chain"][idx], return_inverse=True, return_counts=True)
        return idx, 1.0 / counts[inverse]

    def draw(self, rng, phase, n, class_shares=CLASS_SHARES):
        """n entries of a phase (indices into self.entries), with repetition: a chain first, then one of its
        entries. For E, within classes of the plies since the first royal fell, with the given shares."""
        idx, w = self.weights(phase)
        if len(idx) == 0 or n == 0:
            return np.zeros(0, np.int64)
        if phase == M:
            return idx[rng.choice(len(idx), n, p=w / w.sum())]
        cls = class_of(self.entries["since_royal"][idx])
        share = np.array([class_shares[c] if (cls == c).any() else 0.0 for c in range(len(CLASS_EDGES))])
        split = rng.multinomial(n, share / share.sum())
        out = []
        for c, k in enumerate(split):
            if k:
                sel = np.nonzero(cls == c)[0]
                out.append(idx[sel[rng.choice(len(sel), k, p=w[sel] / w[sel].sum())]])
        out = np.concatenate(out)
        rng.shuffle(out)
        return out

    def job_lines(self, encoder, picks, first_job, start_kind, horizon):
        """The lines of a job file for episodes from the entries `picks` (indices), with job ids from first_job on."""
        lines = [None] * len(picks)
        e = self.entries[picks]
        order = np.lexsort((e["ply"], e["offset"], e["file"]))
        at = 0
        while at < len(order):
            j = at
            while j < len(order) and e["file"][order[j]] == e["file"][order[at]] and e["offset"][order[j]] == e["offset"][order[at]]:
                j += 1
            group = order[at:j]
            game = records.read_game_at(self.files[int(e["file"][group[0]])], int(e["offset"][group[0]]))
            plies, inverse = np.unique(e["ply"][group], return_inverse=True)
            samples, _royal, _fate = encoder.replay(game.raw, plies.astype(np.uint32))
            for g, k in zip(group, inverse):
                lines[g] = encoder.job_line(samples[k:k + 1], first_job + int(g), archive_id=int(e["id"][g]), start_kind=start_kind,
                                            sente_agent=0, horizon=horizon)
            at = j
        return lines

    def summary(self):
        """The distribution of the entries, for the reports."""
        en = self.entries
        m, e = en[en["phase"] == M], en[en["phase"] == E]
        cls = class_of(e["since_royal"])
        idx, w = self.weights(E)
        wcls = class_of(en["since_royal"][idx])
        return {
            "entries_m": int(len(m)), "entries_e": int(len(e)), "chains_m": int(len(np.unique(m["chain"]))), "chains_e": int(len(np.unique(e["chain"]))),
            "from_baseline_games": float((en["iteration"] == 0).mean()) if len(en) else None,
            "e_classes_by_entries": [float((cls == c).mean()) if len(e) else None for c in range(len(CLASS_EDGES))],
            "e_classes_by_chain_first": [float(w[wcls == c].sum() / w.sum()) if len(idx) else None for c in range(len(CLASS_EDGES))],
            "m_true_ply_quartiles": [float(x) for x in np.percentile(m["true_ply"], [25, 50, 75])] if len(m) else None,
            "e_pieces_quartiles": [float(x) for x in np.percentile(e["pieces"], [25, 50, 75])] if len(e) else None,
            "depth_m_mean": float(m["depth"].mean()) if len(m) else None, "depth_m_max": int(m["depth"].max()) if len(m) else None,
            "e_depth_mean": float(e["e_depth"].mean()) if len(e) else None, "e_depth_max": int(e["e_depth"].max()) if len(e) else None,
        }


def seed_candidates(digest, rng, per_phase=8):
    """For the first archive: of every baseline game of a digest made with every = 1, up to per_phase
    positions before the first royal fell and up to per_phase after it, drawn evenly. Returns the digest
    with its candidates thinned to those."""
    cand = digest["candidates"]
    ep = digest["episodes"]
    keep = np.zeros(len(cand), bool)
    order = np.argsort(cand["episode"], kind="stable")
    bounds = np.searchsorted(cand["episode"][order], np.arange(len(ep) + 1))
    for i in range(len(ep)):
        mine = order[bounds[i]:bounds[i + 1]]
        e_part = cand["since_royal"][mine] >= 0
        for part in (mine[~e_part & (cand["true_ply"][mine] > 0)], mine[e_part]):
            if len(part):
                keep[rng.choice(part, min(per_phase, len(part)), replace=False)] = True
    return dict(digest, candidates=cand[keep])
