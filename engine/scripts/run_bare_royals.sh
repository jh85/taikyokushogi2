#!/bin/sh
# The bare-royal endgame table: build it, check it, and write its statistics.
#
#   engine/data/bare_royals.tkbr        the table (30 MB, not in the repository)
#   engine/data/bare_royals.md          statistics of the table, and the play-outs
#   engine/data/bare_royals_games.md    the games of the experiments that reached bare royals,
#                                       seen through the table (needs the CSV files of the runs)
#
# Usage: engine/scripts/run_bare_royals.sh [THREADS]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
engine=${ENGINE:-$here/build/taikyoku-engine}
threads=${1:-$(nproc)}
data=${DATA:-$here/data}
table="$data/bare_royals.tkbr"

"$engine" tb generate "$table" --threads "$threads"
"$engine" tb verify "$table" --threads "$threads"
{
    "$engine" tb stats "$table" --threads "$threads"
    echo
    "$engine" tb playout "$table" --draws 9000 --plies 400 --seed 20261208
} > "$data/bare_royals.md"
if [ -f "$data/games_avoid.csv" ] && [ -f "$data/games_plain.csv" ] && [ -f "$data/games_nomate.csv" ]; then
    python3 "$here/scripts/bare_royals_games.py" --jobs "$threads" --table "$table" > "$data/bare_royals_games.md"
else
    echo "the CSV files of the runs are not in $data: bare_royals_games.md was not written" >&2
fi
