# The AlphaZero agent

Design: [`../docs/az_design_v0.3.md`](../docs/az_design_v0.3.md). This directory holds Phase 0
of it: what can be measured before any self-play. There is no search and no self-play loop
here yet. What Phase 0 found, with a recommendation: [REPORT.md](REPORT.md).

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

## Python tests

```sh
.venv/bin/python az/python/tests/test_encoder.py     # the two encoders compared
.venv/bin/python az/python/tests/test_model.py       # the move scorer against a per-move loop
.venv/bin/python az/python/tests/test_wire.py        # a request frame packed and unpacked
```

They run on the CPU.

## Source

| file | content |
| --- | --- |
| `src/values.h`, `src/values.cpp` | the piece value table |
| `src/players.h`, `src/players.cpp` | the baseline player, the random players behind one interface, one game between two players |
| `src/encode.h`, `src/encode.cpp` | the encoder |
| `src/samples.h`, `src/samples.cpp` | sample records and their generation from games |
| `src/capi.cpp` | the C interface of the encoder (`libtkaz_c.so`) |
| `src/main.cpp` | `tk-az`: `mobility`, `match`, `samples`, `roottest` |
| `python/tkaz/lib.py` | the encoder and the sample files in Python |
| `python/tkaz/model.py`, `python/tkaz/data.py`, `python/tkaz/gpu.py` | the network, batches and targets from sample files, the one-GPU guard |
| `python/tkaz/wire.py` | the request and reply frames between a worker and the GPU server |
| `python/train_probe.py`, `scripts/run_probes.sh`, `scripts/summarize_probes.py` | the probe runs and their table |
| `python/bench_speed.py`, `python/bench_server.py` | the speed measurements |
| `python/tkaz/reference_encoder.py` | the slow second encoder, for the tests |
| `python/tests/test_encoder.py`, `test_model.py`, `test_wire.py` | the Python tests |
| `scripts/make_best_sets.py` | the baseline player's best moves on the positions of its sample files |
| `scripts/refit_values.py` | piece values refitted on baseline games |
| `tests/test_az.cpp` | unit tests |
| `scripts/make_values.py` | mobility table to piece values |
| `scripts/summarize_games.py` | statistics of a match CSV |
| `scripts/make_samples.sh` | the sample files of Phase 0 |
| `measure/` | the measurements behind the design review |
