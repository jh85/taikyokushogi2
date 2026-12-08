# The games of the experiments that reached bare royals, seen through the table

Written by `engine/scripts/bare_royals_games.py`. "Covered" is a position with exactly one royal on each
side and no other piece: the positions of the table (`engine/data/bare_royals.md`).

| run | games | followed (few pieces at the end, or at the limit) | reach a covered position | first covered position is a draw | is decided | games with a decided covered position at any time |
| --- | --- | --- | --- | --- | --- | --- |
| without the flag | 200,000 | 0 | 0 | 0 | 0 | 0 |
| with the flag | 200,000 | 269 | 269 | 269 | 0 | 2 |
| no mate checker | 10,000 | 515 | 339 | 338 | 1 | 336 |

## With the flag

The first covered position of the 269 games that reach one, by pair of royals (Sente's first) and value:

| royals | value in the table | games |
| --- | --- | --- |
| CP vs CP | draw | 8 |
| CP vs King-like | draw | 32 |
| King-like vs +DE | draw | 1 |
| King-like vs CP | draw | 33 |
| King-like vs King-like | draw | 195 |

Ply of the first covered position: 3,781 at the earliest, 9,811 in the median, 324,793 at the latest.

What came after it:

| first covered position | afterwards | end of the game | games |
| --- | --- | --- | --- |
| draw | a decided position later | sente_wins royals_captured | 2 |
| draw | no decided position later | draw repetition | 267 |

The first decided position of the 2 games that have one, by value:

| royals | value in the table | games |
| --- | --- | --- |
| King-like vs +DE | Sente wins in 3 | 1 |
| King-like vs CP | Sente wins in 3 | 1 |

These games:

| game | plies | first covered ply | its value | first decided ply | its value | position | end |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 56430 | 25,581 | 20,613 | draw | 25,578 | Sente wins in 3 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/31KI4/36/36/35+de b - 25579` | sente_wins royals_captured |
| 190195 | 15,369 | 12,545 | draw | 15,366 | Sente wins in 3 | `cp35/36/36/KI35/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 15367` | sente_wins royals_captured |

Covered positions visited in these games: 25,370,070, of which 25,370,064 are draws in the table and 6 are decided.

## No mate checker

The first covered position of the 339 games that reach one, by pair of royals (Sente's first) and value:

| royals | value in the table | games |
| --- | --- | --- |
| CP vs CP | draw | 41 |
| CP vs King-like | draw | 69 |
| King-like vs CP | draw | 105 |
| King-like vs King-like | Sente wins in 1 | 1 |
| King-like vs King-like | draw | 123 |

Ply of the first covered position: 4,311 at the earliest, 7,088 in the median, 14,394 at the latest.

What came after it:

| first covered position | afterwards | end of the game | games |
| --- | --- | --- | --- |
| decided | decided position at once | gote_wins royals_captured | 1 |
| draw | a decided position later | draw repetition | 2 |
| draw | a decided position later | gote_wins royals_captured | 167 |
| draw | a decided position later | sente_wins royals_captured | 166 |
| draw | no decided position later | draw repetition | 3 |

The first decided position of the 336 games that have one, by value:

| royals | value in the table | games |
| --- | --- | --- |
| CP vs CP | Gote wins in 1 | 2 |
| CP vs CP | Sente wins in 1 | 3 |
| CP vs King-like | Gote wins in 1 | 34 |
| CP vs King-like | Sente wins in 1 | 16 |
| King-like vs CP | Gote wins in 1 | 17 |
| King-like vs CP | Sente wins in 1 | 59 |
| King-like vs King-like | Gote wins in 1 | 98 |
| King-like vs King-like | Sente wins in 1 | 107 |

Covered positions visited in these games: 613,677, of which 609,460 are draws in the table and 4,217 are decided.

## The positions at which `--adjudicate-bare-royals` ended a game

The 264 games of `games_avoid_undecided_adjudicated.csv` that the option ended, at the limit of 50,000 plies.
The option acts on the first position with royals only, which can have more than one royal on a side.

| royals at that position (Sente + Gote) | the position | value in the table (of the first covered position) | games |
| --- | --- | --- | --- |
| 1 + 1 | covered | draw | 232 |
| 1 + 2 | not covered; a covered position later in the game | draw | 17 |
| 2 + 1 | not covered; a covered position later in the game | draw | 12 |
| 2 + 2 | not covered; a covered position later in the game | draw | 3 |

