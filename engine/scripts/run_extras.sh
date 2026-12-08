#!/bin/sh
# Two side runs of the game-length experiment (run after scripts/run_experiment.sh):
#
#   games_avoid_limit_1000000.csv   the games of games_avoid.csv that reached the move limit,
#                                   played again with a limit of 1,000,000 plies
#   games_nomate.csv, summary_nomate.md   plain random moves without the mate checker
#
# Usage: engine/scripts/run_extras.sh [NOMATE_GAMES] [SEED] [THREADS]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
engine=${ENGINE:-$here/build/taikyoku-engine}
games=${1:-10000}
seed=${2:-20261207}
threads=${3:-$(nproc)}
data=${DATA:-$here/data}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

out="$data/games_avoid_limit_1000000.csv"
head -n 1 "$data/games_avoid.csv" > "$out"
awk -F, '$6 == "move_limit" { print $1 }' "$data/games_avoid.csv" |
    xargs -P "$threads" -I{} "$engine" selfplay --first {} --games 1 --seed "$seed" --limit 1000000 --avoid \
        --threads 1 --csv "$tmp/{}.csv" 2> /dev/null
for f in "$tmp"/*.csv; do [ -e "$f" ] && tail -n +2 "$f"; done | sort -t, -k1,1n >> "$out"

"$engine" selfplay --games "$games" --seed "$seed" --limit 50000 --no-mate --threads "$threads" \
    --csv "$tmp/nomate.csv" 2> /dev/null
{ head -n 1 "$tmp/nomate.csv"; tail -n +2 "$tmp/nomate.csv" | sort -t, -k1,1n; } > "$data/games_nomate.csv"
python3 "$here/scripts/analyze_games.py" "Plain random moves, no mate checker=$data/games_nomate.csv" \
    > "$data/summary_nomate.md"
