#!/usr/bin/env python3
"""Where the games of a match are won (az/REPORT_restart.md, section 11): the fall of the first royal.

    .venv/bin/python az/python/where.py --match "label=RUN/iter2/0004/strength/search_stage_a,..."

For every game of a match between two agents (records NAME-*.tkg, agent a is the first of the two):
the ply at which the first royal falls, which agent takes it, how often its taker wins, how long the
game goes on after it, and the material of the two sides on the way there. If agent a takes the first
royal more often than its opponent, it gains before the endgame; if it wins more often after taking
it than its opponent does after taking it, it gains in the endgame. No GPU.
"""
import argparse
import glob
import json
import sys
import os

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import lib, records, rows  # noqa: E402

AT = [250, 500, 1000]       # plies at which the material is compared


def games_of(prefix):
    """One dict a game of the record files PREFIX-*.tkg."""
    enc = rows.encoder()
    surplus = lib.last_royal_surplus()
    out = []
    for path in sorted(glob.glob(prefix + "-*.tkg")):
        for game in records.read_games(path):
            h, n = game.header, game.moves
            if n == 0:
                continue
            s = enc.scan(game.raw, n, False, 0)
            sente_first = game.start_sfen.split()[1] == "b"
            sente_agent = int(h["sente_agent"])
            agent_of = lambda t: sente_agent if (t % 2 == 0) == sente_first else 1 - sente_agent      # who moves at ply t
            winner = int(h["winner"])                   # 0 Sente, 1 Gote, -1 none
            won_by = -1 if winner < 0 else (sente_agent if winner == 0 else 1 - sente_agent)
            m = lib.material_for_prediction(s["material"].astype(np.float64), s["royals"], surplus)      # every royal at its ordinary value
            lead = (m[:, 0] - m[:, 1]) * (1 if sente_agent == 0 else -1)                                 # of agent a, before each ply
            took = np.nonzero(s["royals_taken"] > 0)[0]
            g = {"plies": n, "start_ply": int(h["start_ply"]), "end": records.END_NAMES[int(h["end"])], "won_by": won_by,
                 "falls": [(int(t), agent_of(int(t))) for t in took],
                 "lead_at": {k: float(lead[k - int(h["start_ply"])]) if 0 <= k - int(h["start_ply"]) < n else None for k in AT},
                 "pieces_at_fall": int(s["pieces"][took[0]].sum()) if len(took) else None,
                 "lead_at_fall": float(lead[took[0]]) if len(took) else None,
                 "royals_at_end": [int(x) for x in s["royals"][-1]]}
            out.append(g)
    return out


def summary(games):
    """The numbers of one match, for agent a (0) against agent b (1)."""
    n = len(games)
    won = np.array([g["won_by"] for g in games])
    first = np.array([g["falls"][0][1] if g["falls"] else -1 for g in games])
    fall = np.array([g["falls"][0][0] + g["start_ply"] if g["falls"] else -1 for g in games])
    after = np.array([g["plies"] - g["falls"][0][0] if g["falls"] else -1 for g in games])
    q = lambda x: [float(v) for v in np.percentile(x, [25, 50, 75])] if len(x) else None
    share = lambda mask: float(mask.mean()) if len(mask) else None
    out = {"games": n, "a_wins": share(won == 0), "no_winner": share(won < 0), "b_wins": share(won == 1),
           "plies": q(np.array([g["plies"] + g["start_ply"] for g in games])),
           "a_royal_falls": share(first >= 0), "first_fall_ply": q(fall[first >= 0]),
           "pieces_at_fall": q(np.array([g["pieces_at_fall"] for g in games if g["falls"]])),
           "a_takes_first": share(first[first >= 0] == 0), "games_with_a_fall": int((first >= 0).sum()),
           "lead_at_fall_pawns": q(np.array([g["lead_at_fall"] for g in games if g["falls"]])),
           "a_ahead_at_fall": share(np.array([g["lead_at_fall"] > 0 for g in games if g["falls"]])),
           "lead_at": {k: q(np.array([g["lead_at"][k] for g in games if g["lead_at"][k] is not None])) for k in AT},
           "a_ahead_at": {k: share(np.array([g["lead_at"][k] > 0 for g in games if g["lead_at"][k] is not None])) for k in AT}}
    for who, name in ((0, "a"), (1, "b")):
        sel = first == who
        out["after_%s_takes_first" % name] = {
            "games": int(sel.sum()), "taker_wins": share(won[sel] == who), "no_winner": share(won[sel] < 0), "taker_loses": share(won[sel] == 1 - who),
            "plies_after": q(after[sel]), "plies_after_when_taker_wins": q(after[sel & (won == who)]),
            "first_fall_ply": q(fall[sel])}
    # a's score if both sides converted the first royal alike (the mean of the two conversion tables), and if both took it equally often
    ta, tb = out["after_a_takes_first"], out["after_b_takes_first"]
    score = lambda w, d: w + 0.5 * d
    if ta["games"] and tb["games"]:
        pa = out["a_takes_first"]
        sa, sb = score(ta["taker_wins"], ta["no_winner"]), score(tb["taker_wins"], tb["no_winner"])
        mean = (sa + sb) / 2
        out["score_with_falls"] = float(pa * sa + (1 - pa) * (1 - sb))
        out["score_if_equal_conversion"] = float(pa * mean + (1 - pa) * (1 - mean))        # only the first royal differs
        out["score_if_equal_first_royal"] = float(0.5 * sa + 0.5 * (1 - sb))               # only the conversion differs
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", required=True, help='label=prefix of the record files, comma separated; in a label, "a v b" names the two agents')
    ap.add_argument("--out", default=None, help="write the numbers as JSON")
    a = ap.parse_args()
    result = {}
    for item in a.match.split(","):
        label, prefix = item.split("=", 1)
        result[label] = summary(games_of(prefix))
    f = lambda x: "-" if x is None else "%.0f %%" % (100 * x)
    q = lambda x, d=0: "-" if x is None else ("%." + str(d) + "f (%." + str(d) + "f to %." + str(d) + "f)") % (x[1], x[0], x[2])
    print("| Match (a against b) | Games | a wins, no winner, b wins | A royal falls | First royal falls at ply, median (quartiles) | Pieces on the board then | "
          "a takes the first royal | a is ahead in material when it falls | After a takes it: a wins, no winner, b wins | After b takes it: b wins, no winner, a wins |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for label, s in result.items():
        ta, tb = s["after_a_takes_first"], s["after_b_takes_first"]
        print("| %s | %d | %s, %s, %s | %s | %s | %s | %s of %d | %s | %s, %s, %s (%d) | %s, %s, %s (%d) |" % (
            label, s["games"], f(s["a_wins"]), f(s["no_winner"]), f(s["b_wins"]), f(s["a_royal_falls"]), q(s["first_fall_ply"]), q(s["pieces_at_fall"]),
            f(s["a_takes_first"]), s["games_with_a_fall"], f(s["a_ahead_at_fall"]),
            f(ta["taker_wins"]), f(ta["no_winner"]), f(ta["taker_loses"]), ta["games"], f(tb["taker_wins"]), f(tb["no_winner"]), f(tb["taker_loses"]), tb["games"]))
    print("\n| Match | Plies after the first royal's fall, median (quartiles): a took it | b took it | When the taker wins: a | b | "
          "a is ahead in material at ply %s | a's score from these numbers | If both converted alike | If both took the first royal equally often |" % ", ".join(str(k) for k in AT))
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for label, s in result.items():
        ta, tb = s["after_a_takes_first"], s["after_b_takes_first"]
        print("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            label, q(ta["plies_after"]), q(tb["plies_after"]), q(ta["plies_after_when_taker_wins"]), q(tb["plies_after_when_taker_wins"]),
            ", ".join(f(s["a_ahead_at"][k]) for k in AT), f(s.get("score_with_falls")), f(s.get("score_if_equal_conversion")), f(s.get("score_if_equal_first_royal"))))
    if a.out:
        json.dump(result, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
