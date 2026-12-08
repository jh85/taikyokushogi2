/-
Taikyoku Shogi — basic types: sides, squares, directions, board geometry,
and the record types that the generated data files fill in.

Spec references are to `taikyoku_spec_en.md` (provisional specification v0.1).
-/
namespace Taikyoku

/-! ## Sides (spec §2, §7.1) -/

inductive Side where
  | sente | gote
  deriving DecidableEq, Repr, Inhabited

def Side.opp : Side → Side
  | .sente => .gote
  | .gote => .sente

@[simp] theorem Side.opp_opp (s : Side) : s.opp.opp = s := by cases s <;> rfl
theorem Side.opp_ne (s : Side) : s.opp ≠ s := by cases s <;> decide

/-! ## Squares and geometry (spec §2)

A square is `(file, rank)`, both 1-based, exactly as the spec writes them:
files are numbered 1..36 from Sente's right, ranks 1..36 from the top
(`a` = 1 is Gote's back rank, `jj` = 36 is Sente's back rank).
Coordinates are integers so that off-board squares can be computed and
rejected by `onBoard`.

The board size and the promotion-zone depth are parameters (`Geom`), so the
same definitions can be run on small boards for exhaustive checks. The real
game is `Geom.std` (36 × 36, zone depth 11). -/

structure Sq where
  file : Int
  rank : Int
  deriving DecidableEq, Repr, Inhabited, Hashable

structure Geom where
  /-- number of files = number of ranks -/
  size : Nat
  /-- depth of the promotion zone in ranks -/
  zone : Nat
  deriving DecidableEq, Repr

/-- The real board: 36 × 36, promotion zone 11 ranks (spec §2). -/
def Geom.std : Geom := ⟨36, 11⟩

def onBoard (g : Geom) (s : Sq) : Bool :=
  decide (1 ≤ s.file) && decide (s.file ≤ g.size) && decide (1 ≤ s.rank) && decide (s.rank ≤ g.size)

/-- All squares of the board, rank by rank from rank 1 (`a`), each rank from file 1. -/
def allSquares (g : Geom) : List Sq :=
  (List.range g.size).flatMap fun (r : Nat) => (List.range g.size).map fun (f : Nat) => (⟨(f : Int) + 1, (r : Int) + 1⟩ : Sq)

/-- `s + k·d`. -/
def Sq.add (s : Sq) (d : Int × Int) (k : Int := 1) : Sq :=
  ⟨s.file + k * d.1, s.rank + k * d.2⟩

/-- Distance of a square from the rank farthest from `sd` (1 = the farthest rank).
Sente's farthest rank is rank 1 (`a`); Gote's is rank `size` (`jj`). -/
def rankFromFar (g : Geom) (sd : Side) (s : Sq) : Int :=
  match sd with
  | .sente => s.rank
  | .gote => (g.size : Int) + 1 - s.rank

/-- Promotion zone of `sd`: the `zone` ranks farthest from that player (spec §2, §4). -/
def inZone (g : Geom) (sd : Side) (s : Sq) : Bool :=
  decide (rankFromFar g sd s ≤ g.zone)

/-! ## Directions (spec §3 "Move notation")

Directions are as seen by the piece's owner. A direction or leap is a vector
`(right, forward)` in the owner's frame; `Side.delta` turns it into a
`(file, rank)` board delta. For Sente, right is decreasing file and forward is
decreasing rank; Gote is rotated by 180 degrees. -/

inductive Dir where
  | F | B | L | R | FL | FR | BL | BR
  deriving DecidableEq, Repr, Inhabited

def Dir.all : List Dir := [.F, .B, .L, .R, .FL, .FR, .BL, .BR]

/-- Owner-frame vector `(right, forward)`. -/
def Dir.vec : Dir → Int × Int
  | .F => (0, 1) | .B => (0, -1) | .L => (-1, 0) | .R => (1, 0)
  | .FL => (-1, 1) | .FR => (1, 1) | .BL => (-1, -1) | .BR => (1, -1)

def Dir.name : Dir → String
  | .F => "F" | .B => "B" | .L => "L" | .R => "R"
  | .FL => "FL" | .FR => "FR" | .BL => "BL" | .BR => "BR"

/-- Board delta `(Δfile, Δrank)` of an owner-frame vector `(right, forward)`. -/
def Side.delta (sd : Side) (v : Int × Int) : Int × Int :=
  match sd with
  | .sente => (-v.1, -v.2)
  | .gote => (v.1, v.2)

/-! ## Piece-kind records (filled by `Taikyoku/Generated/Pieces.lean`) -/

/-- The two moves that need more than the generic move types (spec §5.5, §5.6). -/
inductive Special where
  | none
  /-- Wooden dove: after the leap to the 3rd diagonal square, up to 2 more squares (§5.5). -/
  | woodenDove
  /-- Free eagle: landing sequences along one line (§5.6). -/
  | freeEagle
  deriving DecidableEq, Repr, Inhabited

/-- Structured move of a piece kind, field for field as under `"move"` in
`taikyoku_pieces.json`. -/
structure MoveSpec where
  /-- `F3` / `F*`: direction and maximal distance. The JSON writes `*` as 99. -/
  slides : List (Dir × Nat)
  /-- `F!2`, `!(1,2)`: leap vectors `(right, forward)`. -/
  leaps : List (Int × Int)
  /-- `F~`: flying slide, any number of pieces jumped (§5.4). -/
  fly : List Dir
  /-- `F~3`: flying slide, at most 3 pieces jumped (§5.4). -/
  jump3 : List Dir
  /-- `F#`: range capture (§5.1). -/
  rangecap : List Dir
  /-- `F^`: hook move (§5.3). -/
  hook : List Dir
  /-- `lion` (§5.2). -/
  lion : Bool
  special : Special
  deriving DecidableEq, Repr, Inhabited

/-- One entry of `"kinds"` in `taikyoku_pieces.json`, strings kept verbatim. -/
structure KindInfo where
  tcode : String
  name : String
  kanji : String
  /-- two-letter SFEN code; `none` for the 92 promoted-only kinds -/
  sfen : Option String
  count : Nat
  /-- `promotes_to` (a `t_code`) -/
  promotesTo : Option String
  /-- `promotes_to_sfen`: SFEN code of the kind it promotes to, if that is an initial kind -/
  promotesToSfen : Option String
  /-- `promoted_notation`: how the piece is written in SFEN after promotion -/
  promotedNotation : Option String
  /-- `promoted_from` (SFEN codes) -/
  promotedFrom : List String
  /-- `move_text_en` -/
  moveText : String
  /-- `move.special` as written in the JSON -/
  specialRaw : Option String
  /-- `code_rule`: how the SFEN code was chosen (spec §7.2) -/
  codeRule : Option String
  move : MoveSpec
  deriving Repr, Inhabited

/-- One initial kind (a two-letter SFEN code), with references resolved to
indices into the kind table. `K` is the index type of the kind table. -/
structure CodeInfo (K : Type) where
  sfen : String
  /-- the kind this code stands for when unpromoted -/
  kind : K
  /-- the kind after promotion; `none` if the piece cannot promote -/
  promo : Option K
  count : Nat
  /-- range-capture tier of `XX` (JSON `special.range_capture_ranks`; 0 if not listed) -/
  tier : Nat
  /-- range-capture tier of `+XX` -/
  tierPromoted : Nat
  /-- `XX` is listed in JSON `special.royals` -/
  royal : Bool
  /-- `+XX` is listed in JSON `special.royals` -/
  royalPromoted : Bool
  deriving Repr, Inhabited

end Taikyoku
