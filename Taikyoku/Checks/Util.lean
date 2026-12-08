/-
Helpers for the consistency checks: a parser for the move strings of spec §3
("Move notation"), set comparison, and lookups by name or notation.
-/
import Taikyoku.Start
import Taikyoku.Generated.SpecDoc

namespace Taikyoku.Check
open Taikyoku

/-- Same elements, order and multiplicity ignored. -/
def sameSet [BEq α] (a b : List α) : Bool := a.all b.contains && b.all a.contains

def parseDir (cs : List Char) : Option Dir := Dir.all.find? fun d => d.name.toList == cs

def allDigits (cs : List Char) : Bool := !cs.isEmpty && cs.all Char.isDigit

/-- The two cells of the tables that describe a move in words. -/
def woodenDoveProse : String := " ; leap to the 3rd diagonal square, then up to 2 more squares (5.5)"
def freeEagleProse : String := " ; Free eagle multi-step move (5.6)"

def emptyMove : MoveSpec := ⟨[], [], [], [], [], [], false, .none⟩

/-- One token of a move string (spec §3 "Move notation"). -/
def parseToken (acc : MoveSpec) (tok : String) : Option MoveSpec :=
  let cs := tok.toList
  if tok == ";" then some acc
  else if tok == "lion" then some { acc with lion := true }
  else match cs with
  | '!' :: '(' :: rest =>
    -- `!(x,y)`: leap x to the right and y forward
    let inner := rest.takeWhile (· ≠ ')')
    let xs := inner.takeWhile (· ≠ ',')
    let ys := (inner.dropWhile (· ≠ ',')).drop 1
    match (String.ofList xs).toInt?, (String.ofList ys).toInt? with
    | some x, some y => some { acc with leaps := acc.leaps ++ [(x, y)] }
    | _, _ => none
  | _ =>
    let ds := cs.takeWhile Char.isUpper
    let rest := cs.dropWhile Char.isUpper
    match parseDir ds with
    | none => none
    | some d =>
      match rest with
      | ['*'] => some { acc with slides := acc.slides ++ [(d, Gen.unlimitedDistance)] }
      | ['~'] => some { acc with fly := acc.fly ++ [d] }
      | ['~', '3'] => some { acc with jump3 := acc.jump3 ++ [d] }
      | ['#'] => some { acc with rangecap := acc.rangecap ++ [d] }
      | ['^'] => some { acc with hook := acc.hook ++ [d] }
      | '!' :: n =>
        if allDigits n then
          let k : Int := digitsToNat n
          some { acc with leaps := acc.leaps ++ [(d.vec.1 * k, d.vec.2 * k)] }
        else none
      | n => if allDigits n then some { acc with slides := acc.slides ++ [(d, digitsToNat n)] } else none

/-- Parse a move string of the tables. `*` is recorded as the distance that the
JSON's notes say means unlimited (`Gen.unlimitedDistance`). The two prose endings stand for the Wooden dove's and the Free
eagle's special move; the Wooden dove's includes the leap to the 3rd diagonal
square in all four diagonal directions. -/
def parseMoveText (s : String) : Option MoveSpec :=
  let cs := s.toList
  let wd := woodenDoveProse.toList
  let fe := freeEagleProse.toList
  let (body, special, extraLeaps) : List Char × Special × List (Int × Int) :=
    if wd.isSuffixOf cs then
      (cs.take (cs.length - wd.length), .woodenDove, [(-3, 3), (3, 3), (-3, -3), (3, -3)])
    else if fe.isSuffixOf cs then (cs.take (cs.length - fe.length), .freeEagle, [])
    else (cs, .none, [])
  let toks := ((splitOnChar ' ' body).map String.ofList).filter (· ≠ "")
  (toks.foldlM parseToken emptyMove).map fun m =>
    { m with special := special, leaps := m.leaps ++ extraLeaps }

/-- Equality of structured moves up to the order of the entries. -/
def sameMove (a b : MoveSpec) : Bool :=
  sameSet a.slides b.slides && a.slides.length == b.slides.length &&
  sameSet a.leaps b.leaps && a.leaps.length == b.leaps.length &&
  sameSet a.fly b.fly && a.fly.length == b.fly.length &&
  sameSet a.jump3 b.jump3 && a.jump3.length == b.jump3.length &&
  sameSet a.rangecap b.rangecap && a.rangecap.length == b.rangecap.length &&
  sameSet a.hook b.hook && a.hook.length == b.hook.length &&
  a.lion == b.lion && decide (a.special = b.special)

/-- The kind a notation `XX` / `+XX` moves as; `none` if the notation is not
well-formed. -/
def kindOfNotation? (s : String) : Option Kind :=
  (Piece.ofBareNotation? s).bind fun p => if p.wellFormed then some p.kind else none

/-- Squares of the initial position as a board. -/
def startBoard : Board := startPositionFast.board

/-- Rank number of a rank label (`a` = 1, …, `jj` = 36). -/
def rankOfLabel (s : String) : Option Nat := parseRank s.toList

/-- Direction words used in spec §5.3 and §5.4. -/
def dirsOfWords (w : String) : Option (List Dir) :=
  match w with
  | "forward" => some [.F]
  | "diagonally forward" => some [.FL, .FR]
  | "forward and backward" => some [.F, .B]
  | "all directions" => some Dir.all
  | "orthogonally" => some [.F, .B, .L, .R]
  | "diagonally" => some [.FL, .FR, .BL, .BR]
  | "orthogonally and diagonally backward" => some [.F, .B, .L, .R, .BL, .BR]
  | _ => none

end Taikyoku.Check
