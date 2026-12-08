# The AlphaZero agent

Design: [`../docs/az_design_v0.2.md`](../docs/az_design_v0.2.md). This directory holds Phase 0
of it: what can be measured before any self-play. There is no search and no self-play loop
here yet.

## Build

```sh
cmake -S az -B az/build -DCMAKE_BUILD_TYPE=Release
cmake --build az/build -j
ctest --test-dir az/build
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

## Source

| file | content |
| --- | --- |
| `src/values.h`, `src/values.cpp` | the piece value table |
| `src/players.h`, `src/players.cpp` | the baseline player, the random players behind one interface, one game between two players |
| `src/main.cpp` | `tk-az`: `mobility`, `match` |
| `tests/test_az.cpp` | unit tests |
| `scripts/make_values.py` | mobility table to piece values |
| `scripts/summarize_games.py` | statistics of a match CSV |
| `measure/` | the measurements behind the design review |
