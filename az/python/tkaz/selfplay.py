"""Running episodes: the server process, `tk-az play`, the plan of an iteration and matches
(docs/az_training_v0.2.md, 3 and 6.2)."""
import csv
import math
import os
import re
import socket
import subprocess
import sys
import time

import numpy as np

from . import archive as A
from . import lib, wire

TK_AZ = os.path.join(lib.BUILD, "tk-az")
SERVE = os.path.join(lib.ROOT, "az", "python", "serve.py")
ENV = dict(os.environ, CUDA_DEVICE_ORDER="PCI_BUS_ID", CUDA_VISIBLE_DEVICES="0")        # one GPU only


class Server:
    """The server process with its networks. `networks`: {id: checkpoint path}."""

    def __init__(self, networks, log_path, max_batch=512):
        self.log = open(log_path, "a")
        cmd = [sys.executable, SERVE, "--max-batch", str(max_batch)]
        for network_id, path in networks.items():
            cmd += ["--net", "%d=%s" % (network_id, path)]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=self.log, text=True, env=ENV, cwd=lib.ROOT)
        line = self.proc.stdout.readline()
        m = re.match(r"listening on (\S+):(\d+)", line)
        if not m:
            self.proc.kill()
            raise RuntimeError("the server did not start: %r (see %s)" % (line, log_path))
        self.address = "%s:%s" % (m.group(1), m.group(2))

    def control(self, command, network_id=0, text=""):
        host, port = self.address.rsplit(":", 1)
        with socket.create_connection((host, int(port)), timeout=600) as c:
            wire.hello(c, lib.Encoder())
            return wire.control(c, command, network_id, text)

    def load(self, network_id, path):
        status, _n, text = self.control(wire.LOAD, network_id, path)
        if status != 0:
            raise RuntimeError("the server could not load %s: %s" % (path, text))

    def stats(self):
        return self.control(wire.STATS)[2]

    def stop(self):
        try:
            self.control(wire.STOP)
            rest = self.proc.stdout.read()
            self.log.write(rest)
            self.proc.wait(timeout=120)
        except Exception:
            self.proc.kill()
        self.log.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop()


def play_command(jobs, a="net:0", b="net:0", server=None, out=None, csv_path=None, threads=12, slots=12, seed=1, extra=()):
    cmd = [TK_AZ, "play", "--jobs", jobs, "--a", a, "--b", b, "--threads", str(threads), "--slots", str(slots), "--seed", str(seed)]
    cmd += ["--server", server] if server else ["--stand-in", "uniform"]
    if out:
        cmd += ["--out", out]
    if csv_path:
        cmd += ["--csv", csv_path]
    return cmd + list(extra)


def play(log_path, **kw):
    """Runs `tk-az play` to its end. Returns its output; raises if it failed."""
    t0 = time.time()
    r = subprocess.run(play_command(**kw), capture_output=True, text=True, cwd=lib.ROOT)
    with open(log_path, "a") as f:
        f.write(" ".join(play_command(**kw)) + "\n" + r.stdout + r.stderr + "%.1f s\n" % (time.time() - t0))
    if r.returncode != 0:
        raise RuntimeError("tk-az play failed: %s" % (r.stderr.strip() or r.stdout.strip()))
    return r.stdout


def start_play(log_path, **kw):
    """The same in the background. Returns the process."""
    log = open(log_path, "a")
    log.write(" ".join(play_command(**kw)) + "\n")
    log.flush()
    return subprocess.Popen(play_command(**kw), stdout=log, stderr=subprocess.STDOUT, cwd=lib.ROOT)


def totals_of(output):
    """The first line of `tk-az play`: games, plies, seconds, evaluations, frames."""
    m = re.search(r"(\d+) games, (\d+) plies, ([\d.]+) s: (\d+) plies/s(?:; (\d+) searches, (\d+) evaluations \((\d+)/s\) in (\d+) frames \(([\d.]+) positions each\))?", output)
    if not m:
        return {}
    g = m.groups()
    r = {"games": int(g[0]), "plies": int(g[1]), "seconds": float(g[2]), "plies_per_second": float(g[3])}
    if g[4]:
        r.update(searches=int(g[4]), evaluations=int(g[5]), evaluations_per_second=float(g[6]), frames=int(g[7]), positions_per_frame=float(g[8]))
    m = re.search(r"root test: (\d+) moves tested, (\d+) removed", output)
    if m:
        r.update(root_tested=int(m.group(1)), root_fired=int(m.group(2)))
    return r


def read_csv(path):
    return list(csv.DictReader(open(path)))


def score_of(rows, agent=0):
    """The score of an agent over the games of a `tk-az play` CSV: a game without a winner counts half.
    Returns a dict with wins, none, losses, score, the standard error of the score, and the mean length
    of the games it won."""
    wins = none = losses = 0
    won_plies = []
    for r in rows:
        winner = int(r["winner"])
        side = int(r["sente_agent"]) if agent == 0 else 1 - int(r["sente_agent"])      # the colour of the agent: 0 Sente
        if winner < 0:
            none += 1
        elif winner == side:
            wins += 1
            won_plies.append(int(r["plies"]))
        else:
            losses += 1
    n = wins + none + losses
    if n == 0:
        return {"games": 0}
    s = (wins + 0.5 * none) / n
    var = (wins * (1 - s) ** 2 + none * (0.5 - s) ** 2 + losses * s ** 2) / n
    ends = {}
    for r in rows:
        ends[r["end"]] = ends.get(r["end"], 0) + 1
    return {"games": n, "wins": wins, "none": none, "losses": losses, "score": s, "standard_error": math.sqrt(var / n),
            "mean_plies_of_wins": float(np.mean(won_plies)) if won_plies else None, "mean_plies": float(np.mean([int(r["plies"]) for r in rows])),
            "ends": ends}


def make_openings(path, count=100, plies=24, seed=20261209):
    """The openings of the matches: positions after `plies` plies of baseline play, each with both colours."""
    if not os.path.exists(path):
        subprocess.run([TK_AZ, "jobs", "--out", path, "--count", str(count), "--plies", str(plies), "--player", "baseline", "--pairs",
                        "--seed", str(seed)], check=True, cwd=lib.ROOT, capture_output=True)
    return path


def match(server, a, b, openings, out_dir, name, threads=12, slots=10, seed=1, limit=10000, wait=True, extra=()):
    """A match on the openings: no Gumbel noise, every move searched in full, no aids, the rules alone.
    extra: further options of the search that are part of how the agents play (the bonus for the nearer win).
    Returns the score of agent a (or, with wait = False, the process: call finish_match later)."""
    kw = dict(jobs=openings, a=a, b=b, server=server.address if server else None, out=os.path.join(out_dir, name), csv_path=os.path.join(out_dir, name + ".csv"),
              threads=threads, slots=slots, seed=seed, extra=["--match", "--limit", str(limit)] + list(extra))
    for f in os.listdir(out_dir):
        if f.startswith(name + "-") and f.endswith(".tkg"):
            os.remove(os.path.join(out_dir, f))
    if not wait:
        return start_play(os.path.join(out_dir, name + ".log"), **kw)
    play(os.path.join(out_dir, name + ".log"), **kw)
    return finish_match(out_dir, name)


def finish_match(out_dir, name):
    return score_of(read_csv(os.path.join(out_dir, name + ".csv")))


# ---------------------------------------------------------------- the plan of an iteration

MIX_B1 = {A.START_O: 0.05, A.START_M: 0.25, A.START_E: 0.60, A.START_FULL: 0.10}
MIX_B2 = {A.START_O: 0.20, A.START_M: 0.40, A.START_E: 0.30, A.START_FULL: 0.10}
MIX_B1_5 = {A.START_O: 0.10, A.START_M: 0.35, A.START_E: 0.45, A.START_FULL: 0.10}       # half-way (training v0.3, 3.3; day 2 of series iter2)
MIXES = {"B1": MIX_B1, "B1.5": MIX_B1_5, "B2": MIX_B2}
HORIZONS = {A.START_O: 512, A.START_M: 512, A.START_E: 1024, A.START_FULL: 6000}
# Mean length of an episode by kind under baseline play, to start with (review 3.4 and 3.5).
MEAN_PLIES = {A.START_O: 512, A.START_M: 480, A.START_E: 360, A.START_FULL: 2450}


def plan(rng, archive, encoder, path, plies, mix=MIX_B1, horizons=HORIZONS, mean_plies=MEAN_PLIES, class_shares=A.CLASS_SHARES):
    """Writes the job file of an iteration: so many episodes of each kind that the plies have the shares
    of `mix`, by the mean length of an episode of the kind. Full games come first: they take longest.
    Returns {kind: number of episodes} and the entries drawn (indices into archive.entries) by kind."""
    count = {k: max(1, int(round(share * plies / mean_plies[k]))) for k, share in mix.items() if share > 0}
    lines, drawn = [], {}
    job = 0
    for kind in (A.START_FULL, A.START_O):
        for _ in range(count.get(kind, 0)):
            lines.append("%d 0 %d 0 %d 0 0 - startpos" % (job, kind, horizons[kind]))
            job += 1
    rest = []
    for kind, phase in ((A.START_M, A.M), (A.START_E, A.E)):
        picks = archive.draw(rng, phase, count.get(kind, 0), class_shares)
        drawn[kind] = picks
        count[kind] = len(picks)
        rest += archive.job_lines(encoder, picks, 0, kind, horizons[kind])
    order = rng.permutation(len(rest))
    for i in order:
        fields = rest[i].split(" ", 1)
        lines.append("%d %s" % (job, fields[1]))
        job += 1
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return count, drawn
