# Step 3 report: C++ engine core, mate checker, random player, game length

2026-12-08. Build and usage: [README.md](README.md). The report of step 2 (Lean model, spec
findings) is `../REPORT.md` and is unchanged.

Revised the same day after your reviews. The newest part comes first: "Third round" (the
bare-royal endings solved exactly, the training value at the move limit, perft 4 in `golden/`),
then "Second round", then the first report. Statements of the first report that no longer hold
were corrected in place and are marked "(second round)".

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
- **Move limit: 10,000 plies**, as suggested in section 6 and decided by you. It is now the
  default of the engine (`--limit` changes it).
- **Second round:** repetition is now exact (a hash match counts only after the positions were
  compared), with no measurable change in speed; the training option
  `--adjudicate-bare-royals` exists and was measured: at a limit of 10,000 it shortens the
  tail only a little; perft 4 is confirmed by Lean, in full; the CMake build and `ctest` pass
  on this machine. See the next section.
- **Third round:** the endings with one royal on each side are solved exactly. Apart from
  captures at hand, only 312 of 30 million positions are decided, all with a 1-square royal on
  a corner square and at most 3 plies long; everything else is a draw, and the perpetual-check
  rule changes none of it. A game at the move limit now counts as a draw for training (R8).
  Perft 4 is in `golden/perft.txt`. See the next section.
- **Readings:** R1 to R4 and R6 of section 7 are accepted, R5 is replaced by the exact
  comparison, R8 is decided. R7 (the adjudication of bare royals) is open and waits for your
  decision; the facts for it are in the next section.

## Third round

After your second review: the bare-royal endings solved exactly (for your decision on R7), the
training value of a game at the move limit (R8), and perft 4 in `golden/`. The adjudication
option and the player were not changed. The spec and the data files were not touched.

### The bare-royal endings, solved exactly

**What was solved.** Every position with exactly one royal on each side and no other piece,
either side to move, by retrograde analysis. Every move comes from the engine's generator
(`generateLegal`), so the table follows the spec, including two rules that matter here: a royal
may move to a square where it can be captured, and promotion.

The analysis runs in passes. Pass 1 marks the positions with a capture at hand. Pass 2 marks
those in which every move leads to a position of pass 1. Pass 3 marks those with a move to a
position of pass 2. Pass 4 finds nothing, and that ends it: what is left is drawn.

**Three kinds of royal, not two.** Your two ways of moving are right, but the Crown prince `CP`
can promote, and that changes results. `KI` and `+CP` move alike and cannot promote: one class
("King-like"). `CP` and `+DE` move alike, but `CP` may promote to `+CP` on any move that starts
or ends in its promotion zone (spec 4; no capture is needed), and `+DE` cannot. So the table
has three classes and nine pairs. The four combinations you asked for are the nine pairs with
`CP` and `+DE` taken together; where the two differ I show both. A unit test checks the two
facts on the generator: `KI` and `+CP` have the same moves in every tested position, and `CP`
has the moves of `+DE` plus a promoting twin of each move that touches the zone.

**The result is short.** 30,209,760 positions. The largest distance is **3 plies**.

| distance | positions | |
| --- | --- | --- |
| 1 | 236,040 | the side to move captures the other royal now |
| 2 | 32 | the side to move must move into a capture |
| 3 | 280 | the side to move forces the capture |
| draw | 29,973,408 (99.22 %) | neither side can force a capture |

There is no forced chase. A royal that is not captured at once and does not stand in a corner
cannot be captured by force at all.

By pair of royals. The numbers are the same for Sente and for Gote as the side to move (the
table has no difference under a half turn of the board with the sides exchanged), so each line
stands for both; the 18 lines by side are in `data/bare_royals.md`.

| royal of the side to move | the other royal | positions | wins in 1 | wins in 3 | loses in 2 | draws |
| --- | --- | --- | --- | --- | --- | --- |
| King-like | King-like | 1,678,320 | 19,460 | 0 | 0 | 1,658,860 |
| King-like | `CP` | 1,678,320 | 19,460 | 48 | 0 | 1,658,812 |
| King-like | `+DE` | 1,678,320 | 19,460 | 48 | 0 | 1,658,812 |
| `CP` | King-like | 1,678,320 | 9,940 | 0 | 8 | 1,668,372 |
| `+DE` | King-like | 1,678,320 | 9,940 | 0 | 8 | 1,668,372 |
| `CP` | `CP` | 1,678,320 | 9,940 | 22 | 0 | 1,668,358 |
| `CP` | `+DE` | 1,678,320 | 9,940 | 22 | 0 | 1,668,358 |
| `+DE` | `CP` | 1,678,320 | 9,940 | 0 | 0 | 1,668,380 |
| `+DE` | `+DE` | 1,678,320 | 9,940 | 0 | 0 | 1,668,380 |

In your four combinations, for either side to move:

- **King-like against King-like**: the side to move wins 19,460 positions, all at once; the
  other side wins none; 1,658,860 draws.
- **King-like to move against Crown-prince-like**: wins 19,508 (19,460 at once, 48 in 3 plies),
  loses none; 1,658,812 draws.
- **Crown-prince-like to move against King-like**: wins 9,940 (all at once: the royals stand
  next to each other), loses 8 in 2 plies; 1,668,372 draws.
- **Crown-prince-like against Crown-prince-like**: the side to move wins 9,940 at once. A `CP`
  to move wins 22 more in 3 plies, by promoting; a `+DE` to move wins no more. The side not to
  move wins none. 1,668,358 or 1,668,380 draws.

**The one pattern, and it needs a corner.** In all 312 positions with a distance of 2 or 3 the
royal that is lost stands on a corner square. An edge is not enough.

- *Lost in 2* (32 positions, 8 per pair of a 1-square royal against a King-like one): the
  1-square royal is on a corner square and the King-like royal is two squares away along one
  edge and one square off it, for example `cp` on 36a and `KI` on 34b or 35c. All three moves
  of the cornered royal end on a square the King attacks, and it cannot capture the King. It
  must move, and is captured.
- *Won in 3* (280 positions): the royal in the corner is already there, and the other side
  moves onto that square. A King-like royal does it from 48 positions per pair, 12 at each
  corner. A `CP` does it from 22: it steps onto the square and promotes with the same move,
  which it can do only at the two corners inside its own promotion zone, 11 at each. This is
  the longest win. Example: Gote's `cp` on 36a, Sente's `KI` on 33a, Sente to move,
  `cp2KI32/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1`:
  `33a34b`, then for example `36a36b`, then `34b36b`. The other two replies, `36a35a` and
  `36a35b`, are captured in the same way.

A King-like royal is lost only where the other side can capture it at once. A 1-square royal
is lost by force only on a corner square.

**Repetition and a forced win.** The winner needs at most three plies, and no position occurs
twice in them, so repetition cannot arise inside a winning line. It can interfere only through
the history of the game before it, and only in one way: the position after the key move would
have to be its fourth occurrence. But in each earlier occurrence the cornered royal had to move
into a capture, so this needs a winner that declined the capture three times. The table gives
the value of a position as such, without history, as endgame tables do; a search that uses it
must still apply the repetition rule to the game it is in.

**The perpetual-check rule and the draws.** It cannot turn a draw of the table into a loss for
either side, and nothing had to be handled specially. The reason is a property I checked on all
29,973,408 drawn positions: **the side to move always has a quiet move (one that does not give
check) that keeps the draw.** Not one position is an exception. So either side can hold every
draw without ever giving check, and a fourfold repetition is then a plain draw for it. The
winning lines do not depend on checks either: the key move is quiet.

The rule does bite a side that chooses to check for ever. That is possible only for a King-like
royal against a 1-square one, from two squares away in a straight line, where the checked royal
cannot hit back (and for a `CP` that promotes into such a square). A user of the table who is
the checking side must therefore pick one of the quiet drawing moves, or watch the repetition
count. In the play-outs below, 2,961 of 18,000 games ended in exactly this way: the attacker
repeated a position with checks only and lost by the rule.

**Checks of the table.**

| check | result |
| --- | --- |
| `tb verify`: every entry against the entries after its moves, with the positions read from SFEN text and the moves made on the board. A win in n must have a move to a loss in n − 1 and none to a shorter loss; a loss in n only moves to wins, the longest n − 1; a draw no move to a loss and at least one to a draw. These conditions determine the table | 30,209,760 positions, 0 failures |
| the same check on a table with 6 entries changed | 22 failures reported |
| symmetry: left-right mirror; half turn with the sides exchanged | 0 differences each |
| all 236,352 decided positions played out with the game rules (`Game`: capture, repetition, perpetual check). The winner plays every move the table calls best, the loser every legal move | 256,020 lines, every one ends with the capture by the right side within the distance; 0 failures |
| 9,000 drawn positions at random, 18,000 games of up to 400 plies against an attacker with three policies (random, checking, approaching). The defender must always have a quiet move that keeps the draw | 5,692,808 plies, 0 failures; 13,123 games reach 400 plies, 1,916 end as a repetition draw, 2,961 with the attacker's loss by its own perpetual check |
| built on 1 thread and on 48 threads | the same file |

All decided positions were played out, not a sample: there are few enough. They give more lines
than positions because a `CP` that captures in its zone may also promote with that move.

**The file.** `engine/data/bare_royals.tkbr`, 30,233,152 bytes: a 64-byte header and one byte
per entry, 0 for a draw and otherwise the distance (odd: the side to move wins). The exact
format is in `README.md`. `BareRoyalTable` (`src/tablebase.h`) loads it and answers
`probe(position, value)`. It is 30 MB, so it is not in the repository; the generator is, and
`taikyoku-engine tb generate` writes the same bytes in 4 s on 48 threads (66 s on one).
`scripts/run_bare_royals.sh` builds, checks and writes the statistics; `ctest` builds and checks
it too (test `bare_royal_table`, 9 s on 64 threads).

### The earlier games, seen through the table

`data/bare_royals_games.md`, by `scripts/bare_royals_games.py`: every game of the three runs that
can have reached such a position was replayed from its seed and followed through the table.

I could not match your number 252 to a set of games. The sets that exist are these, and I
report all of them: 264 positions at which the adjudication option ended a game at the limit of
50,000; 251 games of the flag run at that limit, which I had followed to 1,000,000 plies; and
269 games of the flag run that reach a position with one royal on each side at any time.

- **The 264 positions of the adjudication.** 232 have one royal on each side: **all 232 are
  draws in the table.** The other 32 have two royals on a side (17 + 12 + 3), which the table
  does not cover. In all 32 games a royal is captured later and a covered position is reached,
  and that position is a draw too.
- **The flag run, all 269 games that reach one royal on each side** (the 251, 16 of the 17
  repetition draws, and 2 decided games): the first such position is a draw in all 269. By
  royals: 195 King-like against King-like, 65 King-like against `CP`, 1 against `+DE`, 8 `CP`
  against `CP`. In 267 games no decided position is ever reached, in 25 million plies, and
  the game ends as a repetition draw. In 2 games the random defender walks into the pattern
  thousands of plies later, a `cp` or `+de` onto a corner square with the King near, and
  Sente wins (games 190195 and 56430, 15,369 and 25,581 plies).
- **The run without the flag**: no game reaches one royal on each side.
- **The run without the mate checker** (10,000 games): 339 games reach it. The first such
  position is a draw in 338 and a capture at hand in 1. Random royals then walk next to each
  other: 336 of the 339 pass through a decided position, in each case first a capture at
  hand, and 334 end by capture.

**A correction to what I wrote on R7.** In the second round I wrote that with the flag the
option "cannot change a result in practice", because all 264 games it ended were draws by the
rules. That looked only at the games without a winner. At a limit of 50,000 the option would
also have stopped the two games above as draws, at plies 12,545 and 20,613, and by the rules
Sente won them at plies 15,369 and 25,581. So at that limit it changes 2 results in 200,000. At
the limit of 10,000, which is the run I reported, it changes none: both positions come later.
By the table the option was right in both: the positions were draws, and the wins came from
later mistakes of a random defender.

**What the table says about the option**, for your decision:

- With one royal on each side, "draw" is the exact value except in 236,352 of 30,209,760
  positions (0.78 %): the captures at hand and the 312 corner positions. In the games above,
  every one of the 234 positions with one royal on each side at which the option ends, or
  would end, a game is a draw in the table.
- The ways to make the option exact for these positions are: end the game with the table's
  value (a win where the table has a win), or adjudicate only when the table has a draw and
  play on otherwise, which lasts at most three more plies with best play.
- Positions with two or three royals on a side are not solved. 32 of the 264 positions of the
  adjudication are of this kind. The same method would solve two royals against one
  (1296³ placements per triple of classes instead of 1296²); I have not done it.

### R8: a game at the move limit is a draw for training

`trainingValue(record)` in `src/tools.h` is the value a training interface gets for a finished
game: +1, −1 or 0 for Sente (or for the side asked). A game stopped by the move limit gives 0,
like a draw. The record is unchanged: end reason `move_limit`, winner `none`. An adjudicated
game gives 0 as well. A unit test covers each end of a game.

### Perft 4 in `golden/`

`golden/perft.txt` now has `perft 4 10310258174` and the 282 lines `divide 4 MOVE N`, under a
comment that says how it was confirmed (the C++ engine and Lean, over all 282 first moves).
The block was written by the script itself, after a second full count by Lean: 282 of 282
counts agree again (38 minutes on 64 threads this time). `scripts/make_golden.py`, run again
afterwards, reproduces every file of `golden/` byte for byte and keeps the block.

- `scripts/check_perft4.py --all --golden golden/perft.txt` writes the block, and only if all
  282 counts agree. `scripts/make_golden.py` keeps the block when it writes the file again.
- `taikyoku-engine verify golden/perft.txt 4 64` checks the file to depth 4 in 20 s on 64
  threads. `ctest` keeps to depth 3. The verifier now counts once per depth, in parallel.
- No game is over within the first three plies (none of the 28,435,895 positions after three
  plies lacks a royal), so perft 4 does not depend on decision G7.

### Tests and commits

`ctest`: 8 of 8 tests pass (26 s). `taikyoku-tests`: 9,677,446 checks, no failure.

| commit | change |
| --- | --- |
| `c0c13b2` | `trainingValue`: a game at the move limit is a draw for training (R8) |
| `1401e7c` | perft 4 in `golden/perft.txt`; the verifier counts in parallel; `check_perft4.py --golden`; `make_golden.py` keeps the block |
| `72a79cc` | the bare-royal endgame table: generator, check, `tb` commands, tests, statistics |
| the commit after these | this report and the top-level README |

## Second round

What changed after your review of the first report. One commit per change; the list is at the
end of this section. The spec and the data files were not touched.

### Exact repetition (your decision on R5)

`Game` in `src/game.cpp`:

- For every ply that is neither a capture nor a promotion, the game keeps the position before
  it: its hash, the side to move, whether the move gave check, and the board as a list of
  (square, piece) pairs.
- A capture or a promotion empties this list, because no earlier position can occur again.
  Nothing older is stored, and no search goes back further.
- To count the earlier occurrences of a position, the hash selects the kept positions with the
  same hash, and each of them is compared with the position itself: the side to move, the
  number of pieces, and every piece on its square. Only an equal position counts.
- The same function decides both places where a repetition has a consequence: the end of the
  game (`Game::status`, with the perpetual-check rule evaluated over the confirmed occurrences)
  and the player's test whether a win-in-3 move would be a fourth occurrence
  (`Game::occurrencesAfter`, R1).

Where a hash is used at all, and whether a collision could change anything:

| use | after this round |
| --- | --- |
| repetition, end of the game | exact; the hash only selects candidates |
| the player's fourth-occurrence test (R1) | exact; the same function |
| move list, "moves that lead to the same position are one move" (section 7.5) | exact, as before: the table compares the full key (destination, promotion, captured squares); a hash only picks the slot |
| win-in-1 and win-in-3 search | no hash; the search has no transposition table |
| unit tests of section 7.5 | probabilistic: three checks compare the positions after two moves by their Zobrist hash. This is in the tests only and cannot affect a game |

So no result of a game depends on a hash any more, and no search uses one.

**Tests** (`testExactRepetition`), with a hook that replaces the hash (`Game::HashFn`):

- With a hash that is the same for all positions, and with one that depends on the side to
  move only, two Kings walk through different positions: no repetition is reported, although
  every position has the hash of earlier ones.
- The end-of-game cases (draw, perpetual check by either side, mutual perpetual check) give the
  same result with the real hash and with three colliding hashes.
- After a capture and after a promotion the list of kept positions is empty, the positions
  before it are not counted (`occurrencesAfter` gives 2, 3 and 0 at the expected plies), and the
  repetition draw comes after exactly the 17 plies it must take.
- 40 random shuffling games are played in lock-step with the real hash and the three colliding
  ones: the same state after every ply; 39 of them end by repetition.
- In the random games of the other tests the number of kept positions equals the number of
  plies since the last capture or promotion at every ply.
- The tests do detect the fault: with the comparison of the boards removed they report 42,841
  failures.

**The games did not change.** The first run of the experiment was played with hashes only, so
it is a reference:

- All 200,000 games of the run below have the length and the end of the first run, except the
  150 that the new option stops earlier (`scripts/compare_runs.py`: no other difference).
- The 17 games of the first run that ended as repetition draws, played again: the same ply and
  the same result in all 17.
- The 251 games that I had followed to 1,000,000 plies, played again: all 251 end as a
  repetition draw at the same ply as before (52,158 to 397,389; 28,452,362 plies in all).
- The games of the speed test below (6,400 per variant) have the same length, end and winner
  before and after.

**Speed of self-play: no measurable change.** Same seeds, the binary before the change against
the final one:

| | before | after |
| --- | --- | --- |
| one thread, 60 games without the flag (best of 3) | 367.9 µs per ply | 367.1 µs per ply |
| one thread, 60 games with the flag (best of 3) | 399.1 µs per ply | 399.2 µs per ply |
| 64 threads, 6,400 games without the flag, games per second (repeated runs) | 75.7, 69.1, 66.8, 64.4 | 73.8, 67.8, 66.7, 67.9 |
| 64 threads, 6,400 games with the flag, games per second | 61.6, 55.5, 53.7 | 60.7, 55.8, 56.3 |
| 8 at a time, 24 games followed to their repetition draw (2,470,383 plies, up to 146,756 kept positions) | 20.3 and 19.9 µs per ply | 20.1 and 19.5 µs per ply |

On 64 threads the same binary varies by more than the two binaries differ (the machine gets
slower during a long session). One number points the other way and I cannot explain it away
completely: in the 200,000-game run below, the 199,727 games that are identical to the first
run took 2.9 % more thread time than in the first run (1,064 against 1,034 µs per ply with all
threads busy). The two Lean replays of the 50,000-ply records were running on the same machine
during this run, and the difference grew from 1.5 % in the first eighth of the run to 4.0 % in
the last, which speaks for the machine and against the code. The back-to-back measurements
above show no difference.

Memory: 16 bytes and one 4-byte entry per piece for every kept position. With a full board a
capture comes every few plies and the list stays short. In an endgame of royals only it grows
with the game, at 2 to 4 pieces per position. For the longest game I followed (397,389 plies) the
process needs 28 MB at its peak, against 6 MB for the same game stopped at 10,000 plies.

### Move limit

The default is 10,000 plies (`kDefaultMoveLimit`, `GameOptions::limit`); `--limit` changes it
for `selfplay` and `replay`. `scripts/run_experiment.sh` still passes 50,000 explicitly, so the
published runs can be reproduced. See also R8 in section 7.

### The training option `--adjudicate-bare-royals`

Off by default. With it, a game in which neither side has any piece other than royals ends at
once as a draw: end reason `bare_royals_adjudicated`, winner `draw`. It is checked after the
rules, so a game that the rules have just ended keeps its result. It is not a rule of the spec,
and the name, the help text and the README say so. "Royals" are all royal pieces, not only the
two Kings: 32 of the 264 games that the option ends in the experiment have two royals on at
least one side.

**The run**: the flag variant again, same seeds, 200,000 games, limit 10,000, option on
(`scripts/run_adjudication.sh`; `data/games_avoid_adjudicated.csv`, full output in
`data/summary_adjudicated.md`). The middle column is the first run cut at 10,000 plies, which
is what a run at this limit without the option gives.

| | first run (limit 50,000) | first run cut at 10,000 | with the option (limit 10,000) |
| --- | --- | --- | --- |
| games | 200,000 | 200,000 | 200,000 |
| plies in all | 239,753,024 | 229,293,039 | 228,834,349 |
| mean | 1,198.8 | 1,146.5 | 1,144.2 |
| median | 1,052 | 1,052 | 1,052 |
| 10th / 90th percentile | 388 / 1,966 | 388 / 1,966 | 388 / 1,966 |
| 99th percentile | 3,119 | 3,119 | 3,119 |
| 99.9th percentile | 50,000 | 10,000 | 7,134 |
| maximum | 50,000 | 10,000 | 10,000 |
| all royals captured | 199,732 | 199,727 | 199,727 |
| fourfold repetition, draw | 17 | 0 | 0 |
| only royals left, ended as a draw | | | 150 (0.075 %) |
| move limit reached | 251 (0.126 %) | 273 (0.137 %) | 123 (0.061 %) |
| won by Sente / by Gote | 100,100 / 99,632 | 100,097 / 99,630 | 100,097 / 99,630 |
| win in 1 played / win in 3 played | 199,732 / 199,732 | 199,727 / 199,727 | 199,727 / 199,727 |
| time of the run, 64 threads (see the note on speed above) | 3,677 s | | 3,783 s |

Game by game against the first run: the 199,727 games decided by capture within 10,000 plies
are the same games with the same length and winner; 150 games that would have reached the
limit end earlier as adjudicated draws; 123 reach the limit as before. No other difference.

**How much it shortens the tail: little at this limit.**

- It ends 150 of the 273 games that have no winner at ply 10,000, at plies 3,781 to 9,966
  (median 6,735), and saves 458,690 plies: 0.20 % of the plies of the run. In computing time it
  is far less, a few seconds in 67 hours of thread time, because a ply with only royals on the
  board costs about 7 µs and an average ply about 1,000 µs. For training the plies are the
  better measure, since there every ply costs a network evaluation.
- The other 123 games still reach the limit: 118 of them get down to royals only after ply
  10,000, and 5 are decided by capture after ply 10,000 in the first run.
- The reason is that the long part of such a game is not the endgame of the royals but the
  way down to it. The 268 games of the first run without a winner, played again with the
  option at the limit of 50,000 (`data/games_avoid_undecided_adjudicated.csv`): 264 are down to
  royals only at some ply, and that ply is 3,781 at the earliest, 9,058 in the median and
  44,307 at the latest. Of the other four, three reach 50,000 plies with 3 or 4 pieces, and one
  is a repetition draw at ply 24,166 with 3 pieces.

| limit | games without a winner at the limit | of these, ended earlier by the option | plies saved by the option |
| --- | --- | --- | --- |
| 4,000 | 619 | 2 | 228 |
| 5,000 | 381 | 15 | 7,006 (0.003 %) |
| 10,000 | 273 | 150 | 458,690 (0.20 %) |
| 50,000 | 251 (and 17 repetition draws) | 264 of the 268 | 9,836,661 (4.1 %) |

So with a limit of 4,000 to 5,000, where you plan to start, the option changes almost nothing
for random play, and at 10,000 it removes half of the games at the limit but few plies. It
pays where the limit is high. A rule that shortens this tail would have to act in the phase
before: the 123 games at the limit have a median of 4 pieces left and at most 22. I have not
added or measured such a rule. It would be a second training option and a decision for you;
one candidate is a draw after N plies without a capture or promotion, a number the engine has
already, since it is the length of the list of kept positions.

The option never changed a result here: all 264 games it ended are draws by the rules as well
(the 251 followed to 1,000,000 plies and the repetition draws of the first run). That is a
property of play with the flag; see R7 in section 7 for play without it. (Third round: this
holds for the run at 10,000. At a limit of 50,000 the option would also have stopped two games
that Sente won later; see "Third round".)

Records of this run are in `data/records/` (`adjudicated_shortest.txt`, `adjudicated_median.txt`,
`adjudicated_longest.txt`: 10,000 plies, move limit; `adjudicated_longest-ended.txt`: 9,966
plies, adjudicated). The first two are the same games as `avoid_shortest.txt` and
`avoid_median.txt`.

### Perft 4, checked against Lean

Perft 4 of the initial position is the sum, over the 282 first moves, of perft 3 of the
position after the move. `scripts/check_perft4.py` lets the Lean executable count perft 3 after
a first move (`taikyoku perft FILE 3`) and compares two things: Lean's whole output (perft 1, 2
and 3 of that position and the count below each of its moves) with the engine's output for the
same command, and Lean's perft 3 with the count that the engine printed for that first move in
its own perft 4 run.

**The sample: 13 first moves, all agree.**

| first move | piece | perft 3 after it (Lean) | moves after it | Lean = engine, whole output | = engine's `divide 4` | Lean (s) | engine (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `10z10y` | Pawn | 28,753,851 | 282 | yes | yes | 173 | 2.33 |
| `11y11x` | Go-between | 28,826,862 | 282 | yes | yes | 173 | 2.34 |
| `15y15x` | Dog | 28,439,440 | 282 | yes | yes | 170 | 2.30 |
| `19aa19x` | Lion dog | 36,735,107 | 282 | yes | yes | 220 | 2.43 |
| `19bb16y` | Great master | 33,694,366 | 282 | yes | yes | 205 | 2.33 |
| `12aa12y` | Horned falcon | 33,111,182 | 282 | yes | yes | 199 | 2.29 |
| `19gg19b` | Great general, range capture of 17 pieces | 68,451,170 | 360 | yes | yes | 317 | 2.92 |
| `19gg19g` | Great general, range capture of 12; Gote's Lion on 18h can then move | 50,310,524 | 307 | yes | yes | 272 | 2.51 |
| `32hh9k` | Bishop general, range capture of 9 | 40,254,955 | 276 | yes | yes | 238 | 2.23 |
| `32hh9k+` | the same move with promotion | 36,816,305 | 285 | yes | yes | 219 | 2.41 |
| `31hh31d+` | Rook general, range capture of 18, with promotion | 27,743,640 | 251 | yes | yes | 152 | 2.36 |
| `16gg1r` | Fierce dragon, range capture of 7 | 35,068,329 | 282 | yes | yes | 209 | 2.37 |
| `18gg27x` | Vice general, range capture of 8 | 37,542,681 | 282 | yes | yes | 223 | 2.34 |

- These 13 positions hold 485,748,412 of the 10,310,258,174 nodes of perft 4: 4.71 %.
- **Lean took 152 to 317 s per position**, 2,770 s of processor time in all; with the 13
  processes side by side the check was done after 5.3 minutes. The engine counts perft 3 of
  such a position in 2.3 s on one thread, and the whole of perft 4 in 25.7 s on 64 threads
  (during this check; 21.8 s on the idle machine).
- **There is no Lion move on the first ply**, and no other move with more than one landing.
  The 282 first moves are 30 Pawn, 2 Go-between, 12 Dog, 3 Roaring dog, 3 Lion dog, 2 Horned
  falcon and 2 Great master moves and 228 range captures (Bishop general 64, Rook general 58,
  Great general 44, Fierce dragon 42, Vice general 20), 34 of them with promotion. In place of
  a Lion move I took the range capture `19gg19g`: after it Gote's Lion on 18h has 7 moves,
  captures with two landings among them, so Lion moves are inside the tree that Lean counted.
- Promotions on the first ply exist only as range captures; two are in the sample.

**The whole of perft 4: all 282 first moves agree.** The sample showed that Lean can count
everything in reasonable time, so I ran the script with `--all` afterwards. For each of the 282
first moves Lean's output for perft 3 of the position after it is byte for byte the engine's
output, and Lean's 282 counts are the engine's 282 counts of its perft 4 run. Their sum is
10,310,258,174. So **perft 4 = 10,310,258,174 is confirmed by the Lean model**, not in part
but in full.

Lean time for the full run: 41 minutes from start to end with 64 processes on the 64 threads
(32 cores), while the Lean replays of two long records were also running; 247 to 929 s per
position under that load. From the undisturbed sample (175,000 nodes per second and process)
the whole count is about 16 hours of processor time. The engine needed 56.6 s for perft 4
under the same load.

I did not add perft 4 to `golden/perft.txt`: `golden/` is test data of step 2
(`scripts/make_golden.py`), and whether the number belongs there is your decision. The full
output of the check (282 lines) is not in the repository; `check_perft4.py --all` reproduces
it.

### Comparisons repeated with the final binary

All comparisons of section 1 were run again with the final binary (`engine/build`, built by
CMake from the last code commit).

| compared | input | result |
| --- | --- | --- |
| `golden/` (`taikyoku-engine verify`, the five `golden_*` tests of `ctest`) | all files of `golden/` | no mismatch |
| Lean, `golden` | the 16,546 positions of section 1 | identical; 23,317,963 moves |
| Lean, `strings` | the 1,034 positions of section 1 | identical; 30,390 strings |
| Lean, `game` | the 60 games of section 1 | identical; 51,239 plies |
| Lean, `game` | the 5 shorter records of the first experiment | identical; 10,480 plies |
| Lean, `game` | the 2 long records of the adjudication run (10,000 and 9,966 plies) | identical; 19,966 plies |
| Lean, `game` | the 2 records of about 50,000 plies (`avoid_longest.txt`, `avoid_longest-ended.txt`) | identical; 99,102 plies (Lean: 2 h 51 min and 3 h 36 min on the busy machine) |

The Lean model compares boards for repetition, so the `game` comparisons check the exact
repetition against an independent implementation. `avoid_longest-ended.txt` is the strongest
case: 49,102 plies, the last 30,758 of them with one royal on each side, ended by a fourfold
repetition.

### CMake

CMake 4.2.3 (`/usr/bin/cmake`) with g++ 15.2, on this machine, the final sources, in an empty
build directory (a temporary one; `engine/build` was built the same way earlier in this round):

```sh
cmake -S engine -B engine/build -DCMAKE_BUILD_TYPE=Release
cmake --build engine/build -j
ctest --test-dir engine/build
```

- Configure and build: no error and no warning (`-Wall -Wextra -Wpedantic`), 19 s.
- **`ctest`: 7 of 7 tests passed**, 54 s: `unit` (the 4,272,241 checks), `golden_special`,
  `golden_games`, `golden_sfen`, `golden_perft`, `golden_positions`, `tables_up_to_date`.
  The five `golden_*` tests are the comparison with `golden/` of section 1, so that comparison
  is repeated with the final binary: no mismatch.
- `ctest` also passed after each of the three code commits of this round.
- The binaries used for everything in this section are the ones built by CMake in
  `engine/build`.

### Commits

| commit | change |
| --- | --- |
| `845a44a` | exact repetition, with its tests |
| `f692025` | 10,000 plies as the default move limit |
| `b2bd5e6` | the option `--adjudicate-bare-royals`, with its test, the run script and `compare_runs.py` |
| `afeda1e`, `019d701` | `scripts/check_perft4.py` |
| `faf7513` | results of the adjudication run: `data/summary_adjudicated.md` and four records |
| the commit after these | this report and the READMEs |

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

Second round: all of these comparisons were run a third time with the final binary, and two
more records were added. All are identical; the table is in "Second round".

### Unit tests

`taikyoku-tests`: 9,677,446 checks, no failure (4,190,047 in the first round, 4,272,241 in the
second; the tests of the exact repetition, of the adjudication option, of the training value
and of the royal classes of the endgame table were added). What they cover beyond `golden/`:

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
- **Exact repetition** (second round): positions forced to the same hash are not taken for a
  repetition, and no repetition is counted across a capture or a promotion. See "Second round".
- **Mate checker and player**: section 3 and 4.

### Perft 4

Perft 4 of the initial position is **10,310,258,174** (21.8 s on 64 threads). In the first
round this number was from the engine alone. Second round: the Lean executable has now counted
it as well, as perft 3 after each of the 282 first moves, and every one of the 282 counts
agrees. See "Second round".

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

A separate point, since it is not in the spec: in training, a game with only royals left could
be ended at once as a draw. Second round: this is now the option `--adjudicate-bare-royals`,
and it was measured. What I wrote here in the first round, that it would end 264 of the 268
undecided games thousands of plies earlier, is true at a limit of 50,000 only. At a limit of
10,000 it ends 150 games and saves 0.2 % of the plies, because half of these games are down to
royals only after ply 9,000. The numbers are in "Second round".

## 7. Readings and ambiguities

None of these changes anything that `golden/` or the Lean comparison checks. Each is what the
engine does now; the alternative is given.

Second round: you accepted R1, R2, R3, R4 and R6 as they are. R5 was replaced by an exact
comparison. R7 and R8 are new and came with the two options of the second round.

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
- **R5. Repetition (spec section 6, "positions are compared by the SFEN board field and the
  side to move").** The first version compared 64-bit Zobrist hashes only. **Second round: the
  comparison is exact.** The hash selects the candidates; an earlier position counts as an
  occurrence only if its side to move and its whole board equal the current ones. This holds
  for the end of the game and for the player's check of R1. Details in "Second round".
- **R6. SFEN fields (spec section 7.1).** As in the Lean model: exactly four fields separated by
  single spaces; the third field and the move number are not checked ("for information only").
  `golden/sfen.txt` does not have a case for a wrong third field or move number.

- **R7. Bare royals with a capture at hand (`--adjudicate-bare-royals`, second round).** The
  option ends the game as soon as a position with only royals is on the board, before the side
  to move plays, as you defined it ("ended at once"). It does not look whether that side could
  capture the last royal with its next move. With the flag (`--avoid`), all 264 games without
  a winner that the option ended in the experiment were draws by the rules as well. (Third
  round: I wrote here that it "cannot change a result in practice". That was too strong. At a
  limit of 50,000 it would also have ended 2 games as draws that Sente won later; at the limit
  of 10,000 it changes none. See "Third round", where the positions with one royal on each
  side are solved exactly.) Without the flag it does change results, because there a royal walks into a
  capture sooner or later: 3 of the 200,000 games without the flag reach a position with only
  royals (two on each side) and are won by capture 461 to 3,217 plies later; with the option
  they are draws. So the option fits play that guards its royals, which is what training aims
  at. Alternative for the case of a capture at hand: adjudicate only if the side to move has
  no win in 1.
- **R8. The result at the move limit (second round).** The limit is not a rule of the spec. A
  game that reaches it is reported with end reason `move_limit` and winner `none`, not as a
  draw. Third round, your decision: the records stay so, and in training such a game counts as
  a draw (`trainingValue`). The limit applies to games the engine
  plays (`selfplay`, `replay`, `playGame`). `game`, which replays a given record and is compared
  with Lean, has no limit.

Not done: the option for the special lion rules that the last paragraph of spec section 6
leaves "to step 3". Second round: you confirmed that it is not needed now.

## 8. Notes

- **CMake** (second round): CMake 4.2.3 is now installed, and the build and `ctest` pass with
  it; see "Second round". In the first round I had tested them with CMake 4.5.1 from a
  temporary Python environment. `engine/build.sh` builds the same binaries with the compiler
  alone.
- **Piece tables** are generated by `scripts/gen_tables.py` from the JSON, and the test
  `tables_up_to_date` fails if `src/piece_data.inc` differs from what the script gives.
- **Repository** (second round): the project is now a git repository, published as
  `jh85/taikyokushogi2`. The CSV files with one line per game are not in it (`.gitignore`);
  the summaries and the move records are. The top-level README says how to regenerate the CSVs.
- **Data size**: `engine/data` is 52 MB, of which the three CSV files of 200,000 games are
  17 MB each.
