/-
Playing moves, check, game end and repetition (spec §6), move strings (§7.5).
-/
import Taikyoku.MoveGen

namespace Taikyoku

/-- The board after a move: the piece leaves `src`, the captured pieces are
removed, and the piece (promoted if the move says so) stands on `dest`.
`dest` may equal `src` (lion move or Free eagle returning to the start). -/
def applyMove (b : Board) (m : GMove) : Board :=
  match b m.src with
  | none => b
  | some p =>
    let p' := if m.promote then p.promote else p
    ⟨fun q =>
      if q = m.dest then some p'
      else if q = m.src then none
      else if q ∈ m.captured then none
      else b q⟩

/-- Play a move. The board is re-packed into an array to keep lookups fast. -/
def Position.play (g : Geom) (pos : Position) (m : GMove) : Position :=
  ⟨(applyMove pos.board m).freeze g, pos.turn.opp⟩

/-- Spec §6: "A side is in check when the opponent could capture all of that
side's royals with its next single move." -/
def inCheck (g : Geom) (b : Board) (x : Side) : Bool :=
  let rs := b.royalSquares g x
  !rs.isEmpty && (legalMovesRaw g ⟨b, x.opp⟩).any fun m => rs.all fun r => m.captured.contains r

/-! ## Move strings (spec §7.5) -/

/-- Split a move string into square names: each is a run of digits followed by a
run of letters. Returns the names and whether a trailing `+` was present. -/
def splitMoveString (s : String) : Option (List String × Bool) :=
  let cs := s.toList
  let (cs, promo) := if cs.getLast? = some '+' then (cs.dropLast, true) else (cs, false)
  let rec go : Nat → List Char → List String → Option (List String)
    | 0, _, _ => none
    | _, [], acc => some acc.reverse
    | fuel + 1, cs, acc =>
      let ds := cs.takeWhile Char.isDigit
      let r1 := cs.dropWhile Char.isDigit
      let ls := r1.takeWhile Char.isLower
      let r2 := r1.dropWhile Char.isLower
      if ds.isEmpty || ls.isEmpty then none else go fuel r2 (String.ofList (ds ++ ls) :: acc)
  (go (cs.length + 1) cs []).map fun names => (names, promo)

/-- Parse a move string into `(src, path, promote)`. -/
def parseMoveString (s : String) : Option (Sq × List Sq × Bool) := do
  let (names, promo) ← splitMoveString s
  let sqs ← names.mapM Sq.parse?
  match sqs with
  | src :: p :: path => some (src, p :: path, promo)
  | _ => none

/-- The moves that a move string denotes in a position (spec §7.5: "A reader
accepts every valid string for the move"). The string is looked up among all
valid strings, and the answer is the canonical representative of its move, the
one `legalMoves` lists. The result has one element for a valid string and none
for an invalid one. -/
def movesOfString (g : Geom) (pos : Position) (s : String) : List GMove :=
  match parseMoveString s with
  | none => []
  | some (src, path, promo) =>
    let all := legalMovesRaw g pos
    let t := canonTable g all
    ((all.filter fun m => m.src = src && m.path = path && m.promote = promo).filterMap
      (canonicalIn g t)).eraseDups

/-- The move a string denotes, if it denotes exactly one. -/
def readMove (g : Geom) (pos : Position) (s : String) : Option GMove :=
  match movesOfString g pos s with
  | [m] => some m
  | _ => none

/-! ## Game end and repetition (spec §6) -/

inductive Reason where
  /-- all royals of the loser were captured -/
  | royalsCaptured
  /-- the loser was to move and had no legal move -/
  | noLegalMove
  /-- fourth occurrence, every move of the loser in the cycle gave check -/
  | perpetualCheck
  deriving DecidableEq, Repr

inductive Status where
  | ongoing
  | won (winner : Side) (why : Reason)
  /-- fourth occurrence of a position; neither side gave check with every move
  in between, or both did -/
  | draw
  deriving DecidableEq, Repr

/-- One move of the game record: the position it was played from (board key and
side to move), and whether it gave check. Spec §6: "A move gives check if the
opponent is in check after it; a move that leaves an existing check in place,
such as a pass, also counts." -/
structure Ply where
  key : List (Option Piece)
  mover : Side
  gaveCheck : Bool

structure GameState where
  pos : Position
  /-- the moves played so far, newest first -/
  history : List Ply

def GameState.start (pos : Position) : GameState := ⟨pos, []⟩

/-- Number of earlier occurrences of the current position in the game. -/
def GameState.earlierOccurrences (g : Geom) (st : GameState) : Nat :=
  let k := st.pos.board.key g
  st.history.countP fun pl => pl.mover = st.pos.turn && pl.key == k

/-- The plies played since the first occurrence of the current position
(oldest last), if the current position has occurred before. -/
def GameState.cycle (g : Geom) (st : GameState) : List Ply :=
  let k := st.pos.board.key g
  let flags := st.history.map fun pl => pl.mover = st.pos.turn && pl.key == k
  -- index (from the newest ply) of the oldest matching ply
  match (List.range st.history.length).reverse.find? (fun i => flags.getD i false) with
  | some i => st.history.take (i + 1)
  | none => []

/-- Status of the game in the current position (the side to move has not moved yet).

1. A side without royals has lost (§6 "End of the game").
2. Fourth occurrence of the position (§6 "Repetition"): a draw, unless every
   move of exactly one side since the first occurrence gave check; then that
   side loses. If both sides gave check with every move, it is a draw.
3. No legal move: the side to move loses.

2 and 3 cannot both apply: a position without a legal move ends the game the
first time it occurs. -/
def GameState.status (g : Geom) (st : GameState) : Status :=
  let b := st.pos.board
  let x := st.pos.turn
  if b.royalCount g x = 0 then .won x.opp .royalsCaptured
  else if b.royalCount g x.opp = 0 then .won x .royalsCaptured
  else if st.earlierOccurrences g ≥ 3 then
    let cyc := st.cycle g
    let allCheck (sd : Side) : Bool := (cyc.filter fun pl => pl.mover = sd).all (·.gaveCheck)
    match allCheck .sente, allCheck .gote with
    | true, true => .draw
    | true, false => .won .gote .perpetualCheck
    | false, true => .won .sente .perpetualCheck
    | false, false => .draw
  else if (legalMovesRaw g st.pos).isEmpty then .won x.opp .noLegalMove
  else .ongoing

/-- Play one move (not checked for legality here) and record it. -/
def GameState.play (g : Geom) (st : GameState) (m : GMove) : GameState :=
  let next := st.pos.play g m
  let pl : Ply := ⟨st.pos.board.key g, st.pos.turn, inCheck g next.board next.turn⟩
  ⟨next, pl :: st.history⟩

/-- Play a move given as a string; `none` if it is not a legal move, if the
string denotes more than one legal move, or if the game is already over. -/
def GameState.playString (g : Geom) (st : GameState) (s : String) : Option GameState :=
  if st.status g ≠ .ongoing then none else
  match movesOfString g st.pos s with
  | [m] => some (st.play g m)
  | _ => none

def GameState.playStrings (g : Geom) (st : GameState) : List String → Option GameState
  | [] => some st
  | s :: rest => (st.playString g s).bind fun st' => st'.playStrings g rest

/-- Load a position from an SFEN, with the errors of §7.3:

* a `+` on a kind that cannot promote, and a leading zero in an empty-square
  count (both rejected by the parser);
* an unpromoted piece on a square where promotion is forced (§4);
* a side without a royal.

Other positions that cannot arise in play are accepted, as §7.3 says. -/
def loadSfen (g : Geom) (s : String) : Except String Position := do
  let sf ← parseSfen g s
  match sf.pieces.find? (fun e => mustPromote g e.2 e.1) with
  | some e => throw s!"{e.2.sfenToken} on {e.1.name}: promotion is forced on this square (§7.3)"
  | none =>
    let pos : Position := ⟨(Board.ofList sf.pieces).freeze g, sf.turn⟩
    if pos.board.royalCount g .sente = 0 then throw "Sente has no royal (§7.3)"
    else if pos.board.royalCount g .gote = 0 then throw "Gote has no royal (§7.3)"
    else pure pos

/-- The SFEN of a position; `n` is the move number. -/
def Position.toSfen (g : Geom) (pos : Position) (n : Nat) : String :=
  pos.board.toSfen g ++ (match pos.turn with | .sente => " b" | .gote => " w") ++ " - " ++ toString n

/-! ## Perft

The number of move sequences of a given length, with moves counted as §7.5
defines them (one per resulting position). A position in which a side has no
royal is the end of a game and has no continuation. Repetition is not
considered: perft looks at positions, not at game histories. -/

def perft (g : Geom) (pos : Position) : Nat → Nat
  | 0 => 1
  | d + 1 =>
    if pos.board.royalCount g .sente = 0 || pos.board.royalCount g .gote = 0 then 0
    else if d = 0 then (legalMoves g pos).length
    else (legalMoves g pos).foldl (fun acc m => acc + perft g (pos.play g m) d) 0

end Taikyoku
