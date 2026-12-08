#!/usr/bin/env python3
"""Generate the C++ piece tables from taikyoku_pieces.json.

Writes engine/src/piece_data.inc. Nothing in that file is written by hand.
The conventions of the JSON are taken from its `notes` (two code systems,
99 = unlimited, leaps are [right, forward], the two `special` names); the
script stops if `notes` does not say what it relies on.

Usage (from anywhere):
    python3 engine/scripts/gen_tables.py           # rewrite the file
    python3 engine/scripts/gen_tables.py --check   # exit 1 if the file is out of date
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(os.path.dirname(HERE), "src", "piece_data.inc")

# owner-frame directions in the order the C++ code uses, as (right, forward)
DIRS = [("F", (0, 1)), ("B", (0, -1)), ("L", (-1, 0)), ("R", (1, 0)),
        ("FL", (-1, 1)), ("FR", (1, 1)), ("BL", (-1, -1)), ("BR", (1, -1))]
DIR_INDEX = {name: i for i, (name, _) in enumerate(DIRS)}


def die(msg):
    sys.exit("gen_tables.py: " + msg)


def main():
    with open(os.path.join(ROOT, "taikyoku_pieces.json"), encoding="utf-8") as f:
        data = json.load(f)
    notes = data["notes"]
    kinds = data["kinds"]
    special = data["special"]

    # --- conventions, from notes
    m = re.search(r"maximum distance, (\d+) meaning unlimited", notes["move_structure"])
    if not m:
        die("notes.move_structure does not give the value for an unlimited slide")
    unlimited = int(m.group(1))
    if "[right, forward]" not in notes["move_structure"]:
        die("notes.move_structure does not give the order of a leap")
    m = re.search(r"`(\w+)` \(landing sequences;.*? or `(\w+)` \(the Wooden dove", notes["move_structure"])
    if not m:
        die("notes.move_structure does not name the special moves")
    sp_eagle, sp_dove = m.group(1), m.group(2)
    if "keys of `kinds` and the field `promotes_to` are internal t_codes" not in notes["codes"]:
        die("notes.codes does not say which fields are t_codes")
    version = notes.get("version", "")

    # --- the 404 notations: 209 unpromoted codes in JSON order, then the 195 promoted ones
    base = [v for v in kinds.values() if v["sfen"]]
    if len(base) != 209 or len({v["sfen"] for v in base}) != 209:
        die("expected 209 distinct SFEN codes")
    for v in base:
        if not re.fullmatch(r"[A-Z]{2}", v["sfen"]):
            die("bad SFEN code %r" % v["sfen"])
    promotable = [v for v in base if v["promotes_to"] is not None]
    if len(promotable) != 195:
        die("expected 195 promotable kinds")
    index = {v["sfen"]: i for i, v in enumerate(base)}
    for i, v in enumerate(promotable):
        index["+" + v["sfen"]] = 209 + i
        if v["promotes_to"] not in kinds:            # promotes_to is a t_code: look it up among the keys
            die("promotes_to %r of %s is not a kind" % (v["promotes_to"], v["sfen"]))
        if v.get("promoted_notation") != "+" + v["sfen"]:
            die("promoted_notation of %s" % v["sfen"])

    tier = {}
    for t, names in special["range_capture_ranks"].items():
        for n in names:
            if n not in index:
                die("unknown notation %r in range_capture_ranks" % n)
            tier[n] = int(t)
    royals = set(special["royals"])
    if not royals <= set(index):
        die("unknown notation in royals")
    if set(special["no_promotion"]) != {v["sfen"] for v in base if v["promotes_to"] is None}:
        die("special.no_promotion does not match promotes_to")

    rows = []      # one per notation
    leaps_flat = []
    max_leaps = 0
    notations = [(v["sfen"], v, v) for v in base] + \
                [("+" + v["sfen"], v, kinds[v["promotes_to"]]) for v in promotable]
    for name, origin, kind in notations:
        mv = kind["move"]
        if set(mv) != {"slides", "leaps", "fly", "jump3", "rangecap", "hook", "lion", "special"}:
            die("unexpected keys in move of %s" % name)
        limits = [0] * 8
        for d, dist in mv["slides"].items():
            if dist != unlimited and not 1 <= dist <= 35:
                die("slide distance %r of %s" % (dist, name))
            limits[DIR_INDEX[d]] = 255 if dist == unlimited else dist

        def mask(key):
            out = 0
            for d in mv[key]:
                out |= 1 << DIR_INDEX[d]
            return out

        if mv["special"] not in (None, sp_eagle, sp_dove):
            die("unknown special %r of %s" % (mv["special"], name))
        sp = {None: 0, sp_dove: 1, sp_eagle: 2}[mv["special"]]
        first = len(leaps_flat)
        for r, f in mv["leaps"]:
            leaps_flat.append((r, f))
        max_leaps = max(max_leaps, len(mv["leaps"]))
        promoted = name.startswith("+")
        promotes_to = index["+" + name] if (not promoted and origin["promotes_to"] is not None) else -1
        rows.append('  {"%s", "%s", %d, %d, %d, %d, %d, %d, {%s}, %d, %d, %d, %d, %d, %d},'
                    % (name.lstrip("+"), kind["name"].replace('"', "'"), 1 if promoted else 0, promotes_to,
                       tier.get(name, 0), 1 if name in royals else 0, 1 if mv["lion"] else 0, sp,
                       ", ".join(str(x) for x in limits),
                       mask("fly"), mask("jump3"), mask("rangecap"), mask("hook"), first, len(mv["leaps"])))

    fe = special["free_eagle"]

    def seqs(key):
        out = []
        for q in fe[key]:
            if not re.fullmatch(r"[0-4]{1,4}", q):
                die("bad Free eagle sequence %r" % q)
            out.append('"%s"' % q)
        return ", ".join(out)

    # the forced-promotion table of the JSON, for the test that compares it with the rule
    forced = []
    for code, sq in sorted(special["forced_promotion"]["squares"].items()):
        forced.append('  {"%s", "%s", "%s"},' % (code, " ".join(sq["sente"]), " ".join(sq["gote"])))

    with open(os.path.join(ROOT, "taikyoku_startpos.sfen"), encoding="utf-8") as f:
        start = f.read().strip()
    if not re.fullmatch(r"[A-Za-z0-9+/]+ b - 1", start):
        die("unexpected content of taikyoku_startpos.sfen")

    lines = [
        "// GENERATED by engine/scripts/gen_tables.py from taikyoku_pieces.json and taikyoku_startpos.sfen — do not edit.",
        "// Data version: %s" % version.replace("\n", " "),
        "// Columns: code, name of the kind it moves as, promoted, index of the promoted notation (-1: cannot",
        "// promote), tier, royal, lion, special (0 none, 1 Wooden dove, 2 Free eagle), slide limits in the order",
        "// F B L R FL FR BL BR (0 none, 255 unlimited), direction masks for ~, ~3, # and ^ (bit i = direction i),",
        "// first leap, number of leaps.",
        "static const int kNotations = %d;" % len(rows),
        "static const int kUnpromoted = %d;" % len(base),
        "static const NotationData kNotationData[] = {",
    ] + rows + [
        "};",
        "// Leaps as (right, forward) in the owner's view.",
        "static const signed char kLeaps[][2] = {",
        "  " + ", ".join("{%d, %d}" % lf for lf in leaps_flat),
        "};",
        "// Free eagle landing sequences (spec 5.6): digits are distances from the origin, 0 = the origin.",
        "static const char* const kEagleOther[] = {%s};" % seqs("F_B_L_R_BL_BR"),
        "static const char* const kEagleDiagForward[] = {%s};" % seqs("FL_FR"),
        "// special.forced_promotion.squares of the JSON (code, Sente squares, Gote squares). The engine does",
        "// not use this table: forced promotion is computed from the rule. A test compares the two.",
        "static const ForcedRow kForcedJson[] = {",
    ] + forced + ["};", "// The initial position (taikyoku_startpos.sfen).", 'static const char kStartSfenData[] = "%s";' % start, ""]
    text = "\n".join(lines)
    if "--check" in sys.argv:
        with open(OUT, encoding="utf-8") as f:
            if f.read() != text:
                die("%s is out of date" % OUT)
        print("piece_data.inc is up to date")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote %s: %d notations, %d leaps (at most %d per kind)" % (OUT, len(rows), len(leaps_flat), max_leaps))


if __name__ == "__main__":
    main()
