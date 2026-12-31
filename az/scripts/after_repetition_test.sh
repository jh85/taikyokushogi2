#!/bin/bash
# What follows the test of repetition in the tree by itself (az/REPORT_restart.md, 28.3): waits for the
# test's matches, reads and judges them by the limits named before, puts the tested program in place of
# the run's if an arm goes in, writes the arm into the schedule, and starts the run again.
#   az/scripts/after_repetition_test.sh RUN PID_OF_THE_TEST
RUN=${1:?usage: after_repetition_test.sh RUN PID}
PID=${2:?usage: after_repetition_test.sh RUN PID}
cd "$(dirname "$0")/../.." || exit 1
OUT="$RUN/probe/repetition/0132"
while kill -0 "$PID" 2>/dev/null; do sleep 30; done
date
for n in a b none; do [ -f "$OUT/$n.done" ] || { echo "the set $n is not done: nothing is changed, the run stays stopped"; exit 1; }; done
.venv/bin/python az/python/repetition_test.py read --run "$RUN" --iteration 132 || exit 1
.venv/bin/python az/python/repetition_test.py judge --run "$RUN" --iteration 132 | tee "$OUT/judge.out"
ARM=$(sed -n 's/^ARM=//p' "$OUT/judge.out")
[ -n "$ARM" ] || { echo "no judgement: nothing is changed, the run stays stopped"; exit 1; }
if [ "$ARM" != 0 ]; then
    # the tested program in place of the run's, by rename; the old one is kept
    cp az/build_rep/tk-az az/build/tk-az.new || exit 1
    [ -f az/build/tk-az.before_repetition ] || cp -p az/build/tk-az az/build/tk-az.before_repetition
    mv az/build/tk-az.new az/build/tk-az || exit 1
    .venv/bin/python az/python/repetition_test.py judge --run "$RUN" --iteration 132 --apply --since 133 > /dev/null || exit 1
fi
cat "$RUN/iter2/schedule.json"
az/scripts/start_days.sh "$RUN" --again
