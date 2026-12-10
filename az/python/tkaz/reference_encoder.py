"""A slow second implementation of the encoder, for the tests only.

It is written from the design (docs/az_design_v0.2.md, sections 3 and 5.1) on top of the
independent Python rules of scripts/crosscheck.py, and shares no code with the C++ encoder.
It reads the piece data from taikyoku_pieces.json and the values from the value table. The
only thing it takes from the engine is the numbering of the notations, which is the order of
the rows of the value table.
"""
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import crosscheck as cc  # noqa: E402

N, NSQ, NNOT = 36, 1296, 404
DIRS = ["F", "B", "L", "R", "FL", "FR", "BL", "BR"]
TURNED = {"F": "B", "B": "F", "L": "R", "R": "L", "FL": "BR", "FR": "BL", "BL": "FR", "BR": "FL"}
LIMITS = [1, 2, 3, 4, 5, 7, cc.UNLIMITED]


class Values:
    def __init__(self, path=None):
        path = path or os.path.join(ROOT, "az", "data", "piece_values.tsv")
        self.tokens, self.value = [], {}
        for line in open(path, encoding="utf-8"):
            if line.startswith("#") or line.startswith("token\t"):
                continue
            f = line.rstrip("\n").split("\t")
            if f[0] == "last_royal":
                self.last_royal = float(f[1])
            else:
                self.tokens.append(f[0])
                self.value[f[0]] = float(f[1])
        self.index = {t: i for i, t in enumerate(self.tokens)}
        assert len(self.tokens) == NNOT

    def of(self, board, p):
        if p.royal and cc.royal_count(board, p.side) == 1:
            return self.last_royal
        return self.value[p.notation]


def code(v):
    return int(min(255, max(0, round_half_even(16 * math.log2(1 + v)))))


def round_half_even(x):
    # C++ std::round rounds halves away from zero; a value code never lands on a half in practice
    return math.floor(x + 0.5)


def frame(turn, sq):
    """Square of the mover's frame for the square (file, rank)."""
    s = (sq[1] - 1) * N + (N - sq[0])
    return s if turn == "b" else NSQ - 1 - s


def leap_offsets():
    offs = set()
    for kind in cc.KINDS.values():
        for x, y in kind["move"]["leaps"]:
            offs.add((-y, x))            # (dy, dx) of the frame: forward is towards row 0
    return [(dx, dy) for dy, dx in sorted(offs)]


def own_block(piece_notation):
    """The features of one piece as its owner sees it: slides, special slides, leaps, special moves, status."""
    p = cc.piece_of_token(piece_notation)
    mv = p.kind["move"]
    f = []
    for d in DIRS:
        dist = mv["slides"].get(d)
        f += [1.0 if dist == lim else 0.0 for lim in LIMITS]
    for d in DIRS:
        f += [float(d in mv["fly"]), float(d in mv["jump3"]), float(d in mv["rangecap"]), float(d in mv["hook"])]
    leaps = leap_offsets()
    mine = {(x, -y) for x, y in mv["leaps"]}
    f += [1.0 if o in mine else 0.0 for o in leaps]
    f += [float(bool(mv["lion"])), float(mv["special"] == cc.SPECIAL_FREE_EAGLE), float(mv["special"] == cc.SPECIAL_WOODEN_DOVE)]
    tier = [0.0] * 5
    tier[p.tier] = 1.0
    f += tier + [float(p.royal), float(p.prom), float(p.can_promote)]
    return f


def turned_block(piece_notation):
    """The same piece seen from the other side."""
    p = cc.piece_of_token(piece_notation)
    mv = p.kind["move"]
    f = []
    for d in DIRS:
        dist = mv["slides"].get(TURNED[d])
        f += [1.0 if dist == lim else 0.0 for lim in LIMITS]
    for d in DIRS:
        t = TURNED[d]
        f += [float(t in mv["fly"]), float(t in mv["jump3"]), float(t in mv["rangecap"]), float(t in mv["hook"])]
    leaps = leap_offsets()
    mine = {(-x, y) for x, y in mv["leaps"]}
    f += [1.0 if o in mine else 0.0 for o in leaps]
    return f + own_block(piece_notation)[-11:]


def descriptor_table(values):
    width = len(own_block("KI"))
    table = np.zeros((1 + 2 * NNOT, 1 + 2 * width), np.float32)
    for i, tok in enumerate(values.tokens):
        p = cc.piece_of_token(tok)
        promoted = "+" + p.code if p.can_promote else None
        for who, block in ((0, own_block), (1, turned_block)):
            row = [1.0 if who == 0 else -1.0] + block(tok) + (block(promoted) if promoted else [0.0] * width)
            table[1 + who * NNOT + i] = row
    return table


def defences(board, side):
    """(from, to) pairs: `from` could capture on `to` if an enemy Pawn stood there."""
    pawn = cc.Piece(cc.other(side), "PA", False)
    opp_royals = {sq for sq, q in board.items() if q.side != side and q.royal}
    own = [sq for sq, q in board.items() if q.side == side]
    pairs = []
    for t in own:
        b2 = dict(board)
        b2[t] = pawn
        for s in own:
            if s != t and any(t in captured for _l, captured, _p in cc.piece_moves(b2, s, opp_royals)):
                pairs.append((s, t))
    return pairs


def encode(sfen, values, occurrences=1, since_irreversible=0, ply=0, last=None, per_move=True):
    """Returns a dict like tkaz.lib.Encoder.encode gives for one position (without `order`)."""
    board, turn = cc.load_sfen(sfen)
    them = cc.other(turn)
    out = {"board": np.zeros(NSQ, np.uint16), "planes": np.zeros((14, NSQ), np.uint8), "global": np.zeros(26, np.float32)}
    P = out["planes"]
    for sq, p in board.items():
        fs = frame(turn, sq)
        out["board"][fs] = 1 + values.index[p.notation] + (0 if p.side == turn else NNOT)
        P[13, fs] = code(values.of(board, p))
    lists = [cc.legal_moves(board, turn), cc.legal_moves(board, them)]
    hanging, hanging_flat = [0.0, 0.0], [0.0, 0.0]
    for side, moves in enumerate(lists):
        threat, reach, cheap = {}, {}, {}
        for src, landings, captured, _prom in moves:
            v = values.of(board, board[src])
            for c in captured:
                threat[c] = threat.get(c, 0) + 1
                cheap[c] = min(cheap.get(c, v), v)
            if landings[-1] != src:
                t = landings[-1]
                reach[t] = reach.get(t, 0) + 1
                cheap[t] = min(cheap.get(t, v), v)
        for sq, k in threat.items():
            P[0 + side, frame(turn, sq)] = min(255, k)
        for sq, k in reach.items():
            P[4 + side, frame(turn, sq)] = min(255, k)
        for sq, v in cheap.items():
            P[2 + side, frame(turn, sq)] = max(1, code(v))
        attacker = turn if side == 0 else them
        for sq in threat:
            if board[sq].side != attacker:
                hanging[1 - side] += values.of(board, board[sq])
                hanging_flat[1 - side] += values.value[board[sq].notation]
    for side, who in enumerate((turn, them)):
        for s, t in defences(board, who):
            fs = frame(turn, t)
            P[6 + 2 * side, fs] = min(255, int(P[6 + 2 * side, fs]) + 1)
            c = max(1, code(values.of(board, board[s])))
            if P[7 + 2 * side, fs] == 0 or c < P[7 + 2 * side, fs]:
                P[7 + 2 * side, fs] = c
    if last is not None:
        lfrom, lto, lcaps = last
        P[10, frame(turn, lfrom)] = 1
        P[11, frame(turn, lto)] = 1
        for c in lcaps:
            P[12, frame(turn, c)] = 1

    def attacked_royals(b, side):
        taken = set()
        for _s, _l, captured, _p in cc.valid_moves(b, cc.other(side)):
            taken |= set(captured)
        return sum(1 for sq, q in b.items() if q.side == side and q.royal and sq in taken)

    # the sorted move list
    rows = []
    for src, landings, captured, prom in lists[0]:
        returning = landings[-1] == src and not prom
        caps = sorted(frame(turn, c) for c in captured)
        f = NSQ if returning else frame(turn, src)
        t = NSQ if returning else frame(turn, landings[-1])
        flags = (1 if prom else 0) | (2 if returning else 0) | (4 if returning and not caps else 0) | ((len(landings) - 1) << 4)
        royals_captured = sum(1 for c in captured if board[c].royal and board[c].side == them)
        key = (0 if returning else 1, f, t, 1 if prom else 0, caps)
        rows.append([key, f, t, flags, caps, royals_captured, 0, (src, landings, captured, prom)])
    rows.sort(key=lambda r: r[0])
    if per_move:
        for r in rows:
            after = cc.apply(board, r[7])
            if cc.royal_count(after, them) > 0 and cc.in_check(after, them):
                r[3] |= 8
            r[6] = attacked_royals(after, turn)
    out["from"] = np.array([r[1] for r in rows], np.uint16)
    out["to"] = np.array([r[2] for r in rows], np.uint16)
    out["flags"] = np.array([r[3] for r in rows], np.uint8)
    out["ncap"] = np.array([len(r[4]) for r in rows], np.uint8)
    out["royals_captured"] = np.array([r[5] for r in rows], np.uint8)
    out["royals_after"] = np.array([r[6] for r in rows], np.uint8)
    out["cap_move"] = np.array([i for i, r in enumerate(rows) for _ in r[4]], np.int64)
    out["cap_sq"] = np.array([c for r in rows for c in r[4]], np.uint16)
    out["strings"] = [cc.move_string(r[7]) for r in rows]

    g = out["global"]
    g[0 + min(cc.royal_count(board, turn), 3) - 1] = 1
    g[3 + min(cc.royal_count(board, them), 3) - 1] = 1
    g[6 + min(attacked_royals(board, turn), 2)] = 1
    g[9 + min(attacked_royals(board, them), 2)] = 1
    g[12] = float(cc.in_check(board, turn))
    g[13 + min(occurrences, 3) - 1] = 1
    g[16] = math.log2(1 + since_irreversible) / 14
    g[17] = math.log2(1 + ply) / 14
    material = {s: sum(values.of(board, q) for q in board.values() if q.side == s) for s in "bw"}
    # An option of the network, not adopted (az/REPORT_restart.md, section 1): the same four sums with every royal at the value it has next to another royal. The
    # encoder does not send them; a network with royal_sums = "flat" computes them (tkaz/model.py).
    flat = [sum(values.value[q.notation] for q in board.values() if q.side == s) for s in (turn, them)] + hanging_flat
    out["flat_sums"] = np.array([math.log2(1 + v) / 16 for v in flat], np.float32)
    g[18] = math.log2(1 + material[turn]) / 16
    g[19] = math.log2(1 + material[them]) / 16
    g[20] = sum(1 for q in board.values() if q.side == turn) / 402
    g[21] = sum(1 for q in board.values() if q.side == them) / 402
    g[22] = math.log2(1 + hanging[0]) / 16
    g[23] = math.log2(1 + hanging[1]) / 16
    g[24] = math.log2(1 + len(lists[0])) / 13
    g[25] = math.log2(1 + len(lists[1])) / 13
    return out
