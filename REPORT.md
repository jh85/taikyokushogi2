# Taikyoku Shogi specification, revision of 2026-12-07 — Lean 4 verification report (step 2, second pass)

2026-12-07. Checked: `taikyoku_spec_en.md` (with the decisions of §9.5), `taikyoku_pieces.json` (v0.2), `taikyoku_startpos.sfen`.
Lean 4.36.0, no external libraries. The specification and the data were not changed.

## Summary

- **The model follows the revised spec.** Forced promotion is computed from the rule of §4, a repetition with check on both sides is a draw, moves that lead to the same position are one move with a canonical string, and the SFEN reader applies §7.3. The data were regenerated from the new JSON; the script now takes the conventions of the structured move from `notes`.
- **No contradiction was found in the revised text.** The contradiction of the first report (C1) is gone: the squares the rule gives are exactly the table in the JSON, for all 209 codes and both sides, and exactly the list in §4.
- **No property of §9.3 fails any more.** Property 4 now holds. Property 6, as restated, is proved in general. Property 7 still has no general proof; it holds on every sampled position.
- **Three new gaps**, none of them a contradiction. The one to confirm before step 3 relies on it: by the wording of §7.5, a pass is the same move whichever piece makes it (G6). The model, the cross-check and the golden data follow the text as written.
- **Six wording points.**
- **The three added checks pass on every sampled position** (no general proof): every canonical string reads back to its move, every valid string maps to exactly one listed move, and no two listed moves lead to the same position.
- **Cross-check**: the Lean model and an independent Python implementation agree on 780 positions, 1,066,337 moves (string, captured squares, promotion, resulting position) and 34,046 other valid strings, and on everything in `golden/`.
- **`golden/`** holds perft 1 to 3 of the initial position (282, 79,024 and 28,435,895), 976 sampled positions and 40 hand-picked ones with their full move lists, 13 games and 28 SFEN strings for the reader.
- The project builds with no `sorry`, no warnings and no hand-written axioms. Nothing was committed to git.

`taikyoku_pieces.tsv` and the Japanese original are still not in the directory, so neither was compared with anything.

## Findings in the revised text

Each finding names the Lean theorem or the golden record that shows its example.

### Gaps

#### G6. "The same move" reaches across pieces (§7.5, §6 "Passing")

§7.5 says: "Two moves are the same move when they lead to the same position." Taken as written, the moving piece does not matter. Two different pieces lead to the same position in exactly two cases: both pass, or both capture the same pieces and return to their own squares.

- **Example** (`same_move_by_two_pieces`; golden position `lion-two-lions`): Sente `LI` on `10r` and on `12r`, Gote `pa` on `11r`, Sente to move.
  - The two Lions have 14 pass strings between them (`10r10q10r`, `12r13s12r`, …). They are one move, written `10r10q10r`.
  - `10r11r10r` and `12r11r12r` both capture the Pawn and leave both Lions where they were. They are one move, written `10r11r10r`.
- **Consequences**: a position has at most one pass among its legal moves, however many pieces can pass. The canonical string of the pass names whichever piece gives the first string in ASCII order, so it can change when an unrelated piece moves. A generator that works piece by piece must merge these moves across pieces.
- **Size of the effect**: of the 976 sampled positions of `golden/`, 626 have a pass and 335 have at least one move shared by two or more pieces. Counting per piece would give 666 more moves, on a total of 1,343,244. Perft of the initial position, counted per piece (`scripts/g6_stats.py`, Python only): depth 1 is still 282, depth 2 would be 79,025 instead of 79,024, and depth 3 would be 28,444,110 instead of 28,435,895.
- **Options**: (a) keep the text, and add one sentence to §7.5 saying that this includes moves of different pieces; (b) require the same moving piece as well, so that every piece has its own pass. I recommend (a): it is what the text says, and it makes the number of legal moves equal to the number of positions that can follow. The model, `scripts/crosscheck.py` and `golden/` implement (a). Under (b) only the grouping key changes.

#### G7. Perft is not defined where the game ends (§7.5)

"Move counts (perft) count moves in this sense" fixes what one move is. It does not say what is counted below a position in which the game is over, or whether repetition is looked at.

- **Definition used** (`Taikyoku.perft`, `golden/README.md`): perft(p, 0) = 1. For d ≥ 1, perft(p, d) is 0 if either side has no royal, and otherwise the sum of perft over the positions after each legal move. A position without a legal move therefore counts 0, and repetition is ignored.
- **The other choice**: let the side that still has pieces go on moving after its royals are gone. No rule supports it, but a generator that does not test for royals does exactly that.
- The counts in `golden/perft.txt` do not depend on the choice: no royal can be captured in the first two plies from the initial position (`scripts/g6_stats.py`, Python, over all 79,024 sequences), so no position inside the tree of depth 3 is a finished game.
- **Proposed fix**: add the definition above to §7.5 or to the step-3 plan.

#### G8. The position after a game-ending capture cannot be written (§7.3, §6)

§7.3 makes "a position in which either side has no royal" an error. The position after the capture of the last royal is such a position. A reader never needs to load it, but a game record or a test file may want to show it.

- **Example**: Sente `LA` on `5m`, Gote `ki` on `5c` as Gote's only royal. After `5m5c` the board has no Gote royal (`golden/games.txt`, game `royal-capture`, line `final`).
- **Effect on `golden/`**: the result of a game-ending move is printed in SFEN form and marked with a flag; the README says that a reader will refuse it.
- **Options**: (a) leave it, and say in §7.3 that the rule is for readers and that the final position of a finished game is outside it; (b) accept a position in which the side **to move** has no royal and treat it as finished. I recommend (a).

### Wording

| # | Section | Point | Suggested change |
| --- | --- | --- | --- |
| W7 | title, §9.5, JSON `notes.version` | The title still says "v0.1" and "Dec 3, 2026". §9.5 is dated 2026-12-07 and the JSON calls itself v0.2 | Give the document the same version as the data |
| W8 | §7.5 | "First in ASCII order" compares the strings as written, so `10r10q10r` comes before `10r9q10r` although file 9 is before file 10 on the board. An implementation that compares parsed squares picks a different canonical string (`same_move_by_two_pieces`: the pass of a Lion on `10r` is `10r10q10r`) | Add "compared byte by byte as strings" and this example |
| W9 | §4 "Forced promotion" | The rule says "must promote" without saying that the move can promote. On this board it never matters: every square without a move belongs to an unpromoted piece that can promote and lies inside its zone, so every move to it can promote (`p4_only_forced_pieces_are_stuck`, exhaustive) | Optional: add "such a square is always in the promotion zone" |
| W10 | §9.3 item 4 | "The list of forced promotions is complete" is true by definition now that the rule defines forced promotion. What can be checked is that the derived list and the JSON table equal the rule | Restate as "the derived list of §4 and the table in the JSON equal the rule" |
| W11 | §6 "Repetition", last paragraph | "The Free eagle (at most 4 diagonally forward, at most 3 in the other directions)" stands next to "a side can have at most 3 royals". Four royals can be captured only in a position that cannot arise in play (§7.3 lets the reader accept one) | "at most 3; its move could take 4 pieces diagonally forward" |
| W12 | §1, §9.4 | `taikyoku_pieces.tsv` is named as an attached file. It is not in the directory, so I could not check that it carries the changes of v0.2 | Attach it, or drop the reference |

## How the revision settles the earlier findings

| # | Decision (§9.5) | In the model | Checked by |
| --- | --- | --- | --- |
| C1 | Forced promotion by the rule; the list is derived | `mustPromote` asks whether the unpromoted piece, alone on the board, has a move from the destination. No list is used | `j8_ok`: rule = JSON `forced_promotion.squares` for all 209 codes and both sides (native_decide, exhaustive). `d6`: rule sentence and derived list of §4 against the JSON. `c1_chariot_must_promote_in_corner`, `chariot_corner_in_a_game` |
| G1 | Mutual perpetual check is a draw; "gave check" = the opponent is in check after the move | `Status` has no undecided value any more | `g1_mutual_perpetual_check_is_a_draw`, `perpetual_check_loses`; `golden/games.txt` |
| G2 | Kept | Unchanged | `g2_lion_promotion_depends_on_path` |
| G3 | One move per resulting position, canonical string | `legalMoves` lists each move once; `legalMovesRaw` is every valid string; `readMove` accepts every valid string | "The added checks" below |
| G4 | Positions are compared by SFEN board field and side to move | Unchanged (this was the model's reading) | `game_ends_in_draw_by_repetition` |
| G5 | No royal on a side and leading zeros are errors | `loadSfen` rejects both, and an unpromoted piece on any square where the rule forces promotion | `sfen_reader_behaviour`; `golden/sfen.txt` |
| M1 | Lion kinds no longer repeat what `lion: true` includes | The generator reads `lion` as the full lion move | `j4_ok`: move text and structured move agree for all 301 kinds, with no exception |
| M2 | `promotes_to_sfen`, `promoted_notation`, `notes.codes` | Both fields are read and checked against the promotion table | `j2_ok`, `j3_ok`, `j11_notes`; the 30 overlapping codes are still there by design (`j10_namespace_collisions`) |
| M3 | `notes.move_structure`, `notes.board` | `scripts/gen_data.py` takes "99 = unlimited", the order of a leap, the two `special` names and the `gote:` prefix from `notes`, and stops if `notes` does not say them | `j5`, `j11_notes`, `s2` |
| W1–W6 | Text fixed | Passing: any move that returns to its starting square without capturing. A move cut short by the end of the game is the landings made. A range capture of friendly pieces only is legal | `free_eagle_pass_without_adjacent_empty`, `last_royal_capture_and_promotion`, `range_capture_own_pieces_only` (`19gg19y` removes seven Sente pieces and nothing else) |

The forced squares, from the rule (`p4_forced_squares`, `j8_codes`): 362 (piece, square) pairs per side. They are `PA LA IR ST WO OC IT DO` on the 36 squares of the farthest rank, `KN` on the 72 squares of the two farthest ranks, `RH` on one square and `LC` on one square (Sente `1a` and `36a`, Gote `36jj` and `1jj`).

## Status of the properties in §9.3

How each result was established:

- **general**: a proof for all positions, on any board size, with no axioms beyond Lean's standard three.
- **decide**: evaluated by the Lean kernel (`decide +kernel`) over the finite data.
- **native_decide**: evaluated by compiled code. This trusts the Lean compiler.
- **sampled**: `native_decide` over a stated finite set of positions.

| # | Property | Result | How established |
| --- | --- | --- | --- |
| 1 | 36 squares per rank, 402 pieces per side, Gote is Sente rotated by 180° | Holds | native_decide (`p1_initial_setup`) |
| 2 | 209 unique codes; each of the 195 `+XX` notations determines one piece | Holds | native_decide (`p2_notations`, `j1_ok`) |
| 3a | Promotion stops after one step | Holds | general (`p3_promotion_once`) |
| 3b | The move of every promoted piece is defined | Holds | by construction (a promotion is an index into the kind table), and decide: each of the 301 kinds has at least one move (`p3_every_kind_moves`) |
| 4 | Forced promotion is complete: no piece stands unpromoted on a square from which it has no move on an empty board | **Holds** (was false) | Three parts. (i) native_decide, exhaustive over 2 sides × 404 notations × 1296 squares: a piece without a move is unpromoted, can promote and is inside its zone (`p4_only_forced_pieces_are_stuck`). (ii) general: a legal move that can promote and does not is never to a square where promotion is forced (`p4_enforced`). (iii) native_decide: no piece of the initial position is on such a square (`p4_start_not_stuck`), and the SFEN reader refuses one. Parts (i) and (ii) are not joined into one formal statement; (i) shows that every move to such a square can promote, which is the hypothesis of (ii) |
| 5a | The tiers form a total order | Holds | general, trivial: tiers are natural numbers. decide: every tier is at most 4, and tier 4 is exactly the royals (`p5_tier_table`) |
| 5b | Range capture never captures the mover's own royal | Holds, for every move of every piece | general (`p5_own_royal_safe`) |
| 6a | A side never has more than 3 royals | Holds in every position reachable from the initial position | general induction over legal moves (`p6_at_most_three_royals`); the base fact, 3 potential royals per side at the start, by native_decide |
| 6b | A game that ends by capture ends with exactly one side at 0 royals | **Holds** (restated) | general: a side that has a royal before its own move has one after it (`p6_capture_end_one_side_at_zero`, from `p6_mover_keeps_a_royal`). The game stops at the first position in which a side has no royal, so that side is the one that did not move |
| 7 | The move notation determines the result | Holds on every sampled position | sampled: 400 random positions on the real board, 20,000 on a 7×7 board, and the example positions (`p7_notation_random_positions`, `p7_notation_small_board`, `p7_notation_examples`); and on every position of the cross-check and of `golden/`, by Python. decide: a range-capturing kind has no other move along the same line (`range_capture_unambiguous`). **No general proof** |
| 8 | The Free eagle's landing sequences are closed under stopping part-way | Holds for both tables | decide (`p8_fe_prefix_closed`) |
| 9 | Can a position with no legal move occur? | **Yes** | native_decide replay of an explicit 210-ply game (`stalemate_reachable`); the same game is in `golden/games.txt` |
| 10a | A side that loses its royals was in check immediately before | Holds | general (`p10_loser_was_in_check`) |
| 10b | Only lion-move pieces and the Free eagle capture two or more royals in one move | Holds | general (`p10_multi_royal_capture`); the six notations concerned by native_decide (`p10_multi_capturers`) |

Notes on single items:

- **Item 7.** The check runs over every valid string of a position, before moves are merged: two entries with the same string must have the same result, and every string must read back to a move. A general proof needs a lemma, for each of the eight move generators, that the captured squares are a function of the landing squares; I did not write it.
- **Item 8, further.** The two tables have a closed form, checked by native_decide (`p8_fe_closed_form`): diagonally forward, all sequences of steps of 1 to 3 squares with total length at most 4; elsewhere, steps of 1 to 2 squares with total length at most 3.
- **Item 9.** The game was found again with the revised rules by `scripts/find_stalemate_game.py`. Gote's Great general captures every Sente piece except the King, one Lance and two Pawns. Sente then walks to King `1a`, `+LA` `2a`, Pawns `1b` and `2b`, and has no move. The play is cooperative; the result shows only that the "No legal move" rule of §6 can apply.
- **Item 10, further.** A lion move captures at most 2 pieces (general, `lionMoves_captured_le`). A Free eagle sequence lands on at most 4 distinct squares diagonally forward and 3 elsewhere (decide, `p8_fe_max_captures`).
- **Every game ends**: not formalized. The argument is short: there are finitely many positions, so an unending game would repeat one four times.

### The added checks (§7.5)

`legalMovesRaw` produces every valid move string of a position with its result. `legalMoves` keeps one move per resulting position, the canonical one. `readMove` takes any valid string to that move. Moves are grouped by a key computed from the move, not by comparing boards: a move that returns to its starting square without promoting is keyed by the set of squares it captures, and any other move by its start, its end, its promotion flag and the set of squares it captures. That this key is the same exactly when the resulting boards are the same is **not proved in general**. It is what the checks below test, by writing out the board after every move.

| Check | Result | How established |
| --- | --- | --- |
| No two listed moves lead to the same position | Holds on every sampled position | sampled (`canonOk`): the boards after the listed moves, written as SFEN, are pairwise different |
| Every valid string maps to exactly one listed move | Holds on every sampled position | sampled (`canonOk`): the board after any valid move is the board after exactly one listed move, and that move is the one the table assigns to the string. general: every listed move is a valid move (`legalMoves_subset`) |
| The listed move is the canonical one | Holds on every sampled position | sampled (`canonOk`): the listed move has no more landings than any valid move with the same result, and among equals its string is not later |
| Every canonical string parses back to its move, and every valid string is read as its listed move | Holds on every sampled position | sampled (`readerOk`, theorem `reader_maps_every_valid_string_to_its_move`): strings are printed and read again through `readMove` |

Samples of `canonOk` (theorems `canon_random_positions`, `canon_special_positions`, `canon_small_board`, `canon_examples`):

- 110 pseudo-random positions of the real board with pieces of all 404 notations: 80 with up to 60 pieces and 30 with up to 400;
- positions made only of the 56 special pieces (lion move, Free eagle, range capture, hook move, flying slides, Wooden dove, royals, forced promotion): 50 on the real board and 4,000 on a 9×9 board;
- 5,000 pseudo-random positions on a 7×7 board;
- the initial position and the example positions of this report.

Samples of `readerOk`: every string of the 5 example positions and of 150 special-piece positions on a 9×9 board; the first 6 canonical and 6 valid strings of 70 positions of the real board; the first 12 of each in the initial position. The reader generates all moves again for every string, which is why these samples are small.

Python checks the same three properties in a different way, by comparing the boards after every pair of moves that could coincide, on every position of the cross-check and of `golden/` (next section).

Facts from the examples:

- The initial position has 282 legal moves for either side. All 282 valid strings give different positions, so nothing is merged there (`initial_position_facts`).
- A Sente Lion alone on `10l`, next to the zone, has 128 valid strings and 40 moves (`g3_one_move_per_result`). The canonical strings include `10l11l`, `10l10k11l+`, `10l10k10l` and `10l10k10l+`.
- A Lion outside the zone with no piece near it has 88 valid strings and 25 moves (`golden/special.txt`, `lion-open`).

### Document against data

All of these pass, by native_decide unless marked (`Taikyoku/Checks/Data.lean`).

| Check | Content |
| --- | --- |
| `d1`–`d2` | §2: board size, piece counts, kind counts, King squares, and the 12-rank diagram against the SFEN |
| `d3`–`d5` | §3.1 and §3.2: all 301 rows (name, kanji, count, move, promotion) against the JSON, and the per-rank headings of §3.1 |
| `d6` | §4: the rule sentence against JSON `forced_promotion.rule`; the derived list names exactly the pieces the rule forces; the four chariot corners; the 14 non-promoting kinds; the royal promotions |
| `d7` | §5.1: the six range-capturing kinds and the tier of every notation |
| `d8` | §5.2–§5.4: the lion, hook and flying-slide kinds and their directions |
| `d9` | §5.6: both Free eagle tables |
| `d10`, `d_f_names` | §6 royals, §7.2 group sizes and the count of 27 F-names, §7.4 SFEN text against the `.sfen` file |
| `d11` | Prose statements in §5.1, §5.2, §7.2 and the "Adopted" columns of §8 (31 checks, transcribed by hand) |
| `s1`–`s2` | The `.sfen` file, JSON `startpos` and JSON `board` describe the same position |
| `j1`–`j7`, `j9` | The JSON by itself: unique codes, promotions and `promoted_from` are inverse, `promotes_to_sfen` and `promoted_notation`, move text against structured move (`j4_ok`, exact for all 301 kinds), special tables against the kinds |
| `j8` | JSON `forced_promotion`: `squares` equals the rule for every code and both sides; `last_rank` and `last_two_ranks` agree with `squares` |
| `j10`, `j11` | The two code systems overlap as `notes.codes` says (30 `promotes_to` values are the SFEN code of another kind); `notes` carries the conventions the generator needs |
| `handed_pairs_mirror` | §5.7: the nine left/right pairs are mirror images |
| `pawns_stay_on_file`, `pawn_files_distinct` | §6: two Pawns or two Go-betweens of a side never share a file |

## Cross-check and golden data

`scripts/crosscheck.py` implements the rules a second time, in Python, straight from the JSON. It was updated to the revised rules and differs from the Lean model on purpose in the two places that changed most:

- forced promotion is decided by generating the moves of the piece alone on the board, with no shortcut (the Lean model uses a shortcut proved equal, `mobileAlone_eq_fast`);
- "the same move" is decided by comparing the boards two moves produce, not by a key.

For every sampled position the two programs must print the same text: the canonical moves in order, the squares each captures, whether it promotes, whether it ends the game, the position after it, which side is in check, and every other valid string with the canonical string it stands for.

| Run | Positions | Moves | Other valid strings | Differences |
| --- | --- | --- | --- | --- |
| `scripts/crosscheck.py`, default settings (480 positions from 8 random games, 300 random placements) | 780 | 1,066,337 | 34,046 | 0 |
| `golden/positions-*.txt.gz` (476 from 17 random games of 40 to about 1,350 plies, 500 random placements) | 976 | 1,343,244 | not compared | 0 |
| `golden/special.txt` (hand-picked) | 40 | 8,153 | 1,043 | 0 |
| `golden/games.txt` (status after every ply) | 13 games | | | 0 |
| `golden/sfen.txt` (accept or reject) | 28 strings | | | 0 |
| Perft of the initial position, depths 1, 2 and 3 | | 282; 79,024; 28,435,895 | | 0 |

Random placements now put a King of each side on the board, because the reader refuses a position without one. The 976 positions contain every one of the 404 notations for both sides. Of their 1,343,244 moves, 111,282 promote, 199,615 capture and 241 end the game.

Perft 3 took about two minutes in the Lean executable. The Python recount ran separately below each of the 282 first moves and gave the same 282 counts. Depths 1 and 2 are also a Lean theorem (`perft_initial`, native_decide); depth 3 is not part of the build.

`golden/README.md` describes the format. The hand-picked positions cover range capture with and without tiers, the route variants of the Lion and the Free eagle, the Wooden dove, hook moves, flying slides, forced promotion with the four chariot corners, a Lion promoting by its route, check with one and with several royals, and a position without a legal move. The games cover fourfold repetition with each outcome (draw, perpetual check by either side, mutual perpetual check), the end by capture, the 210-ply game to a position without a legal move, and the chariot corner in play. For each hand-picked position I also wrote down strings that must be valid and strings that must not be; `scripts/make_golden.py` stops if either program disagrees with that list.

## What is not proved, and what is trusted

- **Property 7** in general, **termination**, and **the grouping key of §7.5** (that it separates moves exactly when their results differ). All three hold on every sample.
- **`native_decide`** results trust the Lean compiler. The general theorems and the `decide` results do not. The executable that printed `golden/` is the same compiled code.
- **The model is my reading of the spec.** The Python implementation guards against slips, not against a shared misreading: both were written by me from the same text. Neither was compared with Shogitter's engine.
- **Fast boards.** Executed checks use an array copy of the board; the general theorems are about the plain function. The two were compared on samples only (`freeze_agrees`).
- **The extraction script** reads the spec's tables with patterns and stops with an error if one does not match. Its output is checked only against the JSON, not against a second reading of the document.

### Readings the model had to choose

| Point | Model |
| --- | --- |
| Same move (§7.5) | Same resulting position, whichever piece moves (G6) |
| Valid string (§7.5) | Any landing sequence the movement rules allow: a single landing for every move except lion and Free eagle moves, whose landings are all written. A sequence that goes on after capturing the last royal is not valid |
| Canonical order (§7.5) | Fewest landings, then the whole string compared byte by byte (W8) |
| Forced promotion and moves that cannot promote | Promotion is forced only on a move that can promote. On this board the rule never asks for more (W9) |
| First occurrence (§6) | The starting position counts as an occurrence |
| Order of end conditions | No royals, then fourth occurrence, then no legal move. The last two cannot both apply |
| Perft | See G7 |
| Hook move (§5.3) | The corner is an empty square at least one square from the start; it matters only for the Peacock (`peacock_no_turn_at_start`) |
| SFEN reader (§7.1) | Four fields separated by single spaces. The third field and the move number are not looked at |

## What changed from the previous report

- **C1 is resolved.** `mustPromote` is the rule; the derived table is checked against it instead of being the definition. Property 4 changed from false to holds.
- **G1, G3, G4, G5 are decided and implemented**; G2 is confirmed. The status `unspecifiedMutualPerpetual` is gone. `legalMoves` returns canonical moves; the old behaviour (every string) is `legalMovesRaw`.
- **M1, M2, M3 are resolved in the JSON.** The move text and the structured move now agree for all 301 kinds; the earlier exception for the four lion kinds was removed from the check.
- **W1–W6 are fixed in the text.** Property 6b changed from "false as stated" to proved.
- **New in this report**: gaps G6–G8 and wording points W7–W12; the checks for canonical moves; perft; `golden/`.
- **The cross-check compares more**: besides move strings and captured squares, now promotion, the resulting position, check, and the mapping of every valid string to its canonical string.
- **New general theorems**: `forced_promotion_enforced`, `p6_capture_end_one_side_at_zero`, `mover_royalCount_ne_zero`, `hasRawMove_eq`, `legalMoves_subset`.
- **Sample sizes of the old checks are unchanged.** The build takes longer (about 4.5 minutes from clean, 2.5 before), because of the new sampled checks.

## The project

```text
lean-toolchain, lakefile.toml   Lean 4.36.0, no dependencies
Taikyoku/Basic … Start.lean     the executable model: board, pieces, move generation, game, perft
Taikyoku/Generated/             generated from the JSON, the .sfen and the spec; do not edit
Taikyoku/Proofs/                general theorems
Taikyoku/Checks/Data.lean       JSON, SFEN and document against each other
Taikyoku/Checks/Properties.lean §9.3
Taikyoku/Checks/Examples.lean   the positions behind the findings; sampled checks
Taikyoku/Checks/Canonical.lean  the checks for §7.5 and perft 1 and 2
Taikyoku/Checks/Stalemate.lean  the two replayed games
Main.lean                       taikyoku golden | strings | game FILE, taikyoku perft FILE DEPTH
scripts/gen_data.py             writes Taikyoku/Generated/{Pieces,StartPos,SpecDoc}.lean
scripts/crosscheck.py           independent Python implementation, compared with the model
scripts/make_golden.py          writes golden/ from the model, after comparing with Python
scripts/find_stalemate_game.py  builds the 210-ply game (Generated/StalemateGame.lean)
scripts/g6_stats.py             the Python-only numbers quoted under G6 and G7
golden/                         test data for step 3, with README.md
```

To reproduce:

```sh
python3 scripts/gen_data.py     # regenerates the data; the output is identical to what is there
lake build                      # about 4.5 minutes from clean
lake build taikyoku && python3 scripts/crosscheck.py
python3 scripts/make_golden.py --verify-perft3   # rewrites golden/ byte for byte
python3 scripts/g6_stats.py
```
