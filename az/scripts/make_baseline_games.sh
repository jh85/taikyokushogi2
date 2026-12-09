#!/bin/sh
# The games of the baseline player against itself for stage A of the training method
# (docs/az_training_v0.2.md, section 2), as game records. Run from the repository root:
#
#   az/scripts/make_baseline_games.sh DIR [CHUNKS] [GAMES_PER_CHUNK] [THREADS]
#
# Chunk c is determined by its seed, 2026120900 + c. A chunk whose CSV is there is skipped, so the
# command can be run again after an interruption. 200,000 games are 23 GB and take about 9 hours.
set -e
dir=${1:?directory}
chunks=${2:-20}
games=${3:-10000}
threads=${4:-56}
mkdir -p "$dir"
c=0
while [ "$c" -lt "$chunks" ]; do
    name=$(printf 'c%02d' "$c")
    if [ ! -f "$dir/$name.csv" ]; then
        rm -f "$dir/$name"-*.tkg "$dir/$name.csv.tmp"
        az/build/tk-az play --games "$games" --alternate --a baseline --b baseline --stand-in uniform \
            --threads "$threads" --seed $((2026120900 + c)) --out "$dir/$name" --csv "$dir/$name.csv.tmp" \
            > "$dir/$name.log" 2>&1
        mv "$dir/$name.csv.tmp" "$dir/$name.csv"
    fi
    c=$((c + 1))
done
