#!/usr/bin/env python3
"""The plies to the end (az/python/left.py): the classes, the loss that takes a cut episode as a lower
bound, the numbers the tables are made of, and the summary of the finishing test with its differences
position by position. On the CPU, without a run.

    .venv/bin/python az/python/tests/test_left.py
"""
import csv
import json
import os
import sys
import tempfile

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import left  # noqa: E402

failures = checks = 0


def check(cond, what):
    global failures, checks
    checks += 1
    if not cond:
        failures += 1
        print("FAILED:", what)


def test_classes():
    check(left.K == 26 and left.EDGES[0] == 1 and left.EDGES[left.K - 1] == 8192, "26 classes from 1 ply to 8,192 and more")
    check(list(left.class_of([0, 1, 2, 3, 5, 6, 7, 8, 8191, 8192, 10000, 10 ** 6])) == [0, 0, 1, 2, 3, 4, 4, 5, 24, 25, 25, 25], "the class of a number of plies")
    check(np.all(np.diff(left.CENTERS) > 0) and left.CENTERS[0] == 0 and abs(left.CENTERS[-1] - 0.5 * (13 + np.log2(9999))) < 1e-9, "the centres rise, in log2, up to the move limit")
    for k in range(left.K):
        check(np.log2(left.EDGES[k]) <= left.CENTERS[k] <= np.log2(min(left.EDGES[k + 1], 10000)), "the centre of class %d is inside it" % k)


def test_loss():
    cls = np.array([3, 3, 7, 7])
    exact = np.array([True, False, True, False])
    loss_of = left.left_loss(cls, exact, torch.device("cpu"))
    logits = torch.zeros(4, left.K)
    idx = torch.arange(4)
    k = left.K
    want = -(np.log(1 / k) + np.log((k - 3) / k) + np.log(1 / k) + np.log((k - 7) / k)) / 4
    check(abs(float(loss_of(logits, idx)) - want) < 1e-5, "even logits: an ended row costs its class, a cut one the classes from its own up")
    # all weight on a class above the bound: a cut row costs nothing, an ended row everything
    # the loss takes the logits of the rows of the index. All weight on a class above the bound: a cut row costs nothing, an ended row everything
    logits = torch.full((2, k), -50.0)
    logits[:, 20] = 50.0
    check(float(loss_of(logits, torch.tensor([1, 3]))) < 1e-5, "a cut row is satisfied by any class above its bound")
    check(float(loss_of(logits, torch.tensor([0, 2]))) > 50, "an ended row is not")
    logits = torch.full((1, k), -50.0)
    logits[:, 2] = 50.0
    check(float(loss_of(logits, torch.tensor([1]))) > 50, "a cut row is not satisfied by a class under its bound")
    # the shares of the classes when cut rows count as "later"
    rng = np.random.default_rng(1)
    true = rng.choice(left.K, 40000, p=np.arange(1, left.K + 1) / np.arange(1, left.K + 1).sum())
    bound = rng.integers(0, left.K, 40000)
    cut = true > bound                           # cut at a bound that does not depend on the truth
    p = left.class_frequencies(np.where(cut, bound + 1, true), ~cut)
    real = np.bincount(true, minlength=left.K) / len(true)
    check(abs(p.sum() - 1) < 1e-9 and np.abs(p - real).max() < 0.02, "the shares of the classes from cut rows: within %.3f of the truth" % np.abs(p - real).max())
    naive = np.bincount(true[~cut], minlength=left.K) / (~cut).sum()
    check(np.abs(naive - real).max() > 3 * np.abs(p - real).max(), "and far nearer than the shares of the ended rows alone")


def test_fit():
    # features that tell the class: the head finds it, also when the long rows are all cut
    rng = np.random.default_rng(2)
    n = 6000
    level = rng.integers(0, 4, n)                       # four kinds of position
    plies = np.array([4, 30, 250, 2000])[level] * np.exp2(rng.normal(0, 0.3, n))
    h = np.eye(4, dtype=np.float32)[level] + rng.normal(0, 0.05, (n, 4)).astype(np.float32)
    exact = plies < 1024                                 # an episode is cut at 1,024 plies
    seen = np.where(exact, plies, 1024)
    cls = left.class_of(seen)
    w, b = left.fit(h, left.left_loss(cls, exact, torch.device("cpu")), left.K, epochs=30, batch=512, lr=5e-2, device=torch.device("cpu"),
                    bias=np.log(left.class_frequencies(cls, exact)))
    m, p = left.apply_left({"w": w, "b": b}, h)
    check(p.shape == (n, left.K) and np.allclose(p.sum(1), 1, atol=1e-5), "probabilities over the classes")
    means = [float(m[level == k].mean()) for k in range(4)]
    check(means[0] < means[1] < means[2] < means[3], "the head orders the four kinds: %s" % ["%.1f" % x for x in means])
    check(abs(means[0] - 2) < 0.7 and abs(means[1] - np.log2(30)) < 0.7 and abs(means[2] - np.log2(250)) < 0.7, "and is near their plies in log2")
    check(means[3] > 10, "rows that are always cut at 1,024 are placed above it (%.1f in log2)" % means[3])
    right, pairs = left.concordance(m, seen, exact)
    check(right > 0.85 and pairs > 1000, "pairs with a known order are ordered right (%.2f)" % right)


def test_numbers():
    check(list(left.ranks([10, 30, 20, 30])) == [1, 3.5, 2, 3.5], "ranks, ties with their mean")
    check(abs(left.spearman([1, 2, 3, 4], [1, 4, 9, 16]) - 1) < 1e-12 and abs(left.spearman([1, 2, 3, 4], [4, 3, 2, 1]) + 1) < 1e-12, "the rank correlation")
    check(left.spearman([1, 2], [1, 2]) is None and left.spearman([1, 1, 1], [1, 2, 3]) is None, "not defined")
    position = np.array([0, 0, 0, 5, 5])
    c = left.centred(np.array([1.0, 2.0, 3.0, 10.0, 20.0]), position)
    check(np.allclose(c, [-1, 0, 1, -5, 5]), "less the mean of its position")
    # two heads that share a signal and have each its own noise
    rng = np.random.default_rng(3)
    position = np.repeat(np.arange(4000), 8)
    signal = rng.normal(0, 0.3, len(position))
    level = np.repeat(rng.normal(0, 5, 4000), 8)            # differs between positions: must not count
    a = left.agreement(level + signal + rng.normal(0, 0.2, len(position)), level + signal + rng.normal(0, 0.2, len(position)), position)
    k = np.sqrt(7 / 8)                                       # centring within 8 moves
    check(abs(a["sd_signal"] - 0.3 * k) < 0.01 and abs(a["sd_noise"] - 0.2 * k) < 0.01 and abs(a["correlation"] - 0.09 / 0.13) < 0.02,
          "signal %.3f, noise %.3f, correlation %.2f" % (a["sd_signal"], a["sd_noise"], a["correlation"]))


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, ["job", "winner", "end", "plies", "sente_agent"])
        w.writeheader()
        for job, (winner, end, plies) in enumerate(rows):
            w.writerow({"job": job, "winner": winner, "end": end, "plies": plies, "sente_agent": 0})


def test_finish():
    with tempfile.TemporaryDirectory() as run:
        os.makedirs(os.path.join(run, "probe", "endings", "one"))
        os.makedirs(os.path.join(run, "probe", "endings", "two"))
        won = lambda leader, plies: (leader, "royals", plies)
        for name, leaders in (("one", [0, 1, 0, 1]), ("two", [1, 0, 0, 1])):
            src = os.path.join(run, "probe", "endings", name)
            json.dump({"positions": [{"leader": s} for s in leaders]}, open(os.path.join(src, "positions.json"), "w"))
            # the baseline: wins in 100, in 1,500, is cut, loses
            write_csv(os.path.join(src, "baseline_baseline.csv"), [won(leaders[0], 100), won(leaders[1], 1500), (-1, "truncated", 2048), (1 - leaders[3], "royals", 300)])
            # the search of the checkpoint: wins in 200, in 600, in 2,000, no winner
            write_csv(os.path.join(src, "search_baseline.csv"), [won(leaders[0], 200), won(leaders[1], 600), won(leaders[2], 2000), (-1, "repetition", 50)])
            # with the bonus: wins in 50, 300, 900, 1,024
            write_csv(os.path.join(left.out_dir(run), "fin_%s_left.csv" % name), [won(leaders[0], 50), won(leaders[1], 300), won(leaders[2], 900), won(leaders[3], 1024)])
        write_csv(os.path.join(left.out_dir(run), "fin_one_royal64.csv"), [(0, "royals", 50)] * 4)          # not played on the second set: left out
        s = left.finish_summary(run, ["one", "two"])
        check(s["positions"] == 8 and set(s["arms"]) == {"baseline", "search", "left"}, "the arms that are played on every set: %s" % sorted(s["arms"]))
        b, se, le = s["arms"]["baseline"]["all"], s["arms"]["search"]["all"], s["arms"]["left"]["all"]
        check(b["wins"] == 0.5 and b["loses"] == 0.25 and b["cut"] == 0.25 and b["within"] == {"128": 0.25, "512": 0.25, "1024": 0.25, "2048": 0.5}, "the baseline: %s" % b)
        check(se["wins"] == 0.75 and se["no_winner"] == 0.25 and se["within"]["1024"] == 0.5 and se["within"]["512"] == 0.25, "the search: %s" % se)
        check(le["wins"] == 1.0 and le["within"] == {"128": 0.25, "512": 0.5, "1024": 1.0, "2048": 1.0} and le["plies_of_wins"][1] == 600, "with the bonus: %s" % le)
        check(set(s["arms"]["left"]) == {"all", "one", "two"} and s["arms"]["left"]["one"]["positions"] == 4, "each set by itself too")
        d = s["differences"]["left less baseline"]["all"]["1024"]
        x = np.array([0, 1, 1, 1] * 2, float)
        check(abs(d["difference"] - 0.75) < 1e-12 and abs(d["standard_error"] - x.std(ddof=1) / np.sqrt(8)) < 1e-12, "the difference position by position and its standard error: %s" % d)
        check(abs(s["differences"]["left less search"]["all"]["1024"]["difference"] - 0.5) < 1e-12 and abs(s["differences"]["search less baseline"]["all"]["1024"]["difference"] - 0.25) < 1e-12,
              "against the search without, and the search against the baseline")
        r = s["plies_where_both_win"]["left over baseline"]
        check(r["positions"] == 4 and abs(r["mean_log2_ratio"] - 0.5 * (np.log2(0.5) + np.log2(0.2))) < 1e-9 and r["shorter"] == 1.0, "the plies where both win: %s" % r)
        r = s["plies_where_both_win"]["left over search"]
        check(r["positions"] == 6 and abs(r["median_ratio"] - 0.45) < 1e-9, "against the search: %s" % r)
        # the network as the defender: its own files, the search without the bonus and with it
        for name, leaders in (("one", [0, 1, 0, 1]), ("two", [1, 0, 0, 1])):
            # without the bonus: wins in 400, wins in 1,500, is cut, loses; with it: wins in 100, in 500, in 2,000, loses
            write_csv(os.path.join(left.out_dir(run), "fin_%s_none_net.csv" % name), [won(leaders[0], 400), won(leaders[1], 1500), (-1, "truncated", 2048), (1 - leaders[3], "royals", 300)])
            write_csv(os.path.join(left.out_dir(run), "fin_%s_left_net.csv" % name), [won(leaders[0], 100), won(leaders[1], 500), won(leaders[2], 2000), (1 - leaders[3], "royals", 80)])
        n = left.finish_summary(run, ["one", "two"], "net")
        check(n["defender"] == "net" and set(n["arms"]) == {"none", "left"}, "against the network: only the arms played against it: %s" % sorted(n["arms"]))
        check(n["arms"]["none"]["all"]["within"]["1024"] == 0.25 and n["arms"]["left"]["all"]["within"]["1024"] == 0.5 and n["arms"]["left"]["all"]["loses"] == 0.25, "its shares")
        d = n["differences"]["left less none"]["all"]["1024"]
        check(list(n["differences"]) == ["left less none"] and abs(d["difference"] - 0.25) < 1e-12, "the difference against the search without the bonus: %s" % d)
        q = n["not_won"]["left less none"]
        check(q["lost_or_no_winner"]["all"] == {"with": 2, "without": 2, "difference": 0.0, "standard_error": 0.0}, "the positions lost: %s" % q["lost_or_no_winner"]["all"])
        x = np.array([0, 0, -1, 0] * 2, float)
        check(q["not_won"]["all"]["with"] == 2 and q["not_won"]["all"]["without"] == 4 and abs(q["not_won"]["all"]["difference"] + 0.25) < 1e-12
              and abs(q["not_won"]["all"]["standard_error"] - x.std(ddof=1) / np.sqrt(8)) < 1e-12, "the positions not won: %s" % q["not_won"]["all"])
        r = n["plies_where_both_win"]["left over none"]
        check(r["positions"] == 4 and abs(r["median_ratio"] - 2 ** (0.5 * (np.log2(0.25) + np.log2(1 / 3)))) < 1e-9, "the plies where both win against the network: %s" % r)
        check("not_won" in s and s["not_won"] == {} and "left over none" not in s["plies_where_both_win"], "against the baseline nothing is added where the search was not played again")


def test_options():
    class a:
        arm, slope, cap, threshold = "left", 0.1, 0.03, 0.9
    check(left.near_options(a) == ["--near-slope", "0.1", "--near-cap", "0.03", "--near-threshold", "0.9", "--near-win", "0.0"], "the options of the search with the bonus")
    a.arm, a.slope = "royal64", None
    check(left.near_options(a) == ["--near-slope", "0.6", "--near-cap", "0.03", "--near-threshold", "0.9", "--near-win", "1.0"],
          "the slope of the arm, and a win by the rules as near as a royal head can say")
    a.arm = "none"
    check(left.near_options(a) == [], "none: the same search without")


def main():
    test_classes()
    test_loss()
    test_fit()
    test_numbers()
    test_finish()
    test_options()
    print("%d checks, %d failures" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
