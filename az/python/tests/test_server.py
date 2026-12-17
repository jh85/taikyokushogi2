#!/usr/bin/env python3
"""The server and the worker together, on the CPU, with networks of fresh weights: the handshake and its
refusals, a request answered as the network answers it, networks loaded and dropped by command, and
games of the worker whose records hold what the network said.

    .venv/bin/python az/python/tests/test_server.py
"""
import gzip
import json
import os
import socket
import subprocess
import sys
import tempfile

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tkaz import data, lib, records, server, wire  # noqa: E402

failures = checks = 0
TK = os.path.join(lib.BUILD, "tk-az")


def check(cond, what):
    global failures, checks
    checks += 1
    if not cond:
        failures += 1
        print("FAILED:", what)


def direct(net, enc, recs):
    """The network on sample records, without the server."""
    e = enc.encode(recs)
    batch, _labels = data.to_torch(recs, e, torch.device("cpu"))
    with torch.inference_mode():
        out = net(batch)
    return e, out["value"].numpy(), out["policy"].numpy()


def ask(sock, enc, recs, network_id):
    e = enc.encode(recs)
    sock.sendall(wire.pack_request(e, network_id))
    header = wire.HEADER.unpack(wire.recv_exact(sock, wire.HEADER.size))
    if header[0] != wire.REPLY:
        return header, None, None
    n, moves = header[3], header[4]
    body = wire.recv_exact(sock, wire.reply_size(n, moves))
    return header, np.frombuffer(body, "<f2", n * 3).reshape(n, 3).astype(np.float32), np.frombuffer(body, "<f2", moves, n * 6).astype(np.float32)


def ask_near(sock, enc, recs, network_id):
    """A request that asks for the nearness of a win too (a test: the bonus for the nearer win)."""
    e = enc.encode(recs)
    sock.sendall(wire.pack_request(e, network_id, near=True))
    header = wire.HEADER.unpack(wire.recv_exact(sock, wire.HEADER.size))
    if header[0] != wire.REPLY_NEAR:
        return header, None, None, None
    n, moves = header[3], header[4]
    body = wire.recv_exact(sock, wire.reply_size(n, moves, near=True))
    return (header, np.frombuffer(body, "<f2", n * 3).reshape(n, 3).astype(np.float32), np.frombuffer(body, "<f2", n * 2, n * 6).reshape(n, 2).astype(np.float32),
            np.frombuffer(body, "<f2", moves, n * 10).astype(np.float32))


def close(a, b):
    """Equal up to the half floats of the reply."""
    return a.shape == b.shape and np.all(np.abs(a - b) <= 2e-3 * (1 + np.abs(b)))


def softmax(x):
    x = np.exp(x - x.max(-1, keepdims=True))
    return x / x.sum(-1, keepdims=True)


def main():
    enc = lib.Encoder(threads=2)
    proc = subprocess.Popen([sys.executable, os.path.join(lib.ROOT, "az", "python", "serve.py"), "--cpu", "--random", "0=S:R:1",
                             "--random", "5=S:R:2"], stdout=subprocess.PIPE, text=True, cwd=lib.ROOT)
    try:
        line = proc.stdout.readline()
        check(line.startswith("listening on 127.0.0.1:"), "the server says where it listens: " + line)
        port = int(line.strip().rsplit(":", 1)[1])
        address = "127.0.0.1:%d" % port
        nets = {0: server.random_network(enc, "S", "R", 1).eval(), 5: server.random_network(enc, "S", "R", 2).eval()}

        # the handshake and its refusals
        for change, status in ((None, wire.OK), (1, wire.BAD_VERSION), (2, wire.BAD_ENCODER), (4, wire.BAD_ENCODER), (5, wire.BAD_VALUES)):
            hello = [wire.HELLO, wire.VERSION, enc.tokens, enc.planes, enc.globals, enc.value_checksum()]
            if change is not None:
                hello[change] += 1
            with socket.create_connection(("127.0.0.1", port), timeout=60) as c:
                c.sendall(wire.HEADER.pack(*hello))
                answer = wire.HEADER.unpack(wire.recv_exact(c, wire.HEADER.size))
                check(answer[0] == wire.WELCOME and answer[2] == status and answer[3] == 2, "hello with field %s changed" % change)

        c = socket.create_connection(("127.0.0.1", port), timeout=120)
        check(wire.hello(c, enc) == 2, "two networks")
        recs = enc.sample_from_sfen(open(os.path.join(lib.ROOT, "taikyoku_startpos.sfen")).read().strip())
        with gzip.open(os.path.join(lib.ROOT, "golden", "positions-games-01.txt.gz"), "rt", encoding="utf-8") as f:
            golden = [line[5:].strip() for line in f if line.startswith("sfen ")]
        recs = np.concatenate([recs] + [enc.sample_from_sfen(s) for s in golden[::len(golden) // 3][:3]])
        check(len(recs) == 4, "four positions")
        for network_id in (0, 5):
            header, value, policy = ask(c, enc, recs, network_id)
            _e, want_value, want_policy = direct(nets[network_id], enc, recs)
            check(header[:4] == (wire.REPLY, wire.VERSION, network_id, len(recs)), "the header of a reply")
            check(close(value, want_value) and close(policy, want_policy), "network %d through the server" % network_id)
        check(not close(direct(nets[0], enc, recs)[2], direct(nets[5], enc, recs)[2]), "the two networks differ")
        header, _, _ = ask(c, enc, recs, 9)
        check(header[0] == wire.ERROR and header[2] == 9 and header[3] == wire.NO_NETWORK, "a network the server does not have")
        header, value, _ = ask(c, enc, recs[:1], 0)
        check(header[0] == wire.REPLY and close(value, direct(nets[0], enc, recs[:1])[1]), "the connection goes on after an error")

        with tempfile.TemporaryDirectory() as tmp:
            # commands: load, drop, statistics
            path = os.path.join(tmp, "net7.pt")
            net7 = server.random_network(enc, "S", "R", 7).eval()
            server.save_checkpoint(net7, path)
            check(wire.control(c, wire.LOAD, 7, path)[:2] == (0, 3), "a checkpoint is loaded as network 7")
            _h, value, policy = ask(c, enc, recs, 7)
            _e, want_value, want_policy = direct(net7, enc, recs)
            check(close(value, want_value) and close(policy, want_policy), "network 7 through the server")
            status, _n, text = wire.control(c, wire.LOAD, 8, os.path.join(tmp, "missing.pt"))
            check(status == 1 and "missing.pt" in text, "a checkpoint that is not there: " + text)
            stats = json.loads(wire.control(c, wire.STATS)[2])
            check(stats["networks"] == [0, 5, 7] and stats["positions"] == 4 * 3 + 1 and stats["batches"] == 4, "statistics: %s" % stats)
            check(wire.control(c, wire.DROP, 7)[:2] == (0, 2) and ask(c, enc, recs, 7)[0][0] == wire.ERROR, "network 7 is dropped")

            # the worker: network 0 against network 5, both colours, a few plies
            prefix = os.path.join(tmp, "g")
            r = subprocess.run([TK, "play", "--games", "2", "--alternate", "--horizon", "3", "--m", "4", "--n", "8", "--a", "net:0",
                                "--b", "net:5", "--server", address, "--threads", "2", "--slots", "1", "--out", prefix],
                               cwd=lib.ROOT, capture_output=True, text=True)
            check(r.returncode == 0 and "truncated 2" in r.stdout, "the worker played: " + r.stdout + r.stderr)
            games = sorted((g for t in range(2) for g in records.read_games("%s-%d.tkg" % (prefix, t))), key=lambda g: int(g.header["job"]))
            check(len(games) == 2, "two games")
            for g in games:
                check(g.moves == 3 and len(g.plies) == 4 and tuple(g.header["agent"]["network"]) == (0, 5), "three plies and the last search")
                samples, _royal, _fate = enc.replay(g.raw, np.arange(4), verify=True)
                for t in range(4):
                    # the network of the mover: agent 0 plays Sente in job 0 and Gote in job 1
                    sente_agent = int(g.header["sente_agent"])
                    network_id = (0, 5)[sente_agent if t % 2 == 0 else 1 - sente_agent]
                    _e, want_value, want_policy = direct(nets[network_id], enc, samples[t:t + 1])
                    logits, visited, _d = g.detail(t)
                    check(close(logits, want_policy), "game %d ply %d: the logits of the record are the network's" % (g.header["job"], t))
                    check(close(g.plies[t]["raw"].astype(np.float32), softmax(want_value[0])), "game %d ply %d: the value" % (g.header["job"], t))
                    check(visited["visits"].sum() == 8, "eight simulations")

            r = subprocess.run([TK, "play", "--games", "1", "--horizon", "2", "--a", "net:9", "--b", "net:9", "--server", address],
                               cwd=lib.ROOT, capture_output=True, text=True)
            check(r.returncode != 0 and "no network 9" in r.stderr, "the worker says that the network is missing: " + r.stderr)
            r = subprocess.run([TK, "play", "--games", "1", "--horizon", "2", "--server", "127.0.0.1:1"], cwd=lib.ROOT, capture_output=True, text=True)
            check(r.returncode != 0 and "cannot connect" in r.stderr, "the worker says that there is no server: " + r.stderr)
            # other piece values: the server refuses the worker
            other = os.path.join(tmp, "values.tsv")
            lines = open(os.path.join(lib.ROOT, "az", "data", "piece_values.tsv")).read().split("\n")
            for i, text in enumerate(lines):
                parts = text.split("\t")
                if len(parts) >= 2 and not text.startswith("#"):
                    try:
                        parts[1] = repr(float(parts[1]) + 1)
                    except ValueError:
                        continue
                    lines[i] = "\t".join(parts)
                    break
            open(other, "w").write("\n".join(lines))
            r = subprocess.run([TK, "play", "--games", "1", "--horizon", "2", "--server", address, "--values", other], cwd=lib.ROOT,
                               capture_output=True, text=True)
            check(r.returncode != 0 and "other piece values" in r.stderr, "the server refuses a worker with other piece values: " + r.stderr)

            # ---- a test, off in every run of the series: the nearness of a win with the answers
            _h, plain_value, plain_policy = ask(c, enc, recs, 0)
            header, value, near, policy = ask_near(c, enc, recs, 0)
            check(header[:4] == (wire.REPLY_NEAR, wire.VERSION, 0, len(recs)) and np.array_equal(value, plain_value) and np.array_equal(policy, plain_policy)
                  and near.shape == (4, 2) and not near.any(), "a request for the nearness: the same answer, and zeros from a network that has none")
            # a network that answers with one of its royal heads
            path = os.path.join(tmp, "royal.pt")
            torch.save({"config": net7.config_dict(), "state": net7.state_dict(), "near": "royal64"}, path)
            check(wire.control(c, wire.LOAD, 11, path)[0] == 0, "a network with a nearness is loaded")
            e = enc.encode(recs)
            batch, _labels = data.to_torch(recs, e, torch.device("cpu"))
            with torch.inference_mode():
                out = net7(batch)
            p = torch.sigmoid(out["royals"]).numpy()
            _h, value, near, policy = ask_near(c, enc, recs, 11)
            check(close(near, p[:, [3, 1]]) and close(value, out["value"].numpy()) and close(policy, out["policy"].numpy()),
                  "the nearness from the royal head: a royal of the other side, then of the mover, within 64 plies")
            check(close(ask(c, enc, recs, 11)[1], out["value"].numpy()), "the same network answers a plain request as before")
            # a network with the head over the plies to the end
            cfg = dict(net7.config_dict(), left_classes=5)
            from tkaz import model
            torch.manual_seed(3)
            left = model.Net(model.Config(**cfg), server.tables_of(enc)).eval()
            left.load_state_dict(net7.state_dict(), strict=False)
            left.left_centers.copy_(torch.tensor([0.0, 2.0, 4.0, 6.0, 8.0]))
            path = os.path.join(tmp, "left.pt")
            torch.save({"config": left.config_dict(), "state": left.state_dict(), "near": "left"}, path)
            check(wire.control(c, wire.LOAD, 12, path)[0] == 0, "a network with the head over the plies to the end is loaded")
            with torch.inference_mode():
                out = left(batch)
            m = (torch.softmax(out["left"], 1) * left.left_centers).sum(1).numpy()
            _h, value, near, policy = ask_near(c, enc, recs, 12)
            check(close(near[:, 0], -m) and close(near[:, 1], -m) and m.min() > 0 and close(value, out["value"].numpy()), "the nearness from the head: minus the mean of log2(plies)")
            # the worker asks for it when the bonus is on, and the record says so
            usage = subprocess.run([TK], cwd=lib.ROOT, capture_output=True, text=True)
            if "--near-slope" in usage.stderr + usage.stdout:
                prefix = os.path.join(tmp, "n")
                r = subprocess.run([TK, "play", "--games", "2", "--alternate", "--horizon", "4", "--m", "4", "--n", "8", "--a", "net:12", "--b", "net:11", "--server", address,
                                    "--threads", "1", "--slots", "2", "--out", prefix, "--near-slope", "0.1", "--near-cap", "0.03", "--near-threshold", "-1"],
                                   cwd=lib.ROOT, capture_output=True, text=True)
                check(r.returncode == 0 and "truncated 2" in r.stdout, "the worker played with the bonus: " + r.stdout + r.stderr)
                games = list(records.read_games(prefix + "-0.tkg"))
                check(len(games) == 2 and all(int(g.header["flags"]) & 8 for g in games) and all(g.moves == 4 for g in games), "the records say that the bonus was on")
            else:
                print("(the build at %s has no bonus for the nearer win: its part of the test is left out)" % lib.BUILD)
        c.close()
        r = subprocess.run([sys.executable, os.path.join(lib.ROOT, "az", "python", "serve.py"), "--stop", address], cwd=lib.ROOT)
        check(r.returncode == 0 and proc.wait(timeout=60) == 0, "the server stops on command")
        check("stopped:" in proc.stdout.read(), "and says what it did")
    finally:
        if proc.poll() is None:
            proc.kill()
    print("%d checks, %d failures" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
