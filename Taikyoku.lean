/-
Taikyoku Shogi: a Lean 4 model of the provisional specification, as revised
on 2026-12-07 (spec §9.5), with `taikyoku_pieces.json` v0.2.

* `Basic`, `Pieces`, `Board`, `MoveGen`, `Game`, `Start` — the executable model
* `Generated/*` — data produced by `scripts/gen_data.py`
* `Proofs/*` — theorems that hold for all positions
* `Checks/*` — consistency of document and data, the properties of spec §9.3,
  the canonical moves of §7.5, and the example positions that REPORT.md cites
-/
import Taikyoku.Basic
import Taikyoku.Generated.Pieces
import Taikyoku.Generated.StartPos
import Taikyoku.Generated.SpecDoc
import Taikyoku.Generated.StalemateGame
import Taikyoku.Pieces
import Taikyoku.Board
import Taikyoku.MoveGen
import Taikyoku.Game
import Taikyoku.Start
import Taikyoku.Proofs.Lists
import Taikyoku.Proofs.Generators
import Taikyoku.Proofs.Theorems
import Taikyoku.Checks.Util
import Taikyoku.Checks.Data
import Taikyoku.Checks.Properties
import Taikyoku.Checks.Examples
import Taikyoku.Checks.Canonical
import Taikyoku.Checks.Stalemate
