#!/usr/bin/env python3
"""Phase 0, step 6: speed with the real stem, heads and request format. Prints Markdown.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/bench_speed.py > az/data/speed.md

1. The encoder: time per position on one thread, and the size of a request.
2. The network: evaluations per second in half precision on real positions, the move scorer
   included, for the three trunks at size S and for H at the other sizes; eager and compiled.
3. The path of a request: encode on C++ threads, copy to the GPU, evaluate, copy the logits back.
4. A loopback socket carrying frames of the size of a batch of requests.
"""
import argparse
import os
import socket
import sys
import threading
import time

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import data, gpu, lib, model  # noqa: E402


def tables_of(enc):
    value, last_royal = enc.value_table()
    return {"descriptor": enc.descriptor_table(), "value": value, "last_royal": last_royal, "promotion": enc.promotion_table()}


def inference_batch(recs, e, device):
    batch, _ = data.to_torch(recs, e, device)
    return batch


def time_net(net, batch, seconds=3.0):
    n = batch["board"].shape[0]
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for _ in range(3):
            net(batch)
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        k, t0 = 0, time.perf_counter()
        while True:
            out = net(batch)
            k += 1
            if k % 4 == 0:
                torch.cuda.synchronize()
                if time.perf_counter() - t0 > seconds:
                    break
        torch.cuda.synchronize()
        dt = time.perf_counter() - t0
    return k * n / dt, torch.cuda.max_memory_allocated() / 2**30, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", default=os.path.join(lib.ROOT, "az", "data", "samples", "baseline_test.bin"))
    ap.add_argument("--no-compile", action="store_true")
    args = ap.parse_args()
    device = gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    samples = lib.read_samples(args.samples)
    rng = np.random.default_rng(1)
    pick = np.sort(rng.choice(len(samples), 2048, replace=False))
    recs = np.array(samples[pick])
    print("# Speed with the real request format")
    print()
    print("%s, torch %s, one GPU. Positions: %d from `%s` (games of the baseline player), %.0f legal moves on average." % (
        torch.cuda.get_device_name(0), torch.__version__, len(recs), os.path.relpath(args.samples, lib.ROOT), recs["legal"].mean()))
    print()

    # 1. the encoder
    enc1 = lib.Encoder(threads=1)
    enc1.encode(recs[:64])
    t0 = time.perf_counter()
    e = enc1.encode(recs[:512])
    per = (time.perf_counter() - t0) / 512
    moves = len(e["from"]) / 512
    caps = len(e["cap_sq"]) / 512
    board_b, planes_b, glob_b = 1296 * 2, 14 * 1296, 26 * 4
    move_b = moves * (2 + 2 + 1 + 1 + 1 + 1) + caps * 4
    print("## 1. The encoder")
    print()
    print("| | |")
    print("| --- | --- |")
    print("| one position on one thread, copy to numpy included | %.0f µs |" % (per * 1e6))
    print("| legal moves per position | %.0f |" % moves)
    print("| emptied squares per position, all moves together | %.0f |" % caps)
    print("| request: board, planes, global features | %.1f KB + %.1f KB + %.1f KB |" % (board_b / 1e3, planes_b / 1e3, glob_b / 1e3))
    print("| request: moves (8 bytes each) and emptied squares (4 bytes each) | %.1f KB |" % (move_b / 1e3))
    print("| reply: one fp16 logit per move, three value logits | %.1f KB |" % ((moves * 2 + 6) / 1e3))
    print()

    # 2. the network
    enc = lib.Encoder(threads=24)
    tables = tables_of(enc)
    print("## 2. The network: evaluations per second")
    print()
    print("Whole network (stem, trunk, value and short-horizon heads, move scorer with move features), random weights,")
    print("inference in fp16 with `channels_last`, batch 256 of the positions above. Compiled: `torch.compile` of the trunk.")
    print()
    print("| network | parameters | eager | compiled trunk | eager, without the move scorer | peak memory |")
    print("| --- | --- | --- | --- | --- | --- |")
    b256 = inference_batch(recs[:256], enc.encode(recs[:256]), device)
    no_moves = {k: v for k, v in b256.items() if k != "moves"}
    speeds = {}
    for label, cfg in [
        ("R, size S", model.Config.of_size("S", trunk="R")),
        ("H, size S, offset bias", model.Config.of_size("S", trunk="H")),
        ("H, size S, position embedding", model.Config.of_size("S", trunk="H", attn_pos="embed")),
        ("T, 128 x 6", model.Config.of_size("S", trunk="T")),
        ("H, size M, offset bias", model.Config.of_size("M", trunk="H")),
        ("H, size L, offset bias", model.Config.of_size("L", trunk="H")),
        ("R, size L", model.Config.of_size("L", trunk="R")),
    ]:
        net = model.Net(cfg, tables).to(device).eval()
        params = sum(p.numel() for p in net.parameters())
        eager, mem, _ = time_net(net, b256)
        bare, _, _ = time_net(net, no_moves)
        compiled = float("nan")
        if not args.no_compile:
            try:
                plain = net.trunk
                net.trunk = torch.compile(net.trunk)
                compiled, _, _ = time_net(net, b256, seconds=4.0)
                net.trunk = plain
            except Exception as ex:  # noqa: BLE001
                sys.stderr.write("compile failed for %s: %s\n" % (label, ex))
        speeds[label] = eager
        print("| %s | %.1f M | %.0f | %s | %.0f | %.1f GiB |" % (label, params / 1e6, eager, "%.0f" % compiled if compiled == compiled else "failed", bare, mem))
        sys.stdout.flush()
        del net
        torch.cuda.empty_cache()
    print()

    # 3. the path of a request
    print("## 3. The path of a request")
    print()
    print("Encode on C++ threads, convert and copy to the GPU, evaluate (H, size S, offset bias), copy the policy and value")
    print("logits back to the CPU. One Python thread drives it; batches of 256.")
    print()
    net = model.Net(model.Config.of_size("S", trunk="H"), tables).to(device).eval()
    print("| encoder threads | positions per second, whole path | encode | to the GPU | network and reply |")
    print("| --- | --- | --- | --- | --- |")
    for threads in (8, 16, 32):
        enc_t = lib.Encoder(threads=threads)
        t_enc = t_copy = t_net = 0.0
        done = 0
        t_start = time.perf_counter()
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            for a in range(0, len(recs) - 255, 256):
                t0 = time.perf_counter()
                e = enc_t.encode(recs[a:a + 256])
                t1 = time.perf_counter()
                batch = inference_batch(recs[a:a + 256], e, device)
                torch.cuda.synchronize()
                t2 = time.perf_counter()
                out = net(batch)
                policy = out["policy"].float().cpu().numpy()
                value = out["value"].float().cpu().numpy()
                t3 = time.perf_counter()
                if a > 0:   # the first batch warms up
                    t_enc += t1 - t0
                    t_copy += t2 - t1
                    t_net += t3 - t2
                    done += 256
                else:
                    t_start = time.perf_counter()
        total = time.perf_counter() - t_start
        print("| %d | %.0f | %.0f ms | %.0f ms | %.0f ms |" % (threads, done / total, 1e3 * t_enc * 256 / done, 1e3 * t_copy * 256 / done, 1e3 * t_net * 256 / done))
        assert policy.shape[0] == len(e["from"]) and value.shape == (256, 3)
    print()
    print("The times are per batch of 256. \"To the GPU\" includes building the labels of the training code, which a server would not do.")
    print()

    # 4. loopback
    frame = int(256 * (board_b + planes_b + glob_b + move_b))
    reply = int(256 * (moves * 2 + 6))
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def serve():
        c, _ = srv.accept()
        buf = bytearray(frame)
        view = memoryview(buf)
        out = bytes(reply)
        while True:
            got = 0
            while got < frame:
                k = c.recv_into(view[got:], frame - got)
                if k == 0:
                    return
                got += k
            c.sendall(out)

    threading.Thread(target=serve, daemon=True).start()
    c = socket.create_connection(("127.0.0.1", port))
    payload = bytes(frame)
    back = bytearray(reply)
    rounds = 200
    t0 = time.perf_counter()
    for _ in range(rounds):
        c.sendall(payload)
        got = 0
        while got < reply:
            got += c.recv_into(memoryview(back)[got:], reply - got)
    dt = (time.perf_counter() - t0) / rounds
    c.close()
    print("## 4. A loopback socket")
    print()
    print("A frame of 256 requests is %.1f MB, its reply %.2f MB. One round trip over TCP on 127.0.0.1 takes %.1f ms:" % (frame / 1e6, reply / 1e6, dt * 1e3))
    print("%.0f positions per second through one connection, before any work is done on the frame." % (256 / dt))


if __name__ == "__main__":
    main()
