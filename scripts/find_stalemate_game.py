#!/usr/bin/env python3
"""Construct a legal game from the initial position to a position in which the
side to move (Sente) has no legal move.

Spec 9.3 asks "whether a position with no legal move can actually occur".
This script answers by construction; the Lean model then replays the game
(`Taikyoku/Checks/Stalemate.lean`), so nothing here has to be trusted.

Target (Sente to move, no legal move):
    Sente  King 1a, White horse promoted from the Lance (+LA) 2a, Pawns 1b and 2b
    Gote   whatever is left

Plan:
  1. Gote's Great general captures every Sente piece except the four "keepers"
     (King, the Lance on 1jj, the Pawns of files 1 and 2). It may jump and
     capture Gote's own pieces on the way, but never a keeper.
     Meanwhile Sente plays harmless moves: the two keeper Pawns walk up their
     files (capturing what stands in front of them), other Pawns step forward,
     later the King steps about.
  2. With only the keepers left, Sente walks them into the corner while Gote's
     Great general moves to and fro.

Output: Taikyoku/Generated/StalemateGame.lean (the list of move strings).

Usage:  python3 scripts/find_stalemate_game.py      (from the project root)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crosscheck as cc  # the independent Python rules implementation

ROOT = cc.ROOT
N = cc.N


def notation(m):
    src, landings, _captured, prom = m
    return cc.sq_name(src) + "".join(cc.sq_name(s) for s in landings) + ("+" if prom else "")


class Game:
    def __init__(self):
        with open(os.path.join(ROOT, "taikyoku_startpos.sfen"), encoding="utf-8") as f:
            self.board, self.turn = cc.parse_sfen(f.read().strip())
        self.moves = []
        self.seen = {}

    def legal(self):
        return cc.valid_moves(self.board, self.turn)

    def play(self, m):
        assert m in self.legal(), "not a legal move: %s" % notation(m)
        self.moves.append(notation(m))
        self.board = cc.apply(self.board, m)
        self.turn = "w" if self.turn == "b" else "b"
        key = (cc.to_sfen(self.board, self.turn, 0))
        self.seen[key] = self.seen.get(key, 0) + 1
        assert self.seen[key] < 3, "position repeated three times; the plan must avoid this"

    def find(self, side, notation_):
        return [sq for sq, p in self.board.items() if p.side == side and p.notation == notation_]


def main():
    g = Game()
    b = g.board
    # keepers, tracked by square
    keep = {"K": (19, 36), "L": (1, 36), "P1": (1, 26), "P2": (2, 26)}
    assert b[keep["K"]].code == "KI" and b[keep["L"]].code == "LA"
    assert b[keep["P1"]].code == "PA" and b[keep["P2"]].code == "PA"
    gg = g.find("w", "GG")[0]

    def keeper_squares():
        return set(keep.values())

    def gg_moves(board, sq):
        opp_royals = {s for s, q in board.items() if q.side == "b" and q.royal}
        return [(sq,) + m for m in cc.piece_moves(board, sq, opp_royals)]

    def gain(board, m):
        """Sente non-keeper pieces captured by Gote's move m; -1 if it harms a keeper or the plan."""
        _src, landings, captured, _prom = m
        ks = keeper_squares()
        if captured & ks:
            return -1
        # keep the general out of the corner where the keepers will stand
        dest = landings[-1]
        if dest[0] <= 3 and dest[1] <= 6:
            return -1
        return sum(1 for s in captured if board[s].side == "b")

    def sente_targets(board):
        ks = keeper_squares()
        return [s for s, q in board.items() if q.side == "b" and s not in ks]

    def sente_waiting_move():
        """A harmless Sente move while Gote's general is at work."""
        moves = g.legal()
        ks = keeper_squares()
        # 1. keeper Pawns walk up: P1 to rank 2 (b), P2 to rank 3 (c); captures allowed
        for name, stop in (("P1", 2), ("P2", 3)):
            sq = keep[name]
            if sq[1] > stop:
                for m in moves:
                    if m[0] == sq and not m[3]:
                        keep[name] = m[1][-1]
                        return m
        # 2. another Pawn steps forward without capturing (and never onto files 1-3)
        cands = [m for m in moves if m[0] not in ks and g.board[m[0]].notation == "PA"
                 and not m[2] and not m[3] and m[0][0] > 3 and m[1][-1] != gg]
        if cands:
            # the Pawn farthest from Gote first, so that the supply lasts
            return max(cands, key=lambda m: (m[0][1], m[0][0]))
        # 3. any non-capturing move of a non-keeper that is not a range capturer
        cands = [m for m in moves if m[0] not in ks and not m[2] and not m[3]
                 and g.board[m[0]].tier == 0 and m[1][-1][0] > 3]
        if cands:
            return sorted(cands, key=lambda m: (m[0], m[1]))[0]
        # 4. the King steps to an empty square, away from files 1-3, without repeating
        ksq = keep["K"]
        cands = [m for m in moves if m[0] == ksq and not m[2] and m[1][-1][0] > 4]
        for m in sorted(cands, key=lambda m: m[1]):
            nb = cc.apply(g.board, m)
            if g.seen.get(cc.to_sfen(nb, "w", 0), 0) == 0:
                keep["K"] = m[1][-1]
                return m
        raise RuntimeError("no waiting move for Sente")

    # ---------------- phase 1: Gote's Great general clears the board ----------------
    guard = 0
    while sente_targets(g.board):
        guard += 1
        assert guard < 3000
        # Sente
        g.play(sente_waiting_move())
        if not sente_targets(g.board):
            break
        # Gote
        cands = gg_moves(g.board, gg)
        best = max(cands, key=lambda m: (gain(g.board, m), -len(m[2])))
        if gain(g.board, best) <= 0:
            # reposition: go where the next capture is largest
            def prospect(m):
                if gain(g.board, m) < 0:
                    return (-1, 0)
                nb = cc.apply(g.board, m)
                nxt = gg_moves(nb, m[1][-1])
                val = max((gain(nb, x) for x in nxt), default=-1)
                return (val, -len(m[2]))
            best = max(cands, key=prospect)
            if prospect(best)[0] <= 0:
                print("stuck after %d plies; general on %s; targets left: %s" % (
                    len(g.moves), cc.sq_name(gg),
                    sorted((cc.sq_name(s), g.board[s].token()) for s in sente_targets(g.board))[:40]))
                print(cc.to_sfen(g.board, g.turn, 0))
                raise RuntimeError("Great general cannot reach any target")
        gg = best[1][-1]
        g.play(best)
    print("phase 1 done after %d plies; Sente pieces left: %d" % (len(g.moves), sum(
        1 for q in g.board.values() if q.side == "b")))

    # ---------------- phase 2: the keepers walk into the corner ----------------
    def gote_wait():
        cands = [m for m in gg_moves(g.board, gg) if not m[2] and m[1][-1][0] > 6 and 8 < m[1][-1][1] < 30]
        for m in sorted(cands, key=lambda m: m[1]):
            nb = cc.apply(g.board, m)
            if g.seen.get(cc.to_sfen(nb, "b", 0), 0) == 0:
                return m
        raise RuntimeError("no waiting move for Gote")

    def sente_play(pred, name=None):
        nonlocal gg
        if g.turn == "w":
            m = gote_wait()
            gg = m[1][-1]
            g.play(m)
        ms = [m for m in g.legal() if pred(m)]
        assert len(ms) == 1, "expected exactly one move, found %s" % [notation(m) for m in ms]
        if name:
            keep[name] = ms[0][1][-1]
        g.play(ms[0])

    def step_to(name, dest, prom=False):
        src = keep[name]
        sente_play(lambda m: m[0] == src and m[1] == (dest,) and m[3] == prom, name)

    # Pawns: P1 to 1b, P2 to 2c (they may already be there)
    while keep["P1"][1] > 2:
        step_to("P1", (1, keep["P1"][1] - 1))
    while keep["P2"][1] > 3:
        step_to("P2", (2, keep["P2"][1] - 1))
    # King: one step at a time towards 3c, then 2b, then 1a
    def king_walk(target):
        while keep["K"] != target:
            f, r = keep["K"]
            nf = f + (target[0] > f) - (target[0] < f)
            nr = r + (target[1] > r) - (target[1] < r)
            step_to("K", (nf, nr))
    king_walk((3, 3))
    king_walk((2, 2))
    king_walk((1, 1))
    # Lance: up file 1 to 1c, promoting to White horse; then 2b, then 2a
    step_to("L", (1, 3), prom=True)
    step_to("L", (2, 2))
    step_to("L", (2, 1))
    # last Pawn
    step_to("P2", (2, 2))
    # Gote makes one more move; then Sente is to move
    m = gote_wait()
    g.play(m)
    assert g.turn == "b"
    left = sorted((cc.sq_name(s), q.token()) for s, q in g.board.items() if q.side == "b")
    print("Sente's pieces:", left)
    print("Sente's legal moves:", len(g.legal()))
    assert left == [("1a", "KI"), ("1b", "PA"), ("2a", "+LA"), ("2b", "PA")]
    assert len(g.legal()) == 0
    print("game length: %d plies; Gote pieces left: %d" % (
        len(g.moves), sum(1 for q in g.board.values() if q.side == "w")))

    out = os.path.join(ROOT, "Taikyoku", "Generated", "StalemateGame.lean")
    with open(out, "w", encoding="utf-8") as f:
        f.write("-- GENERATED by scripts/find_stalemate_game.py — do not edit by hand.\n")
        f.write("namespace Taikyoku.Gen\n\n")
        f.write("/-- A game from the initial position (%d plies) after which Sente, to move,\n" % len(g.moves))
        f.write("has no legal move. Replayed and checked in `Taikyoku/Checks/Stalemate.lean`. -/\n")
        f.write("def stalemateGame : List String := [\n")
        for i in range(0, len(g.moves), 10):
            f.write("  " + ", ".join('"%s"' % s for s in g.moves[i:i + 10]) + (",\n" if i + 10 < len(g.moves) else "\n"))
        f.write("]\n\nend Taikyoku.Gen\n")
    print("wrote", os.path.relpath(out, ROOT))


if __name__ == "__main__":
    main()
