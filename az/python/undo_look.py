"""The moves that undo the mover's last move, from the records of self-play (az/REPORT_restart.md, section 31).
CPU only. An undoing move either leads back into a position the episode has seen ("back") or is one side's
alone: the other side has moved on in between.

  read   --run RUN --iterations 69 77 ...   one file per iteration in RUN/probe/undo (an iteration read is not read again)
  show   --run RUN --groups 129-135 136-138

What is looked at:
 1. the share of the plies that undo, divided, by iteration; and the episodes from the initial position: the
    different positions at ply 20 and the episodes ended by repetition, O and full apart;
 2. in episodes with a winner, over the plies before either side's value first passes LEVEL: the undoing moves
    of the side that loses against those of the side that wins;
 3. the mover's value LATER plies after an undoing move that is one side's alone less its value there, against
    the same after the other quiet moves (no capture, no promotion) in the same cell: the value there (BANDS),
    the part of the game (the ply of the game in hundreds) and the start of the episode (initial position, M, E).
    Later: as in 30.3 (after the end the result for the mover; in an episode cut before, its last search).
"""
import argparse
import glob
import json
import multiprocessing
import os

import numpy as np

import looks
from tkaz import records

LEVEL, LATER = 0.3, 16
BANDS = np.array([-0.5, -0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3, 0.5])       # 10 bands of the value there
PARTS = 5                                                                 # plies of the game 0-99, ..., 400 and more
GROUPS = {1: 0, 4: 0, 2: 1, 3: 2}                                          # start kind -> initial position, M, E
GROUP_NAMES = ["initial position", "M", "E"]
CELLS = 3 * PARTS * (len(BANDS) + 1)
DRAWN = ("repetition", "mutual-perpetual", "perpetual-check")


def one_game(g):
    n = g.moves
    h = g.header
    kind, end, winner = int(h["start_kind"]), records.END_NAMES[int(h["end"])], int(h["winner"])
    from_start = kind in (1, 4) and int(h["start_ply"]) == 0
    out = {"kind": kind, "end": end, "plies": n, "from_start": from_start, "key20": None,
           "undo": 0, "back": 0, "lost": None, "cells": np.zeros((3, CELLS, 2)), "one": [], "bk": [],
           "opening": 0}
    if n < 3 or kind not in GROUPS:
        return out
    keys = looks.keys_of(g, range(n))
    if from_start and n > 20:
        out["key20"] = keys[20]
    seen, returns = {keys[0]}, np.zeros(n, bool)
    for t in range(n - 1):
        returns[t] = keys[t + 1] in seen
        seen.add(keys[t + 1])
    returns[n - 1] = end in DRAWN
    undo = looks.undo_of(g)
    back = undo & returns
    one = undo & ~returns
    v, sente = looks.values_of(g)
    p = g.plies[:n]
    out.update(undo=int(undo.sum()), back=int(back.sum()), opening=int(((p["flags"] & records.PLY_OPENING) != 0).sum()))
    # 2. the side that loses against the side that wins, before either value passes LEVEL
    if end in ("royals", "bare-royals") and winner in (0, 1):
        over = np.nonzero(np.abs(v) > LEVEL)[0]
        t0 = int(over[0]) if len(over) else n
        if t0 >= 20:
            wins = (sente[:t0] == (winner == 0))
            out["lost"] = [int(wins.sum()), int(one[:t0][wins].sum()), int(back[:t0][wins].sum()),
                           int((~wins).sum()), int(one[:t0][~wins].sum()), int(back[:t0][~wins].sum()), t0]
    # 3. the value LATER plies on, by cell
    later = np.full(n, np.nan)
    if n > LATER:
        later[:n - LATER] = v[LATER:]
    tail = np.arange(max(0, n - LATER), n)
    if end == "truncated":
        for t in tail:
            last = t + 2 * ((n - 1 - t) // 2)
            if last > t:
                later[t] = v[last]
    else:
        for t in tail:
            later[t] = 0.0 if winner not in (0, 1) else (1.0 if (winner == 0) == bool(sente[t]) else -1.0)
    quiet = (p["ncap"] == 0) & (p["promote"] == 0) & (p["kind"] == records.KIND_SEARCHED) & ~np.isnan(later)
    quiet[:2] = False
    quiet &= (p["flags"] & records.PLY_OPENING) == 0
    ply = int(h["start_ply"]) + np.arange(n)
    cell = (GROUPS[kind] * PARTS + np.minimum(ply // 100, PARTS - 1)) * (len(BANDS) + 1) + np.searchsorted(BANDS, v)
    change = later - v
    for k, which in enumerate((quiet & ~undo, quiet & one, quiet & back)):
        np.add.at(out["cells"][k, :, 0], cell[which], 1)
        np.add.at(out["cells"][k, :, 1], cell[which], change[which])
    out["one"] = np.stack([cell[quiet & one], change[quiet & one]], 1) if (quiet & one).any() else []
    out["bk"] = np.stack([cell[quiet & back], change[quiet & back]], 1) if (quiet & back).any() else []
    return out


def _file(path):
    return [one_game(g) for g in records.read_games(path)]


def path_of(run, i):
    return os.path.join(run, "probe", "undo", "%04d.npz" % i)


def read_iteration(run, series, i, processes):
    files = sorted(glob.glob(os.path.join(run, series, "%04d" % i, "games", "g-*.tkg")))
    if not files:
        return False
    with multiprocessing.Pool(min(processes, len(files))) as pool:
        games = [g for part in pool.map(_file, files) for g in part]
    ep = np.array([(g["kind"], g["plies"], g["undo"], g["back"], g["end"] in DRAWN and g["end"] == "repetition", g["from_start"], g["opening"])
                   for g in games], np.int64).reshape(-1, 7)
    keys = [g["key20"] for g in games if g["key20"] is not None]
    lost = np.array([g["lost"] + [g["kind"]] for g in games if g["lost"]], np.int64).reshape(-1, 8)
    cells = sum(g["cells"] for g in games)
    per = {}
    for name in ("one", "bk"):
        rows, owner = [], []
        for e, g in enumerate(games):
            if len(g[name]):
                rows.append(g[name])
                owner.append(np.full(len(g[name]), e))
        per[name] = np.concatenate(rows) if rows else np.zeros((0, 2))
        per[name + "_episode"] = np.concatenate(owner) if owner else np.zeros(0, np.int64)
    os.makedirs(os.path.dirname(path_of(run, i)), exist_ok=True)
    np.savez_compressed(path_of(run, i), episodes=ep, lost=lost, cells=cells, different20=len(set(keys)), reached20=len(keys), **per)
    return True


def line_of_iteration(run, i):
    d = np.load(path_of(run, i))
    ep = d["episodes"]
    plies = ep[:, 1]
    u, su = looks.share(ep[:, 2], plies)
    r = {"iteration": i, "episodes": len(ep), "plies": int(plies.sum()), "undo": int(ep[:, 2].sum()), "back": int(ep[:, 3].sum()),
         "undo_share": [u, su], "one_share": looks.share(ep[:, 2] - ep[:, 3], plies), "back_share": looks.share(ep[:, 3], plies),
         "different20": int(d["different20"]), "reached20": int(d["reached20"]), "opening_plies": int(ep[:, 6].sum())}
    start = ep[ep[:, 5] == 1]
    r["start"] = {"episodes": len(start), "undo": int(start[:, 2].sum()), "back": int(start[:, 3].sum()), "plies": int(start[:, 1].sum()),
                  "with_opening_plies": int((start[:, 6] > 0).sum()), "opening_plies_each": sorted(set(start[:, 6].tolist()))}
    for name, kind in (("O", 1), ("full", 4)):
        k = start[start[:, 0] == kind]
        r[name] = {"episodes": len(k), "repetition": int(k[:, 4].sum())}
    return r


def pooled(run, iterations):
    ds = [np.load(path_of(run, i)) for i in iterations]
    out = {"iterations": [iterations[0], iterations[-1]]}
    # 2.
    lost = np.concatenate([d["lost"] for d in ds])
    out["sides"] = {}
    for name, rows in (("all", lost), ("initial position", lost[np.isin(lost[:, 7], (1, 4))]), ("M", lost[lost[:, 7] == 2])):
        if not len(rows):
            continue
        w, l = rows[:, 1] / np.maximum(rows[:, 0], 1), rows[:, 4] / np.maximum(rows[:, 3], 1)
        diff = l - w
        wb, lb = rows[:, 2] / np.maximum(rows[:, 0], 1), rows[:, 5] / np.maximum(rows[:, 3], 1)
        out["sides"][name] = {
            "episodes": len(rows), "plies_before": float(np.median(rows[:, 6])),
            "winner_one": looks.share(rows[:, 1], rows[:, 0]), "loser_one": looks.share(rows[:, 4], rows[:, 3]),
            "winner_back": looks.share(rows[:, 2], rows[:, 0]), "loser_back": looks.share(rows[:, 5], rows[:, 3]),
            "loser_less_winner_one": [float(diff.mean()), float(diff.std(ddof=1) / np.sqrt(len(diff)))],
            "loser_less_winner_back": [float((lb - wb).mean()), float((lb - wb).std(ddof=1) / np.sqrt(len(rows)))],
            "loser_more": int((diff > 0).sum()), "winner_more": int((diff < 0).sum())}
    # 3.
    cells = sum(d["cells"] for d in ds)
    other = np.where(cells[0, :, 0] >= 30, cells[0, :, 1] / np.maximum(cells[0, :, 0], 1), np.nan)
    out["later"] = {}
    width = len(BANDS) + 1
    for name in ("one", "bk"):
        rows, owner, base = [], [], 0
        for d in ds:
            rows.append(d[name])
            owner.append(d[name + "_episode"] + base)
            base += len(d["episodes"])
        rows, owner = np.concatenate(rows), np.concatenate(owner)
        cell = rows[:, 0].astype(int)
        ok = ~np.isnan(other[cell])
        rows, owner, cell = rows[ok], owner[ok], cell[ok]
        less = rows[:, 1] - other[cell]

        def by_episode(mask):
            if not mask.any():
                return None
            e, inv = np.unique(owner[mask], return_inverse=True)
            x, m = np.zeros(len(e)), np.zeros(len(e))
            np.add.at(x, inv, less[mask])
            np.add.at(m, inv, 1)
            r, s = looks.share(x, m)
            return {"plies": int(mask.sum()), "episodes": len(e), "change": float(rows[mask, 1].mean()),
                    "others": float(other[cell[mask]].mean()), "less": [r, s]}
        res = {"left_out": int((~ok).sum()), "all": by_episode(np.ones(len(rows), bool)), "by_value": [], "by_part": [], "by_start": []}
        for b in range(width):
            lo = -1.0 if b == 0 else float(BANDS[b - 1])
            hi = 1.0 if b == width - 1 else float(BANDS[b])
            res["by_value"].append({"from": lo, "to": hi, **(by_episode(cell % width == b) or {"plies": 0})})
        for q in range(PARTS):
            res["by_part"].append({"plies_from": 100 * q, **(by_episode((cell // width) % PARTS == q) or {"plies": 0})})
        for s, gname in enumerate(GROUP_NAMES):
            res["by_start"].append({"start": gname, **(by_episode(cell // (width * PARTS) == s) or {"plies": 0})})
        out["later"][name] = res
    return out


def show(run, groups):
    done = sorted(int(os.path.basename(f)[:4]) for f in glob.glob(os.path.join(run, "probe", "undo", "[0-9]*.npz")))
    result = {"iterations": [line_of_iteration(run, i) for i in done], "pooled": []}
    print("iteration: plies that undo (one side's alone, back into a position seen); from the initial position: ply 20, by repetition O, full")
    for r in result["iterations"]:
        s = r["start"]
        print("  %3d: %.2f %% ± %.2f (%.2f %%, %.2f %%; %d of %d back, %.0f %%) | %d different of %d; O %d of %d (%.1f %%), full %d of %d (%.1f %%); undo %d, back %d (%.0f %%); opening plies in %d of %d %s" % (
            r["iteration"], 100 * r["undo_share"][0], 100 * r["undo_share"][1], 100 * r["one_share"][0], 100 * r["back_share"][0],
            r["back"], r["undo"], 100 * r["back"] / max(r["undo"], 1), r["different20"], r["reached20"],
            r["O"]["repetition"], r["O"]["episodes"], 100 * r["O"]["repetition"] / max(r["O"]["episodes"], 1),
            r["full"]["repetition"], r["full"]["episodes"], 100 * r["full"]["repetition"] / max(r["full"]["episodes"], 1),
            s["undo"], s["back"], 100 * s["back"] / max(s["undo"], 1), s["with_opening_plies"], s["episodes"], s["opening_plies_each"]))
    for grp in groups:
        a, b = (int(x) for x in grp.split("-"))
        its = [i for i in done if a <= i <= b]
        if not its:
            continue
        p = pooled(run, its)
        p["read"] = its
        result["pooled"].append(p)
        print("== iterations %s" % ", ".join(str(i) for i in its))
        for name, s in p["sides"].items():
            print("   sides, %s: %d episodes (median %d plies before a value passes %.1f): one side's alone: loser %.2f %% ± %.2f, winner %.2f %% ± %.2f, "
                  "per episode loser less winner %+.3f ± %.3f points (loser more in %d, winner more in %d); back: loser %.2f %%, winner %.2f %%, %+.3f ± %.3f" % (
                      name, s["episodes"], s["plies_before"], LEVEL, 100 * s["loser_one"][0], 100 * s["loser_one"][1], 100 * s["winner_one"][0],
                      100 * s["winner_one"][1], 100 * s["loser_less_winner_one"][0], 100 * s["loser_less_winner_one"][1], s["loser_more"], s["winner_more"],
                      100 * s["loser_back"][0], 100 * s["winner_back"][0], 100 * s["loser_less_winner_back"][0], 100 * s["loser_less_winner_back"][1]))
        for name, label in (("one", "one side's alone"), ("bk", "back into a position seen")):
            L = p["later"][name]
            x = L["all"]
            if not x:
                continue
            print("   %d plies later, %s: %d plies in %d episodes: change %+.4f, other quiet moves of the same cells %+.4f, less %+.4f ± %.4f (left out %d)" % (
                LATER, label, x["plies"], x["episodes"], x["change"], x["others"], x["less"][0], x["less"][1], L["left_out"]))
            for key, fmt in (("by_value", lambda r: "%+.1f to %+.1f" % (r["from"], r["to"])), ("by_part", lambda r: "plies from %d" % r["plies_from"]),
                             ("by_start", lambda r: r["start"])):
                print("      " + "; ".join("%s: %d, %+.3f ± %.3f" % (fmt(r), r["plies"], r["less"][0], r["less"][1]) for r in L[key] if r["plies"] >= 30))
    with open(os.path.join(run, "probe", "undo", "result.json"), "w") as f:
        json.dump(result, f, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["read", "show"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--series", default="iter2")
    ap.add_argument("--iterations", type=int, nargs="*", default=[])
    ap.add_argument("--groups", nargs="*", default=[])
    ap.add_argument("--processes", type=int, default=8)
    a = ap.parse_args()
    if a.what == "read":
        for i in a.iterations:
            if os.path.exists(path_of(a.run, i)):
                continue
            print(i, "read" if read_iteration(a.run, a.series, i, a.processes) else "no records", flush=True)
    else:
        show(a.run, a.groups)


if __name__ == "__main__":
    main()
