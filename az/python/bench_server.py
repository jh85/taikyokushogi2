#!/usr/bin/env python3
"""Phase 0, step 6: evaluations per second through a server, with the request format of the design.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/bench_server.py >> az/data/speed.md

A server process holds the network. It reads request frames from TCP connections on loopback,
joins the frames that are waiting into one batch, evaluates it in fp16 and sends every connection
its reply. Client threads stand in for the self-play workers: each sends frames encoded beforehand
from real positions and waits for the reply before it sends the next, as a worker does. Nothing
is searched; the numbers are the ceiling the server sets.
"""
import argparse
import multiprocessing as mp
import os
import queue
import socket
import sys
import threading
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import lib, wire  # noqa: E402


def serve(port_q, stop, trunk, size, max_batch, compile_trunk, cpu):
    import torch
    from tkaz import gpu, model
    device = torch.device("cpu") if cpu else gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    enc = lib.Encoder()
    value, last_royal = enc.value_table()
    tables = {"descriptor": enc.descriptor_table(), "value": value, "last_royal": last_royal, "promotion": enc.promotion_table()}
    net = model.Net(model.Config.of_size(size, trunk=trunk), tables).to(device).eval()
    if compile_trunk:
        net.trunk = torch.compile(net.trunk)
    pending = queue.Queue()

    def reader(conn):
        try:
            while True:
                header = wire.HEADER.unpack(wire.recv_exact(conn, wire.HEADER.size))
                body = wire.recv_exact(conn, wire.request_size(header[3], header[4], header[5]))
                pending.put((conn, header, wire.unpack_request(header, body)))
        except ConnectionError:
            pass

    def acceptor(srv):
        while True:
            conn, _ = srv.accept()
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=reader, args=(conn,), daemon=True).start()

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(64)
    threading.Thread(target=acceptor, args=(srv,), daemon=True).start()
    port_q.put(srv.getsockname()[1])
    t = lambda a, dtype: torch.from_numpy(np.ascontiguousarray(a).astype(dtype, copy=False)).to(device, non_blocking=True)
    stats = {"batches": 0, "positions": 0}
    while not stop.is_set():
        try:
            frames = [pending.get(timeout=0.2)]
        except queue.Empty:
            continue
        n = frames[0][1][3]
        while n < max_batch:
            try:
                frames.append(pending.get_nowait())
                n += frames[-1][1][3]
            except queue.Empty:
                break
        reqs = [f[2] for f in frames]
        cat = lambda name: np.concatenate([r[name] for r in reqs]) if len(reqs) > 1 else reqs[0][name]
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
        pos_at = 0
        for i, (conn, header, r) in enumerate(frames):
            k = header[3]
            reply = wire.HEADER.pack(wire.REPLY, header[1], header[2], k, header[4], 0) + value[pos_at:pos_at + k].tobytes() + \
                policy[move_base[i]:move_base[i + 1]].tobytes()
            pos_at += k
            try:
                conn.sendall(reply)
            except OSError:
                pass
        stats["batches"] += 1
        stats["positions"] += len(counts)
    port_q.put(stats)


def client(port, frames, seconds, counter, barrier):
    c = socket.create_connection(("127.0.0.1", port))
    c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    c.settimeout(120)        # a server that died must not leave the benchmark waiting
    barrier.wait(timeout=120)
    end = time.perf_counter() + seconds
    i = done = 0
    while time.perf_counter() < end:
        frame, n, moves = frames[i % len(frames)]
        c.sendall(frame)
        header = wire.HEADER.unpack(wire.recv_exact(c, wire.HEADER.size))
        body = wire.recv_exact(c, wire.reply_size(n, moves))
        assert header[0] == wire.REPLY and header[3] == n and len(body) == n * 6 + moves * 2
        done += n
        i += 1
    counter.append(done)
    c.close()


def run(trunk, size, workers, per_frame, max_batch, compile_trunk, recs, enc, seconds, cpu=False):
    ctx = mp.get_context("spawn")
    port_q, stop = ctx.Queue(), ctx.Event()
    server = ctx.Process(target=serve, args=(port_q, stop, trunk, size, max_batch, compile_trunk, cpu), daemon=True)
    server.start()
    port = port_q.get(timeout=300)
    frames = []
    for a in range(0, len(recs) - per_frame + 1, per_frame):
        e = enc.encode(recs[a:a + per_frame])
        frames.append((wire.pack_request(e), per_frame, len(e["from"])))
    # The first round warms up. A compiled trunk is compiled again for every new batch size, which can
    # take longer than that round, so rounds are measured until two in a row agree within 5 %.
    rates = []
    for warm in [3.0 if not compile_trunk else 25.0] + [seconds] * 8:
        counter, barrier = [], threading.Barrier(workers + 1)
        threads = [threading.Thread(target=client, args=(port, frames[k::workers] or frames, warm, counter, barrier)) for k in range(workers)]
        for th in threads:
            th.start()
        barrier.wait(timeout=120)
        t0 = time.perf_counter()
        for th in threads:
            th.join()
        if len(counter) != workers:
            server.terminate()
            raise RuntimeError("a client failed: see the server's messages above")
        rates.append(sum(counter) / (time.perf_counter() - t0))
        if len(rates) >= 3 and abs(rates[-1] - rates[-2]) <= 0.05 * rates[-1]:
            break
    steady = len(rates) >= 3 and abs(rates[-1] - rates[-2]) <= 0.05 * rates[-1]
    stop.set()
    stats = port_q.get(timeout=30)
    server.join(timeout=30)
    return rates[-1], steady, np.mean([len(f[0]) for f in frames]), stats["positions"] / max(1, stats["batches"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", default=os.path.join(lib.ROOT, "az", "data", "samples", "baseline_test.bin"))
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--cpu", action="store_true", help="a dry run without a GPU")
    args = ap.parse_args()
    samples = lib.read_samples(args.samples)
    rng = np.random.default_rng(1)
    recs = np.array(samples[np.sort(rng.choice(len(samples), 4096 if not args.cpu else 64, replace=False))])
    enc = lib.Encoder(threads=16)
    print("## 5. Through a server")
    print()
    print("A server process with the network; client threads that send request frames (format of the design, 7.2, in")
    print("`tkaz/wire.py`) over TCP on loopback and wait for the reply. The server joins the waiting frames into a batch of")
    print("up to 512 positions. Frames are encoded beforehand from the positions above, so the encoder is not in these numbers.")
    print("Rounds of %g seconds are repeated until two in a row agree within 5 %%; the last one is reported. The mean batch" % args.seconds)
    print("is over the whole run of a case, warm-up included.")
    print()
    print("| network | workers | positions per frame | frame | mean batch | evaluations per second |")
    print("| --- | --- | --- | --- | --- | --- |")
    cases = [("R", "S", 4, 128, False), ("H", "S", 4, 128, False), ("H", "S", 16, 32, False), ("H", "S", 64, 4, False),
             ("H", "S", 4, 128, True), ("H", "L", 4, 128, False), ("H", "L", 4, 128, True)]
    if args.cpu:
        cases = [("R", "S", 2, 4, False)]
    for trunk, size, workers, per_frame, compiled in cases:
        rate, steady, frame, batch = run(trunk, size, workers, per_frame, 512, compiled, recs, enc, args.seconds, args.cpu)
        print("| %s, size %s%s | %d | %d | %.2f MB | %.0f | %.0f%s |" % (trunk, size, ", compiled trunk" if compiled else "", workers, per_frame,
                                                                  frame / 1e6, batch, rate, "" if steady else " (not steady)"))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
