# Golden data for a Taikyoku Shogi move generator

Test data for step 3 (the C++ engine), for the rules of `taikyoku_spec_en.md` as revised on 2026-12-07 (section 9.5) and `taikyoku_pieces.json` v0.2.

Every expected value was printed by the Lean model (`lake exe taikyoku`) and compared, line by line, with an independent Python implementation of the rules (`scripts/crosscheck.py`). A file is written only if the two agree on all of it. `scripts/make_golden.py` regenerates the directory; its output is deterministic.

## Files

| File | Content |
| --- | --- |
| `perft.txt` | Perft of the initial position, Sente to move, depths 1 to 4, with the count below every first move at depths 3 and 4 |
| `special.txt` | 40 hand-picked positions, one or more for every special rule, with all legal moves, all other valid move strings, and some strings that must be refused |
| `positions-games-NN.txt.gz` | 476 positions from 17 pseudo-random games, with all legal moves: four games each of 40, 120 and 300 plies, three of 700, and two that ended by royal capture after about 1,150 and 1,350 plies |
| `positions-random-NN.txt.gz` | 500 positions of randomly placed pieces, with all legal moves |
| `games.txt` | 13 games for the end of the game: repetition with each outcome, royal capture, no legal move, forced promotion in play |
| `sfen.txt` | 28 SFEN strings that a reader must accept or reject |

The `.gz` files are plain text compressed with gzip, 25 positions to a file: 20 MB in all, 1.3 GB when unpacked (the board after every move is written out). Read them as a stream, for example `gzip -dc golden/positions-*.txt.gz | ./your_test`.

## Conventions

- Text, ASCII, one record per line, fields separated by single spaces. Lines that start with `#` and empty lines carry no data.
- Squares, SFEN and move strings are those of spec section 7. An SFEN has four fields: board, side to move (`b` Sente, `w` Gote), `-`, move number.
- **A move** is a move in the sense of spec 7.5: moves that lead to the same position are one move, and it is written with its canonical string (fewest landings, then first in ASCII order). ASCII order compares the strings byte by byte, so `10r10q10r` comes before `10r9q10r`.
- Two things follow from 7.5 that are easy to miss. A pass (a move that returns to its starting square without capturing) is the same move whichever piece makes it, so a position has at most one pass among its legal moves. And two pieces that capture the same piece and return to their own squares make the same move. The position `lion-two-lions` in `special.txt` shows both.
- Flags are `0` or `1`.

## Position blocks: `special.txt`, `positions-*.txt.gz`

```text
position <id>
title <text>                                    special.txt only
sfen <SFEN>
check <sente> <gote>
moves <n>
<move> <promotes> <captured> <ends> <SFEN after>      n lines
aliases <n>                                     special.txt only
alias <string> <move>                           n lines
rejects <n>                                     special.txt only
reject <string>                                 n lines
end
```

- `check`: whether Sente, and whether Gote, is in check in this position (spec 6: the opponent could capture all of that side's royals with one move).
- The move lines are **all** legal moves of the side to move, each once, sorted in ASCII order of the move string. `moves 0` means that the side to move has no legal move and loses.
- `<promotes>`: the move promotes (the string ends in `+`).
- `<captured>`: the squares the move empties other than its starting square, separated by commas, sorted in ASCII order of the square names, or `-` if it captures nothing. A range capture lists every piece it jumps, friendly pieces included.
- `<ends>`: `1` if the move captures the opponent's last royal, which ends the game.
- `<SFEN after>`: the position after the move, with the other side to move and the move number raised by one. **When `<ends>` is `1` this is not a valid SFEN**: a side has no royal, which spec 7.3 makes an error for a reader. Compare it as text, or compare the board only.
- `alias`: a valid move string that is not canonical, followed by the canonical string of the move it denotes. `aliases` lists every such string of the position. A reader of moves must accept each of them and take it for that move.
- `reject`: a string that is not a move in this position. These are examples chosen by hand, not a complete list.

Position ids: `gameGG-plyNNNN` is the position before ply `NNNN` of game `GG`. `random-all-PPP-KK` is a placement of up to `PPP` pieces drawn from all 404 notations (209 unpromoted, 195 promoted) for either side on random squares, plus one King each. `random-special-PPP-KK` is the same with pieces drawn from the special pieces only (lion move, Free eagle, range capture, hook move, flying slides, Wooden dove, royals, and the pieces with forced promotion). No placement has an unpromoted piece on a square where promotion is forced.

Together the 976 sampled positions contain every one of the 404 notations for both sides. Of their 1,343,244 moves, 111,282 promote, 199,615 capture and 241 end the game.

### What `special.txt` covers

| Rule | Positions |
| --- | --- |
| Range capture with and without tiers (5.1) | `range-empty`, `range-jump`, `range-equal-tier`, `range-vice-general`, `range-tier-1`, `range-friendly-only`, `range-promoted-tiers` |
| Lion move and its route variants (5.2, 7.5) | `lion-open`, `lion-captures`, `lion-two-lions`, `lion-kinds`, `lion-blocked` |
| A Lion promoting by its route (4) | `lion-zone-edge` |
| Free eagle and its route variants (5.6) | `eagle-open`, `eagle-captures`, `eagle-pass`, `eagle-gote` |
| Capturing several royals, and a move cut short by the end of the game (6) | `lion-two-royals`, `lion-last-royal`, `eagle-three-royals`, `last-royal` |
| Wooden dove (5.5) | `dove-sente`, `dove-gote` |
| Hook moves (5.3) | `hook-open`, `hook-blocked`, `hook-diagonal`, `hook-peacock`, `hook-promotion` |
| Flying slides (5.4) | `fly-unlimited`, `fly-three` |
| Forced promotion, the chariot corners, the promotion zone (4) | `forced-sente`, `forced-gote`, `forced-chariot-sente`, `forced-chariot-gote`, `promotion-zone` |
| Check, and no legal move (6) | `check-ignored`, `check-two-royals`, `check-one-of-two`, `no-legal-move` |
| The initial position | `initial` |

Unless a position needs something else, a Sente King stands on `19jj` and a Gote King on `18a`.

## `games.txt`

```text
game <id>
title <text>
start <SFEN>
status <status>
ply <k> <string> <move> <gave check> <status>
ply <k> <string> illegal
ply <k> <string> game_over
final <SFEN>
end
```

- `status` after `start` is the state of the game before the first move. The game history starts there: the starting position is its first occurrence.
- `ply`: `<string>` is the move as it is written in the game; `<move>` is the canonical string of the same move (they differ when the game uses another valid string). `<gave check>` says whether the opponent is in check after the move. `<status>` is the state of the game after it.
- `illegal`: the string is not a move in the position reached. `game_over`: the game had already ended. Either line is the last ply of its game.
- `final`: the last position. After a royal capture it has a side without a royal and is not a valid SFEN (see above).

`<status>` is one of

```text
ongoing
draw repetition
sente_wins royals_captured      gote_wins royals_captured
sente_wins no_legal_move        gote_wins no_legal_move
sente_wins perpetual_check      gote_wins perpetual_check
```

Rules applied (spec 6): a side without royals has lost. Otherwise, when the position (board field of the SFEN and side to move) occurs for the fourth time, the game is a draw, unless exactly one side gave check with every one of its moves between the first and the fourth occurrence, in which case that side loses; if both did, it is a draw. Otherwise, a side to move without a legal move loses.

| Game | Shows |
| --- | --- |
| `repetition-draw` | Fourfold repetition from the initial position, no checks: draw |
| `perpetual-check-by-sente`, `perpetual-check-by-gote` | One side checks with every move (by passing): that side loses |
| `mutual-perpetual-check` | Both sides check with every move: draw |
| `check-on-some-moves` | A side checks with only some of its moves: draw |
| `repetition-with-aliases` | The same pass written with different valid strings counts as the same move and the same position |
| `royal-capture`, `two-royals-in-one-move`, `one-royal-left` | End of the game by capture, and a game that continues after one of two royals is lost |
| `no-legal-move` | 210 plies from the initial position to a position without a legal move |
| `chariot-corner`, `chariot-corner-illegal` | A Right chariot reaches `1a` in a game: `1aa1a+` is a move, `1aa1a` is not |
| `lion-routes` | A Lion promotes by its route and by a pass |

## `perft.txt`

```text
sfen <SFEN>
perft <depth> <count>
divide <depth> <move> <count>
```

`perft <d> <n>`: the initial position has `n` sequences of `d` legal moves. `divide <d> <move> <n>`: `n` of the sequences of length `d` begin with `<move>`; these lines are given for depths 3 and 4, and for each depth they add up to its count. Lines that begin with `#` are comments.

Definition used: perft(position, 0) = 1. For d ≥ 1, perft(position, d) is 0 if either side has no royal (the game is over), and otherwise the sum of perft(position after m, d − 1) over the legal moves m of the position, each move counted once in the sense of spec 7.5. Repetition is not looked at.

| Depth | Count | Checked by |
| --- | --- | --- |
| 1 | 282 | Lean and Python |
| 2 | 79,024 | Lean and Python |
| 3 | 28,435,895 | Lean and Python |
| 4 | 10,310,258,174 | The C++ engine and Lean, over all 282 first moves; not Python |

Depth 4 was added on 2026-12-08. The C++ engine (`engine/`) counted perft 4 with the count below every first move. The Lean executable counted perft 3 of the position after each of the 282 first moves, one process per move. The 282 pairs of counts agree, and they are the `divide 4` lines. `engine/scripts/check_perft4.py --all --golden golden/perft.txt` repeats the comparison and writes the block (Lean needs about 40 minutes on 64 threads); `scripts/make_golden.py` keeps the block when it writes the file again. No game is over within the first three plies from the initial position (none of the 28,435,895 positions after three plies lacks a royal), so the count does not depend on how an ended game is treated (decision G7).

## `sfen.txt`

```text
# <what the line tests>
accept <SFEN>
reject <SFEN>
```

A reader must load the `accept` lines and refuse the `reject` lines (spec 7.1, 7.3): wrong number of ranks or squares, unknown code, `+` on a kind that cannot promote, an unpromoted piece on a square where promotion is forced, a side without a royal, a leading zero in a count of empty squares. Positions that cannot arise in play for other reasons are accepted.

## Regenerating

```sh
lake build taikyoku
python3 scripts/make_golden.py                  # about 4 minutes on 32 cores
python3 scripts/make_golden.py --verify-perft3  # also recounts perft 3 in Python
```
