#!/usr/bin/env python3
"""Numbers quoted in REPORT.md for findings G6 and G7 (Python only, not Lean).

G6: spec 7.5 makes two moves the same move when they lead to the same
position, whichever piece moves. This script counts what would change if the
same moving piece were required as well:

  * over the positions of golden/positions-*.txt.gz: positions with a pass,
    positions with a move shared by two or more pieces, and the number of
    additional moves;
  * perft of the initial position at depths 1 to 3 under both readings.

G7: it also counts the royals captured in the first two plies from the initial
position (none, so perft up to depth 3 does not depend on how a finished game
is counted).

Usage (from the project root, after scripts/make_golden.py):
    python3 scripts/g6_stats.py [--jobs N]
"""
import argparse
import concurrent.futures
import glob
import gzip
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crosscheck as cc

with open(os.path.join(cc.ROOT, "taikyoku_startpos.sfen"), encoding="utf-8") as f:
    START = f.read().strip()


def classes(board, turn):
    """One entry per resulting position: (a move, the set of squares of the pieces that can make it)."""
    cl = {}
    for m in cc.valid_moves(board, turn):
        cl.setdefault(cc.difference(board, m), [m, set()])[1].add(m[0])
    return cl


def position_stats(sfen):
    board, turn = cc.load_sfen(sfen)
    cl = classes(board, turn)
    return (len(cl),                                            # moves (spec 7.5)
            sum(len(srcs) - 1 for _, srcs in cl.values()),      # additional moves if counted per piece
            any(len(srcs) > 1 for _, srcs in cl.values()),      # a move shared by two or more pieces
            frozenset() in cl)                                  # a pass


def below_first_move(i):
    """Counts below the i-th first move: perft 2 and 3 under both readings, and royal captures."""
    board, turn = cc.parse_sfen(START)
    first = sorted(classes(board, turn).values(), key=lambda e: cc.move_string(e[0]))
    m1, srcs1 = first[i]
    k1 = len(srcs1)
    b1, t1 = cc.apply(board, m1), cc.other(turn)
    royals = sum(1 for sq in m1[2] if board[sq].royal)
    a2 = p2 = a3 = p3 = 0
    for m2, srcs2 in classes(b1, t1).values():
        k2 = len(srcs2)
        royals += sum(1 for sq in m2[2] if b1[sq].royal)
        cl3 = classes(cc.apply(b1, m2), turn)
        a2 += 1
        p2 += k2
        a3 += len(cl3)
        p3 += k2 * sum(len(srcs) for _, srcs in cl3.values())
    return k1, a2, k1 * p2, a3, k1 * p3, royals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = ap.parse_args()
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.jobs) as pool:
        sfens = []
        for path in sorted(glob.glob(os.path.join(cc.ROOT, "golden", "positions-*.txt.gz"))):
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                sfens += [ln[5:].strip() for ln in fh if ln.startswith("sfen ")]
        res = list(pool.map(position_stats, sfens, chunksize=4))
        print("golden positions: %d; moves: %d; with a pass: %d; with a move shared by several pieces: %d; "
              "additional moves if counted per piece: %d"
              % (len(res), sum(r[0] for r in res), sum(r[3] for r in res), sum(r[2] for r in res),
                 sum(r[1] for r in res)))
        board, turn = cc.parse_sfen(START)
        n = len(classes(board, turn))
        res = list(pool.map(below_first_move, range(n), chunksize=1))
        print("perft 1: %d as in spec 7.5, %d per piece" % (n, sum(r[0] for r in res)))
        print("perft 2: %d as in spec 7.5, %d per piece" % (sum(r[1] for r in res), sum(r[2] for r in res)))
        print("perft 3: %d as in spec 7.5, %d per piece" % (sum(r[3] for r in res), sum(r[4] for r in res)))
        print("royals captured in the first two plies: %d" % sum(r[5] for r in res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
