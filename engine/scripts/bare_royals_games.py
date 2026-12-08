#!/usr/bin/env python3
"""How does the bare-royal table decide the games of the experiments that reached bare royals?

For every game of the three runs (without the flag, with the flag, without the mate checker)
that can have reached a position with exactly one royal on each side and no other piece, the
script replays the game from its seed (`taikyoku-engine replay`), follows the record through
the table (`taikyoku-engine tb records`) and reports the value of the first such position and
what came after it.

A game can have reached such a position if it ended with at most one piece on each side. The
games of the flag run that reached the move limit are followed further, with a limit of
1,000,000 plies, as in scripts/run_extras.sh.

Needs the CSV files of the runs in engine/data (see ../README.md, "Data that is not in the
repository") and the table (`taikyoku-engine tb generate engine/data/bare_royals.tkbr`).

Usage (from the project root):
    python3 engine/scripts/bare_royals_games.py [--jobs N] [--table FILE] [--tsv FILE] > engine/data/bare_royals_games.md
"""
import argparse
import collections
import concurrent.futures
import csv
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "engine", "data")
RUNS = [
    ("without the flag", "games_plain.csv", []),
    ("with the flag", "games_avoid.csv", ["--avoid"]),
    ("no mate checker", "games_nomate.csv", ["--no-mate"]),
]
FOLLOW_LIMIT = 1000000
FIELDS = ["game", "plies", "first_covered_ply", "first_covered_sfen", "first_covered_value", "covered",
          "covered_draws", "covered_decided", "first_decided_ply", "first_decided_value", "first_decided_sfen", "end"]


def royal_classes(sfen):
    """'King-like vs CP' for the board of an SFEN with two royals: Sente's first."""
    names = {"KI": "King-like", "+CP": "King-like", "CP": "CP", "+DE": "+DE"}
    board = sfen.split(" ")[0]
    found = {}
    i = 0
    while i < len(board):
        c = board[i]
        if c.isalpha() or c == "+":
            j = i + (3 if c == "+" else 2)
            token = board[i:j]
            found["sente" if token.upper() == token else "gote"] = names[token.upper()]
            i = j
        else:
            i += 1
    return found["sente"] + " vs " + found["gote"]


def follow(job):
    engine, table, run, row, limit, options = job
    replay = subprocess.Popen([engine, "replay", row["seed"], "--limit", str(limit)] + options,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    out = subprocess.run([engine, "tb", "records", table, "-"], stdin=replay.stdout, capture_output=True, text=True,
                         check=True).stdout
    replay.stdout.close()
    if replay.wait() != 0:
        raise RuntimeError("replay failed for seed " + row["seed"])
    lines = out.strip().split("\n")
    assert len(lines) == 2, lines
    r = dict(zip(FIELDS, lines[1].split("\t")))
    r.update(run=run, game=row["game"], seed=row["seed"], limit=str(limit), csv_plies=row["plies"], csv_end=row["end_reason"],
             csv_winner=row["winner"], csv_pieces=row["pieces_sente"] + "+" + row["pieces_gote"])
    return r


def table(header, rows):
    print("| " + " | ".join(header) + " |")
    print("| " + " | ".join("---" for _ in header) + " |")
    for row in rows:
        print("| " + " | ".join(str(x) for x in row) + " |")
    print()


def num(n):
    return "{:,}".format(n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--engine", default=os.path.join(ROOT, "engine", "build", "taikyoku-engine"))
    ap.add_argument("--table", default=os.path.join(DATA, "bare_royals.tkbr"))
    ap.add_argument("--tsv", help="also write one line per game to this file")
    args = ap.parse_args()

    jobs = []
    totals = {}
    for run, name, options in RUNS:
        path = os.path.join(DATA, name)
        if not os.path.exists(path):
            print("missing " + path, file=sys.stderr)
            return 1
        with open(path) as f:
            rows = list(csv.DictReader(f))
        totals[run] = len(rows)
        for row in rows:
            few = int(row["pieces_sente"]) <= 1 and int(row["pieces_gote"]) <= 1
            if row["end_reason"] == "move_limit":
                jobs.append((args.engine, args.table, run, row, FOLLOW_LIMIT, options))
            elif few:
                jobs.append((args.engine, args.table, run, row, int(row["limit"]), options))
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(follow, jobs))
    for r in results:   # the replay is the game of the CSV
        if r["limit"] != str(FOLLOW_LIMIT):
            assert r["plies"] == r["csv_plies"], r
    if args.tsv:
        keys = ["run", "game", "seed", "limit", "csv_plies", "csv_end", "csv_winner", "csv_pieces"] + FIELDS[1:]
        with open(args.tsv, "w") as f:
            f.write("\t".join(keys) + "\n")
            for r in results:
                f.write("\t".join(r[k] for k in keys) + "\n")

    print("# The games of the experiments that reached bare royals, seen through the table")
    print()
    print("Written by `engine/scripts/bare_royals_games.py`. \"Covered\" is a position with exactly one royal on each")
    print("side and no other piece: the positions of the table (`engine/data/bare_royals.md`).")
    print()
    rows = []
    for run, _, _ in RUNS:
        mine = [r for r in results if r["run"] == run]
        covered = [r for r in mine if r["first_covered_ply"] != "-1"]
        rows.append([run, num(totals[run]), num(len(mine)), num(len(covered)),
                     num(sum(1 for r in covered if r["first_covered_value"] == "draw")),
                     num(sum(1 for r in covered if r["first_covered_value"] != "draw")),
                     num(sum(1 for r in covered if r["covered_decided"] != "0"))])
    table(["run", "games", "followed (few pieces at the end, or at the limit)", "reach a covered position",
           "first covered position is a draw", "is decided", "games with a decided covered position at any time"], rows)

    for run, _, _ in RUNS:
        covered = [r for r in results if r["run"] == run and r["first_covered_ply"] != "-1"]
        if not covered:
            continue
        print("## " + run[0].upper() + run[1:])
        print()
        print("The first covered position of the %s games that reach one, by pair of royals (Sente's first) and value:" % num(len(covered)))
        print()
        count = collections.Counter((royal_classes(r["first_covered_sfen"]), r["first_covered_value"]) for r in covered)
        table(["royals", "value in the table", "games"], [[k[0], k[1], num(n)] for k, n in sorted(count.items())])
        plies = sorted(int(r["first_covered_ply"]) for r in covered)
        print("Ply of the first covered position: %s at the earliest, %s in the median, %s at the latest." % (
            num(plies[0]), num(plies[len(plies) // 2]), num(plies[-1])))
        print()
        print("What came after it:")
        print()
        ends = collections.Counter()
        for r in covered:
            first = "first covered position: " + ("draw" if r["first_covered_value"] == "draw" else "decided")
            later = "no decided position later" if r["covered_decided"] == "0" else (
                "decided position at once" if r["first_decided_ply"] == r["first_covered_ply"] else "a decided position later")
            end = r["end"] if r["end"] != "ongoing" else "ongoing after %s plies" % num(int(r["limit"]))
            ends[(first, later, end)] += 1
        table(["first covered position", "afterwards", "end of the game", "games"],
              [[k[0].split(": ")[1], k[1], k[2], num(n)] for k, n in sorted(ends.items())])
        decided = [r for r in covered if r["covered_decided"] != "0"]
        if decided:
            print("The first decided position of the %s games that have one, by value:" % num(len(decided)))
            print()
            count = collections.Counter((royal_classes(r["first_decided_sfen"]), r["first_decided_value"]) for r in decided)
            table(["royals", "value in the table", "games"], [[k[0], k[1], num(n)] for k, n in sorted(count.items())])
        if 0 < len(decided) <= 20:
            print("These games:")
            print()
            table(["game", "plies", "first covered ply", "its value", "first decided ply", "its value", "position", "end"],
                  [[r["game"], num(int(r["plies"])), num(int(r["first_covered_ply"])), r["first_covered_value"],
                    num(int(r["first_decided_ply"])), r["first_decided_value"], "`" + r["first_decided_sfen"] + "`", r["end"]]
                   for r in sorted(decided, key=lambda r: int(r["game"]))])
        totalCovered = sum(int(r["covered"]) for r in covered)
        print("Covered positions visited in these games: %s, of which %s are draws in the table and %s are decided." % (
            num(totalCovered), num(sum(int(r["covered_draws"]) for r in covered)), num(sum(int(r["covered_decided"]) for r in covered))))
        print()

    # the positions at which --adjudicate-bare-royals ended a game (scripts/run_adjudication.sh)
    adjudicated = os.path.join(DATA, "games_avoid_undecided_adjudicated.csv")
    if os.path.exists(adjudicated):
        with open(adjudicated) as f:
            rows = [r for r in csv.DictReader(f) if r["end_reason"] == "bare_royals_adjudicated"]
        by_game = {r["game"]: r for r in results if r["run"] == "with the flag"}
        print("## The positions at which `--adjudicate-bare-royals` ended a game")
        print()
        print("The %d games of `games_avoid_undecided_adjudicated.csv` that the option ended, at the limit of 50,000 plies." % len(rows))
        print("The option acts on the first position with royals only, which can have more than one royal on a side.")
        print()
        count = collections.Counter()
        for row in rows:
            r = by_game.get(row["game"])
            pieces = row["pieces_sente"] + " + " + row["pieces_gote"]
            if r is None:
                count[(pieces, "the game was not followed", "-")] += 1
            elif r["first_covered_ply"] == row["plies"]:
                count[(pieces, "covered", r["first_covered_value"])] += 1
            elif r["first_covered_ply"] == "-1":
                count[(pieces, "not covered, and no covered position later", "-")] += 1
            else:
                assert int(r["first_covered_ply"]) > int(row["plies"]), (r, row)
                count[(pieces, "not covered; a covered position later in the game", r["first_covered_value"])] += 1
        table(["royals at that position (Sente + Gote)", "the position", "value in the table (of the first covered position)", "games"],
              [[k[0], k[1], k[2], num(n)] for k, n in sorted(count.items())])
    return 0


if __name__ == "__main__":
    sys.exit(main())
