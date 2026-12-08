#!/bin/sh
# The game-length experiment: random player against random player from the initial position,
# once without and once with the "avoid a loss in 1" flag. Writes to engine/data/:
#
#   games_plain.csv, games_avoid.csv   one line per game (sorted by game number)
#   summary.md                         the statistics (scripts/analyze_games.py)
#   records/                           full move records of the shortest, median and longest games
#
# Usage: engine/scripts/run_experiment.sh [GAMES] [LIMIT] [SEED] [THREADS]
# The same GAMES, LIMIT and SEED give the same games (the `seconds` column aside); THREADS does
# not change them.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
engine=${ENGINE:-$here/build/taikyoku-engine}
games=${1:-200000}
limit=${2:-50000}
seed=${3:-20261207}
threads=${4:-$(nproc)}
data=${DATA:-$here/data}
mkdir -p "$data/records"

run() {  # name, extra flags
    name=$1
    shift
    "$engine" selfplay --games "$games" --seed "$seed" --limit "$limit" --threads "$threads" "$@" \
        --csv "$data/games_$name.unsorted.csv"
    { head -n 1 "$data/games_$name.unsorted.csv"; tail -n +2 "$data/games_$name.unsorted.csv" | sort -t, -k1,1n; } \
        > "$data/games_$name.csv"
    rm "$data/games_$name.unsorted.csv"
}
run plain
run avoid --avoid

python3 "$here/scripts/analyze_games.py" --pick "$data/records/picked.txt" \
    "Without the flag=$data/games_plain.csv" "With the flag=$data/games_avoid.csv" > "$data/summary.md"

# Move records, in the format `taikyoku-engine game FILE` (and the Lean `taikyoku game FILE`) reads:
# the starting SFEN, then one move per line.
: > "$data/records/index.txt"
while read -r a b c which game gameseed plies reason; do
    case "$a" in Without) name=plain; flag="" ;; *) name=avoid; flag="--avoid" ;; esac
    out="$data/records/${name}_${which}.txt"
    "$engine" replay "$gameseed" --limit "$limit" $flag > "$out" 2> /dev/null
    got=$(($(wc -l < "$out") - 1))
    [ "$got" = "$plies" ] || { echo "replay of game $game ($name): $got plies, expected $plies" >&2; exit 1; }
    echo "${name}_${which}.txt: game $game, seed $gameseed, $plies plies, $reason" >> "$data/records/index.txt"
done < "$data/records/picked.txt"
rm "$data/records/picked.txt"
cat "$data/records/index.txt"
