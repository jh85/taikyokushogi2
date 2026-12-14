#!/usr/bin/env python3
"""Days 2 and 3 of a series, run without a session (docs/az_training_v0.3.md, 6.4).

    az/scripts/start_days.sh RUN                      # start, detached from the terminal; or take up again
    .venv/bin/python az/python/days.py status --run RUN   # where the run is, what it last said, what is running
    .venv/bin/python az/python/days.py stop --run RUN     # stop after the step that is running

`run` does one step after another until the plan is done or a stop holds. A step is a command of
its own (an iteration, a checkpoint, a training, a match) with its own log file in RUN/days/steps;
what the run decided is in RUN/days/state.json and RUN/days/log.txt. Every step is found from the
files on disk, so a run that was interrupted (a reboot, a kill) is taken up again by starting it
again: an iteration that has its report and its network is not repeated, an iteration that was cut
short starts again from its self-play. A lock keeps two runs from working on one series.

The plan (decisions of 2026-12-14):

  day 2     iterations 13 to 24 at size S under the mix B1.5, then the checkpoint against the network
            of iteration 12.
  decision  stop if a tripwire fired or the checkpoint's match is below 45 %. The mix goes back to B1
            if the value far from the end was under the floor of day 1 three iterations in a row. If
            the match is below 62.6 %, a network of size M is trained from fresh weights on the window
            for as many steps as the series' network has had, and the series changes to it if it
            scores more than 50 % in 100 games against the network of iteration 24.
  day 3     at S: iterations 25 to 36 and the checkpoint against iteration 24. At M: iterations 25 to
            32, with a reading of 100 games against the network of iteration 24 after iteration 28
            (stop below 35 %), and the checkpoint with 100 games. Both with the match against the
            network of stage A. Then stop.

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
DAY2 = (13, 24)
PREVIOUS = 12                    # the checkpoint before day 2
DAY3_S = (25, 36)
DAY3_M = (25, 32)
READING_AFTER = 28               # at size M: the early reading "S"
MIX_DAY2 = "B1.5"
GO_ON_FROM = 0.45                # the checkpoint's match must reach this for day 3 to start without an answer
M_BELOW = 0.626                  # below this the size M is tried (its lead over S at equal rows)
M_NAME = "M_day3"
STAGE_A_STEPS = 101270           # the steps of the network of stage A (RUN/stage_a/main)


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
    if s.get(what, {}).get(str(iteration)) == value:
        return False
    s.setdefault(what, {})[str(iteration)] = value
    with open(path + ".tmp", "w") as f:
        json.dump(s, f, indent=1)
    os.replace(path + ".tmp", path)
    return True


def series_steps(last_iteration):
    cfg = json.load(open(os.path.join(RUN, "config.json")))
    return STAGE_A_STEPS + last_iteration * int(cfg["steps"])


# ---------------------------------------------------------------- the plan: the next step from what is on disk

def next_step(run, st):
    """(name, command or None, what to do with its result) of the next step; None when there is none."""
    loop, size, checkpoint = (os.path.join(HERE, n) for n in ("loop.py", "size.py", "checkpoint.py"))
    iterate = lambda i: ("iteration %d" % i, [PY, loop, "iterate", "--run", run, "--series", SERIES, "--first", str(i), "--last", str(i)])
    for i in range(DAY2[0], DAY2[1] + 1):
        if not iteration_done(run, i):
            return iterate(i)
    if checkpoint_result(run, DAY2[1]) is None:
        return ("checkpoint %d" % DAY2[1], [PY, checkpoint, "run", "--run", run, "--series", SERIES, "--iteration", str(DAY2[1]),
                                            "--previous", str(PREVIOUS), "--games", "200", "--publish"])
    if "day3" not in st:
        return ("decision", None)
    if st["day3"] == "M?":
        m_net = os.path.join(run, "size", M_NAME, "net.pt")
        if not os.path.exists(m_net):
            return ("training of size M", [PY, size, "train", "--run", run, "--series", SERIES, "--name", M_NAME, "--size", "M",
                                           "--iterations", "%d-%d" % (DAY2[1] - 15, DAY2[1]), "--steps", str(series_steps(DAY2[1])),
                                           "--every", "16000", "--keep-best"])
        if not os.path.exists(os.path.join(run, "size", "match_%s_%s_%04d" % (M_NAME, SERIES, DAY2[1]), "result.json")):
            link = os.path.join(run, "size", "%s_%04d" % (SERIES, DAY2[1]))
            os.makedirs(link, exist_ok=True)
            if not os.path.exists(os.path.join(link, "net.pt")):
                os.symlink(os.path.join(iteration_dir(run, DAY2[1]), "net.pt"), os.path.join(link, "net.pt"))
            return ("match of size M against the network of iteration %d" % DAY2[1],
                    [PY, size, "match", "--run", run, "--a", M_NAME, "--b", "%s_%04d" % (SERIES, DAY2[1]), "--games", "100"])
        return ("decision on the size", None)
    first, last = DAY3_M if st["day3"] == "M" else DAY3_S
    for i in range(first, last + 1):
        if st["day3"] == "M" and i == READING_AFTER + 1 and not os.path.exists(
                os.path.join(iteration_dir(run, READING_AFTER), "strength_%04d" % DAY2[1], "result.json")):
            return ("reading after iteration %d" % READING_AFTER,
                    [PY, loop, "strength", "--run", run, "--series", SERIES, "--iteration", str(READING_AFTER), "--against", str(DAY2[1]),
                     "--games", "100", "--stop-below", "0.35"])
        if not iteration_done(run, i):
            return iterate(i)
    if checkpoint_result(run, last) is None:
        return ("checkpoint %d" % last, [PY, checkpoint, "run", "--run", run, "--series", SERIES, "--iteration", str(last), "--previous", str(DAY2[1]),
                                         "--games", "100" if st["day3"] == "M" else "200", "--stage-a", "--publish"])
    return None


def after(run, st, name):
    """What a finished step means for the run. Returns a reason to stop, or None."""
    if name.startswith("iteration "):
        i = int(name.split()[1])
        fired = [k for k, v in report_of(run, i)["tripwires"].items() if v["fired"]]
        if fired:
            return "tripwire %s fired in iteration %d" % (", ".join(fired), i)
    if name.startswith("reading "):
        r = json.load(open(os.path.join(iteration_dir(run, READING_AFTER), "strength_%04d" % DAY2[1], "result.json")))["search_stage_a"]
        if r["score"] < 0.35:
            return "the reading after iteration %d is %.1f %%, below 35 %%" % (READING_AFTER, 100 * r["score"])
    return None


def decide(run, st):
    """After the checkpoint of day 2: stop, the mix of day 3, and whether size M is tried."""
    c = checkpoint_result(run, DAY2[1])
    score = c["previous"]["score"]
    reports = [report_of(run, i) for i in range(DAY2[0], DAY2[1] + 1)]
    if score["score"] < GO_ON_FROM:
        return "the checkpoint's match is %.1f %%, below 45 %%" % (100 * score["score"])
    back = max(r.get("far_from_the_end", {}).get("in_a_row", 0) for r in reports) >= 3
    if back:
        set_schedule(run, "mix", DAY3_S[0], "B1")
    say(run, "decision: the checkpoint's match is %.1f %% ± %.1f, day 3 goes on; the mix of day 3 is %s (the value far from the end was under the floor of day 1 "
             "in at most %d iterations in a row)" % (100 * score["score"], 100 * score["standard_error"], "B1" if back else MIX_DAY2,
                                                     max(r.get("far_from_the_end", {}).get("in_a_row", 0) for r in reports)))
    st["day3"] = "M?" if score["score"] < M_BELOW else "S"
    say(run, "decision: %.1f %% is %s 62.6 %%: %s" % (100 * score["score"], "below" if st["day3"] == "M?" else "not below",
                                                      "a network of size M is trained and has to win its match" if st["day3"] == "M?" else "day 3 at size S"))
    return None


def decide_size(run, st):
    r = json.load(open(os.path.join(run, "size", "match_%s_%s_%04d" % (M_NAME, SERIES, DAY2[1]), "result.json")))["score"]
    wins = r["score"] > 0.5
    st["m_match"] = r
    st["day3"] = "M" if wins else "S"
    if wins:
        set_schedule(run, "network", DAY3_M[0], os.path.join(run, "size", M_NAME, "net.pt"))
    say(run, "decision on the size: the network of size M scores %.1f %% ± %.1f in %d games against the network of iteration %d: %s" % (
        100 * r["score"], 100 * r["standard_error"], r["games"], DAY2[1],
        "the series goes on at size M from iteration %d" % DAY3_M[0] if wins else "the series stays at size S"))
    return None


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
    if set_schedule(run, "mix", DAY2[0], MIX_DAY2):
        say(run, "the mix of %s is %s from iteration %d" % (SERIES, MIX_DAY2, DAY2[0]))
    say(run, "run started (process %d)" % os.getpid())
    while True:
        if os.path.exists(os.path.join(folder(run), "stop")):
            os.remove(os.path.join(folder(run), "stop"))
            st["stopped"] = "stopped by days.py stop"
        step = None if st.get("stopped") else next_step(run, st)
        if st.get("stopped") or step is None:
            st["finished"] = step is None and not st.get("stopped")
            write_state(run, st)
            say(run, "the run ends: %s" % (st["stopped"] or "the plan is done"))
            return 0 if st["finished"] else 3
        name, command = step
        reason = None
        if command is None:
            reason = decide(run, st) if name == "decision" else decide_size(run, st)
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
    if not working and not st.get("finished") and not st.get("stopped"):
        nxt = next_step(run, st)
        print("next step: %s" % (nxt[0] if nxt else "none"))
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
