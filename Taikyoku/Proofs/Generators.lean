/-
What every generated move satisfies, proved for all boards, squares and pieces.

`Good` collects the facts the game-level theorems need:
the move starts where the piece stands, lands only on the board and never on a
friendly piece, removes only enemy pieces or (range capture) pieces of lower
tier than the mover, and captures every enemy piece it lands on.
-/
import Taikyoku.Proofs.Lists

namespace Taikyoku

/-- Invariant of a generated move of a piece of side `sd` and tier `T` on `s`. -/
structure Good (g : Geom) (b : Board) (sd : Side) (T : Nat) (s : Sq) (m : GMove) : Prop where
  src : m.src = s
  ne : m.path ≠ []
  /-- every landing square is the start square, or on the board and not friendly -/
  land : ∀ q ∈ m.path, q = s ∨ (onBoard g q = true ∧ ∀ r, b q = some r → r.side ≠ sd)
  /-- every removed piece is an enemy, or has lower tier than the mover -/
  cap : ∀ q ∈ m.captured, ∃ r, b q = some r ∧ (r.side ≠ sd ∨ r.tier < T)
  /-- an enemy piece on a landing square is captured -/
  capLand : ∀ q ∈ m.path, q ≠ s → ∀ r, b q = some r → r.side ≠ sd → q ∈ m.captured

/-- The square holds a piece of tier at least `T`. -/
def highAt (b : Board) (T : Nat) (q : Sq) : Bool :=
  match b q with
  | some r => decide (T ≤ r.tier)
  | none => false

/-- The move removes at most one piece of tier `T` or more. -/
def SingleHigh (b : Board) (T : Nat) (m : GMove) : Prop := m.captured.countP (highAt b T) ≤ 1

theorem singleHigh_of_length {b : Board} {T : Nat} {m : GMove} (h : m.captured.length ≤ 1) :
    SingleHigh b T m := Nat.le_trans List.countP_le_length h

section
variable {g : Geom} {b : Board} {sd : Side} {s : Sq} {T : Nat}

theorem good_empty {q : Sq} (hq : onBoard g q = true) (hb : b q = none) :
    Good g b sd T s ⟨s, [q], [], false⟩ where
  src := rfl
  ne := by simp
  land := by
    intro x hx
    simp only [List.mem_singleton] at hx
    subst hx
    exact Or.inr ⟨hq, by intro r hr; rw [hb] at hr; cases hr⟩
  cap := by intro x hx; cases hx
  capLand := by
    intro x hx _ r hr
    simp only [List.mem_singleton] at hx
    subst hx
    rw [hb] at hr; cases hr

theorem good_take {q : Sq} {r : Piece} (hq : onBoard g q = true) (hb : b q = some r)
    (hr : r.side ≠ sd) : Good g b sd T s ⟨s, [q], [q], false⟩ where
  src := rfl
  ne := by simp
  land := by
    intro x hx
    simp only [List.mem_singleton] at hx
    subst hx
    exact Or.inr ⟨hq, by intro r' h'; rw [hb] at h'; cases h'; exact hr⟩
  cap := by
    intro x hx
    simp only [List.mem_singleton] at hx
    subst hx
    exact ⟨r, hb, Or.inl hr⟩
  capLand := by intro x hx _ _ _ _; exact hx

theorem slideGo_good (o : Sq) (d : Int × Int) :
    ∀ (fuel i : Nat) (m : GMove), m ∈ slideGo g b sd s o d fuel i →
      Good g b sd T s m ∧ m.captured.length ≤ 1 := by
  intro fuel
  induction fuel with
  | zero => intro i m h; simp [slideGo] at h
  | succ n ih =>
    intro i m h
    simp only [slideGo] at h
    by_cases hq : onBoard g (o.add d i) = true
    · simp only [hq, ↓reduceIte] at h
      cases hb : b.get (o.add d i) with
      | none =>
        simp only [hb] at h
        rcases List.mem_cons.mp h with rfl | h
        · exact ⟨good_empty hq hb, by simp⟩
        · exact ih _ _ h
      | some r =>
        simp only [hb] at h
        by_cases hr : r.side = sd
        · simp [hr] at h
        · simp only [hr, ↓reduceIte, List.mem_singleton] at h
          subst h
          exact ⟨good_take hq hb hr, by simp⟩
    · simp [hq] at h

theorem flyGo_good (limit : Option Nat) (d : Int × Int) :
    ∀ (fuel i j : Nat) (m : GMove), m ∈ flyGo g b sd s limit d fuel i j →
      Good g b sd T s m ∧ m.captured.length ≤ 1 := by
  intro fuel
  induction fuel with
  | zero => intro i j m h; simp [flyGo] at h
  | succ n ih =>
    intro i j m h
    simp only [flyGo] at h
    by_cases hq : onBoard g (s.add d i) = true
    · simp only [hq, ↓reduceIte] at h
      cases hb : b.get (s.add d i) with
      | none =>
        simp only [hb] at h
        rcases List.mem_cons.mp h with rfl | h
        · exact ⟨good_empty hq hb, by simp⟩
        · exact ih _ _ _ h
      | some r =>
        simp only [hb] at h
        have hrest : ∀ m, m ∈ (if canJump limit j = true
            then flyGo g b sd s limit d n (i + 1) (j + 1) else []) →
            Good g b sd T s m ∧ m.captured.length ≤ 1 := by
          intro m hm
          by_cases hc : canJump limit j = true
          · simp only [hc, ↓reduceIte] at hm
            exact ih _ _ _ hm
          · simp only [hc] at hm
            cases hm
        by_cases hr : r.side = sd
        · simp only [hr, ↓reduceIte] at h
          exact hrest _ h
        · simp only [hr, ↓reduceIte] at h
          rcases List.mem_cons.mp h with rfl | h
          · exact ⟨good_take hq hb hr, by simp⟩
          · exact hrest _ h
    · simp [hq] at h

theorem countP_highAt_low {J : List Sq} (hJ : ∀ x ∈ J, ∃ r, b x = some r ∧ r.tier < T) :
    J.countP (highAt b T) = 0 := by
  rw [List.countP_eq_zero]
  intro x hx
  obtain ⟨r, hr, hlt⟩ := hJ x hx
  have : b.get x = some r := hr
  simp only [highAt, this, decide_eq_true_eq]
  omega

theorem rangeGo_good (d : Int × Int) :
    ∀ (fuel i : Nat) (J : List Sq) (m : GMove),
      (∀ x ∈ J, ∃ r, b x = some r ∧ r.tier < T) →
      m ∈ rangeGo g b sd s T d fuel i J → Good g b sd T s m ∧ SingleHigh b T m := by
  intro fuel
  induction fuel with
  | zero => intro i J m _ h; simp [rangeGo] at h
  | succ n ih =>
    intro i J m hJ h
    simp only [rangeGo] at h
    by_cases hq : onBoard g (s.add d i) = true
    · simp only [hq, ↓reduceIte] at h
      cases hb : b.get (s.add d i) with
      | none =>
        simp only [hb] at h
        rcases List.mem_cons.mp h with rfl | h
        · refine ⟨⟨rfl, by simp, ?_, ?_, ?_⟩, ?_⟩
          · intro x hx
            simp only [List.mem_singleton] at hx
            subst hx
            exact Or.inr ⟨hq, by intro r hr; rw [hb] at hr; cases hr⟩
          · intro x hx
            obtain ⟨r, hr, hlt⟩ := hJ x hx
            exact ⟨r, hr, Or.inr hlt⟩
          · intro x hx _ r hr
            simp only [List.mem_singleton] at hx
            subst hx
            rw [hb] at hr; cases hr
          · show List.countP (highAt b T) J ≤ 1
            rw [countP_highAt_low hJ]; omega
        · exact ih _ _ _ hJ h
      | some r =>
        simp only [hb] at h
        by_cases hlow : r.tier < T
        · simp only [hlow, ↓reduceIte] at h
          have hJ' : ∀ x ∈ J ++ [s.add d i], ∃ r, b x = some r ∧ r.tier < T := by
            intro x hx
            rcases List.mem_append.mp hx with hx | hx
            · exact hJ x hx
            · simp only [List.mem_singleton] at hx
              subst hx
              exact ⟨r, hb, hlow⟩
          rcases List.mem_append.mp h with h | h
          · by_cases hr : r.side = sd
            · simp [hr] at h
            · simp only [hr, ↓reduceIte, List.mem_singleton] at h
              subst h
              refine ⟨⟨rfl, by simp, ?_, ?_, ?_⟩, ?_⟩
              · intro x hx
                simp only [List.mem_singleton] at hx
                subst hx
                exact Or.inr ⟨hq, by intro r' h'; rw [hb] at h'; cases h'; exact hr⟩
              · intro x hx
                obtain ⟨r', hr', hlt⟩ := hJ' x hx
                exact ⟨r', hr', Or.inr hlt⟩
              · intro x hx _ _ _ _
                simp only [List.mem_singleton] at hx
                subst hx
                simp
              · show List.countP (highAt b T) (J ++ [s.add d i]) ≤ 1
                rw [countP_highAt_low hJ']; omega
          · exact ih _ _ _ hJ' h
        · simp only [hlow, ↓reduceIte] at h
          by_cases hc : r.side ≠ sd ∧ J = []
          · simp only [hc, ne_eq, not_false_eq_true, and_self, ↓reduceIte, List.mem_singleton] at h
            subst h
            exact ⟨good_take hq hb hc.1, singleHigh_of_length (by simp)⟩
          · simp only [hc, ↓reduceIte] at h
            cases h
    · simp [hq] at h

theorem hookGo_good (d : Int × Int) :
    ∀ (fuel i : Nat) (m : GMove), m ∈ hookGo g b sd s d fuel i →
      Good g b sd T s m ∧ m.captured.length ≤ 1 := by
  intro fuel
  induction fuel with
  | zero => intro i m h; simp [hookGo] at h
  | succ n ih =>
    intro i m h
    simp only [hookGo] at h
    by_cases hq : onBoard g (s.add d i) = true
    · simp only [hq, ↓reduceIte] at h
      cases hb : b.get (s.add d i) with
      | none =>
        simp only [hb] at h
        rcases List.mem_cons.mp h with rfl | h
        · exact ⟨good_empty hq hb, by simp⟩
        · rcases List.mem_append.mp h with h | h
          · rcases List.mem_append.mp h with h | h
            · exact slideGo_good _ _ _ _ _ h
            · exact slideGo_good _ _ _ _ _ h
          · exact ih _ _ h
      | some r =>
        simp only [hb] at h
        by_cases hr : r.side = sd
        · simp [hr] at h
        · simp only [hr, ↓reduceIte, List.mem_singleton] at h
          subst h
          exact ⟨good_take hq hb hr, by simp⟩
    · simp [hq] at h

theorem landable_iff {q : Sq} :
    landable g b sd q = true ↔ onBoard g q = true ∧ ∀ r, b q = some r → r.side ≠ sd := by
  unfold landable
  cases hb : b.get q with
  | none => simp
  | some r => simp

theorem mem_capAt {x q : Sq} :
    x ∈ capAt b sd q ↔ x = q ∧ ∃ r, b q = some r ∧ r.side ≠ sd := by
  unfold capAt
  cases hb : b.get q with
  | none => simp
  | some r =>
    by_cases hr : r.side = sd
    · simp [hr]
    · simp [hr]

theorem capAt_length_le {q : Sq} : (capAt b sd q).length ≤ 1 := by
  unfold capAt
  cases hb : b.get q with
  | none => simp
  | some r => simp only; split <;> simp

/-- A move given by its landing squares, capturing exactly the enemy pieces landed on. -/
theorem good_of_path {path caps : List Sq} (hne : path ≠ [])
    (hland : ∀ q ∈ path, q = s ∨ landable g b sd q = true)
    (h1 : ∀ x ∈ caps, ∃ r, b x = some r ∧ r.side ≠ sd)
    (h2 : ∀ q ∈ path, q ≠ s → ∀ r, b q = some r → r.side ≠ sd → q ∈ caps) :
    Good g b sd T s ⟨s, path, caps, false⟩ where
  src := rfl
  ne := hne
  land := by
    intro q hq
    rcases hland q hq with h | h
    · exact Or.inl h
    · exact Or.inr (landable_iff.mp h)
  cap := by
    intro x hx
    obtain ⟨r, hr, hs⟩ := h1 x hx
    exact ⟨r, hr, Or.inl hs⟩
  capLand := h2

theorem good_single {q : Sq} (hq : landable g b sd q = true) :
    Good g b sd T s ⟨s, [q], capAt b sd q, false⟩ :=
  good_of_path (by simp)
    (by intro x hx; simp only [List.mem_singleton] at hx; subst hx; exact Or.inr hq)
    (by intro x hx; exact (mem_capAt.mp hx).1 ▸ (mem_capAt.mp hx).2)
    (by
      intro x hx _ r hr hs
      simp only [List.mem_singleton] at hx
      subst hx
      exact mem_capAt.mpr ⟨rfl, r, hr, hs⟩)

theorem leapMove_good (v : Int × Int) :
    ∀ m ∈ leapMove g b sd s v, Good g b sd T s m ∧ m.captured.length ≤ 1 := by
  intro m h
  simp only [leapMove] at h
  split at h
  next hq =>
    simp only [List.mem_singleton] at h
    subst h
    exact ⟨good_single hq, capAt_length_le⟩
  · cases h

theorem lionMoves_good : ∀ m ∈ lionMoves g b sd s, Good g b sd T s m := by
  intro m h
  simp only [lionMoves, List.mem_append, List.mem_flatMap] at h
  rcases h with (⟨v, _, h⟩ | ⟨v, _, h⟩) | ⟨v, _, h⟩
  · split at h
    next hq => simp only [List.mem_singleton] at h; subst h; exact good_single hq
    · cases h
  · split at h
    next hq => simp only [List.mem_singleton] at h; subst h; exact good_single hq
    · cases h
  · split at h
    next hq1 =>
      simp only [List.mem_flatMap] at h
      obtain ⟨w, _, h⟩ := h
      split at h
      next hret =>
        simp only [List.mem_singleton] at h
        subst h
        rw [hret]
        refine good_of_path (by simp) ?_ ?_ ?_
        · intro x hx
          simp only [List.mem_cons, List.not_mem_nil, or_false] at hx
          rcases hx with rfl | rfl
          · exact Or.inr hq1
          · exact Or.inl rfl
        · intro x hx
          exact (mem_capAt.mp hx).1 ▸ (mem_capAt.mp hx).2
        · intro x hx hne r hr hs
          simp only [List.mem_cons, List.not_mem_nil, or_false] at hx
          rcases hx with rfl | rfl
          · exact mem_capAt.mpr ⟨rfl, r, hr, hs⟩
          · exact absurd rfl hne
      next hret =>
        split at h
        next hq2 =>
          simp only [List.mem_singleton] at h
          subst h
          refine good_of_path (by simp) ?_ ?_ ?_
          · intro x hx
            simp only [List.mem_cons, List.not_mem_nil, or_false] at hx
            rcases hx with rfl | rfl
            · exact Or.inr hq1
            · exact Or.inr hq2
          · intro x hx
            rcases List.mem_append.mp hx with hx | hx
            · exact (mem_capAt.mp hx).1 ▸ (mem_capAt.mp hx).2
            · exact (mem_capAt.mp hx).1 ▸ (mem_capAt.mp hx).2
          · intro x hx _ r hr hs
            simp only [List.mem_cons, List.not_mem_nil, or_false] at hx
            rcases hx with rfl | rfl
            · exact List.mem_append.mpr (Or.inl (mem_capAt.mpr ⟨rfl, r, hr, hs⟩))
            · exact List.mem_append.mpr (Or.inr (mem_capAt.mpr ⟨rfl, r, hr, hs⟩))
        · cases h
    · cases h

/-- §6: a lion move captures at most two pieces. -/
theorem lionMoves_captured_le : ∀ m ∈ lionMoves g b sd s, m.captured.length ≤ 2 := by
  intro m h
  have c1 : ∀ q, (capAt b sd q).length ≤ 1 := fun q => capAt_length_le
  simp only [lionMoves, List.mem_append, List.mem_flatMap] at h
  rcases h with (⟨v, _, h⟩ | ⟨v, _, h⟩) | ⟨v, _, h⟩
  · split at h
    · simp only [List.mem_singleton] at h; subst h; have := c1 (s.add v); simp only; omega
    · cases h
  · split at h
    · simp only [List.mem_singleton] at h; subst h; have := c1 (s.add v); simp only; omega
    · cases h
  · split at h
    · simp only [List.mem_flatMap] at h
      obtain ⟨w, _, h⟩ := h
      split at h
      · simp only [List.mem_singleton] at h; subst h; have := c1 (s.add v); simp only; omega
      · split at h
        · simp only [List.mem_singleton] at h
          subst h
          have h1 := c1 (s.add v)
          have h2 := c1 ((s.add v).add w)
          simp only [List.length_append]
          omega
        · cases h
    · cases h

theorem feMoves_good (d : Int × Int) (seqs : List (List Nat)) :
    ∀ m ∈ feMoves g b sd s d seqs, Good g b sd T s m := by
  intro m h
  simp only [feMoves, List.mem_flatMap] at h
  obtain ⟨sq, _, h⟩ := h
  split at h
  next hc =>
    simp only [List.mem_singleton] at h
    subst h
    obtain ⟨hne, hall⟩ := hc
    refine good_of_path (by simpa using hne) ?_ ?_ ?_
    · intro q hq
      have := List.all_eq_true.mp hall q hq
      simp only [Bool.or_eq_true, decide_eq_true_eq] at this
      exact this
    · intro x hx
      rw [List.mem_eraseDups, List.mem_flatMap] at hx
      obtain ⟨q, _, hx⟩ := hx
      exact (mem_capAt.mp hx).1 ▸ (mem_capAt.mp hx).2
    · intro q hq _ r hr hs
      rw [List.mem_eraseDups, List.mem_flatMap]
      exact ⟨q, hq, mem_capAt.mpr ⟨rfl, r, hr, hs⟩⟩
  · cases h

theorem wdCont_good (v : Int × Int) :
    ∀ m ∈ wdCont g b sd s v, Good g b sd T s m ∧ m.captured.length ≤ 1 := by
  intro m h
  simp only [wdCont] at h
  split at h
  · exact slideGo_good _ _ _ _ _ h
  · cases h

end

/-- Every move of a piece is `Good`; and unless the piece has the lion move or
is the Free eagle, it removes at most one piece of the mover's tier or higher. -/
theorem rawMoves_spec (g : Geom) (b : Board) (s : Sq) (p : Piece) :
    ∀ m ∈ rawMoves g b s p,
      Good g b p.side p.tier s m ∧
        ((p.move.lion = true ∨ p.move.special = .freeEagle) ∨ SingleHigh b p.tier m) := by
  intro m h
  simp only [rawMoves, List.mem_append, List.mem_flatMap] at h
  rcases h with ((((((⟨e, _, h⟩ | ⟨v, _, h⟩) | ⟨d, _, h⟩) | ⟨d, _, h⟩) | ⟨d, _, h⟩) | ⟨d, _, h⟩) | h) | h
  · have := slideGo_good (T := p.tier) _ _ _ _ _ h
    exact ⟨this.1, Or.inr (singleHigh_of_length this.2)⟩
  · have := leapMove_good (T := p.tier) _ _ h
    exact ⟨this.1, Or.inr (singleHigh_of_length this.2)⟩
  · have := flyGo_good (T := p.tier) _ _ _ _ _ _ h
    exact ⟨this.1, Or.inr (singleHigh_of_length this.2)⟩
  · have := flyGo_good (T := p.tier) _ _ _ _ _ _ h
    exact ⟨this.1, Or.inr (singleHigh_of_length this.2)⟩
  · have := rangeGo_good (T := p.tier) _ _ _ _ _ (by intro x hx; cases hx) h
    exact ⟨this.1, Or.inr this.2⟩
  · have := hookGo_good (T := p.tier) _ _ _ _ h
    exact ⟨this.1, Or.inr (singleHigh_of_length this.2)⟩
  · split at h
    next hl => exact ⟨lionMoves_good _ h, Or.inl (Or.inl hl)⟩
    · cases h
  · split at h
    · cases h
    · simp only [List.mem_flatMap] at h
      obtain ⟨v, _, h⟩ := h
      have := wdCont_good (T := p.tier) _ _ h
      exact ⟨this.1, Or.inr (singleHigh_of_length this.2)⟩
    next hfe =>
      simp only [List.mem_flatMap] at h
      obtain ⟨d, _, h⟩ := h
      exact ⟨feMoves_good _ _ _ h, Or.inl (Or.inr hfe)⟩

end Taikyoku
