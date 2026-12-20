"""The report of an iteration and the tripwires (docs/az_training_v0.3.md, 6.1 and 6.3)."""
import numpy as np
import torch

from . import archive as A
from . import episodes as E
from . import lib, records, royals, train


def episode_stats(ep):
    """By kind of start: how the episodes went."""
    out = {}
    for kind, name in A.START_NAMES.items():
        e = ep[ep["start_kind"] == kind]
        if len(e) == 0:
            continue
        real = E.has_real_result(e["end"])
        out[name] = {
            "episodes": int(len(e)), "plies": int(e["plies"].sum()), "mean_plies": float(e["plies"].mean()),
            "real_result": float(real.mean()), "cut": float((e["end"] == records.END_TRUNCATED).mean()),
            "bare_royals": float((e["end"] == records.END_BARE_ROYALS).mean()),
            "decided": float((e["winner"] >= 0).mean()),
            "repetition": float(np.isin(e["end"], (2, 3, 4)).mean()), "move_limit": float((e["end"] == records.END_MOVE_LIMIT).mean()),
            "no_capture_or_promotion": float((e["progress"] == 0).mean()),
            "first_royal_fell": float((e["first_royal"] >= 0).mean()),
            "proven_roots": float(e["proven"].sum() / max(1, e["searched"].sum())),
        }
    return out


def class_shares_of_games(ep):
    """The classes of E positions in whole games, a game drawn first and then one of its endgame positions."""
    share, games = np.zeros(len(A.CLASS_EDGES)), 0
    edges = A.CLASS_EDGES + [1 << 30]
    for e in ep:
        length = int(e["plies"]) - int(e["first_royal"]) - 1
        if e["first_royal"] < 0 or length <= 0:
            continue
        games += 1
        for c in range(len(A.CLASS_EDGES)):
            share[c] += (min(edges[c + 1], length) - min(edges[c], length)) / length
    return [float(x) for x in share / games] if games else None, games


def t4_share(ep, since_at_start, limit=512):
    """Of the E episodes that started within `limit` plies of the first royal's fall: the share with a real result.
    since_at_start: for each episode the plies since the royal fell at its start (-1: not an E start)."""
    sel = (ep["start_kind"] == A.START_E) & (since_at_start >= 0) & (since_at_start < limit)
    if not sel.any():
        return None, 0
    return float(E.has_real_result(ep["end"][sel]).mean()), int(sel.sum())


def real_scores(real, kinds=None):
    """The measures against real results of review 2.1, on the plies that have a value of the network."""
    r = real[np.isfinite(real["value"])]
    if kinds is not None:
        r = r[np.isin(r["start_kind"], kinds)]
    if len(r) == 0:
        return {"n": 0}
    return train.result_scores(r["value"], r["material"], r["result"], r["plies_to_end"])


def material_scores(real):
    """The material predictor alone, on all plies (for games of players without a network)."""
    s = train.result_scores(real["material"], real["material"], real["result"], real["plies_to_end"])
    return {k: v for k, v in s.items() if "material" in k or k.startswith("n")}


@torch.no_grad()
def drift(net, device, blocks, per_block=1500, seed=0):
    """By the age of the rows (blocks: [(age, Block)]): the mean absolute difference between the value the
    record keeps for a row (the search's, and the network's of then) and the network's value now. W - L."""
    was = net.training
    net.eval()
    enc = lib.Encoder(threads=24)
    rng = np.random.default_rng(seed)
    out = []
    for age, block in blocks:
        idx = np.sort(rng.choice(len(block), min(per_block, len(block)), replace=False))
        rows, _policy = block.take(idx)
        rows = rows[rows["kind"] == records.KIND_SEARCHED]
        now = []
        for a in range(0, len(rows), 256):
            e = enc.encode(rows["sample"][a:a + 256])
            batch, _ = train.to_torch(e, None, device)
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                v = torch.softmax(net(batch)["value"].float(), 1).cpu().numpy()
            now.append(v[:, 0] - v[:, 2])
        now = np.concatenate(now) if now else np.zeros(0)
        scalar = lambda name: rows[name][:, 0] - rows[name][:, 2]
        out.append({"age": int(age), "rows": int(len(rows)), "search_value": float(np.abs(now - scalar("mix")).mean()) if len(rows) else None,
                    "network_value_then": float(np.abs(now - scalar("raw")).mean()) if len(rows) else None})
    net.train(was)
    return out


LEAD = 0.9          # the search's value of a position, win less loss, from which its side counts as ahead


def leads_of(block):
    """The leads of the self-play episodes of a block of rows, and what became of them. A lead: the first
    searched position of an episode that the search values at LEAD or more for a side (the positions of the
    finishing test). won, lost: the episode ended with a win of that side, of the other; cut: at its horizon."""
    from . import records, rows
    out = {"episodes": 0, "leads": 0, "won": 0, "lost": 0, "no_winner": 0, "cut": 0}
    for part in block.rows:
        part = np.asarray(part)
        part = part[part["source"] == rows.SOURCE_SELFPLAY]
        if not len(part):
            continue
        v = part["mix"][:, 0].astype(np.float64) - part["mix"][:, 2]
        game, ply = part["game"].astype(np.int64), part["ply"].astype(np.int64)
        out["episodes"] += len(np.unique(game))
        idx = np.nonzero((part["kind"] == records.KIND_SEARCHED) & (np.abs(v) >= LEAD))[0]
        if not len(idx):
            continue
        idx = idx[np.lexsort((ply[idx], game[idx]))]
        first = idx[np.concatenate([[True], game[idx][1:] != game[idx][:-1]])]          # the first such row of each episode
        result = part["sample"]["result"][first].astype(np.int64) * np.where(v[first] > 0, 1, -1)       # for the side ahead
        cut = part["end"][first] == records.END_TRUNCATED
        out["leads"] += len(first)
        out["cut"] += int(cut.sum())
        out["won"] += int((~cut & (result > 0)).sum())
        out["lost"] += int((~cut & (result < 0)).sum())
        out["no_winner"] += int((~cut & (result == 0)).sum())
    return out


# The guard on leads lost (T9), for iterations played with the bonus for the nearer win. It counts among the
# leads that have a winner (won or lost by the side ahead), since 2026-12-18 by the user's word: with the bonus
# three leads in five end where two in five did, so the count among all leads rises without any lead being
# played worse. Among leads with a winner the 24 iterations 13 to 36 without the bonus had 62 lost of 8,100
# (0.77 %), the first four with it 15 of 1,984 (0.76 %). The run stops above T9_ONE in one iteration that has
# at least T9_LEAST such leads, or above T9_FOUR over the last four iterations with the bonus together.
# (From 2026-12-17 to iteration 42 it counted among all leads: 1.5 % in one iteration, 1.0 % over four.)
T9_ONE, T9_FOUR, T9_LEAST = 0.030, 0.020, 300


def tripwires(report, history, reference, network_since=None):
    """Which tripwires fire on the report of an iteration. history: the reports of the iterations before
    it, oldest first; reference: the baseline's numbers. network_since: the iteration at which the series
    last took a network from outside (a change of size); T6 compares the policy alone with the iterations
    from there on only (2026-12-16). Returns {name: (fired, text)}."""
    out = {}
    # No tripwire is on the free royals (T2a and T2b until 2026-12-11): see reported().
    recent = (history + [report])[-5:]
    worse = [r["unseen"]["loss_value"] > r["unseen"]["value_constant"] for r in recent if r.get("unseen")]
    out["T3"] = (len(worse) == 5 and all(worse), "value loss on unseen rows %.4f, the constant guess %.4f; fires when worse in 5 iterations in a row (now %d of the last %d)" % (
        report["unseen"]["loss_value"], report["unseen"]["value_constant"], sum(worse), len(worse)))
    # No tripwire is on T4 either (until 2026-12-16): see reported() and t4_text().
    m, ref = report["since"]["median"], reference["since"]["median"]
    out["T5"] = (m > 2 * max(ref, 1), "median plies since the last capture or promotion %.0f (baseline: %.0f); fires above twice" % (m, ref))
    pooled = lambda rs: sum(r["policy_match"]["score"] * r["policy_match"]["games"] for r in rs) / sum(r["policy_match"]["games"] for r in rs)
    with_match = [r for r in history + [report] if r.get("policy_match") and (network_since is None or r.get("iteration", 0) >= network_since)]
    if len(with_match) >= 4:
        now = pooled(with_match[-2:])
        best = max(pooled(with_match[i:i + 2]) for i in range(len(with_match) - 3))
        out["T6"] = (now < best - 0.10, "policy alone against the baseline, pooled over two iterations: %.1f %%, the best pooled score before: %.1f %%; fires more than 10 points below" % (100 * now, 100 * best))
    else:
        out["T6"] = (False, "fewer than four matches of the policy alone%s: not judged" % ("" if network_since is None else " since the network of iteration %d came in" % network_since))
    worst = None
    for name in ("M", "E"):
        if name in report["episodes"] and name in reference["episodes"]:
            x, r0 = report["episodes"][name]["no_capture_or_promotion"], reference["episodes"][name]["no_capture_or_promotion"]
            fired = x > 2 * r0 and x > r0 + 0.05
            text = "%s episodes without any capture or promotion: %.1f %% (baseline: %.1f %%)" % (name, 100 * x, 100 * r0)
            if worst is None or fired:
                worst = (fired, text + "; fires above twice the baseline's and 5 points more")
    out["T7"] = worst or (False, "no M or E episodes")
    below = []
    for r in recent:
        s = r.get("real", {}).get("all", {})
        if s.get("auc_value_64") is not None and s.get("auc_material_64") is not None:
            below.append(s["auc_value_64"] < s["auc_material_64"])
    s = report["real"]["all"]
    out["T8"] = (len(below) == 5 and all(below), "AUC against real results up to 64 plies before the end: value %s, material %s; fires when below in 5 iterations in a row (now %d of the last %d)" % (
        fmt(s.get("auc_value_64")), fmt(s.get("auc_material_64")), sum(below), len(below)))
    if report.get("near") and report.get("leads"):
        le = report["leads"]
        decided = lambda x: x["won"] + x["lost"]                # the leads with a winner
        four = [r["leads"] for r in (history + [report]) if r.get("near") and r.get("leads")][-4:]
        lost4, decided4 = sum(x["lost"] for x in four), sum(decided(x) for x in four)
        fired = (decided(le) >= T9_LEAST and le["lost"] > T9_ONE * decided(le)) or (len(four) == 4 and lost4 > T9_FOUR * decided4)
        out["T9"] = (fired, "leads lost in self-play with the bonus for the nearer win, among the leads with a winner: %d of %d (%.2f %%), over the last %d such iterations %d of %d (%.2f %%); "
                            "fires above %.1f %% in one iteration with at least %d such leads or %.1f %% over four (without the bonus: 0.77 %%); among all leads %d of %d (%.2f %%), no limit" % (
                                le["lost"], decided(le), 100 * le["lost"] / max(1, decided(le)), len(four), lost4, decided4, 100 * lost4 / max(1, decided4), 100 * T9_ONE, T9_LEAST, 100 * T9_FOUR,
                                le["lost"], le["leads"], 100 * le["lost"] / max(1, le["leads"])))
    return out


DAY_1 = 12          # the iterations of day 1 of a series: the range of their numbers is what the rule below compares with
FAR = [("1024", "257 to 1,024 plies before the end"), ("more", "more than 1,024")]


def far_from_the_end(report, history, named=None, since=None):
    """The rule for going back to the mix B1 (training v0.3, 3.3): the AUC of the value against the real
    result on unseen rows more than 256 plies before the end of their episode, in its two classes, against
    a floor. Until a floor is named for the series, the floor of a class is its lowest of day 1 (iterations 1
    to DAY_1). named: the floors named for the series as it is now, {class: floor}, holding since iteration
    `since` (the schedule's "floor"; 2026-12-20: {"1024": 0.94} from iteration 55 of iter2, after the bonus
    and the size had changed the positions of the class); a class without a named floor is reported and
    not judged, and the count of iterations in a row begins anew with the named floor. "below": a judged
    class is under its floor; "in_a_row": for how many iterations up to this one. Reported and read at a
    checkpoint: three in a row send the mix back to B1. No tripwire."""
    now = {k: report["unseen"].get("real_auc_value_" + k) for k, _n in FAR}
    if named is None:
        day1 = [h for h in history if h.get("iteration", 0) <= DAY_1 and h.get("unseen")]
        if not day1 or report["iteration"] <= DAY_1:
            return {"auc": now, "floor": None, "below": False, "in_a_row": 0, "floor_since": None,
                    "text": "value against real results far from the end: AUC " + ", ".join("%s %s" % (fmt(now[k]), n) for k, n in FAR) + " (day 1: its range is the floor from the next day on)"}
        floor = {k: min(h["unseen"]["real_auc_value_" + k] for h in day1 if h["unseen"].get("real_auc_value_" + k) is not None) for k, _n in FAR}
        what = "lowest of day 1"
    else:
        floor = {k: (float(named[k]) if named.get(k) is not None else None) for k, _n in FAR}
        what = "the floor named from iteration %d" % since
    below = any(now[k] is not None and floor[k] is not None and now[k] < floor[k] for k, _n in FAR)
    run = 0
    for h in reversed(history):
        f = h.get("far_from_the_end", {})
        if not f.get("below") or f.get("floor_since") != since:
            break
        run += 1
    in_a_row = run + 1 if below else 0
    return {"auc": now, "floor": floor, "below": below, "in_a_row": in_a_row, "floor_since": since,
            "text": "value against real results far from the end: AUC " + ", ".join("%s %s (%s)" % (fmt(now[k]), n, "%s: %s" % (what, fmt(floor[k])) if floor[k] is not None else "no floor")
                                                                                   for k, n in FAR) +
                    "; below in %d iterations in a row (three send the mix back to B1 at the checkpoint)" % in_a_row}


def t4_text(report, reference):
    """T4 as a reported number (a tripwire until 2026-12-16, firing below half the baseline's share): of
    the E episodes from starts within 512 plies of the first royal's fall, the share with a real result.
    The guard against a network that cannot finish is condition (2') at the checkpoint (6.2)."""
    t4, n4 = report["t4"]["share"], report["t4"]["episodes"]
    if t4 is None:
        return "T4: no E episodes from starts within 512 plies of the royal's fall"
    ref = reference["t4"]["share"]
    return "T4: %.1f %% of %d E episodes from starts within 512 plies of the royal's fall end with a real result (baseline: %.1f %%; %s half of it, where it stopped a run until 2026-12-16); stops nothing" % (
        100 * t4, n4, 100 * ref, "below" if t4 < 0.5 * ref else "above")


def reported(report, history, reference):
    """What an iteration reports next to the tripwires and is not judged: the free royals that the search
    decided, the royals left when all could be kept, and T4. Returns {name: text}."""
    out = royals.reported(report["free_royal"], [h.get("free_royal") for h in history], report["audit"]["all"],
                          reference.get("audit", {}).get("all"))
    out["T4"] = t4_text(report, reference)
    le = report.get("leads")
    if le:
        decided = le["won"] + le["lost"]
        out["leads"] = "leads in self-play (a searched position valued at %.1f or more for a side): %d of %d episodes; the side ahead wins %d, loses %d (%.2f %% of the leads, %.2f %% of those with a winner), %d are cut%s" % (
            LEAD, le["leads"], le["episodes"], le["won"], le["lost"], 100 * le["lost"] / max(1, le["leads"]), 100 * le["lost"] / max(1, decided), le["cut"],
            "; with the bonus for the nearer win since iteration %d" % report["near"]["since"] if report.get("near") else "")
    if report.get("near") and report["near"].get("head"):
        h = report["near"]["head"]
        d = h.get("decided", {})
        out["head"] = "the head over the plies to the end of the network that played: fitted on %d rows of iterations %d to %d; on %d held-out episodes it orders %.1f %% of the pairs (pieces %.1f %%), in decided positions %s; the halves agree %.2f" % (
            h["rows"], h["iterations"][0], h["iterations"][1], h["episodes_held_out"], 100 * h["concordance"], 100 * h["concordance_pieces"],
            "-" if d.get("concordance") is None else "%.1f %%" % (100 * d["concordance"]), h["halves_agree"])
    return out


def fmt(x, digits=3):
    return "-" if x is None or (isinstance(x, float) and x != x) else ("%." + str(digits) + "f") % x
