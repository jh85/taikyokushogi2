/-
Pieces: kinds, codes, promotion, tiers, royals (spec §3, §4, §5.1, §6).
-/
import Taikyoku.Basic
import Taikyoku.Generated.Pieces

namespace Taikyoku
open Gen

/-- A piece kind: an index into the JSON `kinds` table (301 kinds). A kind
determines how a piece moves. -/
abbrev Kind := Fin 301

/-- An initial kind: one of the 209 two-letter SFEN codes. -/
abbrev Code := Fin 209

def Kind.info (k : Kind) : KindInfo := kindTable[k]
def Code.info (c : Code) : CodeInfo Kind := codeTable[c]

def Kind.all : List Kind := List.finRange 301
def Code.all : List Code := List.finRange 209

def Code.ofSfen? (s : String) : Option Code := Code.all.find? fun c => c.info.sfen == s
def Kind.ofTcode? (s : String) : Option Kind := Kind.all.find? fun k => k.info.tcode == s
def Kind.ofName? (s : String) : Option Kind := Kind.all.find? fun k => k.info.name == s

/-- A piece on the board. Following spec §3.2 and §7.1, a piece is identified by
its owner, the code it had before promotion, and whether it has promoted:
`+GO` (a Rook promoted from a Gold general) and `RO` are different pieces. -/
structure Piece where
  side : Side
  code : Code
  promoted : Bool
  deriving DecidableEq, Repr, Inhabited

namespace Piece

/-- `+XX` is only meaningful if `XX` can promote (spec §7.3). -/
def wellFormed (p : Piece) : Bool := !p.promoted || p.code.info.promo.isSome

/-- The kind that determines the piece's move (spec §3 "Promotes to"). -/
def kind (p : Piece) : Kind :=
  if p.promoted then p.code.info.promo.getD p.code.info.kind else p.code.info.kind

def move (p : Piece) : MoveSpec := p.kind.info.move

/-- Range-capture tier (spec §5.1), by notation as in JSON `special.range_capture_ranks`. -/
def tier (p : Piece) : Nat := if p.promoted then p.code.info.tierPromoted else p.code.info.tier

/-- Royal (spec §6), by notation as in JSON `special.royals`. -/
def royal (p : Piece) : Bool := if p.promoted then p.code.info.royalPromoted else p.code.info.royal

/-- Spec §4: only an unpromoted piece whose code has a promotion can promote. -/
def canPromote (p : Piece) : Bool := !p.promoted && p.code.info.promo.isSome

def promote (p : Piece) : Piece := { p with promoted := true }

/-- SFEN token: `+` if promoted, then the code, lower case for Gote (spec §7.1). -/
def sfenToken (p : Piece) : String :=
  let c := p.code.info.sfen
  (if p.promoted then "+" else "") ++ (match p.side with | .sente => c | .gote => c.toLower)

/-- Notation without the side: `XX` or `+XX`, as used in the spec's lists. -/
def bareNotation (p : Piece) : String :=
  (if p.promoted then "+" else "") ++ p.code.info.sfen

end Piece

/-- All well-formed pieces of one side: the 209 `XX` and the 195 `+XX`. -/
def allPieces (sd : Side) : List Piece :=
  Code.all.flatMap fun c =>
    [⟨sd, c, false⟩] ++ (if c.info.promo.isSome then [⟨sd, c, true⟩] else [])

/-- Parse `XX` / `+XX` (upper case) into a Sente piece. -/
def Piece.ofBareNotation? (s : String) : Option Piece :=
  match s.toList with
  | '+' :: cs => (Code.ofSfen? (String.ofList cs)).map fun c => ⟨.sente, c, true⟩
  | cs => (Code.ofSfen? (String.ofList cs)).map fun c => ⟨.sente, c, false⟩

end Taikyoku
