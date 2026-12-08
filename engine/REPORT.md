# Step 3 report: C++ engine core, mate checker, random player, game length

2026-12-08. Build and usage: [README.md](README.md). The report of step 2 (Lean model, spec
findings) is `../REPORT.md` and is unchanged.

## Summary

- **Correctness.** The engine agrees with `golden/` on every position, game, SFEN case and
  perft count, and prints the same bytes as the Lean executable on 16,546 positions from random
  games (23,317,963 moves), on 30,390 alternative move strings and on 67 replayed games
  (160,821 plies). No disagreement was found, so there is no case where I had to choose between
  the Lean model and the spec.
- **Speed** (one thread): 15 million legal moves per second on the initial position, 33 to 71
  million on midgame positions. Perft 3 of the initial position takes 1.5 s.
- **Game length.** With the random player as specified, 200,000 games: median 954 plies, 99th
  percentile 2,829, maximum 8,462; every game ended by capture of all royals. With the optional
  flag: median 1,052, 99th percentile 3,119; 0.13 % of the games reached the limit of 50,000
  plies, and all but 3 of those 251 had only the two last royals left.
- **Suggested move limit: 10,000 plies**, with 5,000 and 20,000 as the alternatives. Reasons in
  section 6. The choice is yours.
- **For your decision:** six readings I had to make, in section 7. None of them changes a
  result that `golden/` or Lean checks.

## 1. Correctness

### Against `golden/`

`taikyoku-engine verify` reads a file of `golden/`, produces the same records from the engine
and compares them line by line: for a position the side(s) in check, the number of moves, and
for every move its canonical string, promotion flag, captured squares, game-end flag and the
SFEN after it; then every alternative string with its canonical string, and every string that
must be rejected.

| file | content compared | mismatches |
| --- | --- | --- |
| `special.txt` | 40 positions, 8,153 moves, 1,043 alternative strings, 131 rejected strings | 0 |
| `positions-games-*.txt.gz`, `positions-random-*.txt.gz` | 976 positions, 1,343,244 moves | 0 |
| `games.txt` | 13 games, 374 plies: canonical string, check, game state after every ply, final SFEN | 0 |
| `sfen.txt` | 28 SFEN strings to accept or to reject | 0 |
| `perft.txt` | perft 1, 2, 3 = 282, 79,024, 28,435,895, and the 282 counts below the first moves at depth 3 | 0 |

The verifier does report differences: with promotion flags changed in a copy of `special.txt`
it reports the positions concerned, with the expected line and the engine's line.

### Against the Lean executable

The brief names `taikyoku moves FILE`. The executable has no such command since step 2; its
commands are `golden`, `strings`, `game` and `perft`, and I used those. The engine prints the
same text for the same commands, and `scripts/compare_lean.py` compares the two outputs byte
for byte.

| compared | input | result |
| --- | --- | --- |
| `golden`: check, legal moves, captured squares, promotion, game end, SFEN after each move | 16,546 positions (16,539 different) from 170 random games | identical; 23,317,963 moves |
| `strings`: every other valid string and its canonical string | every 16th of those positions: 1,034 | identical; 30,390 strings |
| `game`: canonical string, check and game state at every ply, final position | 60 games of the random player (30 without, 30 with the flag), cut at 1,200 plies | identical; 51,239 plies |
| `game` | the 7 saved records of the experiment (section 5) | identical; 109,582 plies |

The 16,546 positions come from three kinds of games, all from the initial position, so that
crowded and empty boards are both covered:

| games | moves chosen | sampled | positions | pieces on the board (min / median / max) | ply (max) |
| --- | --- | --- | --- | --- | --- |
| 70 | uniformly random | every 25th ply | 9,752 | 4 / 212 / 804 | 3,999 |
| 60 | a capture with probability 0.3, otherwise uniformly random | every 20th ply | 2,529 | 13 / 297 / 804 | 1,504 |
| 40 | the random player with the mate checker | every 10th ply | 4,265 | 148 / 424 / 804 | 3,875 |

The comparison was run twice: once before and once after the last change to the check test
and the mate search (section 2). Both runs were identical to Lean.

### Unit tests

`taikyoku-tests`: 4,190,047 checks, no failure. What they cover beyond `golden/`:

- **Tables**: 404 notations per side (209 + 195), 14 kinds that cannot promote, 4 royal
  notations. Forced promotion is computed from the rule of section 4 (no move on an empty
  board); the result equals the table in the JSON, 362 piece-square pairs per side.
- **SFEN**: the initial position round-trips; decision G8 (a position without a royal is refused,
  and accepted in the "terminal position allowed" mode); decision G7 (such a position has no
  legal move and perft 0 below it).
- **make/unmake and hash**: after every move the incremental hash equals the hash computed from
  scratch, and unmake restores the position exactly.
- **Section 7.5**: no two legal moves lead to the same position; every alternative string leads
  to the position of its canonical move; the canonical string is the shortest and ASCII-first;
  the positions reached by all valid moves of all pieces are exactly the positions of the legal
  moves (400 random placements and positions from 6 random games).
- **Check**: the fast test equals a test by full move generation, for a side (all positions
  above) and for single attacker/royal pairs (627,676 pairs, 15,414 attacks, among them hook
  moves, `~3`, range captures, Wooden dove, Lion and Free eagle).
- **End of the game**: fourfold repetition as a draw, as a loss for the side that always gave
  check (either side; also when the repeated pass is written with different strings), as a draw
  when both sides always gave check; capture of the last royal; one of two royals captured (the
  game goes on); a Lion move cut short by the end of the game; no legal move.
- **Mate checker and player**: section 3 and 4.

### Perft 4

Perft 4 of the initial position is **10,310,258,174** (21.8 s on 64 threads). This number is
from the engine alone. Neither the Lean model nor the Python reference has counted it, so it
is not verified.

## 2. Speed

AMD Ryzen Threadripper 2990WX (32 cores, 64 threads), g++ 15.2 `-O3`, one thread, the machine
otherwise idle. `taikyoku-engine bench`. The midgame positions are from one game of the random
player (seed 5), at the plies shown.

| position | pieces | legal moves | move lists per second | legal moves per second | perft depth | perft nodes | perft nodes per second |
| --- | --- | --- | --- | --- | --- | --- | --- |
| initial | 804 | 282 | 54,225 | 15.3 M | 3 | 28,435,895 | 19.3 M |
| ply 36 | 716 | 662 | 50,216 | 33.2 M | 2 | 358,343 | 28.3 M |
| ply 136 | 611 | 908 | 45,741 | 41.5 M | 2 | 1,067,478 | 51.0 M |
| ply 236 | 571 | 1,047 | 45,032 | 47.1 M | 2 | 1,310,175 | 55.1 M |
| ply 336 | 533 | 1,544 | 37,380 | 57.7 M | 2 | 1,888,684 | 47.0 M |
| ply 436 | 515 | 1,459 | 46,598 | 68.0 M | 2 | 1,660,053 | 55.1 M |
| ply 536 | 486 | 1,445 | 47,876 | 69.2 M | 2 | 2,830,973 | 71.7 M |
| ply 636 | 460 | 1,333 | 47,483 | 63.3 M | 2 | 2,339,845 | 70.2 M |
| ply 736 | 449 | 1,624 | 42,444 | 68.9 M | 2 | 3,250,198 | 76.6 M |
| ply 836 | 428 | 1,694 | 41,868 | 70.9 M | 2 | 2,651,799 | 72.8 M |
| ply 936 | 414 | 989 | 55,962 | 55.3 M | 2 | 1,658,485 | 74.7 M |

- A "move list" is the complete list of legal moves of a position: every move once, with its
  canonical string decided and its captured squares. One list takes 18 to 27 microseconds.
- Perft counts the moves at the last level without making them, so its rate is close to the
  generation rate. Perft 3 of the initial position: 1.53 s on one thread, 0.07 s on 64.
- The check test ("can this side capture all royals of the other with one move") takes about
  100 ns. It does not generate moves when the attacked side has one royal.
- The win-in-3 search takes 0.13 to 0.31 ms on these positions, about ten times a move list.
  It is the main cost of a ply of the random player: 0.39 ms per ply on one thread, of which
  the move list is 0.02 ms.

The first version of the mate search used the move generator for every check test. Testing one
attacker against one royal directly made self-play 4.7 times faster. The games did not change
(the same 8 seeds gave the same games), and all comparisons of section 1 were repeated after it.

## 3. The 3-ply mate checker

Definitions, for the side to move, as in the brief:

- **Win in 1**: a legal move that captures all of the opponent's remaining royals.
- **Win in 3**: a legal move `m` that is not a win in 1, such that the opponent has no legal
  reply, or every legal reply is followed by a win in 1 for us. A reply that captures all of our
  royals refutes `m`: after it we have no move at all.

`findWinIn1` and `findWinIn3` return the first such move in the order of the move list, which
depends on the position only.

**Repetition is ignored inside the search.** The search looks at positions, not at the history
of the game. So it does not see that a reply, or our capture after it, would complete a
fourfold repetition and end the game there. The random player handles the one case that is in
its own hands: it does not play a win in 3 whose first move completes a fourfold repetition
(reading R1 in section 7). A reply by the opponent that ends the game by repetition is not
looked at; in 400,000 games it never mattered (every win in 3 that was played was followed by
the capture: no game ended by repetition right after one).

"We have a win in 1" is the same as "the opponent is in check" (section 6 of the spec), so a
candidate `m` fails as soon as one reply is found after which the opponent is not in check.
The search tries first the piece that refuted the previous candidate. It is exact: on 1,500
random placements of 6 to 21 pieces on a small part of the board it returns the same move as a
brute-force search over full move lists (611 positions with a win in 1, 65 with a win in 3).

Hand-made positions in `tests/test_engine.cpp` (`testMate`), each also checked by brute force:

| case | position (Sente to move unless noted) | expected |
| --- | --- | --- |
| win in 1 | `LA` 5m, `ki` 5c | `5m5c` |
| win in 1, Lion takes two royals | `LI` 3b, `ki` 1a, `cp` 2a | `3b2a1a` |
| Lion can take either royal, not both | `LI` 3b, `ki` 1a, `cp` 5a | no win in 1, no check, no win in 3 |
| win in 1, Free eagle takes two royals | `FE` 4a, `pa` 3a, `cp` 2a, `ki` 1a | `4a3a2a1a` or `4a2a1a` |
| win in 3 | Rooks (`+GO`) on 30b, 25c, 20e; `ki` 1a | `20e20a` |
| the only defence is to capture all our royals | the same, and `la` on 19t attacking our only royal `KI` 19jj | none |
| the same defence by a Lion taking two royals | the Rooks, `KI` 19jj, `CP` 18jj, `li` 18ii | none |
| the Lion can take only one of our two royals | the Rooks, `KI` 19jj, `CP` 16jj, `li` 18ii | `20e20a` |
| win in 3, the opponent has no reply (Gote to move) | `KI` 1a, `+LA` 2a, `PA` 1b 2b 30m; `ki` 18jj, `+go` 30f | `30f30m` |
| win in 3 that needs a capture of two royals | `FE` 4r; `ki` 1a, `cp` 2a, `pa` 1b 2b 3a 3b | `4r4a` |
| the same with the royals apart | `FE` 4r; `ki` 1a, `cp` 8h, the four Pawns | none |

Every position has `KI` on 19jj in addition, except the "no reply" one.

## 4. The random player

`chooseMove`: a win in 1 if there is one; otherwise a win in 3 if there is one; otherwise a
legal move drawn uniformly. "Legal move" is a move in the sense of section 7.5 and decision
G6: all passes are one move, and two pieces that reach the same position give one move.

With the flag (`--avoid`, off by default) the random choice is uniform over the moves after
which the opponent has no win in 1, and uniform over all moves if there is no such move. The
flag does not change the first two steps.

The generator is xoshiro256\*\* seeded through splitmix64; a bounded number is drawn without
modulo bias. A game is a function of its seed, the limit and the flag: the tests play the same
seed twice and compare the moves, and the saved records were produced by replaying seeds from
the CSV.

## 5. The game-length experiment

Random player against random player from the initial position, move limit 50,000 plies, base
seed 20261207, 64 threads (one game per thread). `scripts/run_experiment.sh`; raw data in
`data/games_plain.csv` and `data/games_avoid.csv`, the full output of the analysis in
`data/summary.md`. Game length is the number of plies played. Percentiles are nearest-rank.

**Speed first.** A pilot of 1,280 games per variant ran at 77 and 58 games per second. I chose
200,000 games per variant: 51 minutes without the flag and 61 minutes with it.

### Results

| | without the flag | with the flag |
| --- | --- | --- |
| games | 200,000 | 200,000 |
| plies in all | 206,128,785 | 239,753,024 |
| **all games**: mean | 1,030.6 | 1,198.8 |
| median | 954 | 1,052 |
| 10th percentile | 307 | 388 |
| 90th percentile | 1,830 | 1,966 |
| 99th percentile | 2,829 | 3,119 |
| maximum | 8,462 | 50,000 (the limit) |
| **without the games that reached the limit**: games | 200,000 | 199,749 |
| mean | 1,030.6 | 1,137.4 |
| median | 954 | 1,051 |
| 10th percentile | 307 | 388 |
| 90th percentile | 1,830 | 1,961 |
| 99th percentile | 2,829 | 3,057 |
| maximum | 8,462 | 49,102 |
| shortest game | 5 plies | 7 plies |

The limit pulls the mean with the flag from 1,137 to 1,199: the 251 games at the limit are
0.13 % of the games and 5.2 % of the plies.

| end reason | without the flag | | with the flag | |
| --- | --- | --- | --- | --- |
| all royals captured | 200,000 | 100 % | 199,732 | 99.866 % |
| fourfold repetition, draw | 0 | | 17 | 0.009 % |
| fourfold repetition, perpetual check loses | 0 | | 0 | |
| fourfold repetition, mutual perpetual check, draw | 0 | | 0 | |
| no legal move | 0 | | 0 | |
| move limit reached | 0 | | 251 | 0.126 % |
| won by Sente | 100,247 | 50.12 % | 100,100 | 50.05 % |
| won by Gote | 99,753 | 49.88 % | 99,632 | 49.82 % |

| mate checker | without the flag | with the flag |
| --- | --- | --- |
| win in 1 played | 200,000 moves, in every game | 199,732 moves, in every decided game |
| win in 3 played | 154,514 moves, in 77.3 % of the games | 199,732 moves, in every decided game |
| per 1,000 plies: win in 1 / win in 3 | 0.970 / 0.750 | 0.833 / 0.833 |

A game has at most one of each: a win in 1 ends it, and a win in 3 is followed by the win in 1.
Without the flag, 22.7 % of the games end with no win in 3 before the capture: a random move
left all royals of its side open to capture. With the flag that cannot happen while a safe move
exists, so every decided game is won through a win in 3.

| time (64 threads on 32 cores) | without the flag | with the flag |
| --- | --- | --- |
| whole run | 3,071 s | 3,677 s |
| per game, on its thread | 0.98 s | 1.18 s |
| per ply, on its thread | 0.95 ms | 0.98 ms |
| games per second, all threads | 65 | 54 |
| mean number of legal moves per position | 1,430 | 1,367 |

On one thread alone a ply takes 0.39 ms without and 0.42 ms with the flag (40 games each); with
all 64 threads busy the two threads of a core share it and a ply takes 0.95 ms.

### Histograms

Without the flag:

```
plies               games    share
     0 - 199        11337    5.67% #########################
   200 - 399        17436    8.72% ######################################
   400 - 599        23217   11.61% ###################################################
   600 - 799        26882   13.44% ###########################################################
   800 - 999        27191   13.60% ############################################################
  1000 - 1199       24932   12.47% #######################################################
  1200 - 1399       20536   10.27% #############################################
  1400 - 1599       15660    7.83% ###################################
  1600 - 1799       11440    5.72% #########################
  1800 - 1999        7802    3.90% #################
  2000 - 2199        4995    2.50% ###########
  2200 - 2399        3246    1.62% #######
  2400 - 2599        1940    0.97% ####
  2600 - 2799        1245    0.62% ###
  2800 - 2999         790    0.40% ##
  3000 - 3199         508    0.25% #
  3200 - 50000        843    0.42%
limit reached           0    0.00%
```

With the flag:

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
  3600 - 50000        729    0.36%
limit reached         251    0.13%
```

### The tail

| games longer than | without the flag | with the flag, decided by capture | with the flag, not decided by capture |
| --- | --- | --- | --- |
| 4,000 plies | 177 (0.089 %) | 351 (0.176 %) | 268 |
| 5,000 | 43 (0.022 %) | 113 (0.057 %) | 268 |
| 6,000 | 10 (0.005 %) | 47 (0.024 %) | 268 |
| 8,000 | 1 | 11 (0.006 %) | 268 |
| 10,000 | 0 | 5 (0.003 %) | 268 |
| 99.9th / 99.99th percentile of the decided games | 3,929 / 5,559 | 4,406 / 7,072 | |
| longest decided game | 8,462 | 25,581 | |

The 268 games "not decided by capture" are the 251 at the limit and the 17 repetition draws.
They are one kind of game: play goes on until almost nothing is left, and then neither side
can win, because with the flag a royal does not move into a capture. 264 of the 268 ended with
exactly the two last royals on the board, the other 4 with 3 or 4 pieces. The shortest of the
17 draws took 17,093 plies.

I played the 251 games that reached the limit again with a limit of 1,000,000 plies
(`data/games_avoid_limit_1000000.csv`). **All 251 ended as a fourfold-repetition draw with one
royal each**, after 52,158 to 397,389 plies (median 110,299). So with the flag about 0.13 % of
the games are draws that the rules end only after tens or hundreds of thousands of plies.

Without the flag there is no such tail: a royal sooner or later moves next to the other one.
Only 3 of the 200,000 games came down to two pieces, and the longest game took 8,462 plies.

### A side run: no mate checker

Not asked for, and small: 10,000 games with plain uniformly random moves and no mate checker
(`--no-mate`; `data/games_nomate.csv`, `data/summary_nomate.md`). It shows how much of the
length above is due to the mate checker.

| | plain random moves |
| --- | --- |
| mean / median | 4,405.8 / 4,003 |
| 10th / 90th / 99th percentile | 2,003 / 7,327 / 11,697 |
| maximum | 19,262 |
| end | 9,995 all royals captured, 5 repetition draws (two royals left), 0 at the limit |
| pieces left at the end, median | 50 (with the mate checker: 335) |
| longer than 10,000 plies | 242 games (2.4 %) |

Without a mate checker a game lasts four times as long and is played down to a few dozen
pieces. With it, a game ends at about 950 plies with 335 of the 804 pieces still on the board.

### Move records

`data/records/`, in the format that `taikyoku-engine game` and the Lean `taikyoku game` read
(the starting SFEN, then one move per line). `index.txt` lists them:

| file | game | plies | end |
| --- | --- | --- | --- |
| `plain_shortest.txt` | 14726 | 5 | all royals captured |
| `plain_median.txt` | 146596 | 954 | all royals captured |
| `plain_longest.txt` | 197624 | 8,462 | all royals captured |
| `avoid_shortest.txt` | 25502 | 7 | all royals captured |
| `avoid_median.txt` | 119991 | 1,052 | all royals captured |
| `avoid_longest.txt` | 198984 | 50,000 | move limit |
| `avoid_longest-ended.txt` | 98231 | 49,102 | fourfold repetition, draw |

Each record was produced by replaying the seed from the CSV, and the replay has the length and
the end that the CSV gives. Lean replays all seven to the same states and final positions
(the two records of about 50,000 plies take Lean about three hours; the engine replays each in
under a second).

The shortest game is `32hh9k+ 3k3l 9k19a 31c31ee+ 19a18a`. Sente's Bishop general on 32hh
makes a range capture along the diagonal to 9k (it takes the eight Sente pieces it jumps and
the Gote piece on 9k) and promotes, then captures the Crown prince on 19a and attacks the King
on 18a from there.
Gote's random reply leaves the King there, and it is captured. 122 of the 200,000 games
without the flag are over within 10 plies.

## 6. Suggested move limit

**10,000 plies.**

1. **It cuts almost no game that would have been decided.** Without the flag the longest of
   200,000 games is 8,462 plies. With the flag 5 decided games in 200,000 are longer than
   10,000 (0.003 %).
2. **What it does cut is the dead tail.** With the flag, 268 of the 273 games that pass 10,000
   plies have no winner; the 251 I followed to the end were all draws by repetition, 52,000 to
   397,000 plies long. A limit anywhere between 10,000 and 50,000 gives these games the same
   result (no winner) and only decides how long they cost.
3. **It is cheap.** With the flag, a limit of 10,000 plays 95.6 % of the plies of the 50,000
   run; a limit of 5,000 plays 95.0 %. Halving the limit saves 0.6 %.
4. **It leaves room for stronger play.** It is 3.2 times the 99th percentile and 9.5 times the
   median of the flag variant. The flag, the one step towards more careful play that I
   measured, moves the median by 10 % (954 to 1,052) and the 99th percentile by 10 %.

The alternatives:

| limit | games cut, without the flag | decided games cut, with the flag | when to prefer it |
| --- | --- | --- | --- |
| 5,000 | 43 (0.022 %) | 113 (0.057 %) | if the cost per ply is high and a few cut games in 10,000 are acceptable |
| **10,000** | 0 | 5 (0.003 %) | |
| 20,000 | 0 | 2 | if self-play will also run without a mate checker: plain random games have a 99th percentile of 11,697 and a maximum of 19,262, and 2.4 % pass 10,000 |

What these numbers do not tell: how long games between trained players are. Random players
lose their royals by accident; players that defend them will play longer games, and I have no
measurement of how much longer. I would log the share of games that reach the limit during
training and look at the limit again if that share goes above about 1 %.

A separate point for you to decide, since it is not in the spec: in training, a game with only
the two last royals left could be ended at once as a draw. In this experiment it would have
ended 264 of the 268 undecided games thousands of plies earlier, and never changed a result
that the rules would have given (all 251 games followed to the end were draws). I have not
implemented it.

## 7. Readings and ambiguities

None of these changes anything that `golden/` or the Lean comparison checks. Each is what the
engine does now; the alternative is given.

- **R1. "A legal move m that does not itself lose" (brief, win in 3).** A move cannot capture
  the mover's own royals, so by the rules the only way a move "itself loses" is by completing a
  fourfold repetition in which the mover gave check with every move (spec section 6). The
  search ignores repetition, so it cannot see that. Resolution used: the search returns moves
  by position only, and the player skips a win-in-3 move that brings the position to its fourth
  occurrence, whatever the result of that repetition would be, and looks for the next one.
  Alternative: skip only when the repetition is a loss or a draw for the mover.
- **R2. Which winning move (brief, random player).** If there are several wins in 1 or in 3, the
  player takes the first in the order of the move list (a scan of the board), not a random one.
  This does not change the length of a game by more than the two plies of a win in 3.
  Alternative: draw uniformly among the winning moves.
- **R3. The flag when every move loses (brief).** If the opponent has a win in 1 after every
  legal move, the player draws uniformly from all moves.
- **R4. Game length at the limit.** A game that ends by the rules exactly on ply 50,000 counts
  as ended, not as "limit reached". No game did.
- **R5. Repetition by hash (spec section 6, "positions are compared by the SFEN board field and
  the side to move").** The engine compares 64-bit Zobrist hashes over notation, side and
  square plus the side to move, not the boards. Two different positions with the same hash would
  be taken for a repetition. With at most a million positions in a game the chance is below
  one in ten million per game. The Lean model compares the boards; the 67 compared games agree.
  Alternative: confirm a hash match by comparing the boards on the third repetition.
- **R6. SFEN fields (spec section 7.1).** As in the Lean model: exactly four fields separated by
  single spaces; the third field and the move number are not checked ("for information only").
  `golden/sfen.txt` does not have a case for a wrong third field or move number.

Not done, because the brief does not ask for it: the option for the special lion rules that
the last paragraph of spec section 6 leaves "to step 3".

## 8. Notes

- **CMake is not installed on this machine.** I tested the CMake build and `ctest` (7 tests,
  all pass) with CMake 4.5.1 from a temporary Python environment, which is gone after this
  session. `engine/build.sh` builds the same binaries with the compiler alone.
- **Piece tables** are generated by `scripts/gen_tables.py` from the JSON, and the test
  `tables_up_to_date` fails if `src/piece_data.inc` differs from what the script gives.
- **Nothing was committed.** The directory is not a git repository.
- **Data size**: `engine/data` is 35 MB, of which the two CSV files are 17 MB each.
