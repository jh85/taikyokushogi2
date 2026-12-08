/-
Consistency of the data files with each other and with the document.

Every check is a function returning the list of problems it finds, and a
theorem stating that the list is empty. The theorems are proved by
`native_decide` (they compare strings, which the kernel cannot evaluate in
reasonable time); run `#eval` on a check to see what it reports.

Numbering: J = inside `taikyoku_pieces.json`, S = `taikyoku_startpos.sfen`,
D = document (`taikyoku_spec_en.md`) against the data.
-/
import Taikyoku.Checks.Util

namespace Taikyoku.Check
open Taikyoku Gen

def note (ok : Bool) (msg : String) : List String := if ok then [] else [msg]

/-! ## J: the JSON by itself -/

/-- J1. `t_code`s, SFEN codes and names are unique; 209 kinds have an SFEN code
and 92 do not. -/
def j1 : List String :=
  let tcodes := Kind.all.map (·.info.tcode)
  let names := Kind.all.map (·.info.name)
  let sfens := Kind.all.filterMap (·.info.sfen)
  note (tcodes.eraseDups.length == 301) "t_codes are not unique"
  ++ note (names.eraseDups.length == 301) "kind names are not unique"
  ++ note (sfens.length == 209) "number of kinds with an SFEN code is not 209"
  ++ note (sfens.eraseDups.length == 209) "SFEN codes are not unique"
  ++ note ((Kind.all.filter (·.info.sfen.isNone)).length == 92) "number of promoted-only kinds is not 92"
  ++ note (sfens.all fun c => c.length == 2 && c.all Char.isUpper) "an SFEN code is not two upper-case letters"

theorem j1_ok : j1 = [] := by native_decide

/-- J2. The resolved code table agrees with the raw strings: code `c` points at
the kind whose `sfen` is `c`; `promo` is the kind named by `promotes_to`;
`count` is the kind's count. The two new promotion fields say the same in SFEN
codes: `promoted_notation` is `+` and the piece's own code exactly when it can
promote, and `promotes_to_sfen` is the SFEN code of the kind it promotes to,
when that kind has one. -/
def j2 : List String :=
  Code.all.flatMap fun c =>
    let i := c.info
    let k := i.kind.info
    note (k.sfen == some i.sfen) s!"{i.sfen}: kind index does not carry this SFEN code"
    ++ note (k.promotesTo == i.promo.map (·.info.tcode)) s!"{i.sfen}: promo index differs from promotes_to"
    ++ note (k.count == i.count) s!"{i.sfen}: count differs"
    ++ note (k.promotedNotation == (if i.promo.isSome then some ("+" ++ i.sfen) else none))
        s!"{i.sfen}: promoted_notation is not `+` and the code (or is set for a piece that cannot promote)"
    ++ note (k.promotesToSfen == i.promo.bind (·.info.sfen)) s!"{i.sfen}: promotes_to_sfen differs from promotes_to"

theorem j2_ok : j2 = [] := by native_decide

/-- J3. `promoted_from` is the inverse of `promotes_to`: kind `k` lists exactly
the SFEN codes whose promotion is `k`. Promoted-only kinds have count 0, no
promotion of their own, and at least one origin. -/
def j3 : List String :=
  Kind.all.flatMap fun k =>
    let origins := (Code.all.filter fun c => c.info.promo == some k).map (·.info.sfen)
    note (sameSet origins k.info.promotedFrom && origins.length == k.info.promotedFrom.length)
      s!"{k.info.tcode}: promoted_from is not the inverse of promotes_to"
    ++ (if k.info.sfen.isNone then
          note (k.info.count == 0) s!"{k.info.tcode}: promoted-only kind with a count"
          ++ note k.info.promotesTo.isNone s!"{k.info.tcode}: promoted-only kind that promotes"
          ++ note (!origins.isEmpty) s!"{k.info.tcode}: promoted-only kind that nothing promotes to"
          ++ note (k.info.promotedNotation.isNone && k.info.promotesToSfen.isNone)
              s!"{k.info.tcode}: promoted-only kind with a promotion field"
        else [])

theorem j3_ok : j3 = [] := by native_decide

/-- J4. `move_text_en` parses for every kind and says the same as the
structured `move` (`*` = the unlimited distance of the notes; the Wooden dove's
and Free eagle's prose = `special`). For the four lion kinds this means that
the structure holds `lion: true` and the extra slides only, as the notes say. -/
def j4 : List String :=
  Kind.all.flatMap fun k =>
    match parseMoveText k.info.moveText with
    | none => [s!"{k.info.tcode}: move_text_en does not parse: {k.info.moveText}"]
    | some m => note (sameMove m k.info.move) k.info.tcode

theorem j4_ok : j4 = [] := by native_decide

/-- J5. Shape of the structured moves: slide distances are 1..7 or unlimited; no
direction is listed twice within a field; `special` is used by exactly the
Wooden dove and the Free eagle. -/
def j5 : List String :=
  Kind.all.flatMap fun k =>
    let m := k.info.move
    note (m.slides.all fun e => e.2 == unlimitedDistance || (1 ≤ e.2 && e.2 ≤ 7)) s!"{k.info.tcode}: odd slide distance"
    ++ note ((m.slides.map (·.1)).eraseDups.length == m.slides.length) s!"{k.info.tcode}: slide direction twice"
    ++ note (m.leaps.eraseDups.length == m.leaps.length) s!"{k.info.tcode}: leap twice"
    ++ note (m.fly.eraseDups.length == m.fly.length && m.jump3.eraseDups.length == m.jump3.length
        && m.rangecap.eraseDups.length == m.rangecap.length && m.hook.eraseDups.length == m.hook.length)
        s!"{k.info.tcode}: direction twice"
    ++ note (decide (m.special = .woodenDove) == (k.info.sfen == some "WD")) s!"{k.info.tcode}: woodenDove special"
    ++ note (decide (m.special = .freeEagle) == (k.info.sfen == some "FE")) s!"{k.info.tcode}: freeEagle special"

theorem j5_ok : j5 = [] := by native_decide

/-- J6. The `special` tables refer to existing, well-formed notations, and the
resolved per-code fields say the same as the raw tables. -/
def j6 : List String :=
  let entries := tierRaw.flatMap fun (t, ns) => ns.map fun n => (n, t)
  let pieces := allPieces .sente
  (entries.flatMap fun (n, t) =>
    match (Piece.ofBareNotation? n) with
    | none => [s!"range_capture_ranks: unknown notation {n}"]
    | some p => note p.wellFormed s!"range_capture_ranks: {n} cannot exist"
        ++ note (p.tier == t) s!"range_capture_ranks: {n} resolved to a different tier")
  ++ note ((pieces.filter (·.tier ≠ 0)).length == entries.length) "tier table: resolved entries ≠ raw entries"
  ++ note ((entries.map (·.1)).eraseDups.length == entries.length) "tier table: a notation is listed twice"
  ++ (royalsRaw.flatMap fun n =>
    match Piece.ofBareNotation? n with
    | none => [s!"royals: unknown notation {n}"]
    | some p => note (p.wellFormed && p.royal) s!"royals: {n} not resolved as royal")
  ++ note ((pieces.filter (·.royal)).length == royalsRaw.length) "royals: resolved entries ≠ raw entries"
  ++ note (sameSet noPromotionRaw ((Code.all.filter (·.info.promo.isNone)).map (·.info.sfen)))
      "no_promotion differs from the kinds whose promotes_to is null"
  ++ note (noPromotionRaw.eraseDups.length == noPromotionRaw.length) "no_promotion lists a code twice"

theorem j6_ok : j6 = [] := by native_decide

/-- J7. Tier and royal status are properties of the *kind*: two notations that
move as the same kind have the same tier and the same royal status. So the
by-notation tables of the JSON and the by-name tables of the document can
agree. -/
def j7 : List String :=
  let ps := allPieces .sente
  ps.flatMap fun p => ps.flatMap fun q =>
    if p.kind = q.kind then
      note (p.tier == q.tier) s!"{p.bareNotation} and {q.bareNotation}: same kind, different tier"
      ++ note (p.royal == q.royal) s!"{p.bareNotation} and {q.bareNotation}: same kind, different royal status"
    else []

theorem j7_ok : j7 = [] := by native_decide

/-- The squares on which the model makes an unpromoted piece promote: the
rule of §4 evaluated on every square of the board. -/
def forcedSquares (sd : Side) (c : Code) : List String :=
  ((allSquares .std).filter fun s => mustPromote .std ⟨sd, c, false⟩ s).map (·.name)

/-- J8. **The rule against the derived table** (JSON
`special.forced_promotion.squares`), for all 209 codes and both sides: the
squares the rule gives are exactly the squares listed, and a code that is not
listed has none. Also: every listed code can promote; the lists `last_rank`
and `last_two_ranks` name exactly the codes whose squares are the whole
farthest rank (36 squares) and the two farthest ranks (72 squares). -/
def j8 : List String :=
  let sameList (a b : List String) := sameSet a b && a.length == b.length
  (Code.all.flatMap fun c =>
    let (ts, tg) := match forcedSquaresRaw.find? (·.1 == c.info.sfen) with
      | some (_, a, b) => (a, b)
      | none => ([], [])
    note (sameList (forcedSquares .sente c) ts) s!"forced_promotion.squares.{c.info.sfen}.sente differs from the rule"
    ++ note (sameList (forcedSquares .gote c) tg) s!"forced_promotion.squares.{c.info.sfen}.gote differs from the rule"
    ++ note (forcedSquaresRaw.all (·.1 != c.info.sfen) || c.info.promo.isSome)
        s!"forced_promotion.squares lists {c.info.sfen}, which cannot promote")
  ++ (forcedSquaresRaw.flatMap fun (n, a, b) =>
    note (Code.ofSfen? n).isSome s!"forced_promotion.squares: unknown code {n}"
    ++ note (!a.isEmpty && !b.isEmpty) s!"forced_promotion.squares.{n}: empty list")
  ++ note ((forcedSquaresRaw.map (·.1)).eraseDups.length == forcedSquaresRaw.length) "forced_promotion.squares lists a code twice"
  ++ note (sameList forcedLastRankRaw
      ((forcedSquaresRaw.filter fun (_, a, _) => a.length == 36 && a.all (·.endsWith "a")).map (·.1)))
      "forced_promotion.last_rank is not the set of codes forced on the whole farthest rank"
  ++ note (sameList forcedLastTwoRanksRaw ((forcedSquaresRaw.filter fun (_, a, _) => a.length == 72).map (·.1)))
      "forced_promotion.last_two_ranks is not the set of codes forced on the two farthest ranks"

theorem j8_ok : j8 = [] := by native_decide

/-- The codes of the derived table, in file order. -/
theorem j8_codes :
    forcedSquaresRaw.map (fun e => (e.1, e.2.1.length, e.2.2.length))
      = [("DO", 36, 36), ("IR", 36, 36), ("IT", 36, 36), ("KN", 72, 72), ("LA", 36, 36), ("LC", 1, 1),
         ("OC", 36, 36), ("PA", 36, 36), ("RH", 1, 1), ("ST", 36, 36), ("WO", 36, 36)] := by native_decide

/-- J9. The two Free eagle tables: no empty sequence, 0 only as the last entry,
no repeated sequence, every entry at most 4, consecutive entries differ. -/
def feTableOk (t : List (List Nat)) : Bool :=
  t.all (fun q => !q.isEmpty && q.dropLast.all (· ≠ 0) && q.all (· ≤ 4)
    && (q.zip (q.drop 1)).all (fun e => e.1 ≠ e.2) && q.head? ≠ some 0)
  && t.eraseDups.length == t.length

theorem j9_fe_tables : feTableOk feOther = true ∧ feTableOk feDiagFwd = true := by decide +kernel

/-- J10. The JSON uses two code systems, as its notes now explain:
`promotes_to` and the keys of `kinds` hold `t_code`s, the other fields SFEN
codes. They overlap: the list below gives the SFEN codes whose `promotes_to`
value is also the SFEN code of a *different* kind, so that reading it in the
wrong namespace silently gives a wrong piece. `promotes_to_sfen` (checked in
J2) avoids the lookup. -/
def promotesToCollisions : List (String × String) :=
  Code.all.filterMap fun c =>
    match c.info.kind.info.promotesTo with
    | none => none
    | some t =>
      match Code.ofSfen? t with
      | none => none
      | some c' => if some c'.info.kind == c.info.promo then none else some (c.info.sfen, t)

theorem j10_namespace_collisions :
    promotesToCollisions.length = 30
    ∧ ([("RI", "RA"), ("LE", "LA"), ("TD", "GD")].all fun e => promotesToCollisions.contains e) = true
    ∧ ((Kind.all.filter fun k => match k.info.sfen with
          | some c => c != k.info.tcode
          | none => false).length = 139) := by native_decide

/-- J11. What the notes say, against the data: the example of the two code
systems ("t_code RA is the Right army, SFEN RA is the Rain dragon"), and the
list of fields that hold SFEN codes. -/
theorem j11_notes :
    codeExample = ("RA", "Right army", "RA", "Rain dragon")
    ∧ (Kind.ofTcode? codeExample.1).map (·.info.name) = some codeExample.2.1
    ∧ (Code.ofSfen? codeExample.2.2.1).map (·.info.kind.info.name) = some codeExample.2.2.2
    ∧ sfenCodeFields = ["sfen", "promoted_from", "promoted_notation", "promotes_to_sfen", "special", "board", "startpos"]
    ∧ unlimitedDistance = 99 ∧ gotePrefix = "gote:" := by native_decide

/-- §7.2: "27 kinds have English names that start with F" (among the 209 initial kinds). -/
theorem d_f_names : (Code.all.filter fun c => c.info.kind.info.name.toList.head? == some 'F').length = 27 := by
  native_decide

/-- D11. Statements made in prose, outside the tables, compared with the data.
The move strings in this list are *my transcription* of the spec's sentences
(the only hand-written piece data in the project):

* §5.1: a Bishop general that promotes to Rain demon becomes tier 0; a Fire
  general or a Vice general that promotes to Great general becomes tier 3;
* §5.2: the Furious fiend adds a slide of up to 3 squares in all directions,
  the Lion hawk adds diagonal slides, the Buddhist spirit slides in all directions;
* §7.2: `KI` moves 2 squares;
* §8.1 / §8.4 "adopted": Fierce bear has 1 square forward; the initial Rain
  dragon slides backward; Little turtle 2 squares sideways; Cloud eagle 3
  squares diagonally forward (there is one Cloud eagle kind, so `+OW` has it too);
  the Iron, Stone, Tile and Earth generals promote to White elephant;
* §8.2: Sword general: diagonally forward 3, backward 1; Treacherous fox and
  Mountain crane are ordinary sliders;
* §8.3: Left and Right general: 1 square in all directions. -/
def d11 : List String :=
  let all8 (n : String) := " ".intercalate (["F", "B", "L", "R", "FL", "FR", "BL", "BR"].map (· ++ n))
  let moveIs (name text : String) :=
    note ((Kind.ofName? name).map (·.info.moveText) == some text) s!"prose: move of {name} is not `{text}`"
  let hasToken (name tok : String) :=
    note (((Kind.ofName? name).map fun k => (k.info.moveText.splitOn " ").contains tok) == some true)
      s!"prose: {name} lacks `{tok}`"
  let promo (notn name : String) :=
    note ((kindOfNotation? notn).map (·.info.name) == some name) s!"prose: {notn} is not {name}"
  let promoByName (name target : String) :=
    note (((Code.all.find? fun c => c.info.kind.info.name == name).bind (·.info.promo)).map (·.info.name) == some target)
      s!"prose: {name} does not promote to {target}"
  let tierIs (notn : String) (t : Nat) :=
    note ((Piece.ofBareNotation? notn).map (·.tier) == some t) s!"prose: {notn} is not tier {t}"
  promoByName "Bishop general" "Rain demon" ++ tierIs "BG" 1 ++ tierIs "+BG" 0
  ++ promoByName "Fire general" "Great general" ++ promoByName "Vice general" "Great general"
  ++ tierIs "VG" 2 ++ tierIs "+VG" 3
  ++ moveIs "Lion" "lion"
  ++ moveIs "Furious fiend" ("lion ; " ++ all8 "3")
  ++ moveIs "Lion hawk" "lion ; FL* FR* BL* BR*"
  ++ moveIs "Buddhist spirit" ("lion ; " ++ all8 "*")
  ++ moveIs "King" (all8 "2")
  ++ hasToken "Fierce bear" "F1"
  ++ hasToken "Rain dragon" "B*"
  ++ hasToken "Little turtle" "L2" ++ hasToken "Little turtle" "R2"
  ++ hasToken "Cloud eagle" "FL3" ++ hasToken "Cloud eagle" "FR3"
  ++ promo "+OW" "Cloud eagle" ++ promo "CE" "Cloud eagle"
  ++ promo "+IR" "White elephant" ++ promo "+ST" "White elephant"
  ++ promo "+TI" "White elephant" ++ promo "+EA" "White elephant"
  ++ moveIs "Sword general" "B1 FL3 FR3"
  ++ moveIs "Treacherous fox" "F* B* FL* FR* BL* BR*"
  ++ moveIs "Mountain crane" (all8 "*")
  ++ moveIs "Left general" (all8 "1") ++ moveIs "Right general" (all8 "1")
  ++ promo "LE" "Left general" ++ promo "RI" "Right general"

theorem d11_ok : d11 = [] := by native_decide

/-! ## S: the SFEN file, the JSON `startpos` and the JSON `board` -/

/-- S1. The file parses (36 ranks of 36 squares, known codes, Sente to move,
third field `-`), and printing the parsed board gives the board field back. -/
def s1 : List String :=
  match parseSfen .std startposFile with
  | .error e => ["taikyoku_startpos.sfen does not parse: " ++ e]
  | .ok sf =>
    note (sf.turn == .sente) "side to move is not Sente"
    ++ note (sf.third == "-") "third field is not '-'"
    ++ note (sf.moveNumber == "1") "move number is not 1"
    ++ note (sf.pieces.length == 804) "not 804 pieces"
    ++ note (some ((Board.ofList sf.pieces).freeze .std |>.toSfen .std) == (startposFile.splitOn " ").head?)
        "printing the parsed board does not give the board field back"
    ++ note (sf.pieces.all fun e => !e.2.promoted) "a promoted piece in the initial position"

theorem s1_ok : s1 = [] := by native_decide

/-- S2. JSON `startpos` is the file; JSON `board` lists the same 804 pieces
(Gote entries are written `gote:XX`, Sente entries `XX`). -/
def s2 : List String :=
  note (jsonStartpos == startposFile) "JSON startpos differs from the .sfen file"
  ++ note (jsonBoard.length == 804) "JSON board does not have 804 entries"
  ++ (jsonBoard.flatMap fun (sq, v) =>
    match Sq.parse? sq with
    | none => [s!"JSON board: bad square {sq}"]
    | some s =>
      let expect := match startBoard s with
        | some p => (match p.side with | .sente => "" | .gote => gotePrefix) ++ p.bareNotation
        | none => "(empty)"
      note (expect == v) s!"JSON board {sq}: {v}, SFEN has {expect}")
  ++ note ((jsonBoard.map (·.1)).eraseDups.length == jsonBoard.length) "JSON board lists a square twice"

theorem s2_ok : s2 = [] := by native_decide

/-! ## D: the document against the data -/

/-- D1. §2 numbers: 36 × 36, 402 pieces per side, 804 in all, 209 + 92 = 301
kinds, zone depth 11, and the squares of the two Kings. -/
def d1 : List String :=
  let cnt (sd : Side) := startBoard.count .std fun p => p.side == sd
  note (Doc.boardSize == (Geom.std.size, Geom.std.size)) "§2 board size"
  ++ note (Doc.piecesPerSide == cnt .sente && Doc.piecesPerSide == cnt .gote) "§2 pieces per side"
  ++ note (Doc.piecesInAll == cnt .sente + cnt .gote) "§2 pieces in all"
  ++ note (Doc.kindCounts == (209, 92, 301)) "§2 kind counts"
  ++ note (Doc.zoneDepth == Geom.std.zone) "§2 zone depth"
  ++ note ((Sq.parse? Doc.kingSquares.1).bind (startBoard ·) |>.map (·.sfenToken) |> (· == some "KI")) "§2 Sente's King square"
  ++ note ((Sq.parse? Doc.kingSquares.2).bind (startBoard ·) |>.map (·.sfenToken) |> (· == some "ki")) "§2 Gote's King square"
  ++ note ((Code.all.map (·.info.count)).sum == Doc.piecesPerSide) "sum of JSON counts ≠ pieces per side"
  ++ (Code.all.flatMap fun c =>
      note (startBoard.count .std (fun p => p.side == .sente && p.code == c) == c.info.count
            && startBoard.count .std (fun p => p.side == .gote && p.code == c) == c.info.count)
        s!"{c.info.sfen}: JSON count differs from the initial position")

theorem d1_ok : d1 = [] := by native_decide

/-- D2. §2 diagram: Sente's 12 ranks as drawn are the 12 ranks of the SFEN. -/
def d2 : List String :=
  note (Doc.diagram.length == 12) "§2 diagram does not have 12 rows"
  ++ (Doc.diagram.flatMap fun (label, cells) =>
    match rankOfLabel label with
    | none => [s!"§2 diagram: bad rank label {label}"]
    | some r =>
      note (cells.length == 36) s!"§2 diagram rank {label}: not 36 cells"
      ++ ((List.range 36).flatMap fun (i : Nat) =>
        let sq : Sq := ⟨36 - (i : Int), (r : Int)⟩
        let expect := match startBoard sq with
          | some p => p.sfenToken
          | none => ""
        note (cells.getD i "?" == expect) s!"§2 diagram {sq.name}: {cells.getD i "?"}, SFEN has {expect}"))
  ++ note (sameSet (Doc.diagram.map (·.1)) ["y", "z", "aa", "bb", "cc", "dd", "ee", "ff", "gg", "hh", "ii", "jj"])
      "§2 diagram: rank labels are not y..jj"

theorem d2_ok : d2 = [] := by native_decide

/-- D3. §3.1 table against the JSON, row by row: name, kanji, count, move
string, promotion (name, and `(=XX)` exactly when the promoted kind is an
initial kind). Every code appears exactly once. -/
def d3 : List String :=
  note (Doc.table31.length == 209) "§3.1 does not have 209 rows"
  ++ note (sameSet (Doc.table31.map (·.code)) (Code.all.map (·.info.sfen))
      && (Doc.table31.map (·.code)).eraseDups.length == 209) "§3.1 codes are not the 209 SFEN codes"
  ++ (Doc.table31.flatMap fun row =>
    match Code.ofSfen? row.code with
    | none => [s!"§3.1: unknown code {row.code}"]
    | some c =>
      let k := c.info.kind.info
      note (row.name == k.name) s!"§3.1 {row.code}: name {row.name} / JSON {k.name}"
      ++ note (row.kanji == k.kanji) s!"§3.1 {row.code}: kanji differs"
      ++ note (row.count == k.count) s!"§3.1 {row.code}: count differs"
      ++ note (row.moveText == k.moveText) s!"§3.1 {row.code}: move {row.moveText} / JSON {k.moveText}"
      ++ note (row.promName == c.info.promo.map (·.info.name)) s!"§3.1 {row.code}: promotion differs"
      ++ note (row.promCode == c.info.promo.bind (·.info.sfen)) s!"§3.1 {row.code}: (=XX) differs")

theorem d3_ok : d3 = [] := by native_decide

/-- D4. §3.1 headings: the number of kinds announced for each rank is the
number of rows under it, and the rows are exactly the codes that first appear
on that rank of Sente's camp (going from `jj` forward), from file 36 to file 1. -/
def d4 : List String :=
  let ranksFromBack : List Nat := (List.range 12).map fun (i : Nat) => 36 - i
  let firstSeen : List (Nat × List String) := Id.run do
    let mut seen : List String := []
    let mut out : List (Nat × List String) := []
    for r in ranksFromBack do
      let mut new : List String := []
      for i in [0:36] do
        match startBoard ⟨36 - (i : Int), (r : Int)⟩ with
        | some p =>
          let c := p.code.info.sfen
          if p.side == .sente && !seen.contains c then
            seen := c :: seen
            new := new ++ [c]
        | none => pure ()
      out := out ++ [(r, new)]
    pure out
  Doc.rankHeaders.flatMap fun (label, n) =>
    let rows := (Doc.table31.filter (·.rank == label)).map (·.code)
    note (rows.length == n) s!"§3.1 rank {label}: heading says {n} kinds, table has {rows.length}"
    ++ match rankOfLabel label with
      | none => [s!"§3.1: bad rank label {label}"]
      | some r => note ((firstSeen.lookup r) == some rows) s!"§3.1 rank {label}: rows are not the first appearances in file order"

theorem d4_ok : d4 = [] := by native_decide

/-- D5. §3.2 table against the JSON: every row's notations promote to one and
the same promoted-only kind with that name, kanji and move string; the rows
cover the 92 promoted-only kinds once each and list every origin. -/
def d5 : List String :=
  let rowKinds := Doc.table32.map fun row => (row, (row.notations.map kindOfNotation?).eraseDups)
  note (Doc.table32.length == 92) "§3.2 does not have 92 rows"
  ++ (rowKinds.flatMap fun (row, ks) =>
    match ks with
    | [some k] =>
      note k.info.sfen.isNone s!"§3.2 {row.name}: is an initial kind"
      ++ note (row.name == k.info.name) s!"§3.2 {row.notations}: name {row.name} / JSON {k.info.name}"
      ++ note (row.kanji == k.info.kanji) s!"§3.2 {row.name}: kanji differs"
      ++ note (row.moveText == k.info.moveText) s!"§3.2 {row.name}: move differs"
      ++ note (sameSet (row.notations.map fun n => String.ofList (n.toList.drop 1)) k.info.promotedFrom
          && row.notations.length == k.info.promotedFrom.length) s!"§3.2 {row.name}: origins differ from promoted_from"
    | _ => [s!"§3.2 {row.name}: notations do not denote one kind"])
  ++ note ((rowKinds.map (·.2)).eraseDups.length == 92) "§3.2: a kind appears in two rows"
  ++ note (Doc.promotionsInAll == (Code.all.filter (·.info.promo.isSome)).length) "§3.2: number of promotions"
  ++ note (Doc.promotionsInAll == ((allPieces .sente).filter (·.promoted)).length) "§3.2: number of +XX notations"

theorem d5_ok : d5 = [] := by native_decide

/-- D6. §4: the 14 kinds that cannot promote; the forced-promotion rule (the
same sentence as in the JSON) and the list derived from it (given by piece name
in the document): the pieces of the farthest rank, of the two farthest ranks,
and the two chariots with their four corner squares; these are all the pieces
the rule forces anywhere; the two royal promotions. -/
def d6 : List String :=
  let codesOfNames (ns : List String) : List (Option String) :=
    ns.map fun n => (Kind.ofName? n).bind (·.info.sfen)
  note (Doc.noPromotion.length == Doc.noPromotionCount) "§4: the list of non-promoting kinds does not have the announced length"
  ++ note (sameSet Doc.noPromotion noPromotionRaw && Doc.noPromotion.eraseDups.length == noPromotionRaw.length)
      "§4: non-promoting kinds differ from JSON no_promotion"
  ++ note (sameSet (codesOfNames Doc.forcedLastRank) (forcedLastRankRaw.map some)
      && Doc.forcedLastRank.length == forcedLastRankRaw.length) "§4: forced promotion (farthest rank) differs from JSON"
  ++ note (sameSet (codesOfNames Doc.forcedLastTwoRanks) (forcedLastTwoRanksRaw.map some)
      && Doc.forcedLastTwoRanks.length == forcedLastTwoRanksRaw.length) "§4: forced promotion (two farthest ranks) differs from JSON"
  ++ note (forcedRuleRaw.startsWith (Doc.forcedRule.dropEnd 1).toString)
      "§4: the rule is not the rule of JSON forced_promotion.rule"
  ++ (Doc.forcedCorners.flatMap fun (tok, sq) =>
      let sd : Side := if tok.all Char.isUpper then .sente else .gote
      match Code.ofSfen? tok.toUpper with
      | none => [s!"§4: unknown piece {tok}"]
      | some c => note (forcedSquares sd c == [sq]) s!"§4: {tok} is not forced exactly on {sq}")
  ++ note ((Doc.forcedCorners.map (·.1)) == ["RH", "LC", "rh", "lc"]
      && codesOfNames [Doc.forcedRightCorner, Doc.forcedLeftCorner] == [some "RH", some "LC"])
      "§4: the corner pieces are not the Right chariot and the Left chariot"
  ++ note (sameSet (codesOfNames (Doc.forcedLastRank ++ Doc.forcedLastTwoRanks
        ++ [Doc.forcedRightCorner, Doc.forcedLeftCorner]))
      ((Code.all.filter fun c => !(forcedSquares .sente c).isEmpty || !(forcedSquares .gote c).isEmpty).map
        fun c => some c.info.sfen))
      "§4: the derived list does not name exactly the pieces that the rule forces somewhere"
  ++ note (Doc.royalPromotions == ["CP", "DE"]
      && kindOfNotation? "+CP" == kindOfNotation? "KI" && kindOfNotation? "+DE" == kindOfNotation? "CP")
      "§4: CP → King, DE → Crown prince"

theorem d6_ok : d6 = [] := by native_decide

/-- D7. §5.1: the six range-capturing kinds are exactly the kinds with a `#`
move; the tier table (by piece name) gives every piece the tier the JSON gives
its notation; the notations named in the table have the tier of their row. -/
def d7 : List String :=
  let docKinds := Doc.rangeKinds.map kindOfNotation?
  let dataKinds := (Kind.all.filter (!·.info.move.rangecap.isEmpty)).map some
  let tierOfName (n : String) : Nat :=
    ((Doc.tiers.find? fun (_, names, _) => names.contains n).map (·.1)).getD 0
  note (sameSet docKinds dataKinds && docKinds.length == dataKinds.length) "§5.1: range-capturing kinds differ from the data"
  ++ ((allPieces .sente).flatMap fun p =>
      note (tierOfName p.kind.info.name == p.tier)
        s!"§5.1: {p.bareNotation} ({p.kind.info.name}) is tier {tierOfName p.kind.info.name} by name, {p.tier} in the JSON")
  ++ (Doc.tiers.flatMap fun (t, names, nots) =>
      (names.flatMap fun n => note (Kind.ofName? n).isSome s!"§5.1: unknown piece name {n}")
      ++ (nots.flatMap fun n => note ((Piece.ofBareNotation? n).map (·.tier) == some t) s!"§5.1: {n} is not tier {t}"))

theorem d7_ok : d7 = [] := by native_decide

/-- D8. §5.2–§5.4: the kinds with the lion move, the hook move (with its
directions) and the flying slides (with their directions) are exactly those
the document names. -/
def d8 : List String :=
  let kindsWhere (f : MoveSpec → Bool) := (Kind.all.filter fun k => f k.info.move).map some
  let lionDoc := (Doc.lionKinds.map kindOfNotation?).eraseDups
  let hookDoc := Doc.hookKinds.map fun (n, _) => kindOfNotation? n
  let flyDoc (sym : String) := ((Doc.flyKinds.lookup sym).getD []).map fun (n, _) => kindOfNotation? n
  note (sameSet lionDoc (kindsWhere (·.lion)) && lionDoc.length == 4) "§5.2: lion kinds differ from the data"
  ++ note (sameSet hookDoc (kindsWhere (!·.hook.isEmpty)) && hookDoc.length == (kindsWhere (!·.hook.isEmpty)).length)
      "§5.3: hook kinds differ from the data"
  ++ (Doc.hookKinds.flatMap fun (n, w) =>
      note ((kindOfNotation? n).map (·.info.move.hook) |>.bind (fun ds => (dirsOfWords w).map (sameSet ds)) |> (· == some true))
        s!"§5.3: hook directions of {n}")
  ++ note (sameSet (flyDoc "~") (kindsWhere (!·.fly.isEmpty)) && (flyDoc "~").length == (kindsWhere (!·.fly.isEmpty)).length)
      "§5.4: `~` kinds differ from the data"
  ++ note (sameSet (flyDoc "~3").eraseDups (kindsWhere (!·.jump3.isEmpty))) "§5.4: `~3` kinds differ from the data"
  ++ (Doc.flyKinds.flatMap fun (sym, entries) => entries.flatMap fun (n, w) =>
      let ds := (kindOfNotation? n).map fun k => if sym == "~" then k.info.move.fly else k.info.move.jump3
      note (ds.bind (fun ds => (dirsOfWords w).map (sameSet ds)) == some true) s!"§5.4: directions of {n} ({sym})")

theorem d8_ok : d8 = [] := by native_decide

/-- D9. §5.6: the two tables of landing sequences are the JSON's, with the
announced numbers of sequences (9 and 27). -/
def d9 : List String :=
  note (Doc.feOther == feOther) "§5.6: table for F/B/L/R/BL/BR differs from JSON"
  ++ note (Doc.feDiagFwd == feDiagFwd) "§5.6: table for FL/FR differs from JSON"
  ++ note (Doc.feOtherDeclared == Doc.feOther.length) "§5.6: announced number of sequences (other directions)"
  ++ note (Doc.feDiagFwdDeclared == Doc.feDiagFwd.length) "§5.6: announced number of sequences (diagonally forward)"

theorem d9_ok : d9 = [] := by native_decide

/-- D10. §6 royals = JSON royals; §7.2 group sizes = JSON `code_rule`;
§7.4 SFEN = the file. -/
def d10 : List String :=
  let rule (f : String → Bool) := (Kind.all.filter fun k => (k.info.codeRule.map f).getD false).length
  note (Doc.royals == royalsRaw) "§6: royals differ from JSON"
  ++ note (Doc.maxRoyals == 3) "§6: maximum number of royals"
  ++ note (Doc.codeGroups.map (·.2) ==
      [rule (· == "fixed"), rule (· == "rule"), rule (fun s => "fallback".isPrefixOf s), rule (· == "manual")])
      "§7.2: group sizes differ from JSON code_rule"
  ++ note ((Doc.codeGroups.map (·.2)).sum == 209) "§7.2: groups do not add up to 209"
  ++ note (Doc.sfen == startposFile) "§7.4: SFEN in the document differs from the file"

theorem d10_ok : d10 = [] := by native_decide

end Taikyoku.Check
