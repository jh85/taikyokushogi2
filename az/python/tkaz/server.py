"""The server that holds the networks (design 7.2).

Workers connect over TCP, say hello and send request frames (tkaz.wire). The server joins the frames
that are waiting for the same network into one batch, evaluates it (fp16 on a GPU) and answers every
connection. Networks have ids; a command loads the checkpoint at a path as the network with an id, so
a new network takes the place of an old one between two batches and a match has both.

A checkpoint is the file the training scripts write: {"config": ..., "state": ...}. It is unpickled,
so it is trusted like code; the server listens on the loopback address unless told otherwise.

The trunk is not compiled: a compiled trunk is compiled again for every new batch size (az/data/speed.md).
"""
import collections
import json
import queue
import socket
import threading
import time

import numpy as np
import torch

from . import lib, model, wire

MAX_POSITIONS, MAX_MOVES_PER_POSITION = 4096, 65535


def tables_of(encoder):
    value, last_royal = encoder.value_table()
    return {"descriptor": encoder.descriptor_table(), "value": value, "last_royal": last_royal, "promotion": encoder.promotion_table()}


def random_network(encoder, size="S", trunk="R", seed=0):
    """A network with fresh weights: for tests and for measuring speed."""
    torch.manual_seed(seed)
    return model.Net(model.Config.of_size(size, trunk=trunk), tables_of(encoder))


def load_checkpoint(encoder, path):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    net = model.Net(model.Config(**ck["config"]), tables_of(encoder))
    net.near_mode = ck.get("near")          # a test: what the network answers as the nearness of a win (model.Net.nearness)
    missing, unexpected = net.load_state_dict(ck["state"], strict=False)
    # A checkpoint from before a head was added (the networks of Phase 0) loads with that head untrained.
    if unexpected or any(not k.startswith(("short.", "fate.")) for k in missing):
        raise ValueError("%s does not fit the network: missing %s, unexpected %s" % (path, missing, unexpected))
    return net


def save_checkpoint(net, path):
    torch.save({"config": net.config_dict(), "state": net.state_dict()}, path)


class Server:
    def __init__(self, device, host="127.0.0.1", port=0, max_batch=512):
        self.device = device
        self.max_batch = max_batch
        self.encoder = lib.Encoder()
        self.checksum = self.encoder.value_checksum()
        self.networks = {}
        self.pending = queue.Queue()
        self.held = collections.deque()          # requests taken from the queue that wait for another batch
        self.stats = {"batches": 0, "positions": 0, "moves": 0, "seconds": 0.0, "by_network": {}}
        self.stopping = False
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen(256)
        self.address = self.sock.getsockname()

    def set_network(self, network_id, net):
        self.networks[int(network_id)] = net.to(self.device).eval()

    # ---- connections

    def _accept(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=self._read, args=(conn,), daemon=True).start()

    def _read(self, conn):
        try:
            magic, version, tokens, planes, globals_, checksum = wire.HEADER.unpack(wire.recv_exact(conn, wire.HEADER.size))
            e = self.encoder
            status = wire.OK
            if magic != wire.HELLO:
                return
            if version != wire.VERSION:
                status = wire.BAD_VERSION
            elif (tokens, planes, globals_) != (e.tokens, e.planes, e.globals):
                status = wire.BAD_ENCODER
            elif checksum != self.checksum:
                status = wire.BAD_VALUES
            conn.sendall(wire.HEADER.pack(wire.WELCOME, wire.VERSION, status, len(self.networks), 0, 0))
            if status != wire.OK:
                return
            # From here on only the evaluating thread writes to the connection.
            while True:
                header = wire.HEADER.unpack(wire.recv_exact(conn, wire.HEADER.size))
                if header[0] in (wire.REQUEST, wire.REQUEST_NEAR):
                    _magic, _version, _net, n, moves, caps = header
                    if not (0 < n <= MAX_POSITIONS and moves <= n * MAX_MOVES_PER_POSITION and caps <= moves * 255):
                        self.pending.put(("error", conn, header, wire.BAD_FRAME))
                        return
                    body = wire.recv_exact(conn, wire.request_size(n, moves, caps))
                    request = wire.unpack_request(header, body)
                    if int(request["counts"].sum()) != moves or (caps and int(request["cap_move"].max()) >= moves):
                        self.pending.put(("error", conn, header, wire.BAD_FRAME))
                        return
                    self.pending.put(("request", conn, header, request))
                elif header[0] == wire.CONTROL:
                    if header[4] > 4096:
                        return
                    text = bytes(wire.recv_exact(conn, header[4])).decode()
                    self.pending.put(("control", conn, header, text))
                else:
                    self.pending.put(("error", conn, header, wire.BAD_FRAME))
                    return
        except (ConnectionError, OSError, AssertionError, ValueError):
            pass

    @staticmethod
    def _send(conn, data):
        try:
            conn.sendall(data)
        except OSError:
            pass

    # ---- the evaluating thread

    def _control(self, conn, header, text):
        _magic, _version, command, network_id, _size, _ = header
        status, answer = 0, ""
        try:
            if command == wire.LOAD:
                self.set_network(network_id, load_checkpoint(self.encoder, text))
            elif command == wire.DROP:
                del self.networks[network_id]
            elif command == wire.STOP:
                self.stopping = True
            elif command == wire.STATS:
                answer = json.dumps(dict(self.stats, networks=sorted(self.networks)))
            else:
                status, answer = 1, "unknown command"
        except Exception as e:          # a path that is not there, a checkpoint that does not fit: the client is told
            status, answer = 1, "%s: %s" % (type(e).__name__, e)
        data = answer.encode()
        self._send(conn, wire.HEADER.pack(wire.CONTROL_REPLY, wire.VERSION, status, len(self.networks), len(data), 0) + data)

    def _evaluate(self, network_id, frames):
        net, device = self.networks[network_id], self.device
        t0 = time.perf_counter()
        reqs = [f[2] for f in frames]
        cat = lambda name: np.concatenate([r[name] for r in reqs]) if len(reqs) > 1 else reqs[0][name]
        t = lambda a, dtype: torch.from_numpy(np.ascontiguousarray(a).astype(dtype, copy=False)).to(device, non_blocking=True)
        counts = cat("counts").astype(np.int64)
        move_base = np.cumsum([0] + [len(r["from"]) for r in reqs])
        cap_move = np.concatenate([r["cap_move"].astype(np.int64) + move_base[i] for i, r in enumerate(reqs)])
        moves = {"batch": t(np.repeat(np.arange(len(counts)), counts), np.int64), "cap_move": t(cap_move, np.int64),
                 "cap_sq": t(cat("cap_sq"), np.int64)}
        for name, _dtype in wire.PER_MOVE:
            moves[name] = t(cat(name), np.int64)
        batch = {"board": t(cat("board"), np.int64), "planes": t(cat("planes"), np.uint8), "global": t(cat("global"), np.float32), "moves": moves}
        with torch.inference_mode(), torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            out = net(batch)
            policy = out["policy"].to(torch.float16).cpu().numpy()
            value = out["value"].to(torch.float16).cpu().numpy()
            near = None
            if any(f[1][0] == wire.REQUEST_NEAR for f in frames):          # a test: the nearness of a win, for the frames that ask
                near = net.nearness(out).to(torch.float16).cpu().numpy()
        at = 0
        for i, (conn, header, _r) in enumerate(frames):
            k = header[3]
            if header[0] == wire.REQUEST_NEAR:
                self._send(conn, wire.HEADER.pack(wire.REPLY_NEAR, wire.VERSION, network_id, k, header[4], 0) + value[at:at + k].tobytes() +
                           near[at:at + k].tobytes() + policy[move_base[i]:move_base[i + 1]].tobytes())
            else:
                self._send(conn, wire.HEADER.pack(wire.REPLY, wire.VERSION, network_id, k, header[4], 0) + value[at:at + k].tobytes() +
                           policy[move_base[i]:move_base[i + 1]].tobytes())
            at += k
        s = self.stats
        s["batches"] += 1
        s["positions"] += len(counts)
        s["moves"] += int(move_base[-1])
        s["seconds"] += time.perf_counter() - t0
        s["by_network"][network_id] = s["by_network"].get(network_id, 0) + len(counts)

    def serve(self):
        """Runs until a STOP command."""
        threading.Thread(target=self._accept, daemon=True).start()
        while not self.stopping:
            if self.held:
                item = self.held.popleft()
            else:
                try:
                    item = self.pending.get(timeout=0.2)
                except queue.Empty:
                    continue
            kind, conn, header, payload = item
            if kind == "control":
                self._control(conn, header, payload)
                continue
            if kind == "error" or header[2] not in self.networks:
                code = payload if kind == "error" else wire.NO_NETWORK
                self._send(conn, wire.HEADER.pack(wire.ERROR, wire.VERSION, header[2], code, 0, 0))
                if kind == "error":
                    conn.close()
                continue
            # Everything that waits for this network, up to the batch size, in the order it came.
            network_id, frames, n = header[2], [(conn, header, payload)], header[3]
            later = collections.deque()
            while n < self.max_batch:
                if self.held:
                    nxt = self.held.popleft()
                else:
                    try:
                        nxt = self.pending.get_nowait()
                    except queue.Empty:
                        break
                if nxt[0] == "request" and nxt[2][2] == network_id and n + nxt[2][3] <= self.max_batch:
                    frames.append(nxt[1:])
                    n += nxt[2][3]
                else:
                    later.append(nxt)
                    if nxt[0] != "request":
                        break               # a command waits: nothing overtakes it
            self.held.extendleft(reversed(later))
            self._evaluate(network_id, frames)
        self.sock.close()
