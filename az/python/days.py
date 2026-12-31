#!/usr/bin/env python3
"""The series as one run without a session: periods of two days, each with its checkpoint
(docs/az_training_v0.3.md, 6.4).

    az/scripts/start_days.sh RUN                      # start, detached from the terminal; or take up again
    .venv/bin/python az/python/days.py status --run RUN   # where the run is, what it last said, what is running
    .venv/bin/python az/python/days.py stop --run RUN     # stop after the step that is running

`run` does one step after another until a stop holds. A step is a command of its own (an iteration,
a checkpoint, a training, a match) with its own log file in RUN/days/steps; what the run decided is
in RUN/days/state.json and RUN/days/log.txt. Every step is found from the files on disk, so a run
that was interrupted (a reboot, a kill) is taken up again by starting it again: an iteration that
has its report and its network is not repeated, an iteration that was cut short starts again from
its self-play. A lock keeps two runs from working on one series.

The plan (decisions of 2026-12-16; days 2 and 3 ran under those of 2026-12-14, iterations 13 to 36):

  a period  two days of the machine, then the checkpoint against the network of the checkpoint
            before: 24 iterations and 200 games at size S, 16 iterations and 100 games at size M.
  go on     into the next period if no tripwire fired, the checkpoint's match is 45 % or more and
            condition (2') holds on the fixed set of the finishing test; otherwise stop. The mix
            goes back to B1 if the value far from the end was under the floor of day 1 three
            iterations in a row. T4 is a reported number since 2026-12-16 and stops nothing.
  size      at every checkpoint at size S: if the match is below 62.6 %, a network of size M is
            trained from fresh weights on what the series' network was trained on, in its order,
            and the series changes to it if it scores more than 50 % in 100 games against the
            series' network. After iteration 36 this was decided by hand (57.5 %).
  at M      before the first iteration the weight of the policy target is measured on the new
            network (it stays unless another is better by more than two standard errors); after
            the fourth iteration a reading of 100 games against the network it replaced (stop
            below 35 %).

Uses GPU 0 only: it sets CUDA_DEVICE_ORDER and CUDA_VISIBLE_DEVICES for every step itself.
"""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
PY = sys.executable

SERIES = "iter2"
START = {"checkpoint": 36, "size": "S", "try_m": 36}      # where this plan takes the series up: after day 3, the M to be tried
PERIOD = {"S": 24, "M": 16}      # iterations in two days of the machine
GAMES = {"S": 200, "M": 100}     # of the checkpoint's match against the network of the checkpoint before
READING = 4                      # at a new size: the early reading "S" after this many iterations
GO_ON_FROM = 0.45                # the checkpoint's match must reach this for the next period to start without an answer
M_BELOW = 0.626                  # below this the size M is tried (its lead over S at equal rows)


def env():
    e = dict(os.environ)
    e.update(CUDA_DEVICE_ORDER="PCI_BUS_ID", CUDA_VISIBLE_DEVICES="0", PYTHONUNBUFFERED="1")
    return e


def folder(run):
    d = os.path.join(run, "days")
    os.makedirs(os.path.join(d, "steps"), exist_ok=True)
    return d


def read_state(run):
    path = os.path.join(folder(run), "state.json")
    return json.load(open(path)) if os.path.exists(path) else {"steps": [], "stopped": None, "finished": False}


def write_state(run, st):
    path = os.path.join(folder(run), "state.json")
    with open(path + ".tmp", "w") as f:
        json.dump(st, f, indent=1)
    os.replace(path + ".tmp", path)


def say(run, text):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + text
    print(line, flush=True)
    with open(os.path.join(folder(run), "log.txt"), "a") as f:
        f.write(line + "\n")


def iteration_dir(run, i):
    return os.path.join(run, SERIES, "%04d" % i)


def iteration_done(run, i):
    return all(os.path.exists(os.path.join(iteration_dir(run, i), n)) for n in ("report.json", "net.pt"))


def report_of(run, i):
    return json.load(open(os.path.join(iteration_dir(run, i), "report.json")))


def checkpoint_result(run, i):
    path = os.path.join(iteration_dir(run, i), "checkpoint2", "result.json")
    return json.load(open(path)) if os.path.exists(path) else None


def set_schedule(run, what, iteration, value):
    path = os.path.join(run, SERIES, "schedule.json")
    s = json.load(open(path)) if os.path.exists(path) else {}
    if str(iteration) in s.get(what, {}) and s[what][str(iteration)] == value:
        return False
    s.setdefault(what, {})[str(iteration)] = value
    with open(path + ".tmp", "w") as f:
        json.dump(s, f, indent=1)
    os.replace(path + ".tmp", path)
    return True


def floor_since(run, i):
    """The iteration since which the floor holds that the rule for going back to B1 judges iteration i by
    (the schedule's "floor"; loop.floor_of), or None: the floor of day 1."""
    path = os.path.join(run, SERIES, "schedule.json")
    s = json.load(open(path)) if os.path.exists(path) else {}
    since = [int(k) for k in s.get("floor", {}) if int(k) <= i]
    return max(since) if since else None


def m_name(cp):
    return "M_%04d" % cp


def m_match(run, cp):
    return os.path.join(run, "size", "match_%s_%s_%04d" % (m_name(cp), SERIES, cp), "result.json")


def reading_result(run, i, against):
    return os.path.join(iteration_dir(run, i), "strength_%04d" % against, "result.json")


def target_weight(run):
    path = os.path.join(run, SERIES, "target_weight.json")
    return float(json.load(open(path))["weight"]) if os.path.exists(path) else float(json.load(open(os.path.join(run, "config.json"))).get("target_scale", 0.25))


# ---------------------------------------------------------------- the plan: the next step from what is on disk

def next_step(run, st):
    """(name, command or None for a decision of the run itself) of the next step. There is always one: the run
    ends by a stop."""
    loop, size, checkpoint, probe = (os.path.join(HERE, n) for n in ("loop.py", "size.py", "checkpoint.py", "probe.py"))
    cp, at = st["checkpoint"], st["size"]
    if st.get("try_m") == cp:
        # a network of size M: trained on what the series' network was trained on, then 100 games against it
        if not os.path.exists(os.path.join(run, "size", m_name(cp), "net.pt")):
            return ("training of size M", [PY, size, "train", "--run", run, "--series", SERIES, "--name", m_name(cp), "--size", "M", "--iterations", "1-%d" % cp,
                                           "--as-the-series", "--held-from", str(max(1, cp - 11)), "--every", "16000", "--keep-best"])
        if not os.path.exists(m_match(run, cp)):
            link = os.path.join(run, "size", "%s_%04d" % (SERIES, cp))
            os.makedirs(link, exist_ok=True)
            if not os.path.exists(os.path.join(link, "net.pt")):
                os.symlink(os.path.join(iteration_dir(run, cp), "net.pt"), os.path.join(link, "net.pt"))
            return ("match of size M against the network of iteration %d" % cp,
                    [PY, size, "match", "--run", run, "--a", m_name(cp), "--b", "%s_%04d" % (SERIES, cp), "--games", "100"])
        return ("decision on the size", None)
    first, last = cp + 1, cp + PERIOD[at]
    new_size = at == "M" and st.get("m_from") == first
    if new_size and st.get("weight_measured") != cp:
        out = os.path.join(run, "size", m_name(cp), "weight")
        if not os.path.exists(os.path.join(out, "weight.json")):
            return ("weight of the policy target on the network of size M",
                    [PY, probe, "weight", "--run", run, "--net", os.path.join(run, "size", m_name(cp), "net.pt"),
                     "--records", os.path.join(iteration_dir(run, cp), "games", "g-*.tkg"), "--out", out, "--current", str(target_weight(run))])
        return ("decision on the weight", None)
    for i in range(first, last + 1):
        if new_size and i == first + READING and not os.path.exists(reading_result(run, i - 1, cp)):
            return ("reading after iteration %d" % (i - 1),
                    [PY, loop, "strength", "--run", run, "--series", SERIES, "--iteration", str(i - 1), "--against", str(cp), "--games", "100", "--stop-below", "0.35"])
        if not iteration_done(run, i):
            return ("iteration %d" % i, [PY, loop, "iterate", "--run", run, "--series", SERIES, "--first", str(i), "--last", str(i)])
    if checkpoint_result(run, last) is None:
        return ("checkpoint %d" % last, [PY, checkpoint, "run", "--run", run, "--series", SERIES, "--iteration", str(last), "--previous", str(cp),
                                         "--games", str(GAMES[at]), "--publish"])
    return ("decision", None)


def after(run, st, name):
    """What a finished step means for the run. Returns a reason to stop, or None."""
    if name.startswith("iteration "):
        i = int(name.split()[1])
        fired = [k for k, v in report_of(run, i)["tripwires"].items() if v["fired"]]
        if fired:
            return "tripwire %s fired in iteration %d" % (", ".join(fired), i)
        to_b2(run, i)
    if name.startswith("checkpoint "):
        import checkpoint
        # the leads lost count over this checkpoint and the one before it (st["checkpoint"]: the decision that moves it comes after)
        reason = checkpoint.stop_reason(checkpoint_result(run, int(name.split()[1])) or {}, checkpoint_result(run, st["checkpoint"]))
        if reason:
            return reason
    if name.startswith("reading "):
        i = int(name.split()[-1])
        r = json.load(open(reading_result(run, i, st["checkpoint"])))["search_stage_a"]
        if r["score"] < 0.35:
            return "the reading after iteration %d is %.1f %%, below 35 %%" % (i, 100 * r["score"])
    return None


# The mix goes to B2 (O 20, M 40, E 30, full 10) from the first iteration after B2_IN_A_ROW iterations in a row with
# fewer than B2_BELOW of the O episodes ended by repetition (decided on 2026-12-31; az/REPORT_restart.md, 27.4 and 28).
B2_BELOW, B2_IN_A_ROW = 0.03, 4


def to_b2(run, i):
    """After iteration i: writes B2 into the schedule from iteration i + 1 if the rule says so. Returns whether it did."""
    import loop
    if loop.mix_name(loop.config(run), run, SERIES, i + 1) != "B1.5":
        return False
    shares = []
    for k in range(i - B2_IN_A_ROW + 1, i + 1):
        r = report_of(run, k) if k >= 1 else None
        o = (r or {}).get("episodes", {}).get("O")
        if not o or not o.get("episodes"):
            return False
        shares.append(o.get("repetition", 0.0))
    if max(shares) >= B2_BELOW or not set_schedule(run, "mix", i + 1, "B2"):
        return False
    say(run, "decision: the mix is B2 from iteration %d (O episodes ended by repetition in iterations %d to %d: %s; under %.0f %% in %d in a row)" % (
        i + 1, i - B2_IN_A_ROW + 1, i, ", ".join("%.1f %%" % (100 * s) for s in shares), 100 * B2_BELOW, B2_IN_A_ROW))
    return True


def decide(run, st):
    """After the checkpoint of a period: stop, the mix of the next one, and whether size M is tried."""
    cp, at = st["checkpoint"], st["size"]
    first, last = cp + 1, cp + PERIOD[at]
    score = checkpoint_result(run, last)["previous"]["score"]
    if score["score"] < GO_ON_FROM:
        return "the match of the checkpoint after iteration %d is %.1f %%, below 45 %%" % (last, 100 * score["score"])
    # the rule counts under the floor that holds at the checkpoint: iterations judged by an earlier floor are left out
    since = floor_since(run, last)
    far = [report_of(run, i).get("far_from_the_end", {}) for i in range(first, last + 1)]
    in_a_row = max([f.get("in_a_row", 0) for f in far if f.get("floor_since") == since] or [0])
    if in_a_row >= 3 and set_schedule(run, "mix", last + 1, "B1"):
        say(run, "decision: the mix goes back to B1 from iteration %d (the value far from the end was under %s in %d iterations in a row)" % (
            last + 1, "the floor of day 1" if since is None else "the floor named from iteration %d" % since, in_a_row))
    say(run, "decision: the match of the checkpoint after iteration %d is %.1f %% ± %.1f: the run goes on" % (last, 100 * score["score"], 100 * score["standard_error"]))
    st["checkpoint"] = last
    if at == "S" and score["score"] < M_BELOW:
        st["try_m"] = last
        say(run, "decision: %.1f %% is below 62.6 %%: a network of size M is trained and has to win its match" % (100 * score["score"]))
    return None


def decide_size(run, st):
    cp = st["checkpoint"]
    r = json.load(open(m_match(run, cp)))["score"]
    wins = r["score"] > 0.5
    st.setdefault("m_matches", {})[str(cp)] = r
    st["try_m"] = None
    if wins:
        net = os.path.join(run, "size", m_name(cp), "net.pt")
        set_schedule(run, "network", cp + 1, net)
        st["size"], st["m_from"] = "M", cp + 1
        import checkpoint
        path = checkpoint.weight_evidence_path(run, SERIES)
        evidence = json.load(open(path)) if os.path.exists(path) else []
        evidence.append({"reset": "the series changes to size M after iteration %d" % cp})
        with open(path, "w") as f:
            json.dump(evidence, f, indent=1)
    say(run, "decision on the size: the network of size M scores %.1f %% ± %.1f in %d games against the network of iteration %d: %s" % (
        100 * r["score"], 100 * r["standard_error"], r["games"], cp,
        "the series goes on at size M from iteration %d" % (cp + 1) if wins else "the series stays at size S"))
    return None


def decide_weight(run, st):
    """The weight of the policy target, measured once on the new network of size M: it stays unless another
    weight is better by more than two standard errors."""
    import checkpoint
    cp = st["checkpoint"]
    w = json.load(open(os.path.join(run, "size", m_name(cp), "weight", "weight.json")))
    weight, pooled, _over = checkpoint.weight_by_the_rule(run, SERIES, {
        "iteration": cp, "network": w["network"], "weight_in_use": w["weight_in_use"], "in_use_less": w["in_use_less"]})
    if weight != w["weight_in_use"]:
        with open(os.path.join(run, SERIES, "target_weight.json"), "w") as f:
            json.dump({"weight": weight, "measured_on": w["network"], "from_iteration": cp + 1}, f, indent=1)
    st["weight_measured"] = cp
    st.setdefault("weight_on_m", {})[str(cp)] = {"weight": weight, "in_use": w["weight_in_use"], "in_use_less": w["in_use_less"], "cross_entropy_lost": w["cross_entropy_lost"]}
    say(run, "decision on the weight: on the network of size M the target loses %s; less than the weight in use (%s): %s; the weight from iteration %d on is %s" % (
        ", ".join("%s: %.4f" % (k, v) for k, v in sorted(w["cross_entropy_lost"].items(), key=lambda kv: float(kv[0]))), w["weight_in_use"],
        "; ".join("%s loses %.4f ± %.4f" % (k, v[0], v[1]) for k, v in sorted(pooled.items())), cp + 1, weight))
    return None


DECISIONS = {"decision": decide, "decision on the size": decide_size, "decision on the weight": decide_weight}


def run_main(a):
    run = RUN
    lock = open(os.path.join(folder(run), "lock"), "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("a run of the days of %s is already working (RUN/days/lock is held)" % run)
        return 1
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    st = read_state(run)
    if st.get("stopped") and not a.again:
        print("the run stopped: %s. To go on all the same: days.py run --again" % st["stopped"])
        return 1
    st["stopped"] = None
    st["finished"] = False
    if "checkpoint" not in st:      # the first start under this plan
        st.update(START)
    say(run, "run started (process %d): the last checkpoint is after iteration %d, the series is at size %s%s" % (
        os.getpid(), st["checkpoint"], st["size"], ", a network of size M is tried" if st.get("try_m") == st["checkpoint"] else ""))
    while True:
        if os.path.exists(os.path.join(folder(run), "stop")):
            os.remove(os.path.join(folder(run), "stop"))
            st["stopped"] = "stopped by days.py stop"
        if st.get("stopped"):
            write_state(run, st)
            say(run, "the run ends: %s" % st["stopped"])
            return 3
        name, command = next_step(run, st)
        reason = None
        if command is None:
            reason = DECISIONS[name](run, st)
            st["steps"].append({"step": name, "at": time.strftime("%Y-%m-%d %H:%M:%S")})
        else:
            log_path = os.path.join(folder(run), "steps", "%03d_%s.out" % (len(st["steps"]) + 1, name.replace(" ", "_")))
            say(run, "step: %s (log: %s)" % (name, log_path))
            st["current"] = {"step": name, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "log": log_path}
            write_state(run, st)
            t0 = time.time()
            with open(log_path, "a") as log:
                code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, env=env(), cwd=ROOT).returncode
            st["steps"].append({"step": name, "started": st["current"]["started"], "minutes": round((time.time() - t0) / 60, 1), "code": code, "log": log_path})
            st["current"] = None
            if code not in (0, 3):          # 3: the step itself reports a stop (a tripwire, a reading below its limit)
                reason = "the step '%s' failed with code %d (see %s)" % (name, code, log_path)
            else:
                reason = after(run, st, name)
                if reason is None and code == 3:
                    reason = "the step '%s' reported a stop (see %s)" % (name, log_path)
            say(run, "done: %s, %.0f minutes%s" % (name, (time.time() - t0) / 60, "" if reason is None else "; " + reason))
        st["stopped"] = reason
        write_state(run, st)


def status_main(a):
    run = RUN
    st = read_state(run)
    lock = open(os.path.join(folder(run), "lock"), "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(lock, fcntl.LOCK_UN)
        working = False
    except BlockingIOError:
        working = True
    print("the run is %s" % ("working" if working else "not working"))
    if st.get("finished"):
        print("the plan is done")
    if st.get("stopped"):
        print("stopped: %s" % st["stopped"])
    if st.get("current") and working:
        print("current step: %s, since %s (log: %s)" % (st["current"]["step"], st["current"]["started"], st["current"]["log"]))
    elif st.get("current"):
        print("the step '%s' (since %s) was interrupted; starting the run again takes it up" % (st["current"]["step"], st["current"]["started"]))
    if "checkpoint" in st:
        print("the last checkpoint is after iteration %d; the series is at size %s" % (st["checkpoint"], st["size"]))
    if not working and not st.get("stopped") and "checkpoint" in st:
        print("next step: %s" % next_step(run, st)[0])
    print("steps done: %d%s" % (len(st["steps"]), "".join("\n  %s %s%s" % (s.get("started", s.get("at", "")), s["step"], " (%s min)" % s["minutes"] if "minutes" in s else "")
                                                         for s in st["steps"][-6:])))
    for title, path, n in (("days/log.txt", os.path.join(folder(run), "log.txt"), 8), ("log.txt of the run", os.path.join(run, "log.txt"), 4)):
        if os.path.exists(path):
            print("\nlast lines of %s:" % title)
            print("".join("  " + line[:200].rstrip("\n") + "\n" for line in open(path).readlines()[-n:]), end="")
    if st.get("current") and working and os.path.exists(st["current"]["log"]):
        print("\nlast lines of the current step:")
        print("".join("  " + line[:200].rstrip("\n") + "\n" for line in open(st["current"]["log"]).readlines()[-4:]), end="")
    return 0


def stop_main(a):
    open(os.path.join(folder(RUN), "stop"), "w").write("\n")
    print("the run stops after the step that is running (to stop that step too, kill its process; the run then reports it as failed)")
    return 0


def main():
    global RUN
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("run", "status", "stop"):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        if name == "run":
            p.add_argument("--again", action="store_true", help="go on although the run had stopped (after the cause is dealt with)")
    a = ap.parse_args()
    RUN = os.path.abspath(a.run)
    return {"run": run_main, "status": status_main, "stop": stop_main}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
