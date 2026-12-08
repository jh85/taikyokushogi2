/-
Checks of the move list of spec §7.5 (decision G3):

  "Two moves are the same move when they lead to the same position, the board
  (including any promotion) and the side to move. A move generator lists each
  move once, written with its canonical string: the fewest landings, and among
  those the string that comes first in ASCII order. A reader accepts every
  valid string for the move."

`legalMoves` groups the valid moves by `GMove.resultKey`. The checks here do
not trust that key: they compare the boards that the moves actually produce,
written as SFEN board fields (which is how §6 compares positions).

All checks are sampled (`native_decide` over the stated positions).
-/
import Taikyoku.Checks.Examples

namespace Taikyoku.Check
open Taikyoku

/-- The board after a move, as an SFEN board field. -/
def resultSfen (g : Geom) (pos : Position) (m : GMove) : String := (applyMove pos.board m).toSfen g

/-- §7.5 order: fewer landings, then the earlier string. -/
def notAfter (c v : GMove) : Bool :=
  c.path.length < v.path.length || (c.path.length == v.path.length && decide (c.toString ≤ v.toString))

/-- In one position:

1. no two listed moves lead to the same position;
2. every valid move leads to the position of exactly one listed move (given 1:
   of some listed move), and that move is the one the canonical table assigns
   to it;
3. the listed move is canonical: no valid move with the same result has fewer
   landings, or as many and an earlier string.

A hook move reaches a square by many paths, which are one string; the board
after a move is rendered once per string, after checking that all entries with
that string have the same result key. -/
def canonOk (g : Geom) (pos : Position) : Bool :=
  let valid := legalMovesRaw g pos
  let listed := legalMoves g pos
  let t := canonTable g valid
  let byResult : Std.HashMap String GMove :=
    listed.foldl (fun acc c => acc.insert (resultSfen g pos c) c) {}
  let (byString, consistent) := valid.foldl (fun (acc : Std.HashMap String GMove × Bool) v =>
    let s := v.toString
    match acc.1[s]? with
    | none => (acc.1.insert s v, acc.2)
    | some w => (acc.1, acc.2 && w.resultKey g == v.resultKey g)) ({}, true)
  consistent && byResult.size == listed.length
  && byString.fold (fun ok _ v =>
      ok && match byResult[resultSfen g pos v]? with
        | none => false
        | some c => canonicalIn g t v == some c && notAfter c v) true

/-- The reader, on the first `n` listed moves and the first `n` valid moves of
a position (all of them if `n = 0`): a canonical string parses back to its
move, and a valid string is read as the listed move with the same result. -/
def readerOk (g : Geom) (pos : Position) (n : Nat) : Bool :=
  let valid := (legalMovesRaw g pos).foldl (fun (acc : Std.HashMap String GMove) v => acc.insert v.toString v) {}
    |>.toList.map (·.2)
  let listed := legalMoves g pos
  let cut (l : List GMove) := if n == 0 then l else l.take n
  (cut listed).all (fun c => readMove g pos c.toString == some c)
  && (cut valid).all fun v =>
      match readMove g pos v.toString with
      | none => false
      | some c => listed.contains c && resultSfen g pos c == resultSfen g pos v

/-- A pseudo-random position with pieces drawn from `pool`. -/
def randomPositionFrom (pool : Array Piece) (g : Geom) (seed n : Nat) : Position := Id.run do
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
    if !(ps.any fun e => e.1 == s) && !mustPromote g p s then
      ps := (s, p) :: ps
  x := lcg x
  pure ⟨(Board.ofList ps).freeze g, if x / 65536 % 2 == 0 then .sente else .gote⟩

/-- The pieces with special moves, of both sides: lion move, Free eagle, range
capture, hook move, flying slides, Wooden dove, royals, and some pieces with
forced promotion. Positions drawn from this pool are full of route variants. -/
def specialPool : Array Piece :=
  (["LI", "+LI", "LH", "+DS", "+EB", "FE", "GG", "VG", "BG", "RG", "ID", "+RG", "HM", "TE", "CA", "PE",
    "WD", "KI", "CP", "+DE", "+HF", "+CH", "GW", "+LD", "PA", "KN", "RH", "LC",
    "li", "+li", "lh", "+ds", "+eb", "fe", "gg", "vg", "bg", "rg", "id", "+rg", "hm", "te", "ca", "pe",
    "wd", "ki", "cp", "+de", "+hf", "+ch", "gw", "+ld", "pa", "kn", "rh", "lc"].filterMap tokenPiece?).toArray

theorem specialPool_size : specialPool.size = 56 := by native_decide

/-- (sampled, native_decide) 110 pseudo-random positions of the real board with
pieces of all 404 notations: 80 with up to 60 pieces, 30 with up to 400. -/
theorem canon_random_positions :
    ((List.range 80).all fun i => canonOk .std (randomPosition .std i 60)) = true
    ∧ ((List.range 30).all fun i => canonOk .std (randomPosition .std (1000 + i) 400)) = true := by
  native_decide

/-- (sampled, native_decide) Positions made of the special pieces only: 50 on
the real board with up to 40 pieces, and 4000 on a 9 × 9 board with a 3-rank
zone and up to 14 pieces, where Lions and Free eagles stand next to each other
and to enemy pieces all the time. -/
theorem canon_special_positions :
    ((List.range 50).all fun i => canonOk .std (randomPositionFrom specialPool .std i 40)) = true
    ∧ ((List.range 4000).all fun i => canonOk ⟨9, 3⟩ (randomPositionFrom specialPool ⟨9, 3⟩ i 14)) = true := by
  native_decide

/-- (sampled, native_decide) 5000 positions of a 7 × 7 board with pieces of all
notations. -/
theorem canon_small_board :
    ((List.range 5000).all fun i => canonOk ⟨7, 3⟩ (randomPosition ⟨7, 3⟩ i 14)) = true := by
  native_decide

/-- (native_decide) The initial position and the example positions. -/
theorem canon_examples :
    canonOk .std startPositionFast = true
    ∧ ([posC1, posG1, posPerpetual, posStalemate, posLion].all fun o => (o.map (canonOk .std)) == some true) = true := by
  native_decide

/-- (sampled, native_decide) The reader. Every canonical string and every valid
string of the example positions and of 150 special-piece positions of the
9 × 9 board; the first 6 canonical and 6 valid strings of 30 special-piece
positions and 40 mixed positions of the real board, and 12 of each of the
initial position. (Each string is read by a fresh call of the reader, which
generates all moves of the position again, hence the small numbers.) -/
theorem reader_maps_every_valid_string_to_its_move :
    ([posC1, posG1, posPerpetual, posStalemate, posLion].all fun o => (o.map (readerOk .std · 0)) == some true) = true
    ∧ ((List.range 150).all fun i => readerOk ⟨9, 3⟩ (randomPositionFrom specialPool ⟨9, 3⟩ i 8) 0) = true
    ∧ ((List.range 30).all fun i => readerOk .std (randomPositionFrom specialPool .std i 12) 6) = true
    ∧ ((List.range 40).all fun i => readerOk .std (randomPosition .std i 60) 6) = true
    ∧ readerOk .std startPositionFast 12 = true := by
  native_decide

/-! ## Perft (§7.5: "Move counts (perft) count moves in this sense") -/

/-- (native_decide) Perft of the initial position at depths 1 and 2, for Sente
to move. Depth 3 (28 435 895) is computed by the executable
(`taikyoku perft FILE 3`, about two minutes) and is not part of the build; see
`golden/perft.txt`. -/
theorem perft_initial :
    perft .std startPositionFast 1 = 282 ∧ perft .std startPositionFast 2 = 79024 := by
  native_decide

end Taikyoku.Check
