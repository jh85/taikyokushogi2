#!/bin/sh
# The flag variant of the game-length experiment with the training option
# --adjudicate-bare-royals, at the engine's move limit of 10,000 plies. Same seeds as
# scripts/run_experiment.sh, so the games are those of games_avoid.csv until one is stopped.
# Writes to engine/data/:
#
#   games_avoid_adjudicated.csv     one line per game (sorted by game number)
#   summary_adjudicated.md          the statistics, and the comparison with games_avoid.csv if it is there
#   games_avoid_undecided_adjudicated.csv   the games of games_avoid.csv without a winner, played again
#                                   with the option and that run's limit (when are only royals left?)
#   records/adjudicated_*.txt       move records of the shortest, median and longest game
#
# Usage: engine/scripts/run_adjudication.sh [GAMES] [LIMIT] [SEED] [THREADS]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
engine=${ENGINE:-$here/build/taikyoku-engine}
games=${1:-200000}
limit=${2:-10000}
seed=${3:-20261207}
threads=${4:-$(nproc)}
data=${DATA:-$here/data}
mkdir -p "$data/records"
out="$data/games_avoid_adjudicated.csv"

"$engine" selfplay --games "$games" --seed "$seed" --limit "$limit" --threads "$threads" --avoid \
    --adjudicate-bare-royals --csv "$out.unsorted"
{ head -n 1 "$out.unsorted"; tail -n +2 "$out.unsorted" | sort -t, -k1,1n; } > "$out"
rm "$out.unsorted"

python3 "$here/scripts/analyze_games.py" --pick "$data/records/picked.txt" \
    "With the flag and --adjudicate-bare-royals=$out" > "$data/summary_adjudicated.md"
if [ -f "$data/games_avoid.csv" ]; then
    {
        echo "### Compared with the run without the option"
        echo
        echo "Base run: games_avoid.csv. New run: games_avoid_adjudicated.csv. Same seeds."
        echo
        python3 "$here/scripts/compare_runs.py" "$data/games_avoid.csv" "$out"
    } >> "$data/summary_adjudicated.md"
fi

# When are only royals left? The games of the base run that had no winner, played again with the
# option and the base run's limit: their length is the ply at which the adjudication applies.
if [ -f "$data/games_avoid.csv" ]; then
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    baselimit=$(awk -F, 'NR == 2 { print $4 }' "$data/games_avoid.csv")
    late="$data/games_avoid_undecided_adjudicated.csv"
    awk -F, -v n="$games" 'NR > 1 && $1 < n && ($6 == "move_limit" || $6 == "repetition_draw") { print $1 }' \
        "$data/games_avoid.csv" |
        xargs -P "$threads" -I{} "$engine" selfplay --first {} --games 1 --seed "$seed" --limit "$baselimit" --avoid \
            --adjudicate-bare-royals --threads 1 --csv "$tmp/{}.csv" 2> /dev/null
    head -n 1 "$out" > "$late"
    for f in "$tmp"/*.csv; do [ -e "$f" ] && tail -n +2 "$f"; done | sort -t, -k1,1n >> "$late"
    if [ "$(wc -l < "$late")" -gt 1 ]; then
        {
            echo
            echo "### When only royals are left"
            echo
            echo "The games of games_avoid.csv without a winner, played again with the option and a limit of"
            echo "$baselimit plies (games_avoid_undecided_adjudicated.csv). Their length is the ply at which"
            echo "the adjudication applies."
            echo
            python3 "$here/scripts/analyze_games.py" "Games without a winner in the base run=$late" | sed 's/^### /#### /'
        } >> "$data/summary_adjudicated.md"
    fi
fi

while read -r a b c d e which game gameseed plies reason; do
    file="$data/records/adjudicated_${which}.txt"
    "$engine" replay "$gameseed" --limit "$limit" --avoid --adjudicate-bare-royals > "$file" 2> /dev/null
    got=$(($(wc -l < "$file") - 1))
    [ "$got" = "$plies" ] || { echo "replay of game $game: $got plies, expected $plies" >&2; exit 1; }
    echo "adjudicated_${which}.txt: game $game, seed $gameseed, $plies plies, $reason" >> "$data/records/index.txt"
done < "$data/records/picked.txt"
rm "$data/records/picked.txt"
