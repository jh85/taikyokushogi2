"""Game records of the worker (az/src/records.h): reading them, and what the trainer builds from them.

A game has a header, its plies and a pool. Everything the training proposal varies about the targets
is an argument here: which value of the search is used, lambda, what a cut episode ends with.
"""
import numpy as np

from . import lib

MAGIC = b"TKGAME01"

AGENT = np.dtype([("kind", "u1"), ("root_test", "u1"), ("sample_from_improved", "u1"), ("root_wins", "u1"), ("network", "<u4"),
                  ("m", "<u2"), ("n", "<u2"), ("fast_m", "<u2"), ("fast_n", "<u2"), ("full_prob", "<f4"), ("c_visit", "<f4"),
                  ("c_scale", "<f4"), ("gumbel_scale", "<f4"), ("prior_boost", "<f4"), ("material_blend", "<f4"),
                  ("material_scale", "<f4"), ("root_prior_temp", "<f4")])
HEADER = np.dtype([("size", "<u4"), ("ply_count", "<u4"), ("pool_bytes", "<u4"), ("seed", "<u8"), ("job", "<u4"),
                   ("archive_id", "<u4"), ("start_kind", "u1"), ("sente_agent", "u1"), ("end", "u1"), ("winner", "i1"),
                   ("start_ply", "<u4"), ("horizon", "<u4"), ("move_limit", "<u4"), ("start_since_irreversible", "<u2"),
                   ("flags", "u1"), ("last_known", "u1"), ("last_ncap", "u1"), ("flags2", "u1"), ("last_from", "<u2"),
                   ("last_to", "<u2"), ("last_captured", "<u2", (36,)), ("agent", AGENT, (2,)), ("start_sfen_bytes", "<u2"),
                   ("final_sfen_bytes", "<u2")])
PLY = np.dtype([("from", "<u2"), ("to", "<u2"), ("mid", "<u2", (3,)), ("n_land", "u1"), ("promote", "u1"), ("ncap", "u1"),
                ("kind", "u1"), ("flags", "u1"), ("sorted", "<u2"), ("engine_index", "<u2"), ("legal", "<u2"),
                ("raw", "<f2", (3,)), ("played", "<f2", (3,)), ("mix", "<f2", (3,)), ("pool", "<u4")])
DETAIL = np.dtype([("visited", "<u2"), ("unsafe", "<u2"), ("root_tested", "u1"), ("root_fired", "u1")])
VISIT = np.dtype([("move", "<u2"), ("visits", "<u2"), ("q", "<f2", (3,)), ("proven_loss", "u1"), ("reserved", "u1")])

# header["end"]
END_NAMES = ["none", "royals", "repetition", "mutual-perpetual", "perpetual-check", "no-move", "move-limit", "truncated", "bare-royals"]
END_ROYALS, END_MOVE_LIMIT, END_TRUNCATED, END_BARE_ROYALS = 1, 6, 7, 8
# header["flags"]
GAME_BARE_ROYALS_END, GAME_FAST_DETAIL, GAME_FINAL_SEARCH = 1, 2, 4
# an agent searched with the bonus for the nearer win; the detail of a search ends with the nearness and
# the bonus of the moves it looked at (Game.near)
GAME_NEAR_BONUS, GAME_NEAR_DETAIL = 8, 16
# an agent searched with repetition in the tree: the claim of a fourth occurrence; a position seen before counts as its fourth
GAME_REPETITION_CLAIM, GAME_REPETITION_SEEN = 32, 64
# header["flags2"]: the opening of an episode from the initial position was played with other noise, or its first
# plies drawn from the prior (their plies have PLY_OPENING); an agent searched with a cost of the draw by repetition
GAME2_OPEN_NOISE, GAME2_OPEN_PRIOR, GAME2_REPETITION_COST = 1, 2, 4
# ply["kind"]: the RootKind of a search, or an engine player's move
KIND_SEARCHED, KIND_WIN1, KIND_WIN3, KIND_ALL_LOSE, KIND_NO_MOVE, KIND_ENGINE = 0, 1, 2, 3, 4, 16
# ply["flags"]
PLY_FULL, PLY_DETAIL, PLY_NO_MOVE, PLY_OPENING = 1, 2, 4, 8
PLY_COULD_REPEAT = 32   # a measurement (tk-az play --mark-repetition): the mover had a move that completes a fourth occurrence
NOT_KNOWN = 0xFFFF      # ply["sorted"] of an engine player's move


def check_sizes(encoder):
    """The library and this file must agree about the records."""
    sizes = [encoder.c.tkaz_info(i) for i in range(7, 12)]
    mine = [HEADER.itemsize, AGENT.itemsize, PLY.itemsize, DETAIL.itemsize, VISIT.itemsize]
    if sizes != mine:
        raise RuntimeError("the library and tkaz/records.py disagree about the game records: %s, %s" % (sizes, mine))


class Game:
    def __init__(self, raw):
        self.raw = raw                                  # the bytes of the record, for Encoder.replay
        self.offset = None
        self.header = np.frombuffer(raw, HEADER, 1)[0]
        h = self.header
        at = HEADER.itemsize
        self.start_sfen = raw[at:at + int(h["start_sfen_bytes"])].decode()
        at += int(h["start_sfen_bytes"])
        self.final_sfen = raw[at:at + int(h["final_sfen_bytes"])].decode()
        at = int(h["size"])
        self.plies = np.frombuffer(raw, PLY, int(h["ply_count"]), at)
        at += PLY.itemsize * int(h["ply_count"])
        self.pool = raw[at:]
        if len(self.pool) != int(h["pool_bytes"]):
            raise ValueError("the sizes of a game record do not agree")

    @property
    def moves(self):
        """Plies played: the ply records less a last one without a move (the search of the last position)."""
        n = len(self.plies)
        return n - 1 if n and self.plies[-1]["flags"] & PLY_NO_MOVE else n

    def detail(self, ply):
        """(logits of the legal moves in sorted order, the moves the search looked at as VISIT records,
        the DETAIL header), or None if the ply has no detail. -inf: a move without prior."""
        p = self.plies[ply]
        if not p["flags"] & PLY_DETAIL:
            return None
        at = int(p["pool"]) + 2 * int(p["ncap"])
        d = np.frombuffer(self.pool, DETAIL, 1, at)[0]
        at += DETAIL.itemsize
        logits = np.frombuffer(self.pool, "<f2", int(p["legal"]), at).astype(np.float32)
        at += 2 * int(p["legal"])
        return logits, np.frombuffer(self.pool, VISIT, int(d["visited"]), at), d

    def near(self, ply):
        """Of a game played with the bonus for the nearer win (GAME_NEAR_DETAIL): for the moves the search
        looked at, in the order of detail(): (the nearness of a win after the move, NaN where the position has
        none; the bonus the move's value had at its last ranking). None if the ply has no detail or the game
        was played without."""
        p = self.plies[ply]
        if not (p["flags"] & PLY_DETAIL and int(self.header["flags"]) & GAME_NEAR_DETAIL):
            return None
        at = int(p["pool"]) + 2 * int(p["ncap"])
        d = np.frombuffer(self.pool, DETAIL, 1, at)[0]
        at += DETAIL.itemsize + 2 * int(p["legal"]) + VISIT.itemsize * int(d["visited"])
        x = np.frombuffer(self.pool, "<f2", 2 * int(d["visited"]), at).astype(np.float32).reshape(-1, 2)
        return x[:, 0], x[:, 1]

    def captured(self, ply):
        """The squares the move of a ply emptied (engine squares)."""
        p = self.plies[ply]
        return np.frombuffer(self.pool, "<u2", int(p["ncap"]), int(p["pool"]))


def read_games(path):
    """The games of a record file, one after the other. game.offset is where its record starts in the file."""
    with open(path, "rb") as f:
        if f.read(8) != MAGIC:
            raise ValueError("%s is not a game record file" % path)
        while True:
            offset = f.tell()
            head = f.read(4)
            if not head:
                return
            size = int.from_bytes(head, "little")
            raw = f.read(size)
            if len(head) != 4 or len(raw) != size:
                raise ValueError("%s: a game record is cut short" % path)
            game = Game(raw)
            game.offset = offset
            yield game


def read_game_at(path, offset):
    """The game whose record starts at `offset` (Game.offset)."""
    with open(path, "rb") as f:
        f.seek(offset)
        head = f.read(4)
        size = int.from_bytes(head, "little")
        raw = f.read(size)
        if len(head) != 4 or len(raw) != size:
            raise ValueError("%s: no game record at %d" % (path, offset))
        game = Game(raw)
        game.offset = offset
        return game


def improved_policy(logits, raw, visited, c_visit=50.0, c_scale=1.0):
    """The policy target of a searched position (design 6.3), from what the record keeps.

    logits: of the legal moves (-inf: no prior); raw: the network's value W/D/L; visited: VISIT records.
    Returns (pi, v_mix). A move the search visited gets logit + sigma(its value); a move it did not
    visit gets logit + sigma(v_mix); a move the root test removed gets nothing.
    sigma(q) = (c_visit + most visits of a move) * c_scale * (q + 1) / 2, q = W - L.
    """
    logits = np.asarray(logits, np.float64)
    raw = np.asarray(raw, np.float64)
    finite = np.isfinite(logits)
    prior = np.where(finite, np.exp(logits - logits[finite].max()), 0.0)
    prior /= prior.sum()
    seen = visited[visited["visits"] > 0]
    mix = raw
    most = 0
    if len(seen):
        move, visits, q = seen["move"].astype(np.int64), seen["visits"].astype(np.float64), seen["q"].astype(np.float64)
        most = visits.max()
        weight = prior[move]
        if weight.sum() > 0:
            mix = (raw + visits.sum() / weight.sum() * (weight[:, None] * q).sum(0)) / (1 + visits.sum())
    scale = (c_visit + most) * c_scale
    x = logits + scale * (mix[0] - mix[2] + 1) / 2
    if len(seen):
        x[move] = logits[move] + scale * (q[:, 0] - q[:, 2] + 1) / 2
    x[visited["move"][visited["proven_loss"] != 0].astype(np.int64)] = -np.inf
    pi = np.where(np.isfinite(x), np.exp(x - x[np.isfinite(x)].max()), 0.0)
    return (pi / pi.sum()).astype(np.float32), mix.astype(np.float32)


def value_targets(game, lam, source="mix", cut_average=0, bare_royals=None):
    """The value target of every position of an episode, as W/D/L for its mover: the lambda-return
    over the search's values, ending in the result of the game or, in a cut episode, in a value.

    With V[t] the search's value of position t (`source`: "mix", "played" or "raw") and E what the
    episode ends with,
        G[T - 1] = E,    G[t] = (1 - lam) * V[t + 1] + lam * G[t + 1]
    all turned to the mover of position t. lam = 1 gives E everywhere. A position without a search
    value (an engine player's move) passes G on unchanged. A proven root (a forced win, or every move
    loses) has its exact value as V.
    E: the winner; a draw if the game ended without one by the rules or by the move limit. For a
    truncated episode: the mean of the values of its last `cut_average` plies and of the search of its
    last position, turned to one view (cut_average = 0: that search alone; without it, the plies alone).
    For an episode stopped at bare royals (a training option, not a rule): the winner by the
    bare-royal table, which the record keeps, or `bare_royals` (W/D/L for Sente) if that is given.
    Returns (targets [moves, 3], boot [moves]): boot[t] is the weight in G[t] of an E that is a value
    and not a result (0 for a finished game).
    """
    h, plies, moves = game.header, game.plies, game.moves
    if moves == 0:
        return np.zeros((0, 3), np.float32), np.zeros(0, np.float32)
    has = plies["kind"] != KIND_ENGINE
    v = plies[source].astype(np.float64)                       # for the mover of each ply
    sente_first = game.start_sfen.split()[1] == "b"
    mover_is_sente = (np.arange(len(plies)) % 2 == 0) == sente_first
    v_sente = np.where(mover_is_sente[:, None], v, v[:, ::-1])
    end, winner = int(h["end"]), int(h["winner"])
    by_winner = np.array([1.0, 0.0, 0.0]) if winner == 0 else np.array([0.0, 0.0, 1.0]) if winner == 1 else np.array([0.0, 1.0, 0.0])
    boot_end = 0.0
    if end == END_TRUNCATED:
        with_value = np.nonzero(has)[0]
        final = len(plies) > moves
        take = with_value[with_value < moves][-cut_average:] if cut_average > 0 else with_value[:0]
        if final:
            take = np.append(take, moves)
        if len(take) == 0:
            take = with_value[-1:]
        e = v_sente[take].mean(0) if len(take) else np.array([0.0, 1.0, 0.0])
        boot_end = 1.0
    elif end == END_BARE_ROYALS and bare_royals is not None:
        e = np.asarray(bare_royals, np.float64)
    else:
        e = by_winner
    g = np.zeros((moves, 3))
    boot = np.zeros(moves)
    g[moves - 1], boot[moves - 1] = e, boot_end
    for t in range(moves - 2, -1, -1):
        if has[t + 1]:
            g[t] = (1 - lam) * v_sente[t + 1] + lam * g[t + 1]
            boot[t] = lam * boot[t + 1]
        else:
            g[t], boot[t] = g[t + 1], boot[t + 1]
    out = np.where(mover_is_sente[:moves, None], g, g[:, ::-1])
    return out.astype(np.float32), boot.astype(np.float32)
