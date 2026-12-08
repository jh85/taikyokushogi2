"""The frames between a self-play worker and the GPU server (design, section 7.2).

Request:  header, then board u16 [n, 1296], planes u8 [n, 14, 1296], global f32 [n, 26], moves per
          position u32 [n], and per move from u16, to u16, flags u8, ncap u8, royals captured u8,
          royals after u8; then the pooled emptied squares: move index within the frame u32, square u16.
Reply:    header, then value logits f16 [n, 3] and one logit f16 per move.
Header:   magic, format version, network id, positions, moves, emptied squares (six u32, little endian).
"""
import struct

import numpy as np

from . import lib

VERSION = 1
REQUEST, REPLY = 0x51524B54, 0x50524B54      # "TKRQ", "TKRP"
HEADER = struct.Struct("<6I")
PER_MOVE = [("from", np.uint16), ("to", np.uint16), ("flags", np.uint8), ("ncap", np.uint8),
            ("royals_captured", np.uint8), ("royals_after", np.uint8)]


def pack_request(enc, network_id=0):
    """A request frame from the arrays of tkaz.lib.Encoder.encode."""
    n = len(enc["board"])
    begin = enc["move_begin"]
    parts = [HEADER.pack(REQUEST, VERSION, network_id, n, len(enc["from"]), len(enc["cap_sq"])),
             enc["board"].tobytes(), enc["planes"].tobytes(), enc["global"].tobytes(), np.diff(begin).astype(np.uint32).tobytes()]
    parts += [enc[name].astype(dtype, copy=False).tobytes() for name, dtype in PER_MOVE]
    parts += [enc["cap_move"].astype(np.uint32).tobytes(), enc["cap_sq"].tobytes()]
    return b"".join(parts)


def request_size(n, moves, caps):
    return n * (lib.NSQ * 2 + len(lib.PLANES) * lib.NSQ + 26 * 4 + 4) + moves * 8 + caps * 6


def reply_size(n, moves):
    return n * 6 + moves * 2


def unpack_request(header, body):
    """The arrays of a request; header: the six numbers, body: the bytes after them."""
    _magic, _version, _net, n, moves, caps = header
    view = memoryview(body)
    at = 0

    def take(dtype, count, shape=None):
        nonlocal at
        size = np.dtype(dtype).itemsize * count
        a = np.frombuffer(view[at:at + size], dtype)
        at += size
        return a if shape is None else a.reshape(shape)

    r = {"board": take(np.uint16, n * lib.NSQ, (n, lib.NSQ)),
         "planes": take(np.uint8, n * len(lib.PLANES) * lib.NSQ, (n, len(lib.PLANES), lib.NSQ)),
         "global": take(np.float32, n * 26, (n, 26)), "counts": take(np.uint32, n)}
    for name, dtype in PER_MOVE:
        r[name] = take(dtype, moves)
    r["cap_move"] = take(np.uint32, caps)
    r["cap_sq"] = take(np.uint16, caps)
    assert at == len(body)
    return r


def recv_exact(sock, size):
    buf = bytearray(size)
    view = memoryview(buf)
    got = 0
    while got < size:
        k = sock.recv_into(view[got:], size - got)
        if k == 0:
            raise ConnectionError("closed")
        got += k
    return buf
