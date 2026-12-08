#!/usr/bin/env python3
"""Piece values from mobility measured in the positions of games.

Input: the table printed by `tk-az mobility` (for every notation: how many squares a piece
of it can move to where it stands, averaged over positions of games, and the same on an
empty board). Output: az/data/piece_values.tsv, read by the C++ side and by the encoder.

  value = (1 + m) / (1 + m of the Pawn)

where m is the mobility of the kind the piece moves as: pieces that move alike have one
value. A kind seen fewer than MIN_SAMPLES times gets m from its empty-board mobility by a
straight-line fit, in logarithms, over the kinds that were seen often enough.

Royals are not valued by mobility. A royal is worth ROYAL times the most valuable other
piece while its side has a second royal, and LAST_ROYAL times as its side's only royal.
Both factors are provisional, like the whole table: it is to be refitted on games of the
baseline player and then on self-play.

Usage: python3 az/scripts/make_values.py az/data/mobility_random.tsv [-o az/data/piece_values.tsv]
"""
import argparse
import math

MIN_SAMPLES = 2000
ROYAL = 3.0
LAST_ROYAL = 30.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mobility")
    ap.add_argument("-o", "--output", default="az/data/piece_values.tsv")
    args = ap.parse_args()

    rows, header = [], None
    comments = []
    for line in open(args.mobility, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("#"):
            comments.append(line)
            continue
        f = line.split("\t")
        if header is None:
            header = f
            continue
        r = dict(zip(header, f))
        r["samples"] = int(r["samples"])
        r["dest_mean"] = float(r["dest_mean"])
        r["empty_mean"] = float(r["empty_mean"])
        r["royal"] = r["royal"] == "1"
        rows.append(r)

    # pool the notations that move alike
    kinds = {}
    for r in rows:
        k = kinds.setdefault(r["kind"], {"samples": 0, "dest": 0.0, "empty": r["empty_mean"], "royal": r["royal"]})
        k["samples"] += r["samples"]
        k["dest"] += r["dest_mean"] * r["samples"]
        assert abs(k["empty"] - r["empty_mean"]) < 1e-6, r["kind"]
    seen = [k for k in kinds.values() if k["samples"] >= MIN_SAMPLES and not k["royal"]]
    xs = [math.log(1 + k["empty"]) for k in seen]
    ys = [math.log(1 + k["dest"] / k["samples"]) for k in seen]
    n = len(seen)
    mx, my = sum(xs) / n, sum(ys) / n
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    icept = my - slope * mx
    resid = math.sqrt(sum((y - (icept + slope * x)) ** 2 for x, y in zip(xs, ys)) / n)
    for k in kinds.values():
        if k["samples"] >= MIN_SAMPLES:
            k["m"] = k["dest"] / k["samples"]
            k["how"] = "measured"
        else:
            k["m"] = math.exp(icept + slope * math.log(1 + k["empty"])) - 1
            k["how"] = "fitted"
    pawn = kinds["Pawn"]["m"]
    for k in kinds.values():
        k["value"] = (1 + k["m"]) / (1 + pawn)
    top = max(k["value"] for k in kinds.values() if not k["royal"])
    royal, last = ROYAL * top, LAST_ROYAL * top
    fitted = sum(1 for k in kinds.values() if k["how"] == "fitted" and not k["royal"])

    with open(args.output, "w", encoding="utf-8") as out:
        out.write("# Piece values v0 (provisional): mobility where the pieces stand in games. Made by az/scripts/make_values.py.\n")
        for c in comments[:1]:
            out.write(c + "\n")
        out.write("# value = (1 + m) / (1 + m of the Pawn); m: squares the kind can move to, mean over those positions.\n")
        out.write("# %d kinds measured, %d fitted from the empty-board mobility: log(1 + m) = %.3f + %.3f log(1 + empty), residual %.2f.\n"
                  % (len(kinds) - fitted - sum(1 for k in kinds.values() if k["royal"]), fitted, icept, slope, resid))
        out.write("# A royal: %g times the most valuable other piece; as its side's last royal: %g times.\n" % (ROYAL, LAST_ROYAL))
        out.write("token\tvalue\tkind\tmobility\thow\tsamples_of_kind\n")
        for r in rows:
            k = kinds[r["kind"]]
            if k["royal"]:
                out.write("%s\t%.3f\t%s\t%.3f\troyal\t%d\n" % (r["token"], royal, r["kind"], k["dest"] / max(k["samples"], 1), k["samples"]))
            else:
                out.write("%s\t%.3f\t%s\t%.3f\t%s\t%d\n" % (r["token"], k["value"], r["kind"], k["m"], k["how"], k["samples"]))
        out.write("last_royal\t%.3f\n" % last)
    print("kinds: %d, fitted: %d, fit: log(1+m) = %.3f + %.3f log(1+empty), residual %.3f" % (len(kinds), fitted, icept, slope, resid))
    print("Pawn mobility %.3f; top value %.1f; royal %.1f; last royal %.1f" % (pawn, top, royal, last))
    vals = sorted(((k["value"], name) for name, k in kinds.items() if not k["royal"]), reverse=True)
    print("highest:", ", ".join("%s %.1f" % (n, v) for v, n in vals[:8]))
    print("lowest:", ", ".join("%s %.2f" % (n, v) for v, n in vals[-6:]))
    print("median %.2f" % vals[len(vals) // 2][0])


if __name__ == "__main__":
    main()
