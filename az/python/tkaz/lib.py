"""The C++ encoder, through ctypes (az/src/capi.cpp, built as az/build/libtkaz_c.so).

TKAZ_BUILD in the environment names another build folder than az/build, for the library and for tk-az."""
import ctypes
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
BUILD = os.environ.get("TKAZ_BUILD") or os.path.join(ROOT, "az", "build")
PIECE_VALUES = os.path.join(ROOT, "az", "data", "piece_values.tsv")


def last_royal_surplus(path=None):
    """What the piece values add to a royal when it is its side's last one: the value of a last royal
    less the value of a royal while another stands. The baseline player counts a last royal at ten
    times the other; a predictor of the result from material must not (see material_for_prediction)."""
    royal = last = None
    for line in open(path or PIECE_VALUES):
        f = line.rstrip("\n").split("\t")
        if f[0] == "last_royal":
            last = float(f[1])
        elif len(f) > 4 and f[4] == "royal":
            if royal is not None and float(f[1]) != royal:
                raise RuntimeError("the royals have different values: the correction for the last royal needs the kind")
            royal = float(f[1])
    if royal is None or last is None:
        raise RuntimeError("no royal values in " + (path or PIECE_VALUES))
    return last - royal


def material_for_prediction(material, royals, surplus):
    """Material of a side as a predictor of the result: the sum of the piece values with every royal at
    the value it has while another stands. `material` is the sum as the engine's values give it, with a
    side's last royal at its higher value: with that sum the side that has lost a royal looks far ahead."""
    return material - np.where(np.asarray(royals) == 1, surplus, 0.0)
NSQ = 1296
NNOT = 404
NO_SQUARE = NSQ            # start and end of a move that returns to its start without promoting

FLAG_PROMOTE, FLAG_RETURNING, FLAG_PASS, FLAG_CHECK, FLAG_LANDINGS_SHIFT = 1, 2, 4, 8, 4

PLANES = ["threat_mover", "threat_opp", "cheap_mover", "cheap_opp", "reach_mover", "reach_opp", "def_mover",
          "def_value_mover", "def_opp", "def_value_opp", "last_from", "last_to", "last_captured", "value"]

# One record of a sample file: az/src/samples.h.
SAMPLE = np.dtype([
    ("board", "<u2", (NSQ,)), ("stm", "u1"), ("occurrences", "u1"), ("since_irreversible", "<u2"), ("ply", "<u4"),
    ("game", "<u4"), ("last_known", "u1"), ("last_ncap", "u1"), ("last_from", "<u2"), ("last_to", "<u2"),
    ("last_captured", "<u2", (36,)), ("result", "i1"), ("end_kind", "u1"), ("plies_to_end", "<u4"),
    ("mover_player", "u1"), ("stratum", "u1"), ("played", "<i2"), ("legal", "<u2"), ("win1", "u1"), ("win3", "u1"),
    ("win3_count", "u1"), ("reserved", "u1"), ("win3_moves", "<i2", (8,)), ("material", "<f4", (2,)),
    ("mover_loses_royal", "u1", (2,)), ("opp_loses_royal", "u1", (2,)), ("horizon_reached", "u1", (2,)),
    ("pad", "u1", (2,))])


# One ply of Encoder.scan: az/src/audit.h.
SCAN = np.dtype([("material", "<f4", (2,)), ("pieces", "<u2", (2,)), ("royals", "u1", (2,)), ("since_irreversible", "<u2"),
                 ("captures", "u1"), ("royals_taken", "u1"), ("promoted", "u1"), ("audit", "u1"), ("regret", "<f4"),
                 ("capture_margin", "<f4"),
                 ("by_rule", "u1"),        # where a royal is free: the root decides the position by rule (a win in 1 or 3)
                 ("reserved", "u1", (3,))])
(AUDIT_ROYAL_CAPTURABLE, AUDIT_ROYAL_FREE, AUDIT_TOOK_FREE, AUDIT_LEFT_ROYAL, AUDIT_COULD_KEEP, AUDIT_WINNING_CAPTURE,
 AUDIT_TOOK_WINNING, AUDIT_SCORED) = 1, 2, 4, 8, 16, 32, 64, 128
BARE_ROYAL_TABLE = os.path.join(ROOT, "engine", "data", "bare_royals.tkbr")
NOT_COVERED = 32767        # Encoder.bare_royals: the table does not cover the position


def read_samples(path):
    """The records of a sample file as a read-only memory map."""
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"TKSAMP01":
        raise ValueError("%s is not a sample file" % path)
    size = int.from_bytes(head[8:12], "little")
    count = int.from_bytes(head[16:24], "little")
    if size != SAMPLE.itemsize:
        raise ValueError("%s has records of %d bytes, this code reads %d" % (path, size, SAMPLE.itemsize))
    return np.memmap(path, dtype=SAMPLE, mode="r", offset=24, shape=(count,))


class Encoder:
    """Encodes batches of sample records. One instance per thread of Python; the C++ side uses `threads` threads."""

    def __init__(self, values=None, threads=1, library=None):
        library = library or os.path.join(BUILD, "libtkaz_c.so")
        values = values or os.path.join(ROOT, "az", "data", "piece_values.tsv")
        self.c = ctypes.CDLL(library)
        self.c.tkaz_error.restype = ctypes.c_char_p
        self.c.tkaz_batch_new.restype = ctypes.c_void_p
        self.c.tkaz_batch_free.argtypes = [ctypes.c_void_p]
        self.c.tkaz_batch_encode.restype = ctypes.c_long
        self.c.tkaz_batch_encode.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long, ctypes.c_long,
                                             ctypes.POINTER(ctypes.c_long)]
        self.c.tkaz_batch_fetch.argtypes = [ctypes.c_void_p] * 14
        self.c.tkaz_sample_from_sfen.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
        self.c.tkaz_baseline_best.restype = ctypes.c_long
        self.c.tkaz_baseline_best.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_long, ctypes.c_int, ctypes.c_void_p,
                                              ctypes.c_void_p, ctypes.c_long]
        self.c.tkaz_value_checksum.restype = ctypes.c_uint32
        self.c.tkaz_batch_pack.restype = ctypes.c_long
        self.c.tkaz_batch_pack.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_long]
        self.c.tkaz_replay.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_long, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        self.c.tkaz_sample_job.restype = ctypes.c_long
        self.c.tkaz_sample_job.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_uint32, ctypes.c_char_p, ctypes.c_long]
        self.c.tkaz_sample_after.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        self.c.tkaz_improved_policy.restype = None
        self.c.tkaz_improved_policy.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long, ctypes.c_float, ctypes.c_float,
                                                ctypes.c_void_p, ctypes.c_void_p]
        self.c.tkaz_scan.restype = ctypes.c_long
        self.c.tkaz_scan.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_long]
        self.c.tkaz_bare_royals.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_long, ctypes.c_long, ctypes.c_void_p]
        if self.c.tkaz_init(values.encode()) != 0:
            raise RuntimeError(self.c.tkaz_error().decode())
        self.tokens, self.desc, self.planes, self.globals, sample_size = (self.c.tkaz_info(i) for i in range(5))
        if sample_size != SAMPLE.itemsize or self.planes != len(PLANES) or self.c.tkaz_info(12) != SCAN.itemsize:
            raise RuntimeError("the library and tkaz/lib.py disagree about the formats")
        self.batch = self.c.tkaz_batch_new(threads)

    def __del__(self):
        if getattr(self, "batch", None):
            self.c.tkaz_batch_free(self.batch)
            self.batch = None

    def descriptor_table(self):
        out = np.zeros((self.tokens, self.desc), np.float32)
        self.c.tkaz_descriptor_table(out.ctypes.data_as(ctypes.c_void_p))
        return out

    def leap_offsets(self):
        out = np.zeros((self.c.tkaz_info(6), 2), np.int8)
        self.c.tkaz_leap_offsets(out.ctypes.data_as(ctypes.c_void_p))
        return out

    def value_table(self):
        """(value of every token, value of a side's last royal)."""
        out = np.zeros(self.tokens + 1, np.float32)
        self.c.tkaz_value_table(out.ctypes.data_as(ctypes.c_void_p))
        return out[:-1].copy(), float(out[-1])

    def promotion_table(self):
        """For every token, the token it promotes to (0: it cannot promote)."""
        out = np.zeros(self.tokens, np.int32)
        self.c.tkaz_promotion_table(out.ctypes.data_as(ctypes.c_void_p))
        return out

    def value_checksum(self):
        """The checksum of the piece values that the handshake of the server compares."""
        return int(self.c.tkaz_value_checksum())

    def pack_last(self, network_id=0):
        """The batch of the last encode() as a request frame, packed by the C++ code of the worker."""
        size = self.c.tkaz_batch_pack(self.batch, network_id, None, 0)
        out = np.empty(size, np.uint8)
        self.c.tkaz_batch_pack(self.batch, network_id, out.ctypes.data_as(ctypes.c_void_p), size)
        return out.tobytes()

    def replay(self, record, plies, royal_horizons=(16, 64), fate_horizon=16, verify=False):
        """Positions of a game record (its bytes, tkaz.records.Game.raw) before the plies asked for, ascending.
        Returns (samples, royal, fate): SAMPLE records for encode(); royal [n, 4]: a royal of the mover is
        captured within the two horizons, then of the opponent (0 no, 1 yes, 2 not known); fate [n, 1296]
        by engine square: 0 empty, 1 the piece is not captured within the horizon, 2 it is, 3 not known."""
        plies = np.ascontiguousarray(plies, np.uint32)
        n = len(plies)
        buf = np.frombuffer(record, np.uint8)
        samples = np.zeros(n, SAMPLE)
        royal = np.zeros((n, 4), np.uint8)
        fate = np.zeros((n, NSQ), np.uint8)
        p = lambda a: a.ctypes.data_as(ctypes.c_void_p)
        if self.c.tkaz_replay(p(buf), len(buf), p(plies), n, royal_horizons[0], royal_horizons[1], fate_horizon, int(verify),
                              p(samples), p(royal), p(fate)) != 0:
            raise ValueError(self.c.tkaz_error().decode())
        return samples, royal, fate

    def scan(self, record, moves, royal_audit=False, capture_every=0):
        """What a game record (its bytes) says about each of its `moves` plies, as SCAN records: material,
        pieces and royals of both sides before the move, what the move took, and, if asked for, the
        royal audit on every ply and the capture audit on every capture_every-th (az/src/audit.h)."""
        buf = np.frombuffer(record, np.uint8)
        out = np.zeros(moves, SCAN)
        n = self.c.tkaz_scan(buf.ctypes.data_as(ctypes.c_void_p), len(buf), int(royal_audit), int(capture_every),
                             out.ctypes.data_as(ctypes.c_void_p), moves)
        if n != moves:
            raise ValueError(self.c.tkaz_error().decode() if n < 0 else "the record has %d moves, not %d" % (n, moves))
        return out

    def bare_royals(self, samples, table=None):
        """The value of the bare-royal table for the positions of sample records, for the mover: 0 a draw,
        +n a win in n plies, -n a loss in n plies, NOT_COVERED where the table does not apply."""
        samples = np.ascontiguousarray(samples)
        out = np.zeros(len(samples), np.int16)
        if self.c.tkaz_bare_royals((table or BARE_ROYAL_TABLE).encode(), samples.ctypes.data_as(ctypes.c_void_p), len(samples),
                                   SAMPLE.itemsize, out.ctypes.data_as(ctypes.c_void_p)) != 0:
            raise ValueError(self.c.tkaz_error().decode())
        return out

    def job_line(self, sample, job_id, archive_id=0, start_kind=0, sente_agent=0, horizon=0):
        """The line of a job file (`tk-az play --jobs`) that starts an episode from the position of one
        sample record, with its ply counters and last move."""
        sample = np.ascontiguousarray(sample).reshape(1)
        buf = ctypes.create_string_buffer(8192)
        size = self.c.tkaz_sample_job(sample.ctypes.data_as(ctypes.c_void_p), job_id, archive_id, start_kind, sente_agent, horizon,
                                      buf, len(buf))
        if size >= len(buf):
            raise ValueError("the job line is too long")
        return buf.value.decode()

    def sample_after(self, sample, sorted_index):
        """The sample record of the position after the move at `sorted_index` of the sorted move list, with
        the ply counters and the last move carried over and no labels."""
        sample = np.ascontiguousarray(sample).reshape(1)
        out = np.zeros(1, SAMPLE)
        if self.c.tkaz_sample_after(sample.ctypes.data_as(ctypes.c_void_p), int(sorted_index), out.ctypes.data_as(ctypes.c_void_p)) != 0:
            raise ValueError("the position has no move %d" % sorted_index)
        return out

    def improved_policy(self, logits, raw, visited, c_visit=50.0, c_scale=1.0):
        """The improved policy and v_mix by the search's own code; see tkaz.records.improved_policy."""
        logits = np.ascontiguousarray(logits, np.float32)
        raw = np.ascontiguousarray(raw, np.float32)
        move = np.ascontiguousarray(visited["move"], np.uint16)
        visits = np.ascontiguousarray(visited["visits"], np.uint16)
        q = np.ascontiguousarray(visited["q"], np.float32)
        proven = np.ascontiguousarray(visited["proven_loss"], np.uint8)
        pi, mix = np.zeros(len(logits), np.float32), np.zeros(3, np.float32)
        p = lambda a: a.ctypes.data_as(ctypes.c_void_p)
        self.c.tkaz_improved_policy(p(logits), len(logits), p(raw), p(move), p(visits), p(q), p(proven), len(move), c_visit, c_scale,
                                    p(pi), p(mix))
        return pi, mix

    def baseline_best(self, samples, threads=1):
        """The moves the baseline player scores best on each sample position, as indices of the sorted
        move list. Returns (begin, indices): the set of position i is indices[begin[i]:begin[i + 1]]."""
        samples = np.ascontiguousarray(samples)
        n = len(samples)
        begin = np.zeros(n + 1, np.int64)
        cap = 64 * n + 1024
        while True:
            out = np.zeros(cap, np.int32)
            total = self.c.tkaz_baseline_best(samples.ctypes.data_as(ctypes.c_void_p), n, SAMPLE.itemsize, threads,
                                              begin.ctypes.data_as(ctypes.c_void_p), out.ctypes.data_as(ctypes.c_void_p), cap)
            if total <= cap:
                return begin, out[:total].copy()
            cap = total

    def sample_from_sfen(self, sfen):
        s = np.zeros(1, SAMPLE)
        if self.c.tkaz_sample_from_sfen(sfen.encode(), s.ctypes.data_as(ctypes.c_void_p)) != 0:
            raise ValueError(self.c.tkaz_error().decode())
        return s

    def encode(self, samples):
        """samples: an array of SAMPLE records. Returns a dict of arrays; see tkaz_batch_fetch."""
        samples = np.ascontiguousarray(samples)
        n = len(samples)
        caps = ctypes.c_long(0)
        moves = self.c.tkaz_batch_encode(self.batch, samples.ctypes.data_as(ctypes.c_void_p), n, SAMPLE.itemsize,
                                         ctypes.byref(caps))
        r = {
            "board": np.empty((n, NSQ), np.uint16),
            "planes": np.empty((n, self.planes, NSQ), np.uint8),
            "global": np.empty((n, self.globals), np.float32),
            "move_begin": np.empty(n + 1, np.int64),
            "from": np.empty(moves, np.uint16), "to": np.empty(moves, np.uint16),
            "flags": np.empty(moves, np.uint8), "ncap": np.empty(moves, np.uint8),
            "royals_captured": np.empty(moves, np.uint8), "royals_after": np.empty(moves, np.uint8),
            "order": np.empty(moves, np.uint16),
            "cap_move": np.empty(caps.value, np.int64), "cap_sq": np.empty(caps.value, np.uint16),
        }
        names = ["board", "planes", "global", "move_begin", "from", "to", "flags", "ncap", "royals_captured",
                 "royals_after", "order", "cap_move", "cap_sq"]
        self.c.tkaz_batch_fetch(self.batch, *[r[k].ctypes.data_as(ctypes.c_void_p) for k in names])
        return r
