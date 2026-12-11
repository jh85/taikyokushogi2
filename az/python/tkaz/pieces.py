"""Records and the archive by the number of pieces on the board (docs/az_training_v0.3.md, 6.1).

A royal's lead on a thin board is mostly not converted, and the episodes there are cut. An iteration
reports where its rows and its endgame episodes are by the number of pieces of both sides together,
what share of each class is in episodes that were cut, and the same classes for the endgame starts of
the archive with the depth of their chains: whether the archive drifts towards boards on which
nothing ends.
"""
import multiprocessing

import numpy as np

from . import archive as A
from . import episodes as E
from . import records, rows

EDGES = [0, 30, 60, 100, 150, 250, 400]
NAMES = ["fewer than 30", "30 to 59", "60 to 99", "100 to 149", "150 to 249", "250 to 399", "400 or more"]
WON, NO_WINNER, CUT = 0, 1, 2          # how an episode ended: a side won, a result of the game without a winner, cut
KINDS = 8


def class_of(pieces):
    return np.searchsorted(EDGES, pieces, side="right") - 1


def _part(path):
    """One record file. rows[kind of start, endgame or not, class, how the episode ended]: plies, by the
    pieces on the board before the move; a ply is of the endgame if the episode started in one or a
    royal has fallen in it. episodes[kind, class at the start, how it ended] and the plies of those."""
    enc = rows.encoder()
    n = len(EDGES)
    row = np.zeros((KINDS, 2, n, 3), np.int64)
    eps = np.zeros((KINDS, n, 3), np.int64)
    plies = np.zeros((KINDS, n, 3), np.int64)
    for game in records.read_games(path):
        h, moves = game.header, game.moves
        if moves == 0:
            continue
        s = enc.scan(game.raw, moves, False, 0)
        kind = int(h["start_kind"]) % KINDS
        how = CUT if not E.has_real_result(int(h["end"])) else (WON if int(h["winner"]) >= 0 else NO_WINNER)
        cls = class_of(s["pieces"].sum(1))
        took = np.nonzero(s["royals_taken"] > 0)[0]
        endgame = np.ones(moves, bool) if kind == A.START_E else (np.arange(moves) > took[0] if len(took) else np.zeros(moves, bool))
        np.add.at(row[kind, :, :, how], (endgame.astype(int), cls), 1)
        eps[kind, cls[0], how] += 1
        plies[kind, cls[0], how] += moves
    return row, eps, plies


def of_records(files, processes=32):
    """The counts of record files: {"rows", "episodes", "plies"} as in _part, summed."""
    n = len(EDGES)
    if not files:
        return {"rows": np.zeros((KINDS, 2, n, 3), np.int64), "episodes": np.zeros((KINDS, n, 3), np.int64), "plies": np.zeros((KINDS, n, 3), np.int64)}
    with multiprocessing.get_context("fork").Pool(min(processes, len(files))) as pool:
        parts = pool.map(_part, files, chunksize=1)
    return {"rows": sum(p[0] for p in parts), "episodes": sum(p[1] for p in parts), "plies": sum(p[2] for p in parts)}


def _classes(counts, total):
    """A list by class from counts[class, how it ended]: the number, its share of `total`, the share cut,
    the share with a result of the game that has no winner."""
    out = []
    for c in range(len(EDGES)):
        n = int(counts[c].sum())
        out.append({"class": NAMES[c], "n": n, "share": n / total if total else None,
                    "cut": float(counts[c, CUT] / n) if n else None, "no_winner": float(counts[c, NO_WINNER] / n) if n else None,
                    "won": float(counts[c, WON] / n) if n else None})
    return out


def summary_of_records(counts):
    """What a report keeps of of_records(): all rows, the rows of the endgame, and the E episodes by the
    pieces at their start (with their mean length)."""
    r, e, p = counts["rows"], counts["episodes"], counts["plies"]
    all_rows, end_rows = r.sum((0, 1)), r[:, 1].sum(0)
    ee = _classes(e[A.START_E], int(e[A.START_E].sum()))
    for c, x in enumerate(ee):
        x["mean_plies"] = float(p[A.START_E, c].sum() / x["n"]) if x["n"] else None
    return {"rows": _classes(all_rows, int(all_rows.sum())), "endgame_rows": _classes(end_rows, int(end_rows.sum())), "e_episodes": ee}


def _entries(e, p=None, max_depth_e=4):
    """A list by class of the E entries `e` of an archive: number, share, the share of the draws if their
    probabilities `p` are given, the depth of the chains, the share that comes from games of the baseline."""
    cls = class_of(e["pieces"])
    out = []
    for c in range(len(EDGES)):
        x = e[cls == c]
        out.append({"class": NAMES[c], "n": int(len(x)), "share": len(x) / len(e) if len(e) else None,
                    "share_of_draws": float(p[cls == c].sum()) if p is not None and len(e) else None,
                    "e_depth_mean": float(x["e_depth"].mean()) if len(x) else None,
                    "at_the_depth_limit": float((x["e_depth"] >= max_depth_e).mean()) if len(x) else None,
                    "depth_mean": float(x["depth"].mean()) if len(x) else None,
                    "from_baseline_games": float((x["iteration"] == 0).mean()) if len(x) else None,
                    "since_royal_median": float(np.median(x["since_royal"])) if len(x) else None})
    return out


def draw_probability(entries, class_shares=A.CLASS_SHARES):
    """The probability that a draw of an E start takes each of the E entries (Archive.draw): a class of the
    plies since the royal fell by its share, a chain of the class, one of the chain's entries."""
    cls = A.class_of(entries["since_royal"])
    _, inverse, counts = np.unique(entries["chain"], return_inverse=True, return_counts=True)
    w = 1.0 / counts[inverse]
    share = np.array([class_shares[c] if (cls == c).any() else 0.0 for c in range(len(A.CLASS_EDGES))])
    share = share / share.sum() if share.sum() else share
    p = np.zeros(len(entries))
    for c in range(len(A.CLASS_EDGES)):
        sel = cls == c
        if sel.any():
            p[sel] = share[c] * w[sel] / w[sel].sum()
    return p


def summary_of_archive(entries, iteration, window=16, class_shares=A.CLASS_SHARES, max_depth_e=4):
    """The E entries by class: those the iteration drew its starts from (made before it, inside the
    window), and those it added."""
    e = entries[entries["phase"] == A.E]
    before = e[(e["iteration"] < iteration) & (e["iteration"] >= iteration - window)]
    added = e[e["iteration"] == iteration]
    return {"drawn_from": _entries(before, draw_probability(before, class_shares), max_depth_e), "added": _entries(added, None, max_depth_e)}


def report(files, entries, iteration, window=16, class_shares=A.CLASS_SHARES, max_depth_e=4, processes=32):
    """The part of an iteration's report: from its record files and the archive's entries."""
    out = summary_of_records(of_records(files, processes))
    out["archive_e"] = summary_of_archive(entries, iteration, window, class_shares, max_depth_e)
    out["edges"] = EDGES
    return out


def lines(rep):
    """The report in a few lines of text, for the log."""
    f = lambda x: "-" if x is None else "%.0f %%" % (100 * x)
    out = []
    for key, name in (("endgame_rows", "rows of the endgame, by pieces"), ("e_episodes", "E episodes, by the pieces at their start")):
        out.append("%s (share, of them cut): " % name + "; ".join(
            "%s: %s, %s" % (x["class"], f(x["share"]), f(x["cut"])) for x in rep[key] if x["n"]))
    a = rep["archive_e"]
    out.append("E starts of the archive, by pieces (share of the draws, mean depth of the chain): " + "; ".join(
        "%s: %s, %.2f" % (x["class"], f(x["share_of_draws"]), x["e_depth_mean"]) for x in a["drawn_from"] if x["n"]))
    out.append("E entries this iteration added, by pieces (share, mean depth): " + "; ".join(
        "%s: %s, %.2f" % (x["class"], f(x["share"]), x["e_depth_mean"]) for x in a["added"] if x["n"]))
    return out
