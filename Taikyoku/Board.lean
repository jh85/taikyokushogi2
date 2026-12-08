/-
Boards, positions, square names and SFEN (spec §2, §7).
-/
import Taikyoku.Pieces

namespace Taikyoku

/-- A board assigns to every square at most one piece. It wraps a function so
that general statements about moves are easy to prove; `Board.freeze` gives an
array-backed copy for fast evaluation. (It is a structure rather than a bare
function so that the array of a frozen board is built once, not on every
lookup.) Squares outside the board are never occupied in a board built by this
library, and are never consulted. -/
structure Board where
  get : Sq → Option Piece

instance : CoeFun Board (fun _ => Sq → Option Piece) := ⟨Board.get⟩

namespace Board

@[ext] theorem ext' {a b : Board} (h : ∀ q, a q = b q) : a = b := by
  cases a; cases b; congr; exact funext h

def empty : Board := ⟨fun _ => none⟩

def set (b : Board) (s : Sq) (x : Option Piece) : Board := ⟨fun q => if q = s then x else b q⟩

def ofList (l : List (Sq × Piece)) : Board := ⟨fun q => (l.find? fun e => e.1 = q).map (·.2)⟩

/-- Index of an on-board square in `allSquares g`. -/
def idx (g : Geom) (s : Sq) : Nat := (s.rank - 1).toNat * g.size + (s.file - 1).toNat

/-- The same board on the squares of `g`, backed by an array; empty elsewhere. -/
def freeze (g : Geom) (b : Board) : Board :=
  let arr := ((allSquares g).map b.get).toArray
  ⟨fun q => if onBoard g q then (arr[idx g q]?).join else none⟩

/-- Occupied squares with their pieces, in `allSquares` order. -/
def pieces (g : Geom) (b : Board) : List (Sq × Piece) :=
  (allSquares g).filterMap fun s => (b s).map fun p => (s, p)

/-- Content of every square in `allSquares` order: the identity of a board for
the repetition rule (spec §6: "the pieces on the board"). -/
def key (g : Geom) (b : Board) : List (Option Piece) := (allSquares g).map b.get

/-- Number of pieces satisfying `f`. -/
def count (g : Geom) (b : Board) (f : Piece → Bool) : Nat :=
  (allSquares g).countP fun s => match b s with
    | some p => f p
    | none => false

/-- Number of royals of `sd` (spec §6). -/
def royalCount (g : Geom) (b : Board) (sd : Side) : Nat :=
  b.count g fun p => decide (p.side = sd) && p.royal

/-- Squares holding the royals of `sd`. -/
def royalSquares (g : Geom) (b : Board) (sd : Side) : List Sq :=
  (allSquares g).filter fun s => match b s with
    | some p => decide (p.side = sd) && p.royal
    | none => false

end Board

structure Position where
  board : Board
  turn : Side

/-! ## Square names (spec §2, §7.1): file number then rank letters -/

/-- Rank name: 1..26 ↦ `a`..`z`, 27..52 ↦ `aa`..`zz` (the board uses up to 36 = `jj`). -/
def rankName (r : Nat) : String :=
  if r = 0 then "?" else
  let c := Char.ofNat (97 + (r - 1) % 26)
  if r ≤ 26 then String.ofList [c] else String.ofList [c, c]

def Sq.name (s : Sq) : String := toString s.file ++ rankName s.rank.toNat

/-- Parse rank letters: a single letter, or the same letter twice. -/
def parseRank (cs : List Char) : Option Nat :=
  match cs with
  | [c] => if c.isLower then some (c.toNat - 96) else none
  | [c, c'] => if c.isLower && c = c' then some (c.toNat - 96 + 26) else none
  | _ => none

def digitsToNat (ds : List Char) : Nat := ds.foldl (fun n c => n * 10 + (c.toNat - 48)) 0

/-- Parse a square name such as `19jj`. -/
def Sq.parse? (s : String) : Option Sq :=
  let cs := s.toList
  let ds := cs.takeWhile Char.isDigit
  let ls := cs.dropWhile Char.isDigit
  if ds.isEmpty then none else
  (parseRank ls).map fun r => ⟨digitsToNat ds, r⟩

/-! ## SFEN board field (spec §7.1)

Ranks from `a` to `jj` separated by `/`, each from file 36 down to file 1;
a run of empty squares is a decimal number; a piece is two letters, upper case
for Sente and lower case for Gote, with `+` in front if promoted. -/

inductive SfenTok where
  | empties (n : Nat)
  | piece (p : Piece)

/-- Tokenise one rank. Fails on an unknown code, on `+` in front of a code that
cannot promote (spec §7.3), on mixed case, and on a zero or leading-zero run. -/
def sfenRankToks : Nat → List Char → Except String (List SfenTok)
  | 0, _ => .error "out of fuel"
  | _, [] => .ok []
  | fuel + 1, cs =>
    match cs with
    | [] => .ok []
    | c :: rest =>
      if c.isDigit then
        let ds := cs.takeWhile Char.isDigit
        let n := digitsToNat ds
        if c = '0' then .error "run of empty squares with a leading zero"
        else do
          let more ← sfenRankToks fuel (cs.dropWhile Char.isDigit)
          pure (.empties n :: more)
      else
        let (prom, body) := if c = '+' then (true, rest) else (false, cs)
        match body with
        | a :: b :: rest' =>
          let side? : Option Side :=
            if a.isUpper && b.isUpper then some .sente
            else if a.isLower && b.isLower then some .gote
            else none
          match side? with
          | none => .error s!"bad piece letters '{a}{b}'"
          | some sd =>
            match Code.ofSfen? (String.ofList [a.toUpper, b.toUpper]) with
            | none => .error s!"unknown code '{a}{b}'"
            | some code =>
              let p : Piece := ⟨sd, code, prom⟩
              if !p.wellFormed then .error s!"'+' on a code that cannot promote: '{a}{b}'"
              else do
                let more ← sfenRankToks fuel rest'
                pure (.piece p :: more)
        | _ => .error "truncated piece code"

def splitOnChar (c : Char) (cs : List Char) : List (List Char) :=
  cs.foldr (fun x acc => if x = c then [] :: acc else
    match acc with
    | [] => [[x]]
    | h :: t => (x :: h) :: t) [[]]

/-- Place the tokens of rank `rank`, starting at file `size` and going down. -/
def placeRank (g : Geom) (rank : Nat) : List SfenTok → Int → List (Sq × Piece) → Except String (List (Sq × Piece))
  | [], file, acc => if file = 0 then .ok acc else .error s!"rank {rankName rank} does not add up to {g.size} squares"
  | .empties n :: ts, file, acc =>
    if (n : Int) > file then .error s!"rank {rankName rank} is too long" else placeRank g rank ts (file - n) acc
  | .piece p :: ts, file, acc =>
    if file < 1 then .error s!"rank {rankName rank} is too long"
    else placeRank g rank ts (file - 1) ((⟨file, rank⟩, p) :: acc)

/-- Parse the board field of an SFEN into a list of occupied squares. -/
def parseSfenBoard (g : Geom) (s : String) : Except String (List (Sq × Piece)) := do
  let rows := splitOnChar '/' s.toList
  if rows.length ≠ g.size then throw s!"expected {g.size} ranks, found {rows.length}"
  let mut acc : List (Sq × Piece) := []
  let mut r := 1
  for row in rows do
    let toks ← sfenRankToks (row.length + 1) row
    acc ← placeRank g r toks g.size acc
    r := r + 1
  pure acc.reverse

structure Sfen where
  pieces : List (Sq × Piece)
  turn : Side
  third : String
  moveNumber : String

/-- Parse a four-field SFEN (spec §7.1). -/
def parseSfen (g : Geom) (s : String) : Except String Sfen := do
  match (splitOnChar ' ' s.toList).map String.ofList with
  | [b, t, third, n] =>
    let pieces ← parseSfenBoard g b
    let turn ← match t with
      | "b" => pure Side.sente
      | "w" => pure Side.gote
      | _ => throw s!"bad side to move '{t}'"
    pure ⟨pieces, turn, third, n⟩
  | fs => throw s!"expected 4 fields, found {fs.length}"

/-- Print the board field of an SFEN. -/
def Board.toSfen (g : Geom) (b : Board) : String :=
  let rowStr (r : Nat) : String := Id.run do
    let mut out := ""
    let mut run := 0
    for i in [0:g.size] do
      let f : Int := (g.size : Int) - i
      match b ⟨f, (r : Int)⟩ with
      | none => run := run + 1
      | some p =>
        if run > 0 then out := out ++ toString run
        run := 0
        out := out ++ p.sfenToken
    if run > 0 then out := out ++ toString run
    pure out
  "/".intercalate ((List.range g.size).map fun r => rowStr (r + 1))

end Taikyoku
