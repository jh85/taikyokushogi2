### With the flag and --adjudicate-bare-royals

200,000 games, 228,834,349 plies in all, move limit 10,000.

| game length in plies | games | mean | median | p10 | p90 | p99 | max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| all games | 200,000 | 1,144.2 | 1,052 | 388 | 1,966 | 3,119 | 10,000 |
| without the games that reached the limit | 199,877 | 1,138.7 | 1,052 | 388 | 1,964 | 3,090 | 9,966 |

```
plies               games    share
     0 - 199         7540    3.77% #################
   200 - 399        13360    6.68% ##############################
   400 - 599        19970    9.98% ############################################
   600 - 799        25086   12.54% ########################################################
   800 - 999        26966   13.48% ############################################################
  1000 - 1199       25804   12.90% #########################################################
  1200 - 1399       22224   11.11% #################################################
  1400 - 1599       17649    8.82% #######################################
  1600 - 1799       13208    6.60% #############################
  1800 - 1999        9506    4.75% #####################
  2000 - 2199        6289    3.14% ##############
  2200 - 2399        4270    2.13% ##########
  2400 - 2599        2658    1.33% ######
  2600 - 2799        1784    0.89% ####
  2800 - 2999        1198    0.60% ###
  3000 - 3199         757    0.38% ##
  3200 - 3399         479    0.24% #
  3400 - 3599         272    0.14% #
  3600 - 10000        857    0.43%
limit reached         123    0.06%
```

| end reason | games | share |
| --- | --- | --- |
| all royals captured | 199,727 | 99.864 % |
| fourfold repetition, draw | 0 | 0.000 % |
| fourfold repetition, perpetual check loses | 0 | 0.000 % |
| fourfold repetition, mutual perpetual check, draw | 0 | 0.000 % |
| no legal move | 0 | 0.000 % |
| only royals left, ended as a draw (training option) | 150 | 0.075 % |
| move limit reached | 123 | 0.061 % |

Winner: Sente 100,097 (50.048 %), Gote 99,630 (49.815 %), draw 150 (0.075 %), unfinished 123 (0.061 %).

| mate checker | moves played | per 1,000 plies | games with at least one | share of games |
| --- | --- | --- | --- | --- |
| win in 1 | 199,727 | 0.873 | 199,727 | 99.864 % |
| win in 3 | 199,727 | 0.873 | 199,727 | 99.864 % |

Of the 199,727 games that ended by capture of all royals, 199,727 (100.000 %) had a win in 3 played before the final capture.

Time: 1.210 s per game and 1057 microseconds per ply (time of one thread, all threads busy); mean number of legal moves per position 1432.

Pieces left on the board at the end: mean 327, median 318. In the games that reached the limit: median 4, maximum 22; 0 of them had only the two last royals left.

| if the limit were | games cut off | share | plies played, relative to this run |
| --- | --- | --- | --- |
| 1,000 | 106,945 | 53.472 % | 71.6 % |
| 1,500 | 49,670 | 24.835 % | 88.3 % |
| 2,000 | 18,647 | 9.323 % | 95.3 % |
| 2,500 | 6,622 | 3.311 % | 97.9 % |
| 3,000 | 2,481 | 1.240 % | 98.8 % |
| 4,000 | 617 | 0.308 % | 99.4 % |
| 5,000 | 366 | 0.183 % | 99.6 % |
| 6,000 | 270 | 0.135 % | 99.7 % |
| 8,000 | 165 | 0.083 % | 99.9 % |
| 10,000 | 123 | 0.061 % | 100.0 % |

### Compared with the run without the option

Base run: games_avoid.csv. New run: games_avoid_adjudicated.csv. Same seeds.

|  | base run (limit 50,000) | base run, cut at 10,000 | new run (limit 10,000) |
| --- | --- | --- | --- |
| games | 200,000 | 200,000 | 200,000 |
| plies in all | 239,753,024 | 229,293,039 | 228,834,349 |
| mean | 1,198.8 | 1,146.5 | 1,144.2 |
| median | 1,052 | 1,052 | 1,052 |
| 90th percentile | 1,966 | 1,966 | 1,966 |
| 99th percentile | 3,119 | 3,119 | 3,119 |
| 99.9th percentile | 50,000 | 10,000 | 7,134 |
| maximum | 50,000 | 10,000 | 10,000 |
| games at the limit | 251 (0.126 %) | 273 (0.137 %) | 123 (0.061 %) |
| games without a winner | 268 (0.134 %) | 273 (0.137 %) | 273 (0.137 %) |

| end in the base run, cut at 10,000 | end in the new run | games | plies in the new run (min / median / max) | plies saved (sum) |
| --- | --- | --- | --- | --- |
| royals_captured | royals_captured | 199,727 | 7 / 1,051 / 9,591 | 0 |
| move_limit | bare_royals_adjudicated | 150 | 3,781 / 6,735 / 9,966 | 458,690 |
| move_limit | move_limit | 123 | 10,000 / 10,000 / 10,000 | 0 |

Games whose length or end differs in a way the adjudication cannot explain: 0.

### When only royals are left

The games of games_avoid.csv without a winner, played again with the option and a limit of
50000 plies (games_avoid_undecided_adjudicated.csv). Their length is the ply at which
the adjudication applies.

#### Games without a winner in the base run

268 games, 3,268,621 plies in all, move limit 50,000.

| game length in plies | games | mean | median | p10 | p90 | p99 | max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| all games | 268 | 12,196.3 | 9,099 | 5,375 | 23,089 | 50,000 | 50,000 |
| without the games that reached the limit | 265 | 11,768.4 | 9,058 | 5,375 | 22,375 | 42,045 | 44,307 |

```
plies               games    share
     0 - 1999           0    0.00% 
  2000 - 3999           2    0.75% ##
  4000 - 5999          43   16.04% #####################################
  6000 - 7999          69   25.75% ############################################################
  8000 - 9999          36   13.43% ###############################
 10000 - 11999         29   10.82% #########################
 12000 - 13999         18    6.72% ################
 14000 - 15999         14    5.22% ############
 16000 - 17999          8    2.99% #######
 18000 - 19999         11    4.10% ##########
 20000 - 21999          8    2.99% #######
 22000 - 23999          6    2.24% #####
 24000 - 25999          4    1.49% ###
 26000 - 27999          6    2.24% #####
 28000 - 29999          2    0.75% ##
 30000 - 31999          2    0.75% ##
 32000 - 33999          1    0.37% #
 34000 - 35999          1    0.37% #
 36000 - 37999          0    0.00% 
 38000 - 39999          0    0.00% 
 40000 - 41999          2    0.75% ##
 42000 - 43999          2    0.75% ##
 44000 - 50000          1    0.37%
limit reached           3    1.12%
```

| end reason | games | share |
| --- | --- | --- |
| all royals captured | 0 | 0.000 % |
| fourfold repetition, draw | 1 | 0.373 % |
| fourfold repetition, perpetual check loses | 0 | 0.000 % |
| fourfold repetition, mutual perpetual check, draw | 0 | 0.000 % |
| no legal move | 0 | 0.000 % |
| only royals left, ended as a draw (training option) | 264 | 98.507 % |
| move limit reached | 3 | 1.119 % |

Winner: Sente 0 (0.000 %), Gote 0 (0.000 %), draw 265 (98.881 %), unfinished 3 (1.119 %).

| mate checker | moves played | per 1,000 plies | games with at least one | share of games |
| --- | --- | --- | --- | --- |
| win in 1 | 0 | 0.000 | 0 | 0.000 % |
| win in 3 | 0 | 0.000 | 0 | 0.000 % |

Of the 0 games that ended by capture of all royals, 0 (-) had a win in 3 played before the final capture.

Time: 2.975 s per game and 244 microseconds per ply (time of one thread, all threads busy); mean number of legal moves per position 440.

Pieces left on the board at the end: mean 2, median 2. In the games that reached the limit: median 3, maximum 4; 0 of them had only the two last royals left.

| if the limit were | games cut off | share | plies played, relative to this run |
| --- | --- | --- | --- |
| 1,000 | 268 | 100.000 % | 8.2 % |
| 1,500 | 268 | 100.000 % | 12.3 % |
| 2,000 | 268 | 100.000 % | 16.4 % |
| 2,500 | 268 | 100.000 % | 20.5 % |
| 3,000 | 268 | 100.000 % | 24.6 % |
| 4,000 | 266 | 99.254 % | 32.8 % |
| 5,000 | 253 | 94.403 % | 40.8 % |
| 6,000 | 223 | 83.209 % | 48.1 % |
| 8,000 | 154 | 57.463 % | 59.6 % |
| 10,000 | 118 | 44.030 % | 68.0 % |
| 15,000 | 65 | 24.254 % | 81.4 % |
| 20,000 | 38 | 14.179 % | 89.1 % |
| 30,000 | 12 | 4.478 % | 96.0 % |
| 50,000 | 3 | 1.119 % | 100.0 % |

