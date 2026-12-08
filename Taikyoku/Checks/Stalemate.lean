/-
Two explicit games from the initial position, replayed by the model.

* `stalemate_reachable`: spec §9.3 asks "whether a position with no legal move
  can actually occur". It can.
* `chariot_corner_in_a_game`: the corner case of forced promotion (decision
  C1) in an actual game.

`GameState.playStrings` refuses a move string unless the game is still going on
and the string denotes exactly one legal move, so `some …` in the results below
means that every move of the game is legal.
-/
import Taikyoku.Checks.Examples
import Taikyoku.Generated.StalemateGame

namespace Taikyoku.Check
open Taikyoku Gen

/-- 9.3-9 (native_decide; the game was found by `scripts/find_stalemate_game.py`).
After the 210 plies of `Gen.stalemateGame`, played from the initial position,
it is Sente's turn; Sente has King `1a`, `+LA` `2a`, Pawns `1b` and `2b`, and
no legal move; Sente is not in check; Sente has 1 royal and Gote 2. Under §6
"No legal move" Sente loses. -/
theorem stalemate_reachable :
    (((GameState.start startPositionFast).playStrings .std stalemateGame).map fun st =>
      ((st.history.length, st.pos.turn == .sente, (legalMoves .std st.pos).length, st.status .std),
       (inCheck .std st.pos.board .sente,
        st.pos.board.royalCount .std .sente, st.pos.board.royalCount .std .gote),
       ((st.pos.board.pieces .std).filter fun e => e.2.side == .sente).map fun e => (e.1.name, e.2.sfenToken)))
    = some ((210, true, 0, .won .gote .noLegalMove), (false, 1, 2),
        [("1a", "KI"), ("2a", "+LA"), ("1b", "PA"), ("2b", "PA")]) := by
  native_decide

/-- Sente's file-1 Pawn walks up the file (capturing what stands in its way),
promotes on `1a` and steps aside; then the Right chariot slides from `1aa` to
`1a` with the string `last`. Gote moves a Go-between up and down meanwhile. -/
def chariotGame (last : String) : List String :=
  let pawn := (List.range 24).map fun i => s!"1{rankName (26 - i)}1{rankName (25 - i)}"
  let sente := pawn ++ ["1b1a+", "1a2a", last]
  let gote := (List.range (sente.length - 1)).map fun i => if i % 2 == 0 then "11l11m" else "11m11l"
  (sente.zip (gote.map some ++ [none])).flatMap fun (s, g?) => s :: g?.toList

/-- C1 in a real game (native_decide). In the previous version of the rules
this game ended with an unpromoted Right chariot stuck on `1a`. Now the last
move `1aa1a` is not a move, and `1aa1a+` is: the chariot arrives promoted and
has moves. -/
theorem chariot_corner_in_a_game :
    ((GameState.start startPositionFast).playStrings .std (chariotGame "1aa1a")).isNone = true
    ∧ (((GameState.start startPositionFast).playStrings .std (chariotGame "1aa1a+")).map fun st =>
      (st.history.length, tokenAt st.pos "1a", st.status .std,
       hasMoveFrom ⟨st.pos.board, .sente⟩ "1a")) = some (53, some "+RH", .ongoing, true) := by
  native_decide

end Taikyoku.Check
