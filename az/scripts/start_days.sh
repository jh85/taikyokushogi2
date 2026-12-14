#!/bin/bash
# Starts days 2 and 3 of a series (az/python/days.py), detached from the terminal, or takes them up again.
#   az/scripts/start_days.sh RUN [--again]
# The run goes on when the terminal or the session that started it ends. What it does:
#   .venv/bin/python az/python/days.py status --run RUN
RUN=${1:?usage: start_days.sh RUN [--again]}
cd "$(dirname "$0")/../.." || exit 1
mkdir -p "$RUN/days"
nohup setsid .venv/bin/python az/python/days.py run --run "$RUN" "${@:2}" >> "$RUN/days/run.out" 2>&1 < /dev/null &
sleep 2
.venv/bin/python az/python/days.py status --run "$RUN" | head -4
