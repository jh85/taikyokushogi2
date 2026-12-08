/-
Move generation (spec §3 "Move notation", §4, §5).

Every generator returns `GMove`s: the squares landed on, in order, and the
squares whose pieces the move removes. The generators follow the wording of the
spec one move type at a time; `rawMoves` puts them together for one piece.
-/
import Std.Data.HashMap
import Std.Data.HashSet
import Taikyoku.Board

namespace Taikyoku

/-- A generated move.

* `src`, `path`, `promote` are exactly what the move notation of spec §7.5
  records: the start square, the squares landed on in order (one square for
  every move type except the lion move and the Free eagle's multi-step move),
  and the promotion mark.
* `captured` is the set of squares emptied by the move apart from `src`:
  the enemy pieces landed on and, for range capture, every piece jumped over. -/
structure GMove where
  src : Sq
  path : List Sq
  captured : List Sq
  promote : Bool
  deriving DecidableEq, Repr, Inhabited

/-- The square the piece ends on. -/
def GMove.dest (m : GMove) : Sq := m.path.getLastD m.src

section Generators

variable (g : Geom) (b : Board) (sd : Side) (s : Sq)

/-- §3: a destination must be on the board and must not hold a friendly piece. -/
def landable (q : Sq) : Bool :=
  onBoard g q && (match b q with
    | some r => decide (r.side ≠ sd)
    | none => true)

/-- `[q]` if `q` holds an enemy piece, else `[]`. -/
def capAt (q : Sq) : List Sq :=
  match b q with
  | some r => if r.side ≠ sd then [q] else []
  | none => []

/-- §3 `F3`, `F*`: slide from `o` in board direction `d`, squares `i, i+1, …`,
at most `fuel` of them. Stops at the edge, in front of a friendly piece, and on
the first enemy piece (capturing it). The moving piece stands on `s`; `o = s`
except for the second leg of a hook move. -/
def slideGo (o : Sq) (d : Int × Int) : Nat → Nat → List GMove
  | 0, _ => []
  | fuel + 1, i =>
    let q := o.add d i
    if onBoard g q then
      match b q with
      | none => ⟨s, [q], [], false⟩ :: slideGo o d fuel (i + 1)
      | some r => if r.side = sd then [] else [⟨s, [q], [q], false⟩]
    else []

/-- §3 `F!2`, `!(1,2)`: leap to `s + v` over anything in between. -/
def leapMove (v : Int × Int) : List GMove :=
  let q := s.add v
  if landable g b sd q then [⟨s, [q], capAt b sd q, false⟩] else []

/-- §5.4: may one more piece be jumped, `j` having been jumped already? -/
def canJump : Option Nat → Nat → Bool
  | none, _ => true
  | some n, j => decide (j < n)

/-- §5.4 `F~` (`limit = none`) and `F~3` (`limit = some 3`): flying slide.
Any square along the line that is empty or holds an enemy piece can be landed
on; pieces of either side are jumped over without being captured; with a limit,
at most that many pieces are jumped. `j` counts the pieces jumped so far. -/
def flyGo (limit : Option Nat) (d : Int × Int) : Nat → Nat → Nat → List GMove
  | 0, _, _ => []
  | fuel + 1, i, j =>
    let q := s.add d i
    if onBoard g q then
      match b q with
      | none => ⟨s, [q], [], false⟩ :: flyGo limit d fuel (i + 1) j
      | some r =>
        let rest := if canJump limit j then flyGo limit d fuel (i + 1) (j + 1) else []
        if r.side = sd then rest else ⟨s, [q], [q], false⟩ :: rest
    else []

/-- §5.1 `F#`: range capture by a piece of tier `T`. `J` lists the squares of
the pieces jumped so far (all of tier below `T`).

* empty square: may land; everything jumped is captured;
* piece of lower tier: an enemy may be landed on (captured together with
  everything jumped); friend or enemy, it may be jumped over and is then captured;
* piece of equal or higher tier: cannot be jumped; an enemy can be captured by
  landing only if nothing has been jumped before it. -/
def rangeGo (T : Nat) (d : Int × Int) : Nat → Nat → List Sq → List GMove
  | 0, _, _ => []
  | fuel + 1, i, J =>
    let q := s.add d i
    if onBoard g q then
      match b q with
      | none => ⟨s, [q], J, false⟩ :: rangeGo T d fuel (i + 1) J
      | some r =>
        if r.tier < T then
          (if r.side = sd then [] else [⟨s, [q], J ++ [q], false⟩])
            ++ rangeGo T d fuel (i + 1) (J ++ [q])
        else if r.side ≠ sd ∧ J = [] then [⟨s, [q], [q], false⟩]
        else []
    else []

/-- §5.3 `F^`: hook move. Slide in direction `d`; on every empty square reached
the piece may stop, or turn 90 degrees to either side and slide on. It stops
where it captures. The corner is always at least one square from the start. -/
def hookGo (d : Int × Int) : Nat → Nat → List GMove
  | 0, _ => []
  | fuel + 1, i =>
    let q := s.add d i
    if onBoard g q then
      match b q with
      | none =>
        ⟨s, [q], [], false⟩ ::
          (slideGo g b sd s q (-d.2, d.1) g.size 1
            ++ slideGo g b sd s q (d.2, -d.1) g.size 1
            ++ hookGo d fuel (i + 1))
      | some r => if r.side = sd then [] else [⟨s, [q], [q], false⟩]
    else []

/-- The 8 adjacent offsets. -/
def adj8 : List (Int × Int) :=
  [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]

/-- The 16 offsets "two squares away" (§5.2). -/
def ring2 : List (Int × Int) :=
  [(-2, -2), (-1, -2), (0, -2), (1, -2), (2, -2), (-2, -1), (2, -1), (-2, 0), (2, 0),
   (-2, 1), (2, 1), (-2, 2), (-1, 2), (0, 2), (1, 2), (2, 2)]

/-- §5.2 lion move.
* one step to an adjacent square;
* a leap to one of the 16 squares two away, over anything;
* two steps, each to an adjacent square, capturing on either; the second step
  may return to the start (igui if the first step captured, a pass otherwise). -/
def lionMoves : List GMove :=
  adj8.flatMap (fun v =>
    let q := s.add v
    if landable g b sd q then [⟨s, [q], capAt b sd q, false⟩] else [])
  ++ ring2.flatMap (fun v =>
    let q := s.add v
    if landable g b sd q then [⟨s, [q], capAt b sd q, false⟩] else [])
  ++ adj8.flatMap (fun v =>
    let q1 := s.add v
    if landable g b sd q1 then
      adj8.flatMap (fun w =>
        let q2 := q1.add w
        if q2 = s then [⟨s, [q1, q2], capAt b sd q1, false⟩]
        else if landable g b sd q2 then [⟨s, [q1, q2], capAt b sd q1 ++ capAt b sd q2, false⟩]
        else [])
    else [])

/-- §5.6 Free eagle: the landing sequences `seqs` along board direction `d`.
A number `n` in a sequence is the square `s + n·d`; 0 is the start square.
A sequence is playable if every landing square is on the board and none holds a
friendly piece; every enemy piece on a landing square is captured. -/
def feMoves (d : Int × Int) (seqs : List (List Nat)) : List GMove :=
  seqs.flatMap fun sq =>
    let path := sq.map fun (n : Nat) => s.add d (n : Int)
    if sq ≠ [] ∧ path.all (fun q => q = s || landable g b sd q) then
      [⟨s, path, (path.flatMap (capAt b sd)).eraseDups, false⟩]
    else []

/-- §5.5 Wooden dove, the part after the leap: `v` is the board vector of the
leap to the 3rd diagonal square. If that square is empty the piece may go on
for up to 2 more squares as an ordinary slide. (The leap itself, with its
capture on the 3rd square, is the ordinary leap `v`.) -/
def wdCont (v : Int × Int) : List GMove :=
  let q3 := s.add v
  if onBoard g q3 ∧ b q3 = none then slideGo g b sd s q3 (v.1.sign, v.2.sign) 2 1 else []

end Generators

/-- A Wooden dove leap vector: the 3rd square on a diagonal. -/
def isDiag3 (v : Int × Int) : Bool := v.1.natAbs = 3 && v.2.natAbs = 3

/-- All moves of the piece `p` standing on `s`, before promotion is considered
and before the game-end rule cuts multi-step moves short. -/
def rawMoves (g : Geom) (b : Board) (s : Sq) (p : Piece) : List GMove :=
  let ms := p.move
  let sd := p.side
  let n := g.size
  ms.slides.flatMap (fun e => slideGo g b sd s s (sd.delta e.1.vec) (min e.2 n) 1)
  ++ ms.leaps.flatMap (fun v => leapMove g b sd s (sd.delta v))
  ++ ms.fly.flatMap (fun d => flyGo g b sd s none (sd.delta d.vec) n 1 0)
  ++ ms.jump3.flatMap (fun d => flyGo g b sd s (some 3) (sd.delta d.vec) n 1 0)
  ++ ms.rangecap.flatMap (fun d => rangeGo g b sd s p.tier (sd.delta d.vec) n 1 [])
  ++ ms.hook.flatMap (fun d => hookGo g b sd s (sd.delta d.vec) n 1)
  ++ (if ms.lion then lionMoves g b sd s else [])
  ++ (match ms.special with
      | .none => []
      | .woodenDove => (ms.leaps.filter isDiag3).flatMap fun v => wdCont g b sd s (sd.delta v)
      | .freeEagle => Dir.all.flatMap fun d =>
          feMoves g b sd s (sd.delta d.vec) (if d = .FL ∨ d = .FR then Gen.feDiagFwd else Gen.feOther))

/-! ## Game end inside a multi-step move (spec §5.6, §6)

"The game ends the moment the last royal is captured, and the rest of a
multi-step move is not played." A multi-step move one of whose proper prefixes
already captures every royal of the opponent is therefore not a move; the
prefix is. -/

/-- The non-empty proper prefixes of a path. -/
def properPrefixes (path : List Sq) : List (List Sq) :=
  (List.range (path.length - 1)).map fun k => path.take (k + 1)

/-- `oppRoyals` are the squares of the opponent's royals. -/
def cutShort (b : Board) (sd : Side) (oppRoyals : List Sq) (m : GMove) : Bool :=
  !oppRoyals.isEmpty &&
    (properPrefixes m.path).any fun pre => oppRoyals.all fun r => (pre.flatMap (capAt b sd)).contains r

/-! ## Forced promotion (spec §4)

"An unpromoted piece must promote if it would have no move from its
destination square on an empty board." This is the definition; no list of
pieces or ranks is consulted. -/

/-- Does the piece, alone on the board, have a move from `s`? -/
def mobileAlone (g : Geom) (p : Piece) (s : Sq) : Bool :=
  !(rawMoves g (Board.empty.set s (some p)) s p).isEmpty

/-- Forced promotion: an unpromoted piece that would have no move from `dest`
on an empty board. -/
def mustPromote (g : Geom) (p : Piece) (dest : Sq) : Bool :=
  !p.promoted && !mobileAlone g p dest

/-! ### A quicker way to compute `mobileAlone`

`mobileAlone` builds every move of the piece only to see whether there is one.
`hasRawMove` answers the same question and stops at the first ray whose first
square can be entered. The two are proved equal (`hasRawMove_eq`), and the
compiler is told to use the quick one (`mobileAlone_eq_fast`, a `csimp` lemma);
the definition above stays the specification. -/

section Quick

variable (g : Geom) (b : Board) (sd : Side) (s : Sq)

def neSlide (d : Int × Int) (fuel : Nat) : Bool :=
  (decide (0 < fuel) && landable g b sd (s.add d (1 : Nat))) || !(slideGo g b sd s s d fuel 1).isEmpty

def neFly (limit : Option Nat) (d : Int × Int) : Bool :=
  landable g b sd (s.add d (1 : Nat)) || !(flyGo g b sd s limit d g.size 1 0).isEmpty

def neRange (T : Nat) (d : Int × Int) : Bool :=
  landable g b sd (s.add d (1 : Nat)) || !(rangeGo g b sd s T d g.size 1 []).isEmpty

def neHook (d : Int × Int) : Bool :=
  landable g b sd (s.add d (1 : Nat)) || !(hookGo g b sd s d g.size 1).isEmpty

end Quick

/-- `rawMoves g b s p` is not empty. -/
def hasRawMove (g : Geom) (b : Board) (s : Sq) (p : Piece) : Bool :=
  let ms := p.move
  let sd := p.side
  let n := g.size
  ms.slides.any (fun e => neSlide g b sd s (sd.delta e.1.vec) (min e.2 n))
  || ms.leaps.any (fun v => !(leapMove g b sd s (sd.delta v)).isEmpty)
  || ms.fly.any (fun d => neFly g b sd s none (sd.delta d.vec))
  || ms.jump3.any (fun d => neFly g b sd s (some 3) (sd.delta d.vec))
  || ms.rangecap.any (fun d => neRange g b sd s p.tier (sd.delta d.vec))
  || ms.hook.any (fun d => neHook g b sd s (sd.delta d.vec))
  || !(if ms.lion then lionMoves g b sd s else []).isEmpty
  || !(match ms.special with
      | .none => []
      | .woodenDove => (ms.leaps.filter isDiag3).flatMap fun v => wdCont g b sd s (sd.delta v)
      | .freeEagle => Dir.all.flatMap fun d =>
          feMoves g b sd s (sd.delta d.vec) (if d = .FL ∨ d = .FR then Gen.feDiagFwd else Gen.feOther)
      : List GMove).isEmpty

section QuickProofs

variable {g : Geom} {b : Board} {sd : Side} {s : Sq}

theorem size_pos_of_landable {q : Sq} (h : landable g b sd q = true) : 0 < g.size := by
  simp only [landable, onBoard, Bool.and_eq_true, decide_eq_true_eq] at h
  omega

theorem landable_cases {q : Sq} (h : landable g b sd q = true) :
    onBoard g q = true ∧ (b q = none ∨ ∃ r, b q = some r ∧ r.side ≠ sd) := by
  simp only [landable, Bool.and_eq_true] at h
  refine ⟨h.1, ?_⟩
  cases hb : b.get q with
  | none => exact Or.inl rfl
  | some r =>
    have h2 := h.2
    simp only [hb, decide_eq_true_eq] at h2
    exact Or.inr ⟨r, rfl, h2⟩

theorem slideGo_ne_nil {o : Sq} {d : Int × Int} {fuel i : Nat}
    (h : landable g b sd (o.add d i) = true) (hf : 0 < fuel) : slideGo g b sd s o d fuel i ≠ [] := by
  obtain ⟨k, rfl⟩ : ∃ k, fuel = k + 1 := ⟨fuel - 1, by omega⟩
  obtain ⟨hq, hb | ⟨r, hb, hr⟩⟩ := landable_cases h
  · have hb' : b.get (o.add d i) = none := hb
    simp [slideGo, hq, hb']
  · have hb' : b.get (o.add d i) = some r := hb
    simp [slideGo, hq, hb', hr]

theorem flyGo_ne_nil {limit : Option Nat} {d : Int × Int} {fuel i j : Nat}
    (h : landable g b sd (s.add d i) = true) (hf : 0 < fuel) : flyGo g b sd s limit d fuel i j ≠ [] := by
  obtain ⟨k, rfl⟩ : ∃ k, fuel = k + 1 := ⟨fuel - 1, by omega⟩
  obtain ⟨hq, hb | ⟨r, hb, hr⟩⟩ := landable_cases h
  · have hb' : b.get (s.add d i) = none := hb
    simp [flyGo, hq, hb']
  · have hb' : b.get (s.add d i) = some r := hb
    simp [flyGo, hq, hb', hr]

theorem rangeGo_ne_nil {T : Nat} {d : Int × Int} {fuel i : Nat}
    (h : landable g b sd (s.add d i) = true) (hf : 0 < fuel) : rangeGo g b sd s T d fuel i [] ≠ [] := by
  obtain ⟨k, rfl⟩ : ∃ k, fuel = k + 1 := ⟨fuel - 1, by omega⟩
  obtain ⟨hq, hb | ⟨r, hb, hr⟩⟩ := landable_cases h
  · have hb' : b.get (s.add d i) = none := hb
    simp [rangeGo, hq, hb']
  · have hb' : b.get (s.add d i) = some r := hb
    by_cases ht : r.tier < T <;> simp [rangeGo, hq, hb', hr, ht]

theorem hookGo_ne_nil {d : Int × Int} {fuel i : Nat}
    (h : landable g b sd (s.add d i) = true) (hf : 0 < fuel) : hookGo g b sd s d fuel i ≠ [] := by
  obtain ⟨k, rfl⟩ : ∃ k, fuel = k + 1 := ⟨fuel - 1, by omega⟩
  obtain ⟨hq, hb | ⟨r, hb, hr⟩⟩ := landable_cases h
  · have hb' : b.get (s.add d i) = none := hb
    simp [hookGo, hq, hb']
  · have hb' : b.get (s.add d i) = some r := hb
    simp [hookGo, hq, hb', hr]

theorem quick_or {q : Bool} {l : List GMove} (h : q = true → l ≠ []) : (q || !l.isEmpty) = !l.isEmpty := by
  cases hq : q with
  | false => rfl
  | true =>
    have := h hq
    cases l with
    | nil => exact absurd rfl this
    | cons a as => rfl

theorem neSlide_eq (d : Int × Int) (fuel : Nat) :
    neSlide g b sd s d fuel = !(slideGo g b sd s s d fuel 1).isEmpty := by
  unfold neSlide
  apply quick_or
  intro h
  simp only [Bool.and_eq_true, decide_eq_true_eq] at h
  exact slideGo_ne_nil h.2 h.1

theorem neFly_eq (limit : Option Nat) (d : Int × Int) :
    neFly g b sd s limit d = !(flyGo g b sd s limit d g.size 1 0).isEmpty := by
  unfold neFly
  exact quick_or fun h => flyGo_ne_nil h (size_pos_of_landable h)

theorem neRange_eq (T : Nat) (d : Int × Int) :
    neRange g b sd s T d = !(rangeGo g b sd s T d g.size 1 []).isEmpty := by
  unfold neRange
  exact quick_or fun h => rangeGo_ne_nil h (size_pos_of_landable h)

theorem neHook_eq (d : Int × Int) :
    neHook g b sd s d = !(hookGo g b sd s d g.size 1).isEmpty := by
  unfold neHook
  exact quick_or fun h => hookGo_ne_nil h (size_pos_of_landable h)

end QuickProofs

theorem isEmpty_append' {α : Type} (a b : List α) : (a ++ b).isEmpty = (a.isEmpty && b.isEmpty) := by
  cases a <;> rfl

theorem not_isEmpty_flatMap {α β : Type} (l : List α) (f : α → List β) :
    (!(l.flatMap f).isEmpty) = l.any (fun x => !(f x).isEmpty) := by
  induction l with
  | nil => rfl
  | cons a as ih => simp only [List.flatMap_cons, isEmpty_append', Bool.not_and, List.any_cons, ih]

theorem hasRawMove_eq (g : Geom) (b : Board) (s : Sq) (p : Piece) :
    hasRawMove g b s p = !(rawMoves g b s p).isEmpty := by
  simp only [hasRawMove, rawMoves, isEmpty_append', Bool.not_and, not_isEmpty_flatMap,
    neSlide_eq, neFly_eq, neRange_eq, neHook_eq]

/-- The quick computation of `mobileAlone`. -/
def mobileAloneFast (g : Geom) (p : Piece) (s : Sq) : Bool :=
  hasRawMove g (Board.empty.set s (some p)) s p

@[csimp] theorem mobileAlone_eq_fast : @mobileAlone = @mobileAloneFast := by
  funext g p s
  simp only [mobileAlone, mobileAloneFast, hasRawMove_eq]

/-! ## Optional promotion (spec §4) -/

/-- A move can promote if the piece can, and some step of the move starts or
ends in the promotion zone. Every landing square and the start square is the
start or the end of a step, so this is: `src` or some square of `path` is in
the zone. Jumped squares, squares slid through and the corner of a hook move
are not in `path` and do not count. -/
def promoEligible (g : Geom) (p : Piece) (m : GMove) : Bool :=
  p.canPromote && (m.src :: m.path).any (inZone g p.side)

/-- The move without and with promotion, as §4 allows. (The generators always
produce `promote = false`; it is set explicitly here so that this is evident.)
On the real board a square where promotion is forced is always in the zone
(`p4_forced_is_possible`), so forced promotion never meets a move that cannot
promote. -/
def withPromo (g : Geom) (p : Piece) (m : GMove) : List GMove :=
  if promoEligible g p m then
    if mustPromote g p m.dest then [{ m with promote := true }]
    else [{ m with promote := false }, { m with promote := true }]
  else [{ m with promote := false }]

/-- All moves of the piece `p` on `s`. -/
def pieceMoves (g : Geom) (b : Board) (oppRoyals : List Sq) (s : Sq) (p : Piece) : List GMove :=
  ((rawMoves g b s p).filter fun m => !cutShort b p.side oppRoyals m).flatMap (withPromo g p)

/-- Every valid move of the side to move, one entry for every way of making it:
each entry is a valid move string of §7.5 (start square, landing squares, `+`).
The same entry can occur more than once (a hook move by two paths), and
different entries can lead to the same position (route variants of a lion
move). `legalMoves` below lists each move once. -/
def legalMovesRaw (g : Geom) (pos : Position) : List GMove :=
  let oppRoyals := pos.board.royalSquares g pos.turn.opp
  (allSquares g).flatMap fun s =>
    match pos.board s with
    | some p => if p.side = pos.turn then pieceMoves g pos.board oppRoyals s p else []
    | none => []

/-! ## Move strings (spec §7.5) -/

/-- `<from><landing squares…>` with a trailing `+` for promotion. -/
def GMove.toString (m : GMove) : String :=
  m.src.name ++ String.join (m.path.map Sq.name) ++ (if m.promote then "+" else "")

/-! ## One move per resulting position (spec §7.5)

"Two moves are the same move when they lead to the same position, the board
(including any promotion) and the side to move. A move generator lists each
move once, written with its canonical string: the fewest landings, and among
those the string that comes first in ASCII order."

Two valid moves of one position lead to the same board exactly when they have
the same `resultKey` (argued below, and checked on samples against the boards
themselves in `Checks/Canonical.lean`):

* a move that ends on its start square without promoting changes the board only
  by its captures, so its key is the set of captured squares. Two different
  pieces can make such a move with the same result: any two passes, or two
  Lions that capture the same neighbour and step back.
* any other move changes its start square or promotes the piece on it, so the
  start square, the end square, the promotion flag and the set of captured
  squares are all visible in the resulting board. -/

def insertSorted (x : Nat) : List Nat → List Nat
  | [] => [x]
  | y :: ys => if x < y then x :: y :: ys else if x = y then y :: ys else y :: insertSorted x ys

def GMove.resultKey (g : Geom) (m : GMove) : List Nat :=
  let caps := m.captured.foldl (fun acc q => insertSorted (Board.idx g q) acc) []
  if m.dest = m.src && !m.promote then 0 :: caps
  else (if m.promote then 2 else 1) :: Board.idx g m.src :: Board.idx g m.dest :: caps

/-- For every result key, the best move seen so far with its number of landings
and its string. -/
abbrev CanonTable := Std.HashMap (List Nat) (Nat × String × GMove)

/-- §7.5: fewer landings first, then the earlier string in ASCII order. -/
def canonTable (g : Geom) (ms : List GMove) : CanonTable :=
  ms.foldl (fun t m =>
    let k := m.resultKey g
    let len := m.path.length
    let str := m.toString
    match t[k]? with
    | none => t.insert k (len, str, m)
    | some (l, st, _) =>
      if len < l || (len == l && decide (str < st)) then t.insert k (len, str, m) else t) {}

/-- The canonical move with the same result as `m`. -/
def canonicalIn (g : Geom) (t : CanonTable) (m : GMove) : Option GMove :=
  (t[m.resultKey g]?).map (·.2.2)

/-- Keep the first move of every result key. -/
def keepFirst (g : Geom) : Std.HashSet (List Nat) → List GMove → List GMove
  | _, [] => []
  | seen, m :: ms =>
    let k := m.resultKey g
    if seen.contains k then keepFirst g seen ms else m :: keepFirst g (seen.insert k) ms

/-- The legal moves of the side to move, each once, as its canonical
representative (spec §6: no rule restricts a move because of check; there is
no separate pass move). -/
def legalMoves (g : Geom) (pos : Position) : List GMove :=
  let all := legalMovesRaw g pos
  let t := canonTable g all
  keepFirst g {} (all.filter fun m => canonicalIn g t m == some m)

theorem keepFirst_subset {g : Geom} {m : GMove} :
    ∀ (l : List GMove) (seen : Std.HashSet (List Nat)), m ∈ keepFirst g seen l → m ∈ l := by
  intro l
  induction l with
  | nil => intro seen h; simp [keepFirst] at h
  | cons a as ih =>
    intro seen h
    simp only [keepFirst] at h
    split at h
    · exact List.mem_cons_of_mem _ (ih _ h)
    · rcases List.mem_cons.mp h with rfl | h
      · exact List.mem_cons_self
      · exact List.mem_cons_of_mem _ (ih _ h)

/-- Every listed move is a valid move, so everything proved about
`legalMovesRaw` holds for the moves of `legalMoves`. -/
theorem legalMoves_subset {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMoves g pos) :
    m ∈ legalMovesRaw g pos := by
  unfold legalMoves at h
  exact (List.mem_filter.mp (keepFirst_subset _ _ h)).1

end Taikyoku
