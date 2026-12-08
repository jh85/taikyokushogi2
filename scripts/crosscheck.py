#!/usr/bin/env python3
"""Cross-check the Lean model against an independent implementation.

This file implements the rules of taikyoku_spec_en.md a second time, in Python,
directly from taikyoku_pieces.json. It shares no code and no generated data
with the Lean model, and where the two could have been written alike it is
written differently on purpose:

  * forced promotion (spec 4) is decided by generating the moves of the piece
    alone on the board, with no shortcut;
  * "the same move" (spec 7.5) is decided by comparing the boards that two
    moves produce, square by square, not by a key computed from the move.

Run as a program, it plays pseudo-random games from the initial position and
scatters random pieces over the board, and for every sampled position compares
with the Lean executable, as text in the format of golden/README.md,

  * the legal moves in canonical form, the squares each one captures, whether
    it promotes, whether it ends the game, and the position after it;
  * which side is in check;
  * every other valid move string with the canonical string it stands for.

Usage (from the project root, after `lake build taikyoku`):
    python3 scripts/crosscheck.py [--games N] [--plies N] [--every N] [--scatter N] [--seed N]

Exit status 0 if every position agrees.

Other scripts import this file for the rules (`make_golden.py`,
`find_stalemate_game.py`).
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 36
ZONE = 11
RANKS = [chr(97 + i) for i in range(26)] + [chr(97 + i) * 2 for i in range(10)]
RANK_OF = {name: i + 1 for i, name in enumerate(RANKS)}

# owner-frame vectors (right, forward)
VEC = {"F": (0, 1), "B": (0, -1), "L": (-1, 0), "R": (1, 0),
       "FL": (-1, 1), "FR": (1, 1), "BL": (-1, -1), "BR": (1, -1)}

with open(os.path.join(ROOT, "taikyoku_pieces.json"), encoding="utf-8") as f:
    DATA = json.load(f)
KINDS = DATA["kinds"]
BY_SFEN = {v["sfen"]: v for v in KINDS.values() if v["sfen"]}
SPECIAL = DATA["special"]
TIER = {n: int(t) for t, ns in SPECIAL["range_capture_ranks"].items() for n in ns}
ROYALS = set(SPECIAL["royals"])
FE_OTHER = [[int(ch) for ch in q] for q in SPECIAL["free_eagle"]["F_B_L_R_BL_BR"]]
FE_DIAG = [[int(ch) for ch in q] for q in SPECIAL["free_eagle"]["FL_FR"]]
# conventions of the structured move, as the JSON's notes give them
_m = re.search(r"maximum distance, (\d+) meaning unlimited", DATA["notes"]["move_structure"])
UNLIMITED = int(_m.group(1))
_m = re.search(r"`(\w+)` \(landing sequences;.*? or `(\w+)` \(the Wooden dove", DATA["notes"]["move_structure"])
SPECIAL_FREE_EAGLE, SPECIAL_WOODEN_DOVE = _m.group(1), _m.group(2)


def sq_name(sq):
    return "%d%s" % (sq[0], RANKS[sq[1] - 1])


def parse_square(name):
    m = re.fullmatch(r"(\d+)([a-z]+)", name)
    if not m or m.group(2) not in RANK_OF:
        raise ValueError("bad square %r" % name)
    return (int(m.group(1)), RANK_OF[m.group(2)])


class Piece:
    __slots__ = ("side", "code", "prom")

    def __init__(self, side, code, prom):
        self.side, self.code, self.prom = side, code, prom

    @property
    def notation(self):
        return ("+" if self.prom else "") + self.code

    @property
    def kind(self):
        k = BY_SFEN[self.code]
        return KINDS[k["promotes_to"]] if self.prom else k

    @property
    def tier(self):
        return TIER.get(self.notation, 0)

    @property
    def royal(self):
        return self.notation in ROYALS

    @property
    def can_promote(self):
        return (not self.prom) and BY_SFEN[self.code]["promotes_to"] is not None

    def token(self):
        c = self.code if self.side == "b" else self.code.lower()
        return ("+" if self.prom else "") + c


def piece_of_token(tok):
    prom = tok.startswith("+")
    body = tok[1:] if prom else tok
    if len(body) != 2 or not body.isalpha() or not (body.isupper() or body.islower()):
        raise ValueError("bad piece %r" % tok)
    code = body.upper()
    if code not in BY_SFEN:
        raise ValueError("unknown code %r" % tok)
    if prom and BY_SFEN[code]["promotes_to"] is None:
        raise ValueError("%s cannot promote" % tok)
    return Piece("b" if body.isupper() else "w", code, prom)


def parse_board(board_s):
    """The board field of an SFEN (spec 7.1), syntax only."""
    board = {}
    rows = board_s.split("/")
    if len(rows) != N:
        raise ValueError("expected %d ranks" % N)
    for r, row in enumerate(rows, start=1):
        f = N
        for tok in re.findall(r"\d+|\+?[A-Za-z]{2}|.", row):
            if tok.isdigit():
                if tok.startswith("0"):
                    raise ValueError("leading zero in an empty-square count")
                f -= int(tok)
            else:
                if f < 1:
                    raise ValueError("rank %s is too long" % RANKS[r - 1])
                board[(f, r)] = piece_of_token(tok)
                f -= 1
        if f != 0:
            raise ValueError("rank %s does not have %d squares" % (RANKS[r - 1], N))
    return board


def parse_sfen(text):
    """Board and side to move, without the validity rules of spec 7.3."""
    fields = text.split()
    return parse_board(fields[0]), fields[1]


def load_sfen(text):
    """Board and side to move with the errors of spec 7.3; raises ValueError."""
    fields = text.split()
    if len(fields) != 4:
        raise ValueError("expected 4 fields")
    board = parse_board(fields[0])
    if fields[1] not in ("b", "w"):
        raise ValueError("bad side to move")
    for sq, p in board.items():
        if must_promote(p, sq):
            raise ValueError("%s on %s: promotion is forced on this square" % (p.token(), sq_name(sq)))
    for side in "bw":
        if royal_count(board, side) == 0:
            raise ValueError("a side has no royal")
    return board, fields[1]


def row_string(board, r):
    out, run = [], 0
    for f in range(N, 0, -1):
        p = board.get((f, r))
        if p is None:
            run += 1
        else:
            if run:
                out.append(str(run))
            run = 0
            out.append(p.token())
    if run:
        out.append(str(run))
    return "".join(out)


def to_sfen(board, turn, ply):
    return "%s %s - %d" % ("/".join(row_string(board, r) for r in range(1, N + 1)), turn, ply)


def on_board(sq):
    return 1 <= sq[0] <= N and 1 <= sq[1] <= N


def delta(side, v):
    """Board delta (dfile, drank) of the owner-frame vector v = (right, forward)."""
    return (-v[0], -v[1]) if side == "b" else (v[0], v[1])


def step(sq, d, k=1):
    return (sq[0] + d[0] * k, sq[1] + d[1] * k)


def in_zone(side, sq):
    return sq[1] <= ZONE if side == "b" else sq[1] > N - ZONE


def other(side):
    return "w" if side == "b" else "b"


def raw_moves(board, src):
    """Every way the piece on src can move: set of (landings tuple, captured frozenset)."""
    p = board[src]
    side = p.side
    mv = p.kind["move"]
    raw = set()

    def friend(sq):
        q = board.get(sq)
        return q is not None and q.side == side

    def enemy(sq):
        q = board.get(sq)
        return q is not None and q.side != side

    def add(landings, captured):
        raw.add((tuple(landings), frozenset(captured)))

    def simple(sq):
        add([sq], [sq] if enemy(sq) else [])

    def slide_from(origin, d, limit):
        cur = origin
        n = 0
        while n < limit:
            cur = step(cur, d)
            n += 1
            if not on_board(cur) or friend(cur):
                return
            simple(cur)
            if enemy(cur):
                return

    # slides
    for name, dist in mv["slides"].items():
        slide_from(src, delta(side, VEC[name]), N if dist == UNLIMITED else dist)
    # leaps
    for x, y in mv["leaps"]:
        t = step(src, delta(side, (x, y)))
        if on_board(t) and not friend(t):
            simple(t)
    # flying slides
    for names, limit in ((mv["fly"], None), (mv["jump3"], 3)):
        for name in names:
            d = delta(side, VEC[name])
            cur = step(src, d)
            jumped = 0
            while on_board(cur):
                if board.get(cur) is None:
                    simple(cur)
                else:
                    if enemy(cur):
                        simple(cur)
                    if limit is not None and jumped >= limit:
                        break
                    jumped += 1
                cur = step(cur, d)
    # range capture
    for name in mv["rangecap"]:
        d = delta(side, VEC[name])
        cur = step(src, d)
        jumped = []
        while on_board(cur):
            q = board.get(cur)
            if q is None:
                add([cur], jumped)
            elif q.tier < p.tier:
                if q.side != side:
                    add([cur], jumped + [cur])
                jumped = jumped + [cur]
            else:
                if q.side != side and not jumped:
                    add([cur], [cur])
                break
            cur = step(cur, d)
    # hook move
    for name in mv["hook"]:
        d = delta(side, VEC[name])
        cur = step(src, d)
        while on_board(cur) and not friend(cur):
            simple(cur)
            if enemy(cur):
                break
            for d2 in ((-d[1], d[0]), (d[1], -d[0])):
                slide_from(cur, d2, N)
            cur = step(cur, d)
    # lion move: two king steps (which include the single steps and, through an
    # empty or enemy first square, more), and the direct leap to the 16 squares
    if mv["lion"]:
        ring1 = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if (a, b) != (0, 0)]
        ring2 = [(a, b) for a in range(-2, 3) for b in range(-2, 3) if max(abs(a), abs(b)) == 2]
        for v in ring1 + ring2:
            t = step(src, v)
            if on_board(t) and not friend(t):
                simple(t)
        for v in ring1:
            a = step(src, v)
            if not on_board(a) or friend(a):
                continue
            first = [a] if enemy(a) else []
            for w in ring1:
                b2 = step(a, w)
                if b2 == src:
                    add([a, b2], first)
                elif on_board(b2) and not friend(b2):
                    add([a, b2], first + ([b2] if enemy(b2) else []))
    # Wooden dove
    if mv["special"] == SPECIAL_WOODEN_DOVE:
        for name in ("FL", "FR", "BL", "BR"):
            d = delta(side, VEC[name])
            third = step(src, d, 3)
            if on_board(third) and board.get(third) is None:
                slide_from(third, d, 2)
    # Free eagle
    if mv["special"] == SPECIAL_FREE_EAGLE:
        for name, v in VEC.items():
            d = delta(side, v)
            for seq in (FE_DIAG if name in ("FL", "FR") else FE_OTHER):
                squares = [step(src, d, k) for k in seq]
                if all(sq == src or (on_board(sq) and not friend(sq)) for sq in squares):
                    add(squares, [sq for sq in squares if sq != src and enemy(sq)])
    return raw


_MOBILE = {}


def must_promote(p, sq):
    """Spec 4: an unpromoted piece must promote if it would have no move from
    its destination square on an empty board."""
    if p.prom:
        return False
    key = (p.side, p.code, sq)
    if key not in _MOBILE:
        _MOBILE[key] = len(raw_moves({sq: p}, sq)) > 0
    return not _MOBILE[key]


def piece_moves(board, src, opp_royals):
    """All valid moves of the piece on src: set of (landings, captured, promote)."""
    p = board[src]
    side = p.side
    out = set()
    for landings, captured in raw_moves(board, src):
        # the game ends the moment the last royal is captured: a longer sequence is not a move
        cut = False
        if opp_royals and len(landings) > 1:
            for k in range(1, len(landings)):
                got = {sq for sq in landings[:k] if sq != src and sq in board and board[sq].side != side}
                if opp_royals <= got:
                    cut = True
                    break
        if cut:
            continue
        eligible = p.can_promote and any(in_zone(side, sq) for sq in (src,) + landings)
        if eligible:
            if not must_promote(p, landings[-1]):
                out.add((landings, captured, False))
            out.add((landings, captured, True))
        else:
            out.add((landings, captured, False))
    return out


def valid_moves(board, turn):
    """Every valid move (src, landings, captured, promote): one per valid move string."""
    opp_royals = {sq for sq, q in board.items() if q.side != turn and q.royal}
    moves = []
    for src, p in list(board.items()):
        if p.side == turn:
            for landings, captured, prom in piece_moves(board, src, opp_royals):
                moves.append((src, landings, captured, prom))
    return moves


def move_string(m):
    src, landings, _captured, prom = m
    return sq_name(src) + "".join(sq_name(s) for s in landings) + ("+" if prom else "")


def apply(board, m):
    src, landings, captured, prom = m
    b = dict(board)
    p = b.pop(src)
    for sq in captured:
        b.pop(sq, None)
    b[landings[-1]] = Piece(p.side, p.code, p.prom or prom)
    return b


def difference(board, m):
    """The squares on which the board after m differs from the board before,
    with their new content. Two moves of one position lead to the same position
    exactly if this is the same for both (the side to move always changes)."""
    after = apply(board, m)
    src, landings, captured, _prom = m
    diff = []
    for sq in set(captured) | {src, landings[-1]}:
        old = board.get(sq)
        new = after.get(sq)
        old_t = old.token() if old is not None else None
        new_t = new.token() if new is not None else None
        if old_t != new_t:
            diff.append((sq, new_t))
    return frozenset(diff)


def canonical_classes(board, turn):
    """Spec 7.5: groups the valid moves by resulting position.
    Returns (canonical moves, {valid string: canonical move})."""
    classes = {}
    for m in valid_moves(board, turn):
        classes.setdefault(difference(board, m), []).append(m)
    canon = []
    of_string = {}
    for members in classes.values():
        best = min(members, key=lambda m: (len(m[1]), move_string(m)))
        canon.append(best)
        for m in members:
            s = move_string(m)
            if s in of_string and of_string[s] != best:
                raise AssertionError("string %s denotes two different moves" % s)
            of_string[s] = best
    return canon, of_string


def legal_moves(board, turn):
    """The legal moves, each once, as its canonical representative."""
    return canonical_classes(board, turn)[0]


def royal_count(board, side):
    return sum(1 for q in board.values() if q.side == side and q.royal)


def in_check(board, side):
    """Spec 6: the opponent could capture all of side's royals with one move."""
    royals = {sq for sq, q in board.items() if q.side == side and q.royal}
    if not royals:
        return False
    return any(royals <= m[2] for m in valid_moves(board, other(side)))


def perft(board, turn, depth):
    if depth == 0:
        return 1
    if royal_count(board, "b") == 0 or royal_count(board, "w") == 0:
        return 0
    moves = legal_moves(board, turn)
    if depth == 1:
        return len(moves)
    return sum(perft(apply(board, m), other(turn), depth - 1) for m in moves)


# ------------------------------------------------------------------ games

class Game:
    """A game with its history, for the end conditions of spec 6."""

    def __init__(self, board, turn):
        self.board, self.turn = board, turn
        self.history = []  # (position key, mover, gave check)

    def key(self):
        return (to_sfen(self.board, self.turn, 0))

    def status(self):
        x = self.turn
        if royal_count(self.board, x) == 0:
            return "%s royals_captured" % wins(other(x))
        if royal_count(self.board, other(x)) == 0:
            return "%s royals_captured" % wins(x)
        k = self.key()
        earlier = [i for i, h in enumerate(self.history) if h[0] == k]
        if len(earlier) >= 3:
            cycle = self.history[earlier[0]:]
            allcheck = {s: all(h[2] for h in cycle if h[1] == s) for s in "bw"}
            if allcheck["b"] and not allcheck["w"]:
                return "gote_wins perpetual_check"
            if allcheck["w"] and not allcheck["b"]:
                return "sente_wins perpetual_check"
            return "draw repetition"
        if not valid_moves(self.board, x):
            return "%s no_legal_move" % wins(other(x))
        return "ongoing"

    def read(self, s):
        """The canonical move a string denotes, or None."""
        return canonical_classes(self.board, self.turn)[1].get(s)

    def play(self, m):
        k = self.key()
        mover = self.turn
        self.board = apply(self.board, m)
        self.turn = other(mover)
        self.history.append((k, mover, in_check(self.board, self.turn)))


def wins(side):
    return "sente_wins" if side == "b" else "gote_wins"


# ------------------------------------------------------------------ text format (golden/README.md)

def golden_block(line):
    """The block that `taikyoku golden` prints for one SFEN line."""
    line = line.strip()
    try:
        board, turn = load_sfen(line)
    except ValueError:
        return ["sfen " + line, "error"]
    fields = line.split()
    n = int(fields[3]) if fields[3].isdigit() else 1
    rows = [row_string(board, r) for r in range(1, N + 1)]
    nxt = other(turn)
    out = []
    for m in sorted(legal_moves(board, turn), key=move_string):
        after = apply(board, m)
        new_rows = list(rows)
        for r in {sq[1] for sq in m[2]} | {m[0][1], m[1][-1][1]}:
            new_rows[r - 1] = row_string(after, r)
        over = royal_count(after, nxt) == 0
        caps = ",".join(sorted(sq_name(s) for s in m[2])) or "-"
        out.append("%s %d %s %d %s %s - %d" % (move_string(m), 1 if m[3] else 0, caps, 1 if over else 0,
                                               "/".join(new_rows), nxt, n + 1))
    return ["sfen " + line,
            "check %d %d" % (in_check(board, "b"), in_check(board, "w")),
            "moves %d" % len(out)] + out


def strings_block(line):
    """The block that `taikyoku strings` prints for one SFEN line."""
    line = line.strip()
    try:
        board, turn = load_sfen(line)
    except ValueError:
        return ["sfen " + line, "error"]
    _canon, of_string = canonical_classes(board, turn)
    pairs = sorted("alias %s %s" % (s, move_string(c)) for s, c in of_string.items() if s != move_string(c))
    return ["sfen " + line, "aliases %d" % len(pairs)] + pairs


def game_block(lines):
    """The block that `taikyoku game` prints for an SFEN line followed by move strings."""
    sfen = lines[0].strip()
    try:
        board, turn = load_sfen(sfen)
    except ValueError:
        return ["start " + sfen, "error"]
    fields = sfen.split()
    n0 = int(fields[3]) if fields[3].isdigit() else 1
    g = Game(board, turn)
    out = ["start " + sfen, "status " + g.status()]
    for k, s in enumerate(lines[1:], start=1):
        s = s.strip()
        if g.status() != "ongoing":
            out.append("ply %d %s game_over" % (k, s))
            break
        m = g.read(s)
        if m is None:
            out.append("ply %d %s illegal" % (k, s))
            break
        g.play(m)
        out.append("ply %d %s %s %d %s" % (k, s, move_string(m), 1 if g.history[-1][2] else 0, g.status()))
    out.append("final " + to_sfen(g.board, g.turn, n0 + len(g.history)))
    return out


def run_lean(exe, command, lines, extra=()):
    """Run the Lean executable on a temporary file holding `lines`."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        for ln in lines:
            tf.write(ln + "\n")
        path = tf.name
    try:
        res = subprocess.run([exe, command, path] + list(extra), capture_output=True, text=True, check=True)
    finally:
        os.unlink(path)
    return res.stdout.split("\n")


def split_blocks(lines, first_word):
    """Split output lines into blocks that start with a line `first_word ...`."""
    blocks = []
    for ln in lines:
        if ln.startswith(first_word + " "):
            blocks.append([ln])
        elif ln.strip() and blocks:
            blocks[-1].append(ln)
    return blocks


def same_block(lean, mine):
    """Equal, except that the text of an error message is the Lean model's own."""
    if len(mine) == 2 and mine[1] == "error":
        return len(lean) == 2 and lean[0] == mine[0] and lean[1].startswith("error")
    return lean == mine


# ------------------------------------------------------------------ sampling

def random_game_positions(rng, start, plies, every):
    """SFENs sampled from one pseudo-random game."""
    board, turn = parse_sfen(start)
    out = []
    for ply in range(plies):
        moves = legal_moves(board, turn)
        if ply % every == 0 or not moves:
            out.append(to_sfen(board, turn, ply + 1))
        if not moves:
            break
        # A mix of styles so that the games reach varied positions: mostly
        # uniform over moves, sometimes uniform over pieces, sometimes a capture.
        r = rng.random()
        if r < 0.25:
            caps = [m for m in moves if m[2]]
            m = rng.choice(caps or moves)
        elif r < 0.6:
            srcs = sorted({m[0] for m in moves})
            s0 = rng.choice(srcs)
            m = rng.choice([m for m in moves if m[0] == s0])
        else:
            m = rng.choice(moves)
        board = apply(board, m)
        turn = other(turn)
        if royal_count(board, turn) == 0:
            break
    return out


NOTATIONS = [(c, False) for c in BY_SFEN] + [(c, True) for c, v in BY_SFEN.items() if v["promotes_to"]]


def random_placement(rng, count, notations=None):
    """An SFEN with a King of each side and up to `count` random pieces of
    either side, drawn from `notations` (default: all 404)."""
    notations = notations or NOTATIONS
    board = {}
    for side in "bw":
        while True:
            sq = (rng.randint(1, N), rng.randint(1, N))
            if sq not in board:
                board[sq] = Piece(side, "KI", False)
                break
    for _ in range(count):
        code, prom = rng.choice(notations)
        p = Piece(rng.choice("bw"), code, prom)
        sq = (rng.randint(1, N), rng.randint(1, N))
        if sq in board or must_promote(p, sq):
            continue
        board[sq] = p
    return to_sfen(board, rng.choice("bw"), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=8)
    ap.add_argument("--plies", type=int, default=240)
    ap.add_argument("--every", type=int, default=4)
    ap.add_argument("--scatter", type=int, default=300, help="number of random scattered positions")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--exe", default=os.path.join(ROOT, ".lake", "build", "bin", "taikyoku"))
    args = ap.parse_args()

    with open(os.path.join(ROOT, "taikyoku_startpos.sfen"), encoding="utf-8") as f:
        start = f.read().strip()
    rng = random.Random(args.seed)
    sfens = []
    for _ in range(args.games):
        sfens += random_game_positions(rng, start, args.plies, args.every)
    for _ in range(args.scatter):
        sfens.append(random_placement(rng, rng.choice([12, 40, 120, 300, 600])))

    bad = 0
    moves = aliases = 0
    lean_golden = split_blocks(run_lean(args.exe, "golden", sfens), "sfen")
    lean_strings = split_blocks(run_lean(args.exe, "strings", sfens), "sfen")
    for i, sfen in enumerate(sfens):
        mine_g = golden_block(sfen)
        mine_s = strings_block(sfen)
        moves += max(len(mine_g) - 3, 0)
        aliases += max(len(mine_s) - 2, 0)
        lg = lean_golden[i] if i < len(lean_golden) else None
        ls = lean_strings[i] if i < len(lean_strings) else None
        if lg is None or ls is None or not same_block(lg, mine_g) or not same_block(ls, mine_s):
            bad += 1
            if bad <= 5:
                print("MISMATCH in sample %d: %s" % (i, sfen))
                for name, a, b in (("golden", lg, mine_g), ("strings", ls, mine_s)):
                    sa, sb = set(a or []), set(b)
                    print("  %s, only Lean  : %s" % (name, [x[:70] for x in sorted(sa - sb)[:6]]))
                    print("  %s, only Python: %s" % (name, [x[:70] for x in sorted(sb - sa)[:6]]))
    print("positions compared: %d, moves compared: %d, other valid strings compared: %d, "
          "mismatching positions: %d" % (len(sfens), moves, aliases, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
