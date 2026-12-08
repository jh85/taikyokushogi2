/-
The properties listed in spec §9.3, and a few more.

Each theorem says in its doc comment how it is established:
* **general** — a proof for all boards/positions (in `Taikyoku/Proofs`);
* **decide** — kernel evaluation over the finite data;
* **native_decide** — evaluation by compiled code (trusts the Lean compiler);
* **sampled** — native_decide over a stated finite set of positions.
-/
import Taikyoku.Checks.Data
import Taikyoku.Proofs.Theorems

namespace Taikyoku.Check
open Taikyoku Gen

/-! ## 9.3-1  Initial setup -/

/-- Rotation by 180 degrees. -/
def rot180 (s : Sq) : Sq := ⟨37 - s.file, 37 - s.rank⟩

/-- 9.3-1 (native_decide). Every rank of the SFEN has 36 squares (the parser
rejects anything else), each side has 402 pieces, and Gote's setup is Sente's
rotated by 180 degrees (same code, unpromoted, other side). -/
theorem p1_initial_setup :
    (parseSfen .std startposFile).toOption.isSome = true
    ∧ startBoard.count .std (fun p => p.side == .sente) = 402
    ∧ startBoard.count .std (fun p => p.side == .gote) = 402
    ∧ (allSquares .std).all (fun s =>
        startBoard (rot180 s) == (startBoard s).map fun p => { p with side := p.side.opp }) = true := by
  native_decide

/-- The array-backed start board is the list-backed one (native_decide). -/
theorem startBoard_freeze : startPositionFast.board.key .std = startPosition.board.key .std := by
  native_decide

/-- No piece starts inside its own promotion zone, and each side's 11-rank zone
is exactly the part of the board where the opponent's main force and Pawns
stand: the opponent's rank of Dogs and Go-betweens is outside (§2). (native_decide) -/
theorem p1_zone :
    (allSquares .std).all (fun s =>
      match startBoard s with
      | some p => !inZone .std p.side s &&
          (inZone .std p.side.opp s == !(p.code.info.sfen == "DO" || p.code.info.sfen == "GB"))
      | none => !inZone .std .sente s && !inZone .std .gote s) = true := by
  native_decide

/-! ## 9.3-2  Codes and notations -/

/-- 9.3-2 (native_decide). The 209 codes are distinct; there are 195 `+XX`
notations; the 404 notations are distinct, and each parses back to the piece
it came from, so each determines exactly one piece (and hence one kind). -/
theorem p2_notations :
    (Code.all.map (·.info.sfen)).eraseDups.length = 209
    ∧ ((allPieces .sente).filter (·.promoted)).length = 195
    ∧ ((allPieces .sente).map (·.bareNotation)).eraseDups.length = 404
    ∧ (allPieces .sente).all (fun p => Piece.ofBareNotation? p.bareNotation == some p) = true := by
  native_decide

/-! ## 9.3-3  Promotion -/

/-- 9.3-3a (general). Promotion stops after one step: a promoted piece cannot promote. -/
theorem p3_promotion_once (p : Piece) : p.promote.canPromote = false := promote_once p

/-- 9.3-3b (decide). The move of every promoted piece is defined: each `+XX`
moves as a kind of the table (true by construction: `promo` is an index into
the kind table), and every one of the 301 kinds has at least one move. -/
theorem p3_every_kind_moves : ∀ k : Kind,
    let m := k.info.move
    (m.slides ≠ [] ∨ m.leaps ≠ [] ∨ m.fly ≠ [] ∨ m.jump3 ≠ [] ∨ m.rangecap ≠ [] ∨ m.hook ≠ []
      ∨ m.lion = true) := by decide +kernel

/-- (native_decide) No kind promotes to a kind that can itself promote *as a promoted
piece* — nothing to check, since the promoted flag is a Boolean; but it is
worth recording which promoted pieces are royal: only `+CP` and `+DE`. -/
theorem p3_promoted_royals : ∀ c : Code,
    c.info.royalPromoted = true ↔ (c.info.sfen = "CP" ∨ c.info.sfen = "DE") := by native_decide

/-! ## 9.3-4  Forced promotion is complete

Forced promotion is now *defined* by the rule of §4 (`mustPromote`: an
unpromoted piece with no move from the square on an empty board), so "the list
is complete" is no longer a comparison of a list with the rule. What remains
to check is that the rule does what §4 and §6 say of it:

* the squares it gives are those of the derived table (`j8_ok` in `Data.lean`);
* nothing else is ever stuck, and where promotion is forced it is possible
  (`p4_only_forced_pieces_are_stuck`);
* no piece starts on such a square (`p4_start_not_stuck`);
* a move never leaves an unpromoted piece there (`p4_enforced`, general). -/

/-- 9.3-4 (native_decide, exhaustive: 2 sides × 404 notations × 1296 squares).
A piece alone on the board has no move from a square only if it is unpromoted,
can promote, and the square is in its promotion zone. So every promoted piece
and every piece that cannot promote has a move from every square, and wherever
promotion is forced it is also possible. -/
theorem p4_only_forced_pieces_are_stuck :
    ([Side.sente, Side.gote].all fun sd => (allPieces sd).all fun p => (allSquares .std).all fun s =>
      mobileAlone .std p s || (!p.promoted && p.canPromote && inZone .std p.side s)) = true := by
  native_decide

/-- (native_decide) The rule forces promotion on 362 (piece, square) pairs per
side: 8 kinds on the 36 squares of the farthest rank, the Knight on 72, and the
two chariots on one corner each. The chariots' squares are `1a` / `36a` for
Sente and `36jj` / `1jj` for Gote. -/
theorem p4_forced_squares :
    ([Side.sente, Side.gote].map fun sd => (Code.all.map fun c => (forcedSquares sd c).length).sum) = [362, 362]
    ∧ ((Code.ofSfen? "RH").map fun c => (forcedSquares .sente c, forcedSquares .gote c)) = some (["1a"], ["36jj"])
    ∧ ((Code.ofSfen? "LC").map fun c => (forcedSquares .sente c, forcedSquares .gote c)) = some (["36a"], ["1jj"]) := by
  native_decide

/-- (native_decide) In the initial position no piece stands on a square where
it would have to promote. -/
theorem p4_start_not_stuck :
    ((startBoard.pieces .std).all fun e => !mustPromote .std e.2 e.1) = true := by native_decide

/-- 9.3-4 (general). A move that could have promoted and did not leaves its
piece on a square from which it has a move on an empty board. Together with
the three facts above: on the real board no piece ever stands where it could
never move again (§6 "Pieces with no further move: these never arise"). -/
theorem p4_enforced {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMovesRaw g pos)
    {p : Piece} (hp : pos.board m.src = some p) (he : promoEligible g p m = true)
    (hn : m.promote = false) : mustPromote g p m.dest = false :=
  forced_promotion_enforced h hp he hn

/-! ## 9.3-5  Tiers -/

/-- 9.3-5a (general, trivial). Tiers are natural numbers, hence totally ordered. -/
theorem p5_tiers_total (p q : Piece) : p.tier ≤ q.tier ∨ q.tier ≤ p.tier := Nat.le_total _ _

/-- 9.3-5b (general). No legal move — range capture included — removes a royal
of the side that makes it. -/
theorem p5_own_royal_safe {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMovesRaw g pos)
    {q : Sq} {r : Piece} (hq : q ∈ m.captured) (hr : pos.board q = some r) (hs : r.side = pos.turn) :
    r.royal = false := own_royal_never_captured h hq hr hs

/-- (decide) Every piece with a range-capture move has tier 1, 2 or 3; every
piece of tier 1–3 has a range-capture move; tier 4 is exactly the royals. -/
theorem p5_tier_table : ∀ c : Code, ∀ pr : Bool,
    let p : Piece := ⟨.sente, c, pr⟩
    p.wellFormed = true →
      ((p.move.rangecap ≠ [] ↔ (1 ≤ p.tier ∧ p.tier ≤ 3)) ∧ (p.royal = true ↔ p.tier = 4)) := by
  decide +kernel

/-! ## 9.3-6  Royals -/

/-- (native_decide) Each side starts with three potential royals: `KI`, `CP`, `DE`. -/
theorem start_potential_royals :
    startPosition.board.count .std (potRoyal .sente) = 3
    ∧ startPosition.board.count .std (potRoyal .gote) = 3 := by native_decide

/-- 9.3-6a (general, on top of `start_potential_royals`). In every position
reachable from the initial position by legal moves, each side has at most 3 royals. -/
theorem p6_at_most_three_royals {pos : Position} (h : Reachable .std startPosition pos) (sd : Side) :
    pos.board.royalCount .std sd ≤ 3 := by
  have := reachable_royals_le h sd
  cases sd
  · rw [start_potential_royals.1] at this; exact this
  · rw [start_potential_royals.2] at this; exact this

/-- 9.3-6b (general). A side cannot lose its last royal by its own move: if the
side to move has a royal, it has one after any legal move. Hence a game that
ends by capture of royals ends with the *opponent* of the mover at 0 royals and
the mover at 1 or more; both sides are never at 0. -/
theorem p6_mover_keeps_a_royal {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMovesRaw g pos)
    {q : Sq} {r : Piece} (hr : pos.board q = some r) (hs : r.side = pos.turn) (hroyal : r.royal = true) :
    ∃ q' r', (applyMove pos.board m) q' = some r' ∧ r'.side = pos.turn ∧ r'.royal = true :=
  mover_keeps_a_royal h hr hs hroyal

/-- 9.3-6c (general). "A game that ends by capture ends with exactly one side
at 0 royals": the side that makes a move has a royal after it if it had one
before. The game stops at the first position in which a side has no royal, so
that side is the one that did not move, and the mover has at least one. -/
theorem p6_capture_end_one_side_at_zero {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos) (h1 : pos.board.royalCount g pos.turn ≠ 0) :
    (applyMove pos.board m).royalCount g pos.turn ≠ 0 := mover_royalCount_ne_zero h h1

/-! ## 9.3-8  The Free eagle's landing sequences -/

/-- Non-empty proper prefixes of a sequence. -/
def prefixesOf (q : List Nat) : List (List Nat) := (List.range (q.length - 1)).map fun k => q.take (k + 1)

/-- 9.3-8 (decide). Both tables are closed under stopping part-way: every
non-empty prefix of a listed sequence is listed. -/
theorem p8_fe_prefix_closed :
    (feOther.all fun q => (prefixesOf q).all feOther.contains) = true
    ∧ (feDiagFwd.all fun q => (prefixesOf q).all feDiagFwd.contains) = true := by decide +kernel

/-- All landing sequences with steps of length 1..`j` (forwards or backwards
along the line), total length of the steps at most `budget`, never going behind
the start, and ending as soon as the start square is reached again. -/
def feGenerate (j budget : Nat) : List (List Nat) :=
  let rec go : Nat → Nat → Nat → List Nat → List (List Nat)
    | 0, _, _, _ => []
    | fuel + 1, pos, left, acc =>
      (List.range j).flatMap fun i =>
        let step := i + 1
        if step ≤ left then
          let fwd := acc ++ [pos + step]
          let up := fwd :: go fuel (pos + step) (left - step) fwd
          let down :=
            if step ≤ pos ∧ acc ≠ [] then
              let back := acc ++ [pos - step]
              back :: (if pos - step = 0 then [] else go fuel (pos - step) (left - step) back)
            else []
          up ++ down
        else []
  go (budget + 1) 0 budget []

/-- (native_decide) A closed form for the two tables. Diagonally forward: every
sequence of steps of 1 to 3 squares with total step length at most 4.
Elsewhere: steps of 1 to 2 squares, total at most 3. The tables contain exactly
these sequences — nothing is missing and nothing is extra under this reading
("4 moves' worth" / "3 moves' worth"). -/
theorem p8_fe_closed_form :
    sameSet (feGenerate 2 3) feOther = true ∧ (feGenerate 2 3).length = feOther.length
    ∧ sameSet (feGenerate 3 4) feDiagFwd = true ∧ (feGenerate 3 4).length = feDiagFwd.length := by
  native_decide

/-- (decide) The most squares one sequence can capture on: 3 and 4 (§6:
"at most 4 diagonally forward, at most 3 in the other directions"). -/
theorem p8_fe_max_captures :
    (feOther.map fun q => (q.filter (· ≠ 0)).eraseDups.length).foldl max 0 = 3
    ∧ (feDiagFwd.map fun q => (q.filter (· ≠ 0)).eraseDups.length).foldl max 0 = 4 := by decide +kernel

/-! ## 9.3-10  Check -/

/-- 9.3-10a (general). A side that loses by having its royals captured was in
check immediately before the capturing move. -/
theorem p10_loser_was_in_check {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMovesRaw g pos)
    (h1 : pos.board.royalCount g pos.turn.opp ≠ 0)
    (h0 : (applyMove pos.board m).royalCount g pos.turn.opp = 0) :
    inCheck g pos.board pos.turn.opp = true := loser_was_in_check h h1 h0

/-- 9.3-10b (general). A move that captures two or more royals is made by a
piece with the lion move or by the Free eagle. -/
theorem p10_multi_royal_capture {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMovesRaw g pos)
    {p : Piece} (hp : pos.board m.src = some p)
    (h2 : 2 ≤ m.captured.countP (royalAt pos.board)) :
    p.move.lion = true ∨ p.move.special = .freeEagle := by
  cases hl : p.move.lion with
  | true => exact Or.inl rfl
  | false =>
    by_cases hfe : p.move.special = .freeEagle
    · exact Or.inr hfe
    · have := at_most_one_royal_captured h hp hl hfe
      omega

/-- (native_decide) The pieces with the lion move are the Lion (`LI`, `+EB`),
Furious fiend (`+LI`), Lion hawk (`LH`) and Buddhist spirit (`+DS`); the Free
eagle's move belongs to `FE` alone. -/
theorem p10_multi_capturers :
    ((allPieces .sente).filter fun p => p.move.lion || p.move.special == .freeEagle).map (·.bareNotation)
      = ["LI", "+LI", "+DS", "+EB", "FE", "LH"] := by native_decide

/-! ## Further properties -/

/-- (native_decide) Of the pieces that can land more than once in a move (lion
move, Free eagle), only the unpromoted Lion `LI` can promote. The clause of §4
about promotion after a multi-step move therefore concerns `LI` only; the Free
eagle, which §4 names as an example, cannot promote at all. -/
theorem multi_step_promoters :
    ((allPieces .sente).filter fun p =>
      (p.move.lion || p.move.special == .freeEagle) && p.canPromote).map (·.bareNotation) = ["LI"] := by
  native_decide

/-- (decide) A kind with a range-capture move has no other move along the same
line: no slide, flying slide or hook in a `#` direction, no leap along it, no
lion move and no special move. So a move string `<from><to>` of such a piece
never has to choose between capturing the pieces in between and not. -/
theorem range_capture_unambiguous : ∀ k : Kind,
    let m := k.info.move
    m.rangecap ≠ [] →
      (m.rangecap.all fun d =>
        !(m.slides.map (·.1)).contains d && !m.fly.contains d && !m.jump3.contains d
        && m.leaps.all fun v => !(List.range 36).any fun n => v == (d.vec.1 * (n + 1 : Nat), d.vec.2 * (n + 1 : Nat))) = true
      ∧ m.hook = [] ∧ m.lion = false ∧ m.special = .none := by
  decide +kernel

/-- (native_decide) §6 "two Pawns / two Go-betweens on one file": the Pawn and the
Go-between move only straight forward or backward, and no piece promotes to
either. (Together with `pawn_files_distinct` this gives the claim of §6: they
never leave their files, and no new ones appear.) -/
theorem pawns_stay_on_file : ∀ k : Kind,
    (k.info.sfen = some "PA" ∨ k.info.sfen = some "GB") →
      let m := k.info.move
      (m.slides.all fun e => e.1 = .F ∨ e.1 = .B) = true ∧ m.leaps = [] ∧ m.fly = [] ∧ m.jump3 = []
      ∧ m.rangecap = [] ∧ m.hook = [] ∧ m.lion = false ∧ m.special = .none ∧ k.info.promotedFrom = [] := by
  native_decide

/-- (native_decide) In the initial position no two Pawns of a side share a
file, and no two Go-betweens of a side share a file. -/
theorem pawn_files_distinct :
    ([Side.sente, Side.gote].all fun sd => ["PA", "GB"].all fun c =>
      let files := ((startBoard.pieces .std).filter fun e => e.2.side == sd && e.2.code.info.sfen == c).map (·.1.file)
      files.eraseDups.length == files.length) = true := by native_decide

/-- Left-right mirror image of a structured move. -/
def mirrorDir : Dir → Dir
  | .L => .R | .R => .L | .FL => .FR | .FR => .FL | .BL => .BR | .BR => .BL | d => d

def mirrorMove (m : MoveSpec) : MoveSpec :=
  { m with slides := m.slides.map fun e => (mirrorDir e.1, e.2), leaps := m.leaps.map fun v => (-v.1, v.2),
           fly := m.fly.map mirrorDir, jump3 := m.jump3.map mirrorDir,
           rangecap := m.rangecap.map mirrorDir, hook := m.hook.map mirrorDir }

/-- (native_decide) §5.7 and §2: the handed pieces are mirror images of each
other, unpromoted and promoted: Left/Right mountain eagle, general (and army),
chariot (and iron chariot), tiger, dragon, Howling dog (and Left/Right dog). -/
theorem handed_pairs_mirror :
    ([("LM", "RM"), ("LE", "RI"), ("+LE", "+RI"), ("LC", "RH"), ("+LC", "+RH"), ("LT", "RT"),
      ("LN", "RN"), ("HL", "HR"), ("+HL", "+HR")].all fun (l, r) =>
      match kindOfNotation? l, kindOfNotation? r with
      | some a, some b => sameMove (mirrorMove a.info.move) b.info.move
      | _, _ => false) = true := by native_decide

/-- (native_decide) Square names: printing and parsing are inverse on all 1296 squares. -/
theorem square_names_roundtrip :
    (allSquares .std).all (fun s => Sq.parse? s.name == some s) = true := by native_decide

end Taikyoku.Check
