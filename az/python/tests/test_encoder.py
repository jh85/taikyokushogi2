#!/usr/bin/env python3
"""The C++ encoder against the slow Python reference.

Run from the repository root after building az/:  .venv/bin/python az/python/tests/test_encoder.py [--quick]
"""
import os
import random
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import torch  # noqa: E402

from tkaz import lib, model, server, reference_encoder as ref  # noqa: E402

cc = ref.cc
failures = 0


def check(cond, what):
    global failures
    if not cond:
        failures += 1
        if failures <= 20:
            print("FAILED:", what)


def random_position(rng, pieces, area):
    """An SFEN with a King each, sometimes a Crown prince, and pieces of any notation in a corner of the board."""
    while True:
        board = {}

        def free():
            while True:
                sq = (rng.randint(1, area), rng.randint(1, area))
                if sq not in board:
                    return sq
        board[free()] = cc.piece_of_token("KI")
        board[free()] = cc.piece_of_token("ki")
        if rng.random() < 0.5:
            board[free()] = cc.piece_of_token("CP")
        if rng.random() < 0.5:
            board[free()] = cc.piece_of_token("cp")
        codes = sorted(cc.BY_SFEN)
        for _ in range(pieces):
            c = rng.choice(codes)
            prom = rng.random() < 0.4 and cc.BY_SFEN[c]["promotes_to"] is not None
            p = cc.Piece(rng.choice("bw"), c, prom)
            sq = free()
            if not cc.must_promote(p, sq):
                board[sq] = p
        turn = rng.choice("bw")
        sfen = cc.to_sfen(board, turn, 1)
        try:
            cc.load_sfen(sfen)
            return sfen
        except ValueError:
            continue


_flat_net = None


def flat_net():
    global _flat_net
    if _flat_net is None:
        _flat_net = model.Net(model.Config.of_size("S", trunk="R", royal_sums="flat"), server.tables_of(lib.Encoder()))
    return _flat_net


def compare(enc, values, sfen, ctx, per_move=True):
    s = enc.sample_from_sfen(sfen)
    last = None
    if ctx.get("last"):
        lfrom, lto, lcaps = ctx["last"]
        eng = lambda sq: (sq[1] - 1) * 36 + (36 - sq[0])
        s["last_known"], s["last_from"], s["last_to"], s["last_ncap"] = 1, eng(lfrom), eng(lto), len(lcaps)
        for i, c in enumerate(lcaps):
            s["last_captured"][0, i] = eng(c)
        last = ctx["last"]
    s["occurrences"], s["since_irreversible"], s["ply"] = ctx["occurrences"], ctx["since"], ctx["ply"]
    a = enc.encode(s)
    b = ref.encode(sfen, values, ctx["occurrences"], ctx["since"], ctx["ply"], last, per_move)
    check(np.array_equal(a["board"][0], b["board"]), "board of " + sfen)
    for i, name in enumerate(lib.PLANES):
        check(np.array_equal(a["planes"][0, i], b["planes"][i]), "plane %s of %s" % (name, sfen))
    check(np.allclose(a["global"][0], b["global"], atol=1e-6), "global features of %s: %s" % (
        sfen, np.nonzero(~np.isclose(a["global"][0], b["global"], atol=1e-6))[0]))
    # the four sums as a network with royal_sums = "flat" reads them (an option, not adopted: az/REPORT_restart.md, section 1)
    board, planes = torch.as_tensor(a["board"].astype(np.int64)), torch.as_tensor(a["planes"])
    check(np.allclose(flat_net().sums(board, planes)[0].numpy(), b["flat_sums"], atol=1e-6), "sums with every royal at its ordinary value, of " + sfen)
    check(np.allclose(flat_net().sums(board, planes, flat=False)[0].numpy(), b["global"][[18, 19, 22, 23]], atol=1e-6), "the network's sums as the encoder has them, of " + sfen)
    names = ["from", "to", "ncap", "royals_captured", "cap_move", "cap_sq"]
    if per_move:
        names += ["flags", "royals_after"]
    else:
        check(np.array_equal(a["flags"] & 0xF7, b["flags"]), "flags of " + sfen)
    for name in names:
        check(np.array_equal(a[name], b[name]), "%s of %s" % (name, sfen))
    return len(b["from"])


def main():
    quick = "--quick" in sys.argv
    t0 = time.time()
    enc = lib.Encoder()
    values = ref.Values()
    # the tables
    check(np.array_equal(enc.descriptor_table(), ref.descriptor_table(values)), "descriptor table")
    check([tuple(int(x) for x in o) for o in enc.leap_offsets()] == ref.leap_offsets(), "leap offsets")
    table, last_royal = enc.value_table()
    for i, tok in enumerate(values.tokens):
        check(abs(table[1 + i] - values.value[tok]) < 1e-3 and abs(table[1 + 404 + i] - values.value[tok]) < 1e-3, "value of " + tok)
    check(abs(last_royal - values.last_royal) < 1e-2, "last royal value")
    print("tables: %d tokens, %d features" % enc.descriptor_table().shape)

    rng = random.Random(20261208)
    positions = moves = 0
    # small positions, with everything
    for i in range(6 if quick else 40):
        sfen = random_position(rng, rng.randint(6, 26), rng.randint(6, 12))
        ctx = {"occurrences": rng.randint(1, 3), "since": rng.randint(0, 300), "ply": rng.randint(0, 5000)}
        if rng.random() < 0.5:
            sq = lambda: (rng.randint(1, 36), rng.randint(1, 36))
            ctx["last"] = (sq(), sq(), [sq() for _ in range(rng.randint(0, 3))])
        moves += compare(enc, values, sfen, ctx)
        positions += 1
    # the initial position and positions of a short game: planes and move list without the per-move tests
    start = open(os.path.join(lib.ROOT, "taikyoku_startpos.sfen"), encoding="utf-8").read().split("\n")[0].strip()
    board, turn = cc.load_sfen(start)
    game = [start]
    for ply in range(0 if quick else 60):
        legal = cc.legal_moves(board, turn)
        captures = [m for m in legal if m[2]]
        m = rng.choice(captures if captures and rng.random() < 0.5 else legal)
        board, turn = cc.apply(board, m), cc.other(turn)
        if ply % 20 == 19:
            game.append(cc.to_sfen(board, turn, ply + 2))
    for sfen in game:
        t1 = time.time()
        moves += compare(enc, values, sfen, {"occurrences": 1, "since": 0, "ply": 0}, per_move=False)
        positions += 1
        print("  full board: %.0f s" % (time.time() - t1))
    print("%d positions, %d moves compared, %d failures, %.0f s" % (positions, moves, failures, time.time() - t0))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
