#!/bin/bash
# Stage A while the baseline games are being played (docs/az_training_v0.2.md, section 2): the rows of
# every complete part of the games, and the short runs of the learning curve as soon as their games
# exist. The first part, c00, is held out. Ends when the rows of all parts exist.
#
#   az/scripts/stage_a_curve.sh RUN [PARTS=20]
#
# Uses GPU 0 only. Run from the repository root.
set -e
RUN=$1
PARTS=${2:-20}
PY=.venv/bin/python
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0

wait_for() {            # the part with this number is complete
    local csv
    csv=$(printf "%s/baseline/games/c%02d.csv" "$RUN" "$1")
    while [ ! -f "$csv" ]; do sleep 60; done
}
rows() { $PY az/python/pretrain.py rows --run "$RUN" --processes "$1"; }
curve() {               # name, games, further options
    local name=$1 games=$2
    shift 2
    [ -f "$RUN/stage_a/curve_$name/result.json" ] || $PY az/python/pretrain.py curve --run "$RUN" --name "$name" --games "$games" --minutes 20 "$@"
}

wait_for 3;  rows 8; curve g25 25000
wait_for 5;  rows 8; curve g50 50000
wait_for 10; rows 8; curve g100 100000; curve g100_fate 100000 --fate 0.1
wait_for $((PARTS - 1)); rows 48
echo "stage A: the rows of all parts exist"
