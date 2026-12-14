#!/usr/bin/env python3
"""Games that do not end: two measurements on thin endgames (docs/az_training_v0.3.md, 6.1 and 6.2).

    .venv/bin/python az/python/endings.py starts --run RUN --series iter2 [--per-class 200] [--threads 20]
    .venv/bin/python az/python/endings.py value --run RUN --name starts --nets "label=NET,..."
    .venv/bin/python az/python/endings.py positions --run RUN [--games 120]
    .venv/bin/python az/python/endings.py near --run RUN --name NAME (--net NET | --baseline) [--cut 1536]
    .venv/bin/python az/python/endings.py table --run RUN [--players "label=name,..."]
    .venv/bin/python az/python/endings.py leads --run RUN --series iter2 --iteration 12 [--positions 400] [--value 0.9]
    .venv/bin/python az/python/endings.py finish --run RUN --net NET [--cut 2048]

`starts`: the baseline against itself from endgame starts of the archive, by the number of pieces on the
board: how many games have no winner at the move limit, and how long they are. CPU. `value` sets the
networks' win, no-winner and loss probabilities of the same starts next to those results (GPU 0).

`positions`, `near`: positions of the baseline's games 8, 16, 32, 64, 128 and 256 plies before their end,
played out by the search of self-play against itself (or by the baseline): the share that ends, within
which horizon, and whether the side wins that won the game. It says how near the end a start must be
for the agent's own games to end. `near --net` uses GPU 0.

`leads`, `finish`: finishing or defending. Positions of the agent's own episodes that its search calls
clearly won for a side (the first one of an episode), played out four ways: the search for both sides,
the search for the side ahead against the baseline, the baseline for the side ahead against the search,
and the baseline for both. If the search wins them against the baseline as often and as fast as the
baseline does, and the games are long where the search defends, the agent's games are long because it
defends, not because it cannot finish. `finish` uses GPU 0.

Changes nothing of a run; writes to RUN/probe/endings.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import archive as A  # noqa: E402
from tkaz import lib, pieces, records  # noqa: E402
from tkaz import selfplay as sp  # noqa: E402

DISTANCES = [8, 16, 32, 64, 128, 256]
WITHIN = [64, 128, 256, 512, 1024]


def out_dir(run, *more):
    d = os.path.join(run, "probe", "endings", *more)
    os.makedirs(d, exist_ok=True)
    return d


def royals_of(enc, samples, with_pieces=False):
    """(royals of the side to move, of the other side) of sample records, each 1 to 3 (3: three or more);
    with_pieces: and the pieces of the two sides."""
    g = enc.encode(samples)["global"]
    own, other = np.argmax(g[:, 0:3], 1) + 1, np.argmax(g[:, 3:6], 1) + 1
    if with_pieces:
        return own, other, np.rint(g[:, 20] * 402).astype(int), np.rint(g[:, 21] * 402).astype(int)
    return own, other


def classes_of(a):
    """(edges, names) of the classes of pieces: those of the reports, or the ones given with --edges (the
    last edge is then the upper bound)."""
    if not a.edges:
        return pieces.EDGES + [1 << 30], pieces.NAMES
    edges = [int(x) for x in a.edges.split(",")]
    return edges, ["%d to %d" % (lo, hi - 1) for lo, hi in zip(edges[:-1], edges[1:])]


def result_for(row, side):
    """The result of a play-out for `side` (0 Sente): 1, -1, 0 without a winner, None if it was cut."""
    if row["end"] == "truncated":
        return None
    winner = int(row["winner"])
    return 0 if winner < 0 else (1 if winner == side else -1)


# ---------------------------------------------------------------- the baseline from endgame starts, by pieces

def samples_of(arc, enc, picks):
    """The sample records of archive entries (indices), in their order."""
    e = arc.entries[picks]
    out = np.zeros(len(picks), lib.SAMPLE)
    order = np.lexsort((e["ply"], e["offset"], e["file"]))
    at = 0
    while at < len(order):
        j = at
        while j < len(order) and e["file"][order[j]] == e["file"][order[at]] and e["offset"][order[j]] == e["offset"][order[at]]:
            j += 1
        group = order[at:j]
        game = records.read_game_at(arc.files[int(e["file"][group[0]])], int(e["offset"][group[0]]))
        plies, inverse = np.unique(e["ply"][group], return_inverse=True)
        samples, _royal, _fate = enc.replay(game.raw, plies.astype(np.uint32))
        out[group] = samples[inverse]
        at = j
    return out


def starts_main(a):
    import loop
    cfg = loop.config(a.run)
    d = out_dir(a.run, a.name)
    edges, names = classes_of(a)
    arc = A.Archive(os.path.join(a.run, a.series, "archive"), cfg["max_depth_m"], cfg["max_depth_e"], window=cfg["window"])
    en = arc.entries
    rng = np.random.default_rng(a.seed)
    cls = np.searchsorted(edges, en["pieces"], side="right") - 1        # -1 and len(names): outside the classes
    picks, source = [], []
    for c in range(len(names)):
        for name, sel in (("baseline", en["iteration"] == 0), ("self-play", (en["iteration"] >= 1) & (en["iteration"] <= a.last_iteration))):
            idx = np.nonzero((en["phase"] == A.E) & (cls == c) & sel)[0]
            take = rng.choice(idx, min(a.per_class, len(idx)), replace=False)
            picks += take.tolist()
            source += [name] * len(take)
    picks = np.array(picks)
    enc = lib.Encoder()
    samples = samples_of(arc, enc, picks)
    own, other, own_pieces, other_pieces = royals_of(enc, samples, True)
    jobs = os.path.join(d, "jobs.txt")
    with open(jobs, "w") as f:
        for job in range(len(picks)):
            f.write(enc.job_line(samples[job], job, 0, A.START_E, 0, a.limit).rstrip("\n") + "\n")
    json.dump({"edges": edges, "names": names}, open(os.path.join(d, "classes.json"), "w"))
    index = [{"class": int(cls[p]), "pieces": int(en["pieces"][p]), "pieces_by_side": [int(own_pieces[j]), int(other_pieces[j])], "since_royal": int(en["since_royal"][p]), "source": s, "mover": int(samples[j]["stm"]),
              "royals": [int(own[j]), int(other[j])], "e_depth": int(en["e_depth"][p]), "sample": samples[j].tobytes().hex()}
             for j, (p, s) in enumerate(zip(picks, source))]
    json.dump(index, open(os.path.join(d, "index.json"), "w"))
    for f in glob.glob(os.path.join(d, "*.tkg")):
        os.remove(f)
    out = sp.play(os.path.join(d, "play.log"), jobs=jobs, a="baseline", b="baseline", out=os.path.join(d, "g"), csv_path=os.path.join(d, "games.csv"),
                  threads=a.threads, slots=4, seed=a.seed)
    print(out.strip().splitlines()[0])
    starts_table(a.run, a.name)


def starts_table(run, name="starts"):
    d = out_dir(run, name)
    names = json.load(open(os.path.join(d, "classes.json")))["names"] if os.path.exists(os.path.join(d, "classes.json")) else pieces.NAMES
    index = json.load(open(os.path.join(d, "index.json")))
    games = {int(r["job"]): r for r in sp.read_csv(os.path.join(d, "games.csv"))}
    result = {}
    print("\nThe baseline against itself from endgame starts of the archive, to the end of the game by the rules.\n")
    print("| Pieces on the board | Starts from | Games | A side wins | No winner at the move limit | No winner otherwise | Mean plies | Median | "
          "Ended within 512 plies | Within 1,024 |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")

    def line(label, source, jobs):
        if not jobs:
            return None
        rows = [games[j] for j in jobs]
        plies = np.array([int(r["plies"]) for r in rows])
        won = np.array([int(r["winner"]) >= 0 for r in rows])
        limit = np.array([r["end"] == "move-limit" for r in rows])
        s = {"games": len(rows), "won": float(won.mean()), "move_limit": float(limit.mean()), "no_winner_otherwise": float((~won & ~limit).mean()),
             "mean_plies": float(plies.mean()), "median_plies": float(np.median(plies)), "within_512": float((plies <= 512).mean()),
             "within_1024": float((plies <= 1024).mean()), "ends": {e: int(sum(r["end"] == e for r in rows)) for e in sorted(set(r["end"] for r in rows))}}
        print("| %s | %s | %d | %.0f %% | %.0f %% | %.0f %% | %.0f | %.0f | %.0f %% | %.0f %% |" % (
            label, source, s["games"], 100 * s["won"], 100 * s["move_limit"], 100 * s["no_winner_otherwise"], s["mean_plies"], s["median_plies"],
            100 * s["within_512"], 100 * s["within_1024"]))
        return s

    for c, name in enumerate(names):
        for source in ("baseline", "self-play"):
            result["%s, %s" % (name, source)] = line(name, "games of the " + source if source == "baseline" else source,
                                                    [j for j, x in enumerate(index) if x["class"] == c and x["source"] == source])
    print("\nThe same by the royals of the two sides, where the board has fewer than 60 pieces and where it has 60 or more.\n")
    print("| Pieces on the board | Royals: side to move, other side | Games | A side wins | No winner at the move limit | No winner otherwise | Mean plies | Median | "
          "Ended within 512 plies | Within 1,024 |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for label, sel in (("fewer than 60", lambda x: x["pieces"] < 60), ("60 or more", lambda x: x["pieces"] >= 60)):
        for royals in ([1, 1], [2, 1], [1, 2], [2, 2]):
            result["%s, royals %s" % (label, royals)] = line(label, "%d, %d" % tuple(royals),
                                                              [j for j, x in enumerate(index) if sel(x) and x["royals"] == royals])
    json.dump(result, open(os.path.join(d, "result.json"), "w"), indent=1)


def outcome_of(net_path, samples, batch=256):
    """A network's probabilities of a win, no winner and a loss for the side to move, for sample records."""
    import torch
    import loop
    from tkaz import gpu, train
    device = gpu.require_one_gpu()
    net, _ck = loop.load_net(net_path, device)
    net.eval()
    enc = lib.Encoder(threads=8)
    out = []
    with torch.no_grad():
        for a in range(0, len(samples), batch):
            b, _ = train.to_torch(enc.encode(samples[a:a + batch]), None, device)
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                out.append(torch.softmax(net(b)["value"].float(), 1).cpu().numpy())
    return np.concatenate(out)


def value_main(a):
    """The networks' value at the starts of `starts` next to the baseline's results from them, by pieces:
    whether a network knows where games have no winner. GPU 0."""
    d = out_dir(a.run, a.name)
    names = json.load(open(os.path.join(d, "classes.json")))["names"]
    index = json.load(open(os.path.join(d, "index.json")))
    games = {int(r["job"]): r for r in sp.read_csv(os.path.join(d, "games.csv"))}
    samples = np.frombuffer(b"".join(bytes.fromhex(x["sample"]) for x in index), lib.SAMPLE)
    res = np.array([result_for(games[j], x["mover"]) for j, x in enumerate(index)])
    cls = np.array([x["class"] for x in index])
    nets = [x.split("=", 1) for x in a.nets.split(",")]
    probs = {label: outcome_of(path, samples) for label, path in nets}
    result = {}
    print("The baseline's results from endgame starts, for the side to move, and the networks' value of the start.\n")
    print("| Pieces on the board | Starts | Baseline: the side to move wins, no winner, loses | %s |" % " | ".join(
        "%s: win, no winner, loss | its W - L less the baseline's, mean absolute" % label for label, _ in nets))
    print("| --- | --- | --- |%s" % (" --- | --- |" * len(nets)))
    for c, name in enumerate(names):
        m = cls == c
        if not m.any():
            continue
        r = res[m]
        row = {"starts": int(m.sum()), "baseline": [float((r == 1).mean()), float((r == 0).mean()), float((r == -1).mean())]}
        cells = []
        for label, _ in nets:
            p = probs[label][m]
            row[label] = {"mean": [float(x) for x in p.mean(0)], "abs_error": float(np.abs((p[:, 0] - p[:, 2]) - r).mean()),
                          "correlation": float(np.corrcoef(p[:, 0] - p[:, 2], r)[0, 1])}
            cells.append("%.0f %%, %.0f %%, %.0f %% | %.2f" % (100 * p[:, 0].mean(), 100 * p[:, 1].mean(), 100 * p[:, 2].mean(), row[label]["abs_error"]))
        result[name] = row
        print("| %s | %d | %.0f %%, %.0f %%, %.0f %% | %s |" % (name, m.sum(), 100 * row["baseline"][0], 100 * row["baseline"][1], 100 * row["baseline"][2], " | ".join(cells)))
    json.dump(result, open(os.path.join(d, "value.json"), "w"), indent=1)


# ---------------------------------------------------------------- positions near the end of the baseline's games

def positions_main(a):
    """Of `--games` games of the baseline that a side won (chunk c00, which no network trained on): the
    positions DISTANCES plies before the end."""
    enc = lib.Encoder()
    rng = np.random.default_rng(a.seed)
    files = sorted(glob.glob(os.path.join(a.run, "baseline", "games", a.chunk + "-*.tkg")))
    need = max(DISTANCES) + 1
    out = []
    for path in rng.permutation(files):
        games = [g for g in records.read_games(path) if g.moves > need and int(g.header["end"]) == records.END_ROYALS and int(g.header["winner"]) >= 0]
        for k in rng.permutation(len(games))[:a.per_file]:
            g = games[k]
            n = g.moves
            s = enc.scan(g.raw, n, False, 0)
            took = np.nonzero(s["royals_taken"] > 0)[0]
            plies = np.array(sorted(n - dist for dist in DISTANCES), np.uint32)          # in the order of the game
            samples, _royal, _fate = enc.replay(g.raw, plies)
            samples = samples[::-1]
            own, other = royals_of(enc, samples)
            for i, dist in enumerate(DISTANCES):
                t = n - dist
                out.append({"game": len(out) // len(DISTANCES), "distance": dist, "winner": int(g.header["winner"]), "mover": int(samples[i]["stm"]),
                            "pieces": int(s["pieces"][t].sum()), "since_royal": int(t - took[0] - 1) if len(took) and t > took[0] else -1,
                            "royals": [int(own[i]), int(other[i])], "plies_of_game": int(n), "sample": samples[i].tobytes().hex()})
            if len(out) >= a.games * len(DISTANCES):
                break
        if len(out) >= a.games * len(DISTANCES):
            break
    path = os.path.join(out_dir(a.run, "near"), "positions.json")
    json.dump(out, open(path, "w"))
    print("%s: %d positions of %d games" % (path, len(out), len(out) // len(DISTANCES)))


def near_main(a):
    import loop
    cfg = loop.config(a.run)
    positions = json.load(open(os.path.join(out_dir(a.run, "near"), "positions.json")))
    d = out_dir(a.run, "near", a.name)
    enc = lib.Encoder()
    jobs = os.path.join(d, "jobs.txt")
    with open(jobs, "w") as f:
        for job, p in enumerate(positions):
            f.write(enc.job_line(np.frombuffer(bytes.fromhex(p["sample"]), lib.SAMPLE), job, 0, A.START_E, 0, a.cut).rstrip("\n") + "\n")
    for f in glob.glob(os.path.join(d, "*.tkg")):
        os.remove(f)
    if a.baseline:
        out = sp.play(os.path.join(d, "play.log"), jobs=jobs, a="baseline", b="baseline", out=os.path.join(d, "g"), csv_path=os.path.join(d, "games.csv"),
                      threads=a.threads, slots=4, seed=a.seed, extra=["--bare-royals-end"])
        what = {"player": "baseline", "cut": a.cut}
    else:
        extra = loop.selfplay_options(cfg)
        with sp.Server({0: a.net}, os.path.join(d, "server.log")) as server:
            out = sp.play(os.path.join(d, "play.log"), jobs=jobs, a="net:0", b="net:0", server=server.address, out=os.path.join(d, "g"),
                          csv_path=os.path.join(d, "games.csv"), threads=cfg["threads"], slots=cfg["slots"], seed=a.seed, extra=extra)
        what = {"player": "search", "net": a.net, "options": extra, "cut": a.cut}
    json.dump(what, open(os.path.join(d, "what.json"), "w"))
    print(out.strip().splitlines()[0])


def near_summary(run, name):
    """By distance: of the play-outs of a player, the shares that ended with a result of the game within
    WITHIN plies and at all, who won, and the length of those that ended."""
    positions = json.load(open(os.path.join(out_dir(run, "near"), "positions.json")))
    d = os.path.join(out_dir(run, "near"), name)
    games = {int(r["job"]): r for r in sp.read_csv(os.path.join(d, "games.csv"))}
    cut = json.load(open(os.path.join(d, "what.json")))["cut"]
    out = {}
    for dist in DISTANCES:
        jobs = [j for j, p in enumerate(positions) if p["distance"] == dist and j in games]
        res = [result_for(games[j], positions[j]["winner"]) for j in jobs]
        plies = np.array([int(games[j]["plies"]) for j in jobs])
        ended = np.array([r is not None for r in res])
        n = len(jobs)
        out[dist] = {"positions": n, "cut_at": cut, "ended": float(ended.mean()),
                     "within": {w: float((ended & (plies <= w)).mean()) for w in WITHIN if w <= cut},
                     "same_side_wins": float(np.mean([r == 1 for r in res])), "other_side_wins": float(np.mean([r == -1 for r in res])),
                     "no_winner": float(np.mean([r == 0 for r in res])),
                     "median_plies_of_ended": float(np.median(plies[ended])) if ended.any() else None,
                     "pieces_median": float(np.median([positions[j]["pieces"] for j in jobs])),
                     "royal_has_fallen": float(np.mean([positions[j]["since_royal"] >= 0 for j in jobs]))}
    return out


def table_main(a):
    base = out_dir(a.run, "near")
    if a.players:
        players = [x.split("=", 1) for x in a.players.split(",")]
    else:
        players = [(n, n) for n in sorted(os.listdir(base)) if os.path.exists(os.path.join(base, n, "games.csv"))]
    result = {}
    first = True
    for label, name in players:
        s = near_summary(a.run, name)
        result[label] = s
        if first:
            print("Positions of the baseline's games before their end (games a side won).\n")
            print("| Plies before the end of the game | Positions | Pieces on the board, median | A royal has fallen already |")
            print("| --- | --- | --- | --- |")
            for dist in DISTANCES:
                print("| %d | %d | %.0f | %.0f %% |" % (dist, s[dist]["positions"], s[dist]["pieces_median"], 100 * s[dist]["royal_has_fallen"]))
            first = False
        within = [w for w in WITHIN if w <= s[DISTANCES[0]]["cut_at"]]
        print("\nPlayed out by %s, cut after %d plies.\n" % (label, s[DISTANCES[0]]["cut_at"]))
        print("| Plies before the end of the game | Ended with a result within %s plies | Ended at all | The side that won the game wins | The other side | "
              "No winner | Median plies of those that ended |" % ", ".join(str(w) for w in within))
        print("| --- | --- | --- | --- | --- | --- | --- |")
        for dist in DISTANCES:
            x = s[dist]
            print("| %d | %s | %.0f %% | %.0f %% | %.0f %% | %.0f %% | %s |" % (
                dist, ", ".join("%.0f %%" % (100 * x["within"][w]) for w in within), 100 * x["ended"], 100 * x["same_side_wins"],
                100 * x["other_side_wins"], 100 * x["no_winner"], "-" if x["median_plies_of_ended"] is None else "%.0f" % x["median_plies_of_ended"]))
    json.dump(result, open(os.path.join(base, "result.json"), "w"), indent=1)


# ---------------------------------------------------------------- finishing or defending

ARMS = [("search_search", "search", "search"), ("search_baseline", "search", "baseline"), ("baseline_search", "baseline", "search"),
        ("baseline_baseline", "baseline", "baseline")]          # folder, who plays the side ahead, who defends
LEAD_EDGES, LEAD_NAMES = [0, 60, 250, 1 << 30], ["fewer than 60", "60 to 249", "250 or more"]


def leads_main(a):
    """The first searched position of an episode whose search value is at least --value for a side, of
    --positions episodes drawn at random among those that have one."""
    from tkaz import rows
    import loop
    enc = lib.Encoder()
    block = rows.Block(os.path.join(loop.iteration_dir(a.run, a.series, a.iteration), "rows"))
    found = []
    for p, part in enumerate(block.rows):
        v = np.asarray(part["mix"][:, 0]) - np.asarray(part["mix"][:, 2])
        ok = (np.asarray(part["kind"]) == records.KIND_SEARCHED) & (np.abs(v) >= a.value)
        game, ply = np.asarray(part["game"]), np.asarray(part["ply"])
        for g in np.unique(game[ok]):
            sel = np.nonzero(ok & (game == g))[0]
            found.append((p, int(sel[np.argmin(ply[sel])])))
    rng = np.random.default_rng(a.seed)
    episodes = len(set((p, int(g)) for p, part in enumerate(block.rows) for g in np.unique(np.asarray(part["game"]))))
    picks = [found[k] for k in sorted(rng.choice(len(found), min(a.positions, len(found)), replace=False))]
    out = []
    for p, k in picks:
        r = block.rows[p][k]
        v = float(r["mix"][0] - r["mix"][2])
        stm = int(r["sample"]["stm"])
        leader = stm if v > 0 else 1 - stm
        result = int(r["sample"]["result"]) * (1 if leader == stm else -1)          # of the episode, for the side ahead
        _own, _other, n_own, n_other = royals_of(enc, np.array([r["sample"]]), with_pieces=True)
        own, other = royals_of(enc, np.array([r["sample"]]))
        out.append({"part": p, "game": int(r["game"]), "ply": int(r["ply"]), "start_kind": A.START_NAMES.get(int(r["start_kind"]), "?"),
                    "value": abs(v), "leader": leader, "leader_moves": leader == stm, "pieces": int(n_own[0] + n_other[0]),
                    "royals_leader": int(own[0] if leader == stm else other[0]), "royals_other": int(other[0] if leader == stm else own[0]),
                    "episode_end": records.END_NAMES[int(r["end"])], "episode_result": result, "episode_plies_to_end": int(r["plies_to_end"]),
                    "sample": r["sample"].tobytes().hex()})
    d = out_dir(a.run, a.name)
    json.dump({"series": a.series, "iteration": a.iteration, "value": a.value, "episodes": episodes, "episodes_with_a_lead": len(found), "positions": out},
              open(os.path.join(d, "positions.json"), "w"))
    print("%s: %d positions; %d of the %d episodes of iteration %d have a searched position with a value of %.2f or more for a side" % (
        os.path.join(d, "positions.json"), len(out), len(found), episodes, a.iteration, a.value))


def finish_main(a):
    import loop
    cfg = loop.config(a.run)
    d = out_dir(a.run, a.name)
    arms = a.arms.split(",") if a.arms else [n for n, _l, _d in ARMS]
    positions = json.load(open(os.path.join(d, "positions.json")))["positions"]
    enc = lib.Encoder()
    samples = [np.frombuffer(bytes.fromhex(p["sample"]), lib.SAMPLE) for p in positions]

    def jobs_of(name, agent_of_leader):
        """One job a position; agent_of_leader: the agent (0: a, 1: b) that plays the side ahead."""
        path = os.path.join(d, name + ".jobs.txt")
        with open(path, "w") as f:
            for job, p in enumerate(positions):
                sente_agent = agent_of_leader if p["leader"] == 0 else 1 - agent_of_leader
                f.write(enc.job_line(samples[job], job, 0, A.START_E, sente_agent, a.cut).rstrip("\n") + "\n")
        return path

    extra = loop.selfplay_options(cfg)
    done = lambda name: os.path.exists(os.path.join(d, name + ".csv"))
    if "baseline_baseline" in arms and not done("baseline_baseline"):
        sp.play(os.path.join(d, "play.log"), jobs=jobs_of("baseline_baseline", 0), a="baseline", b="baseline", csv_path=os.path.join(d, "baseline_baseline.csv.tmp"),
                threads=a.threads, slots=4, seed=a.seed, extra=["--bare-royals-end"])
        os.replace(os.path.join(d, "baseline_baseline.csv.tmp"), os.path.join(d, "baseline_baseline.csv"))
    if a.baseline_only:
        return
    if not all(done(n) for n in arms):
        with sp.Server({0: a.net}, os.path.join(d, "server.log")) as server:
            for name, kw in (("search_search", dict(a="net:0", b="net:0", jobs=jobs_of("search_search", 0))),
                             ("search_baseline", dict(a="net:0", b="baseline", jobs=jobs_of("search_baseline", 0))),
                             ("baseline_search", dict(a="net:0", b="baseline", jobs=jobs_of("baseline_search", 1)))):
                if done(name) or name not in arms:
                    continue
                out = sp.play(os.path.join(d, "play.log"), server=server.address, csv_path=os.path.join(d, name + ".csv.tmp"), threads=cfg["threads"],
                              slots=cfg["slots"], seed=a.seed, extra=extra, **kw)
                os.replace(os.path.join(d, name + ".csv.tmp"), os.path.join(d, name + ".csv"))
                print(name + ": " + out.strip().splitlines()[0], flush=True)
    json.dump({"net": a.net, "options": extra, "cut": a.cut, "arms": arms}, open(os.path.join(d, "what.json"), "w"))
    finish_table(a.run, a.name)


def finish_summary(run, name="finish"):
    d = out_dir(run, name)
    head = json.load(open(os.path.join(d, "positions.json")))
    positions = head["positions"]
    what = json.load(open(os.path.join(d, "what.json")))
    cut, arms = what["cut"], what.get("arms", [n for n, _l, _d in ARMS])
    pieces_of = np.array([p["pieces"] for p in positions])
    groups = [("all", np.ones(len(positions), bool))] + [(n, (pieces_of >= lo) & (pieces_of < hi)) for n, lo, hi in zip(LEAD_NAMES, LEAD_EDGES[:-1], LEAD_EDGES[1:])]
    out = {"cut": cut, "positions": len(positions), "value": head["value"], "episodes": head["episodes"], "episodes_with_a_lead": head["episodes_with_a_lead"], "arms": {}}
    won_within = {}
    for name, lead, defend in ARMS:
        if name not in arms:
            continue
        games = {int(r["job"]): r for r in sp.read_csv(os.path.join(d, name + ".csv"))}
        res = np.array([{None: 2, 1: 1, 0: 0, -1: -1}[result_for(games[j], p["leader"])] for j, p in enumerate(positions)])
        plies = np.array([int(games[j]["plies"]) for j in range(len(positions))])
        arm = {}
        for group, sel in groups:
            n = int(sel.sum())
            won = sel & (res == 1)
            arm[group] = {"positions": n, "ahead_wins": float(won.sum() / n), "no_winner": float((sel & (res == 0)).sum() / n),
                          "ahead_loses": float((sel & (res == -1)).sum() / n), "cut": float((sel & (res == 2)).sum() / n),
                          "ahead_wins_within": {w: float((won & (plies <= w)).sum() / n) for w in (128, 512, 1024) if w <= cut},
                          "plies_of_wins": [float(x) for x in np.percentile(plies[won], [25, 50, 75])] if won.any() else None,
                          "mean_plies": float(plies[sel].mean())}
        out["arms"][name] = dict(arm, ahead=lead, defends=defend)
        won_within[name] = {w: (res == 1) & (plies <= w) for w in (512, 1024, cut)}
    # condition (2') of the method (training v0.3, 3.3): the search as the side ahead against the baseline as the
    # defender wins within 1,024 plies at least as often as the baseline does, position by position
    if "search_baseline" in won_within and "baseline_baseline" in won_within:
        out["search_less_baseline_against_the_baseline"] = {}
        for w in (512, 1024, cut):
            dd = won_within["search_baseline"][w].astype(float) - won_within["baseline_baseline"][w].astype(float)
            out["search_less_baseline_against_the_baseline"][w] = {"search": float(won_within["search_baseline"][w].mean()), "baseline": float(won_within["baseline_baseline"][w].mean()),
                                                                   "difference": float(dd.mean()), "standard_error": float(dd.std(ddof=1) / np.sqrt(len(dd)))}
        c = out["search_less_baseline_against_the_baseline"][1024]
        out["condition_2"] = bool(c["difference"] >= -2 * c["standard_error"])
    # the episodes themselves, for the side ahead
    res = np.array([2 if p["episode_end"] == "truncated" else p["episode_result"] for p in positions])
    out["episodes_themselves"] = {group: {"positions": int(sel.sum()), "ahead_wins": float((sel & (res == 1)).mean() / sel.mean()), "no_winner": float((sel & (res == 0)).mean() / sel.mean()),
                                          "ahead_loses": float((sel & (res == -1)).mean() / sel.mean()), "cut": float((sel & (res == 2)).mean() / sel.mean())} for group, sel in groups}
    # position by position: the two players as the side ahead against the same defender, and as defender against the same side ahead
    return out


def finish_table(run, name="finish"):
    s = finish_summary(run, name)
    json.dump(s, open(os.path.join(out_dir(run, name), "result.json"), "w"), indent=1)
    f = lambda x: "%.0f %%" % (100 * x)
    q = lambda x: "-" if x is None else "%.0f (%.0f to %.0f)" % (x[1], x[0], x[2])
    print("%d positions with a search value of %.2f or more for a side (%d of %d episodes have one); play-outs cut after %d plies" % (
        s["positions"], s["value"], s["episodes_with_a_lead"], s["episodes"], s["cut"]))
    for group in ["all"] + LEAD_NAMES:
        n = next(iter(s["arms"].values()))[group]["positions"]
        if not n:
            continue
        print("\npieces on the board: %s (%d positions)\n" % (group, n))
        print("| The side ahead | The defender | The side ahead wins | within 128 plies | within 512 | within 1,024 | No winner | The defender wins | Cut | Plies of the wins, median (quartiles) |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for name, lead, defend in ARMS:
            if name not in s["arms"]:
                continue
            r = s["arms"][name][group]
            print("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (lead, defend, f(r["ahead_wins"]), f(r["ahead_wins_within"][128]), f(r["ahead_wins_within"][512]),
                                                                   f(r["ahead_wins_within"][1024]), f(r["no_winner"]), f(r["ahead_loses"]), f(r["cut"]), q(r["plies_of_wins"])))
        e = s["episodes_themselves"][group]
        print("| the episode itself | | %s | | | | %s | %s | %s | |" % (f(e["ahead_wins"]), f(e["no_winner"]), f(e["ahead_loses"]), f(e["cut"])))
    if "condition_2" in s:
        c = s["search_less_baseline_against_the_baseline"]
        print("\nagainst the baseline as the defender, the search less the baseline as the side ahead: " + "; ".join(
            "within %s plies %+.1f ± %.1f points" % (w, 100 * c[w]["difference"], 100 * c[w]["standard_error"]) for w in c) +
            ". Condition (2') %s." % ("holds" if s["condition_2"] else "does not hold"))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("starts")
    s.add_argument("--run", required=True)
    s.add_argument("--series", default="iter2")
    s.add_argument("--last-iteration", type=int, default=2, help="self-play entries of iterations 1 to this")
    s.add_argument("--per-class", type=int, default=200, help="starts of each class of pieces from each source")
    s.add_argument("--limit", type=int, default=10000, help="plies of a play-out at most (the move limit of the game ends it before)")
    s.add_argument("--threads", type=int, default=20)
    s.add_argument("--seed", type=int, default=20261211)
    s.add_argument("--table", action="store_true", help="print the table of an earlier run only")
    s.add_argument("--name", default="starts", help="the folder of the measurement")
    s.add_argument("--edges", default=None, help="other classes of pieces: their edges, comma separated; the last is the upper bound")
    p = sub.add_parser("positions")
    p.add_argument("--run", required=True)
    p.add_argument("--games", type=int, default=120)
    p.add_argument("--chunk", default="c00")
    p.add_argument("--per-file", type=int, default=4)
    p.add_argument("--seed", type=int, default=20261211)
    n = sub.add_parser("near")
    n.add_argument("--run", required=True)
    n.add_argument("--name", required=True)
    n.add_argument("--net", default=None)
    n.add_argument("--baseline", action="store_true")
    n.add_argument("--cut", type=int, default=1536)
    n.add_argument("--threads", type=int, default=20)
    n.add_argument("--seed", type=int, default=20261211)
    v = sub.add_parser("value")
    v.add_argument("--run", required=True)
    v.add_argument("--name", default="starts")
    v.add_argument("--nets", required=True, help="label=path of the networks, comma separated")
    le = sub.add_parser("leads")
    le.add_argument("--run", required=True)
    le.add_argument("--series", default="iter2")
    le.add_argument("--iteration", type=int, default=12)
    le.add_argument("--positions", type=int, default=400)
    le.add_argument("--value", type=float, default=0.9, help="the search value (win less loss) for a side, at least")
    le.add_argument("--seed", type=int, default=20261212)
    le.add_argument("--name", default="finish", help="the folder of the test in RUN/probe/endings")
    fi = sub.add_parser("finish")
    fi.add_argument("--run", required=True)
    fi.add_argument("--name", default="finish")
    fi.add_argument("--arms", default=None, help="the pairings to play, comma separated (default: all four): " + ", ".join(n for n, _l, _d in ARMS))
    fi.add_argument("--net", default=None)
    fi.add_argument("--cut", type=int, default=2048)
    fi.add_argument("--threads", type=int, default=20)
    fi.add_argument("--seed", type=int, default=20261212)
    fi.add_argument("--table", action="store_true", help="print the table of an earlier run only")
    fi.add_argument("--baseline-only", action="store_true", help="the play-outs of the baseline against itself only (no GPU)")
    t = sub.add_parser("table")
    t.add_argument("--run", required=True)
    t.add_argument("--players", default=None, help="label=folder of the play-outs to show, comma separated (default: every folder)")
    a = ap.parse_args()
    a.run = os.path.abspath(a.run)
    if a.cmd == "starts" and a.table:
        return starts_table(a.run, a.name)
    if a.cmd == "near" and not a.baseline and not a.net:
        ap.error("near needs --net or --baseline")
    if a.cmd == "finish" and a.table:
        return finish_table(a.run, a.name)
    return {"starts": starts_main, "positions": positions_main, "near": near_main, "table": table_main, "value": value_main,
            "leads": leads_main, "finish": finish_main}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
