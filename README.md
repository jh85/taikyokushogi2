# Taikyoku Shogi (大局将棋): specification, Lean model, golden data, C++ engine core

Taikyoku Shogi is the largest known shogi variant: a 36×36 board, 402 pieces a side, 301 kinds
of piece. This repository holds

- a **rules specification** with machine-readable piece data and the initial position,
- a **Lean 4 model** of the specification that checks it for contradictions and gaps,
- **golden test data** for move generators, printed by the Lean model and confirmed by an
  independent Python implementation (perft 4: by the Lean model and the C++ engine),
- a **C++ engine core**: legal move generator, game-state tracking, a 3-ply mate checker, a
  random player, an experiment that measures game length, and an exact endgame table for
  the positions with only one royal left on each side.

It is groundwork for an AlphaZero-style agent, which is being built in `az/`. Its design is
in `docs/az_design_v0.3.md`; Phase 0 (measurements before any self-play) is done and reported
in `az/REPORT.md`; the search, the self-play worker, the server and the game records exist and
are tested. The training method is `docs/az_training_v0.3.md` (the proposal `az_training_v0.1.md`
with the points of its review, `docs/az_training_review.md`, and what was decided after the first
day of self-play); the trainer, the loop and the
archive of start positions exist and are tested (`az/README.md`, "Training"). Stage A, the
pre-training on 200,000 games of the baseline player, is done and reported in
`az/REPORT_stage_a.md`: the search on the pre-trained network won 198 of 200 games against the
baseline and lost none. Stage B (self-play) stopped in its first iteration at a tripwire: the
search of self-play passes over a royal it can take for nothing. `az/REPORT_day1.md` has what
was found about the cause, other search settings measured in self-play and in matches, and the
policy target under a value weight of its own. Self-play was started again on 2026-12-10 with
less noise at the root and with that weight for the target, and stopped at the same tripwire in
its second iteration. `az/REPORT_restart.md` has the test of the network's material inputs
(they stay as they are) and what the capture of such a royal is worth by real results: in the
baseline's games it is the worse move, and in the agent's own games no better than the move the
search prefers. On 2026-12-11 the tripwire on free royals was therefore withdrawn (the numbers are
still reported) and the series went on to its twelfth iteration without a stop. The search with
the network after iteration 12 scores 70 % against the search with the network of stage A (200
games) and wins all 200 games against the baseline. Games that do not end were measured and
nothing was repaired: endgames on full boards end after the horizon of an episode, and on boards
with fewer than about 20 pieces most games have no winner under any player we have, which the
value head knows (`az/REPORT_restart.md`, sections 8 to 10). Before days 2 and 3 (sections 11 to
15): the network after iteration 12 scores 58 % against the one after iteration 4; the gain is
half in who takes the first royal and half in what follows; the agent's games are long because
its search defends better, not because it cannot finish; and a trunk of size M, trained from
fresh weights on the same rows, beats size S by 63 % at 2.1 times the cost a ply. Days 2 and 3
ran from 2026-12-14 as one detached run at size S under a mix half-way to B2: the network after
iteration 24 scores 66 % against the one after iteration 12, the one after iteration 36 scores
58 % against that and 87 % against the network of stage A (`az/checkpoints`). Since 2026-12-16
the run goes on in periods of two days with a checkpoint each; a network of size M,
trained on the series' own curriculum, won its match against the network of iteration 36
(66.5 % ± 4.0 in 100 games) and the series goes on at size M from iteration 37
(`az/REPORT_restart.md`, section 22). Games get
longer: most games at the move limit are decided by the value and not finished
(`az/REPORT_restart.md`, sections 16 and 17). Since the evening of 2026-12-16 the share of
endgame episodes that end (T4) is reported and stops nothing; a checkpoint stops the run if the
search does not finish as often as the baseline on a fixed set of 400 decided positions, and
reports the games at the move limit. As a remedy a head for the plies to the end of the game is
being tested next to the run, with a bonus in the search for the nearer win: on the records it
carries the signal (section 18), and in play, from 800 positions the search calls won, the search
with the bonus wins within 1,024 plies in 91 % against the baseline as the defender where it won
in 72 % without, in half the plies (section 19). The remaining tests passed on 2026-12-17
(sections 20 and 21), and self-play of the series plays with the bonus in the choice of the move
from iteration 37, by an entry in the schedule of the series; the policy target is without it.
At the checkpoint after iteration 52, the first whose match has the bonus on both sides, the
network scores 81.0 % ± 3.1 against the one after iteration 36; 19 of 100 games are at the
move limit (57 of 200 a checkpoint earlier), the win comes 1,684 plies after the lead in the
median where it took about 2,500, and of the games without a winner 6 are led at the end where
13 to 20 were (`az/checkpoints/iter2_0052.md`; `az/REPORT_restart.md`, section 23). At the
checkpoint after iteration 68 the network scores 86.0 % ± 3.0 against the one after iteration
52, 11 of 100 games are at the move limit and the win comes 1,110 plies after the lead
(`az/checkpoints/iter2_0068.md`; section 24). After iteration 84: 86.0 % ± 3.2 against
the one after iteration 68, 6 of 100 games at the move limit, 597 plies from the lead to the
win (`az/checkpoints/iter2_0084.md`; section 25). How to see the state of the run and how to take it
up again: [`az/README.md`](az/README.md), "A run of more than a day"
(in short: `.venv/bin/python az/python/days.py status --run az/data/run1`, and
`az/scripts/start_days.sh az/data/run1` to start it again).

[jh85/taikyokushogi](https://github.com/jh85/taikyokushogi) (also published as a Rust crate)
is an earlier, unrelated implementation based on English Wikipedia. This repository follows a
different specification, the one in `taikyoku_spec_en.md`.

## Where to start

1. [`taikyoku_spec_en.md`](taikyoku_spec_en.md): the rules. Sections 4 to 7 (promotion, special
   pieces, end of the game, SFEN and move notation) and 9.5 (decisions after the Lean check)
   matter most for an implementation.
2. [`REPORT.md`](REPORT.md): what the Lean check found in the specification.
3. [`engine/REPORT.md`](engine/REPORT.md): the C++ engine. Agreement with the golden data and
   with Lean, speed, the game-length experiment, and the open readings.
4. [`docs/az_design_v0.3.md`](docs/az_design_v0.3.md): the design of the AlphaZero agent,
   with the decisions taken after Phase 0. This copy is the master.
   [`docs/az_design_v0.1.md`](docs/az_design_v0.1.md) is the first proposal,
   [`docs/az_design_review.md`](docs/az_design_review.md) its review with measurements, and
   [`docs/az_design_v0.2.md`](docs/az_design_v0.2.md) the design before Phase 0; they are kept
   for history.
5. [`az/REPORT.md`](az/REPORT.md): Phase 0 of that design. Which trunk, whether the inputs and
   targets carry a signal, speed and projected games per day, and a recommendation.

## Layout

| path | content |
| --- | --- |
| `taikyoku_spec_en.md` | the specification (English translation of the Japanese original) |
| `taikyoku_pieces.json` | piece data: codes, moves in structured form, promotions, tiers, special rules. Read its `notes` first |
| `taikyoku_startpos.sfen` | the initial position |
| `Taikyoku.lean`, `Taikyoku/`, `Main.lean` | the Lean 4 model: executable rules, theorems (`Proofs/`), checks of document and data (`Checks/`), generated data (`Generated/`), and the command-line program |
| `lakefile.toml`, `lean-toolchain`, `lake-manifest.json` | Lean project files (Lean 4.36.0, no dependencies) |
| `scripts/` | `gen_data.py` (JSON and spec to Lean data), `crosscheck.py` (the rules a second time, in Python, compared with Lean), `make_golden.py` (writes `golden/`), and two scripts behind numbers in `REPORT.md` |
| `golden/` | test data for a move generator; format in [`golden/README.md`](golden/README.md) |
| `REPORT.md` | report of the Lean verification |
| `engine/` | the C++ engine core; see [`engine/README.md`](engine/README.md) |
| `engine/REPORT.md` | report of the engine and of the game-length experiment |
| `engine/data/` | results of the experiment: `summary.md`, `summary_nomate.md`, `summary_adjudicated.md`, the move records of a few games in `records/`; and the statistics of the bare-royal endgame table, `bare_royals.md` and `bare_royals_games.md` |
| `docs/` | the design of the AlphaZero agent (`az_design_v0.3.md`, the master), its earlier versions (`az_design_v0.1.md`, `az_design_v0.2.md`) and the review of the first (`az_design_review.md`); the training method (`az_training_v0.3.md`), the version of the first run (`az_training_v0.2.md`), the proposal (`az_training_v0.1.md`) and its review (`az_training_review.md`) |
| `az/` | the agent: Phase 0 (the baseline player, the encoder, the network, the probe runs and speed measurements) the system for self-play (the search, the worker, the server, game records, matches) and the training (rows, trainer, archive, loop); see [`az/README.md`](az/README.md) |
| `az/REPORT.md` | report of Phase 0 |
| `az/REPORT_stage_a.md` | report of stage A of the training: the baseline games, the pre-training, the exit test |
| `az/REPORT_day1.md` | report of day 1 of stage B: the stop at tripwire T2, the noise of the search's values, settings of the search measured in self-play and in matches, the policy target under its own weight, a recommendation |
| `az/REPORT_restart.md` | report of the restart of stage B, written in parts: the test of the network's material inputs first |
| `az/measure/` | measurement programs behind the review, with their results: legal moves per position, cost per position, GPU speed of the proposed layers; see [`az/measure/README.md`](az/measure/README.md) |

## Build and test

### Lean model

Needs [elan](https://github.com/leanprover/elan); the toolchain in `lean-toolchain` is
installed on first use.

```sh
lake build              # the model with all proofs and checks; a failed check is a build error
lake build taikyoku     # the command-line program .lake/build/bin/taikyoku
```

A clean build takes a few minutes. The program prints legal moves, alternative move strings,
game replays and perft counts in the format of `golden/`:

```sh
.lake/build/bin/taikyoku golden FILE        # legal moves of every SFEN line
.lake/build/bin/taikyoku strings FILE       # every other valid move string with its canonical string
.lake/build/bin/taikyoku game FILE          # replay games
.lake/build/bin/taikyoku perft FILE DEPTH
```

Compare the Lean model with the independent Python implementation (Python 3, standard library):

```sh
python3 scripts/crosscheck.py     # after `lake build taikyoku`
```

### C++ engine

C++20 and CMake, no other dependencies.

```sh
cmake -S engine -B engine/build -DCMAKE_BUILD_TYPE=Release
cmake --build engine/build -j
ctest --test-dir engine/build     # unit tests, the golden data, and "piece tables are up to date"
```

Without CMake, `engine/build.sh` compiles the same sources. Commands of the program, the
comparison with Lean and the experiment are described in [`engine/README.md`](engine/README.md).

## Data that is not in the repository

The raw per-game CSV files of the game-length experiment (`engine/data/games_*.csv`, 17 MB for
each run of 200,000 games) are not in the repository. Their statistics are in
`engine/data/summary.md` and `engine/data/summary_nomate.md`. The games are determined by their
seeds, so the files can be produced again:

```sh
engine/scripts/run_experiment.sh 200000 50000 20261207   # games, move limit, base seed
engine/scripts/run_extras.sh 10000 20261207
engine/scripts/run_adjudication.sh 200000 10000 20261207
```

The first command writes `games_plain.csv` and `games_avoid.csv`, the summary and the move
records (about two hours on 64 threads); the second writes `games_avoid_limit_1000000.csv` and
`games_nomate.csv`; the third writes `games_avoid_adjudicated.csv`,
`games_avoid_undecided_adjudicated.csv` and `summary_adjudicated.md` (about one hour; it reads
`games_avoid.csv` for the comparison). Every column except `seconds` comes out the same. One game can be replayed
from the `seed` and `limit` columns of its line:
`engine/build/taikyoku-engine replay SEED --limit LIMIT [--avoid]`.

The bare-royal endgame table (`engine/data/bare_royals.tkbr`, 30 MB) is not in the repository
either. `engine/scripts/run_bare_royals.sh` builds it in a few seconds, checks it, and writes
`bare_royals.md` and, if the CSV files are there, `bare_royals_games.md`.

## License

MIT, see [LICENSE](LICENSE).

## NOTICE

The piece data (`taikyoku_pieces.json` and what is generated from it) was extracted from the
following sources, both under the MIT License:

- [haitaka-variants](https://github.com/na2hiro/haitaka-variants), Copyright (c) 2025 Hans Geuns-Meyer
- [taikyoku-shogi.github.io](https://github.com/taikyoku-shogi/taikyoku-shogi.github.io), Copyright (c) 2025 taikyoku-shogi

The specification lists all sources that were read and what was taken from each (section 1,
"Sources").
