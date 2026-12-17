#!/usr/bin/env python3
"""Game records: the worker writes them, tkaz.records reads them, the library replays them, and the
targets the trainer needs come out as the search computed them. Runs on the CPU, with a stand-in for
the network.

    .venv/bin/python az/python/tests/test_records.py
"""
import os
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tkaz import lib, records, wire  # noqa: E402

failures = checks = 0
TK = os.path.join(lib.BUILD, "tk-az")


def check(cond, what):
    global failures, checks
    checks += 1
    if not cond:
        failures += 1
        if failures <= 30:
            print("FAILED:", what)


def play(*args):
    r = subprocess.run([TK, "play"] + [str(a) for a in args], cwd=lib.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("tk-az play failed: " + r.stderr)
    return r.stdout


def brute_force_targets(game, lam, source):
    """value_targets by the sum it stands for, for an episode in which every ply was searched."""
    plies, moves = game.plies, game.moves
    sente_first = game.start_sfen.split()[1] == "b"
    sente = lambda t, v: v if (t % 2 == 0) == sente_first else v[::-1]
    v = [sente(t, plies[source][t].astype(np.float64)) for t in range(len(plies))]
    h = game.header
    if h["end"] == records.END_TRUNCATED:
        e = v[moves]
    elif h["winner"] >= 0:
        e = np.array([1.0, 0, 0]) if h["winner"] == 0 else np.array([0, 0, 1.0])
    else:
        e = np.array([0, 1.0, 0])
    out = []
    for t in range(moves):
        k = moves - 1 - t
        g = lam ** k * e
        for n in range(1, k + 1):
            g = g + (1 - lam) * lam ** (n - 1) * v[t + n]
        out.append(sente(t, g))
    return np.array(out)


def main():
    enc = lib.Encoder(threads=4)
    records.check_sizes(enc)
    value, last_royal = enc.value_table()
    check(wire.value_checksum(value, last_royal) == enc.value_checksum(), "the checksum of the piece values, Python and C++")
    with tempfile.TemporaryDirectory() as tmp:
        # Self-play episodes that are cut, with half of the plies searched in full.
        out = play("--games", 4, "--horizon", 24, "--stand-in", "hash", "--m", 8, "--n", 16, "--full-prob", 0.5, "--threads", 2,
                   "--slots", 2, "--seed", 3, "--out", os.path.join(tmp, "cut"))
        check("truncated 4" in out, "four cut episodes: " + out)
        games = [g for t in range(2) for g in records.read_games(os.path.join(tmp, "cut-%d.tkg" % t))]
        check(sorted(int(g.header["job"]) for g in games) == [0, 1, 2, 3], "the four games are in the files")
        details = 0
        for g in games:
            h = g.header
            check(h["end"] == records.END_TRUNCATED and h["winner"] == -1 and h["horizon"] == 24 and h["seed"] == 3, "header of a cut episode")
            check(g.moves == 24 and len(g.plies) == 25 and g.plies[-1]["flags"] & records.PLY_NO_MOVE, "24 moves and the last search")
            check(tuple(h["agent"]["m"]) == (8, 8) and tuple(h["agent"]["n"]) == (16, 16) and abs(h["agent"]["full_prob"][0] - 0.5) < 1e-6
                  and h["agent"]["gumbel_scale"][1] == 1 and h["flags"] & records.GAME_FINAL_SEARCH, "the settings are in the header")
            check(g.start_sfen.split()[1] == "b" and g.final_sfen != g.start_sfen, "start and final position")
            samples, royal, fate = enc.replay(g.raw, np.arange(25), verify=True)
            e = enc.encode(samples)
            legal = np.diff(e["move_begin"])
            check(np.array_equal(legal, g.plies["legal"]), "the encoder finds the legal moves the record counts")
            check(np.array_equal(samples["played"][:24], g.plies["sorted"][:24].astype(np.int16)) and samples["played"][24] == -1, "the move played")
            check(np.array_equal(samples["ply"], np.arange(25)) and np.all(samples["plies_to_end"] == 24 - np.arange(25)), "ply counters")
            check(np.all(samples["end_kind"] == records.END_TRUNCATED) and np.all(samples["result"] == 0), "labels of a cut episode")
            check(np.all((fate != 0) == (samples["board"] != 0)), "a fate for every piece and for nothing else")
            # 16 plies on from position 9 the episode is over: from there on the labels are open
            check(np.all(royal[:9, [0, 2]] == 0) and np.all(royal[9:, [0, 2]] == 2) and np.all(royal[:, [1, 3]] == 2), "royal labels a cut leaves open")
            check(np.all(fate[:9] != 3) and np.all(fate[9:][fate[9:] != 0] != 1), "fates a cut leaves open")
            # the move played leads from each position to the next: the squares it emptied are empty there
            for t in range(24):
                p = g.plies[t]
                emptied = list(g.captured(t)) + ([int(p["from"])] if p["to"] != p["from"] else [])
                after = samples["board"][t + 1]
                check(all(after[s] == 0 or s == p["to"] for s in emptied) and after[p["to"]] != 0, "ply %d on the board" % t)
            for t in range(25):
                p = g.plies[t]
                d = g.detail(t)
                check((d is not None) == bool(p["flags"] & records.PLY_FULL), "detail for the plies searched in full")
                if d is None:
                    continue
                details += 1
                logits, visited, dh = d
                check(len(logits) == p["legal"] and int(np.sum(~np.isfinite(logits))) == dh["unsafe"], "one logit per legal move")
                check(len(visited) == 8 and visited["visits"].sum() == 16, "the sample of eight and its sixteen visits")
                raw = p["raw"].astype(np.float32)
                pi, mix = records.improved_policy(logits, raw, visited)
                pi_c, mix_c = enc.improved_policy(logits, raw, visited)
                check(np.abs(pi - pi_c).max() < 1e-5 and np.abs(mix - mix_c).max() < 1e-5, "improved policy, Python and C++")
                check(np.abs(mix - p["mix"].astype(np.float32)).max() < 2e-3, "v_mix rebuilt from the record is the search's")
                check(abs(pi.sum() - 1) < 1e-4 and (t == 24 or pi[p["sorted"]] > 0), "the improved policy is a distribution")
            # the value targets
            for source in ("mix", "played", "raw"):
                for lam in (0.0, 0.5, 1 - 1 / 128, 1.0):
                    target, boot = records.value_targets(g, lam, source)
                    check(np.abs(target - brute_force_targets(g, lam, source)).max() < 1e-5, "lambda-return, %s, %g" % (source, lam))
                    check(np.allclose(boot, lam ** (23 - np.arange(24))), "the weight of the last value, %g" % lam)
                    check(np.allclose(target.sum(1), 1, atol=2e-3), "targets are distributions")
        check(details > 20, "there were plies with detail")
        # the request frame, packed by the worker's code and by Python
        e = enc.encode(samples[:5])
        check(enc.pack_last(7) == wire.pack_request(e, 7), "the request frame, C++ and Python")

        # A game with a winner between engine players, and one against the search that the move limit ends.
        play("--games", 1, "--a", "baseline", "--b", "nomate", "--threads", 1, "--seed", 5, "--out", os.path.join(tmp, "won"))
        play("--games", 1, "--a", "net", "--b", "nomate", "--stand-in", "hash", "--m", 4, "--n", 8, "--limit", 60, "--threads", 1,
             "--out", os.path.join(tmp, "limit"))
        won = next(records.read_games(os.path.join(tmp, "won-0.tkg")))
        check(won.header["end"] == records.END_ROYALS and won.header["winner"] == 0 and won.header["agent"]["kind"][0] == 1, "the baseline won")
        check(np.all(won.plies["kind"] == records.KIND_ENGINE) and np.all(won.plies["sorted"] == records.NOT_KNOWN), "engine plies")
        n = won.moves
        samples, royal, fate = enc.replay(won.raw, [0, n - 1, n], verify=True)
        check(tuple(samples["result"]) == (1, 1, -1) and tuple(samples["plies_to_end"]) == (n, 1, 0), "result and distance to the end")
        check(royal[1, 2] == 1 and royal[1, 0] == 0 and royal[0, 2] != 2 and np.all(fate != 3), "the last move takes a royal; nothing is open")
        target, boot = records.value_targets(won, 0.9)
        check(np.all(target[0::2] == [1, 0, 0]) and np.all(target[1::2] == [0, 0, 1]) and not boot.any(), "without search values the target is the result")
        lim = next(records.read_games(os.path.join(tmp, "limit-0.tkg")))
        check(lim.header["end"] == records.END_MOVE_LIMIT and lim.moves == 60 and len(lim.plies) == 60, "the move limit ends the game")
        check(np.array_equal(lim.plies["kind"] == records.KIND_ENGINE, np.arange(60) % 2 == 1), "search and engine player take turns")
        target, boot = records.value_targets(lim, 1.0)
        check(np.all(target == [0, 1, 0]) and not boot.any(), "the limit is a draw")
        target, _ = records.value_targets(lim, 0.0)
        # position 57 is the engine player's; the next search value is that of position 58 ... seen from the other side
        expect = lim.plies["mix"][58].astype(np.float32)[::-1]
        check(np.abs(target[57] - expect).max() < 1e-6 and np.abs(target[56] - expect[::-1]).max() < 1e-6, "an engine ply passes the target on")
        # A match from start positions that both sides get with both colours: the baseline against the policy alone.
        jobs = os.path.join(tmp, "jobs.txt")
        r = subprocess.run([TK, "jobs", "--out", jobs, "--count", "3", "--plies", "12", "--pairs", "--seed", "4"], cwd=lib.ROOT,
                           capture_output=True, text=True)
        lines = [x for x in open(jobs).read().split("\n") if x and not x.startswith("#")]
        check(r.returncode == 0 and len(lines) == 6 and all(x.split()[5] == "12" for x in lines), "six jobs after twelve plies")
        out = play("--jobs", jobs, "--a", "baseline", "--b", "policy:4", "--stand-in", "hash", "--match", "--limit", 40, "--threads", 2,
                   "--csv", os.path.join(tmp, "m.csv"), "--out", os.path.join(tmp, "m"))
        check("baseline against policy:4: " in out and "6 games" in out, "the summary of a match: " + out)
        rows = open(os.path.join(tmp, "m.csv")).read().strip().split("\n")
        check(len(rows) == 7 and [x.split(",")[1] for x in rows[1:]] == ["0", "1"] * 3, "one row per game, colours in turn")
        match = sorted((g for t in range(2) for g in records.read_games(os.path.join(tmp, "m-%d.tkg" % t))), key=lambda g: int(g.header["job"]))
        check(len(match) == 6, "six games of the match")
        for a, b in zip(match[0::2], match[1::2]):
            check(a.start_sfen == b.start_sfen and a.header["archive_id"] == b.header["archive_id"] and a.header["sente_agent"] == 0
                  and b.header["sente_agent"] == 1, "a pair shares its start position")
        for g in match:
            h = g.header
            check(h["start_ply"] == 12 and h["last_known"] == 1 and h["move_limit"] == 40 and g.start_sfen.split()[-1] == "13", "the start of a job")
            check(h["agent"]["n"][1] == 0 and h["agent"]["network"][1] == 4 and h["agent"]["gumbel_scale"][1] == 0 and h["agent"]["kind"][0] == 1,
                  "the agents of the match")
            check((h["end"] == records.END_MOVE_LIMIT and g.moves == 28) or h["end"] == records.END_ROYALS, "the limit counts the plies of the whole game")
            samples, _royal, _fate = enc.replay(g.raw, [0, g.moves], verify=True)
            check(samples["ply"][0] == 12 and samples["last_known"][0] == 1 and samples["ply"][1] == 12 + g.moves, "the context of the start")
            policy = g.plies[g.plies["kind"] != records.KIND_ENGINE]
            check(len(policy) >= 13 and np.all(policy["flags"] & records.PLY_FULL) and np.all(policy["sorted"] != records.NOT_KNOWN), "the policy's plies")
        # From a record back to a job: positions of a game start new episodes, with their counters and last move.
        source = games[0]
        at = [7, 16, 24]
        samples, _royal, _fate = enc.replay(source.raw, at)
        with open(jobs, "w") as f:
            for k, sample in enumerate(samples):
                f.write(enc.job_line(sample, 50 + k, archive_id=900 + k, start_kind=2, sente_agent=k % 2, horizon=5) + "\n")
        play("--jobs", jobs, "--stand-in", "hash", "--m", 4, "--n", 8, "--threads", 1, "--out", os.path.join(tmp, "again"))
        again = sorted(records.read_games(os.path.join(tmp, "again-0.tkg")), key=lambda g: int(g.header["job"]))
        check(len(again) == 3, "three episodes from positions of a record")
        for k, g in enumerate(again):
            h = g.header
            check((h["job"], h["archive_id"], h["start_kind"], h["sente_agent"], h["horizon"]) == (50 + k, 900 + k, 2, k % 2, 5), "the job in the record")
            first, _r, _f = enc.replay(g.raw, [0], verify=True)
            for name in ("board", "stm", "ply", "since_irreversible", "last_known", "last_ncap", "last_from", "last_to"):
                check(np.array_equal(first[name][0], samples[name][k]), "the episode starts from the position of the record: " + name)
            n = int(samples["last_ncap"][k])
            check(sorted(first["last_captured"][0][:n]) == sorted(samples["last_captured"][k][:n]), "the squares the last move emptied")
            check(g.moves == 5 and h["end"] == records.END_TRUNCATED, "five plies")
        # the bonus for the nearer win: the records keep the nearness and the bonus of the moves looked at
        check(all(g.near(t) is None for g in again for t in range(len(g.plies))), "a game without the bonus has no nearness")
        help_text = subprocess.run([TK], capture_output=True, text=True)
        if "--near-slope" in help_text.stdout + help_text.stderr:
            play("--jobs", jobs, "--stand-in", "hash", "--m", 8, "--n", 16, "--threads", 1, "--out", os.path.join(tmp, "near"), "--near-slope", 0.1,
                 "--near-cap", 0.03, "--near-threshold", -2)
            near = list(records.read_games(os.path.join(tmp, "near-0.tkg")))
            moves = by_rule = 0
            for g in near:
                check(int(g.header["flags"]) & records.GAME_NEAR_BONUS and int(g.header["flags"]) & records.GAME_NEAR_DETAIL, "the flags of a game with the bonus")
                first, _r, _f = enc.replay(g.raw, [0], verify=True)          # the library replays it all the same
                for t in range(len(g.plies)):
                    if g.detail(t) is None:
                        check(g.near(t) is None, "no detail, no nearness")
                        continue
                    _logits, visited, _d = g.detail(t)
                    x, bonus = g.near(t)
                    has = ~np.isnan(x)
                    check(len(x) == len(visited) and has.sum() >= len(x) - 1 and np.all((x[has] >= 0) & (x[has] < 1)), "one nearness a move looked at")
                    rule = np.where(has, np.clip(0.1 * (x - np.median(x[has])), -0.03, 0.03), 0)
                    moves += len(x)
                    by_rule += int((np.abs(rule - bonus) < 2e-3).sum())
            check(moves > 100 and by_rule >= 0.98 * moves, "the bonus is the rule on the recorded nearness: %d of %d" % (by_rule, moves))
        else:
            print("(this build has no bonus for the nearer win: its records are not tested)")
        # damage is refused
        bad = bytearray(lim.raw)
        bad[records.HEADER.itemsize + 3] ^= 1
        try:
            enc.replay(bytes(bad), [0])
            check(False, "a record with another start position is refused")
        except ValueError:
            check(True, "")
    print("%d checks, %d failures" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
