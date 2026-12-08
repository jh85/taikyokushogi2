/-
General theorems about the rules: they hold for every board geometry, every
board and every legal move (no enumeration of positions is involved).

The only inputs taken from the data are three facts about the 209 codes
(`tier_le_four`, `royal_tier`, `royal_promote`), each checked by kernel
evaluation (`decide`).
-/
import Taikyoku.Proofs.Generators
import Taikyoku.Start

namespace Taikyoku

/-! ## Facts about the data used below (checked by `decide`) -/

/-- No tier exceeds 4 (JSON `special.range_capture_ranks`). -/
theorem tier_le_four : ∀ c : Code, c.info.tier ≤ 4 ∧ c.info.tierPromoted ≤ 4 := by decide +kernel

/-- Every royal notation has tier 4. -/
theorem royal_tier : ∀ c : Code,
    (c.info.royal = true → c.info.tier = 4) ∧
    (c.info.royalPromoted = true → c.info.tierPromoted = 4) := by decide +kernel

/-- A royal that can promote is still a royal afterwards (`CP` → `+CP`). -/
theorem royal_promote : ∀ c : Code,
    c.info.royal = true → c.info.promo.isSome = true → c.info.royalPromoted = true := by
  decide +kernel

theorem Piece.tier_le (p : Piece) : p.tier ≤ 4 := by
  unfold Piece.tier
  have := tier_le_four p.code
  split <;> omega

theorem Piece.tier_of_royal {p : Piece} (h : p.royal = true) : p.tier = 4 := by
  unfold Piece.tier
  unfold Piece.royal at h
  have := royal_tier p.code
  split at h
  next hp => simp only [hp, ↓reduceIte]; exact this.2 h
  next hp => simp only [hp]; exact this.1 h

theorem Piece.promote_royal {p : Piece} (h : p.royal = true) (hc : p.canPromote = true) :
    p.promote.royal = true := by
  unfold Piece.canPromote at hc
  simp only [Bool.and_eq_true, Bool.not_eq_true'] at hc
  unfold Piece.royal at h
  simp only [hc.1, Bool.false_eq_true, ↓reduceIte] at h
  simp only [Piece.royal, Piece.promote, ↓reduceIte]
  exact royal_promote p.code h hc.2

/-! ## Promotion happens at most once (spec §4 "One promotion only") -/

/-- A promoted piece cannot promote. -/
theorem promote_once (p : Piece) : p.promote.canPromote = false := by
  simp [Piece.canPromote, Piece.promote]

theorem promoted_cannot_promote {p : Piece} (h : p.promoted = true) : p.canPromote = false := by
  simp [Piece.canPromote, h]

/-! ## Structure of legal moves -/

theorem withPromo_spec {g : Geom} {p : Piece} {m0 m : GMove} (h : m ∈ withPromo g p m0) :
    (m = { m0 with promote := false } ∨ (m = { m0 with promote := true } ∧ p.canPromote = true)) := by
  unfold withPromo at h
  split at h
  next he =>
    have hc : p.canPromote = true := by
      unfold promoEligible at he
      simp only [Bool.and_eq_true] at he
      exact he.1
    split at h
    · simp only [List.mem_singleton] at h
      exact Or.inr ⟨h, hc⟩
    · simp only [List.mem_cons, List.not_mem_nil, or_false] at h
      rcases h with h | h
      · exact Or.inl h
      · exact Or.inr ⟨h, hc⟩
  · simp only [List.mem_singleton] at h
    exact Or.inl h

/-- What is known about a legal move `m`: the piece `p` of the side to move
stands on `m.src`, which is a square of the board; the move is `Good`; if it
promotes, `p` can promote; and unless `p` has the lion move or is the Free
eagle, the move removes at most one piece of `p`'s tier or higher. -/
structure LegalInfo (g : Geom) (pos : Position) (m : GMove) (p : Piece) : Prop where
  onBoard : m.src ∈ allSquares g
  piece : pos.board m.src = some p
  side : p.side = pos.turn
  good : Good g pos.board pos.turn p.tier m.src m
  promo : m.promote = true → p.canPromote = true
  single : (p.move.lion = true ∨ p.move.special = .freeEagle) ∨ SingleHigh pos.board p.tier m

theorem legal_info {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMovesRaw g pos) :
    ∃ p, LegalInfo g pos m p := by
  simp only [legalMovesRaw, List.mem_flatMap] at h
  obtain ⟨s, hs, h⟩ := h
  cases hb : pos.board.get s with
  | none => simp [hb] at h
  | some p =>
    simp only [hb] at h
    by_cases hside : p.side = pos.turn
    · simp only [hside, ↓reduceIte, pieceMoves, List.mem_flatMap, List.mem_filter] at h
      obtain ⟨m0, ⟨hm0, _⟩, hm⟩ := h
      obtain ⟨hgood, hsingle⟩ := rawMoves_spec g pos.board s p m0 hm0
      rw [hside] at hgood
      have hsrc : m0.src = s := hgood.src
      subst hsrc
      rcases withPromo_spec hm with rfl | ⟨rfl, hc⟩
      · exact ⟨p, ⟨hs, hb, hside, ⟨rfl, hgood.ne, hgood.land, hgood.cap, hgood.capLand⟩,
          (fun hp => absurd hp (by simp)), hsingle⟩⟩
      · exact ⟨p, ⟨hs, hb, hside, ⟨rfl, hgood.ne, hgood.land, hgood.cap, hgood.capLand⟩,
          fun _ => hc, hsingle⟩⟩
    · simp [hside] at h

/-! ## The board after a move -/

theorem dest_mem_path {m : GMove} (h : m.path ≠ []) : m.dest ∈ m.path := by
  unfold GMove.dest
  cases hp : m.path with
  | nil => exact absurd hp h
  | cons a as => simp [List.getLastD]

theorem applyMove_get {b : Board} {m : GMove} {p : Piece} (hp : b m.src = some p) (q : Sq) :
    (applyMove b m) q =
      if q = m.dest then some (if m.promote then p.promote else p)
      else if q = m.src then none
      else if q ∈ m.captured then none
      else b q := by
  have : b.get m.src = some p := hp
  simp only [applyMove, this]

/-! ## Own royals are never captured (spec §9.3: "range capture never produces
a move that captures the mover's own royal") -/

/-- No legal move removes a royal of the side that makes it. The only move type
that removes friendly pieces at all is range capture, and it only removes
pieces of lower tier than the mover; royals have the highest tier. -/
theorem own_royal_never_captured {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos) {q : Sq} {r : Piece} (hq : q ∈ m.captured)
    (hr : pos.board q = some r) (hs : r.side = pos.turn) : r.royal = false := by
  obtain ⟨p, info⟩ := legal_info h
  obtain ⟨r', hr', hcase⟩ := info.good.cap q hq
  rw [hr] at hr'
  cases hr'
  rcases hcase with hne | hlt
  · exact absurd hs hne
  · cases hroyal : r.royal with
    | false => rfl
    | true =>
      have := Piece.tier_of_royal hroyal
      have := p.tier_le
      omega

/-! ## Only the lion move and the Free eagle capture more than one royal (spec §6, §9.3) -/

/-- The square holds a royal (of either side). -/
def royalAt (b : Board) (q : Sq) : Bool :=
  match b q with
  | some r => r.royal
  | none => false

/-- A legal move by a piece that has neither the lion move nor the Free eagle's
multi-step move removes at most one royal. -/
theorem at_most_one_royal_captured {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos) {p : Piece} (hp : pos.board m.src = some p)
    (hl : p.move.lion = false) (hfe : p.move.special ≠ .freeEagle) :
    m.captured.countP (royalAt pos.board) ≤ 1 := by
  obtain ⟨p', info⟩ := legal_info h
  have : p' = p := by
    have := info.piece
    rw [hp] at this
    exact (Option.some.inj this).symm
  subst this
  rcases info.single with (hl' | hfe') | hsingle
  · rw [hl] at hl'; cases hl'
  · exact absurd hfe' hfe
  · refine Nat.le_trans (List.countP_mono_left ?_) hsingle
    intro q _ hq
    unfold royalAt at hq
    unfold highAt
    cases hb : pos.board.get q with
    | none => simp [hb] at hq
    | some r =>
      simp only [hb] at hq ⊢
      have := Piece.tier_of_royal hq
      have := p'.tier_le
      simp only [decide_eq_true_eq]
      omega

/-! ## The mover keeps its royals -/

/-- If the side to move has a royal, it still has one after any legal move:
a player cannot lose a royal by a move of its own. -/
theorem mover_keeps_a_royal {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos) {q : Sq} {r : Piece}
    (hr : pos.board q = some r) (hs : r.side = pos.turn) (hroyal : r.royal = true) :
    ∃ q' r', (applyMove pos.board m) q' = some r' ∧ r'.side = pos.turn ∧ r'.royal = true := by
  obtain ⟨p, info⟩ := legal_info h
  by_cases hqs : q = m.src
  · -- the royal itself moves
    subst hqs
    have : p = r := by
      have := info.piece
      rw [hr] at this
      exact (Option.some.inj this).symm
    subst this
    refine ⟨m.dest, if m.promote then p.promote else p, ?_, ?_, ?_⟩
    · rw [applyMove_get info.piece]; simp
    · split
      · exact hs
      · exact hs
    · split
      next hpm => exact Piece.promote_royal hroyal (info.promo hpm)
      · exact hroyal
  · -- another piece moves: the royal stays where it is
    refine ⟨q, r, ?_, hs, hroyal⟩
    rw [applyMove_get info.piece]
    have hnd : q ≠ m.dest := by
      intro e
      rcases info.good.land m.dest (dest_mem_path info.good.ne) with h1 | ⟨_, h2⟩
      · exact hqs (e.trans h1)
      · exact h2 r (e ▸ hr) hs
    have hnc : q ∉ m.captured := by
      intro hc
      have := own_royal_never_captured h hc hr hs
      rw [hroyal] at this
      cases this
    simp only [hnd, hqs, hnc, ↓reduceIte]
    exact hr

/-- The same with the squares kept on the board, as needed for counting. -/
theorem mover_keeps_a_royal_on_board {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos) {q : Sq} {r : Piece} (hq : q ∈ allSquares g)
    (hr : pos.board q = some r) (hs : r.side = pos.turn) (hroyal : r.royal = true) :
    ∃ q' r', q' ∈ allSquares g ∧ (applyMove pos.board m) q' = some r' ∧ r'.side = pos.turn
      ∧ r'.royal = true := by
  obtain ⟨p, info⟩ := legal_info h
  by_cases hqs : q = m.src
  · subst hqs
    have : p = r := by
      have := info.piece
      rw [hr] at this
      exact (Option.some.inj this).symm
    subst this
    have hdest : m.dest ∈ allSquares g := by
      rcases info.good.land m.dest (dest_mem_path info.good.ne) with h1 | ⟨h1, _⟩
      · rw [h1]; exact hq
      · exact mem_allSquares.mpr h1
    refine ⟨m.dest, if m.promote then p.promote else p, hdest, ?_, ?_, ?_⟩
    · rw [applyMove_get info.piece]; simp
    · split
      · exact hs
      · exact hs
    · split
      next hpm => exact Piece.promote_royal hroyal (info.promo hpm)
      · exact hroyal
  · refine ⟨q, r, hq, ?_, hs, hroyal⟩
    rw [applyMove_get info.piece]
    have hnd : q ≠ m.dest := by
      intro e
      rcases info.good.land m.dest (dest_mem_path info.good.ne) with h1 | ⟨_, h2⟩
      · exact hqs (e.trans h1)
      · exact h2 r (e ▸ hr) hs
    have hnc : q ∉ m.captured := by
      intro hc
      have := own_royal_never_captured h hc hr hs
      rw [hroyal] at this
      cases this
    simp only [hnd, hqs, hnc, ↓reduceIte]
    exact hr

/-! ## A side whose royals are all captured was in check (spec §6, §9.3) -/

theorem mem_royalSquares {g : Geom} {b : Board} {x : Side} {q : Sq} :
    q ∈ b.royalSquares g x ↔
      q ∈ allSquares g ∧ ∃ r, b q = some r ∧ r.side = x ∧ r.royal = true := by
  unfold Board.royalSquares
  rw [List.mem_filter]
  cases hb : b.get q with
  | none => simp
  | some r => simp

theorem royalCount_eq_zero {g : Geom} {b : Board} {x : Side} :
    b.royalCount g x = 0 ↔ ∀ q ∈ allSquares g, ∀ r, b q = some r → r.side = x → r.royal = false := by
  unfold Board.royalCount Board.count
  rw [List.countP_eq_zero]
  constructor
  · intro h q hq r hr hs
    have := h q hq
    have hr' : b.get q = some r := hr
    simp only [hr', Bool.and_eq_true, decide_eq_true_eq, not_and, Bool.not_eq_true] at this
    exact this hs
  · intro h q hq
    cases hb : b.get q with
    | none => simp
    | some r =>
      simp only [Bool.and_eq_true, decide_eq_true_eq, not_and, Bool.not_eq_true]
      exact h q hq r hb

/-- If a legal move leaves the opponent without royals, the opponent was in
check before it: the move itself is "a next single move that captures all of
that side's royals". (For a multi-step move this uses the rule that the move
stops at the capture of the last royal; the sequence actually played is then
itself a legal move, see `Checks/Properties.lean` for the closure of the Free
eagle's table under prefixes.) -/
theorem loser_was_in_check {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos)
    (h1 : pos.board.royalCount g pos.turn.opp ≠ 0)
    (h0 : (applyMove pos.board m).royalCount g pos.turn.opp = 0) :
    inCheck g pos.board pos.turn.opp = true := by
  obtain ⟨p, info⟩ := legal_info h
  unfold inCheck
  simp only [Side.opp_opp, Bool.and_eq_true, Bool.not_eq_true', List.any_eq_true, List.all_eq_true]
  constructor
  · -- the opponent has a royal
    cases hrs : pos.board.royalSquares g pos.turn.opp with
    | cons a as => rfl
    | nil =>
      exfalso
      apply h1
      rw [royalCount_eq_zero]
      intro q hq r hr hs
      cases hroyal : r.royal with
      | false => rfl
      | true =>
        have : q ∈ pos.board.royalSquares g pos.turn.opp :=
          mem_royalSquares.mpr ⟨hq, r, hr, hs, hroyal⟩
        rw [hrs] at this
        cases this
  · refine ⟨m, h, ?_⟩
    intro q hq
    obtain ⟨hqb, r, hr, hs, hroyal⟩ := mem_royalSquares.mp hq
    have hside : r.side ≠ pos.turn := by rw [hs]; exact Side.opp_ne _
    rw [List.contains_iff_mem]
    apply Classical.byContradiction
    intro hnc
    -- `q` is not the start square (that holds the mover's own piece)
    have hqs : q ≠ m.src := by
      intro e
      have := info.piece
      rw [← e, hr] at this
      cases this
      exact hside info.side
    -- `q` is not the destination: landing on an enemy piece captures it
    have hnd : q ≠ m.dest := by
      intro e
      exact hnc (info.good.capLand q (e ▸ dest_mem_path info.good.ne) hqs r hr hside)
    have hafter : (applyMove pos.board m) q = some r := by
      rw [applyMove_get info.piece]
      simp only [hnd, hqs, hnc, ↓reduceIte]
      exact hr
    have := royalCount_eq_zero.mp h0 q hqb r hafter hs
    rw [hroyal] at this
    cases this

end Taikyoku

namespace Taikyoku

/-! ## At most three royals per side (spec §6, §9.3)

A royal is `KI`, `CP`, `+CP` or `+DE`: its *code* is one of `KI`, `CP`, `DE`.
Pieces are never created and never change their code, so the number of pieces
of a side with one of these codes cannot grow. -/

/-- A piece of `sd` whose code is royal either unpromoted or promoted. -/
def potRoyal (sd : Side) (p : Piece) : Bool :=
  decide (p.side = sd) && (p.code.info.royal || p.code.info.royalPromoted)

theorem royalCount_le_pot (g : Geom) (b : Board) (sd : Side) :
    b.royalCount g sd ≤ b.count g (potRoyal sd) := by
  unfold Board.royalCount Board.count
  apply List.countP_mono_left
  intro q _ h
  cases hb : b.get q with
  | none => simp [hb] at h
  | some r =>
    simp only [hb, Bool.and_eq_true, decide_eq_true_eq] at h ⊢
    unfold potRoyal
    unfold Piece.royal at h
    simp only [Bool.and_eq_true, decide_eq_true_eq, Bool.or_eq_true]
    refine ⟨h.1, ?_⟩
    have h2 := h.2
    split at h2
    · exact Or.inr h2
    · exact Or.inl h2

/-- A legal move does not increase the number of potential royals of either side. -/
theorem count_pot_le {g : Geom} {pos : Position} {m : GMove} (h : m ∈ legalMovesRaw g pos)
    (sd : Side) :
    (applyMove pos.board m).count g (potRoyal sd) ≤ pos.board.count g (potRoyal sd) := by
  obtain ⟨p, info⟩ := legal_info h
  have hget := applyMove_get info.piece
  have hpiece : pos.board.get m.src = some p := info.piece
  have hp' : potRoyal sd (if m.promote then p.promote else p) = potRoyal sd p := by
    split <;> rfl
  -- away from the destination, the new board only loses pieces
  have hrest : ∀ x, x ≠ m.dest →
      (match (applyMove pos.board m).get x with
        | some r => potRoyal sd r
        | none => false) = true →
      (match pos.board.get x with
        | some r => potRoyal sd r
        | none => false) = true := by
    intro x hx hq
    have e := hget x
    simp only [hx, ↓reduceIte] at e
    by_cases h1 : x = m.src
    · simp only [h1, ↓reduceIte] at e
      rw [h1, e] at hq
      cases hq
    · by_cases h2 : x ∈ m.captured
      · simp only [h1, h2, ↓reduceIte] at e
        rw [e] at hq
        cases hq
      · simp only [h1, h2, ↓reduceIte] at e
        rw [e] at hq
        exact hq
  unfold Board.count
  by_cases hcase : m.dest = m.src ∨ potRoyal sd p = false
  · apply List.countP_mono_left
    intro x _ hq
    by_cases hx : x = m.dest
    · have e := hget x
      simp only [hx, ↓reduceIte] at e
      rw [hx, e] at hq
      simp only [hp'] at hq
      rcases hcase with hd | hf
      · rw [hx, hd, hpiece]; exact hq
      · rw [hf] at hq; cases hq
    · exact hrest x hx hq
  · have hne : m.dest ≠ m.src := fun e => hcase (Or.inl e)
    have hpot : potRoyal sd p = true := by
      cases hv : potRoyal sd p with
      | true => rfl
      | false => exact absurd (Or.inr hv) hcase
    refine countP_le_of_swap (a := m.src) (c := m.dest) (nodup_allSquares g) info.onBoard ?_ ?_ ?_
    · simp only [hpiece]; exact hpot
    · have e := hget m.src
      have hne' : ¬ m.src = m.dest := fun e' => hne e'.symm
      simp only [hne', ↓reduceIte] at e
      have e2 : (applyMove pos.board m).get m.src = none := e
      simp only [e2]
    · intro x _ hx hq
      exact hrest x hx hq

/-- A side that has a royal before its own move has one after it. So a game
that ends by capture ends with exactly one side at 0 royals: the side that did
not make the last move. -/
theorem mover_royalCount_ne_zero {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos) (h1 : pos.board.royalCount g pos.turn ≠ 0) :
    (applyMove pos.board m).royalCount g pos.turn ≠ 0 := by
  intro h0
  rw [royalCount_eq_zero] at h0
  have hex : ∃ q, q ∈ allSquares g ∧ ∃ r, pos.board q = some r ∧ r.side = pos.turn ∧ r.royal = true := by
    apply Classical.byContradiction
    intro hne
    apply h1
    rw [royalCount_eq_zero]
    intro q hq r hr hs
    cases hroy : r.royal with
    | false => rfl
    | true => exact absurd ⟨q, hq, r, hr, hs, hroy⟩ hne
  obtain ⟨q, hq, r, hr, hs, hroy⟩ := hex
  obtain ⟨q', r', hq', hr', hs', hroy'⟩ := mover_keeps_a_royal_on_board h hq hr hs hroy
  have := h0 q' hq' r' hr' hs'
  rw [hroy'] at this
  cases this

/-! ## Forced promotion is enforced (spec §4) -/

theorem withPromo_forced {g : Geom} {p : Piece} {m0 m : GMove} (h : m ∈ withPromo g p m0)
    (hn : m.promote = false) (he : promoEligible g p m0 = true) : mustPromote g p m0.dest = false := by
  unfold withPromo at h
  simp only [he, ↓reduceIte] at h
  cases hm : mustPromote g p m0.dest with
  | false => rfl
  | true =>
    simp only [hm, ↓reduceIte, List.mem_singleton] at h
    subst h
    simp at hn

/-- A valid move that could have promoted and did not leaves its piece on a
square from which it has a move on an empty board. -/
theorem forced_promotion_enforced {g : Geom} {pos : Position} {m : GMove}
    (h : m ∈ legalMovesRaw g pos) {p : Piece} (hp : pos.board m.src = some p)
    (he : promoEligible g p m = true) (hn : m.promote = false) :
    mustPromote g p m.dest = false := by
  simp only [legalMovesRaw, List.mem_flatMap] at h
  obtain ⟨s, _, h⟩ := h
  cases hb : pos.board.get s with
  | none => simp [hb] at h
  | some p' =>
    simp only [hb] at h
    by_cases hside : p'.side = pos.turn
    · simp only [hside, ↓reduceIte, pieceMoves, List.mem_flatMap, List.mem_filter] at h
      obtain ⟨m0, ⟨hm0, _⟩, hm⟩ := h
      obtain ⟨hgood, _⟩ := rawMoves_spec g pos.board s p' m0 hm0
      have hsrc : m0.src = s := hgood.src
      have hmm : m.src = m0.src ∧ m.path = m0.path := by
        rcases withPromo_spec hm with rfl | ⟨rfl, _⟩ <;> exact ⟨rfl, rfl⟩
      have hpp : p' = p := by
        have hp' : pos.board.get m.src = some p := hp
        rw [hmm.1, hsrc, hb] at hp'
        exact Option.some.inj hp'
      subst hpp
      have he0 : promoEligible g p' m0 = true := by
        unfold promoEligible at he ⊢
        rw [hmm.1, hmm.2] at he
        exact he
      have hd : m.dest = m0.dest := by
        unfold GMove.dest
        rw [hmm.1, hmm.2]
      rw [hd]
      exact withPromo_forced hm hn he0
    · simp [hside] at h

/-- Positions reachable from `start` by legal moves. (The relation does not
stop at the end of the game, so it contains every position of every game.) -/
inductive Reachable (g : Geom) (start : Position) : Position → Prop where
  | start : Reachable g start start
  | step {pos : Position} {m : GMove} :
      Reachable g start pos → m ∈ legalMovesRaw g pos →
      Reachable g start ⟨applyMove pos.board m, pos.turn.opp⟩

/-- In every reachable position, a side has no more royals than it had
potential royals at the start. -/
theorem reachable_royals_le {g : Geom} {start pos : Position} (h : Reachable g start pos)
    (sd : Side) : pos.board.royalCount g sd ≤ start.board.count g (potRoyal sd) := by
  have key : pos.board.count g (potRoyal sd) ≤ start.board.count g (potRoyal sd) := by
    induction h with
    | start => exact Nat.le_refl _
    | step _ hm ih => exact Nat.le_trans (count_pot_le hm sd) ih
  exact Nat.le_trans (royalCount_le_pot g pos.board sd) key

end Taikyoku
