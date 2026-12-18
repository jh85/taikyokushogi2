# The AlphaZero agent

Design: [`../docs/az_design_v0.3.md`](../docs/az_design_v0.3.md). This directory holds Phase 0
of it (what can be measured before any self-play; what it found is in [REPORT.md](REPORT.md))
and the parts of the system that do not depend on the training method: the search, the worker,
the server, the game records and what the trainer reads from them, and matches. There is no
trainer and no training loop here yet: the method is under review
([`../docs/az_training_v0.1.md`](../docs/az_training_v0.1.md),
[`../docs/az_training_review.md`](../docs/az_training_review.md)).

## Build

```sh
cmake -S az -B az/build -DCMAKE_BUILD_TYPE=Release
cmake --build az/build -j
ctest --test-dir az/build -R az_       # the engine's own tests run from engine/build
```

It builds the engine library from `../engine` with it. Run the programs from the repository
root: the default paths (`az/data/piece_values.tsv`) are relative to it.

## Piece values

`az/data/piece_values.tsv`, provisional. A piece is worth `(1 + m) / (1 + m of the Pawn)`,
where `m` is the number of squares a piece of its kind can move to where it stands, averaged
over the positions of games. Royals are valued apart: a royal while its side has another,
and a side's last royal.

```sh
az/build/tk-az mobility --games 2000 --every 20 --seed 20261208 > az/data/mobility_random.tsv
python3 az/scripts/make_values.py az/data/mobility_random.tsv        # writes az/data/piece_values.tsv
```

### Refit on games of the baseline player

`az/scripts/refit_values.py` fits a logistic regression of the winner of a decided game on the
difference in the number of pieces of every kind, with the weights held near the mobility
values (`az/data/piece_values_refit.tsv`; 134,584 positions of 2,949 games). What it says:

- One scale on the mobility table already predicts the winner with a cross-entropy of 0.496
  (guessing: 0.693); freeing all 299 kinds gains little (0.477).
- The strong pieces stay where mobility put them. Twelve kinds worth more than 3 Pawns move
  by more than a quarter, most of them up (Free king 5.1 to 12.8, Free dream-eater 3.4 to 7.1,
  Rear standard 3.1 to 6.5).
- Five front-line kinds come out at or below zero (Pawn, Stone general, Earth general,
  Fierce eagle, Wind horse). That is not a value: the side that attacks loses these pieces
  while it wins. A regression on results cannot separate the two.
- A second royal is worth 65 Pawns by this regression, against 367 in the table.

The table in use is unchanged. The refit is a second opinion to look at again when there are
self-play games, where the design's order (mobility, baseline games, self-play) ends.

```sh
.venv/bin/python az/scripts/refit_values.py       # needs az/data/samples/baseline_train.bin
```

## The baseline player

A player without a network: one ply, the engine's exact knowledge and the piece values. It
plays a win in 1 or in 3 if there is one; otherwise it scores every legal move by what it
captures and promotes, less what the opponent can then take (the moved piece, another piece
that is under attack, a royal), and plays one of the best at random. The rule is written out
in `src/players.h`. It is the opponent of the milestones M2 and M3 of the design.

```sh
az/build/tk-az match --a baseline --b random --games 200 --seed 101 --csv az/data/games/baseline_vs_random.csv
az/build/tk-az match --a baseline --b avoid --games 200 --seed 102 --csv az/data/games/baseline_vs_avoid.csv
az/build/tk-az match --a baseline --b baseline --games 1000 --seed 20261208 \
    --csv az/data/games/baseline_vs_baseline.csv --records az/data/games/baseline_vs_baseline.records.txt
python3 az/scripts/summarize_games.py az/data/games/*.csv            # az/data/baseline_games.md
```

Players: `random` (uniform, with the mate checker), `avoid` (the same with the engine's
`--avoid`), `nomate` (uniform), `baseline`. Player A has Sente in the odd games. A game is
determined by the seed, the two players and the limit; the number of threads does not change
it. The records are in the format of `taikyoku-engine game` (an SFEN line, one move per line,
a blank line between games), in the order of the CSV. They are not in the repository (20 MB);
the command above writes the same file again.

## The encoder

`src/encode.h` is the one production encoder: a position as the network gets it (design
sections 3 and 5.1), in the mover's frame.

- **Square tokens:** 0 for an empty square, 1 to 404 for the mover's pieces, 405 to 808 for the
  opponent's. `descriptorTable` gives the 239 features of every token: an owner flag, 119
  features of the piece (slides by direction and limit, special slides, 20 leap offsets,
  special moves, tier and status) and the same 119 for the piece it promotes to. They come
  from the engine's own piece tables. 224 movement patterns are told apart, as the design
  counts.
- **Planes**, one byte per square: capture threats, the cheapest piece that gets to a square,
  reach, defences with the cheapest defender (each for both sides), the last move, piece value.
- **26 global features.**
- **The legal move list**, sorted by (returning first, start, end, promotion, emptied squares)
  in the mover's frame, with flags, the royals a move captures, the mover's royals that can be
  captured after it, and the pooled list of emptied squares. A move that returns to its start
  without promoting has no start square (1296).

Tests: a position and its rotated twin give the same bytes; the planes and flags against
their definitions (`tests/test_az.cpp`); and the whole output against a second implementation,
`python/tkaz/reference_encoder.py`, written from the design on top of the independent Python
rules of `scripts/crosscheck.py`:

```sh
.venv/bin/python az/python/tests/test_encoder.py      # 44 positions, 14,291 moves, 40 s
```

For Python the encoder is in `az/build/libtkaz_c.so` (`src/capi.cpp`), loaded with ctypes by
`python/tkaz/lib.py`. It encodes batches of sample records on several threads.

## Samples

A sample is a position of a game with what the game says about it: the result, the plies to
the end, the move played, whether the mover has a win in 3 and with which moves, the change
of material over the next 16 and 64 plies, and whether a royal of either side is captured
within them (`src/samples.h`). The files are fixed-size records (2,730 bytes).

```sh
az/scripts/make_samples.sh       # the files of Phase 0 in az/data/samples/, about 1 GB, 25 minutes on 60 threads
```

## The network and the probe runs

`python/tkaz/model.py` is one class for the three trunk candidates of the design at any size
(R: residual blocks; H: the same with attention after every fourth block; T: transformer), with
the stem, the value and short-horizon heads and the scorer of the legal move list.
`python/train_probe.py` trains one network on the sample files for a fixed time, all probe tasks
together, and scores it on games it has not seen. PyTorch is in `.venv` at the repository root.
Every program that uses the GPU refuses to start unless exactly one is visible.

```sh
.venv/bin/python az/scripts/make_best_sets.py        # once, after make_samples.sh: the policy targets on baseline games
az/scripts/run_probes.sh 20                          # nine runs of 20 minutes each, results in az/data/runs/
python3 az/scripts/summarize_probes.py > az/data/probes.md
```

The runs set `CUDA_VISIBLE_DEVICES=0` themselves. `az/data/runs/` (logs, results, networks) is
not in the repository; the table made from it is [`data/probes.md`](data/probes.md).

## Speed

[`data/speed.md`](data/speed.md): the encoder, the network at several sizes, the path of a
request, and a server process that client threads reach over TCP on loopback with the request
frame of the design (`python/tkaz/wire.py`).

```sh
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0
.venv/bin/python az/python/bench_speed.py > az/data/speed.md        # sections 1 to 4
.venv/bin/python az/python/bench_server.py >> az/data/speed.md      # section 5; the text after its table was added by hand
```

## The root test of the sampled moves

How often would the root test of the design (6.2) fire? `tk-az roottest` draws 16 legal moves on
every position of a sample file and asks whether the opponent then has a win in 3.

```sh
az/build/tk-az roottest --samples az/data/samples/baseline_test.bin      # one row of az/data/root_test.tsv
```

## The search

`src/search.h`: the Gumbel search of the design (6). At the root it samples m moves by Gumbel
noise and prior and halves them over n simulations (16 and 64: 16 moves once, 8 twice, 4 four
times, 2 eight times); below the root the choice is the deterministic one of the method. Values
are win, draw and loss for the side to move. What it knows exactly, without the network:

- the endings of the rules, with the fourth occurrence counted over the game and the path;
- a win when the mover can capture all royals; at the root also a win in 3, claimed only if no
  fourth occurrence can cut it short (the engine's finder does not look at repetition);
- the royal-safety pass: a move that leaves all of the mover's royals capturable gets no prior.
  Two exceptions: a move that completes a fourth occurrence is judged by that rule, and if every
  move loses the position is a loss in 2;
- the root test: a sampled move after which the opponent has a win in 3 is a proven loss and is
  not searched.

A search is a state machine that lists the positions it needs the network for, so that many
games can be stepped together. `n = 0` plays the policy alone. The aids of the training
proposal (a share of the prior for moves the engine can name, a blend of material into the
value, a temperature on the root prior, the move drawn from the improved policy) are parameters,
off by default, and a game record says which were on.

## Self-play and matches

`tk-az play` plays episodes. A worker thread steps several games together and sends what their
searches need to the server in one frame. An episode is a job: a start position with its ply
counters and last move, a horizon, and which agent plays Sente; a job file has one per line
(`src/worker.h`). Without a job file the games start from the initial position.

```sh
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0                 # one GPU only
.venv/bin/python az/python/serve.py --port 47611 --net 0=NET.pt &            # or --random 0=S:R:1, fresh weights
az/build/tk-az play --games 512 --horizon 256 --full-prob 0.25 --server 127.0.0.1:47611 --out DIR/games
.venv/bin/python az/python/serve.py --stop 127.0.0.1:47611
```

Agents (`--a`, `--b`): `net[:ID]` the network with the search, `policy[:ID]` its policy alone,
or an engine player (`baseline`, `random`, `avoid`, `nomate`). The search settings are options
(`--m`, `--n`, `--fast-m`, `--fast-n`, `--full-prob`, `--gumbel`, `--root-test`, the aids), as
are the rule-level move limit and `--bare-royals-end`, which stops an episode when only royals
are left and the bare-royal table of the engine (`--bare-royals-table`) knows the position; the
record then names the winner the table gives. It is a training option, off by default, not a
rule. `--stand-in hash` or `uniform` runs
without a server, for tests and for timing the worker alone.

A match is the same command with `--match` (no noise, every move searched in full, no aids) on
start positions that both sides get with both colours:

```sh
az/build/tk-az jobs --out openings.txt --count 200 --plies 40 --pairs      # positions after 40 plies of random play
az/build/tk-az play --jobs openings.txt --match --a net:1 --b net:0 --server 127.0.0.1:47611 --csv match.csv
az/build/tk-az play --jobs openings.txt --match --a net:0 --b baseline --server 127.0.0.1:47611 --csv match.csv
```

It prints wins, games without a winner and losses of agent a, by colour, and the score with its
95 % interval; the CSV has one row per game.

### The server

`python/serve.py` holds the networks. A worker first says hello: the version of the frames, the
sizes of the encoder and a checksum of the piece values must agree, or it is refused. Networks
have ids; commands on a connection load a checkpoint as a network, drop one, ask for statistics
or stop the server (`python/tkaz/wire.py`). A checkpoint is the file the training scripts write
and is unpickled, so the server listens on the loopback address by default. Measured together
with the worker: [`data/speed.md`](data/speed.md), section 6.

### Game records

A record (`src/records.h`, read in Python by `python/tkaz/records.py`) keeps the job, the
settings of both agents, how the episode ended (the endings of the rules, the move limit, or
that it was cut at its horizon or stopped at bare royals, which are not results), every move,
and for every searched ply three values: the network's, the search's for the move played, and
the search's for the position. Plies searched in full also keep the logits of all legal moves
and the moves the search looked at, from which the trainer rebuilds the improved policy. A cut
episode ends with a search of its last position, so that there is a value to go on from.

For the trainer, `Encoder.replay` gives positions of a record as sample records with labels
(result, plies to the end, a royal captured within two horizons, the fate of the piece on every
square), marking what a cut leaves open; `records.improved_policy` and `records.value_targets`
build the policy target and the lambda-return. Which value, which lambda, which horizons are
arguments: the training method decides them. `Encoder.job_line` turns a position of a record,
with its ply counters and last move, into a job, so that episodes can start from positions of
earlier games.

## Training

The method is [`docs/az_training_v0.3.md`](../docs/az_training_v0.3.md). Everything of a run is
kept under one directory (`az/data/run*/`, not in the repository); `RUN/config.json` holds the
settings of the loop and `RUN/log.txt` what happened.

```sh
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0                 # one GPU only
az/scripts/make_baseline_games.sh RUN/baseline/games                        # stage A: 200,000 games of the baseline, in 20 parts
az/scripts/stage_a_curve.sh RUN                                             # rows of every part; the runs of the learning curve
.venv/bin/python az/python/pretrain.py train --run RUN                      # the pre-training, as long as the held-out loss falls
.venv/bin/python az/python/loop.py baseline --run RUN                       # statistics of the games; the first archive
.venv/bin/python az/python/loop.py reference --run RUN                      # the baseline's own numbers for the tripwires
.venv/bin/python az/python/loop.py exit --run RUN                           # the exit test: four matches and a sample of self-play
.venv/bin/python az/python/loop.py iterate --run RUN --first 1 --last 12    # stage B: self-play, report, training, tripwires
.venv/bin/python az/python/loop.py strength --run RUN --iteration 4         # an early reading: 100 games against the network of stage A; stops below 35 %
.venv/bin/python az/python/loop.py strength --run RUN --iteration 12 --against 4 --games 200 --stop-below 0   # against the network of an earlier iteration
.venv/bin/python az/python/loop.py checkpoint --run RUN --iteration 12      # the checkpoint as it was until 2026-12-13: against the baseline and the network of stage A; the weight of the policy target; two sets of play-outs
.venv/bin/python az/python/checkpoint.py run --run RUN --iteration 24 --previous 12   # the daily checkpoint: 200 games against the network of the previous checkpoint, 50 against the baseline, where the games are won, the weight, finishing; writes az/checkpoints/iter2_0024.md
az/scripts/start_days.sh RUN                                                # days 2 and 3 as one run, detached from the terminal (see below)
.venv/bin/python az/python/loop.py pieces --run RUN --iterations 1-12       # rows, endgame episodes and the archive by the number of pieces (CPU)
```

**A run of more than a day** (`python/days.py`, method 6.4). The series runs as one process
that is started detached and does not need a terminal or a session. It works in periods of two
days, each with its checkpoint, and has no last period:

```
az/scripts/start_days.sh RUN                              # start it, or take it up again after an interruption
.venv/bin/python az/python/days.py status --run RUN       # is it working, on which step and since when, the steps done, its last lines
.venv/bin/python az/python/days.py stop --run RUN         # stop after the step that is running
az/scripts/start_days.sh RUN --again                      # go on after a stop (by a rule, by a failed step or by `stop`), once its cause is dealt with
```

- **To see the state**: `days.py status`. What the run did and decided, line by line with the
  time: `RUN/days/log.txt`. The output of the step that is running: the newest file in
  `RUN/days/steps` (`tail -f` it); the lines of the loop itself are in `RUN/log.txt`, as for any
  iteration. `RUN/days/state.json` holds the decisions (the last checkpoint, the size, a stop and
  its reason). The training of a network of size M writes to `RUN/size/M_00NN.out` and
  `RUN/size/M_00NN/log.txt`. Whether the process lives: `status` says "the run is working" only while the lock
  `RUN/days/lock` is held.
- **To take it up again** after a reboot, a kill or a power cut: `az/scripts/start_days.sh RUN`.
  The next step is found from the files on disk: an iteration that has its report and its
  network is not repeated, one that was cut short starts again from its self-play, and a
  checkpoint or a long training goes on from the parts it has. Starting it twice does no harm:
  the second start finds the lock held and ends.
- **When it stops by itself**: a tripwire of an iteration (T3, T5, T6, T7, T8; T4 is a reported
  number since 2026-12-16; with the bonus for the nearer win also T9, leads lost in self-play among those with a winner,
  and at the checkpoint the leads lost in its match), a checkpoint's match below 45 %, a checkpoint at which the search
  does not finish as often as the baseline on the fixed set of positions (below), the
  early reading at size M below 35 %, or a step that failed. The reason is the
  last line of `RUN/days/log.txt` and in `status`. After a stop it does not start again without
  `--again`.
- The report of a checkpoint is written to `az/checkpoints`, committed and pushed by the run
  itself when the checkpoint is done.
- GPU 0 only: the run sets `CUDA_DEVICE_ORDER` and `CUDA_VISIBLE_DEVICES` for every step.

The plan it follows (decided on 2026-12-16; days 2 and 3 ran under that of 2026-12-14) is in the
head of `python/days.py` and in the method, 6.2, 6.4 and 6.5: 24 iterations at size S or 16 at
size M, the checkpoint, and at a checkpoint at size S under 62.6 % a network of size M that has
to win a match. A series keeps the mix of its iterations and a change of its network in
`RUN/SERIES/schedule.json`.

**Rows** (`python/tkaz/rows.py`). A row is a position with its targets, cut out of a game
record. Of a baseline game: 32 positions, the baseline's best moves as the policy target, the
result of the game as the value target on half of them. Of a self-play episode: every ply
searched in full, with the improved policy, the lambda-return over the search's values (the
value a cut episode ends with is the mean over its last 16 plies), a second return with a short
horizon, the royal labels and the fate of every piece. A block of rows is a directory of arrays
that are read through memory maps.

**The trainer** (`python/tkaz/train.py`). The losses with their weights, the window of blocks
with a weight for each, a loader that encodes batches on threads, the optimiser, and the scores
of a network on rows: against the targets, and against the real results of decided games next
to a predictor that knows material only (every royal at its ordinary value; with the baseline's
higher value for a last royal the side that lost a royal would look ahead).

**The digest and the archive** (`python/tkaz/episodes.py`, `python/tkaz/archive.py`). After
self-play every record is scanned once (`tkaz_scan`): material, pieces, royals and the plies
since the last capture or promotion at every ply, and two audits. The royal audit asks whether
the mover could take a royal for free (afterwards the opponent can take neither the capturing
piece nor a royal) and whether it did, and whether it left a royal to be taken when it could
have kept all. The capture audit scores the moves as the baseline does and asks whether a
capture that wins a Pawn's worth or more over the best quiet move was played. Every eighth
position is a candidate for the archive of start positions, with its phase (middle game, or
endgame once a royal has fallen), the plies since the first royal fell, and its chain: the
source game it descends from. Episodes start from archive entries drawn chain first, endgame
starts by classes of plies since the royal fell with fixed shares; the depth of a chain is
limited, and entries leave after 16 iterations.

**The loop** (`python/loop.py`, with `python/tkaz/selfplay.py` and `python/tkaz/report.py`). An
iteration plans its episodes (full games, openings, middle-game and endgame starts), plays them
while the policy alone plays 200 games against the baseline on the same server, digests the
records, builds the rows, scores the network on them before it has trained on them, measures
the drift of stored values by the age of the rows, trains, and writes `report.json` with the
tripwires of the method. `iterate` stops with exit code 3 when one fires. Every step
leaves a file, so an interrupted command can be given again. `--series NAME` keeps a series of
iterations in its own folder, with its own archive copied from the first one.

The settings that changed after day 1 are in `RUN/config.json` like the others: `gumbel` (the
scale of the noise at the root of self-play, 1/4), `target_scale` (the value weight the policy
target is built with, 1/4; a checkpoint writes the weight of the following iterations to
`SERIES/target_weight.json`), `stage_a` (the pre-training a series starts from) and `exit_plies`.
`python/tkaz/royals.py` counts the free royals that the search decides and reports the network's
prior on the capture at the fixed starts of `RUN/free_starts.json`. These numbers were the
tripwires T2a and T2b until 2026-12-11; they are reported and stop nothing, since the capture is
not the better move by real results ([`REPORT_restart.md`](REPORT_restart.md), section 4).
`python/tkaz/pieces.py` reports the rows, the endgame episodes and the archive's endgame starts of
an iteration by the number of pieces on the board, with the share of each class in episodes that
were cut.

**Games that do not end** (`python/endings.py`, CPU except `near --net`; writes to
`RUN/probe/endings`). `starts` plays the baseline against itself from endgame starts of the
archive, by the number of pieces: the share without a winner at the move limit, and the length.
`positions` takes positions of the baseline's games 8 to 256 plies before their end, and `near`
plays them out by the search of self-play or by the baseline: the share that ends, within which
horizon, and whether the side wins that won the game. The checkpoint calls `near` for its
network and for the network of stage A, and `truth.py search` for the capture of a free royal.
`leads` takes, from the rows of an iteration, the first position of an episode that the search
values at 0.90 or more for a side, and `finish` plays these out four ways (the search or the
baseline as the side ahead, the search or the baseline as the defender): it tells a search that
cannot finish from one that defends longer.

**Where the games of a match are won** (`python/where.py`, CPU): from the records of a match, the
ply at which the first royal falls, which side takes it, how often its taker wins and how long
the game goes on after it.

**The size of the network** (`python/size.py`; writes to `RUN/size`). `train` trains a trunk of
a given size from fresh weights on the rows of a series, as the window mixes them with the rows
of stage A, with the last record files of every iteration held out; `table` sets the held-out
scores side by side; `loaded` measures the server's evaluations a second under the load of a
whole iteration; `match` plays two of the networks against each other. A training that was
interrupted goes on from its last score when the same command is given again, and with
`--keep-best` the network kept is the one with the lowest held-out loss on the way. With
`--as-the-series` the training is the one the series' network has had, in its order: the steps
of stage A on the rows of the baseline's games, then the steps of every iteration on its window.

**Games at the move limit** (`python/limit.py`; writes to `RUN/probe/limit`). `games`: what the
games of a match that reached the move limit are at their end (pieces, royals, the value of both
searches, the last capture), and over all games a lead that holds to the end and how long it
takes to win from it. `play` lets the same two networks play on from the last positions.
`episodes`: the endgame episodes of self-play that are cut, by pieces and by the value at the cut.
`captures`: the positions in which the mover can take a royal, in decided games and in the
others (the prior on the capture, whether the search looks at it, its value against the other
moves, whether it is played, the policy target on it). `roots`: how far apart the search's
values of the root moves are.

**What a checkpoint guards and reports since 2026-12-16** (`python/checkpoint.py`; the method,
6.2 and 6.3). The finishing test (positions the search values at 0.9 or more for a side, the
baseline as the defender, the search and the baseline as the side ahead) is played from new
positions and from the same 400 positions at every checkpoint, those of iteration 12 in
`RUN/probe/endings/finish`. If the search wins within 1,024 plies less often than the baseline
by more than two standard errors on that fixed set, the checkpoint ends with exit code 3 and the
run stops. From the records of its match the checkpoint reports the games at the move limit,
the games with a lead that holds with the plies from the lead to the win, and the positions in
which a royal can be taken (the prior on the capture, whether the search looks at it).

**The bonus for the nearer win in a series** ([`REPORT_restart.md`](REPORT_restart.md), section
20; method 3.4). Off unless the schedule of the series has an entry for it:
`SERIES/schedule.json`, `"near": {"38": {}}` switches it on from iteration 38 with the settings
of the test (`loop.NEAR`), `null` at a later iteration switches it off again. From then on the
loop fits a head over the plies to the end on every network before it plays (`left.py series`;
written next to the network as `net_near.pt` with its numbers in `net_near.json`), self-play
plays with the bonus in the choice of the move, the records keep the nearness of the root moves
(`Game.near` in `tkaz/records.py`), and the checkpoint plays its matches with the bonus on both
sides. The policy target is built without it. It needs binaries built from the current source.

```
CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/left.py series --run RUN --net 36     # the head of one network, by hand
```

**The plies to the end** (`python/left.py`; writes to `RUN/probe/left`), the tests next to the run
([`REPORT_restart.md`](REPORT_restart.md), sections 18 to 20).
`features`, `head`: a linear head on the frozen network over classes of the plies to the end of
the game, from the records of self-play (an episode that was cut counts as a lower bound), with
episodes held out. `games`, `sisters`: what it says along the games of a match and between the
root moves of decided positions, next to the network's own heads for a royal captured within 16
and 64 plies. `net` writes network files that answer with a nearness of the win. `finish` and
`on` play the finishing test (`--defender net`: against the network in place of the baseline) and
the last positions of games at the move limit with the search's bonus for the nearer win (`tk-az play --near-slope S --near-cap C`, off by default; the worker
then asks the server for two more numbers a position). They need a build of the search that has
the option, in a folder of its own while the run works on `az/build`:

```
cmake -S az -B az/build_near -DCMAKE_BUILD_TYPE=Release && cmake --build az/build_near -j 12
TKAZ_BUILD=$PWD/az/build_near CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/python/left.py finish --run RUN --net 36 --set finish_iter2_0036 --arm left
```

**Probes** (`python/probe.py`), for the questions of [`REPORT_day1.md`](REPORT_day1.md). They
change nothing of a run and write to `RUN/probe`. `free` lists the positions of a set of records
in which a royal is free, by who decided the move (the root by rule, or the search), with the
prior and the policy target on the capture. `noise` searches positions again with every sampled
move visited 512 times (`tk-az play --even-visits`) and says how far a value after few visits is
from that. `settings` plays the same starts and the same jobs under a list of search settings.
`match` lets the search of self-play, with its noise, meet the policy alone, the baseline player
or the search of a match (`--b-match`). `target` builds the policy target under other value
weights, from the traces of `noise` and from records, and compares it with the target that
values after 512 visits would give. `threat` sets the real results of the baseline's games next
to the network's values, by the royals of both sides and whether one is under capture. `retrain`
repeats the training of an iteration with one thing changed (no policy loss on self-play rows,
or the policy target at another weight). `starts` writes the fixed starts with a free royal for
the loop. `weight` applies the rule for the weight of the policy target to a network (the
checkpoint calls it). `globals` sets the means of the 26 global inputs in the run's positions
at a free royal next to the baseline's positions of the same classes.

`pretrain.py --royal-sums flat` trains a network that reads the material and hanging sums with
every royal at its ordinary value; it computes them itself, and the encoder is unchanged. Tested
and not adopted ([`REPORT_restart.md`](REPORT_restart.md), section 1).

## Tests

```sh
ctest --test-dir az/build -R az_                     # players and encoder, the search, records and worker
.venv/bin/python az/python/tests/test_encoder.py     # the two encoders compared
.venv/bin/python az/python/tests/test_model.py       # the move scorer against a per-move loop
.venv/bin/python az/python/tests/test_wire.py        # a request frame packed and unpacked
.venv/bin/python az/python/tests/test_records.py     # records read, replayed, targets rebuilt; a match
.venv/bin/python az/python/tests/test_server.py      # server and worker together, with fresh weights
.venv/bin/python az/python/tests/test_train.py       # rows, losses, digest, archive, tripwires
.venv/bin/python az/python/tests/test_left.py        # the plies to the end: classes, the loss with cut episodes, the summaries
```

They run on the CPU.

## Source

| file | content |
| --- | --- |
| `src/values.h`, `src/values.cpp` | the piece value table |
| `src/players.h`, `src/players.cpp` | the baseline player, the random players behind one interface, one game between two players |
| `src/encode.h`, `src/encode.cpp` | the encoder |
| `src/samples.h`, `src/samples.cpp` | sample records and their generation from games |
| `src/search.h`, `src/search.cpp` | the Gumbel search with its exact knowledge |
| `src/records.h`, `src/records.cpp` | game records: writing, reading, replay with labels |
| `src/worker.h`, `src/worker.cpp`, `src/netclient.cpp` | jobs, the worker that steps many games together, its connection to the server |
| `src/audit.h`, `src/audit.cpp` | the scan of a record's plies, with the royal audit and the capture audit |
| `src/capi.cpp` | the C interface for Python (`libtkaz_c.so`): encoder, replay and scan of records, improved policy, the bare-royal table |
| `src/main.cpp` | `tk-az`: `mobility`, `match`, `samples`, `roottest`, `jobs`, `play` |
| `python/tkaz/lib.py` | the encoder and the sample files in Python |
| `python/tkaz/model.py`, `python/tkaz/data.py`, `python/tkaz/gpu.py` | the network, batches and targets from sample files, the one-GPU guard |
| `python/tkaz/wire.py` | the frames between a worker and the server |
| `python/tkaz/server.py`, `python/serve.py` | the server that holds the networks |
| `python/tkaz/records.py` | game records in Python, the policy and value targets |
| `python/tkaz/rows.py` | training rows of baseline games and of self-play episodes, in blocks |
| `python/tkaz/train.py`, `python/pretrain.py` | losses, window, loader, optimiser, scores; the pre-training of stage A and its learning curve |
| `python/tkaz/episodes.py`, `python/tkaz/archive.py` | the digest of an iteration's records; the archive of start positions |
| `python/tkaz/selfplay.py`, `python/tkaz/report.py`, `python/tkaz/royals.py`, `python/tkaz/pieces.py`, `python/loop.py` | server and matches from Python, the plan of an iteration; its report and the tripwires; free royals where the search decides (reported); rows, episodes and archive by the number of pieces; the loop of stage B |
| `python/probe.py`, `python/compare.py` | probes of the search (free royals, the noise of its values, settings, matches of the self-play search, the policy target under another weight); the comparison of value targets on the first records |
| `python/endings.py` | games that do not end: the baseline from endgame starts by the number of pieces; positions near the end of the baseline's games played out by the search of self-play; positions the search calls won, played out by the search and the baseline as the side ahead and as the defender |
| `python/where.py` | where the games of a match are won: the fall of the first royal, who takes it and what follows |
| `python/limit.py` | the games at the move limit and the cut endgame episodes: what they are, and their last positions played on |
| `python/left.py` | the plies to the end as a head on the frozen network, and the test of the search's bonus for the nearer win |
| `python/checkpoint.py` | the checkpoint of a series and its report in `checkpoints/`; the guard on the fixed set of the finishing test |
| `python/days.py`, `scripts/start_days.sh` | days 2 and 3 of a series as one detached run: its steps, its rules for going on and stopping, its state |
| `python/size.py` | the trunk at two sizes from fresh weights on the same rows: held-out scores, the speed through the server, a match |
| `python/truth.py` | what the capture of a free royal is worth by real results: play-outs of the position after the capture and after the best other move, by the baseline and by the search of self-play; the value against real results by class of royals and number of pieces |
| `scripts/make_baseline_games.sh`, `scripts/stage_a_curve.sh` | the baseline games of stage A; their rows and the learning curve |
| `python/train_probe.py`, `scripts/run_probes.sh`, `scripts/summarize_probes.py` | the probe runs and their table |
| `python/bench_speed.py`, `python/bench_server.py` | the speed measurements |
| `python/tkaz/reference_encoder.py` | the slow second encoder, for the tests |
| `python/tests/` | the Python tests |
| `tests/test_az.cpp`, `test_search.cpp`, `test_worker.cpp` | the C++ tests |
| `scripts/make_best_sets.py` | the baseline player's best moves on the positions of its sample files |
| `scripts/refit_values.py` | piece values refitted on baseline games |
| `tests/test_az.cpp` | unit tests |
| `scripts/make_values.py` | mobility table to piece values |
| `scripts/summarize_games.py` | statistics of a match CSV |
| `scripts/make_samples.sh` | the sample files of Phase 0 |
| `measure/` | the measurements behind the design review |
