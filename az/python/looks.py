"""What the records of self-play say about the opening and about repetition (az/REPORT_restart.md, sections 28
to 30): the positions of a game, the moves that undo the mover's last, the plies that return to a position
the game has seen. Used by opening_test.py, draw_test.py and the report of an iteration (loop.py). CPU only."""
import glob
import hashlib
import math
import multiprocessing
import os

import numpy as np

from tkaz import records
from tkaz import rows as rows_mod

_ENC = None


def encoder():
    global _ENC
    if _ENC is None:
        _ENC = rows_mod.encoder()
    return _ENC


def keys_of(game, plies):
    """A key of the position before each of the plies asked for (ascending; a ply the game has not reached is
    left out): the board and the side to move."""
    plies = [int(t) for t in plies if t < game.moves]
    if not plies:
        return []
    samples, _royal, _fate = encoder().replay(game.raw, np.asarray(plies, np.uint32))
    return [hashlib.blake2b(s["board"].tobytes() + bytes([int(s["stm"])]), digest_size=12).digest() for s in samples]


def values_of(game):
    """The search's value of every played ply, win less loss for its mover, and whether Sente moves there."""
    n = game.moves
    p = game.plies[:n]
    v = p["mix"][:, 0].astype(float) - p["mix"][:, 2].astype(float)
    sente = (np.arange(n) % 2 == 0) == (game.start_sfen.split()[1] == "b")
    return v, sente


def rank_of_played(game, t):
    """The place of the move played at ply t among the legal moves by their prior (0: the prior's first), or
    None if the ply has no detail."""
    d = game.detail(t)
    if d is None or int(game.plies[t]["kind"]) != records.KIND_SEARCHED:
        return None
    logits = d[0]
    return int((logits > logits[int(game.plies[t]["sorted"])]).sum())


def undo_of(game):
    """For every played ply: the move takes the piece back to the square it came from with the mover's last move."""
    n = game.moves
    p = game.plies[:n]
    fr, to = p["from"].astype(int), p["to"].astype(int)
    undo = np.zeros(n, bool)
    if n > 2:
        undo[2:] = (fr[2:] == to[:-2]) & (to[2:] == fr[:-2]) & (fr[2:] != to[2:])
    return undo


def game_facts(game, at=(20, 50), special=None):
    """One episode. keys: of the positions before the plies `at`. returns: the plies whose move leads to a
    position the episode has seen before (from its start). undo, undo_back: the moves that undo the mover's
    last, and those of them that lead to a position seen before (the others are one side's alone: the other
    side has moved on in between). royal: the ply (from 1) that first captured a royal, or None."""
    n = game.moves
    h = game.header
    out = {"job": int(h["job"]), "plies": n, "end": records.END_NAMES[int(h["end"])], "winner": int(h["winner"]),
           "keys": {int(t): k for t, k in zip([t for t in at if t < n], keys_of(game, at))}}
    if n == 0:
        return out
    keys = keys_of(game, range(n))
    seen, returns = {keys[0]}, np.zeros(n, bool)
    for t in range(n - 1):                              # the position after ply t is the one before ply t + 1
        returns[t] = keys[t + 1] in seen
        seen.add(keys[t + 1])
    returns[n - 1] = out["end"] in ("repetition", "mutual-perpetual", "perpetual-check")     # the last position is not in the record
    undo = undo_of(game)
    v, sente = values_of(game)
    p = game.plies[:n]
    could = (p["flags"] & records.PLY_COULD_REPEAT) != 0
    scan = encoder().scan(game.raw, n)
    took = np.nonzero(scan["royals_taken"] > 0)[0]
    out.update(returns=int(returns.sum()), undo=int(undo.sum()), undo_back=int((undo & returns).sum()),
               undo_early=int(undo[:300].sum()), plies_early=min(n, 300),
               royal=int(took[0]) + 1 if len(took) else None, could=np.nonzero(could)[0].tolist(),
               v=v.astype(np.float32), sente=sente, opening=np.nonzero((p["flags"] & records.PLY_OPENING) != 0)[0].tolist())
    if special is not None:
        out["ranks"] = [rank_of_played(game, t) for t in range(min(n, special))]
    return out


def _file(args):
    path, at, special = args
    return [game_facts(g, at, special) for g in records.read_games(path)]


def facts_of(prefix, at=(20, 50), special=None, processes=16):
    """game_facts of every game of the record files PREFIX-*.tkg."""
    files = sorted(glob.glob(prefix + "-*.tkg"))
    if not files:
        return []
    with multiprocessing.Pool(min(processes, len(files))) as pool:
        return sorted((g for part in pool.map(_file, [(f, at, special) for f in files]) for g in part), key=lambda g: g["job"])


def different(facts, ply):
    """Of the episodes that reached `ply`: how many, in how many different positions, and how many in the most frequent."""
    keys = [g["keys"][ply] for g in facts if ply in g["keys"]]
    count = {}
    for k in keys:
        count[k] = count.get(k, 0) + 1
    return {"episodes": len(keys), "different": len(count), "most_frequent": max(count.values()) if count else 0}


def _opening_file(args):
    path, kinds, ply = args
    out = []
    for g in records.read_games(path):
        if int(g.header["start_kind"]) in kinds and int(g.header["start_ply"]) == 0:
            out.append((keys_of(g, [ply]), records.END_NAMES[int(g.header["end"])]))
    return out


def opening_of_iteration(files, kinds=(1, 4), ply=20, processes=16):
    """For the report of an iteration: the episodes from the initial position (start kinds O and full), in how
    many different positions they are at `ply`, and how many of them end by repetition."""
    if not files:
        return None
    with multiprocessing.Pool(min(processes, len(files))) as pool:
        got = [x for part in pool.map(_opening_file, [(f, tuple(kinds), ply) for f in files]) for x in part]
    count = {}
    for keys, _end in got:
        if keys:
            count[keys[0]] = count.get(keys[0], 0) + 1
    return {"episodes": len(got), "ply": ply, "reached": sum(count.values()), "different": len(count),
            "most_frequent": max(count.values()) if count else 0, "by_repetition": sum(1 for _k, end in got if end == "repetition")}


def share(x, n):
    """The share sum(x) / sum(n) and its standard error over the episodes (a ratio of sums)."""
    x, n = np.asarray(x, float), np.asarray(n, float)
    if n.sum() == 0:
        return float("nan"), float("nan")
    r = x.sum() / n.sum()
    return float(r), float(np.sqrt(((x - r * n) ** 2).sum()) / n.sum())


def proportion(k, n):
    p = k / n if n else float("nan")
    return float(p), float(math.sqrt(p * (1 - p) / n)) if n else float("nan")
