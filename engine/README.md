# Taikyoku Shogi engine core (C++)

A legal move generator, game-state tracking, a 3-ply mate checker, a random player and the
game-length experiment. C++20, standard library only. Results and open points: [REPORT.md](REPORT.md).

The rules are those of `../taikyoku_spec_en.md` with the decisions of its section 9.5 and the
decisions G6, G7, G8 and "canonical strings in ASCII order". The spec and the data files are
not changed by anything here.

## Build

```sh
cmake -S engine -B engine/build -DCMAKE_BUILD_TYPE=Release
cmake --build engine/build -j
ctest --test-dir engine/build          # unit tests, golden/, the bare-royal table, "tables are up to date"
```

Without CMake: `engine/build.sh` compiles the same sources with the same flags into `engine/build/`.

Tested with g++ 15.2 on Linux. The tests `golden_positions` and `bare_royal_table` need `sh`, the
first also `gzip`; the generator of the piece tables and the scripts need Python 3 (standard
library only).

## Piece tables

`src/piece_data.inc` is generated from `../taikyoku_pieces.json` and `../taikyoku_startpos.sfen`:

```sh
python3 engine/scripts/gen_tables.py            # write src/piece_data.inc
python3 engine/scripts/gen_tables.py --check    # fail if the file is not what the JSON gives
```

The generated file is kept in the source tree so that the build does not need Python.
`cmake --build engine/build --target tables` regenerates it.

## Command line

```
taikyoku-engine golden FILE             legal moves of every SFEN line (format: ../golden/README.md)
taikyoku-engine strings FILE            every other valid move string with its canonical string
taikyoku-engine game FILE               replay games: an SFEN line, one move per line, blank line between games
taikyoku-engine perft FILE DEPTH [T]    perft of the first SFEN line, with the count below every first move; T threads
taikyoku-engine verify FILE|- [DEPTH [T]]
                                        compare a file of ../golden/ with the engine (perft lines up to DEPTH,
                                        default 3, counted on T threads)
taikyoku-engine mate FILE [--slow]      win in 1 / win in 3 of every SFEN line (--slow: also by brute force)
taikyoku-engine bench [FILE]            speed on the initial position and on FILE's positions ("name<TAB>SFEN" or SFEN)
taikyoku-engine genpos [options]        SFENs sampled from random games
taikyoku-engine selfplay [options]      the game-length experiment, CSV output
taikyoku-engine replay GAME_SEED [--avoid] [--no-mate] [--adjudicate-bare-royals] [--limit L]
                                        one game of the experiment with all its moves
taikyoku-engine tb COMMAND FILE ...     the bare-royal endgame table (see below)
```

`golden`, `strings`, `game` and `perft` print exactly what the Lean executable prints for the
same command (`.lake/build/bin/taikyoku`), so the two can be compared with `cmp`.

Check against `golden/`:

```sh
for f in special games sfen perft; do engine/build/taikyoku-engine verify golden/$f.txt; done
gzip -dc golden/positions-*.txt.gz | engine/build/taikyoku-engine verify -
engine/build/taikyoku-engine verify golden/perft.txt 4 64    # with perft 4: 20 s on 64 threads, 9 minutes on one
```

Compare with Lean (after `lake build taikyoku`):

```sh
engine/build/taikyoku-engine genpos --games 70 --every 25 --max-plies 4000 --seed 11 > positions.sfen
python3 engine/scripts/compare_lean.py golden positions.sfen
python3 engine/scripts/compare_lean.py strings positions.sfen
python3 engine/scripts/compare_lean.py game games.txt
python3 engine/scripts/check_perft4.py            # perft 3 after 13 first moves, about 5 minutes
python3 engine/scripts/check_perft4.py --all      # after all 282: the whole of perft 4
```

## The experiment

```sh
engine/scripts/run_experiment.sh [GAMES] [LIMIT] [SEED] [THREADS]    # defaults: 200000 50000 20261207 all cores
```

writes `engine/data/games_plain.csv` and `engine/data/games_avoid.csv` (one line per game),
`engine/data/summary.md` (the statistics, by `scripts/analyze_games.py`) and
`engine/data/records/` (move records of the shortest, median and longest games).

`selfplay` options: `--games N`, `--first K` (number of the first game), `--seed S`, `--threads T`,
`--limit L` (move limit in plies, default 10000), `--avoid` (the optional flag: avoid moves after
which the opponent has a win in 1), `--no-mate` (plain random moves, no mate checker), `--csv FILE`,
and `--adjudicate-bare-royals`.

`--adjudicate-bare-royals` is a training option, not a rule of the specification, and it is off
by default. With it, a game in which neither side has any piece other than royals is ended at
once as a draw (end reason `bare_royals_adjudicated`). By the rules such a game goes on until a
fourfold repetition. `engine/scripts/run_adjudication.sh` runs the flag variant of the experiment
with this option at a limit of 10,000 plies and compares it with the run without it
(`engine/data/summary_adjudicated.md`).

A game stopped by the move limit is recorded with end reason `move_limit` and winner `none`.
For training it is a draw: `trainingValue(record)` in `src/tools.h` returns +1, -1 or 0 for
Sente, and 0 for such a game. The records keep the two apart.

The move limit of the engine is 10,000 plies (`kDefaultMoveLimit`); `selfplay` and `replay` use it
unless `--limit` is given. The experiment script passes its own limit, 50,000 by default, which is
what the published runs used. `game` replays a given record without a limit.

## The bare-royal endgame table

Every position with exactly one royal on each side and no other piece, solved exactly by
retrograde analysis with the engine's own move generator. It is a tool for search and analysis,
like an endgame tablebase. It is not a rule, and the player and the adjudication option do not
use it. Results and what they mean: `REPORT.md`, "Third round"; numbers: `data/bare_royals.md`.

```sh
engine/scripts/run_bare_royals.sh        # all of the below, writes engine/data/bare_royals*.md
taikyoku-engine tb generate FILE         # solve and write the table (4 s on 48 threads, 1 minute on one)
taikyoku-engine tb verify FILE           # check every entry against the entries after its moves
taikyoku-engine tb stats FILE            # the statistics, as Markdown
taikyoku-engine tb playout FILE          # play decided positions and a sample of draws with the game rules
taikyoku-engine tb probe FILE "SFEN"     # the value of one position and a line of best play
taikyoku-engine tb records FILE RECORDS  # follow move records (the format of `game`) through the table
```

The table file is 30,233,152 bytes and is not in the repository (`engine/data/*.tkbr` is
ignored); `tb generate` writes the same bytes every time. Format, all numbers little-endian:

| bytes | content |
| --- | --- |
| 0 to 7 | `TKBRTB01` |
| 8 to 11 | board size, 36 |
| 12 to 15 | number of royal classes, 3 |
| 16 to 19 | largest distance in the table, 3 |
| 20 to 27 | number of entries, 30,233,088 |
| 28 to 35 | FNV-1a (64 bit) of the entries |
| 36 to 63 | zero |
| 64 on | one byte per entry |

Entry number `(((cS * 3 + cG) * 1296 + sS) * 1296 + sG) * 2 + t`: `cS` and `cG` are the class of
Sente's and Gote's royal (0: King-like, `KI` or `+CP`; 1: Crown prince `CP`; 2: promoted Drunk
elephant `+DE`), `sS` and `sG` their squares (rank index times 36 plus file index, in the order
SFEN writes the board: `36a` is 0, `1jj` is 1295), `t` the side to move (0 Sente, 1 Gote).
The byte: 0 draw; an odd `n`: the side to move captures the other royal in `n` plies at the
latest (1: now); an even `n`: the side to move loses its royal in `n` plies; 255: not a position
(both royals on one square). `BareRoyalTable` in `src/tablebase.h` loads the file and answers
`probe(position, value)`.

A game is determined by its game seed, the limit and the flags. The game seed of game number
`k` is `splitmix64(S * 0x9E3779B97F4A7C15 + k)`; it is the `seed` column of the CSV and the
argument of `replay`. The number of threads does not change the games.

CSV columns: `game, seed, avoid_loss, limit, plies, end_reason, winner, win_in_1, win_in_3,
mean_legal_moves, pieces_sente, pieces_gote, seconds, adjudicate_bare_royals`. `end_reason` is one of
`royals_captured`, `repetition_draw`, `perpetual_check_loss`, `mutual_perpetual_check_draw`,
`no_legal_move`, `bare_royals_adjudicated`, `move_limit`; `winner` is `sente`, `gote`, `draw` or `none` (limit reached). `win_in_1` and
`win_in_3` count the moves the mate checker chose in that game.

## Additions for search and encoding

Four interfaces for the AlphaZero agent (`../docs/az_design_v0.2.md`, Phase 0, step 0). They are
new functions and one compile-time option of the generator. `generateLegal` and everything the
programs print are what they were: the outputs of all commands and the comparison with Lean
are byte-identical to those of the engine before the additions.

| interface | what it gives |
| --- | --- |
| `generateLegalFor(pos, side, out, aliases)` | the legal move list of either side, as if it were to move. For the side to move it is `generateLegal` |
| `generateDefences(pos, side, out)` | every pair (`from`, `to`) of pieces of `side` such that `from` could capture on `to` if an enemy Pawn stood there, with the number of pieces a range capture would take on the way |
| `Game::seen(position)` | read-only: how often a position has occurred among the positions of the game that can still occur again, and whether each side gave check with every ply since the oldest of them. A search adds its own path |
| `attackedRoyals(pos, victim, out)`, `RoyalWatch` | the royals of a side that can be captured, one at a time. `RoyalWatch` lists the possible attackers of each royal once and answers the question for the position after any move of that side |

`generateDefences` comes from the generator itself: a sink (the consumer of `genPiece`) that
has a member `friendly(from, to, jumped)` is told every square on which the piece is stopped by
a piece of its own side. Sinks without that member compile to the code they compiled to before.
What "defends" means, and what it does not promise, is written at `Defence` in `src/taikyoku.h`.

Each has a reference by definition in the unit tests: the move list of the position with the
side to move changed; the moves after the square is given to an enemy Pawn; a plain list of
the positions of the game; the captures in the full move lists.

## Source

| file | content |
| --- | --- |
| `src/taikyoku.h` | the API: pieces, position, SFEN, moves, make/unmake, generator, check, game state, mate search, RNG |
| `src/piece_data.inc` | generated piece tables |
| `src/tables.cpp` | per-piece move tables for both sides, promotion zone, forced promotion by rule |
| `src/position.cpp` | position, Zobrist hash, make/unmake, SFEN reader and writer, move strings |
| `src/movegen_impl.h` | the generator of one piece's moves, as a template over the consumer of the moves |
| `src/movegen.cpp` | legal moves with the grouping of section 7.5, canonical strings, check test, perft |
| `src/attacks.cpp` | defences, royals that can be captured one at a time, `RoyalWatch` |
| `src/game.cpp` | end of the game: royals captured, fourfold repetition, no legal move; the repetition query |
| `src/mate.cpp` | win in 1, win in 3 (and a brute-force version for the tests) |
| `src/player.cpp` | the random player, one self-play game |
| `src/selfplay.cpp` | the multi-threaded experiment |
| `src/tablebase.h`, `src/tablebase.cpp` | the bare-royal endgame table: retrograde analysis, check, file, probe |
| `src/tbtool.cpp` | the `tb` commands: statistics, play-outs, probing positions and records |
| `src/blocks.cpp` | text output in the format of `golden/`, and the checker for `golden/` files |
| `src/main.cpp` | command line |
| `tests/test_engine.cpp` | unit tests |
| `scripts/gen_tables.py` | JSON to `piece_data.inc` |
| `scripts/compare_lean.py` | byte-for-byte comparison with the Lean executable |
| `scripts/check_perft4.py` | perft 4 of the initial position against Lean: perft 3 after a sample of first moves, or after all of them |
| `scripts/run_experiment.sh`, `scripts/run_extras.sh`, `scripts/analyze_games.py` | data generation and statistics |
| `scripts/run_bare_royals.sh`, `scripts/bare_royals_games.py` | the bare-royal table, its statistics, and the experiment games seen through it |
| `scripts/run_adjudication.sh`, `scripts/compare_runs.py` | the run with `--adjudicate-bare-royals` and its comparison with the run without |
