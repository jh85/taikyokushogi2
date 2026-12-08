#!/usr/bin/env python3
"""Write golden/: test data for a move generator (step 3).

Every expected value in golden/ is printed by the Lean model
(`.lake/build/bin/taikyoku`) and compared here, line by line, with the
independent Python implementation in crosscheck.py. Nothing is written unless
the two agree. The format of the files is described in golden/README.md.

  golden/perft.txt                  perft of the initial position
  golden/special.txt                hand-picked positions for the special rules
  golden/sfen.txt                   SFEN strings a reader must accept or reject
  golden/games.txt                  games: repetition, perpetual check, game end
  golden/positions-games-NN.txt.gz  positions from pseudo-random games
  golden/positions-random-NN.txt.gz random placements of pieces

Usage (from the project root, after `lake build taikyoku`):
    python3 scripts/make_golden.py [--jobs N] [--perft-depth D] [--verify-perft3]

`--verify-perft3` also recounts perft 3 in Python (slow: about 79,000 positions).
"""
import argparse
import concurrent.futures
import gzip
import io
import os
import random
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crosscheck as cc  # the independent Python rules implementation

ROOT = cc.ROOT
OUT = os.path.join(ROOT, "golden")
EXE = os.path.join(ROOT, ".lake", "build", "bin", "taikyoku")
with open(os.path.join(ROOT, "taikyoku_startpos.sfen"), encoding="utf-8") as f:
    START = f.read().strip()

PER_FILE = 25  # positions per positions-*.txt.gz


def die(msg):
    sys.exit("make_golden.py: " + msg)


def lean(command, lines, extra=()):
    return cc.run_lean(EXE, command, lines, extra)


# ------------------------------------------------------------------ hand-picked positions

def sfen_of(turn, pieces, n=1):
    """SFEN from {square: token}. A King is added on 19jj / 18a for a side
    that has no royal among the given pieces."""
    board = {cc.parse_square(sq): cc.piece_of_token(tok) for sq, tok in pieces.items()}
    for side, sq, tok in (("b", "19jj", "KI"), ("w", "18a", "ki")):
        if cc.royal_count(board, side) == 0:
            s = cc.parse_square(sq)
            if s in board:
                die("default King square %s is taken" % sq)
            board[s] = cc.piece_of_token(tok)
    return cc.to_sfen(board, turn, n)


def ring(center, tok):
    """The eight neighbours of a square, all holding `tok`."""
    f, r = cc.parse_square(center)
    return {cc.sq_name((f + a, r + b)): tok for a in (-1, 0, 1) for b in (-1, 0, 1) if (a, b) != (0, 0)}


# (id, title, side to move, pieces or None for the initial position, strings that must be valid,
#  strings that must not be valid)
SPECIAL = [
    ("initial", "The initial position", "b", None, ["11y11x", "26y26x"], ["11y11w", "11y11x+", "11l11m"]),

    # ---- range capture (5.1)
    ("range-empty", "Great general with nothing to jump: it moves like a Queen, and captures the King on 18a "
     "directly although the King's tier is higher", "b",
     {"18r": "GG"}, ["18r18b", "18r1a", "18r18a", "18r36r"], ["18r17p", "18r18a+"]),
    ("range-jump", "Great general jumps pieces of lower tier, friend and enemy, and captures them all; "
     "it cannot land on the King (tier 4) on 18a after jumping", "b",
     {"18r": "GG", "18q": "PA", "18o": "pa", "18m": "go", "16r": "GO", "14r": "go", "20t": "PA", "22v": "pa",
      "15o": "ro"},
     ["18r18p", "18r18n", "18r18m", "18r18b", "18r15r", "18r14r", "18r13r", "18r23w", "18r15o", "18r14n"],
     ["18r18q", "18r18a", "18r16r", "18r20t"]),
    ("range-equal-tier", "Great general against Great generals: an enemy of equal tier is captured only if "
     "nothing has been jumped before it, and is never jumped", "b",
     {"18r": "GG", "18m": "gg", "12r": "gg", "15r": "pa", "22v": "gg", "20t": "PA"},
     ["18r18m", "18r13r", "18r21u"], ["18r18l", "18r12r", "18r22v", "18r11r"]),
    ("range-vice-general", "Vice general (tier 2, range capture on the diagonals, leap of 2 orthogonally): it "
     "captures an enemy Great general (higher tier) and an enemy Vice general (equal tier) only directly, cannot "
     "capture the King behind a jumped Pawn, and jumps a friendly Bishop general", "b",
     {"18r": "VG", "15o": "gg", "20p": "pa", "23m": "ki", "20t": "vg", "16t": "BG"},
     ["18r15o", "18r21o", "18r22n", "18r20p", "18r20t", "18r15u", "18r18p", "18r16r"],
     ["18r14n", "18r23m", "18r24l", "18r21u", "18r16t", "18r18q"]),
    ("range-tier-1", "Bishop general and Rook general (tier 1): tier-0 pieces are jumped, tier-1 enemies are "
     "captured only directly", "b",
     {"10r": "BG", "8p": "pa", "6n": "bg", "12p": "rg", "20r": "RG", "20n": "pa", "20k": "rg", "24r": "id",
      "30r": "+RG", "30m": "gb", "30h": "+rg", "15v": "ID"},
     ["10r9q", "10r7o", "10r12p", "20r20l", "20r24r", "30r30i"], ["10r6n", "10r13o", "20r20k", "20r25r", "30r30h"]),
    ("range-friendly-only", "Great general with only friendly pieces within reach of a jump: a range capture "
     "that removes friendly pieces only is legal", "b",
     {"18r": "GG", "18q": "PA", "17q": "GO", "18t": "LA", "20r": "GO"},
     ["18r18p", "18r16p", "18r18u", "18r21r"], ["18r18q", "18r17q"]),
    ("range-promoted-tiers", "Promotion changes the tier: +VG is a Great general (tier 3) and jumps an enemy "
     "Vice general; a friendly King blocks it; +BG is a Rain demon (tier 0) and captures nothing it flies over",
     "b",
     {"18r": "+VG", "18n": "vg", "15r": "KI", "10k": "+BG", "9j": "pa", "8i": "go"},
     ["18r18m", "18r18n", "18r16r", "10k9j", "10k8i", "10k7h"], ["18r15r", "18r14r"]),

    # ---- lion move (5.2), one move per result (7.5)
    ("lion-open", "Lion alone, outside the promotion zone: 88 valid strings, 25 moves", "b",
     {"18r": "LI"}, ["18r17q18r", "18r19s18r", "18r17q16p", "18r16p", "18r17r16r"], ["18r18o", "18r17q18r+"]),
    ("lion-zone-edge", "Lion on the rank next to the promotion zone: the right to promote depends on the route "
     "(4); 128 valid strings, 40 moves", "b",
     {"10l": "LI"}, ["10l11l", "10l10k11l", "10l10k11l+", "10l11k11l+", "10l10k10l+", "10l9k10l+", "10l10j+"],
     ["10l11l+", "10l10m+", "10l11m10l+"]),
    ("lion-captures", "Lion with enemy neighbours: capture, capture two, capture and return (igui)", "b",
     {"18r": "LI", "18q": "pa", "17q": "pa", "19s": "go", "17r": "PA"},
     ["18r18q", "18r18q18r", "18r18q17q", "18r17q18q", "18r19s18r", "18r18q17p"], ["18r17r", "18r17r16r", "18r17r18r"]),
    ("lion-two-lions", "Two Lions beside one enemy Pawn: the pass is one move whichever Lion makes it, and so is "
     "capturing the Pawn and stepping back", "b",
     {"10r": "LI", "12r": "LI", "11r": "pa"},
     ["10r10q10r", "12r12q12r", "10r11r10r", "12r11r12r", "10r11r", "12r11r"], []),
    ("lion-kinds", "The other pieces with the lion move: Lion hawk, Furious fiend (+LI), Buddhist spirit (+DS), "
     "and the Lion promoted from an Eastern barbarian (+EB)", "b",
     {"8r": "LH", "16r": "+LI", "24r": "+DS", "30r": "+EB", "8p": "pa", "16o": "pa", "24n": "pa", "31q": "pa"},
     ["8r8q8r", "8r5o", "16r16o", "16r16q16r", "24r24n", "24r24o", "24r24jj", "30r31q30r", "30r31q", "30r30p"],
     ["8r8n", "16r16n", "24r24m", "30r30o", "16r16q16r+", "30r31q30r+"]),
    ("lion-two-royals", "Lion beside the opponent's two royals: Gote is in check, because the Lion can capture "
     "both in one move, which ends the game", "b",
     {"18c": "LI", "17b": "ki", "16a": "cp"}, ["18c17b16a", "18c17b16a+", "18c17b", "18c17b18c", "18c16a"],
     ["18c15a", "18c17b16a17b"]),
    ("lion-last-royal", "Lion beside the opponent's only royal: the move ends on the capture; a second step is "
     "not played (6)", "b",
     {"18c": "LI", "17b": "ki"}, ["18c17b", "18c17b+"], ["18c17b18c", "18c17b16a", "18c17b17a"]),
    ("lion-blocked", "Lion with eight friendly neighbours: no pass, only the leaps to the 16 squares two away", "b",
     dict(ring("18r", "GO"), **{"18r": "LI"}), ["18r16p", "18r18p", "18r20s"], ["18r17q18r", "18r17q", "18r17q16p"]),

    # ---- Free eagle (5.6)
    ("eagle-open", "Free eagle alone: slides in all directions; every landing sequence over empty squares "
     "equals a slide or a pass", "b",
     {"18r": "FE"}, ["18r17q16p", "18r16p", "18r17q18r", "18r16p18r", "18r18a"], ["18r18q18p18q18r", "18r18p18r"]),
    ("eagle-captures", "Free eagle with enemy pieces in line: several captures in one move, igui, and jumps "
     "over a friendly piece", "b",
     {"18r": "FE", "17q": "pa", "16p": "pa", "15o": "go", "18q": "pa", "18p": "go", "19q": "PA", "20p": "pa"},
     ["18r17q16p15o14n", "18r17q16p15o", "18r17q18r", "18r16p18r", "18r20p18r", "18r18q18p", "18r20p", "18r16p17q"],
     ["18r18p18r", "18r19q", "18r19q18r", "18r14n"]),
    ("eagle-pass", "Free eagle with eight friendly neighbours: it passes by 2→0 diagonally forward (6)", "b",
     dict(ring("10r", "GO"), **{"10r": "FE"}), ["10r12p10r", "10r8p10r", "10r12p", "10r13o"],
     ["10r11q10r", "10r10p10r", "10r12t10r"]),
    ("eagle-three-royals", "Free eagle in line with the opponent's three royals: 1→2→3 captures all of them and "
     "ends the game; longer sequences are not moves", "b",
     {"18r": "FE", "17q": "ki", "16p": "cp", "15o": "+de"},
     ["18r17q16p15o", "18r17q16p", "18r17q", "18r17q18r"], ["18r17q16p15o14n", "18r17q16p15o16p"]),
    ("eagle-gote", "Gote's Free eagle: forward is towards rank jj", "w",
     {"18r": "fe", "19s": "PA", "20t": "PA", "17s": "GO"},
     ["18r19s20t", "18r19s18r", "18r20t18r", "18r17s18r", "18r19s20t21u22v", "18r19q18r"],
     ["18r20p18r", "18r18t18r", "18r16p18r"]),

    # ---- Wooden dove (5.5)
    ("dove-sente", "Wooden dove: leap to the 3rd diagonal square over two pieces, then up to 2 more squares; "
     "capture on the 3rd square stops the move; a friendly piece on the 3rd square blocks it", "b",
     {"18r": "WD", "17q": "GO", "16p": "pa", "19q": "GO", "20p": "GO", "21o": "pa", "19s": "GO", "22v": "pa",
      "17s": "GO", "15u": "GO"},
     ["18r15o", "18r14n", "18r13m", "18r21o", "18r21u", "18r22v"],
     ["18r12l", "18r22n", "18r23w", "18r15u", "18r14v", "18r16p", "18r20t"]),
    ("dove-gote", "Gote's Wooden dove, with a clear diagonal and a blocked one", "w",
     {"18r": "wd", "19s": "pa", "22v": "PA", "17s": "pa", "16t": "pa", "15u": "PA"},
     ["18r21u", "18r22v", "18r15u", "18r17q", "18r10j", "18r18t"], ["18r23w", "18r14v", "18r20t", "18r18u"]),

    # ---- hook move (5.3)
    ("hook-open", "Hook mover on an open board: every square by one or two legs; one string per square", "b",
     {"18r": "HM"}, ["18r18a", "18r1a", "18r36jj", "18r5g"], ["18r19jj", "18r18r"]),
    ("hook-blocked", "Hook mover among pieces: it turns only on empty squares, stops where it captures, and "
     "cannot pass a piece", "b",
     {"18r": "HM", "18o": "PA", "14r": "pa", "18v": "go", "22r": "GO", "16p": "pa"},
     ["18r16p", "18r14r", "18r13q", "18r18v", "18r17p", "18r21a"], ["18r14p", "18r18n", "18r13r", "18r18w", "18r22r"]),
    ("hook-diagonal", "Tengu and Capricorn: the hook move on the diagonals", "b",
     {"10r": "TE", "26r": "CA", "8p": "pa", "12p": "GO", "24p": "pa", "29o": "go"},
     ["10r8p", "10r9q", "10r10p", "10r12t", "26r24p", "26r29o", "26r27o"], ["10r7o", "10r12p", "10r10q", "26r23o", "26r26q"]),
    ("hook-peacock", "Peacock: the hook move starts diagonally forward only; after the turn it may travel "
     "diagonally backward. Besides, it steps up to 2 squares diagonally backward", "b",
     {"18r": "PE"}, ["18r20t", "18r16t", "18r20r", "18r21s", "18r22r", "18r14r", "18r1a"],
     ["18r21u", "18r15u", "18r18q", "18r18t"]),
    ("hook-promotion", "Capricorn on the rank next to the zone: the corner of a hook move does not count for "
     "promotion (4)", "b",
     {"18l": "CA"}, ["18l20l", "18l19k+", "18l19k", "18l16l", "18l22l"], ["18l20l+", "18l16l+", "18l19m+"]),

    # ---- flying slides (5.4)
    ("fly-unlimited", "The ~ pieces jump any number of pieces of either side without capturing them: Great hawk "
     "(+HF, forward), Heavenly tetrarch king (+CH), Great eagle (+SE), Ancient dragon (+GD), Rain demon (+BG)", "b",
     {"6r": "+HF", "6q": "PA", "6o": "pa", "6n": "GO", "6l": "pa",
      "18r": "+CH", "17q": "pa", "16p": "PA", "15o": "pa", "18p": "PA", "18n": "pa",
      "12x": "+SE", "13w": "PA", "14v": "pa", "24x": "+GD", "24v": "PA", "24t": "pa", "24z": "PA", "24bb": "pa",
      "30x": "+BG", "29w": "pa", "28v": "pa"},
     ["6r6p", "6r6o", "6r6m", "6r6l", "6r6a", "18r17q", "18r15o", "18r14n", "18r18n", "18r18m",
      "12x14v", "12x15u", "24x24t", "24x24s", "24x24bb", "24x24cc", "30x28v", "30x27u"],
     ["6r6q", "6r6n", "18r16p", "18r18p", "12x13w", "24x24v", "24x24z"]),
    ("fly-three", "The ~3 pieces jump at most 3 pieces: Gold bird (GW), Free bird (+GW), Great elephant (+LD), "
     "King of teachings (+DV)", "b",
     {"6r": "GW", "5q": "pa", "4p": "PA", "3o": "pa", "2n": "go", "1m": "pa",
      "18r": "+LD", "17r": "PA", "16r": "PA", "15r": "PA", "13r": "pa", "19r": "PA", "20r": "PA", "21r": "PA",
      "22r": "PA", "23r": "pa",
      "28r": "+DV", "28q": "pa", "28p": "pa", "28o": "pa", "28n": "pa", "28m": "pa",
      "33x": "+GW", "32w": "pa", "31v": "pa", "30u": "pa", "29t": "pa"},
     ["6r5q", "6r3o", "6r2n", "18r14r", "18r13r", "28r28q", "28r28n", "33x32w", "33x29t"],
     ["6r4p", "6r1m", "18r17r", "18r23r", "18r24r", "28r28m", "28r28l", "33x28s"]),

    # ---- forced promotion (4)
    ("forced-sente", "Sente pieces about to reach the farthest rank (Pawn, Lance, Iron general, Stone general, "
     "Wood general, Ox chariot, Fierce tiger, Dog) or the two farthest ranks (Knight) must promote; a Gold "
     "general need not", "b",
     {"3b": "PA", "6d": "LA", "9b": "IR", "12b": "ST", "15b": "WO", "18b": "OC", "21b": "IT", "24b": "DO",
      "27c": "KN", "31d": "KN", "34e": "KN", "36b": "GO", "2m": "ki"},
     ["3b3a+", "6d6a+", "6d6b", "6d6b+", "9b9a+", "27c26a+", "27c28a+", "31d30b+", "34e33c", "34e33c+",
      "36b36a", "36b36a+"],
     ["3b3a", "6d6a", "9b9a", "27c26a", "31d30b", "31d32b"]),
    ("forced-gote", "The same for Gote, whose farthest rank is jj", "w",
     {"34ii": "pa", "31gg": "la", "28ii": "ir", "25ii": "st", "22ii": "wo", "19ii": "oc", "16ii": "it",
      "13ii": "do", "10hh": "kn", "6gg": "kn", "3ff": "kn", "1ii": "go", "35x": "KI"},
     ["34ii34jj+", "31gg31jj+", "31gg31ii", "31gg31ii+", "28ii28jj+", "10hh9jj+", "10hh11jj+", "6gg5ii+",
      "3ff2hh", "3ff2hh+", "1ii1jj", "1ii1jj+"],
     ["34ii34jj", "31gg31jj", "28ii28jj", "10hh9jj", "6gg5ii"]),
    ("forced-chariot-sente", "Right chariot and Left chariot: promotion is forced only on the corner square "
     "from which the piece has no move (1a for RH, 36a for LC)", "b",
     {"1b": "RH", "3b": "RH", "36c": "LC", "35b": "LC"},
     ["1b1a+", "3b3a", "3b3a+", "36c36a+", "36c36b", "36c36b+", "35b35a", "35b35a+", "3b2b+"],
     ["1b1a", "36c36a"]),
    ("forced-chariot-gote", "The chariot corners for Gote: 36jj for rh, 1jj for lc", "w",
     {"36ii": "rh", "35ii": "rh", "1hh": "lc", "2ii": "lc"},
     ["36ii36jj+", "35ii35jj", "35ii35jj+", "1hh1jj+", "1hh1ii", "2ii2jj"], ["36ii36jj", "1hh1jj"]),
    ("promotion-zone", "The edge of the promotion zone (ranks a to k for Sente): moves into, inside and out of "
     "the zone can promote, moves outside it cannot, and a promoted piece does not promote again", "b",
     {"5l": "GO", "9k": "GO", "13m": "GO", "20k": "+GO"},
     ["5l5k", "5l5k+", "9k9l", "9k9l+", "9k8k+", "13m13l", "20k20j"], ["13m13l+", "5l4l+", "20k20j+"]),

    # ---- check and the end of the game (6)
    ("no-legal-move", "Sente to move has no legal move and loses", "b",
     {"1a": "KI", "2a": "+LA", "1b": "PA", "2b": "PA", "18jj": "ki"}, [], ["1a1b", "2a2b", "1b1a"]),
    ("check-ignored", "Sente is in check from a Lance and need not answer it; the King may also step to an "
     "attacked square", "b",
     {"19jj": "KI", "19t": "la", "5t": "GO", "18m": "la"}, ["5t5s", "19jj18jj", "19jj19ii", "19jj20jj"], []),
    ("check-two-royals", "Two royals: Sente is in check, because the Lion can capture both in one move", "b",
     {"19jj": "KI", "18jj": "CP", "18ii": "li"}, ["19jj18ii", "18jj18ii"], []),
    ("check-one-of-two", "Two royals: Sente is not in check, because no single move captures both", "b",
     {"19jj": "KI", "16jj": "CP", "18ii": "li"}, ["19jj18ii"], []),
    ("last-royal", "A Lance can capture the opponent's only royal: that move ends the game", "b",
     {"5m": "LA", "5c": "ki"}, ["5m5c", "5m5d"], ["5m5b"]),
]

# (text, expected verdict, SFEN): strings for the reader (7.1, 7.3)
K2 = {"19jj": "KI", "18a": "ki"}


def rows_sfen(rows, turn="b", third="-", n="1"):
    """SFEN with the given ranks (1 = a), every other rank empty."""
    return "%s %s %s %s" % ("/".join(rows.get(i, "36") for i in range(1, 37)), turn, third, n)


SFEN_TESTS = [
    ("the initial position", "accept", START),
    ("the two Kings alone", "accept", rows_sfen({1: "17ki18", 36: "17KI18"})),
    ("Gote to move", "accept", rows_sfen({1: "17ki18", 36: "17KI18"}, turn="w")),
    ("promoted pieces", "accept", rows_sfen({1: "17ki18", 20: "+PA+pa34", 36: "17KI18"})),
    ("two Pawns of one side on a file: cannot arise in play, accepted by the reader",
     "accept", rows_sfen({1: "17ki18", 20: "PA35", 21: "PA35", 36: "17KI18"})),
    ("three Kings of one side: more pieces than the initial setup holds, accepted by the reader",
     "accept", rows_sfen({1: "17ki18", 36: "KIKIKI33"})),
    ("an unpromoted Right chariot on 2a: not a forced square", "accept", rows_sfen({1: "17ki16RH1", 36: "17KI18"})),
    ("an unpromoted Knight on its third farthest rank", "accept", rows_sfen({1: "17ki18", 3: "KN35", 36: "17KI18"})),
    ("a promoted Pawn on the farthest rank", "accept", rows_sfen({1: "+PA16ki18", 36: "17KI18"})),
    ("a leading zero in an empty-square count", "reject", rows_sfen({1: "17ki18", 36: "017KI18"})),
    ("a `+` on a kind that cannot promote (King)", "reject", rows_sfen({1: "17ki18", 36: "17+KI18"})),
    ("a `+` on a kind that cannot promote (Free eagle)", "reject", rows_sfen({1: "17ki18", 20: "+FE35", 36: "17KI18"})),
    ("a rank of 35 squares", "reject", rows_sfen({1: "17ki18", 36: "17KI17"})),
    ("a rank of 37 squares", "reject", rows_sfen({1: "17ki18", 36: "17KI19"})),
    ("35 ranks", "reject", "/".join(["17ki18"] + ["36"] * 33 + ["17KI18"]) + " b - 1"),
    ("an unknown code", "reject", rows_sfen({1: "17ki18", 20: "XX35", 36: "17KI18"})),
    ("an unpromoted Pawn on its farthest rank", "reject", rows_sfen({1: "PA16ki18", 36: "17KI18"})),
    ("an unpromoted Gote Pawn on its farthest rank", "reject", rows_sfen({1: "17ki18", 36: "pa16KI18"})),
    ("an unpromoted Knight on its second farthest rank", "reject", rows_sfen({1: "17ki18", 2: "KN35", 36: "17KI18"})),
    ("an unpromoted Right chariot on 1a", "reject", rows_sfen({1: "17ki17RH", 36: "17KI18"})),
    ("an unpromoted Left chariot on 36a", "reject", rows_sfen({1: "LC16ki18", 36: "17KI18"})),
    ("an unpromoted Gote Right chariot on 36jj", "reject", rows_sfen({1: "17ki18", 36: "rh16KI18"})),
    ("an unpromoted Gote Left chariot on 1jj", "reject", rows_sfen({1: "17ki18", 36: "17KI17lc"})),
    ("an empty board: no royal", "reject", rows_sfen({})),
    ("Gote has no royal", "reject", rows_sfen({36: "17KI18"})),
    ("Sente has no royal", "reject", rows_sfen({1: "17ki18", 20: "GO35"})),
    ("a bad side to move", "reject", rows_sfen({1: "17ki18", 36: "17KI18"}, turn="x")),
    ("three fields", "reject", "/".join(["17ki18"] + ["36"] * 34 + ["17KI18"]) + " b -"),
]


def stalemate_game():
    with open(os.path.join(ROOT, "Taikyoku", "Generated", "StalemateGame.lean"), encoding="utf-8") as f:
        return re.findall(r'"(\d+[a-z]+\d+[a-z]+\+?)"', f.read())


def chariot_game(last):
    ranks = cc.RANKS
    sente = ["1%s1%s" % (ranks[25 - i], ranks[24 - i]) for i in range(24)] + ["1b1a+", "1a2a", last]
    gote = ["11l11m" if i % 2 == 0 else "11m11l" for i in range(len(sente) - 1)]
    out = []
    for i, s in enumerate(sente):
        out.append(s)
        if i < len(gote):
            out.append(gote[i])
    return out


# (id, title, start SFEN, moves, expected last line: status or "illegal" / "game_over")
GAMES = [
    ("repetition-draw", "Fourfold repetition without check: a draw. Both sides move a Go-between forward and back",
     START, ["11y11x", "11l11m", "11x11y", "11m11l"] * 3, "draw repetition"),
    ("perpetual-check-by-sente", "Sente's Lion keeps the Gote King in check by passing, Gote's Lion passes far "
     "away: at the fourth occurrence Sente, the side giving check, loses",
     sfen_of("b", {"18c": "LI", "5t": "li"}), ["18c17c18c", "5t5s5t"] * 3, "gote_wins perpetual_check"),
    ("perpetual-check-by-gote", "The same with the colours reversed: Gote loses",
     sfen_of("b", {"30t": "LI", "19hh": "li"}), ["30t30s30t", "19hh18hh19hh"] * 3, "sente_wins perpetual_check"),
    ("mutual-perpetual-check", "Both Lions keep the enemy King in check and both sides pass: a draw",
     sfen_of("b", {"18c": "LI", "19hh": "li"}), ["18c17c18c", "19hh18hh19hh"] * 3, "draw repetition"),
    ("check-on-some-moves", "Sente gives check with every second move only: a draw",
     sfen_of("b", {"18c": "LI", "5t": "li"}), ["18c18d", "5t5s5t", "18d18c", "5t5s5t"] * 3, "draw repetition"),
    ("repetition-with-aliases", "The same repetition as the first Lion game, written with other valid strings "
     "for the pass: a reader must take them for the same move",
     sfen_of("b", {"18c": "LI", "5t": "li"}),
     ["18c19d18c", "5t6u5t", "18c17b18c", "5t4s5t", "18c18d18c", "5t5u5t"], "gote_wins perpetual_check"),
    ("royal-capture", "A Lance captures the only royal: the game is over and no further move is accepted",
     sfen_of("b", {"5m": "LA", "5c": "ki"}), ["5m5c", "19jj19ii"], "game_over"),
    ("two-royals-in-one-move", "A Lion captures the opponent's two royals in one move",
     sfen_of("b", {"18c": "LI", "17b": "ki", "16a": "cp"}), ["18c17b16a"], "sente_wins royals_captured"),
    ("one-royal-left", "A Lion captures one of two royals; the game goes on",
     sfen_of("b", {"18c": "LI", "17b": "ki", "16a": "cp"}), ["18c17b", "16a17b"], "ongoing"),
    ("no-legal-move", "A game of 210 plies from the initial position after which Sente has no legal move and loses",
     START, stalemate_game(), "gote_wins no_legal_move"),
    ("chariot-corner", "Sente's Right chariot reaches 1a from 1aa: it must promote",
     START, chariot_game("1aa1a+"), "ongoing"),
    ("chariot-corner-illegal", "The same game with the last move written without promotion: not a move",
     START, chariot_game("1aa1a"), "illegal"),
    ("lion-routes", "Lion moves written by their routes; the second column of each ply is the canonical string",
     sfen_of("b", {"10l": "LI"}), ["10l10k11l", "18a18b", "11l12k11l+", "18b18a", "11l10k11l"], "ongoing"),
]


def check_special():
    """Expected output for the hand-picked positions, from Lean, compared with Python."""
    sfens = [START if pieces is None else sfen_of(turn, pieces) for (_, _, turn, pieces, _, _) in SPECIAL]
    lean_g = cc.split_blocks(lean("golden", sfens), "sfen")
    lean_s = cc.split_blocks(lean("strings", sfens), "sfen")
    out = io.StringIO()
    out.write("# Hand-picked positions for the special rules. Format: see README.md.\n")
    nmoves = 0
    wrong = []
    for i, (pid, title, _turn, _pieces, accept, reject) in enumerate(SPECIAL):
        mine_g, mine_s = cc.golden_block(sfens[i]), cc.strings_block(sfens[i])
        if lean_g[i] != mine_g or lean_s[i] != mine_s:
            diff = sorted(set(lean_g[i] + lean_s[i]) ^ set(mine_g + mine_s))
            die("special position %s: Lean and Python differ: %s" % (pid, [d[:60] for d in diff[:6]]))
        canon = {ln.split()[0] for ln in mine_g[3:]}
        alias = {ln.split()[1] for ln in mine_s[2:]}
        valid = canon | alias
        for s in accept:
            if s not in valid:
                wrong.append("%s: %s should be a valid string" % (pid, s))
        for s in reject:
            if s in valid:
                wrong.append("%s: %s should not be a valid string" % (pid, s))
        nmoves += len(canon)
        out.write("\nposition %s\ntitle %s\n" % (pid, title))
        out.write("\n".join(mine_g) + "\n")
        out.write("\n".join(mine_s[1:]) + "\n")
        out.write("rejects %d\n" % len(reject))
        for s in reject:
            out.write("reject %s\n" % s)
        out.write("end\n")
    if wrong:
        die("hand-picked positions:\n  " + "\n  ".join(wrong))
    with open(os.path.join(OUT, "special.txt"), "w", encoding="utf-8") as f:
        f.write(out.getvalue())
    return len(SPECIAL), nmoves


def check_sfen_tests():
    lines = [s for (_, _, s) in SFEN_TESTS]
    blocks = cc.split_blocks(lean("golden", lines), "sfen")
    out = ["# SFEN strings for the reader (spec 7.1, 7.3). Format: see README.md."]
    for i, (text, verdict, sfen) in enumerate(SFEN_TESTS):
        lean_ok = not (len(blocks[i]) == 2 and blocks[i][1].startswith("error"))
        try:
            cc.load_sfen(sfen)
            py_ok = True
        except ValueError:
            py_ok = False
        if lean_ok != py_ok or lean_ok != (verdict == "accept"):
            die("SFEN test %r: expected %s, Lean %s, Python %s" % (text, verdict, lean_ok, py_ok))
        out.append("# " + text)
        out.append("%s %s" % (verdict, sfen))
    with open(os.path.join(OUT, "sfen.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return len(SFEN_TESTS)


def check_games():
    lines = []
    for (_, _, start, moves, _) in GAMES:
        lines += [start] + moves + [""]
    blocks = cc.split_blocks(lean("game", lines), "start")
    out = ["# Games. Format: see README.md."]
    for i, (gid, title, start, moves, expect) in enumerate(GAMES):
        mine = cc.game_block([start] + moves)
        if blocks[i] != mine:
            diff = sorted(set(blocks[i]) ^ set(mine))
            die("game %s: Lean and Python differ: %s" % (gid, [d[:80] for d in diff[:6]]))
        last = mine[-2]
        if not last.endswith(" " + expect):
            die("game %s: expected the last ply to end with %r, got %r" % (gid, expect, last[:120]))
        out += ["", "game " + gid, "title " + title] + mine + ["end"]
    with open(os.path.join(OUT, "games.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return len(GAMES)


# ------------------------------------------------------------------ the bulk positions

SPECIAL_NOTATIONS = [(c, p) for c, p in [
    ("LI", False), ("LI", True), ("LH", False), ("DS", True), ("EB", True), ("FE", False), ("GG", False),
    ("VG", False), ("VG", True), ("BG", False), ("BG", True), ("RG", False), ("RG", True), ("ID", False),
    ("HM", False), ("TE", False), ("CA", False), ("PE", False), ("WD", False), ("CP", False), ("DE", True),
    ("HF", True), ("SE", True), ("CH", True), ("GD", True), ("GW", False), ("GW", True), ("LD", True),
    ("DV", True), ("PA", False), ("KN", False), ("LA", False), ("RH", False), ("LC", False), ("GO", False)]]

# (number of games, plies, sample every)
GAME_PLAN = [(4, 40, 4), (4, 120, 8), (4, 300, 12), (3, 700, 14), (2, 1500, 20)]
# (number of positions, pieces drawn, notations)
RANDOM_PLAN = [(70, 4, None), (70, 12, None), (70, 40, None), (70, 120, None), (70, 300, None), (70, 600, None),
               (30, 8, SPECIAL_NOTATIONS), (30, 20, SPECIAL_NOTATIONS), (20, 60, SPECIAL_NOTATIONS)]


def play_game(args):
    gi, plies, every, seed = args
    rng = random.Random(seed)
    sfens = cc.random_game_positions(rng, START, plies, every)
    return [("game%02d-ply%04d" % (gi, int(s.split()[3])), s) for s in sfens]


def write_group(args):
    """Lean output for a group of positions, compared with Python, written as one .gz file."""
    name, items = args
    blocks = cc.split_blocks(lean("golden", [s for _, s in items]), "sfen")
    buf = io.StringIO()
    buf.write("# %s. Format: see README.md.\n" % name)
    moves = 0
    for i, (pid, sfen) in enumerate(items):
        mine = cc.golden_block(sfen)
        if i >= len(blocks) or blocks[i] != mine:
            return (name, None, "position %s: Lean and Python differ" % pid)
        if mine[1] == "error":
            return (name, None, "position %s: not a valid SFEN" % pid)
        moves += len(mine) - 3
        buf.write("\nposition %s\n" % pid)
        buf.write("\n".join(mine) + "\nend\n")
    data = buf.getvalue().encode("utf-8")
    path = os.path.join(OUT, name + ".txt.gz")
    with open(path, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as gz:
            gz.write(data)
    return (name, (len(items), moves, len(data), os.path.getsize(path)), None)


def perft_divide(args):
    """Python count below one first move, for --verify-perft3."""
    move, depth = args
    board, turn = cc.parse_sfen(START)
    m = cc.canonical_classes(board, turn)[1][move]
    return move, cc.perft(cc.apply(board, m), cc.other(turn), depth - 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--perft-depth", type=int, default=3)
    ap.add_argument("--verify-perft3", action="store_true")
    ap.add_argument("--seed", type=int, default=20261207)
    args = ap.parse_args()
    if not os.path.exists(EXE):
        die("build the executable first: lake build taikyoku")
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        if name.startswith("positions-") and name.endswith(".txt.gz"):
            os.unlink(os.path.join(OUT, name))
    summary = []

    # small files first: mistakes in the hand-written scenarios show up at once
    n, moves = check_special()
    summary.append("special.txt: %d positions, %d moves" % (n, moves))
    summary.append("sfen.txt: %d strings" % check_sfen_tests())
    summary.append("games.txt: %d games" % check_games())
    print("\n".join(summary))

    with concurrent.futures.ProcessPoolExecutor(max_workers=args.jobs) as pool:
        # perft: Lean counts, Python recounts depths 1 and 2 (and 3 on request)
        perft_out = lean("perft", [START], [str(args.perft_depth)])
        perft_lines = [ln for ln in perft_out if ln.strip()]
        counts = {int(ln.split()[1]): int(ln.split()[2]) for ln in perft_lines if ln.startswith("perft ")}
        board, turn = cc.parse_sfen(START)
        verified = []
        for d in (1, 2):
            if d <= args.perft_depth:
                if cc.perft(board, turn, d) != counts[d]:
                    die("perft %d: Lean %d, Python differs" % (d, counts[d]))
                verified.append(d)
        divide = {ln.split()[2]: int(ln.split()[3]) for ln in perft_lines if ln.startswith("divide ")}
        if sum(divide.values()) != counts[args.perft_depth]:
            die("perft: the divide lines do not add up")
        if args.verify_perft3 and args.perft_depth == 3:
            for move, c in pool.map(perft_divide, [(m, 3) for m in sorted(divide)], chunksize=1):
                if divide[move] != c:
                    die("perft 3 below %s: Lean %d, Python %d" % (move, divide[move], c))
            verified.append(3)
        # Depth 4 is not counted here (Lean needs about 40 minutes on 64 threads for it). Its block
        # is written by engine/scripts/check_perft4.py --all --golden, and the block that is in the
        # file is kept, as long as it is about the same first moves.
        perft_path = os.path.join(OUT, "perft.txt")
        depth4 = []
        if args.perft_depth < 4 and os.path.exists(perft_path):
            with open(perft_path, encoding="utf-8") as f:
                old = f.read().split("\n")
            for i, ln in enumerate(old):
                if ln.startswith("# Depth 4."):
                    depth4 = [x for x in old[i:] if x.strip()]
                    break
            if depth4 and sorted(x.split()[2] for x in depth4 if x.startswith("divide 4 ")) != sorted(divide):
                print("perft.txt: the depth-4 block is about other first moves and was dropped")
                depth4 = []
        with open(perft_path, "w", encoding="utf-8") as f:
            f.write("# Perft of the initial position, Sente to move. Format: see README.md.\n")
            f.write("\n".join(perft_lines + depth4) + "\n")
        print("perft.txt: " + ", ".join("perft %d = %d" % (d, counts[d]) for d in sorted(counts))
              + "; recounted in Python: depths %s" % verified)

        # positions from games
        rng = random.Random(args.seed)
        jobs = []
        gi = 0
        for count, plies, every in GAME_PLAN:
            for _ in range(count):
                gi += 1
                jobs.append((gi, plies, every, rng.randrange(1 << 30)))
        game_items = [it for res in pool.map(play_game, jobs) for it in res]
        # random placements
        random_items = []
        for count, pieces, notations in RANDOM_PLAN:
            for k in range(count):
                tag = "special" if notations else "all"
                random_items.append(("random-%s-%03d-%02d" % (tag, pieces, k + 1),
                                     cc.random_placement(rng, pieces, notations)))
        groups = []
        for prefix, items in (("positions-games", game_items), ("positions-random", random_items)):
            for k in range(0, len(items), PER_FILE):
                groups.append(("%s-%02d" % (prefix, k // PER_FILE + 1), items[k:k + PER_FILE]))
        totals = {"positions-games": [0, 0, 0, 0, 0], "positions-random": [0, 0, 0, 0, 0]}
        for name, stats, err in pool.map(write_group, groups, chunksize=1):
            if err:
                die("%s: %s" % (name, err))
            t = totals[name.rsplit("-", 1)[0]]
            t[0] += 1
            for j in range(4):
                t[j + 1] += stats[j]
        for prefix, t in totals.items():
            print("%s-*.txt.gz: %d files, %d positions, %d moves, %.0f MB of text, %.1f MB compressed"
                  % (prefix, t[0], t[1], t[2], t[3] / 1e6, t[4] / 1e6))
    return 0


if __name__ == "__main__":
    sys.exit(main())
