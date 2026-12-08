# Games of the baseline player

Made by `tk-az match` and `az/scripts/summarize_games.py`. Piece values: `az/data/piece_values.tsv`.
The baseline player is described in `az/src/players.h`. "random" and "avoid" are the engine's random
players with the mate checker, without and with `--avoid`.

## baseline against baseline

1000 games from the initial position, colours alternating, move limit 10000 plies. File: `az/data/games/baseline_vs_baseline.csv`.

| | games | share of all games |
| --- | --- | --- |
| won by Sente | 514 | 51.4 % |
| won by Gote | 466 | 46.6 % |
| drawn by the rules | 0 | 0.0 % |
| stopped by the move limit | 20 | 2.0 % |

End reasons: `royals_captured` 980, `move_limit` 20.

| plies | games | mean | least | 10 % | median | 90 % | 99 % | most |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all games | 1000 | 2480 | 96 | 822 | 2299 | 3951 | 10000 | 10000 |
| won games | 980 | 2326 | 96 | 813 | 2261 | 3781 | 6712 | 9561 |
| ply of the first royal capture | 1000 | 1428 | 31 | 308 | 1284 | 2715 | 3993 | 5950 |
| from the first royal capture to the end, won games | 980 | 906 | 2 | 18 | 516 | 2254 | 4861 | 6996 |

- A royal was captured in 1000 games (100.0 %). In the won games among them, the side that captured the first royal won 783 of 980 (79.9 %).
- Royals captured per game: mean 2.28; games with 2, 3, 4 or more: 714, 284, 0.
- Pieces left at the end, both sides together: mean 197, least 3.
- The 20 games at the limit: 0 with no royal captured, 2 with one, 18 with more; pieces left 4 on average.

| plies | 0 to 249 | 250 to 499 | 500 to 999 | 1000 to 1499 | 1500 to 1999 | 2000 to 2999 | 3000 to 3999 | 4000 to 5999 | 6000 to 7999 | 8000 to 9999 | 10000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| games | 2 | 33 | 96 | 101 | 151 | 381 | 141 | 61 | 11 | 3 | 20 |

Time: 3.72 ms per ply on one thread (2479742 plies).

## baseline against random

200 games from the initial position, colours alternating, move limit 10000 plies. File: `az/data/games/baseline_vs_random.csv`.

| | games | share of all games |
| --- | --- | --- |
| won by baseline | 200 | 100.0 % (95 %: 98.1 to 100.0) |
| won by random | 0 | 0.0 % |
| drawn by the rules | 0 | 0.0 % |
| stopped by the move limit | 0 | 0.0 % |

End reasons: `royals_captured` 200.

| plies | games | mean | least | 10 % | median | 90 % | 99 % | most |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all games | 200 | 72 | 6 | 9 | 44 | 187 | 381 | 516 |
| won games | 200 | 72 | 6 | 9 | 44 | 187 | 381 | 516 |
| games won by baseline | 200 | 72 | 6 | 9 | 44 | 187 | 381 | 516 |
| games won by random | 0 | | | | | | | |
| ply of the first royal capture | 200 | 69 | 4 | 7 | 42 | 185 | 376 | 514 |
| from the first royal capture to the end, won games | 200 | 3 | 0 | 2 | 2 | 2 | 28 | 134 |

- A royal was captured in 200 games (100.0 %). In the won games among them, the side that captured the first royal won 200 of 200 (100.0 %).
- Royals captured per game: mean 2.00; games with 2, 3, 4 or more: 200, 0, 0.
- Pieces left at the end, both sides together: mean 700, least 443.

| plies | 0 to 249 | 250 to 499 | 500 to 999 | 1000 to 1499 | 1500 to 1999 | 2000 to 2999 | 3000 to 3999 | 4000 to 5999 | 6000 to 7999 | 8000 to 9999 | 10000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| games | 191 | 8 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Time: 1.51 ms per ply on one thread (14416 plies).

## baseline against avoid

200 games from the initial position, colours alternating, move limit 10000 plies. File: `az/data/games/baseline_vs_avoid.csv`.

| | games | share of all games |
| --- | --- | --- |
| won by baseline | 200 | 100.0 % (95 %: 98.1 to 100.0) |
| won by avoid | 0 | 0.0 % |
| drawn by the rules | 0 | 0.0 % |
| stopped by the move limit | 0 | 0.0 % |

End reasons: `royals_captured` 200.

| plies | games | mean | least | 10 % | median | 90 % | 99 % | most |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all games | 200 | 283 | 28 | 95 | 249 | 499 | 691 | 966 |
| won games | 200 | 283 | 28 | 95 | 249 | 499 | 691 | 966 |
| games won by baseline | 200 | 283 | 28 | 95 | 249 | 499 | 691 | 966 |
| games won by avoid | 0 | | | | | | | |
| ply of the first royal capture | 200 | 81 | 4 | 7 | 50 | 189 | 447 | 638 |
| from the first royal capture to the end, won games | 200 | 202 | 2 | 6 | 170 | 430 | 682 | 954 |

- A royal was captured in 200 games (100.0 %). In the won games among them, the side that captured the first royal won 200 of 200 (100.0 %).
- Royals captured per game: mean 2.00; games with 2, 3, 4 or more: 200, 0, 0.
- Pieces left at the end, both sides together: mean 554, least 352.

| plies | 0 to 249 | 250 to 499 | 500 to 999 | 1000 to 1499 | 1500 to 1999 | 2000 to 2999 | 3000 to 3999 | 4000 to 5999 | 6000 to 7999 | 8000 to 9999 | 10000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| games | 101 | 80 | 19 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Time: 2.07 ms per ply on one thread (56670 plies).

