#!/usr/bin/env python3
"""Check part of perft 4 of the initial position against the Lean executable.

Perft 4 is the sum, over the 282 first moves, of perft 3 of the position after
the move. For a sample of first moves this script lets the Lean executable
count perft 3 of that position (`taikyoku perft FILE 3`), and compares

  * Lean's whole output (perft 1 to 3 and the count below every move of the
    position at depth 3) with the engine's output for the same command, and
  * Lean's perft 3 with the number the engine printed for that first move in
    its own perft 4 run (`taikyoku-engine perft START 4`, line `divide 4 MOVE N`).

Usage (from the project root, after building both programs):
    python3 engine/scripts/check_perft4.py [--threads N] [--all [--golden FILE] | MOVE ...]
Without moves it checks the sample below; --all checks all 282 first moves, which is the
whole of perft 4 (Lean needs about 40 minutes on 64 threads). Exit status 0 if everything agrees.

With --all --golden golden/perft.txt, and only if all 282 counts agree, the script writes the
depth-4 block of that file: a comment, `perft 4 N` and the 282 lines `divide 4 MOVE N`.
A block that is already there is replaced; the rest of the file is kept.
"""
import argparse
import concurrent.futures
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Ordinary moves, range captures (with and without promotion), and a range capture after
# which a Lion can move. No Lion or other multi-landing move is possible on the first ply.
DEFAULT_MOVES = [
    ("10z10y", "Pawn"),
    ("11y11x", "Go-between"),
    ("15y15x", "Dog"),
    ("19aa19x", "Lion dog"),
    ("19bb16y", "Great master"),
    ("12aa12y", "Horned falcon"),
    ("19gg19b", "Great general, range capture of 17 pieces"),
    ("19gg19g", "Great general, range capture of 12; Gote's Lion on 18h can then move"),
    ("32hh9k", "Bishop general, range capture of 9"),
    ("32hh9k+", "the same move with promotion"),
    ("31hh31d+", "Rook general, range capture of 18, with promotion"),
    ("16gg1r", "Fierce dragon, range capture of 7"),
    ("18gg27x", "Vice general, range capture of 8"),
]


GOLDEN_MARK = "# Depth 4."


def write_golden(path, start_sfen, perft4, divide):
    """Replaces or appends the depth-4 block of golden/perft.txt."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    while lines and not lines[-1]:
        lines.pop()
    for i, line in enumerate(lines):
        if line.startswith(GOLDEN_MARK):
            lines = lines[:i]
            break
    assert "sfen " + start_sfen in lines, "the file is not about the initial position"
    assert not any(l.startswith(("perft 4 ", "divide 4 ")) for l in lines)
    # the same moves in the same order as the lines of depth 3
    order = [l.split()[2] for l in lines if l.startswith("divide 3 ")]
    assert order == sorted(divide) and sum(divide.values()) == perft4
    lines += [
        GOLDEN_MARK + " Counted by the C++ engine (`taikyoku-engine perft`) and by the Lean executable",
        "# (`taikyoku perft`, depth 3, of the position after each of the 282 first moves). All 282 counts",
        "# agree. Not recounted in Python. Written by engine/scripts/check_perft4.py --all --golden.",
        "perft 4 %d" % perft4,
    ] + ["divide 4 %s %d" % (m, divide[m]) for m in order]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("moves", nargs="*")
    ap.add_argument("--all", action="store_true", help="check all 282 first moves")
    ap.add_argument("--golden", metavar="FILE", help="with --all: write the depth-4 block of golden/perft.txt")
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--lean", default=os.path.join(ROOT, ".lake", "build", "bin", "taikyoku"))
    ap.add_argument("--engine", default=os.path.join(ROOT, "engine", "build", "taikyoku-engine"))
    args = ap.parse_args()
    if args.golden and not args.all:
        ap.error("--golden needs --all")
    notes = dict(DEFAULT_MOVES)
    moves = args.moves or [m for m, _ in DEFAULT_MOVES]

    with tempfile.TemporaryDirectory() as tmp:
        start = os.path.join(tmp, "start.sfen")
        with open(os.path.join(ROOT, "taikyoku_startpos.sfen")) as f:
            start_sfen = f.read().split("\n")[0].strip()
        with open(start, "w") as f:
            f.write(start_sfen + "\n")

        # The position after every first move, from the engine's move list.
        child = {}
        out = subprocess.run([args.engine, "golden", start], capture_output=True, text=True, check=True).stdout
        for line in out.split("\n"):
            p = line.split(" ")
            if len(p) == 8 and p[0][0].isdigit():
                child[p[0]] = " ".join(p[4:8])
        assert len(child) == 282, len(child)
        if args.all:
            moves = list(child)

        # The engine's perft 4 with the count below every first move.
        t0 = time.time()
        out = subprocess.run([args.engine, "perft", start, "4", str(args.threads)], capture_output=True, text=True,
                             check=True).stdout
        engine_seconds = time.time() - t0
        divide, perft4 = {}, None
        for line in out.split("\n"):
            p = line.split()
            if p[:2] == ["perft", "4"]:
                perft4 = int(p[2])
            elif p[:2] == ["divide", "4"]:
                divide[p[2]] = int(p[3])
        assert sum(divide.values()) == perft4 and len(divide) == 282

        def check(move):
            path = os.path.join(tmp, "child-%d.sfen" % moves.index(move))
            with open(path, "w") as f:
                f.write(child[move] + "\n")
            t = time.time()
            lean = subprocess.run([args.lean, "perft", path, "3"], capture_output=True, text=True, check=True).stdout
            lean_seconds = time.time() - t
            t = time.time()
            eng = subprocess.run([args.engine, "perft", path, "3"], capture_output=True, text=True, check=True).stdout
            eng_seconds = time.time() - t
            lean3 = [int(l.split()[2]) for l in lean.split("\n") if l.startswith("perft 3 ")][0]
            return move, lean3, lean == eng, lean3 == divide[move], lean_seconds, eng_seconds, lean.count("\ndivide 3 ")

        bad = 0
        total = 0
        lean_start = time.time()
        lean_total = 0.0
        print("| first move | piece | perft 3 after it (Lean) | moves after it | Lean = engine, whole output | "
              "= engine's `divide 4` | Lean (s) | engine (s) |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- |")
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.threads, len(moves))) as pool:
            for move, n, same, same4, ls, es, nmoves in pool.map(check, moves):
                print("| `%s` | %s | %s | %d | %s | %s | %.0f | %.2f |" % (
                    move, notes.get(move, ""), "{:,}".format(n), nmoves, "yes" if same else "NO",
                    "yes" if same4 else "NO", ls, es))
                bad += (not same) + (not same4)
                total += n
                lean_total += ls
        print()
        print("Engine: perft 4 = %s in %.1f s on %d threads. Checked with Lean: %d of 282 first moves, %s of the "
              "nodes (%.2f %%). Lean time: %.0f s in all (one process per move, run in parallel), %.0f s from "
              "the first start to the last end. Disagreements: %d."
              % ("{:,}".format(perft4), engine_seconds, args.threads, len(moves), "{:,}".format(total),
                 100.0 * total / perft4, lean_total, time.time() - lean_start, bad))
        if args.golden and not bad:
            write_golden(args.golden, start_sfen, perft4, divide)
            print("Wrote the depth-4 block of %s." % args.golden)
        return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
