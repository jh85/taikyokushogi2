#!/usr/bin/env python3
"""The request frame of tkaz.wire: packed and unpacked again, it is the encoder's output. Runs on the CPU.

    .venv/bin/python az/python/tests/test_wire.py
"""
import gzip
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tkaz import lib, wire  # noqa: E402

failures = 0


def check(cond, what):
    global failures
    if not cond:
        failures += 1
        print("FAILED:", what)


def main():
    enc = lib.Encoder(threads=2)
    sfens = []
    with gzip.open(os.path.join(lib.ROOT, "golden", "positions-games-01.txt.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("sfen "):
                sfens.append(line[5:].strip())
    recs = np.concatenate([enc.sample_from_sfen(s) for s in sfens[::max(1, len(sfens) // 12)][:12]])
    moves = 0
    for a, b in ((0, 1), (1, 5), (0, 12)):        # one position, a few, all
        e = enc.encode(recs[a:b])
        frame = wire.pack_request(e, network_id=7)
        header = wire.HEADER.unpack(frame[:wire.HEADER.size])
        body = frame[wire.HEADER.size:]
        n, m, caps = b - a, len(e["from"]), len(e["cap_sq"])
        moves += m
        check(header == (wire.REQUEST, wire.VERSION, 7, n, m, caps), "header of %d positions" % n)
        check(len(body) == wire.request_size(n, m, caps), "size of %d positions" % n)
        r = wire.unpack_request(header, body)
        for name in ("board", "planes", "global", "cap_move", "cap_sq"):
            check(r[name].shape == e[name].shape and np.array_equal(r[name], e[name]), "%s of %d positions" % (name, n))
        for name, dtype in wire.PER_MOVE:
            check(np.array_equal(r[name], e[name]), "%s of %d positions" % (name, n))
            check(np.array_equal(e[name].astype(dtype), e[name]), "%s fits its type on the wire" % name)
        check(np.array_equal(np.cumsum(r["counts"]), e["move_begin"][1:]) and e["move_begin"][0] == 0, "move counts of %d positions" % n)
        check(wire.reply_size(n, m) == n * 3 * 2 + m * 2, "reply size")
    print("%d positions, %d moves, %d failures" % (len(recs), moves, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
