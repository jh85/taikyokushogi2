#!/usr/bin/env python3
"""For the sample files of baseline games: the moves the baseline player scores best on every position.

Writes NAME.best.npz next to NAME.bin (begin: offsets, index: sorted-list indices of the moves), which
tkaz.data.Source reads if it is there. 20 seconds for 174,000 positions on 60 threads.

Usage: .venv/bin/python az/scripts/make_best_sets.py [FILE.bin ...]
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "az", "python"))
from tkaz import lib  # noqa: E402


def main():
    files = sys.argv[1:] or [os.path.join(ROOT, "az", "data", "samples", n) for n in ("baseline_train.bin", "baseline_test.bin")]
    enc = lib.Encoder()
    for path in files:
        s = lib.read_samples(path)
        begin, index = enc.baseline_best(np.array(s), threads=os.cpu_count() or 1)
        np.savez(path[:-4] + ".best.npz", begin=begin, index=index)
        size = np.diff(begin)
        played = s["played"].astype(np.int64)
        inside = np.mean([played[i] in index[begin[i]:begin[i + 1]] for i in range(len(s))])
        print("%s: %d positions; best moves per position: mean %.0f, median %d; one best move in %.1f %%, at most 4 in %.1f %%; "
              "legal moves %.0f; the played move is one of them in %.2f %%; a guess among them is the played move in %.1f %%" % (
                  os.path.relpath(path, ROOT), len(s), size.mean(), np.median(size), 100 * (size == 1).mean(), 100 * (size <= 4).mean(),
                  s["legal"].mean(), 100 * inside, 100 * (1 / np.maximum(size, 1)).mean()))


if __name__ == "__main__":
    main()
