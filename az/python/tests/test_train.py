#!/usr/bin/env python3
"""The trainer's side of the training method: rows and their targets, the losses, the digest of
records, the archive and the tripwires. Runs on the CPU, with a stand-in for the network in the games.

    .venv/bin/python az/python/tests/test_train.py
"""
import glob
import io
import os
import subprocess
import sys
import tempfile

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tkaz import archive as A  # noqa: E402
from tkaz import episodes as E  # noqa: E402
from tkaz import lib, model, pieces, records, report, rows, royals, selfplay, server, train  # noqa: E402
import loop  # noqa: E402
import probe  # noqa: E402
import days  # noqa: E402
import size  # noqa: E402
import where  # noqa: E402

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


def test_scores():
    rng = np.random.default_rng(1)
    score = rng.integers(0, 6, 300).astype(float)
    positive = rng.random(300) < 0.4
    pairs = sum((a > b) + 0.5 * (a == b) for a in score[positive] for b in score[~positive])
    check(abs(train.auc(score, positive) - pairs / (positive.sum() * (~positive).sum())) < 1e-12, "AUC against all pairs")
    check(np.isnan(train.auc([1, 2], [True, True])), "AUC without a second class")
    t = np.array([[1, 0, 0], [0, 0, 1], [0, 0, 1], [0, 0, 1]], float)
    check(abs(train.entropy_of_mean(t) + 0.25 * np.log(0.25) + 0.75 * np.log(0.75)) < 1e-9, "the constant guess")
    value = np.array([0.9, 0.8, -0.7, -0.9, 0.1, 0.0])
    result = np.array([1, 1, -1, -1, -1, 0])
    s = train.result_scores(value, -value, result, np.array([10, 100, 10, 100, 2000, 5]))
    check(s["auc_value_64"] == 1 and s["auc_material_64"] == 0 and s["n_64"] == 2 and s["n_more"] == 1 and s["n"] == 5, "scores by distance to the end")
    check(sum(row[0] for row in s["calibration"]) == 6 and s["calibration"][9][0] == 2 and s["calibration"][9][2] == 1, "calibration counts every row once")


def test_baseline_rows(tmp, enc):
    play("--games", 6, "--alternate", "--a", "baseline", "--b", "baseline", "--limit", 500, "--threads", 2, "--seed", 11, "--out", os.path.join(tmp, "base"))
    files = sorted(glob.glob(os.path.join(tmp, "base-*.tkg")))
    metas = rows.build_block("baseline", files, os.path.join(tmp, "base_rows"), processes=2, per_game=32, value_rows=16, seed=3)
    block = rows.Block(os.path.join(tmp, "base_rows"))
    check(sum(m["games"] for m in metas) == 6 and len(block) == 6 * 32, "32 rows of every game")
    r, policy = block.take(np.arange(len(block)))
    back, policy_back = block.take(np.arange(len(block))[::-1])
    check(back[::-1].tobytes() == r.tobytes() and all(np.array_equal(a, b) for a, b in zip(policy, policy_back[::-1])), "rows come back in the order asked for")
    check(np.all(r["flags"] & rows.ROW_SET) and int((r["flags"] & rows.ROW_VALUE != 0).sum()) == 6 * 16, "half of the rows carry the value loss")
    games = {}
    at = 0
    for f in files:
        for g in records.read_games(f):
            games[at] = g
            at += 1
    by_part = np.searchsorted(block.begin, np.arange(len(block)), side="right") - 1
    base = np.cumsum([0] + [m["games"] for m in block.meta])
    for i in range(0, len(block), 7):
        g = games[int(base[by_part[i]] + r["game"][i])]
        ply = int(r["ply"][i])
        winner = int(g.header["winner"])
        sente = (ply % 2 == 0) == (g.start_sfen.split()[1] == "b")
        expect = [0, 1, 0] if winner < 0 else [1, 0, 0] if (winner == 0) == sente else [0, 0, 1]
        check(list(r["value"][i]) == expect and r["plies_to_end"][i] == g.moves - ply, "the value target is the result of the game")
        s, royal, fate = enc.replay(g.raw, [ply])
        check(s.tobytes() == np.ascontiguousarray(r["sample"][i:i + 1]).tobytes() and np.array_equal(royal[0], r["royal"][i]) and
              np.array_equal(fate[0], r["fate"][i]), "position and labels are those of the replay")
        begin, index = enc.baseline_best(s)
        played = int(s["played"][0])
        check(played >= 0 and (np.array_equal(policy[i], index) if played in index else list(policy[i]) == [played]), "the policy target: the best set, or the mate checker's move")
    limit, n = block.first_games(4)
    check(n <= 4 and limit == int(block.begin[np.searchsorted(base, n)]), "the first games of a block")
    # the targets of a batch
    w = train.Losses(flagged_value_rows=True, epsilon=0.1)
    e = enc.encode(r["sample"][:16])
    t = train.targets_of(r[:16], policy[:16], e, w, np.random.default_rng(0))
    counts = np.diff(e["move_begin"])
    for i in range(16):
        tg = t["policy_target"][e["move_begin"][i]:e["move_begin"][i + 1]]
        inside = np.zeros(counts[i], bool)
        inside[policy[i]] = True
        check(abs(tg.sum() - 1) < 1e-5 and np.allclose(tg[~inside], 0.1 / counts[i]) and
              np.allclose(tg[inside], 0.1 / counts[i] + 0.9 / inside.sum()), "the smoothed set target")
        frame = r["fate"][i][::-1] if r["sample"]["stm"][i] else r["fate"][i]
        check(np.array_equal(t["fate_known"][i], frame > 0) and np.array_equal(t["fate_target"][i] > 0, frame == 2), "piece fate in the mover's frame")
        check(np.array_equal(e["board"][i] > 0, frame > 0), "a fate label for every piece and for nothing else")
    check(np.array_equal(t["value_weight"] > 0, r["flags"][:16] & rows.ROW_VALUE != 0) and not t["short_rows"].any(), "stage A: flagged value rows, no short-term target")
    t2 = train.targets_of(r, policy, enc.encode(r["sample"]), train.Losses(value_fraction=0.25), np.random.default_rng(0))
    check(0.1 < t2["value_weight"].mean() < 0.4, "a quarter of the rows carry the value loss")
    return block, files


def test_selfplay_rows(tmp, enc):
    play("--games", 3, "--horizon", 40, "--stand-in", "hash", "--m", 8, "--n", 16, "--full-prob", 0.5, "--threads", 1, "--seed", 5, "--out", os.path.join(tmp, "self"))
    path = os.path.join(tmp, "self-0.tkg")
    lam, lam_short = 0.9, 0.5
    meta = rows.selfplay_part(path, os.path.join(tmp, "self_rows", "p0000") if os.makedirs(os.path.join(tmp, "self_rows"), exist_ok=True) is None else "",
                              lam=lam, lam_short=lam_short, cut_average=16)
    block = rows.Block(os.path.join(tmp, "self_rows"))
    games = list(records.read_games(path))
    detail = sum(int((g.plies[:g.moves]["flags"] & records.PLY_DETAIL != 0).sum()) for g in games)
    check(len(block) == detail and meta["searched"] + meta["proven"] == detail and detail > 30, "a row for every ply searched in full")
    r, policy = block.take(np.arange(len(block)))
    for i in range(len(block)):
        g = games[int(r["game"][i])]
        ply = int(r["ply"][i])
        value, boot = records.value_targets(g, lam, "mix", 16)
        short, _ = records.value_targets(g, lam_short, "mix", 16)
        check(np.allclose(r["value"][i], value[ply]) and np.allclose(r["short"][i], short[ply]) and np.isclose(r["boot"][i], boot[ply]), "the value targets of a row")
        logits, visited, _d = g.detail(ply)
        pi, _mix = records.improved_policy(logits, g.plies["raw"][ply].astype(np.float32), visited)
        stored = policy[i].view(np.float16).astype(np.float32)
        check(len(stored) == g.plies["legal"][ply] and np.abs(stored - pi).max() < 2e-3 and r["flags"][i] == rows.ROW_POLICY | rows.ROW_SHORT, "the improved policy of a row")
        check(np.allclose(r["mix"][i], g.plies["mix"][ply]) and np.allclose(r["raw"][i], g.plies["raw"][ply]), "the stored values of a row")
    # the policy target with a value weight of its own
    os.makedirs(os.path.join(tmp, "self_rows_quarter"), exist_ok=True)
    rows.selfplay_part(path, os.path.join(tmp, "self_rows_quarter", "p0000"), lam=lam, lam_short=lam_short, cut_average=16, target_scale=0.25)
    r4, policy4 = rows.Block(os.path.join(tmp, "self_rows_quarter")).take(np.arange(len(block)))
    differs = 0
    for i in range(len(block)):
        g = games[int(r4["game"][i])]
        ply = int(r4["ply"][i])
        logits, visited, _d = g.detail(ply)
        pi, _mix = records.improved_policy(logits, g.plies["raw"][ply].astype(np.float32), visited, 50.0, 0.25)
        stored = policy4[i].view(np.float16).astype(np.float32)
        check(np.abs(stored - pi).max() < 2e-3, "the improved policy of a row, built with a quarter of the value weight")
        differs += np.abs(stored - policy[i].view(np.float16).astype(np.float32)).max() > 0.01
    check(differs > 0 and np.array_equal(r4["value"], r["value"]), "only the policy target changes with its weight")
    # an experiment: half the value target is the result of the game, in the episodes that have one
    os.makedirs(os.path.join(tmp, "self_rows_result"), exist_ok=True)
    rows.selfplay_part(path, os.path.join(tmp, "self_rows_result", "p0000"), lam=lam, lam_short=lam_short, cut_average=16, result_share=0.5)
    rr, _ = rows.Block(os.path.join(tmp, "self_rows_result")).take(np.arange(len(block)))
    for i in range(len(block)):
        g = games[int(rr["game"][i])]
        ply = int(rr["ply"][i])
        value, boot = records.value_targets(g, lam, "mix", 16)
        result, _ = records.value_targets(g, 1.0, "mix", 16)
        expected = value[ply] if boot[g.moves - 1] > 0 else 0.5 * value[ply] + 0.5 * result[ply]
        if g.plies["kind"][ply] == records.KIND_SEARCHED:
            check(np.allclose(rr["value"][i], expected, atol=1e-6), "half the value target is the result where the episode has one")
    # a cut episode: e is the mean of the last 16 values and of the search of the last position
    g = games[0]
    check(g.header["end"] == records.END_TRUNCATED and len(g.plies) == g.moves + 1, "the episodes are cut, with a search of the last position")
    v = g.plies["mix"].astype(np.float64)
    sente = (np.arange(len(v)) % 2 == 0) == (g.start_sfen.split()[1] == "b")
    v = np.where(sente[:, None], v, v[:, ::-1])
    e = v[g.moves - 16:].mean(0)
    value, boot = records.value_targets(g, 0.9, "mix", 16)
    last = e if sente[g.moves - 1] else e[::-1]
    check(np.allclose(value[-1], last, atol=1e-6) and boot[-1] == 1 and np.isclose(boot[0], 0.9 ** (g.moves - 1)), "the value a cut episode ends with")
    value0, _ = records.value_targets(g, 0.9, "mix", 0)
    check(np.allclose(value0[-1], v[g.moves] if sente[g.moves - 1] else v[g.moves][::-1], atol=1e-6), "without averaging: the search of the last position")
    s, o, m = rows.top_outside(np.array([0.0, 5, 4, -np.inf, 3, 1]), np.array([1, 5, 0]), np.array([0.1, 0.5, 0.2, 0, 0.1, 0.1]), top=3)
    check((s, o) == (3, 2) and abs(m - 0.2) < 1e-9, "sampled moves and policy outside the prior's first moves")
    return block


def test_losses(enc, base_block, self_block):
    torch.manual_seed(0)
    net = model.Net(model.Config.of_size("S", trunk="R"), server.tables_of(enc))
    w = train.Losses(fate=0.1, value_fraction=1.0)
    ra, pa = base_block.take(np.arange(4))
    rb, pb = self_block.take(np.arange(4))
    r, policy = np.concatenate([ra, rb]), pa + pb
    e = enc.encode(r["sample"])
    tn = train.targets_of(r, policy, e, w, np.random.default_rng(0))
    # the experiment without the policy loss on the rows of self-play: only their policy rows and targets go
    off = train.targets_of(r, policy, e, train.Losses(fate=0.1, value_fraction=1.0, selfplay_policy=False), np.random.default_rng(0))
    check(list(off["policy_rows"]) == [True] * 4 + [False] * 4 and list(tn["policy_rows"]) == [True] * 8 and
          np.array_equal(off["policy_target"][:e["move_begin"][4]], tn["policy_target"][:e["move_begin"][4]]) and
          not off["policy_target"][e["move_begin"][4]:].any() and np.array_equal(off["value_weight"], tn["value_weight"]) and
          np.array_equal(off["short_rows"], tn["short_rows"]), "without the policy loss on the rows of self-play")
    lw = loop.losses_of(loop.DEFAULTS, value_fraction=1.0, selfplay_policy=False)
    check(lw.value_fraction == 1.0 and not lw.selfplay_policy and lw.short == loop.DEFAULTS["short_weight"] and
          loop.losses_of(loop.DEFAULTS).value_fraction == loop.DEFAULTS["value_fraction"], "the loop's loss weights, and one of them changed")
    batch, t = train.to_torch(e, tn, torch.device("cpu"))
    net.eval()
    with torch.no_grad():
        out = net(batch)
        ls = train.losses(out, batch, t, w)
    # by hand, row by row
    begin = e["move_begin"]
    logits = out["policy"].numpy().astype(np.float64)
    pol = 0.0
    for i in range(8):
        x = logits[begin[i]:begin[i + 1]]
        logp = x - x.max() - np.log(np.exp(x - x.max()).sum())
        pol -= (tn["policy_target"][begin[i]:begin[i + 1]] * logp).sum()
    check(abs(float(ls["policy"]) - pol / 8) < 1e-3, "the policy loss")
    lv = torch.log_softmax(out["value"], 1).numpy()
    check(abs(float(ls["value"]) + (r["value"] * lv).sum() / 8) < 1e-4, "the value loss")
    lsh = torch.log_softmax(out["short"], 1).numpy()
    check(abs(float(ls["short"]) + (rb["short"] * lsh[4:]).sum() / 8) < 1e-4, "the short-term loss, on the self-play rows only")
    z = out["royals"].numpy().astype(np.float64)
    y = (r["royal"] == 1).astype(np.float64)
    known = r["royal"] != 2
    bce = np.logaddexp(0, z) - y * z
    check(abs(float(ls["royal"]) - bce[known].sum() / known.sum()) < 1e-4, "the royal loss, on the labels that are known")
    z = out["fate"].numpy().astype(np.float64)
    bce = np.logaddexp(0, z) - tn["fate_target"] * z
    check(abs(float(ls["fate"]) - (bce * tn["fate_known"]).sum() / 8) / float(ls["fate"]) < 1e-4, "the fate loss, summed over the pieces of a position")
    total = float(train.total_loss(ls, w))
    check(abs(total - float(ls["policy"] + ls["value"] + 0.25 * ls["short"] + 0.5 * ls["royal"] + 0.1 * ls["fate"])) < 1e-3, "the weights")
    # one step changes the network; a checkpoint brings it back
    tr = train.Trainer(net, torch.device("cpu"), lr=1e-3)
    before = tr.checkpoint()
    state = {k: v.clone() for k, v in before["state"].items()}
    step = tr.step(batch, t, w)
    check(step["total"] > 0 and any(not torch.equal(v, state[k]) for k, v in net.state_dict().items()), "a step changes the network")
    net2 = model.Net(model.Config(**before["config"]), server.tables_of(enc))
    net2.load_state_dict(state)
    net2.eval()
    with torch.no_grad():
        check(torch.allclose(net2(batch)["value"], out["value"], atol=1e-5), "a checkpoint holds the network")
    scores = train.evaluate(net, torch.device("cpu"), self_block, np.arange(min(24, len(self_block))), w, threads=2, real_results=np.zeros(min(24, len(self_block)), bool))
    check(scores["rows"] == min(24, len(self_block)) and scores["loss_value"] > 0 and "short_constant" in scores and "real_auc_value" not in scores, "scores on rows of self-play")
    idx = np.arange(0, len(base_block), 2)
    decided = int((base_block.take(idx)[0]["value"][:, 1] == 0).sum())
    scores = train.evaluate(net, torch.device("cpu"), base_block, idx, w, threads=2)
    check("real_auc_value" in scores and scores["policy_first"] <= 1 and scores["real_n"] == decided, "scores on rows of baseline games, against real results")


def test_digest_and_archive(tmp, enc, base_files):
    d = E.digest(base_files, os.path.join(tmp, "digest"), every=1, royal_audit=True, capture_every=4, processes=2)
    ep, cand = d["episodes"], d["candidates"]
    check(len(ep) == 6 and len(cand) == ep["plies"].sum() and len(d["real"]) == ep["plies"].sum(), "every ply of every game")
    check(d["audit"][:, E.ENGINE, 0].sum() == ep["plies"].sum() and d["audit"][:, E.FAST].sum() == 0, "the plies are the engine players'")
    a = E.audit_summary(d["audit"], d["regret"])
    check(a["scored"] == sum((int(p) + 3) // 4 for p in ep["plies"]) and a["winning_capture_taken"] > 0.9 and a["mean_regret"] < 0.5, "the baseline takes what it calls winning")
    check(np.isnan(d["real"]["value"]).all() and set(np.unique(d["real"]["result"])) <= {-1, 0, 1}, "no values in games of engine players")
    check(a["free_royal_by_rule_positions"] + a["free_royal_search_positions"] == a["free_royal_positions"], "a free royal: the root decides by rule, or the search")
    # material as a predictor: every royal at the value it has while another stands
    surplus = lib.last_royal_surplus()
    check(abs(surplus - (3671.877 - 367.188)) < 1e-3, "what the values add to a last royal")
    all_games = [g for f in base_files for g in records.read_games(f)]
    first_real = next(i for i, g in enumerate(all_games) if E.has_real_result(int(g.header["end"])))
    g = all_games[first_real]
    at = int(sum(x.moves for x in all_games[:first_real] if E.has_real_result(int(x.header["end"]))))
    sc = enc.scan(g.raw, g.moves)
    e = enc.encode(enc.replay(g.raw, np.arange(g.moves))[0])
    m = lib.material_for_prediction(sc["material"].astype(np.float64), sc["royals"], surplus)
    sente = (np.arange(g.moves) % 2 == 0) == (g.start_sfen.split()[1] == "b")
    mine = np.where(sente, m[:, 0] - m[:, 1], m[:, 1] - m[:, 0])
    check(np.abs(train.material_of(e) - mine).max() < 0.02 * (1 + np.abs(m).max() / 1000), "material from the features and from the scan")
    check(np.array_equal(d["real"]["material"][at:at + g.moves], mine.astype(np.float32)) and abs(m[0, 0] - m[0, 1]) < 0.01, "material next to the real results")
    check(np.allclose(lib.material_for_prediction(np.array([[4000.0, 900.0]]), np.array([[1, 2]]), surplus), [[4000 - surplus, 900]]), "only a last royal is corrected")
    for i, e in enumerate(ep):
        mine = cand[cand["episode"] == i]
        check(np.array_equal(mine["ply"], np.arange(e["plies"])) and np.array_equal(mine["since_royal"] >= 0, mine["ply"] > e["first_royal"]) or e["first_royal"] < 0,
              "plies since the first royal fell")
    rng = np.random.default_rng(2)
    arc = A.Archive(os.path.join(tmp, "archive"))
    counted = arc.add(0, A.seed_candidates(d, rng, 8), base_files)
    en = arc.entries
    check(counted["added_m"] == 6 * 8 and len(np.unique(en["chain"])) == 6 and np.all(en["depth"] == 0), "eight M positions of every game, a chain for every game")
    check(np.all((en["phase"] == A.E) == (en["since_royal"] >= 0)) and np.all(en["true_ply"] > 0) and len(np.unique(en["id"])) == len(en), "phases and ids")
    arc.save()
    again = A.Archive(os.path.join(tmp, "archive"))
    check(again.entries.tobytes() == en.tobytes() and again.files == arc.files and again.next_id == arc.next_id, "the archive is saved and loaded")
    # an episode from an entry starts in its position, with its counters and the move before it
    picks = arc.draw(rng, A.M, 5)
    lines = arc.job_lines(enc, picks, 100, A.START_M, 30)
    jobs = os.path.join(tmp, "jobs.txt")
    open(jobs, "w").write("\n".join(lines) + "\n")
    play("--jobs", jobs, "--a", "baseline", "--b", "baseline", "--threads", 1, "--seed", 9, "--out", os.path.join(tmp, "from"))
    started = {int(g.header["job"]): g for g in records.read_games(os.path.join(tmp, "from-0.tkg"))}
    for k, p in enumerate(picks):
        g, entry = started[100 + k], en[p]
        src = records.read_game_at(arc.files[entry["file"]], int(entry["offset"]))
        s, _r, _f = enc.replay(src.raw, [int(entry["ply"])])
        s0, _r, _f = enc.replay(g.raw, [0])
        same = all(np.array_equal(s[name], s0[name]) for name in ("board", "stm", "ply", "since_irreversible", "last_known", "last_from", "last_to"))
        check(same and g.header["archive_id"] == entry["id"] and g.header["start_kind"] == A.START_M and g.header["start_ply"] == entry["true_ply"],
              "an episode from an archive entry")
    # what its episodes leave behind: phase, plies since the royal fell and depth go on from the entry
    d2 = E.digest([os.path.join(tmp, "from-0.tkg")], os.path.join(tmp, "digest2"), every=4, processes=1)
    before = len(arc.entries)
    counted = arc.add(1, d2, [os.path.join(tmp, "from-0.tkg")])
    new = arc.entries[before:]
    check(len(new) == counted["added_m"] + counted["added_e"] and len(new) > 0 and np.all(new["depth"] == 1) and np.all(new["iteration"] == 1), "entries of the next depth")
    parent_chain = {int(e["id"]): int(e["chain"]) for e in en}
    by_job = {int(e["job"]): e for e in d2["episodes"]}
    check(set(new["chain"]) <= {parent_chain[int(by_job[100 + k]["archive_id"])] for k in range(5)}, "they stay in the chain of their source")
    arc2 = A.Archive(os.path.join(tmp, "archive2"), max_depth_m=0, max_depth_e=0)
    arc2.entries, arc2.files, arc2.next_id, arc2.next_chain = en.copy(), list(arc.files), arc.next_id, arc.next_chain
    c2 = arc2.add(1, d2, [os.path.join(tmp, "from-0.tkg")])
    check(c2["added_m"] == 0 and c2["left_out_deep"] > 0, "the limit on the depth of a chain")
    arc.expire(17)
    check(np.all(arc.entries["iteration"] == 1), "after 16 iterations the entries of the baseline games have left")
    # sampling: a chain first, and the classes of E starts with their shares
    syn = np.zeros(1012, A.ENTRY)
    syn["id"] = np.arange(1, 1013)
    syn["phase"] = A.E
    syn["chain"][:1000], syn["chain"][1000:1010], syn["chain"][1010:] = 1, 2, 3       # a chain of 1,000 entries, one of 10, one of 2
    syn["since_royal"] = 200
    syn["since_royal"][1010:] = [5, 3000]                                             # the third chain has one entry in E1 and one in E5
    arc3 = A.Archive(os.path.join(tmp, "archive3"))
    arc3.entries = syn
    picks = arc3.draw(np.random.default_rng(3), A.E, 20000, class_shares=[0.2, 0.2, 0.3, 0.2, 0.1])
    cls = A.class_of(syn["since_royal"][picks])
    share = np.bincount(cls, minlength=5) / len(picks)
    # classes E2 and E4 are empty: their shares go to the others in proportion
    check(np.allclose(share, [0.2 / 0.6, 0, 0.3 / 0.6, 0, 0.1 / 0.6], atol=0.015), "the shares of the classes")
    in3 = picks[cls == 2]
    check(abs((syn["chain"][in3] == 1).mean() - 0.5) < 0.03, "within a class a chain is drawn first: 1,000 entries weigh as much as 10")
    check(list(A.class_of(np.array([0, 31, 32, 127, 128, 511, 512, 2047, 2048, 9000]))) == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4], "the classes")
    s = arc3.summary()
    check(s["entries_e"] == 1012 and s["chains_e"] == 3 and abs(s["e_classes_by_chain_first"][2] - 2 / 3) < 1e-9, "the summary of the archive")


def test_probe(tmp, enc):
    """az/python/probe.py: the positions with a free royal, and games started from them."""
    play("--games", 4, "--alternate", "--a", "baseline", "--b", "baseline", "--limit", 4000, "--threads", 2, "--seed", 21, "--out", os.path.join(tmp, "long"))
    starts = []
    for path in sorted(glob.glob(os.path.join(tmp, "long-*.tkg"))):
        for g in records.read_games(path):
            free = np.nonzero(enc.scan(g.raw, g.moves, True, 0)["audit"] & lib.AUDIT_ROYAL_FREE)[0]
            if len(free):
                starts.extend(enc.replay(g.raw, free)[0])
    check(len(starts) > 0, "the baseline's games have positions with a free royal")
    jobs = os.path.join(tmp, "free_jobs.txt")
    with open(jobs, "w") as f:
        for k, s in enumerate(starts):
            f.write(enc.job_line(s, k, 0, A.START_E, 0, 2).rstrip("\n") + "\n")
    play("--jobs", jobs, "--stand-in", "hash", "--m", 8, "--n", 16, "--full-prob", 1, "--threads", 1, "--seed", 3, "--no-final-search",
         "--out", os.path.join(tmp, "freeplay"))
    found = probe.free_positions([os.path.join(tmp, "freeplay-*.tkg")], with_samples=True, processes=1)
    first = {r["job"]: r for r in found if r["ply"] == 0}
    check(sorted(first) == list(range(len(starts))), "every game started from a free royal is found, at its first ply")
    games = {int(g.header["job"]): g for g in records.read_games(os.path.join(tmp, "freeplay-0.tkg"))}
    for k, s in enumerate(starts):
        r, g = first.get(k), games[k]
        if r is None:
            continue
        back = np.frombuffer(bytes.fromhex(r["sample"]), lib.SAMPLE)[0]
        audit = enc.scan(g.raw, g.moves, True, 0)["audit"][0]
        check(np.array_equal(back["board"], s["board"]) and back["stm"] == s["stm"], "the position kept is the start")
        check(r["took"] == bool(audit & lib.AUDIT_TOOK_FREE) and r["full"] and (r["took"] or not r["by_rule"]), "taken or not, as the audit says")
        check(r["by_rule"] == (int(g.plies[0]["kind"]) in (records.KIND_WIN1, records.KIND_WIN3)), "by rule: the root played a win at once")
        if "candidates" in r:
            played = int(g.plies[0]["sorted"])
            e = enc.encode(enc.replay(g.raw, [0])[0])
            takes = bool(e["royals_captured"][played] > 0)
            check((not r["took"] or takes) and 0 < r["prior_of_capture"] <= 1 and len(r["candidates"]) <= 8, "the capture and the moves looked at")
            logits, visited, _d = g.detail(0)
            pi, _mix = records.improved_policy(logits, g.plies[0]["raw"], visited)
            check(abs(float(pi[e["royals_captured"] > 0].sum()) - r["target_on_capture"]) < 1e-5, "the share of the policy target on the capture")
    text = io.StringIO()
    probe.free_summary(found, text)
    check(text.getvalue().startswith("positions with a free royal: %d, taken %d" % (len(found), sum(r["took"] for r in found))), "the summary")
    # tkaz.royals counts the same positions, with the same prior and target
    pos = royals.positions(sorted(glob.glob(os.path.join(tmp, "freeplay-*.tkg"))), processes=1)
    mine = {(int(r["job"]), int(r["ply"])): r for r in pos}
    theirs = {(r["job"], r["ply"]): r for r in found if not r["by_rule"]}
    check(len(mine) > 0 and sorted(mine) == sorted(theirs), "tkaz.royals finds the positions the search decided")
    check(all(bool(mine[k]["took"]) == theirs[k]["took"] and bool(mine[k]["full"]) == theirs[k]["full"] for k in mine) and
          all(abs(mine[k]["prior"] - theirs[k]["prior_of_capture"]) < 1e-6 and abs(mine[k]["target"] - theirs[k]["target_on_capture"]) < 1e-5
              for k in mine if "prior_of_capture" in theirs[k]) and
          sum(np.isfinite(mine[k]["prior"]) for k in mine) == sum("prior_of_capture" in r for r in theirs.values()), "with what was taken, the prior and the target")
    nums = royals.numbers(pos)
    check(nums["positions"] == len(theirs) and nums["taken"] == sum(r["took"] for r in theirs.values()) and
          nums["episodes"] == len({k[0] for k in theirs}) and nums["searches_with_detail"] == sum("prior_of_capture" in r for r in theirs.values()), "and their numbers")
    quarter = royals.positions(sorted(glob.glob(os.path.join(tmp, "freeplay-*.tkg"))), target_scale=0.25, processes=1)
    d = np.isfinite(pos["prior"])
    check(np.allclose(quarter["prior"][d], pos["prior"][d]) and not np.allclose(quarter["target"][d], pos["target"][d]), "the target under another weight")
    # the position after a move, and the network's prior on the capture at fixed starts
    some = [r for r in found if not r["by_rule"]][:8]
    samples = np.frombuffer(b"".join(bytes.fromhex(r["sample"]) for r in some), lib.SAMPLE)
    e = enc.encode(samples)
    ok, afters = True, []
    for i in range(len(samples)):
        lo, hi = e["move_begin"][i], e["move_begin"][i + 1]
        capture = int(np.nonzero(e["royals_captured"][lo:hi] > 0)[0][0])
        after = enc.sample_after(samples[i], capture)[0]
        afters.append(after)
        g_before, g_after = e["global"][i], enc.encode(np.array([after]))["global"][0]
        # the opponent had k royals; it is to move now and has k - 1
        ok &= after["stm"] == 1 - samples[i]["stm"] and after["ply"] == samples[i]["ply"] + 1 and after["since_irreversible"] == 0
        ok &= int(np.argmax(g_before[3:6])) - 1 == int(np.argmax(g_after[0:3])) and after["last_known"] == 1
    check(ok and len(samples) > 0, "the position after the capture: the other side to move, with a royal less")
    try:
        enc.sample_after(samples[0], 60000)
        check(False, "a move that is not there is refused")
    except ValueError:
        check(True, "a move that is not there is refused")
    import torch
    from tkaz import server as server_mod
    net = server_mod.random_network(enc)
    is_open = np.arange(len(samples)) % 2 == 0
    got = royals.prior_at_starts(net, torch.device("cpu"), samples, is_open)
    batch, _ = train.to_torch(e, None, torch.device("cpu"))
    net.eval()
    with torch.no_grad():
        logits = net(batch)["policy"].numpy()
    by_hand = []
    for i in range(len(samples)):
        lo, hi = e["move_begin"][i], e["move_begin"][i + 1]
        p = np.exp(logits[lo:hi] - logits[lo:hi].max())
        by_hand.append(p[e["royals_captured"][lo:hi] > 0].sum() / p.sum())
    check(got["positions"] == len(samples) and abs(got["prior_on_capture"] - np.mean(by_hand)) < 1e-5 and
          abs(got["open_prior_on_capture"] - np.mean(np.array(by_hand)[is_open])) < 1e-5, "the prior on the capture at fixed starts")
    # the four sums of the global inputs, computed by the network: as the encoder has them, and with every royal at its
    # ordinary value. On the positions before and after the capture: after it a side often has one royal.
    samples = np.concatenate([samples, np.array(afters)])
    e = enc.encode(samples)
    batch, _ = train.to_torch(e, None, torch.device("cpu"))
    board, planes, sent = batch["board"], batch["planes"], batch["global"]
    last, flat = net.sums(board, planes, flat=False), net.sums(board, planes, flat=True)
    check(torch.allclose(last, sent[:, [18, 19, 22, 23]], atol=1e-6), "the network's own sums are the encoder's")
    value, last_royal = enc.value_table()
    desc = enc.descriptor_table()
    royal_token = desc[:, 1 + 56 + 32 + 20 + 3 + 5] > 0
    ok = True
    for i in range(len(samples)):
        b = e["board"][i].astype(np.int64)
        mover, opp = (b > 0) & (b <= lib.NNOT), b > lib.NNOT
        sums = [value[b[mover]].sum(), value[b[opp]].sum(), value[b[mover & (e["planes"][i][1] > 0)]].sum(), value[b[opp & (e["planes"][i][0] > 0)]].sum()]
        ok &= np.allclose(flat[i].numpy(), np.log2(1 + np.array(sums)) / 16, atol=1e-6)
        ok &= all((flat[i, k] < last[i, k]) == (royal_token[b[side]].sum() == 1) for k, side in ((0, mover), (1, opp)))
    single = bool((flat[:, :2] < last[:, :2]).any())
    check(ok and single, "with every royal at its ordinary value: the sums by hand, and lower where and only where a side has one royal")
    flat_net = model.Net(model.Config.of_size("S", trunk="R", royal_sums="flat"), server_mod.tables_of(enc))
    flat_net.load_state_dict(net.state_dict())
    flat_net.eval()
    with torch.no_grad():
        g = flat_net.globals_of(board, planes, sent)
        differs = not torch.allclose(flat_net(batch)["value"], net(batch)["value"])
    keep = [k for k in range(26) if k not in (18, 19, 22, 23)]
    check(torch.equal(g[:, keep], sent[:, keep]) and torch.allclose(g[:, [18, 19, 22, 23]], flat) and differs and
          model.Config(**flat_net.config_dict()).royal_sums == "flat" and model.Config(**{k: v for k, v in net.config_dict().items() if k != "royal_sums"}).royal_sums == "last",
          "a network with royal_sums = flat reads its own four numbers; a checkpoint from before has the encoder's")

    # the value of the capture against the other moves', from a trace
    decided = [r for r in found if not r["by_rule"]]
    check(len(decided) > 0, "the test games have free royals that the search decides")
    if decided:
        sample = np.frombuffer(bytes.fromhex(decided[0]["sample"]), lib.SAMPLE)
        royal = int(np.nonzero(enc.encode(sample)["royals_captured"] > 0)[0][0])
        other = [m for m in range(int(decided[0]["legal"])) if m != royal][:2]
        trace = os.path.join(tmp, "capture_trace.csv")
        with open(trace, "w") as f:
            f.write("job,ply,legal,raw,move,rank,prior,gumbel,captures,q1,q15,q64\n")
            f.write("0,0,9,0.1,%d,0,0.9,0,1,0.10,0.20,0.30\n" % royal)
            f.write("0,0,9,0.1,%d,1,0.05,0,0,0.30,0.10,0.35\n" % other[0])
            f.write("0,0,9,0.1,%d,2,0.05,0,0,0.00,0.40,0.20\n" % other[1])
        res = probe.capture_trace(trace, decided, 64, io.StringIO())["game open"]
        check(res["positions"] == 1 and abs(res["prior"] - 0.9) < 1e-9 and abs(res["median1"] - 0.05) < 1e-9 and abs(res["best15"] - 0.2) < 1e-9 and
              res["above64"] == 0.5 and res["first1"] == 0 and res["first15"] == 0, "the capture against the other moves, after few visits and after all")
    # the searches by the largest prior of the position
    c = probe.sharp_part(os.path.join(tmp, "freeplay-0.tkg"))
    classes = range(len(probe.SHARP_EDGES))
    check(c["searches"] > 0 and sum(c["class%d" % k] for k in classes) == c["searches"] and sum(c["class%d_first" % k] for k in classes) == c["first"] and
          sum(c["class%d_outside" % k] for k in classes) == c["outside"] and all(c["class%d_moves" % k] >= c["class%d" % k] for k in classes),
          "every search is in one class of the largest prior")
    row = {"free": probe.free_numbers(found), "ranks": dict(c), "e_real_result": 0.5, "e_episodes": 2}
    text = io.StringIO()
    probe.sharpness_table({probe.SETTINGS[0][0]: row}, text)
    check(text.getvalue().count("\n") == 3 and "50.0 % of 2" in text.getvalue(), "the table by the largest prior")
    # the policy target under another weight
    noise = {"classes": {"Root value within ±0.9": {"sd": {"1": 0.15, "2": 0.1, "4": 0.09, "8": 0.085, "15": 0.08},
                                                    "mean": {"1": 0.06, "2": 0.04, "4": 0.04, "8": 0.03, "15": 0.03}, "spread_of_reference": 0.055}}}
    table = probe.NoiseTable(noise)
    check(abs(table.weight(1) - 0.055 ** 2 / (0.055 ** 2 + 0.15 ** 2)) < 1e-12 and table.weight(1) < table.weight(3) < table.weight(15) and
          abs(table.noise(15) - 0.08) < 1e-12 and 0.09 < table.noise(3) < 0.1, "the weight of a value by its visits")
    g = next(g for g in records.read_games(os.path.join(tmp, "freeplay-0.tkg")) if g.detail(0) is not None)
    logits, visited, _d = g.detail(0)
    for weight in (1.0, 0.25):
        pi, _mix = records.improved_policy(logits, g.plies[0]["raw"], visited, 50.0, weight)
        check(np.allclose(probe.rule_target(logits, g.plies[0]["raw"], visited, weight, table), pi, atol=1e-6), "one weight for all moves: the target of the records, weight %s" % weight)
    prior = np.where(np.isfinite(logits), np.exp(logits - logits[np.isfinite(logits)].max()), 0.0)
    lost = visited["move"][visited["proven_loss"] != 0].astype(np.int64)
    prior[lost] = 0
    check(np.allclose(probe.rule_target(logits, g.plies[0]["raw"], visited, 0.0, table), prior / prior.sum(), atol=1e-9), "weight 0: the prior")
    by_visits = probe.rule_target(logits, g.plies[0]["raw"], visited, "visits", table)
    check(abs(by_visits.sum() - 1) < 1e-9 and (by_visits[lost] == 0).all(), "a weight by the visits of the move")
    found = probe.free_positions([os.path.join(tmp, "freeplay-*.tkg")], processes=1, noise=noise)
    check(all(abs(r["target_by_rule"]["weight 1"] - r["target_on_capture"]) < 1e-5 and abs(r["target_by_rule"]["the prior"] - r["prior_of_capture"]) < 1e-5
              for r in found if "target_by_rule" in r) and any("target_by_rule" in r for r in found), "the share on the capture under every rule")
    text = io.StringIO()
    shares = probe.capture_table([("x", found)], text)
    decided = [r for r in found if not r["by_rule"]]
    check((not decided and not shares) or (shares["x"]["positions"] == len(decided) and shares["x"]["taken"] == sum(r["took"] for r in decided) and
                                            shares["x"]["full"] == sum("target_by_rule" in r for r in decided)), "the table of the capture: move played and target")
    rng = np.random.default_rng(5)
    pos = {"prior": np.full(16, 0.03), "gumbel": rng.gumbel(size=16), "raw": 0.1, "q1": rng.normal(0, 0.1, 16), "q2": rng.normal(0, 0.1, 16),
           "q4": rng.normal(0, 0.1, 16), "q8": rng.normal(0, 0.1, 16), "q15": rng.normal(0, 0.1, 16), "ref": rng.normal(0, 0.05, 16)}
    visits, q = probe.halve(pos)
    check(sorted(visits) == [1] * 8 + [3] * 4 + [7] * 2 + [15] * 2 and np.array_equal(q[visits == 15], pos["q15"][visits == 15]) and
          np.array_equal(q[visits == 1], pos["q1"][visits == 1]) and np.array_equal(q[visits == 3], pos["q4"][visits == 3]), "the halving on traced values")
    best = np.argsort(-(pos["gumbel"] + (51 / 2) * pos["q1"]))[:8]
    check(set(np.nonzero(visits > 1)[0]) == set(best), "the first round keeps the eight best by noise, logit and value")
    t = probe.binned_target(pos, q, visits, 1.0, table)
    check(len(t) == 17 and abs(t.sum() - 1) < 1e-12 and np.allclose(probe.binned_target(pos, q, visits, 0.0, table), np.append(pos["prior"], 0.52)), "the target over the sampled moves and the rest")
    res = probe.trace_targets([pos], table)
    check(res["weight 1, values after the reference visits"]["distance"] == 0 and res["weight 1"]["distance"] > 0 and
          abs(res["the prior"]["once"] - 0.24) < 1e-9, "each rule against the reference")
    # a royal under capture in the baseline's games
    c = probe.threat_part((os.path.join(tmp, "long-0.tkg"), 40, 0, False))
    c2, kept = probe.threat_part((os.path.join(tmp, "long-0.tkg"), 40, 0, True))
    under = probe.THREAT_CLASSES[0], probe.THREAT_CLASSES[4]
    check(c2 == c and all(len(x[2]) == lib.SAMPLE.itemsize and x[1] in (0, 1, 2) for x in kept) and
          sum(x[0] in under for x in kept) == sum(c[(name, k)] for name in under for k in (0, 1, 2)), "the positions kept for the network: every one with a royal under capture")
    check(c["no move keeps all, under capture"] == c["no move keeps all"] and sum(v for k, v in c.items() if isinstance(k, tuple) and k[1] in (0, 1, 2)) > 0,
          "a royal the side to move cannot keep is found under capture with the move handed over")
    # royals lost by side a of a match, counted again from the scan
    lost = [probe.lost_royals_part(path) for path in sorted(glob.glob(os.path.join(tmp, "long-*.tkg")))]
    taken = 0
    for path in sorted(glob.glob(os.path.join(tmp, "long-*.tkg"))):
        for g in records.read_games(path):
            sc = enc.scan(g.raw, g.moves, True, 0)
            a_first = (g.start_sfen.split()[1] == "b") == (int(g.header["sente_agent"]) == 0)
            taken += int((sc["royals_taken"][(0 if a_first else 1) ^ 1::2] > 0).sum())
    check(sum(x[0] + x[1] for x in lost) == taken and taken > 0, "royals lost by side a: every capture of one by side b, %d" % taken)


def test_report():
    ep = np.zeros(6, E.EPISODE)
    ep["start_kind"] = [A.START_E] * 4 + [A.START_FULL] * 2
    ep["end"] = [records.END_ROYALS, records.END_TRUNCATED, records.END_BARE_ROYALS, records.END_TRUNCATED, records.END_ROYALS, records.END_TRUNCATED]
    ep["plies"] = [100, 1024, 50, 1024, 1000, 6000]
    ep["first_royal"] = [-1, -1, -1, -1, 899, -1]
    ep["progress"] = [1, 0, 1, 1, 1, 1]
    stats = report.episode_stats(ep)
    check(stats["E"]["real_result"] == 0.5 and stats["E"]["cut"] == 0.5 and stats["E"]["bare_royals"] == 0.25 and stats["E"]["no_capture_or_promotion"] == 0.25, "episodes by kind")
    share, n = report.t4_share(ep, np.array([10, 600, 100, 300, -1, -1]))
    check(n == 3 and abs(share - 2 / 3) < 1e-9, "T4 on the starts within 512 plies of the royal's fall")
    shares, games = report.class_shares_of_games(ep[4:])
    check(games == 1 and np.allclose(shares, [0.32, 0.68, 0, 0, 0]), "the classes of a full game's endgame: 100 plies")
    ref = {"t4": {"share": 0.8}, "since": {"median": 5.0},
           "episodes": {"M": {"no_capture_or_promotion": 0.0}, "E": {"no_capture_or_promotion": 0.02}}}

    def free(positions=100, taken=97, searches=10, prior=0.92, target=0.90):
        return {"positions": positions, "taken": taken, "searches_with_detail": searches, "prior_on_capture": prior, "target_on_capture": target}

    def rep(taken=97, value=0.6, const=0.7, t4=0.7, since=6.0, policy=0.3, none=0.02, auc=(0.9, 0.8), **other):
        return {"free_royal": free(taken=taken, **other), "unseen": {"loss_value": value, "value_constant": const},
                "t4": {"share": t4, "episodes": 500}, "since": {"median": since}, "policy_match": {"score": policy, "games": 200},
                "episodes": {"M": {"no_capture_or_promotion": 0.0}, "E": {"no_capture_or_promotion": none}},
                "real": {"all": {"auc_value_64": auc[0], "auc_material_64": auc[1]}}}

    fired = lambda r, h=(): sorted(k for k, (f, _t) in report.tripwires(r, list(h), ref).items() if f)
    check(fired(rep()) == [], "nothing fires on a healthy report")
    check(fired(rep(since=11)) == ["T5"] and fired(rep(none=0.08)) == ["T7"], "T5, T7")
    # the leads of self-play and the guard on leads lost, for iterations played with the bonus for the nearer win
    row = np.dtype([("source", "u1"), ("mix", "<f4", (3,)), ("game", "<u4"), ("ply", "<u4"), ("kind", "u1"), ("end", "u1"), ("sample", [("result", "i1")])])
    def episode(game, values, result, end=records.END_ROYALS, kind=records.KIND_SEARCHED, source=rows.SOURCE_SELFPLAY):
        r = np.zeros(len(values), row)
        r["source"], r["game"], r["ply"], r["kind"], r["end"] = source, game, np.arange(len(values)), kind, end
        r["mix"][:, 0] = np.maximum(values, 0)
        r["mix"][:, 2] = np.maximum(-np.asarray(values), 0)
        r["sample"]["result"] = result           # for the mover of each row
        return r
    class Block:
        rows = [np.concatenate([episode(1, [0.5, 0.95, -0.2, 0.99], [1, 1, -1, 1]),                # the mover leads and wins
                                episode(2, [0.1, -0.92, 0.95], [1, -1, 1]),                        # the mover is behind and loses: the side ahead wins
                                episode(3, [0.93, -0.99], [-1, 1])])[::-1],                         # the side ahead loses; the rows in another order
                np.concatenate([episode(4, [0.91, 0.5], [0, 0], end=records.END_TRUNCATED),         # cut
                                episode(5, [0.5, -0.89], [1, -1]),                                  # no lead
                                episode(6, [0.99, 0.99], [1, -1], kind=records.KIND_WIN1),          # not a searched position
                                episode(7, [-0.95], [0], end=2),                                    # a lead and no winner
                                episode(8, [0.99], [1], source=rows.SOURCE_BASELINE)])]             # not self-play
    le = report.leads_of(Block)
    check(le == {"episodes": 7, "leads": 5, "won": 2, "lost": 1, "no_winner": 1, "cut": 1}, "leads of self-play: %s" % le)
    lead = lambda lost, leads=750: {"episodes": 1500, "leads": leads, "won": 300, "lost": lost, "no_winner": 0, "cut": leads - 300 - lost}
    audit = {"all": {"left_royal_avoidable_count": 30, "plies": 1000000, "left_royal_avoidable": 3e-5}}
    plain = dict(rep(), leads=lead(40), audit=audit)
    check("T9" not in report.tripwires(plain, [], ref) and "loses 40 (5.33 % of the leads" in report.reported(plain, [], ref)["leads"], "T9 judges only iterations played with the bonus; the leads are reported")
    bonus = lambda lost, leads=750: dict(rep(), leads=lead(lost, leads), near={"since": 38}, audit=audit)
    # T9 counts among the leads with a winner (2026-12-18): lead(n) has 300 won, so 300 + n such leads
    t9 = report.tripwires(bonus(3), [], ref)["T9"]
    check(not t9[0] and "3 of 303 (0.99 %)" in t9[1] and "among all leads 3 of 750 (0.40 %), no limit" in t9[1] and fired(bonus(9)) == [] and fired(bonus(10)) == ["T9"],
          "T9 fires above 3.0 %% of the leads with a winner of one iteration: %s" % t9[1])
    few = lambda lost: dict(rep(), leads={"episodes": 1500, "leads": 750, "won": 250, "lost": lost, "no_winner": 0, "cut": 500 - lost}, near={"since": 38}, audit=audit)
    check(fired(few(40)) == [] and fired(few(50)) == ["T9"] and fired(few(49)) == [], "T9 does not judge one iteration with fewer than 300 leads with a winner")
    check(fired(bonus(6), [bonus(6)] * 3) == [] and fired(bonus(7), [bonus(7)] * 3) == ["T9"] and fired(bonus(7), [plain] * 5 + [bonus(7)] * 2) == [] and fired(few(6), [few(6)] * 3) == ["T9"],
          "T9 fires above 2.0 % over four iterations with the bonus together, and not before there are four")
    check(fired(bonus(8, 3000)) == [] and fired(bonus(10, 3000)) == ["T9"], "T9 does not count the leads that are cut")
    check("with the bonus for the nearer win since iteration 38" in report.reported(bonus(3), [], ref)["leads"], "the leads say that the bonus was on")
    # T4 is reported and stops nothing (a tripwire until 2026-12-16)
    check(fired(rep(t4=0.39)) == [] and "T4" not in report.tripwires(rep(t4=0.39), [], ref), "no tripwire on T4")
    check("39.0 % of 500 E episodes" in report.t4_text(rep(t4=0.39), ref) and "; below half of it" in report.t4_text(rep(t4=0.39), ref)
          and "; above half of it" in report.t4_text(rep(t4=0.41), ref) and report.t4_text(rep(t4=0.39), ref).endswith("stops nothing"), "T4 as a reported number")
    check("no E episodes" in report.t4_text(dict(rep(), t4={"share": None, "episodes": 0}), ref), "T4 without episodes")
    # the free royals are reported and stop nothing (T2a and T2b until 2026-12-11)
    low, far = rep(taken=20), rep(target=0.30)
    check(fired(low, [low] * 9) == [] and fired(far, [far] * 9) == [], "no tripwire on the free royals")
    said = royals.reported(low["free_royal"], [low["free_royal"]] * 9, {"left_royal_avoidable_count": 30, "plies": 1000000, "left_royal_avoidable": 3e-5},
                           {"left_royal_avoidable": 1e-5})
    check("20 of 100 positions of this iteration (20.0 %); the last 8 iterations together: 160 of 800 (20.0 %)" in said["free royal, the move"],
          "the free royals of the newest iterations together, as many as have 800 positions")
    check("in 20 full searches" in royals.reported(far["free_royal"], [far["free_royal"]] * 3)["free royal, the target"] and
          "30.0 % on the capture and the prior 92.0 %" in royals.reported(far["free_royal"], [])["free royal, the target"], "the target on the capture, on 20 searches")
    check("30 times in 1000000 plies, 3.0 in 100,000 (baseline: 1.0)" in said["a royal left"], "a royal left when all could be kept")
    check(fired(rep(none=0.04)) == [], "T7 needs five points more than the baseline")
    bad = rep(value=0.8)
    check(fired(bad, [bad] * 3) == [] and fired(bad, [bad] * 4) == ["T3"] and fired(bad, [rep()] + [bad] * 3) == [], "T3: five iterations in a row")
    low = rep(auc=(0.7, 0.8))
    check(fired(low, [low] * 4) == ["T8"] and fired(low, [low] * 3) == [], "T8: five iterations in a row")
    high, drop = rep(policy=0.40), rep(policy=0.28)
    check(fired(drop, [high, high, drop]) == ["T6"] and fired(rep(policy=0.33), [high, high, rep(policy=0.33)]) == [] and fired(drop, [high, drop]) == [], "T6 on pooled scores")
    # after a change of size the policy alone is compared with the iterations of the new network only
    at = lambda r, i: dict(r, iteration=i)
    old = [at(high, i) for i in range(30, 37)]
    new = [at(rep(policy=0.10), i) for i in (37, 38, 39)]
    since = lambda r, h, n: sorted(k for k, (f, _t) in report.tripwires(r, list(h), ref, n).items() if f)
    check(since(at(rep(policy=0.10), 40), old + new, None) == ["T6"] and since(at(rep(policy=0.10), 40), old + new, 37) == []
          and since(new[1], old + new[:1], 37) == [] and "since the network of iteration 37 came in" in report.tripwires(new[1], old + new[:1], ref, 37)["T6"][1],
          "T6 after a change of size: the best before is the best of the new network's own iterations")
    check(since(at(rep(policy=0.10), 44), old + [at(rep(policy=0.25), i) for i in range(37, 43)] + [at(rep(policy=0.10), 43)], 37) == ["T6"], "T6 after a change of size fires on a fall within the new series")
    # the rule for the weight of the target: the least cross-entropy lost, if lower than the weight in use by more than two standard errors
    rng = np.random.default_rng(5)
    base = rng.normal(0.3, 0.2, 400)
    lost = {0.25: base, 0.5: base - 0.05 + rng.normal(0, 0.05, 400), 1.0: base + 0.3}
    w, gain, se = probe.choose_weight(lost, 0.25)
    check(w == 0.5 and abs(gain - 0.05) < 0.01 and se < 0.005, "the weight changes on a clear difference")
    lost = {0.25: base, 0.5: base - 0.005 + rng.normal(0, 0.2, 400), 1.0: base + 0.3}
    w, gain, se = probe.choose_weight(lost, 0.25)
    check(w == 0.25 and gain <= 2 * se, "the weight stays when the difference is within two standard errors")
    check(probe.choose_weight({0.25: base, 0.5: base + 0.1, 1.0: base + 0.3}, 0.25) == (0.25, 0.0, 0.0), "the weight in use is the best")
    # by the number of pieces on the board
    check(pieces.class_of(np.array([0, 29, 30, 59, 60, 149, 150, 399, 400, 804])).tolist() == [0, 0, 1, 1, 2, 3, 4, 5, 6, 6], "the classes of pieces")
    en = np.zeros(6, A.ENTRY)
    en["phase"], en["iteration"], en["chain"] = A.E, [0, 0, 0, 1, 1, 2], [1, 1, 2, 2, 3, 3]
    en["pieces"], en["since_royal"], en["e_depth"] = [10, 40, 40, 20, 500, 20], [5, 5, 40, 40, 600, 600], [0, 0, 0, 1, 1, 2]
    arc = pieces.summary_of_archive(en, 2, window=16, class_shares=[0.25, 0.25, 0.25, 0.25, 0.0], max_depth_e=2)
    drawn, added = arc["drawn_from"], arc["added"]
    check([x["n"] for x in drawn] == [2, 2, 0, 0, 0, 0, 1] and abs(sum(x["share_of_draws"] or 0 for x in drawn) - 1) < 1e-9, "the E entries an iteration draws from, by pieces")
    # classes of the plies since the royal fell: two entries in the first (one chain), two in the second (chains 2 and 2), one in the fourth
    check(abs(drawn[0]["share_of_draws"] - (1 / 6 + 1 / 6)) < 1e-9 and abs(drawn[1]["share_of_draws"] - (1 / 6 + 1 / 6)) < 1e-9 and abs(drawn[6]["share_of_draws"] - 1 / 3) < 1e-9,
          "the share of the draws follows the classes by plies and the chains")
    check(added[0]["n"] == 1 and added[0]["at_the_depth_limit"] == 1.0 and drawn[0]["from_baseline_games"] == 0.5, "the entries an iteration added; depth and source")
    counts = {"rows": np.zeros((pieces.KINDS, 2, 7, 3), np.int64), "episodes": np.zeros((pieces.KINDS, 7, 3), np.int64), "plies": np.zeros((pieces.KINDS, 7, 3), np.int64)}
    counts["rows"][A.START_E, 1, 0] = [10, 0, 30]
    counts["rows"][A.START_FULL, 0, 6] = [60, 0, 0]
    counts["episodes"][A.START_E, 0], counts["plies"][A.START_E, 0] = [1, 1, 2], [100, 200, 2048]
    sm = pieces.summary_of_records(counts)
    check(sm["rows"][0]["share"] == 0.4 and sm["rows"][0]["cut"] == 0.75 and sm["endgame_rows"][0]["share"] == 1.0 and sm["rows"][6]["cut"] == 0.0, "rows by pieces and the share in cut episodes")
    check(sm["e_episodes"][0]["cut"] == 0.5 and sm["e_episodes"][0]["no_winner"] == 0.25 and sm["e_episodes"][0]["mean_plies"] == 587.0, "E episodes by the pieces at their start")
    rows_csv = [{"winner": "0", "sente_agent": "0", "plies": "100", "end": "royals"}, {"winner": "0", "sente_agent": "1", "plies": "50", "end": "royals"},
                {"winner": "-1", "sente_agent": "0", "plies": "10000", "end": "move-limit"}, {"winner": "1", "sente_agent": "1", "plies": "300", "end": "royals"}]
    s = selfplay.score_of(rows_csv)
    check((s["wins"], s["none"], s["losses"]) == (2, 1, 1) and s["score"] == 0.625 and s["mean_plies_of_wins"] == 200, "the score of a match")
    t = selfplay.totals_of("131 games, 12155 plies, 288.6 s: 42 plies/s; 12273 searches, 283356 evaluations (982/s) in 13157 frames (21.5 positions each)\n"
                           "root test: 85846 moves tested, 163 removed (0.19 %)\n")
    check(t["plies"] == 12155 and t["evaluations"] == 283356 and t["root_fired"] == 163, "the totals of a run")


def test_where_and_size(block):
    # where the games of a match are won: the first royal's fall
    game = lambda won_by, falls, plies=1000: {"plies": plies, "start_ply": 24, "end": "royals", "won_by": won_by, "falls": falls,
                                              "lead_at": {k: 1.0 for k in where.AT}, "pieces_at_fall": 300 if falls else None,
                                              "lead_at_fall": 2.0 if falls else None, "royals_at_end": [1, 0]}
    games = [game(0, [(100, 0), (900, 0)])] * 6 + [game(1, [(200, 0), (300, 1)])] * 2 + [game(1, [(400, 1)])] * 3 + [game(0, [(500, 1)])] + [game(-1, [])] * 4
    s = where.summary(games)
    check(s["games"] == 16 and s["games_with_a_fall"] == 12 and abs(s["a_takes_first"] - 8 / 12) < 1e-9, "where: who takes the first royal")
    ta, tb = s["after_a_takes_first"], s["after_b_takes_first"]
    check(ta["games"] == 8 and abs(ta["taker_wins"] - 0.75) < 1e-9 and tb["games"] == 4 and abs(tb["taker_wins"] - 0.75) < 1e-9, "where: how often the taker wins")
    check(abs(s["score_with_falls"] - (8 / 12 * 0.75 + 4 / 12 * 0.25)) < 1e-9 and abs(s["score_if_equal_first_royal"] - 0.5) < 1e-9, "where: the score from the two tables")
    check(s["first_fall_ply"][1] == 174.0 and ta["plies_after"][1] == 900.0, "where: the ply of the fall counts from the start of the game, the plies after it to the end")
    # the rows of several blocks as one
    n = len(block)
    j = size.Joined([(block, np.arange(0, n // 2)), (block, np.arange(n // 2, n))], 5, seed=1)
    got, policy = j.take(np.arange(len(j))[::-1])
    direct = np.concatenate([idx for _b, idx in j.parts])[::-1]
    want, want_policy = block.take(direct)
    check(len(j) == 10 and got.tobytes() == want.tobytes() and all(np.array_equal(x, y) for x, y in zip(policy, want_policy)), "size: rows of two blocks as one")
    check(size.calibration_error([[10, 0.5, 0.25], [0, 0.0, 0.0], [30, -0.5, -0.5]]) == 2.5 / 40, "size: the calibration error")


def test_schedule_and_days(tmp):
    import json
    # the schedule of a series: the mix and a network put in at an iteration
    run = os.path.join(tmp, "run_days")
    os.makedirs(os.path.join(run, "iter2"))
    cfg = dict(loop.DEFAULTS)
    check(loop.mix_name(cfg, run, "iter2", 13) == "B1" and loop.mix_of(cfg) is selfplay.MIX_B1, "without a schedule the mix is that of the configuration")
    days.RUN = run
    json.dump({"steps": 4000}, open(os.path.join(run, "config.json"), "w"))
    check(days.set_schedule(run, "mix", 13, "B1.5") and not days.set_schedule(run, "mix", 13, "B1.5"), "the schedule is written once")
    days.set_schedule(run, "mix", 25, "B1")
    check([loop.mix_name(cfg, run, "iter2", i) for i in (12, 13, 24, 25, 30)] == ["B1", "B1.5", "B1.5", "B1", "B1"], "the mix holds from its iteration on")
    check(abs(sum(selfplay.MIXES["B1.5"].values()) - 1) < 1e-9 and selfplay.MIXES["B1.5"][A.START_E] == 0.45, "the half-way mix")
    days.set_schedule(run, "network", 25, "/somewhere/m.pt")
    check(loop.network_before(run, "iter2", 25) == "/somewhere/m.pt" and loop.network_before(run, "iter2", 26).endswith("iter2/0025/net.pt")
          and loop.network_before(run, "iter2", 24).endswith("iter2/0023/net.pt"), "a network is put in at one iteration only")
    # the bonus for the nearer win holds from its iteration on, with the settings of the test unless the entry says otherwise
    check(loop.near_of(run, "iter2", 40) is None, "near: without an entry self-play has no bonus")
    days.set_schedule(run, "near", 38, {})
    n38 = loop.near_of(run, "iter2", 38)
    check(loop.near_of(run, "iter2", 37) is None and n38 == {"slope": 0.1, "cap": 0.03, "threshold": 0.9, "win": 0.0, "since": 38} and loop.near_of(run, "iter2", 60) == n38,
          "near: the settings of the test, from its iteration on: %s" % n38)
    check(loop.near_options(n38) == ["--near-slope", "0.1", "--near-cap", "0.03", "--near-threshold", "0.9", "--near-win", "0.0"], "near: the options of the search")
    days.set_schedule(run, "near", 45, None)
    days.set_schedule(run, "near", 50, {"cap": 0.02})
    n52 = loop.near_of(run, "iter2", 52)
    check(loop.near_of(run, "iter2", 44)["since"] == 38 and loop.near_of(run, "iter2", 47) is None and n52["since"] == 50 and n52["cap"] == 0.02 and n52["slope"] == 0.1,
          "near: switched off and on again, with another setting")
    import left
    check(left.near_file("/x/iter2/0036/net.pt") == "/x/iter2/0036/net_near.pt", "near: the network with its head is kept next to the network")
    # the value far from the end against the floor of day 1
    unseen = lambda a, b: {"real_auc_value_1024": a, "real_auc_value_more": b}
    history = [{"iteration": i, "unseen": unseen(0.98 + 0.001 * i, 0.80 + 0.01 * i)} for i in range(1, 13)]
    r = report.far_from_the_end({"iteration": 13, "unseen": unseen(0.99, 0.85)}, history)
    check(not r["below"] and r["in_a_row"] == 0 and abs(r["floor"]["more"] - 0.81) < 1e-9, "far from the end: above the floor of day 1")
    h13 = {"iteration": 13, "unseen": unseen(0.99, 0.80), "far_from_the_end": report.far_from_the_end({"iteration": 13, "unseen": unseen(0.99, 0.80)}, history)}
    h14 = {"iteration": 14, "unseen": unseen(0.97, 0.90)}
    h14["far_from_the_end"] = report.far_from_the_end(h14, history + [h13])
    r = report.far_from_the_end({"iteration": 15, "unseen": unseen(0.99, 0.70)}, history + [h13, h14])
    check(h13["far_from_the_end"]["in_a_row"] == 1 and h14["far_from_the_end"]["in_a_row"] == 2 and r["in_a_row"] == 3, "far from the end: three iterations in a row")
    check(report.far_from_the_end({"iteration": 16, "unseen": unseen(0.99, 0.90)}, history + [h13, h14])["in_a_row"] == 0, "far from the end: the count ends")
    # a floor named for the series as it is now (2026-12-20): only the named class is judged, and the count begins anew
    named = {"1024": 0.94}
    old = [dict(h, far_from_the_end=dict(h["far_from_the_end"], below=True)) for h in (h13, h14)]            # under the floor of day 1
    n15 = {"iteration": 15, "unseen": unseen(0.93, 0.10)}
    n15["far_from_the_end"] = report.far_from_the_end(n15, history + old, named, 15)
    n16 = {"iteration": 16, "unseen": unseen(0.939, 0.99)}
    n16["far_from_the_end"] = report.far_from_the_end(n16, history + old + [n15], named, 15)
    check(n15["far_from_the_end"]["in_a_row"] == 1 and n15["far_from_the_end"]["floor_since"] == 15 and n15["far_from_the_end"]["floor"] == {"1024": 0.94, "more": None}
          and n16["far_from_the_end"]["in_a_row"] == 2 and "the floor named from iteration 15: 0.940" in n16["far_from_the_end"]["text"] and "(no floor)" in n16["far_from_the_end"]["text"],
          "far from the end: a named floor counts anew from its iteration: %s" % n16["far_from_the_end"]["text"])
    check(report.far_from_the_end({"iteration": 17, "unseen": unseen(0.94, 0.10)}, history + old + [n15, n16], named, 15)["in_a_row"] == 0
          and report.far_from_the_end({"iteration": 17, "unseen": unseen(0.90, 0.99)}, history + old + [n15, n16], named, 15)["in_a_row"] == 3
          and h13["far_from_the_end"]["floor_since"] is None, "far from the end: at the named floor is not under it; a class without a named floor is not judged")
    # the plan of the periods of two days, from the files on disk
    import checkpoint as cp_module
    def done(i, fired=False, in_a_row=0):
        d = os.path.join(run, "iter2", "%04d" % i)
        os.makedirs(d, exist_ok=True)
        json.dump({"tripwires": {"T5": {"fired": fired, "text": ""}}, "far_from_the_end": {"in_a_row": in_a_row}}, open(os.path.join(d, "report.json"), "w"))
        open(os.path.join(d, "net.pt"), "w").write("x")
    def checkpoint(i, score):
        d = os.path.join(run, "iter2", "%04d" % i, "checkpoint2")
        os.makedirs(d, exist_ok=True)
        json.dump({"previous": {"score": {"score": score, "standard_error": 0.03, "games": 200}}}, open(os.path.join(d, "result.json"), "w"))
    arg = lambda command, name: command[command.index(name) + 1]
    st = dict({"steps": [], "stopped": None}, **days.START)
    name, command = days.next_step(run, st)
    check(name == "training of size M" and "--as-the-series" in command and "--keep-best" in command and arg(command, "--iterations") == "1-36"
          and arg(command, "--name") == "M_0036" and arg(command, "--held-from") == "25", "days: after iteration 36 a network of size M is trained on what the series was trained on")
    os.makedirs(os.path.join(run, "size", "M_0036"))
    open(os.path.join(run, "size", "M_0036", "net.pt"), "w").write("x")
    name, command = days.next_step(run, st)
    check(name.startswith("match of size M") and arg(command, "--b") == "iter2_0036" and arg(command, "--games") == "100"
          and os.path.islink(os.path.join(run, "size", "iter2_0036", "net.pt")), "days: the match of size M against the series' network")
    d = os.path.join(run, "size", "match_M_0036_iter2_0036")
    os.makedirs(d)
    json.dump({"score": {"score": 0.50, "standard_error": 0.04, "games": 100}}, open(os.path.join(d, "result.json"), "w"))
    check(days.next_step(run, st) == ("decision on the size", None), "days: the decision on the size follows the match")
    # at 50 % the series stays at size S: 24 iterations, 200 games, and the rule at the next checkpoint
    st_s = json.loads(json.dumps(st))
    days.decide_size(run, st_s)
    check(st_s["size"] == "S" and st_s["try_m"] is None and days.next_step(run, st_s)[0] == "iteration 37" and loop.network_before(run, "iter2", 37).endswith("iter2/0036/net.pt"),
          "days: at 50 % the series stays at size S")
    done(37, fired=True)
    check(days.after(run, st_s, "iteration 37") == "tripwire T5 fired in iteration 37", "days: a tripwire stops the run")
    for i in range(37, 61):
        done(i, in_a_row=3 if i == 50 else 0)
    name, command = days.next_step(run, st_s)
    check(name == "checkpoint 60" and arg(command, "--previous") == "36" and arg(command, "--games") == "200" and "--stage-a" not in command, "days: the checkpoint after two days at size S")
    checkpoint(60, 0.44)
    check(days.next_step(run, st_s) == ("decision", None) and "below 45" in days.decide(run, dict(st_s)), "days: below 45 % the run stops")
    checkpoint(60, 0.70)
    # a floor named from iteration 45: the three in a row at iteration 50 were counted under the floor of day 1 and are left out
    sched = os.path.join(run, "iter2", "schedule.json")
    before = open(sched).read() if os.path.exists(sched) else None
    days.set_schedule(run, "floor", 45, {"1024": 0.94})
    check(days.floor_since(run, 60) == 45 and days.floor_since(run, 44) is None and loop.floor_of(run, "iter2", 60) == ({"1024": 0.94}, 45) and loop.floor_of(run, "iter2", 44) == (None, None)
          and days.decide(run, dict(st_s)) is None and "61" not in loop.schedule(run, "iter2").get("mix", {}), "days: iterations judged by an earlier floor do not send the mix back")
    json.dump({"tripwires": {}, "far_from_the_end": {"in_a_row": 3, "floor_since": 45}}, open(os.path.join(run, "iter2", "0051", "report.json"), "w"))
    check(days.decide(run, dict(st_s)) is None and loop.schedule(run, "iter2")["mix"].get("61") == "B1", "days: three in a row under the named floor do")
    done(51)
    if before is None:
        os.remove(sched)
    else:
        open(sched, "w").write(before)
    st_70 = dict(st_s)
    check(days.decide(run, st_70) is None and st_70["checkpoint"] == 60 and st_70["try_m"] is None and days.next_step(run, st_70)[0] == "iteration 61"
          and loop.schedule(run, "iter2")["mix"].get("61") == "B1",
          "days: at 70 % the next period is at size S; the mix goes back to B1 after three iterations under the floor")
    checkpoint(60, 0.55)
    st_55 = dict(st_s)
    days.decide(run, st_55)
    name, command = days.next_step(run, st_55)
    check(st_55["try_m"] == 60 and name == "training of size M" and arg(command, "--name") == "M_0060" and arg(command, "--iterations") == "1-60" and arg(command, "--held-from") == "49",
          "days: below 62.6 % at a checkpoint at size S a network of size M is tried again")
    # above 50 % the series changes to size M: the weight on the new network, 16 iterations, the reading, 100 games
    for i in range(37, 61):
        os.remove(os.path.join(run, "iter2", "%04d" % i, "net.pt"))
    json.dump({"score": {"score": 0.56, "standard_error": 0.04, "games": 100}}, open(os.path.join(d, "result.json"), "w"))
    json.dump({"weight": 0.5}, open(os.path.join(run, "iter2", "target_weight.json"), "w"))
    days.decide_size(run, st)
    evidence = json.load(open(cp_module.weight_evidence_path(run, "iter2")))
    check(st["size"] == "M" and st["m_from"] == 37 and loop.network_before(run, "iter2", 37) == os.path.join(run, "size", "M_0036", "net.pt") and "reset" in evidence[-1],
          "days: above 50 % the series goes on with the network of size M, and the evidence on the weight begins again")
    name, command = days.next_step(run, st)
    check(name.startswith("weight of the policy target") and arg(command, "--current") == "0.5" and arg(command, "--net").endswith("size/M_0036/net.pt"), "days: the weight is measured on the new network before its first iteration")
    w_dir = os.path.join(run, "size", "M_0036", "weight")
    os.makedirs(w_dir)
    measured = lambda d025: json.dump({"network": "m.pt", "weight_in_use": 0.5, "in_use_less": {"0.25": [d025, 0.004], "1.0": [-0.05, 0.01]},
                                       "cross_entropy_lost": {"0.25": 0.09 - d025, "0.5": 0.09, "1.0": 0.14}}, open(os.path.join(w_dir, "weight.json"), "w"))
    measured(0.02)
    st_w = json.loads(json.dumps(st))
    check(days.next_step(run, st_w) == ("decision on the weight", None) and days.decide_weight(run, st_w) is None and days.target_weight(run) == 0.25,
          "days: a weight that is clearly worse on the new network is changed")
    json.dump({"weight": 0.5}, open(os.path.join(run, "iter2", "target_weight.json"), "w"))
    json.dump(evidence, open(cp_module.weight_evidence_path(run, "iter2"), "w"))
    measured(0.006)
    days.decide_weight(run, st)
    check(days.target_weight(run) == 0.5 and st["weight_measured"] == 36 and days.next_step(run, st)[0] == "iteration 37", "days: the weight stays unless another is better by more than two standard errors")
    for i in range(37, 41):
        done(i)
    name, command = days.next_step(run, st)
    check(name == "reading after iteration 40" and arg(command, "--against") == "36" and arg(command, "--iteration") == "40", "days: the early reading at the new size")
    d = os.path.join(run, "iter2", "0040", "strength_0036")
    os.makedirs(d)
    json.dump({"search_stage_a": {"score": 0.30}}, open(os.path.join(d, "result.json"), "w"))
    check("below 35" in days.after(run, st, "reading after iteration 40"), "days: a reading below 35 % stops the run")
    json.dump({"search_stage_a": {"score": 0.60}}, open(os.path.join(d, "result.json"), "w"))
    check(days.after(run, st, "reading after iteration 40") is None and days.next_step(run, st)[0] == "iteration 41", "days: the period at size M goes on after the reading")
    for i in range(41, 53):
        done(i)
    name, command = days.next_step(run, st)
    check(name == "checkpoint 52" and arg(command, "--games") == "100" and arg(command, "--previous") == "36" and "--stage-a" not in command, "days: the checkpoint after two days at size M")
    checkpoint(52, 0.55)
    check(days.decide(run, st) is None and st["checkpoint"] == 52 and st.get("try_m") is None and days.next_step(run, st)[0] == "iteration 53", "days: at size M the next period follows without a reading and without another size")
    # the rule for the weight: the checkpoints since the last change together
    three = [{0.5: (0.0066, 0.0129)}, {0.5: (0.0059, 0.0045)}, {0.5: (0.0136, 0.0071)}]
    w3, pooled = probe.pool_weight(three, 0.25)
    check(w3 == 0.5 and 2.0 < pooled[0.5][0] / pooled[0.5][1] < 2.3 and pooled[0.5][2] == 3, "weight: three checkpoints that each fall short pass the rule together")
    check(probe.pool_weight(three[:2], 0.25)[0] == 0.25 and probe.pool_weight([], 0.25) == (0.25, {}), "weight: two of them do not, and no evidence changes nothing")
    check(probe.pool_weight([{0.5: (0.01, 0.004), 1.0: (0.03, 0.004)}], 0.25)[0] == 1.0, "weight: the weight the most standard errors ahead is taken")
    lost = {0.25: np.array([0.3, 0.2, 0.4, 0.1]), 0.5: np.array([0.2, 0.1, 0.3, 0.0])}
    check(abs(probe.weight_differences(lost, 0.25)[0.5][0] - 0.1) < 1e-12 and probe.weight_differences(lost, 0.25)[0.5][1] < 1e-12 and 0.25 not in probe.weight_differences(lost, 0.25),
          "weight: the differences of one measurement, position by position")
    run2 = os.path.join(tmp, "run_weight")
    os.makedirs(os.path.join(run2, "iter2"))
    entry = lambda i, d: {"iteration": i, "network": "n%d" % i, "weight_in_use": 0.25, "in_use_less": {"0.5": [d, 0.0045]}}
    r1 = cp_module.weight_by_the_rule(run2, "iter2", entry(12, 0.006))
    r2 = cp_module.weight_by_the_rule(run2, "iter2", entry(24, 0.006))
    r2b = cp_module.weight_by_the_rule(run2, "iter2", entry(24, 0.006))
    check(r1[0] == 0.25 and r2[0] == 0.25 and r2b[2] == [12, 24], "weight: a checkpoint that is run again counts once")
    r3 = cp_module.weight_by_the_rule(run2, "iter2", entry(36, 0.007))
    r4 = cp_module.weight_by_the_rule(run2, "iter2", {"iteration": 60, "network": "n60", "weight_in_use": 0.5, "in_use_less": {"0.25": [-0.007, 0.0045]}})
    check(r3[0] == 0.5 and r3[2] == [12, 24, 36] and r4[0] == 0.5 and r4[2] == [60], "weight: after a change the evidence begins again")


def test_limit():
    """Games at the move limit: a lead that holds to the end, what a game is at its end, the order of a
    training that follows the series."""
    import limit
    v = np.concatenate([np.zeros(300), np.full(700, 0.95)])
    start, side = limit.lead_of(v)
    check(side == 0 and 200 <= start <= 300, "limit: a lead for a begins where the mean over 200 plies reaches 0.9")
    start_b, side_b = limit.lead_of(-v)
    check(side_b == 1 and start_b == start, "limit: the same for b")
    # the first lead, whether it holds or not: what the guard on leads lost counts from
    check(limit.first_lead(v) == (start, 0) and limit.first_lead(-v) == (start, 1) and limit.first_lead(np.zeros(1000)) == (None, None) and limit.first_lead(v[:150]) == (None, None),
          "limit: the first lead is the lead that holds where it holds")
    turned = np.concatenate([np.full(400, 0.95), np.full(600, -0.95)])
    check(limit.first_lead(turned) == (0, 0) and limit.lead_of(turned)[1] == 1, "limit: a lead that is lost again is a first lead of the side that lost it")
    ll = limit.leads_lost([{"first_lead_side": 0, "won_by": 1, "job": 7}, {"first_lead_side": 0, "won_by": 0}, {"first_lead_side": None, "won_by": 1}, {"first_lead_side": 1, "won_by": -1}, {"won_by": 0}])
    check((ll["games"], ll["leads"], ll["won"], ll["lost"], ll["no_winner"]) == (5, 3, 1, 1, 1) and abs(ll["rate"] - 1 / 3) < 1e-12 and ll["lost_games"][0]["job"] == 7, "limit: leads lost: %s" % ll)
    dip = v.copy()
    dip[600:800] = 0.0
    check(limit.lead_of(dip)[0] > 600, "limit: a lead that falls under 0.5 begins again after that")
    check(limit.lead_of(np.full(1000, 0.6)) == (None, None) and limit.lead_of(np.full(50, 1.0)) == (None, None), "limit: no lead under 0.9, and none in a game shorter than the window")
    lost = np.concatenate([np.full(500, 0.95), np.full(500, -0.95)])
    check(limit.lead_of(lost)[1] == 1 and limit.lead_of(lost)[0] >= 400, "limit: the lead is that of the side ahead at the end")
    g = {"value_a_by_a": 0.95, "value_a_by_b": 0.93, "pieces": 30, "captures_last": 0}
    check(limit.kind_of(g) == "lead" and limit.kind_of(dict(g, value_a_by_b=-0.93)) == "thin" and limit.kind_of(dict(g, value_a_by_b=0.5, pieces=80)) == "still"
          and limit.kind_of(dict(g, value_a_by_b=0.5, pieces=80, captures_last=2)) == "fought", "limit: what a game is at its end")
    check(limit.bin_of(49, limit.PIECES) == 1 and limit.bin_of(0.9, limit.VALUES) == 2 and limit.bin_of(1.0, limit.VALUES) == 2, "limit: the classes of pieces and of the value")
    c = np.zeros(6, limit.CAPTURE)
    c["detail"], c["looked_at"], c["game"] = True, [1, 1, 1, 1, 0, 1], [1, 1, 2, 2, 3, 3]
    c["by_rule"], c["took"] = [0, 0, 0, 0, 0, 1], [1, 1, 0, 0, 0, 1]
    c["prior"], c["rank"], c["first_by_prior"] = [0.8, 0.6, 0.4, 0.2, 0.001, 0.9], [0, 0, 1, 2, 40, 0], [1, 1, 0, 0, 0, 1]
    c["q_capture"], c["q_other"], c["target"] = [0.95, 0.99, 0.5, 0.2, np.nan, 1.0], [0.95, 0.97, 0.9, 0.6, 0.3, 0.0], [0.8, 0.7, 0.2, 0.1, 0.001, 0.9]
    x = limit.captures_summary(c)
    check(x["positions"] == 6 and x["by_rule"] == 1 and x["by_rule_took"] == 1 and x["searched"] == 5 and x["games"] == 3 and abs(x["took"] - 0.4) < 1e-9
          and abs(x["looked_at"] - 0.8) < 1e-9 and abs(x["among_the_16_by_prior"] - 0.8) < 1e-9 and abs(x["prior_under_1_percent"] - 0.2) < 1e-9
          and abs(x["capture_is_best"] - 0.5) < 1e-9 and x["took_when_best"] == 1.0 and x["took_when_not_best"] == 0.0 and abs(x["all_values_high"] - 0.5) < 1e-9
          and x["took_when_all_high"] == 1.0 and abs(x["target_less_prior"] - (-0.04)) < 1e-6, "limit: the positions in which a royal can be taken: looked at, played, the value against the other moves, the target")
    r = np.zeros(4, limit.ROOT)
    r["best"], r["second"], r["median"], r["worst"], r["high"] = [0.99, 0.98, 0.5, 0.2], [0.99, 0.97, 0.4, 0.1], [0.985, 0.96, 0.3, 0.0], [0.9, 0.5, -0.2, -0.5], [1.0, 0.75, 0.0, 0.0]
    r["moves"], r["played_best"], r["played_first_by_prior"] = 16, [1, 0, 1, 1], [0, 0, 1, 0]
    y = limit.roots_summary(r)
    check(y["positions"] == 4 and abs(y["within_001_of_the_best"] - 0.25) < 1e-9 and abs(y["all_at_09_or_more"] - 0.25) < 1e-9 and abs(y["played_best"] - 0.75) < 1e-9
          and abs(y["best_less_median"][1] - 0.11) < 1e-6 and limit.roots_summary(r[:0]) == {"positions": 0}, "limit: how far apart the values of the root moves are")
    seg = size.segments_of(1000, 40, 1, 20, 16)
    check(seg[0] == (0, 1000, None) and seg[1] == (1000, 40, (1, 1)) and seg[16] == (1600, 40, (1, 16)) and seg[17] == (1640, 40, (2, 17)) and seg[-1] == (1760, 40, (5, 20))
          and seg[-1][0] + seg[-1][1] == 1000 + 20 * 40, "size: the training in the order of the series: stage A, then every iteration on its window")


def test_checkpoint_report(tmp):
    """The record of a daily checkpoint as a page: the match that the run's decision reads, a match in which
    every game ends alike (no standard error), and the parts that a checkpoint cut short does not have yet."""
    import json
    import checkpoint
    run = os.path.join(tmp, "run_checkpoint")
    out = os.path.join(run, "iter2", "0024", "checkpoint2")
    os.makedirs(out)
    score = lambda w, n, l: selfplay.score_of([{"winner": str(x), "sente_agent": "0", "plies": "900", "end": "royals" if x >= 0 else "move-limit"} for x in [0] * w + [-1] * n + [1] * l])
    won = score(110, 20, 70)
    result = {"series": "iter2", "iteration": 24, "previous": {"score": won, "games": 200, "iteration": 12}, "baseline": {"score": score(50, 0, 0), "games": 50}}
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    text = open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read()
    check(abs(won["score"] - 0.6) < 1e-9 and "| the network of iteration 12 | 200 | 110 | 20 | 70 | 60.0 %" in text, "checkpoint: the match against the network of the previous checkpoint is in the page")
    check("standard errors above an even score" in text and "| the baseline | 50 | 50 | 0 | 0 | 100.0 % ± 0.0 |" in text, "checkpoint: the distance from an even score, and a match without a standard error")
    check("## Finishing" not in text and "## The weight" not in text and "## Where" not in text, "checkpoint: parts that were not measured are left out")
    result["previous"]["score"] = score(0, 4, 0)
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    text = open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read()
    check("50.0 % ± 0.0" in text and "standard errors" not in text, "checkpoint: a match of games without a winner does not divide by zero")
    # the guard on the fixed set of the finishing test, and the games that do not end (2026-12-16)
    def fixed(search, se):
        arm = {"positions": 400, "ahead_wins": 0.9, "no_winner": 0.0, "ahead_loses": 0.01, "cut": 0.09, "ahead_wins_within": {"128": 0.2, "512": 0.5, "1024": search}, "plies_of_wins": [90.0, 400.0, 900.0]}
        d = {"difference": search - 0.775, "standard_error": se, "search": search, "baseline": 0.775}
        return {"positions": 400, "positions_of_iteration": 12, "arms": {"search_baseline": {"all": arm}}, "search_less_baseline_against_the_baseline": {"512": d, "1024": d, "2048": d},
                "condition_2": search - 0.775 >= -2 * se}
    capture = lambda n: {"positions": n, "games": 80, "by_rule": 5, "by_rule_took": 5, "searched": n - 5, "took": 0.8, "prior": [0.4, 0.64, 0.9], "first_by_prior": 0.82, "among_the_16_by_prior": 1.0,
                         "looked_at": 0.957, "took_when_looked_at": 0.83, "q_capture_less_other": [-0.01, 0.0, 0.01], "all_values_high": 0.7, "took_when_all_high": 0.95, "target_less_prior": -0.01}
    result["finishing_fixed"] = fixed(0.70, 0.024)
    result["limit"] = {"games": 200, "at_the_limit": 57, "at_the_limit_with_a_lead": 35, "ends": {"move-limit": 57, "royals": 143}, "kinds": {"lead": 37, "thin": 12, "fought": 6, "still": 2},
                       "score_if_leads_count": 0.588, "leads": {"games": 200, "with_a_lead": 144, "won": 106, "lost": 0, "no_winner": 38, "at_the_limit": 35, "plies_to_the_win": [934.0, 2470.0, 4582.0],
                                                                "won_within": {"500": 16, "1000": 27, "2000": 49, "4000": 73}, "plies_at_the_limit": [6037.0, 7851.0, 8822.0]},
                       "captures": {"network": {"decided": capture(101), "not_decided": {"positions": 3}}, "previous": {"decided": capture(60), "not_decided": capture(40)}}}
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    text = open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read()
    check("### The fixed set" in text and "| 24 | 90.0 % | 50.0 % | 70.0 % | 1.0 % | 9.0 % | 400 (90 to 900) | 77.5 % | -7.5 ± 2.4 points | **does not hold** |" in text,
          "checkpoint: the finishing test on the fixed set is in the page")
    check("| **57 of 200** (28.5 %) | 35 | 144 | 106 | 0 | 38 | 2,470 (934 to 4,582) | 27; 49; 73 | 7,851 (6,037 to 8,822) | 58.8 % |" in text and "fewer than 50 pieces, no such lead: 12" in text,
          "checkpoint: the games at the move limit and the plies from the lead to the win are in the page")
    check("| iteration 24, decided | 101 (80) | 96 | 0.64 (0.40 to 0.90) | 82 % | 95.7 % | 80 % | +0.00 | 95 % |" in text and "| iteration 12, not decided | 40 (80) |" in text
          and "| iteration 24, not decided | 3 | 0 |" in text, "checkpoint: the royals that can be taken are in the page")
    check("does not hold on the fixed positions" in checkpoint.stop_reason(result) and "70.0 %" in checkpoint.stop_reason(result)
          and "does not hold on the fixed positions" in days.after(run, {"checkpoint": 12}, "checkpoint 24"), "checkpoint: the run stops if condition (2') fails on the fixed set")
    result["finishing_fixed"] = fixed(0.73, 0.024)
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    check(checkpoint.stop_reason(result) is None and checkpoint.stop_reason({}) is None and days.after(run, {"checkpoint": 12}, "checkpoint 24") is None
          and "| holds |" in open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read(), "checkpoint: within two standard errors the condition holds and nothing stops")
    # the bonus for the nearer win: the heads, the leads lost in the match and their guard, finishing with it
    head = {"rows": 200062, "iterations": [21, 36], "episodes_held_out": 4820, "concordance": 0.858, "concordance_pieces": 0.762, "halves_agree": 0.97,
            "decided": {"concordance": 0.806, "concordance_pieces": 0.614, "halves_agree": 0.964}}
    lost = lambda n: {"games": 200, "leads": 150, "won": 120, "lost": n, "no_winner": 30 - n, "rate": n / 150, "lost_games": []}
    result["limit"]["leads_lost"] = lost(5)
    check(checkpoint.stop_reason(result) is None, "checkpoint: leads lost stop nothing in a match played without the bonus")
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    text = open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read()
    check("## The bonus for the nearer win, and the leads lost" in text and "The matches of this checkpoint are played without the bonus." in text and "**loses 5** (3.3 %)" in text
          and "stops the run above" not in text, "checkpoint: the leads lost are in the page of a match without the bonus")
    result["near"] = {"slope": 0.1, "cap": 0.03, "threshold": 0.9, "win": 0.0, "since": 38, "heads": {"network": head, "previous": head}}
    check("leads lost in the match" in checkpoint.stop_reason(result) and "5 of 150" in checkpoint.stop_reason(result), "checkpoint: with the bonus, more than 3 % of the first leads lost stop the run")
    result["limit"]["leads_lost"] = lost(4)
    check(checkpoint.stop_reason(result) is None, "checkpoint: 4 of 150 do not")
    result["finishing_near"] = {"finish_iter2_0024": {"positions": 400, "wins": 0.99, "within_1024": 0.885, "within_512": 0.695, "cut": 0.01, "lost": 0, "no_winner": 0, "plies_of_wins": [66.0, 266.0, 609.0],
                                                      "search_within_1024": 0.662, "baseline_within_1024": 0.655, "less_search": [0.222, 0.025], "less_baseline": [0.23, 0.024]}}
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    text = open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read()
    check("played with the bonus on both sides, each network with its own head" in text and "| iteration 24, in the match | 200062, 21 to 36 | 4820 | 85.8 % | 76.2 % | 80.6 % | 61.4 % | 0.97 | 0.96 |" in text
          and "| iteration 12, in the match |" in text and "stops the run above 3 %" in text, "checkpoint: the heads of the match and the guard are in the page")
    check("| of iteration 24 | 99.0 % | 69.5 % | 88.5 % | 66.2 % | 65.5 % | +22.2 ± 2.5 points | +23.0 ± 2.4 points | 0 | 1.0 % | 266 (66 to 609) |" in text, "checkpoint: finishing with the bonus is in the page")
    s3 = {"arms": {"left": {"all": {"positions": 400, "wins": 0.99, "within": {"512": 0.7, "1024": 0.88}, "cut": 0.0075, "loses": 0.0025, "no_winner": 0.0, "plies_of_wins": [1.0, 2.0, 3.0]}},
                   "search": {"all": {"within": {"1024": 0.66}}}, "baseline": {"all": {"within": {"1024": 0.65}}}},
          "differences": {"left less search": {"all": {"1024": {"difference": 0.22, "standard_error": 0.02}}}, "left less baseline": {"all": {"1024": {"difference": 0.23, "standard_error": 0.03}}}}}
    fn = checkpoint.finishing_near(s3)
    check(fn["lost"] == 1 and fn["no_winner"] == 0 and fn["less_search"] == [0.22, 0.02] and fn["less_baseline"] == [0.23, 0.03] and fn["baseline_within_1024"] == 0.65, "checkpoint: what is kept of the finishing test with the bonus")
    check("The games without a winner" not in text, "checkpoint: a result without that count has no line for it")
    import limit
    result["limit"]["no_winner"] = limit.no_winner([dict(won_by=-1, end="move-limit", value_a_end=0.95, pieces_of=[60, 12], lead_from=100), dict(won_by=-1, end="move-limit", value_a_end=-0.93, pieces_of=[20, 70]),
                                                    dict(won_by=-1, end="move-limit", value_a_end=0.5, pieces_of=[50, 50]), dict(won_by=-1, end="repetition", value_a_end=None, pieces_of=[5, 5]),
                                                    dict(won_by=0, end="royals", value_a_end=0.99, pieces_of=[5, 0]), dict(won_by=1, end="royals", value_a_end=-0.99, pieces_of=[0, 5])])
    nw = result["limit"]["no_winner"]
    check((nw["games"], nw["no_winner"], nw["led_at_the_end"], nw["by_a"], nw["holds"]) == (6, 4, 2, 1, 1) and nw["ends"] == {"move-limit": [3, 2], "repetition": [1, 0]} and nw["behind_pieces"][1] == 16.0,
          "limit: the games without a winner that are led at the end: %s" % nw)
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    json.dump({"iteration": 24, "near": {"slope": 0.1, "cap": 0.03, "threshold": 0.9, "win": 0.0, "since": 24}, "leads": {"episodes": 1700, "leads": 800, "won": 480, "lost": 4, "no_winner": 0, "cut": 316},
               "episodes": {"E": {"episodes": 700, "real_result": 0.6}}, "tripwires": {"T9": {"fired": False}}, "seconds": 9000, "t4": {"share": 0.5}, "unseen": {"loss_value": 0.5, "value_constant": 0.9},
               "policy_match": {"score": 0.6}, "audit": {"all": {"left_royal_avoidable": 3e-5}}}, open(os.path.join(run, "iter2", "0024", "report.json"), "w"))
    text = open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read()
    os.remove(os.path.join(run, "iter2", "0024", "report.json"))
    check("| 24 | yes | 1700 | 800 | 480 | 4 | 0.50 % | 0.83 % | 316 (40 %) |" in text, "checkpoint: the leads of self-play are in the page, among all leads and among those with a winner")
    check("in a match played with the bonus for the nearer win on both sides. Led at the end" in text and "Of 6 games 4 have no winner; **2 of them are led at the end** (at the move limit: 2 of 3; by repetition: 0 of 1)" in text
          and "for the network of the checkpoint 1, for the other 1" in text and "more than 3.0 % of the leads that have a winner" in text, "checkpoint: the games without a winner that are led at the end are in the page")
    # a royal that can be taken, in self-play: taken and not taken
    tk = np.zeros(8, limit.TAKEN)
    tk["iteration"], tk["game"], tk["ply"] = 53, [1, 1, 2, 3, 4, 5, 5, 6], [10, 20, 5, 7, 9, 3, 4, 8]
    tk["value"], tk["took"] = [0.98, 0.98, 0.98, 0.98, 0.975, 0.5, 0.95, 0.98], [1, 0, 1, 0, 0, 1, 1, 0]
    tk["result"], tk["cut"], tk["plies_to_end"], tk["plies_left"], tk["pieces"] = [1, 1, 1, 0, 1, -1, -1, 0], [0, 0, 0, 1, 0, 0, 0, 1], [30, 20, 50, 400, 90, 60, 59, 300], [500, 490, 300, 400, 100, 600, 599, 300], 100
    first = limit.taken_first(tk)
    check(len(first) == 7 and sorted(first["ply"][first["game"] == 1].tolist()) == [10] and sorted(first["ply"][first["game"] == 5].tolist()) == [3, 4],
          "limit: of every episode the first position in each class of value")
    ts = limit.taken_summary(tk)
    c = ts["classes"]["0.97 to 0.99"]
    check(ts["positions"] == 8 and abs(ts["took"] - 0.5) < 1e-9 and c["all"]["taken"]["positions"] == 2 and c["all"]["not_taken"]["positions"] == 4 and c["first"]["taken"]["positions"] == 2
          and c["first"]["not_taken"]["positions"] == 3 and abs(c["first"]["taken"]["won"] - 1.0) < 1e-9 and abs(c["first"]["not_taken"]["won"] - 1 / 3) < 1e-9
          and abs(c["first"]["not_taken"]["cut"] - 2 / 3) < 1e-9 and abs(c["first"]["won_taken_less_not"][0] - 2 / 3) < 1e-9 and c["first"]["taken"]["plies_to_the_win"][1] == 40.0,
          "limit: taken against not taken, by the value of the position: %s" % c["first"])
    numbers = limit.taken_numbers(tk)
    check(numbers["room"]["positions"] == 7 and numbers["free"]["positions"] == 0 and len(limit.taken_lines(numbers["all"], "first")) == 2 + 2 * len(limit.TAKEN_NAMES)
          and "| 0.97 to 0.99 | taken | 2 | 0.980 | 100.0 % | 0.0 % | 0.0 % | 40 (35 to 45) | 100 | 400 | +66.7 ± 27.2 points |" in limit.taken_lines(numbers["all"], "first"), "limit: the table of it")
    result["taken"] = dict(numbers, iterations=[53, 68])
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    text = open(checkpoint.write_report(run, "iter2", 24, folder=tmp)).read()
    check("## A royal that can be taken, in self-play" in text and "of iterations 53 to 68" in text and "8 in all, **taken in 50.0 %**" in text
          and "With 256 plies or more left to the horizon of the episode, so that it has room to end (7, taken in 57.1 %):" in text, "checkpoint: the royals that can be taken in self-play are in the page")
    del result["near"], result["finishing_near"], result["limit"]["leads_lost"], result["limit"]["no_winner"], result["taken"]
    json.dump(result, open(os.path.join(out, "result.json"), "w"))
    # what days.py reads of it
    c = days.checkpoint_result(os.path.join(tmp, "run_checkpoint"), 24)
    check(c["previous"]["score"]["score"] == 0.5 and "standard_error" in c["previous"]["score"], "checkpoint: the run of the days reads the score and its standard error from the record")


def main():
    enc = lib.Encoder()
    records.check_sizes(enc)
    test_scores()
    test_report()
    test_limit()
    with tempfile.TemporaryDirectory() as tmp:
        base_block, base_files = test_baseline_rows(tmp, enc)
        self_block = test_selfplay_rows(tmp, enc)
        test_losses(enc, base_block, self_block)
        test_digest_and_archive(tmp, enc, base_files)
        test_probe(tmp, enc)
        test_where_and_size(self_block)
        test_schedule_and_days(tmp)
        test_checkpoint_report(tmp)
    print("%d checks, %d failures" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
