/-
List and board lemmas used by the general proofs.
-/
import Taikyoku.Game

namespace Taikyoku

theorem mem_allSquares {g : Geom} {s : Sq} : s ∈ allSquares g ↔ onBoard g s = true := by
  simp only [allSquares, List.mem_flatMap, List.mem_map, List.mem_range, onBoard,
    Bool.and_eq_true, decide_eq_true_eq]
  constructor
  · rintro ⟨r, hr, f, hf, rfl⟩
    simp only
    omega
  · rintro ⟨⟨⟨h1, h2⟩, h3⟩, h4⟩
    refine ⟨(s.rank - 1).toNat, by omega, (s.file - 1).toNat, by omega, ?_⟩
    cases s with
    | mk f r =>
      simp only [Sq.mk.injEq] at *
      constructor <;> omega

theorem nodup_allSquares (g : Geom) : (allSquares g).Nodup := by
  unfold allSquares List.Nodup
  rw [List.pairwise_flatMap]
  constructor
  · intro r _
    rw [List.pairwise_map]
    exact List.Pairwise.imp (fun {a b} (h : a ≠ b) => by
      simp only [ne_eq, Sq.mk.injEq, not_and]; omega) List.nodup_range
  · exact List.Pairwise.imp (fun {a b} (h : a ≠ b) => by
      intro x hx y hy
      simp only [List.mem_map, List.mem_range] at hx hy
      obtain ⟨_, _, rfl⟩ := hx
      obtain ⟨_, _, rfl⟩ := hy
      simp only [ne_eq, Sq.mk.injEq, not_and]; omega) List.nodup_range

/-- Pointwise `≤` with a strict point gives a strict inequality of counts. -/
theorem countP_lt_of_strict {α} {P P' : α → Bool} {a : α} :
    ∀ {l : List α}, a ∈ l → P a = true → P' a = false →
      (∀ x ∈ l, P' x = true → P x = true) → l.countP P' < l.countP P := by
  intro l
  induction l with
  | nil => intro h; cases h
  | cons x xs ih =>
    intro ha hPa hP'a h
    have hmono : xs.countP P' ≤ xs.countP P :=
      List.countP_mono_left fun y hy => h y (List.mem_cons_of_mem _ hy)
    have hx := h x (List.mem_cons_self ..)
    rw [List.countP_cons, List.countP_cons]
    rcases List.mem_cons.mp ha with rfl | ha'
    · simp only [hPa, hP'a, ↓reduceIte, Bool.false_eq_true]
      omega
    · have := ih ha' hPa hP'a fun y hy => h y (List.mem_cons_of_mem _ hy)
      by_cases hp' : P' x = true
      · simp only [hp', hx hp', ↓reduceIte]; omega
      · have hf : P' x = false := by simpa using hp'
        simp only [hf, Bool.false_eq_true, ↓reduceIte]
        split <;> omega

/-- Dropping one point from a predicate lowers the count on a duplicate-free
list by at most one. -/
theorem countP_le_succ_of_nodup {α} [DecidableEq α] {P' : α → Bool} {c : α} :
    ∀ {l : List α}, l.Nodup →
      l.countP P' ≤ l.countP (fun x => P' x && !decide (x = c)) + 1 := by
  intro l
  induction l with
  | nil => intro _; simp
  | cons x xs ih =>
    intro hn
    obtain ⟨hx, hn'⟩ := List.nodup_cons.mp hn
    rw [List.countP_cons, List.countP_cons]
    by_cases hxc : x = c
    · subst hxc
      have : xs.countP P' ≤ xs.countP (fun y => P' y && !decide (y = x)) :=
        List.countP_mono_left fun y hy hp => by
          have : y ≠ x := fun e => hx (e ▸ hy)
          simp [hp, this]
      have e : (P' x && !decide (x = x)) = false := by simp
      rw [e]
      simp only [Bool.false_eq_true, ↓reduceIte]
      split <;> omega
    · have := ih hn'
      have e : (P' x && !decide (x = c)) = P' x := by simp [hxc]
      rw [e]
      split <;> omega

/-- The counting step behind "a move never increases the number of pieces with
a given property": one point `a` loses the property, at most one other point
`c` gains it. -/
theorem countP_le_of_swap {α} [DecidableEq α] {P P' : α → Bool} {a c : α} {l : List α}
    (hn : l.Nodup) (ha : a ∈ l) (hPa : P a = true) (hP'a : P' a = false)
    (h : ∀ x ∈ l, x ≠ c → P' x = true → P x = true) : l.countP P' ≤ l.countP P := by
  have h1 := countP_le_succ_of_nodup (P' := P') (c := c) hn
  have h2 : l.countP (fun x => P' x && !decide (x = c)) < l.countP P :=
    countP_lt_of_strict ha hPa (by simp [hP'a]) fun x hx hp => by
      simp only [Bool.and_eq_true, Bool.not_eq_true', decide_eq_false_iff_not] at hp
      exact h x hx hp.2 hp.1
  omega

end Taikyoku
