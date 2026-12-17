"""The frames between a self-play worker and the GPU server (design, section 7.2).

Request:  header, then board u16 [n, 1296], planes u8 [n, 14, 1296], global f32 [n, 26], moves per
          position u32 [n], and per move from u16, to u16, flags u8, ncap u8, royals captured u8,
          royals after u8; then the pooled emptied squares: move index within the frame u32, square u16.
Reply:    header, then value logits f16 [n, 3] and one logit f16 per move.
          A request with the magic REQUEST_NEAR (a test: the bonus for the nearer win) is the same frame
          and is answered with REPLY_NEAR: value logits f16 [n, 3], the nearness of a win f16 [n, 2] (for
          the mover, for the opponent), then one logit f16 per move.
Header:   magic, format version, network id, positions, moves, emptied squares (six u32, little endian).

Every frame starts with six u32. Besides requests and replies:
Hello:    the first frame of a connection: HELLO, version, tokens, planes, global features, checksum of the
          piece values. The answer: WELCOME, version, status, networks loaded, 0, 0. A status other than
          OK means that the two sides would not mean the same by a position; the server then closes.
Error:    in place of a reply: ERROR, version, network id, code, 0, 0.
Control:  CONTROL, version, command, network id, bytes of text that follow, 0; the text is a path.
          The answer: CONTROL_REPLY, version, status, networks loaded, bytes of text that follow, 0.
          Commands: LOAD (the checkpoint at the path becomes the network with that id), DROP, STOP, STATS
          (the text of the answer is JSON).
"""
import struct

import numpy as np

from . import lib

VERSION = 1
REQUEST, REPLY = 0x51524B54, 0x50524B54      # "TKRQ", "TKRP"
REQUEST_NEAR, REPLY_NEAR = 0x4E524B54, 0x4E504B54      # "TKRN", "TKPN"
HELLO, WELCOME = 0x49484B54, 0x4F484B54      # "TKHI", "TKHO"
ERROR = 0x52454B54                           # "TKER"
CONTROL, CONTROL_REPLY = 0x54434B54, 0x52434B54      # "TKCT", "TKCR"
OK, BAD_VERSION, BAD_ENCODER, BAD_VALUES = 0, 1, 2, 3            # status of a hello
NO_NETWORK, BAD_FRAME = 1, 2                                     # code of an error
LOAD, DROP, STOP, STATS = 1, 2, 3, 4                             # commands
HEADER = struct.Struct("<6I")
PER_MOVE = [("from", np.uint16), ("to", np.uint16), ("flags", np.uint8), ("ncap", np.uint8),
            ("royals_captured", np.uint8), ("royals_after", np.uint8)]


def pack_request(enc, network_id=0, near=False):
    """A request frame from the arrays of tkaz.lib.Encoder.encode. near: one that asks for the nearness too."""
    n = len(enc["board"])
    begin = enc["move_begin"]
    parts = [HEADER.pack(REQUEST_NEAR if near else REQUEST, VERSION, network_id, n, len(enc["from"]), len(enc["cap_sq"])),
             enc["board"].tobytes(), enc["planes"].tobytes(), enc["global"].tobytes(), np.diff(begin).astype(np.uint32).tobytes()]
    parts += [enc[name].astype(dtype, copy=False).tobytes() for name, dtype in PER_MOVE]
    parts += [enc["cap_move"].astype(np.uint32).tobytes(), enc["cap_sq"].tobytes()]
    return b"".join(parts)


def request_size(n, moves, caps):
    return n * (lib.NSQ * 2 + len(lib.PLANES) * lib.NSQ + 26 * 4 + 4) + moves * 8 + caps * 6


def reply_size(n, moves, near=False):
    return n * (10 if near else 6) + moves * 2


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


def value_checksum(values, last_royal):
    """FNV-1a over the float32 table of the piece values (every token, then the last royal)."""
    h = 2166136261
    for b in np.append(np.asarray(values, np.float32), np.float32(last_royal)).astype("<f4").tobytes():
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def hello(sock, encoder):
    """The handshake of a client. Returns the number of networks the server holds; raises if it refuses."""
    sock.sendall(HEADER.pack(HELLO, VERSION, encoder.tokens, encoder.planes, encoder.globals, encoder.value_checksum()))
    magic, _version, status, networks, _a, _b = HEADER.unpack(recv_exact(sock, HEADER.size))
    if magic != WELCOME or status != OK:
        raise ConnectionError("the server refused the handshake (status %d)" % status)
    return networks


def control(sock, command, network_id=0, text=""):
    """Sends a command on a connection that has said hello. Returns (status, networks loaded, text)."""
    data = text.encode()
    sock.sendall(HEADER.pack(CONTROL, VERSION, command, network_id, len(data), 0) + data)
    magic, _version, status, networks, size, _ = HEADER.unpack(recv_exact(sock, HEADER.size))
    if magic != CONTROL_REPLY:
        raise ConnectionError("not an answer to a command")
    return status, networks, bytes(recv_exact(sock, size)).decode()
