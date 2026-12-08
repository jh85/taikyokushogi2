#!/bin/sh
# The sample files of Phase 0 (az/data/samples/, about 1 GB, not in the repository).
# Train and test files come from different games (different seeds). Usage: az/scripts/make_samples.sh [THREADS]
set -eu
cd "$(dirname "$0")/../.."
T=${1:-$(nproc)}
BIN=az/build/tk-az
OUT=az/data/samples
mkdir -p $OUT
# games of the baseline player against itself: a ply in 50, and a ply in 10 of the last 100 of a won game
$BIN samples --a baseline --b baseline --games 3000 --seed 1001 --rate 0.02 --tail 100 --tail-rate 0.1 --threads $T --out $OUT/baseline_train.bin
$BIN samples --a baseline --b baseline --games 300 --seed 1002 --rate 0.02 --tail 100 --tail-rate 0.1 --threads $T --out $OUT/baseline_test.bin
# games of the random player (with the mate checker) against itself, and against the one that avoids a loss in 1
$BIN samples --a random --b random --games 3000 --seed 1003 --rate 0.01 --tail 100 --tail-rate 0.1 --threads $T --out $OUT/random_train.bin
$BIN samples --a random --b avoid --games 1500 --seed 1004 --rate 0.01 --tail 100 --tail-rate 0.1 --threads $T --out $OUT/random_avoid_train.bin
$BIN samples --a random --b random --games 300 --seed 1005 --rate 0.01 --tail 100 --tail-rate 0.1 --threads $T --out $OUT/random_test.bin
$BIN samples --a random --b avoid --games 150 --seed 1006 --rate 0.01 --tail 100 --tail-rate 0.1 --threads $T --out $OUT/random_avoid_test.bin
# tactics: every position with a win in 3 and no win in 1, and two positions without for each
$BIN samples --a random --b random --games 20000 --seed 1007 --tactics --threads $T --out $OUT/tactics_train.bin
$BIN samples --a random --b random --games 2000 --seed 1008 --tactics --threads $T --out $OUT/tactics_test.bin
ls -l $OUT
