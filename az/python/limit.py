#!/usr/bin/env python3
"""Games that reach the move limit, and episodes that are cut (az/REPORT_restart.md, section 17).

    .venv/bin/python az/python/limit.py games --run RUN --match "label=PREFIX,..."        # what they are at their end (CPU)
    P="CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/limit.py"
    $P play --run RUN --match "label=PREFIX:NET_A:NET_B,..." [--sample 30] [--more 10000]  # their last positions played on
    .venv/bin/python az/python/limit.py played --run RUN                                  # the table of that
    .venv/bin/python az/python/limit.py episodes --run RUN --iterations 1-12,25-36        # the cut endgame episodes of self-play (CPU)
    .venv/bin/python az/python/limit.py captures --run RUN --match "label=PREFIX:NAME_A:NAME_B" --self-play 12,24,36   # a royal that can be taken (CPU)
    .venv/bin/python az/python/limit.py taken --run RUN --iterations 37-52                # what follows in self-play when it is taken and when not (CPU)

`games`: for every game of a match (records PREFIX-*.tkg, agent a the first of the two) that ended at
the move limit: the pieces, the royals and the material of both sides at the end, the value of the
search for agent a over the last 1,000 plies as each agent's own searches gave it, the plies since the
last capture or promotion, and the captures of the last 1,000 plies. `play` takes the last positions
of such games and lets the same two networks play on, in the same colours, under the settings of a
match, for `--more` plies more: how many end, when and for whom. The history of repetitions is not
carried over. `episodes`: the endgame episodes of self-play that were cut at their horizon, by the
pieces on the board and by the value at the cut. `captures`: the positions in which the mover can
take a royal, in decided games and in the others: the prior on the capture, whether the search
looks at it, its value against the other moves, whether it is played, and the policy target on it.
`roots`: how far apart the search's values of the root moves are, in decided positions and in the others.
Everything is written to RUN/probe/limit.
"""
import argparse
import glob
import json
import multiprocessing
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tkaz import archive as A  # noqa: E402
from tkaz import lib, records, rows  # noqa: E402

LAST = 1000                                     # the plies before the end that the value is taken over
PIECES = [(0, 20), (20, 50), (50, 100), (100, 200), (200, 400), (400, 2000)]
PIECE_NAMES = ["fewer than 20", "20 to 49", "50 to 99", "100 to 199", "200 to 399", "400 or more"]
VALUES = [(0.0, 0.5), (0.5, 0.9), (0.9, 1.01)]
VALUE_NAMES = ["under 0.5", "0.5 to 0.9", "0.9 or more"]


def out_dir(run):
    d = os.path.join(os.path.abspath(run), "probe", "limit")
    os.makedirs(d, exist_ok=True)
    return d


def bin_of(x, edges):
    return next(k for k, (lo, hi) in enumerate(edges) if lo <= x < hi)


def value_for(plies, agent_of, agent, sel):
    """Mean value for agent `agent` over the plies `sel`, win less loss, from the searches of each agent:
    (as agent 0's searches gave it, as agent 1's searches gave it)."""
    v = plies["mix"][:, 0].astype(np.float64) - plies["mix"][:, 2].astype(np.float64)       # for the mover
    for_agent = np.where(agent_of == agent, v, -v)
    out = []
    for searcher in (0, 1):
        s = sel & (agent_of == searcher) & (plies["kind"] != records.KIND_ENGINE)
        out.append(float(for_agent[s].mean()) if s.any() else None)
    return out


ROLL = 200          # plies the value is averaged over to say that a side leads


def lead_of(value_a):
    """A lead that holds to the end: (the ply from which the mean value over ROLL plies is 0.9 or more for one
    side and never again under 0.5 for it, the side: 0 agent a, 1 agent b), or (None, None)."""
    n = len(value_a)
    if n < ROLL:
        return None, None
    c = np.concatenate([[0.0], np.cumsum(value_a)])
    roll = (c[ROLL:] - c[:-ROLL]) / ROLL                # roll[k]: the mean over plies k .. k + ROLL - 1
    sign = 1.0 if roll[-1] > 0 else -1.0
    r = roll * sign
    if r[-1] < 0.9 and not (r >= 0.9).any():
        return None, None
    under = np.nonzero(r < 0.5)[0]
    start = int(under[-1]) + 1 if len(under) else 0
    high = np.nonzero(r[start:] >= 0.9)[0]
    if not len(high):
        return None, None
    return start + int(high[0]), 0 if sign > 0 else 1


def first_lead(value_a):
    """The first lead, whether it holds or not: (the ply from which the mean value over ROLL plies is 0.9 or more
    for a side for the first time, the side: 0 agent a, 1 agent b), or (None, None). What the guard on leads
    lost counts from (training v0.3, 3.3): lead_of leaves out a lead that is lost again by its definition."""
    n = len(value_a)
    if n < ROLL:
        return None, None
    c = np.concatenate([[0.0], np.cumsum(value_a)])
    roll = (c[ROLL:] - c[:-ROLL]) / ROLL
    high = np.nonzero(np.abs(roll) >= 0.9)[0]
    if not len(high):
        return None, None
    k = int(high[0])
    return k, 0 if roll[k] > 0 else 1


def leads_lost(games):
    """Of the games in which a side comes to a first lead (first_lead): how many it wins, loses, and how many
    have no winner. `rate`: lost of all with a first lead."""
    led = [g for g in games if g.get("first_lead_side") is not None]
    won = sum(1 for g in led if g["won_by"] == g["first_lead_side"])
    lost = sum(1 for g in led if g["won_by"] == 1 - g["first_lead_side"])
    return {"games": len(games), "leads": len(led), "won": won, "lost": lost, "no_winner": len(led) - won - lost, "rate": lost / len(led) if led else 0.0,
            "lost_games": [{"file": g.get("file"), "job": g.get("job"), "plies": g.get("plies"), "lead_from": g.get("first_lead_from")} for g in led if g["won_by"] == 1 - g["first_lead_side"]]}


def no_winner(games):
    """The games without a winner, and how many of them are led at their end: the mean value of the searches over
    the last ROLL plies is 0.9 or more for one side (the lead's own measure, taken at the end). `ends`: by how
    they ended, {end: [games, led at the end]}. `holds`: of the led, those whose lead holds by lead_of."""
    none = [g for g in games if g["won_by"] < 0]
    is_led = lambda g: g.get("value_a_end") is not None and abs(g["value_a_end"]) >= 0.9
    led = [g for g in none if is_led(g)]
    ends = {}
    for g in none:
        e = ends.setdefault(g["end"], [0, 0])
        e[0] += 1
        e[1] += int(is_led(g))
    return {"games": len(games), "no_winner": len(none), "led_at_the_end": len(led), "ends": ends, "by_a": sum(1 for g in led if g["value_a_end"] > 0),
            "holds": sum(1 for g in led if g.get("lead_from") is not None),
            "behind_pieces": quartiles([g["pieces_of"][1 if g["value_a_end"] > 0 else 0] for g in led]) if led else None}


def games_file(path):
    enc = rows.encoder()
    surplus = lib.last_royal_surplus()
    out = []
    for game in records.read_games(path):
        h, n = game.header, game.moves
        if n == 0:
            continue
        s = enc.scan(game.raw, n, True, 0)
        final, _r, _f = enc.replay(game.raw, [n])
        sente_first = game.start_sfen.split()[1] == "b"
        sente_agent = int(h["sente_agent"])
        t = np.arange(n)
        agent_of = np.where((t % 2 == 0) == sente_first, sente_agent, 1 - sente_agent)
        # plies at which the mover could take a royal and took none; `free`: without a loss by the audit's count
        could = (s["audit"] & lib.AUDIT_ROYAL_CAPTURABLE != 0) & (s["royals_taken"] == 0)
        free = could & (s["audit"] & lib.AUDIT_ROYAL_FREE != 0)
        side = lambda x: [int(x[0]), int(x[1])] if sente_agent == 0 else [int(x[1]), int(x[0])]            # (agent a, agent b)
        winner = int(h["winner"])
        took = np.nonzero(s["royals_taken"] > 0)[0]
        caps = np.nonzero((s["captures"] > 0) | (s["promoted"] > 0))[0]
        last = t >= n - LAST
        # the board after the last move: what the last move took is no longer on it
        board = final[0]["board"]
        pieces_end = int((board > 0).sum())
        royals_end = np.array(s["royals"][-1], int)
        if s["royals_taken"][-1]:                       # the scan is before each move: take off what the last move took
            mover_is_sente = ((n - 1) % 2 == 0) == sente_first
            royals_end[1 if mover_is_sente else 0] -= int(s["royals_taken"][-1])
        m = lib.material_for_prediction(s["material"].astype(np.float64), s["royals"], surplus)
        material_lead = (m[:, 0] - m[:, 1]) * (1 if sente_agent == 0 else -1)
        v = value_for(game.plies[:n], agent_of, 0, last)
        mover = game.plies[:n]["mix"][:, 0].astype(np.float64) - game.plies[:n]["mix"][:, 2].astype(np.float64)
        lead_from, lead_side = lead_of(np.where(agent_of == 0, mover, -mover))
        first_from, first_side = first_lead(np.where(agent_of == 0, mover, -mover))
        value_end = float(np.where(agent_of == 0, mover, -mover)[-ROLL:].mean()) if n >= ROLL else None       # for agent a, over the last ROLL plies
        col = lambda agent: 0 if agent == sente_agent else 1                 # the column of an agent in the scan (Sente, Gote)
        lead = {} if lead_from is None else {
            "lead_from": lead_from + int(h["start_ply"]), "lead_side": lead_side, "plies_after_lead": n - lead_from,
            "behind_pieces_at_lead": int(s["pieces"][lead_from][col(1 - lead_side)]), "behind_pieces_at_end": int(s["pieces"][-1][col(1 - lead_side)]),
            "ahead_pieces_at_lead": int(s["pieces"][lead_from][col(lead_side)]), "behind_royals_at_lead": int(s["royals"][lead_from][col(1 - lead_side)]),
            "ahead_royals_at_lead": int(s["royals"][lead_from][col(lead_side)]), "captures_after_lead": int((caps >= lead_from).sum())}
        lead_fields = lead
        out.append({
            "file": os.path.basename(path), "job": int(h["job"]), "plies": n, "start_ply": int(h["start_ply"]), "end": records.END_NAMES[int(h["end"])],
            "won_by": -1 if winner < 0 else (sente_agent if winner == 0 else 1 - sente_agent), "sente_agent": sente_agent,
            "pieces": pieces_end, "pieces_of": side(s["pieces"][-1]), "royals_of": side(royals_end), "lead": float(material_lead[-1]),
            "material_of": side(s["material"][-1]),
            "value_a_by_a": v[0], "value_a_by_b": v[1],
            "since": int(final[0]["since_irreversible"]), "captures_last": int((caps >= n - LAST).sum()),
            "royal_not_taken": [int((could & (agent_of == k)).sum()) for k in (0, 1)], "royal_not_taken_last": [int((could & last & (agent_of == k)).sum()) for k in (0, 1)],
            "free_royal_not_taken": [int((free & (agent_of == k)).sum()) for k in (0, 1)],
            "first_fall": int(took[0]) + int(h["start_ply"]) if len(took) else None, "falls": len(took),
            "pieces_at": {str(k): int(s["pieces"][k - int(h["start_ply"])].sum()) for k in (2000, 4000, 6000, 8000) if 0 <= k - int(h["start_ply"]) < n},
            "sample": final[0].tobytes().hex() if int(h["end"]) == records.END_MOVE_LIMIT else None,
            "first_lead_from": None if first_from is None else first_from + int(h["start_ply"]), "first_lead_side": first_side, "value_a_end": value_end, **lead_fields})
    return out


def games_of(prefix, processes=24):
    files = sorted(glob.glob(prefix + "-*.tkg"))
    with multiprocessing.Pool(min(processes, len(files))) as pool:
        return [g for part in pool.map(games_file, files) for g in part]


def value_of(g):
    """The value for agent a over the last plies, the mean of what the two agents' searches gave; None without both."""
    if g["value_a_by_a"] is None or g["value_a_by_b"] is None:
        return None
    return 0.5 * (g["value_a_by_a"] + g["value_a_by_b"])


def kind_of(g):
    """A game at the move limit by what it is at its end: 'lead' if both agents' searches value it at 0.9 or
    more for the same side; 'thin' if fewer than 50 pieces are left; 'fought' if a piece was taken or promoted
    in the last 1,000 plies; else 'still'."""
    a, b = g["value_a_by_a"], g["value_a_by_b"]
    if a is not None and b is not None and min(abs(a), abs(b)) >= 0.9 and (a > 0) == (b > 0):
        return "lead"
    if g["pieces"] < 50:
        return "thin"
    return "fought" if g["captures_last"] > 0 else "still"


KINDS = [("lead", "Both searches value it at 0.9 or more for one side"), ("thin", "Fewer than 50 pieces, no such lead"),
         ("fought", "50 pieces or more, no such lead, a capture or promotion in the last 1,000 plies"),
         ("still", "50 pieces or more, no such lead, none in the last 1,000 plies")]


def quartiles(x):
    x = [v for v in x if v is not None]
    return [float(q) for q in np.percentile(x, [25, 50, 75])] if x else None


def games_summary(games):
    lim = [g for g in games if g["end"] == "move-limit"]
    out = {"games": len(games), "at_the_limit": len(lim), "ends": {}}
    for g in games:
        out["ends"][g["end"]] = out["ends"].get(g["end"], 0) + 1
    if not lim:
        return out
    v = [value_of(g) for g in lim]
    out["pieces"] = quartiles([g["pieces"] for g in lim])
    out["by_pieces"] = [sum(1 for g in lim if bin_of(g["pieces"], PIECES) == k) for k in range(len(PIECES))]
    out["by_value"] = [sum(1 for x in v if x is not None and bin_of(abs(x), VALUES) == k) for k in range(len(VALUES))]
    out["table"] = [[sum(1 for g, x in zip(lim, v) if x is not None and bin_of(g["pieces"], PIECES) == i and bin_of(abs(x), VALUES) == j) for j in range(len(VALUES))]
                    for i in range(len(PIECES))]
    out["value_for_a"] = quartiles(v)
    out["searches_agree"] = float(np.mean([abs(g["value_a_by_a"] - g["value_a_by_b"]) < 0.2 for g in lim if value_of(g) is not None]))
    out["searches_apart"] = quartiles([abs(g["value_a_by_a"] - g["value_a_by_b"]) for g in lim if value_of(g) is not None])
    out["since"] = quartiles([g["since"] for g in lim])
    out["captures_last"] = quartiles([g["captures_last"] for g in lim])
    out["no_capture_last"] = sum(1 for g in lim if g["captures_last"] == 0)
    out["royals"] = {}
    for g in lim:
        key = "%d v %d" % tuple(g["royals_of"])
        out["royals"][key] = out["royals"].get(key, 0) + 1
    out["no_royal_fell"] = sum(1 for g in lim if g["falls"] == 0)
    out["first_fall"] = quartiles([g["first_fall"] for g in lim])
    out["lead_material"] = quartiles([abs(g["lead"]) for g in lim])
    out["pieces_at"] = {k: quartiles([g["pieces_at"].get(k) for g in lim]) for k in ("2000", "4000", "6000", "8000")}
    # a royal that could be taken and was not: the plies of it, in the games at the limit and in the others
    for key, sel in (("royal_not_taken_at_the_limit", lim), ("royal_not_taken_in_other_games", [g for g in games if g["end"] != "move-limit"])):
        plies = sum(g["plies"] for g in sel)
        n_a, n_b = sum(g["royal_not_taken"][0] for g in sel), sum(g["royal_not_taken"][1] for g in sel)
        out[key] = {"games": len(sel), "plies": plies, "by_a": n_a, "by_b": n_b, "per_100000": 1e5 * (n_a + n_b) / max(1, plies),
                    "games_with_10": sum(1 for g in sel if sum(g["royal_not_taken"]) >= 10), "games_with_100": sum(1 for g in sel if sum(g["royal_not_taken"]) >= 100),
                    "free": sum(sum(g["free_royal_not_taken"]) for g in sel),
                    "most": sorted((sum(g["royal_not_taken"]) for g in sel), reverse=True)[:5]}
    out["royal_not_taken_last_games"] = sum(1 for g in lim if sum(g["royal_not_taken_last"]) > 0)
    out["kinds"] = {}
    for name, _text in KINDS:
        sel = [g for g in lim if kind_of(g) == name]
        k = {"games": len(sel)}
        if sel:
            k.update(pieces=quartiles([g["pieces"] for g in sel]), since=quartiles([g["since"] for g in sel]),
                     captures_last=quartiles([g["captures_last"] for g in sel]), value=quartiles([abs(value_of(g)) for g in sel if value_of(g) is not None]),
                     lead_material=quartiles([abs(g["lead"]) for g in sel]))
            if name == "lead":
                ahead = [0 if value_of(g) > 0 else 1 for g in sel]
                k["for_a"] = sum(1 for x in ahead if x == 0)
                k["more_royals"] = sum(1 for g, x in zip(sel, ahead) if g["royals_of"][x] > g["royals_of"][1 - x])
                k["equal_royals"] = sum(1 for g, x in zip(sel, ahead) if g["royals_of"][x] == g["royals_of"][1 - x])
                k["more_pieces"] = sum(1 for g, x in zip(sel, ahead) if g["pieces_of"][x] > g["pieces_of"][1 - x])
                k["pieces_ahead"] = quartiles([g["pieces_of"][x] for g, x in zip(sel, ahead)])
                k["pieces_behind"] = quartiles([g["pieces_of"][1 - x] for g, x in zip(sel, ahead)])
                k["royals_behind"] = {str(r): sum(1 for g, x in zip(sel, ahead) if g["royals_of"][1 - x] == r) for r in (1, 2, 3)}
                k["ahead_could_take_a_royal"] = sum(1 for g, x in zip(sel, ahead) if g["royal_not_taken"][x] > 0)
                k["ahead_could_take_a_royal_plies"] = quartiles([g["royal_not_taken"][x] for g, x in zip(sel, ahead)])
        out["kinds"][name] = k
    return out


def leads_summary(games):
    """The games in which a side comes to lead by the searches' value and keeps the lead to the end: how they end and how long that takes."""
    led = [g for g in games if g.get("lead_from") is not None]
    out = {"games": len(games), "with_a_lead": len(led)}
    if not led:
        return out
    won = [g for g in led if g["won_by"] == g["lead_side"]]
    lost = [g for g in led if g["won_by"] == 1 - g["lead_side"]]
    none = [g for g in led if g["won_by"] < 0]
    lim = [g for g in none if g["end"] == "move-limit"]
    out.update(won=len(won), lost=len(lost), no_winner=len(none), at_the_limit=len(lim), by_a=sum(1 for g in led if g["lead_side"] == 0),
               lead_from=quartiles([g["lead_from"] for g in led]), plies_to_the_win=quartiles([g["plies_after_lead"] for g in won]),
               won_within={str(w): sum(1 for g in won if g["plies_after_lead"] <= w) for w in (500, 1000, 2000, 4000)},
               open_after={str(w): sum(1 for g in led if g["plies_after_lead"] > w) for w in (500, 1000, 2000, 4000)},
               plies_at_the_limit=quartiles([g["plies_after_lead"] for g in lim]),
               behind_pieces_at_lead=quartiles([g["behind_pieces_at_lead"] for g in led]), ahead_pieces_at_lead=quartiles([g["ahead_pieces_at_lead"] for g in led]),
               behind_two_royals_at_lead=sum(1 for g in led if g["behind_royals_at_lead"] >= 2),
               limit_behind_pieces=[quartiles([g["behind_pieces_at_lead"] for g in lim]), quartiles([g["behind_pieces_at_end"] for g in lim])],
               limit_captures_after_lead=quartiles([g["captures_after_lead"] for g in lim]),
               limit_behind_two_royals_at_lead=sum(1 for g in lim if g["behind_royals_at_lead"] >= 2),
               won_behind_two_royals_at_lead=sum(1 for g in won if g["behind_royals_at_lead"] >= 2),
               by_side={name: {"games": len(sel), "won": sum(1 for g in sel if g["won_by"] == g["lead_side"]), "at_the_limit": sum(1 for g in sel if g["end"] == "move-limit"),
                               "plies_to_the_win": quartiles([g["plies_after_lead"] for g in sel if g["won_by"] == g["lead_side"]])}
                        for name, sel in (("a", [g for g in led if g["lead_side"] == 0]), ("b", [g for g in led if g["lead_side"] == 1]))})
    return out


def q(x, d=0):
    return "-" if not x else ("%s (%s to %s)" % tuple(("{:,.%df}" % d).format(v) for v in (x[1], x[0], x[2])))


def parse_matches(text):
    out = []
    for part in text.split(","):
        label, rest = part.split("=", 1)
        out.append((label, rest.split(":")))
    return out


def games_main(a):
    d = out_dir(a.run)
    result = {}
    for label, (prefix, *_nets) in parse_matches(a.match):
        games = games_of(prefix)
        json.dump(games, open(os.path.join(d, "games_%s.json" % label.replace(" ", "_")), "w"))
        result[label] = dict(games_summary(games), leads=leads_summary(games))
    json.dump(result, open(os.path.join(d, "games.json"), "w"), indent=1)
    games_table(result)


def games_table(result):
    labels = list(result)
    row = lambda name, f: print("| %s | %s |" % (name, " | ".join(f(result[l]) for l in labels)))
    print("| | " + " | ".join(labels) + " |")
    print("| --- |" + " --- |" * len(labels))
    row("Games at the move limit", lambda r: "%d of %d" % (r["at_the_limit"], r["games"]))
    row("Pieces on the board at the end, median (quartiles)", lambda r: q(r["pieces"]))
    for k, name in enumerate(PIECE_NAMES):
        row("- " + name, lambda r, k=k: str(r["by_pieces"][k]))
    row("No royal fell in the game", lambda r: str(r["no_royal_fell"]))
    row("Royals at the end, a v b", lambda r: ", ".join("%s: %d" % kv for kv in sorted(r["royals"].items(), key=lambda kv: -kv[1])))
    row("Value for one side over the last %s plies (mean of both searches): 0.9 or more" % "{:,}".format(LAST), lambda r: str(r["by_value"][2]))
    row("- 0.5 to 0.9", lambda r: str(r["by_value"][1]))
    row("- under 0.5", lambda r: str(r["by_value"][0]))
    row("The two searches apart by less than 0.2", lambda r: "%.0f %%" % (100 * r["searches_agree"]))
    row("Plies since the last capture or promotion", lambda r: q(r["since"]))
    row("Captures and promotions in the last %s plies" % "{:,}".format(LAST), lambda r: q(r["captures_last"]))
    row("- none", lambda r: str(r["no_capture_last"]))
    row("Pieces on the board at ply 2,000", lambda r: q(r["pieces_at"]["2000"]))
    row("- at ply 6,000", lambda r: q(r["pieces_at"]["6000"]))
    nt = lambda r, key: "%d by a, %d by b: %.0f per 100,000 plies; %d of %d games with 10 or more; the most in a game %s; free by the audit's count %d" % (
        r[key]["by_a"], r[key]["by_b"], r[key]["per_100000"], r[key]["games_with_10"], r[key]["games"], ", ".join(str(x) for x in r[key]["most"][:3]), r[key]["free"])
    row("Plies at which the mover could take a royal and took none", lambda r: nt(r, "royal_not_taken_at_the_limit"))
    row("- the same in the games that ended otherwise", lambda r: nt(r, "royal_not_taken_in_other_games"))
    print()
    print("| What the game is at its end | " + " | ".join(labels) + " |")
    print("| --- |" + " --- |" * len(labels))
    for name, text in KINDS:
        row(text, lambda r, name=name: str(r["kinds"][name]["games"]))
    print()
    print("| Games one side leads | " + " | ".join(labels) + " |")
    print("| --- |" + " --- |" * len(labels))
    lead = lambda r: r["kinds"]["lead"]
    row("Games", lambda r: str(lead(r)["games"]))
    row("The side ahead is a (the newer network)", lambda r: str(lead(r).get("for_a", "-")))
    row("It has more royals; as many", lambda r: "%s; %s" % (lead(r).get("more_royals", "-"), lead(r).get("equal_royals", "-")))
    row("Royals of the side behind: 1, 2, 3", lambda r: ", ".join(str(lead(r).get("royals_behind", {}).get(k, "-")) for k in ("1", "2", "3")))
    row("Pieces of the side ahead", lambda r: q(lead(r).get("pieces_ahead")))
    row("Pieces of the side behind", lambda r: q(lead(r).get("pieces_behind")))
    row("Games in which the side ahead could take a royal at some ply and took none", lambda r: str(lead(r).get("ahead_could_take_a_royal", "-")))
    row("Plies since the last capture or promotion", lambda r: q(lead(r).get("since")))
    row("Captures and promotions in the last %s plies" % "{:,}".format(LAST), lambda r: q(lead(r).get("captures_last")))
    print()
    L = lambda r: r["leads"]
    print("| A lead that holds to the end (the mean value over %d plies 0.9 or more for a side, never again under 0.5) | " % ROLL + " | ".join(labels) + " |")
    print("| --- |" + " --- |" * len(labels))
    row("Games with such a lead", lambda r: "%d of %d" % (L(r)["with_a_lead"], L(r)["games"]))
    row("It begins at ply, median (quartiles)", lambda r: q(L(r)["lead_from"]))
    row("Pieces then: the side ahead", lambda r: q(L(r)["ahead_pieces_at_lead"]))
    row("- the side behind", lambda r: q(L(r)["behind_pieces_at_lead"]))
    row("The side behind has two royals or more then", lambda r: str(L(r)["behind_two_royals_at_lead"]))
    row("The side ahead wins", lambda r: str(L(r)["won"]))
    row("- within 500 plies of the lead; 1,000; 2,000; 4,000", lambda r: "; ".join(str(L(r)["won_within"][k]) for k in ("500", "1000", "2000", "4000")))
    row("- plies from the lead to the win", lambda r: q(L(r)["plies_to_the_win"]))
    row("The side ahead loses", lambda r: str(L(r)["lost"]))
    row("No winner", lambda r: "%d (%d at the move limit)" % (L(r)["no_winner"], L(r)["at_the_limit"]))
    row("- at the limit: plies since the lead began", lambda r: q(L(r)["plies_at_the_limit"]))
    row("- pieces of the side behind when the lead began, and at the limit", lambda r: "%s; %s" % (q(L(r)["limit_behind_pieces"][0]), q(L(r)["limit_behind_pieces"][1])))
    row("- captures and promotions since the lead began", lambda r: q(L(r)["limit_captures_after_lead"]))
    row("- the side behind had two royals when the lead began", lambda r: "%d of %d (of the games won: %d of %d)" % (
        L(r)["limit_behind_two_royals_at_lead"], L(r)["at_the_limit"], L(r)["won_behind_two_royals_at_lead"], L(r)["won"]))
    row("The lead is a's (the newer network): games, won, at the limit", lambda r: "%d, %d, %d" % tuple(L(r)["by_side"]["a"][k] for k in ("games", "won", "at_the_limit")))
    row("The lead is b's: games, won, at the limit", lambda r: "%d, %d, %d" % tuple(L(r)["by_side"]["b"][k] for k in ("games", "won", "at_the_limit")))
    row("Plies to the win: a ahead; b ahead", lambda r: "%s; %s" % (q(L(r)["by_side"]["a"]["plies_to_the_win"]), q(L(r)["by_side"]["b"]["plies_to_the_win"])))


# ---------------------------------------------------------------- the last positions played on

def play_main(a):
    from tkaz import selfplay as sp
    d = out_dir(a.run)
    enc = lib.Encoder()
    rng = np.random.default_rng(a.seed)
    matches = parse_matches(a.match)
    networks, plan = {}, []
    for label, (prefix, net_a, net_b) in matches:
        name = label.replace(" ", "_")
        games = [g for g in json.load(open(os.path.join(d, "games_%s.json" % name))) if g["end"] == "move-limit"]
        pick = sorted(rng.choice(len(games), min(a.sample, len(games)), replace=False).tolist())
        chosen = [games[k] for k in pick]
        jobs = os.path.join(d, "on_%s.jobs.txt" % name)
        with open(jobs, "w") as f:
            for job, g in enumerate(chosen):
                sample = np.frombuffer(bytes.fromhex(g["sample"]), lib.SAMPLE)
                f.write(enc.job_line(sample, job, 0, A.START_E, g["sente_agent"], 0).rstrip("\n") + "\n")
        json.dump({"more": a.more, "nets": [net_a, net_b], "games": chosen}, open(os.path.join(d, "on_%s.json" % name), "w"))
        ids = []
        for path in (net_a, net_b):
            networks.setdefault(os.path.abspath(path), len(networks))
            ids.append(networks[os.path.abspath(path)])
        plan.append((name, jobs, ids, chosen))
    todo = [p for p in plan if not os.path.exists(os.path.join(d, "on_%s.csv" % p[0]))]
    if todo:
        with sp.Server({i: path for path, i in networks.items()}, os.path.join(d, "server.log")) as server:
            procs = []
            for name, jobs, ids, chosen in todo:
                limit = max(int(np.frombuffer(bytes.fromhex(g["sample"]), lib.SAMPLE)[0]["ply"]) for g in chosen) + a.more
                for f in glob.glob(os.path.join(d, "on_%s-*.tkg" % name)):
                    os.remove(f)
                procs.append((name, sp.start_play(os.path.join(d, "on_%s.log" % name), jobs=jobs, a="net:%d" % ids[0], b="net:%d" % ids[1], server=server.address,
                                                  out=os.path.join(d, "on_" + name), csv_path=os.path.join(d, "on_%s.csv.tmp" % name), threads=10, slots=20, seed=a.seed,
                                                  extra=["--match", "--limit", str(limit)])))
            for name, p in procs:
                if p.wait() != 0:
                    raise RuntimeError("the play of %s failed (see %s)" % (name, os.path.join(d, "on_%s.log" % name)))
                os.replace(os.path.join(d, "on_%s.csv.tmp" % name), os.path.join(d, "on_%s.csv" % name))
    played_main(a)


def played_summary(run):
    from tkaz import selfplay as sp
    d = out_dir(run)
    out = {}
    for path in sorted(glob.glob(os.path.join(d, "on_*.json"))):
        name = os.path.basename(path)[3:-5]
        if not os.path.exists(os.path.join(d, "on_%s.csv" % name)):
            continue
        head = json.load(open(path))
        games = {int(r["job"]): r for r in sp.read_csv(os.path.join(d, "on_%s.csv" % name))}
        rec = []
        for job, g in enumerate(head["games"]):
            r = games[job]
            winner = int(r["winner"])
            won_by = -1 if winner < 0 else (int(r["sente_agent"]) if winner == 0 else 1 - int(r["sente_agent"]))
            v = value_of(g)
            rec.append({"kind": kind_of(g), "pieces": g["pieces"], "value": v, "more": int(r["plies"]), "end": r["end"], "won_by": won_by,
                        "ahead": None if v is None else (0 if v > 0 else 1)})
        def part(sel):
            n = len(sel)
            if not n:
                return {"games": 0}
            dec = [x for x in sel if x["won_by"] >= 0]
            lead = [x for x in dec if x["ahead"] is not None]
            ends = {}
            for x in sel:
                ends[x["end"]] = ends.get(x["end"], 0) + 1
            return {"games": n, "decided": len(dec), "for_a": sum(1 for x in dec if x["won_by"] == 0), "for_b": sum(1 for x in dec if x["won_by"] == 1),
                    "for_the_side_ahead": sum(1 for x in lead if x["won_by"] == x["ahead"]),
                    "within": {str(w): sum(1 for x in dec if x["more"] <= w) for w in (1000, 2500, 5000, head["more"])},
                    "plies_of_decided": quartiles([x["more"] for x in dec]), "ends": ends}
        out[name] = {"more": head["more"], "all": part(rec), "kinds": {k: part([x for x in rec if x["kind"] == k]) for k, _t in KINDS}, "games": rec}
    return out


def played_main(a):
    s = played_summary(a.run)
    json.dump(s, open(os.path.join(out_dir(a.run), "played.json"), "w"), indent=1)
    print("| Match | Games at the limit | Positions played on | Decided | for a | for b | For the side the searches had ahead | Within 1,000 plies more | 2,500 | 5,000 | Plies more of the decided, median (quartiles) | Other ends |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for name, m in s.items():
        for label, r in [("all", m["all"])] + [(k, m["kinds"][k]) for k, _t in KINDS]:
            if not r["games"]:
                continue
            print("| %s | %s | %d | %d | %d | %d | %d | %d | %d | %d | %s | %s |" % (
                name.replace("_", " "), label, r["games"], r["decided"], r["for_a"], r["for_b"], r["for_the_side_ahead"], r["within"]["1000"], r["within"]["2500"], r["within"]["5000"],
                q(r["plies_of_decided"]), ", ".join("%s %d" % kv for kv in sorted(r["ends"].items()) if kv[0] != "royals")))


# ---------------------------------------------------------------- the cut endgame episodes of self-play

def episodes_file(path):
    enc = rows.encoder()
    out = []
    for game in records.read_games(path):
        h, n = game.header, game.moves
        if n == 0 or int(h["start_kind"]) != A.START_E:
            continue
        s = enc.scan(game.raw, n, False, 0)
        final, _r, _f = enc.replay(game.raw, [n])
        last = game.plies[max(0, n - 16):n]
        v = last["mix"][:, 0].astype(np.float64) - last["mix"][:, 2].astype(np.float64)
        # for the side that moves at the last ply: the plies of the other side count with the other sign
        sign = np.where((np.arange(len(v)) % 2) == ((len(v) - 1) % 2), 1.0, -1.0)
        searched = last["kind"] != records.KIND_ENGINE
        out.append((int(h["end"]), n, int((s["pieces"][0]).sum()), int((final[0]["board"] > 0).sum()), float((v * sign)[searched].mean()) if searched.any() else np.nan,
                    int(final[0]["since_irreversible"]), int(h["horizon"]), int(s["royals"][-1].min()), int(s["royals"][-1].max()),
                    int(((s["captures"] > 0) | (s["promoted"] > 0)).sum())))
    return out


def episodes_of(run, series, lo, hi, processes=32):
    import loop
    files = [f for i in range(lo, hi + 1) for f in sorted(glob.glob(os.path.join(loop.iteration_dir(run, series, i), "games", "g-*.tkg")))]
    with multiprocessing.Pool(processes) as pool:
        return np.array([e for part in pool.map(episodes_file, files, chunksize=4) for e in part], dtype=np.float64)


def episodes_summary(e):
    end, plies, start_pieces, pieces, value, since, horizon, royals_min, royals_max, caps = e.T
    cut = end == records.END_TRUNCATED
    real = ~cut
    out = {"episodes": len(e), "cut": int(cut.sum()), "share_cut": float(cut.mean()), "pieces_at_start": quartiles(start_pieces.tolist()),
           "pieces_at_cut": quartiles(pieces[cut].tolist()), "value_at_cut": quartiles(np.abs(value[cut]).tolist()),
           "since_at_cut": quartiles(since[cut].tolist()), "captures_of_cut": quartiles(caps[cut].tolist()),
           "by_pieces": [], "by_value": [], "table": [], "share_cut_by_start_pieces": []}
    for lo, hi in PIECES:
        sel = cut & (pieces >= lo) & (pieces < hi)
        out["by_pieces"].append(int(sel.sum()))
        out["table"].append([int((sel & (np.abs(value) >= vlo) & (np.abs(value) < vhi)).sum()) for vlo, vhi in VALUES])
        at_start = (start_pieces >= lo) & (start_pieces < hi)
        out["share_cut_by_start_pieces"].append([int(at_start.sum()), float(cut[at_start].mean()) if at_start.any() else None])
    for vlo, vhi in VALUES:
        out["by_value"].append(int((cut & (np.abs(value) >= vlo) & (np.abs(value) < vhi)).sum()))
    return out


def episodes_main(a):
    d = out_dir(a.run)
    result = {}
    for part in a.iterations.split(","):
        lo, hi = (int(x) for x in part.split("-"))
        result[part] = episodes_summary(episodes_of(os.path.abspath(a.run), a.series, lo, hi))
    json.dump(result, open(os.path.join(d, "episodes.json"), "w"), indent=1)
    labels = list(result)
    row = lambda name, f: print("| %s | %s |" % (name, " | ".join(f(result[l]) for l in labels)))
    print("| Endgame episodes of iterations | " + " | ".join(labels) + " |")
    print("| --- |" + " --- |" * len(labels))
    row("Episodes", lambda r: "{:,}".format(r["episodes"]))
    row("Cut at the horizon", lambda r: "{:,} ({:.0f} %)".format(r["cut"], 100 * r["share_cut"]))
    row("Pieces at the start, median (quartiles)", lambda r: q(r["pieces_at_start"]))
    row("Pieces at the cut", lambda r: q(r["pieces_at_cut"]))
    for k, name in enumerate(PIECE_NAMES):
        row("- " + name, lambda r, k=k: "%.0f %%" % (100 * r["by_pieces"][k] / max(1, r["cut"])))
    row("Value for one side at the cut (mean of the last 16 plies): 0.9 or more", lambda r: "%.0f %%" % (100 * r["by_value"][2] / max(1, r["cut"])))
    row("- 0.5 to 0.9", lambda r: "%.0f %%" % (100 * r["by_value"][1] / max(1, r["cut"])))
    row("- under 0.5", lambda r: "%.0f %%" % (100 * r["by_value"][0] / max(1, r["cut"])))
    row("Plies since the last capture or promotion at the cut", lambda r: q(r["since_at_cut"]))
    row("Captures and promotions in a cut episode", lambda r: q(r["captures_of_cut"]))
    print()
    print("| Pieces at the start | " + " | ".join("%s: episodes | cut" % l for l in labels) + " |")
    print("| --- |" + " --- | --- |" * len(labels))
    for k, name in enumerate(PIECE_NAMES):
        print("| %s | %s |" % (name, " | ".join("%s | %s" % ("{:,}".format(result[l]["share_cut_by_start_pieces"][k][0]),
                                                            "-" if result[l]["share_cut_by_start_pieces"][k][1] is None else "%.0f %%" % (100 * result[l]["share_cut_by_start_pieces"][k][1])) for l in labels)))
    print()
    print("| Cut episodes: pieces at the cut | " + " | ".join("%s: value under 0.5 | 0.5 to 0.9 | 0.9 or more" % l for l in labels) + " |")
    print("| --- |" + " --- | --- | --- |" * len(labels))
    for k, name in enumerate(PIECE_NAMES):
        print("| %s | %s |" % (name, " | ".join(" | ".join("%.1f %%" % (100 * x / max(1, result[l]["cut"])) for x in result[l]["table"][k]) for l in labels)))


# ---------------------------------------------------------------- a royal that can be taken, in decided positions

CAPTURE = np.dtype([("group", "u1"), ("decided", "?"), ("by_rule", "?"), ("took", "?"), ("detail", "?"), ("looked_at", "?"), ("first_by_prior", "?"),
                    ("prior", "<f4"), ("rank", "<u2"), ("q_capture", "<f4"), ("q_other", "<f4"), ("q_played", "<f4"), ("target", "<f4"),
                    ("royals_behind", "u1"), ("free", "?"), ("value", "<f4"), ("pieces", "<u2"), ("game", "<u4"), ("full", "?")])


def captures_file(args):
    """The plies of the record file at which the mover can take a royal. With `self_play` the position counts as
    decided if the search's value for the mover is 0.9 or more; otherwise if the game has a lead that holds
    to the end (lead_of), the ply is after its beginning and the mover is the side ahead. group: the agent
    that moves (a match) or 0 (self-play)."""
    from tkaz import royals as R
    path, self_play, target_scale, file_index = args
    enc = rows.encoder()
    out = []
    for game_index, game in enumerate(records.read_games(path), 100000 * file_index):
        h, n = game.header, game.moves
        if n == 0:
            continue
        s = enc.scan(game.raw, n, True, 0)
        sente_first = game.start_sfen.split()[1] == "b"
        sente_agent = int(h["sente_agent"])
        t = np.arange(n)
        agent_of = np.where((t % 2 == 0) == sente_first, sente_agent, 1 - sente_agent)
        plies = game.plies[:n]
        mover = plies["mix"][:, 0].astype(np.float64) - plies["mix"][:, 2].astype(np.float64)
        if self_play:
            decided = mover >= 0.9
        else:
            lead_from, lead_side = lead_of(np.where(agent_of == 0, mover, -mover))
            decided = np.zeros(n, bool) if lead_from is None else ((t >= lead_from) & (agent_of == lead_side))
        idx = np.nonzero((s["audit"] & lib.AUDIT_ROYAL_CAPTURABLE != 0) & (plies["kind"] != records.KIND_ENGINE))[0].astype(np.uint32)
        if not len(idx):
            continue
        samples, _r, _f = enc.replay(game.raw, idx)
        e = enc.encode(samples)
        for k, ply in enumerate(idx):
            ply = int(ply)
            p = plies[ply]
            b, c = e["move_begin"][k], e["move_begin"][k + 1]
            royal = np.nonzero(e["royals_captured"][b:c] > 0)[0]            # in the order of the search's move list
            if not len(royal):
                continue
            mover_is_sente = (ply % 2 == 0) == sente_first
            rec = np.zeros(1, CAPTURE)[0]
            rec["group"], rec["decided"] = (0 if self_play else int(agent_of[ply])), bool(decided[ply])
            rec["by_rule"] = bool(s["by_rule"][ply]) or p["kind"] != records.KIND_SEARCHED
            rec["took"], rec["free"] = bool(s["royals_taken"][ply] > 0), bool(s["audit"][ply] & lib.AUDIT_ROYAL_FREE)
            rec["royals_behind"] = int(s["royals"][ply][1 if mover_is_sente else 0])
            rec["value"], rec["pieces"], rec["game"], rec["full"] = mover[ply], int(s["pieces"][ply].sum()), game_index, bool(p["flags"] & records.PLY_FULL)
            rec["prior"] = rec["q_capture"] = rec["q_other"] = rec["q_played"] = rec["target"] = np.nan
            d = game.detail(ply)
            if d is not None and not rec["by_rule"]:
                logits, visits, _head = d
                prior = R.prior_of(logits)
                rec["detail"], rec["prior"] = True, float(prior[royal].sum())
                rec["rank"] = int((prior > prior[royal].max()).sum())
                rec["first_by_prior"] = rec["rank"] == 0
                q = {int(v["move"]): float(v["q"][0]) - float(v["q"][2]) for v in visits if int(v["visits"]) > 0}
                seen = [q[int(m)] for m in royal if int(m) in q]
                others = [v for m, v in q.items() if m not in set(int(x) for x in royal)]
                rec["looked_at"] = bool(seen)
                if seen:
                    rec["q_capture"] = max(seen)
                if others:
                    rec["q_other"] = max(others)
                if int(p["sorted"]) in q:
                    rec["q_played"] = q[int(p["sorted"])]
                which = sente_agent if mover_is_sente else 1 - sente_agent
                scale = float(h["agent"][which]["c_scale"]) if target_scale is None else float(target_scale)
                pi, _v = enc.improved_policy(logits, p["raw"].astype(np.float32), visits, float(h["agent"][which]["c_visit"]), scale)
                rec["target"] = float(pi[royal].sum())
            out.append(rec)
    return np.array(out, CAPTURE) if out else np.zeros(0, CAPTURE)


def captures_of(files, self_play, target_scale=None, processes=32):
    with multiprocessing.Pool(min(processes, max(1, len(files)))) as pool:
        parts = pool.map(captures_file, [(f, self_play, target_scale, k) for k, f in enumerate(files)], chunksize=1)
    return np.concatenate(parts) if parts else np.zeros(0, CAPTURE)


def captures_summary(c):
    """The numbers of a set of such positions."""
    n = len(c)
    out = {"positions": int(n)}
    if not n:
        return out
    rule = c["by_rule"]
    d = c[c["detail"] & ~rule]
    mean = lambda x: float(np.mean(x)) if len(x) else None
    seen = d[d["looked_at"]]
    both = seen[np.isfinite(seen["q_other"])]
    out.update(by_rule=int(rule.sum()), by_rule_took=int(c["took"][rule].sum()), games=int(len(np.unique(c["game"]))),
               searched=int(len(d)), took=mean(d["took"]), free=mean(d["free"]),
               behind_has_one_royal=mean(d["royals_behind"] == 1),
               prior=quartiles(d["prior"].tolist()), prior_mean=mean(d["prior"]), prior_under_1_percent=mean(d["prior"] < 0.01),
               first_by_prior=mean(d["first_by_prior"]), among_the_16_by_prior=mean(d["rank"] < 16), looked_at=mean(d["looked_at"]),
               took_when_looked_at=mean(seen["took"]), took_when_not=mean(d["took"][~d["looked_at"]]),
               target=mean(d["target"]), target_less_prior=mean(d["target"] - d["prior"]),
               target_less_prior_se=float(np.std(d["target"] - d["prior"], ddof=1) / np.sqrt(len(d))) if len(d) > 1 else None,
               q_capture=quartiles(both["q_capture"].tolist()), q_other=quartiles(both["q_other"].tolist()),
               q_capture_less_other=quartiles((both["q_capture"] - both["q_other"]).tolist()),
               capture_is_best=mean(both["q_capture"] >= both["q_other"]), capture_within_002=mean(both["q_capture"] >= both["q_other"] - 0.02),
               took_when_best=mean(both["took"][both["q_capture"] >= both["q_other"]]), took_when_not_best=mean(both["took"][both["q_capture"] < both["q_other"]]),
               all_values_high=mean((both["q_capture"] >= 0.9) & (both["q_other"] >= 0.9)),
               took_when_all_high=mean(both["took"][(both["q_capture"] >= 0.9) & (both["q_other"] >= 0.9)]))
    return out


def captures_main(a):
    import loop
    d = out_dir(a.run)
    result = {}
    for label, (prefix, name_a, name_b) in (parse_matches(a.match) if a.match else []):
        c = captures_of(sorted(glob.glob(prefix + "-*.tkg")), False)
        for agent, name in ((0, name_a), (1, name_b)):
            sel = c[c["group"] == agent]
            result["%s, in the match %s" % (name, label)] = {"decided": captures_summary(sel[sel["decided"]]), "not_decided": captures_summary(sel[~sel["decided"]])}
    for i in ([int(x) for x in a.self_play.split(",")] if a.self_play else []):
        files = sorted(glob.glob(os.path.join(loop.iteration_dir(os.path.abspath(a.run), a.series, i), "games", "g-*.tkg")))
        c = captures_of(files, True, a.target_scale)
        result["self-play of iteration %d" % i] = {"decided": captures_summary(c[c["decided"]]), "not_decided": captures_summary(c[~c["decided"]])}
    json.dump(result, open(os.path.join(d, "captures%s.json" % a.name), "w"), indent=1)
    captures_table(result)


def captures_table(result):
    pc = lambda x, dgt=0: "-" if x is None else ("%." + str(dgt) + "f %%") % (100 * x)
    q3 = lambda x: "-" if not x else "%.2f (%.2f to %.2f)" % (x[1], x[0], x[2])
    for part, title in (("decided", "Decided positions in which the mover can take a royal"), ("not_decided", "The same in positions that are not decided")):
        print("| %s | Positions (games) | Decided by the root's rule or not searched (taken) | Searched | The side behind has one royal | The capture is free | Prior on the capture, median (quartiles) | "
              "Under 1 %% | First by prior | Among the 16 highest | Looked at by the search | Taken | Taken when looked at | The target on the capture less the prior | "
              "Value of the capture | of the best other move | The capture less the best other | The capture is the best looked at | Taken when it is | when it is not | Both at 0.9 or more | Taken then |" % title)
        print("| --- |" + " --- |" * 21)
        for label, r in result.items():
            x = r[part]
            if not x.get("searched"):
                print("| %s | %d |%s" % (label, x["positions"], " - |" * 20))
                continue
            print("| %s | %d (%d) | %d (%d) | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %+.3f ± %.3f | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                label, x["positions"], x["games"], x["by_rule"], x["by_rule_took"], x["searched"], pc(x["behind_has_one_royal"]), pc(x["free"]),
                "%.3f (%.3f to %.3f)" % (x["prior"][1], x["prior"][0], x["prior"][2]), pc(x["prior_under_1_percent"]), pc(x["first_by_prior"]), pc(x["among_the_16_by_prior"]),
                pc(x["looked_at"]), pc(x["took"]), pc(x["took_when_looked_at"]), x["target_less_prior"], x["target_less_prior_se"] or 0.0,
                q3(x["q_capture"]), q3(x["q_other"]), q3(x["q_capture_less_other"]), pc(x["capture_is_best"]), pc(x["took_when_best"]), pc(x["took_when_not_best"]),
                pc(x["all_values_high"]), pc(x["took_when_all_high"])))
        print()


# ---------------------------------------------------------------- the values of the root moves in decided positions

ROOT = np.dtype([("group", "u1"), ("decided", "?"), ("moves", "<u2"), ("best", "<f4"), ("second", "<f4"), ("median", "<f4"), ("worst", "<f4"),
                 ("high", "<f4"), ("played_first_by_prior", "?"), ("played_best", "?"), ("played_less_best", "<f4")])
EVERY = 21      # every 21st ply of a game is read: an odd step, so that both sides are read


def roots_file(args):
    """Of every EVERYth searched ply of the games in the record file: the values the search gave the root moves
    it looked at. decided: the game has a lead that holds to the end, the ply is after its beginning and the
    mover is the side ahead."""
    from tkaz import royals as R
    path, = args
    enc = rows.encoder()
    out = []
    for game in records.read_games(path):
        h, n = game.header, game.moves
        if n == 0:
            continue
        s = enc.scan(game.raw, n, False, 0)
        sente_first = game.start_sfen.split()[1] == "b"
        sente_agent = int(h["sente_agent"])
        t = np.arange(n)
        agent_of = np.where((t % 2 == 0) == sente_first, sente_agent, 1 - sente_agent)
        plies = game.plies[:n]
        mover = plies["mix"][:, 0].astype(np.float64) - plies["mix"][:, 2].astype(np.float64)
        lead_from, lead_side = lead_of(np.where(agent_of == 0, mover, -mover))
        for ply in range(EVERY // 2, n, EVERY):
            p = plies[ply]
            d = game.detail(ply)
            if d is None or p["kind"] != records.KIND_SEARCHED or s["by_rule"][ply]:
                continue
            logits, visits, _head = d
            q = {int(v["move"]): float(v["q"][0]) - float(v["q"][2]) for v in visits if int(v["visits"]) > 0}
            if len(q) < 2 or int(p["sorted"]) not in q:
                continue
            v = np.sort(np.array(list(q.values())))[::-1]
            prior = R.prior_of(logits)
            rec = np.zeros(1, ROOT)[0]
            rec["group"] = int(agent_of[ply])
            rec["decided"] = lead_from is not None and ply >= lead_from and int(agent_of[ply]) == lead_side
            rec["moves"], rec["best"], rec["second"], rec["median"], rec["worst"] = len(v), v[0], v[1], np.median(v), v[-1]
            rec["high"] = float((v >= 0.9).mean())
            rec["played_first_by_prior"] = int(p["sorted"]) == int(np.argmax(prior))
            rec["played_best"] = q[int(p["sorted"])] >= v[0]
            rec["played_less_best"] = q[int(p["sorted"])] - v[0]
            out.append(rec)
    return np.array(out, ROOT) if out else np.zeros(0, ROOT)


def roots_summary(r):
    if not len(r):
        return {"positions": 0}
    mean = lambda x: float(np.mean(x))
    return {"positions": int(len(r)), "moves_looked_at": float(np.median(r["moves"])),
            "best": quartiles(r["best"].tolist()), "best_less_second": quartiles((r["best"] - r["second"]).tolist()),
            "best_less_median": quartiles((r["best"] - r["median"]).tolist()), "best_less_worst": quartiles((r["best"] - r["worst"]).tolist()),
            "within_001_of_the_best": mean((r["best"] - r["median"]) < 0.01), "moves_at_09_or_more": mean(r["high"]),
            "all_at_09_or_more": mean(r["high"] >= 1.0), "played_first_by_prior": mean(r["played_first_by_prior"]),
            "played_best": mean(r["played_best"])}


def roots_main(a):
    d = out_dir(a.run)
    result = {}
    for label, (prefix, name_a, name_b) in parse_matches(a.match):
        files = sorted(glob.glob(prefix + "-*.tkg"))
        with multiprocessing.Pool(min(32, max(1, len(files)))) as pool:
            r = np.concatenate(pool.map(roots_file, [(f,) for f in files], chunksize=1))
        for agent, name in ((0, name_a), (1, name_b)):
            sel = r[r["group"] == agent]
            result["%s, in the match %s" % (name, label)] = {"decided": roots_summary(sel[sel["decided"]]), "not_decided": roots_summary(sel[~sel["decided"]])}
    json.dump(result, open(os.path.join(d, "roots.json"), "w"), indent=1)
    pc = lambda x: "%.0f %%" % (100 * x)
    q3 = lambda x: "%.3f (%.3f to %.3f)" % (x[1], x[0], x[2])
    for part, title in (("decided", "The side ahead in decided positions"), ("not_decided", "All other positions")):
        print("| %s | Searches read | Moves looked at | The best move's value | The best less the second | The best less the median move | The best less the worst | "
              "The median move within 0.01 of the best | Moves at 0.9 or more | All of them | The move played is the first by prior | It has the best value |" % title)
        print("| --- |" + " --- |" * 11)
        for label, x in result.items():
            x = x[part]
            if not x["positions"]:
                continue
            print("| %s | %d | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                label, x["positions"], x["moves_looked_at"], q3(x["best"]), q3(x["best_less_second"]), q3(x["best_less_median"]), q3(x["best_less_worst"]),
                pc(x["within_001_of_the_best"]), pc(x["moves_at_09_or_more"]), pc(x["all_at_09_or_more"]), pc(x["played_first_by_prior"]), pc(x["played_best"])))
        print()


# ---- a royal that can be taken: what follows in self-play when it is taken and when it is not (2026-12-20)

TAKEN = np.dtype([("iteration", "<u2"), ("game", "<u4"), ("ply", "<u4"), ("took", "?"), ("free", "?"), ("full", "?"), ("value", "<f4"), ("royals_mover", "u1"),
                  ("royals_other", "u1"), ("pieces", "<u2"), ("plies_to_end", "<u4"), ("plies_left", "<u4"), ("result", "i1"), ("cut", "?"), ("start_kind", "u1")])
TAKEN_VALUES = [(-1.01, 0.0), (0.0, 0.5), (0.5, 0.9), (0.9, 0.97), (0.97, 0.99), (0.99, 1.01)]
TAKEN_ROOM = 256            # plies left to the horizon from which a position has room to be won in its episode
TAKEN_NAMES = ["under 0", "0 to 0.5", "0.5 to 0.9", "0.9 to 0.97", "0.97 to 0.99", "0.99 or more"]


def taken_file(args):
    """The plies of a record file of self-play at which the mover can take a royal and the search decides the
    move (the root is not played by rule): whether it takes one, the search's value of the position for the
    mover, and what becomes of the episode for the mover: result 1 won, -1 lost, 0 no winner; cut: the episode
    ended at its horizon (result 0); plies_to_end: from the position to the end of the episode; plies_left: from
    the position to the horizon of the episode, which is the room it has to end in."""
    path, iteration, file_index = args
    enc = rows.encoder()
    out = []
    for game_index, game in enumerate(records.read_games(path), 100000 * file_index):
        h, n = game.header, game.moves
        if n == 0:
            continue
        s = enc.scan(game.raw, n, True, 0)
        sente_first = game.start_sfen.split()[1] == "b"
        plies = game.plies[:n]
        value = plies["mix"][:, 0].astype(np.float64) - plies["mix"][:, 2].astype(np.float64)
        idx = np.nonzero((s["audit"] & lib.AUDIT_ROYAL_CAPTURABLE != 0) & (plies["kind"] == records.KIND_SEARCHED) & (s["by_rule"] == 0))[0]
        winner, cut = int(h["winner"]), int(h["end"]) == records.END_TRUNCATED
        for ply in idx:
            ply = int(ply)
            mover_is_sente = (ply % 2 == 0) == sente_first
            rec = np.zeros(1, TAKEN)[0]
            rec["iteration"], rec["game"], rec["ply"] = iteration, game_index, ply
            rec["took"], rec["free"] = bool(s["royals_taken"][ply] > 0), bool(s["audit"][ply] & lib.AUDIT_ROYAL_FREE)
            rec["full"], rec["value"] = bool(plies[ply]["flags"] & records.PLY_FULL), value[ply]
            rec["royals_mover"], rec["royals_other"] = int(s["royals"][ply][0 if mover_is_sente else 1]), int(s["royals"][ply][1 if mover_is_sente else 0])
            rec["pieces"], rec["plies_to_end"], rec["cut"], rec["start_kind"] = int(s["pieces"][ply].sum()), n - ply, cut, int(h["start_kind"])
            rec["plies_left"] = max(0, int(h["horizon"]) - ply)
            rec["result"] = 0 if winner < 0 or cut else (1 if (winner == 0) == mover_is_sente else -1)
            out.append(rec)
    return np.array(out, TAKEN) if out else np.zeros(0, TAKEN)


def taken_of(files, processes=24):
    """files: [(path, iteration)]."""
    with multiprocessing.Pool(min(processes, max(1, len(files)))) as pool:
        parts = pool.map(taken_file, [(f, i, k) for k, (f, i) in enumerate(files)], chunksize=1)
    return np.concatenate(parts) if parts else np.zeros(0, TAKEN)


def taken_cell(x):
    """The numbers of one set of such positions."""
    n = len(x)
    if not n:
        return {"positions": 0}
    won = x["result"] > 0
    return {"positions": int(n), "episodes": int(len(np.unique(x["game"].astype(np.int64) * 100 + x["iteration"] % 100))), "value": float(x["value"].mean()),
            "won": float(won.mean()), "lost": float((x["result"] < 0).mean()), "cut": float(x["cut"].mean()), "no_winner": float(((x["result"] == 0) & ~x["cut"]).mean()),
            "plies_to_the_win": quartiles(x["plies_to_end"][won].tolist()), "plies_to_the_end": quartiles(x["plies_to_end"].tolist()),
            "pieces": quartiles(x["pieces"].tolist()), "plies_left": quartiles(x["plies_left"].tolist())}


def taken_first(t):
    """One position of every episode and class of value (TAKEN_VALUES): the first. So that the rows of a class are
    of different episodes and a standard error can be given."""
    key = t["iteration"].astype(np.int64) * 10 ** 9 + t["game"].astype(np.int64)
    cls = np.array([bin_of(float(v), TAKEN_VALUES) for v in t["value"]], np.int64)
    order = np.lexsort((t["ply"], cls, key))
    k2, c2 = key[order], cls[order]
    first = np.concatenate([[True], (k2[1:] != k2[:-1]) | (c2[1:] != c2[:-1])]) if len(t) else np.zeros(0, bool)
    return t[order[first]]


def taken_summary(t):
    """Taken against not taken, by the value of the position: all such positions, and the first of every episode in
    the class with the difference in the share of won episodes and its standard error (two independent shares)."""
    out = {"positions": int(len(t)), "took": float(t["took"].mean()) if len(t) else None, "classes": {}}
    first = taken_first(t)
    for (lo, hi), name in zip(TAKEN_VALUES, TAKEN_NAMES):
        c = {}
        for label, x in (("all", t[(t["value"] >= lo) & (t["value"] < hi)]), ("first", first[(first["value"] >= lo) & (first["value"] < hi)])):
            a, b = x[x["took"]], x[~x["took"]]
            c[label] = {"taken": taken_cell(a), "not_taken": taken_cell(b)}
            if len(a) and len(b):
                for what, ya, yb in (("won", a["result"] > 0, b["result"] > 0), ("lost", a["result"] < 0, b["result"] < 0)):
                    pa, pb = ya.mean(), yb.mean()
                    c[label][what + "_taken_less_not"] = [float(pa - pb), float(np.sqrt(pa * (1 - pa) / len(a) + pb * (1 - pb) / len(b)))]
        out["classes"][name] = c
    return out


def taken_files(run, series, iterations):
    """[(record file of self-play, iteration)] of the iterations (a list of numbers)."""
    return [(f, i) for i in iterations for f in sorted(glob.glob(os.path.join(os.path.abspath(run), series, "%04d" % i, "games", "g-*.tkg")))]


def taken_numbers(t):
    """What is kept of a set of such positions: all of them, those with room to be won in their episode, and
    those whose capture is free or not by the audit's count."""
    return {"all": taken_summary(t), "room": taken_summary(t[t["plies_left"] >= TAKEN_ROOM]), "not_free": taken_summary(t[~t["free"]]), "free": taken_summary(t[t["free"]])}


def taken_lines(s, label):
    """The table of one summary (taken_summary) as lines of a page; label: "all" (every position) or "first" (the first of every episode in the class)."""
    pc = lambda v: "-" if v is None else "%.1f %%" % (100 * v)
    lines = ["| Value | | Positions | Mean value | The mover wins the episode | loses | cut | Plies to the win, median (quartiles) | Pieces, median | Plies left to the horizon, median | Won: taken less not taken |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for cname in TAKEN_NAMES:
        c = s["classes"][cname][label]
        d = c.get("won_taken_less_not")
        for k, row in (("taken", c["taken"]), ("not taken", c["not_taken"])):
            if not row["positions"]:
                lines.append("| %s | %s | 0 | | | | | | | | |" % (cname, k))
                continue
            lines.append("| %s | %s | %d | %.3f | %s | %s | %s | %s | %s | %s | %s |" % (
                cname, k, row["positions"], row["value"], pc(row["won"]), pc(row["lost"]), pc(row["cut"]), q(row["plies_to_the_win"]),
                "-" if not row["pieces"] else "%d" % row["pieces"][1], "-" if not row["plies_left"] else "%d" % row["plies_left"][1],
                ("%+.1f ± %.1f points" % (100 * d[0], 100 * d[1])) if d and k == "taken" else ""))
    return lines


TAKEN_TITLES = [("All such positions", "all"), ("With %d plies or more left to the horizon of the episode" % TAKEN_ROOM, "room"),
                ("The capture is not free by the audit's count", "not_free"), ("The capture is free", "free")]


def taken_main(a):
    iterations = []
    for part in a.iterations.split(","):
        lo, hi = (int(v) for v in (part.split("-") if "-" in part else (part, part)))
        iterations += list(range(lo, hi + 1))
    files = taken_files(a.run, a.series, iterations)
    t = taken_of(files, a.processes)
    name = "taken_%s_%s" % (a.series, a.iterations.replace(",", "_"))
    np.save(os.path.join(out_dir(a.run), name + ".npy"), t)
    summary = dict(taken_numbers(t), iterations=a.iterations, files=len(files))
    json.dump(summary, open(os.path.join(out_dir(a.run), name + ".json"), "w"), indent=1)
    lines = ["# A royal that can be taken, in self-play of iterations %s: what follows when it is taken and when it is not" % a.iterations, "",
             "Positions in which the mover can take a royal and the search decides the move (not played by rule). The value is the search's, for the mover.", ""]
    for title, key in TAKEN_TITLES:
        s = summary[key]
        lines += ["## %s: %d, taken in %s" % (title, s["positions"], "-" if s["took"] is None else "%.1f %%" % (100 * s["took"])), ""]
        for label, what in (("all", "Every position"), ("first", "The first of every episode in the class")):
            lines += [what + ":", ""] + taken_lines(s, label) + [""]
    path = os.path.join(out_dir(a.run), name + ".md")
    open(path, "w").write("\n".join(lines) + "\n")
    print(path)
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("games")
    p.add_argument("--run", required=True)
    p.add_argument("--match", required=True, help="label=PREFIX of the record files, comma separated")
    p = sub.add_parser("play")
    p.add_argument("--run", required=True)
    p.add_argument("--match", required=True, help="label=PREFIX:NET_A:NET_B, comma separated; `games` must have been run with the same labels")
    p.add_argument("--sample", type=int, default=30, help="positions of every match")
    p.add_argument("--more", type=int, default=10000, help="plies more")
    p.add_argument("--seed", type=int, default=20261216)
    p = sub.add_parser("played")
    p.add_argument("--run", required=True)
    p = sub.add_parser("episodes")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--iterations", default="1-12,25-36")
    p = sub.add_parser("captures")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--match", default=None, help="label=PREFIX:NAME_A:NAME_B, comma separated")
    p.add_argument("--self-play", default=None, help="iterations whose records of self-play are read, comma separated")
    p.add_argument("--target-scale", type=float, default=None, help="the value weight the policy target is built with (default: the one the search played with)")
    p.add_argument("--name", default="", help="a suffix for the file of results")
    p = sub.add_parser("roots")
    p.add_argument("--run", required=True)
    p.add_argument("--match", required=True, help="label=PREFIX:NAME_A:NAME_B, comma separated")
    p = sub.add_parser("taken")
    p.add_argument("--run", required=True)
    p.add_argument("--series", default="iter2")
    p.add_argument("--iterations", required=True, help="iterations whose records of self-play are read, as 37-52 or 37,40")
    p.add_argument("--processes", type=int, default=24)
    a = ap.parse_args()
    return {"games": games_main, "play": play_main, "played": played_main, "episodes": episodes_main, "captures": captures_main, "roots": roots_main,
            "taken": taken_main}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
