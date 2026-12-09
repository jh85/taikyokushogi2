#!/usr/bin/env python3
"""Starts the server that holds the networks for the workers (tkaz/server.py).

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/serve.py --net 0=run/net.pt

It prints "listening on HOST:PORT" and serves until it gets the stop command (--stop HOST:PORT sends it).
One GPU only: the script refuses to start if more than one is visible.
"""
import argparse
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import lib, wire  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0, help="0: any free port")
    ap.add_argument("--net", action="append", default=[], metavar="ID=PATH", help="a checkpoint, as the network with this id")
    ap.add_argument("--random", action="append", default=[], metavar="ID=SIZE[:TRUNK[:SEED]]",
                    help="a network with fresh weights, for tests and for measuring speed")
    ap.add_argument("--max-batch", type=int, default=512)
    ap.add_argument("--cpu", action="store_true", help="for tests")
    ap.add_argument("--stop", metavar="HOST:PORT", help="tell the server at this address to stop, and exit")
    args = ap.parse_args()
    if args.stop:
        host, port = args.stop.rsplit(":", 1)
        with socket.create_connection((host, int(port)), timeout=60) as c:
            wire.hello(c, lib.Encoder())
            wire.control(c, wire.STOP)
        return 0
    import torch
    from tkaz import gpu, server
    device = torch.device("cpu") if args.cpu else gpu.require_one_gpu()
    torch.backends.cudnn.benchmark = True
    s = server.Server(device, args.host, args.port, args.max_batch)
    for item in args.net:
        network_id, path = item.split("=", 1)
        s.set_network(int(network_id), server.load_checkpoint(s.encoder, path))
    for item in args.random:
        network_id, spec = item.split("=", 1)
        parts = spec.split(":")
        s.set_network(int(network_id), server.random_network(s.encoder, parts[0], parts[1] if len(parts) > 1 else "R",
                                                             int(parts[2]) if len(parts) > 2 else 0))
    print("listening on %s:%d" % s.address, flush=True)
    s.serve()
    st = s.stats
    print("stopped: %d batches, %d positions (%.1f per batch), %.1f s in the network" %
          (st["batches"], st["positions"], st["positions"] / max(1, st["batches"]), st["seconds"]), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
