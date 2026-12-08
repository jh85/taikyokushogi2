/-
Concrete positions and games for the rules that the revision of 2026-12-07
decided (spec §9.5), each checked by running the model (`native_decide`), and
the sampled checks of the move notation (spec §9.3, seventh item).
-/
import Taikyoku.Checks.Properties

namespace Taikyoku.Check
open Taikyoku Gen

/-! ## Building positions -/

/-- A piece from an SFEN token: `KI`, `ki`, `+LI`, … -/
def tokenPiece? (tok : String) : Option Piece :=
  let cs := tok.toList
  let (prom, body) := match cs with
    | '+' :: rest => (true, rest)
    | _ => (false, cs)
  let sd : Side := if body.all Char.isUpper then .sente else .gote
  (Code.ofSfen? (String.ofList (body.map Char.toUpper))).bind fun c =>
    let p : Piece := ⟨sd, c, prom⟩
    if p.wellFormed then some p else none

/-- A position from (square, token) pairs; `none` if a square or a token is bad. -/
def mkPosition (turn : Side) (l : List (String × String)) : Option Position :=
  (l.mapM fun (sq, tok) => do
    let s ← Sq.parse? sq
    let p ← tokenPiece? tok
    pure (s, p)).map fun ps => ⟨(Board.ofList ps).freeze .std, turn⟩

/-- Is the move string a legal move (denoting exactly one move)? -/
def isLegal (pos : Position) (s : String) : Bool := (movesOfString .std pos s).length == 1

/-- The position after a move string; the position itself if the string is not a legal move. -/
def after (pos : Position) (s : String) : Position :=
  match movesOfString .std pos s with
  | [m] => pos.play .std m
  | _ => pos

/-- Does the piece on `sq` have any move? -/
def hasMoveFrom (pos : Position) (sq : String) : Bool :=
  match Sq.parse? sq with
  | none => false
  | some s => (legalMoves .std pos).any fun m => m.src == s

def tokenAt (pos : Position) (sq : String) : Option String :=
  (Sq.parse? sq).bind fun s => (pos.board s).map (·.sfenToken)

/-- The canonical string of the move a string denotes (§7.5). -/
def canonicalString (pos : Position) (s : String) : Option String :=
  (readMove .std pos s).map (·.toString)

/-! ## C1 (decided). The chariots must promote in their corner (§4) -/

/-- Sente's Right chariot on `1b`; Kings far away. -/
def posC1 : Option Position :=
  mkPosition .sente [("1b", "RH"), ("19jj", "KI"), ("18a", "ki")]

/-- (native_decide) `1b1a` without promotion is no longer a move; `1b1a+` is.
One square to the left nothing is forced: from `2b`, both `2b2a` and `2b2a+`
are moves. Sente's Right chariot starts on file 1 (`1aa`). -/
theorem c1_chariot_must_promote_in_corner :
    (posC1.map fun pos => [isLegal pos "1b1a", isLegal pos "1b1a+"]) = some [false, true]
    ∧ ((mkPosition .sente [("2b", "RH"), ("19jj", "KI"), ("18a", "ki")]).map fun pos =>
        [isLegal pos "2b2a", isLegal pos "2b2a+"]) = some [true, true]
    ∧ ((mkPosition .gote [("36ii", "rh"), ("1ii", "lc"), ("19jj", "KI"), ("18a", "ki")]).map fun pos =>
        [isLegal pos "36ii36jj", isLegal pos "36ii36jj+", isLegal pos "1ii1jj", isLegal pos "1ii1jj+"])
        = some [false, true, false, true]
    ∧ tokenAt startPositionFast "1aa" = some "RH"
    ∧ tokenAt startPositionFast "36aa" = some "LC" := by native_decide

/-! ## §5.1: the example in the text, and range capture of friendly pieces -/

/-- (native_decide) §5.1: "In the initial position Sente's Great general can
advance along file 19 as far as `19b`, but cannot land on `19a`". Confirmed.
The move to `19b` removes 17 pieces: 7 of Sente's own and 10 of Gote's. -/
theorem range_capture_example :
    tokenAt startPositionFast "19gg" = some "GG"
    ∧ tokenAt startPositionFast "19a" = some "cp"
    ∧ isLegal startPositionFast "19gg19b" = true
    ∧ isLegal startPositionFast "19gg19a" = false
    ∧ ((movesOfString .std startPositionFast "19gg19b").map fun m =>
        ((m.captured.filter fun q => (startBoard q).map (·.side) == some .sente).length,
         (m.captured.filter fun q => (startBoard q).map (·.side) == some .gote).length)) = [(7, 10)] := by
  native_decide

/-- (native_decide) W-range. `19gg19y` is a legal first move that captures seven
pieces, all of them Sente's own, and no enemy piece. -/
theorem range_capture_own_pieces_only :
    ((movesOfString .std startPositionFast "19gg19y").map fun m =>
      (m.captured.length, m.captured.all fun q => (startBoard q).map (·.side) == some .sente)) = [(7, true)] := by
  native_decide

/-- (native_decide) The initial position: 282 legal moves for Sente, all with
different results (no route variants are possible yet); if Gote were to move,
also 282 (the 180-degree rule); neither side is in check. -/
theorem initial_position_facts :
    (legalMoves .std startPositionFast).length = 282
    ∧ (legalMovesRaw .std startPositionFast).eraseDups.length = 282
    ∧ (legalMoves .std ⟨startPositionFast.board, .gote⟩).length = 282
    ∧ inCheck .std startPositionFast.board .sente = false
    ∧ inCheck .std startPositionFast.board .gote = false := by native_decide

/-! ## G1 (decided). Repetition with check (§6 "Repetition") -/

/-- Each side has one King, and a Lion two squares from the enemy King. -/
def posG1 : Option Position :=
  mkPosition .sente [("19jj", "KI"), ("18c", "LI"), ("18a", "ki"), ("19hh", "li")]

/-- (native_decide) Both players pass with their Lions three times each. Every
one of these moves leaves the opponent in check (a pass that keeps a check
counts), the position occurs for the fourth time, and the game is a draw. -/
theorem g1_mutual_perpetual_check_is_a_draw :
    (posG1.bind fun pos =>
      ((GameState.start pos).playStrings .std
        ["18c17c18c", "19hh18hh19hh", "18c17c18c", "19hh18hh19hh", "18c17c18c", "19hh18hh19hh"]).map
        fun st => (st.status .std, st.history.all (·.gaveCheck), st.earlierOccurrences .std))
      = some (.draw, true, 3) := by native_decide

/-- Only Sente's Lion is near a King; Gote's Lion is far from Sente's. -/
def posPerpetual : Option Position :=
  mkPosition .sente [("19jj", "KI"), ("18c", "LI"), ("18a", "ki"), ("5t", "li")]

/-- (native_decide) The same with a Gote Lion that gives no check: every move
of Sente gave check and none of Gote's did, so Sente, the side giving check,
loses at the fourth occurrence. -/
theorem perpetual_check_loses :
    (posPerpetual.bind fun pos =>
      ((GameState.start pos).playStrings .std
        ["18c17c18c", "5t5s5t", "18c17c18c", "5t5s5t", "18c17c18c", "5t5s5t"]).map
        fun st => (st.status .std, st.history.map (·.gaveCheck), st.earlierOccurrences .std))
      = some (.won .gote .perpetualCheck, [false, true, false, true, false, true], 3) := by native_decide

/-! ## 9.3-6, second half: a game can end without a side at 0 royals -/

/-- (native_decide) From the initial position, both sides move a Go-between
forward and back three times. The initial position occurs for the fourth time
and the game is a draw, with all royals on the board. -/
theorem game_ends_in_draw_by_repetition :
    (((GameState.start startPositionFast).playStrings .std
      ["11y11x", "11l11m", "11x11y", "11m11l", "11y11x", "11l11m", "11x11y", "11m11l",
       "11y11x", "11l11m", "11x11y", "11m11l"]).map
      fun st => (st.status .std, st.pos.board.royalCount .std .sente, st.pos.board.royalCount .std .gote))
      = some (.draw, 2, 2) := by native_decide

/-! ## 9.3-9: a position with no legal move -/

/-- Sente: King on `1a`, a White horse promoted from a Lance on `2a`, Pawns on
`1b` and `2b`. Gote: a King. Sente to move. Every Sente piece is blocked by a
friendly piece or the edge. Nothing in the position is irregular: the Pawns are
on different files and not on the farthest rank, the `+LA` may stand anywhere. -/
def posStalemate : Option Position :=
  mkPosition .sente [("1a", "KI"), ("2a", "+LA"), ("1b", "PA"), ("2b", "PA"), ("18jj", "ki")]

/-- (native_decide) Sente has no legal move and loses under §6 "No legal move",
although both sides have a royal and Sente is not in check. Whether such a
position can be *reached* from the initial position is not proved. -/
theorem stalemate_position_exists :
    (posStalemate.map fun pos =>
      ((legalMoves .std pos).length, (GameState.start pos).status .std,
       inCheck .std pos.board .sente, pos.board.royalCount .std .sente, pos.board.royalCount .std .gote))
      = some (0, .won .gote .noLegalMove, false, 1, 1) := by native_decide

/-! ## G2, G3. Lion moves: the path matters for promotion; two strings, one result -/

/-- Sente's Lion on `10l`, the rank just outside Sente's promotion zone. -/
def posLion : Option Position :=
  mkPosition .sente [("10l", "LI"), ("19jj", "KI"), ("18a", "ki")]

/-- (native_decide) G2 (kept, §4: "This is intended").
* `10l11l` (one step sideways) cannot promote: neither square is in the zone.
* `10l10k11l` (via the empty square `10k`, which is in the zone) ends on the
  same square and can promote.
* `10l10k10l+`: the Lion steps into the zone and back, and promotes on its
  original square outside the zone, without having moved. -/
theorem g2_lion_promotion_depends_on_path :
    (posLion.map fun pos =>
      [isLegal pos "10l11l", isLegal pos "10l11l+", isLegal pos "10l10k11l", isLegal pos "10l10k11l+",
       isLegal pos "10l10k10l", isLegal pos "10l10k10l+"]) = some [true, false, true, true, true, true]
    ∧ (posLion.map fun pos => tokenAt (after pos "10l10k10l+") "10l") = some (some "+LI") := by
  native_decide

/-- (native_decide) G3 (decided, §7.5). `10l11l`, `10l10k11l` and `10l11k11l`
are three valid strings for one move, whose canonical string is `10l11l`. In
the position of `posLion` the Lion has 128 valid strings and 40 moves; with the
King's 10 moves, `legalMoves` lists 50. The canonical string of a promoting move
to `11l` is `10l10k11l+`: it needs a second landing, and `10k` comes before
`11k`. The canonical pass is `10l10k10l`. -/
theorem g3_one_move_per_result :
    (posLion.map fun pos =>
      let lion (l : List GMove) := l.filter fun m => m.src == (⟨10, 12⟩ : Sq)
      ((["10l11l", "10l10k11l", "10l11k11l", "10l10k11l+", "10l11k11l+", "10l11l+",
         "10l9k10l", "10l11m10l", "10l10k10l+", "10l9k10l+"].map (canonicalString pos)),
       (lion (legalMovesRaw .std pos).eraseDups).length, (lion (legalMoves .std pos)).length,
       (legalMoves .std pos).length))
      = some ([some "10l11l", some "10l11l", some "10l11l", some "10l10k11l+", some "10l10k11l+", none,
               some "10l10k10l", some "10l10k10l", some "10l10k10l+", some "10l10k10l+"], 128, 40, 50) := by
  native_decide

/-- (native_decide) Two different pieces can make the same move. Sente has two
Lions. Both can pass, and both can capture the Gote Pawn between them and step
back; each of these is one move, written from the Lion whose string comes
first. `legalMoves` lists one pass and one such capture, and the reader maps
the other Lion's strings to them. -/
theorem same_move_by_two_pieces :
    ((mkPosition .sente [("10r", "LI"), ("12r", "LI"), ("11r", "pa"), ("19jj", "KI"), ("18a", "ki")]).map
      fun pos =>
        ((["10r10q10r", "12r12q12r", "10r11r10r", "12r11r12r"].map (canonicalString pos)),
         ((legalMoves .std pos).filter fun m => m.dest == m.src).map (·.toString)))
      = some ([some "10r10q10r", some "10r10q10r", some "10r11r10r", some "10r11r10r"],
              ["10r10q10r", "10r11r10r"]) := by native_decide

/-! ## W. Smaller points -/

/-- (native_decide) §6: "The game ends the moment the last royal is captured,
and the rest of a multi-step move is not played. The move is recorded with the
landings actually made." A Lion that captures the opponent's last royal on its
first step: the two-step continuations are not moves, and the one-step move is
the record. -/
theorem last_royal_capture_and_promotion :
    ((mkPosition .sente [("5c", "LI"), ("5b", "ki"), ("19jj", "KI")]).map fun pos =>
      [isLegal pos "5c5b", isLegal pos "5c5b+", isLegal pos "5c5b5c", isLegal pos "5c5b5a"])
      = some [true, true, false, false] := by native_decide

/-- (native_decide) §6 "Passing": the Free eagle's `2→0` diagonally forward
"works even when all eight neighbours are occupied". -/
theorem free_eagle_pass_without_adjacent_empty :
    ((mkPosition .sente [("10r", "FE"), ("9q", "GO"), ("10q", "GO"), ("11q", "GO"), ("9r", "GO"),
        ("11r", "GO"), ("9s", "GO"), ("10s", "GO"), ("11s", "GO"), ("19jj", "KI"), ("18a", "ki")]).map
      fun pos => [isLegal pos "10r12p10r", isLegal pos "10r11q10r", isLegal pos "10r10p10r"])
      = some [true, false, false] := by native_decide

/-- (native_decide) The Peacock (`BL2 BR2 ; FL^ FR^`) alone on the board on
`18r`: it reaches `20t` (2 squares diagonally back) but not `21u` (3 squares).
`21u` would be reachable only by "turning" on the start square itself, which
§5.3 excludes with the words "along the way". -/
theorem peacock_no_turn_at_start :
    ((mkPosition .sente [("18r", "PE"), ("19jj", "KI"), ("18a", "ki")]).map fun pos =>
      [isLegal pos "18r20t", isLegal pos "18r21u", isLegal pos "18r20p", isLegal pos "18r22r"])
      = some [true, false, true, true] := by native_decide

/-- An SFEN with the given ranks (1 = `a`), every other rank empty, Sente to move. -/
def sfenOfRanks (rows : List (Nat × String)) : String :=
  "/".intercalate ((List.range 36).map fun i => (rows.lookup (i + 1)).getD "36") ++ " b - 1"

/-- (native_decide) What the SFEN reader accepts (§7.1, §7.3).

Rejected: a leading zero; a `+` on a kind that cannot promote; a rank of 35
squares; an unpromoted Pawn on its farthest rank; an unpromoted Right chariot
on `1a`; a board with no royal; a board on which only one side has a royal.

Accepted: the two Kings alone; two Pawns of one side on a file; three Kings of
one side (more pieces than the initial setup holds); a Right chariot on `2a`. -/
theorem sfen_reader_behaviour :
    ([sfenOfRanks [(1, "17ki18"), (36, "017KI18")],
      sfenOfRanks [(1, "17ki18"), (36, "17+KI18")],
      sfenOfRanks [(1, "17ki18"), (36, "17KI17")],
      sfenOfRanks [(1, "PA16ki18"), (36, "17KI18")],
      sfenOfRanks [(1, "17ki17RH"), (36, "17KI18")],
      sfenOfRanks [],
      sfenOfRanks [(36, "17KI18")],
      sfenOfRanks [(1, "17ki18"), (36, "17KI18")],
      sfenOfRanks [(1, "17ki18"), (20, "PA35"), (21, "PA35"), (36, "17KI18")],
      sfenOfRanks [(1, "17ki18"), (36, "KIKIKI33")],
      sfenOfRanks [(1, "17ki16RH1"), (36, "17KI18")]].map fun s => (loadSfen .std s).toOption.isSome)
      = [false, false, false, false, false, false, false, true, true, true, true] := by native_decide

/-! ## 9.3-7. The move notation determines the result (sampled) -/

/-- Property 7 in one position, over every valid move (not only the canonical
ones): two valid moves with the same string have the same result, i.e. they
are the same up to the order of their captured squares; and every string
parses back to its start square, landing squares and promotion mark. -/
def notationOk (g : Geom) (pos : Position) : Bool :=
  let ms := ((legalMovesRaw g pos).map fun m => (m.toString, m)).toArray.qsort (fun a b => a.1 < b.1)
  (List.range (ms.size - 1)).all (fun i =>
    let a := ms[i]!
    let b := ms[i + 1]!
    a.1 != b.1 || (a.2.resultKey g == b.2.resultKey g && sameSet a.2.captured b.2.captured))
  && ms.all fun e => parseMoveString e.1 == some (e.2.src, e.2.path, e.2.promote)

def lcg (x : Nat) : Nat := (x * 6364136223846793005 + 1442695040888963407) % 18446744073709551616

/-- A pseudo-random position: `n` attempts to drop a random piece (any of the
808 pieces of the two sides) on a random square of `g`; a piece is not placed
on an occupied square or where it would have had to promote. -/
def randomPosition (g : Geom) (seed n : Nat) : Position := Id.run do
  let pool := (allPieces .sente ++ allPieces .gote).toArray
  let mut x := lcg (seed + 1)
  let mut ps : List (Sq × Piece) := []
  for _ in [0:n] do
    x := lcg x
    let p := pool[(x / 65536) % pool.size]!
    x := lcg x
    let f := (x / 65536) % g.size
    x := lcg x
    let r := (x / 65536) % g.size
    let s : Sq := ⟨f + 1, r + 1⟩
    if !(ps.any fun e => e.1 == s) && !(!p.promoted && mustPromote g p s) then
      ps := (s, p) :: ps
  x := lcg x
  pure ⟨(Board.ofList ps).freeze g, if x / 65536 % 2 == 0 then .sente else .gote⟩

/-- 9.3-7 (sampled, native_decide): on 400 pseudo-random positions of the real
board (200 with up to 60 pieces, 200 with up to 400 pieces), a move string
determines the result of the move, and parses back to the move. -/
theorem p7_notation_random_positions :
    ((List.range 200).all fun i => notationOk .std (randomPosition .std i 60)) = true
    ∧ ((List.range 200).all fun i => notationOk .std (randomPosition .std (1000 + i) 400)) = true := by
  native_decide

/-- 9.3-7 (sampled, native_decide): the same on 20 000 pseudo-random positions
of a 7 × 7 board with a 3-rank zone and up to 14 pieces, where pieces meet,
block and jump each other far more often. -/
theorem p7_notation_small_board :
    ((List.range 20000).all fun i => notationOk ⟨7, 3⟩ (randomPosition ⟨7, 3⟩ i 14)) = true := by
  native_decide

/-- 9.3-7 (native_decide): the same in the initial position and in the example
positions of this file. -/
theorem p7_notation_examples :
    notationOk .std startPositionFast = true
    ∧ ([posC1, posG1, posPerpetual, posStalemate, posLion].all fun o => (o.map (notationOk .std)) == some true) = true := by
  native_decide

/-- (sampled, native_decide) The array-backed copy of a board agrees with the
board on every square: 200 pseudo-random positions, after every legal move of
the first 20 of each. -/
theorem freeze_agrees :
    ((List.range 200).all fun i =>
      let pos := randomPosition .std i 80
      ((legalMoves .std pos).take 20).all fun m =>
        ((applyMove pos.board m).freeze .std).key .std == (applyMove pos.board m).key .std) = true := by
  native_decide

end Taikyoku.Check
