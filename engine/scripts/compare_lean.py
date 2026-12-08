#!/usr/bin/env python3
"""Compare the C++ engine with the Lean executable, byte for byte.

Both programs print the same text for `golden FILE`, `strings FILE` and `game FILE`
(format: golden/README.md). This script splits an input file into chunks, runs
both programs on every chunk in parallel and compares their output.

  golden   the input is a list of SFENs; compared per position: the legal moves in
           canonical form, captured squares, promotion flag, game-end flag, the SFEN
           after every move, and which side is in check
  strings  the input is a list of SFENs; compared: every other valid move string
           and the canonical string it stands for
  game     the input is a list of games (an SFEN line, one move per line, blank
           line between games); compared per ply: the canonical string, whether the
           move gave check, the state of the game; and the final position

Usage (from the project root, after building both programs):
    python3 engine/scripts/compare_lean.py golden POSITIONS.sfen [--jobs N] [--chunk N]
Exit status 0 if there is no difference.
"""
import argparse
import concurrent.futures
import filecmp
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run_chunk(job):
    command, lean, engine, tmp, index, text = job
    src = os.path.join(tmp, "in-%05d.txt" % index)
    with open(src, "w", encoding="utf-8") as f:
        f.write(text)
    outs = []
    for name, exe in (("lean", lean), ("engine", engine)):
        out = os.path.join(tmp, "%s-%05d.txt" % (name, index))
        with open(out, "wb") as f:
            subprocess.run([exe, command, src], stdout=f, check=True)
        outs.append(out)
    same = filecmp.cmp(outs[0], outs[1], shallow=False)
    stats = {"blocks": 0, "moves": 0, "aliases": 0, "plies": 0, "lines": 0}
    first_diff = None
    with open(outs[1], encoding="utf-8") as fe:
        if same:
            for line in fe:
                stats["lines"] += 1
                if line.startswith(("sfen ", "start ")):
                    stats["blocks"] += 1
                elif line.startswith("moves "):
                    stats["moves"] += int(line.split()[1])
                elif line.startswith("aliases "):
                    stats["aliases"] += int(line.split()[1])
                elif line.startswith("ply "):
                    stats["plies"] += 1
        else:
            with open(outs[0], encoding="utf-8") as fl:
                block = ""
                for n, (a, b) in enumerate(zip(fl, fe), start=1):
                    if a.startswith(("sfen ", "start ")):
                        block = a.strip()
                    if a != b:
                        first_diff = "chunk %d, line %d\n  in  : %s\n  lean: %s\n  c++ : %s" % (
                            index, n, block[:200], a.strip()[:200], b.strip()[:200])
                        break
                else:
                    first_diff = "chunk %d: one output is longer than the other" % index
    for p in outs + [src]:
        os.unlink(p)
    return same, stats, first_diff


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["golden", "strings", "game"])
    ap.add_argument("input")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    ap.add_argument("--chunk", type=int, default=10, help="positions (or games) per chunk")
    ap.add_argument("--lean", default=os.path.join(ROOT, ".lake", "build", "bin", "taikyoku"))
    ap.add_argument("--engine", default=os.path.join(ROOT, "engine", "build", "taikyoku-engine"))
    args = ap.parse_args()

    with open(args.input, encoding="utf-8") as f:
        text = f.read()
    if args.command == "game":
        units = [u.strip("\n") + "\n\n" for u in text.split("\n\n") if u.strip()]
    else:
        units = [ln + "\n" for ln in text.split("\n") if ln.strip()]
    chunks = ["".join(units[i:i + args.chunk]) for i in range(0, len(units), args.chunk)]
    total = {"blocks": 0, "moves": 0, "aliases": 0, "plies": 0, "lines": 0}
    bad = 0
    with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        jobs = [(args.command, args.lean, args.engine, tmp, i, c) for i, c in enumerate(chunks)]
        for same, stats, diff in pool.map(run_chunk, jobs):
            if same:
                for k in total:
                    total[k] += stats[k]
            else:
                bad += 1
                if bad <= 10:
                    print("DIFFERENCE in " + diff)
    unit = "games" if args.command == "game" else "positions"
    print("%s: %d %s in %d chunks; identical output for %d %s, %d moves, %d other valid strings, %d plies, "
          "%d lines; chunks that differ: %d"
          % (args.command, len(units), unit, len(chunks), total["blocks"], unit, total["moves"], total["aliases"],
             total["plies"], total["lines"], bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
