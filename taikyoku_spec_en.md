# Taikyoku Shogi Provisional Specification v0.1 (English translation)

Dec 3, 2026 · @eii

## 1. Scope of this document

The Japanese-lineage and English-lineage sources agree on all 804 occupied squares of the initial setup, on the moves of 286 of the 301 piece kinds, and on 191 of the 195 promotions. Every disagreement is listed in section 8 with the decision taken.

This document is the output of step 1 (rule collection). It is written so that it can be handed to step 2 (verification in Lean) as it stands. The machine-readable piece data (TSV and JSON) and the SFEN of the initial position are separate files.

### About this translation

This is an English translation of the Japanese specification 「大局将棋 暫定仕様 v0.1」 as it stood on 2026-12-03, after all eight open points had been decided. Since then it has been revised after the Lean check of 2026-12-07 (9.5), and those revisions are not yet in the Japanese text. Three things differ from the Japanese text.

- The lion move is written `lion` in move strings. The Japanese tables write `獅子`.
- The Japanese word 格, the hierarchy used by range capture, is translated as "tier". "Rank" always means a row of the board.
- Pieces are named in English with the kanji beside them. The two-letter SFEN code is the identifier in every table.

### Sources

Every source goes back to Isao Umebayashi and Shin Okano, *Sekai no Shogi* (『世界の将棋』). It is the only book that transcribes the Ohashi family document "Taikyoku Shogi Koma" (大局将棋駒). The book itself was not read for this specification.

| Source | Lineage | What was read |
| --- | --- | --- |
| [Japanese Wikipedia, "大局将棋"](https://ja.wikipedia.org/wiki/%E5%A4%A7%E5%B1%80%E5%B0%86%E6%A3%8B) | Japanese | Rules text and the initial setup. Piece moves are not in the main article but in per-piece articles. 17 articles were checked for the pieces in dispute |
| [Shogitter rules](https://shogitter.com/rule/%E5%A4%A7%E5%B1%80%E5%B0%86%E6%A3%8B) and [piece list](https://shogitter.com/rule/%E5%A4%A7%E5%B1%80%E5%B0%86%E6%A3%8B/koma) | Japanese | Rules and piece names. Moves, promotions and the initial setup were extracted mechanically from `taikyoku_defs.rs` (356 piece IDs) in the reference engine [haitaka-variants](https://github.com/na2hiro/haitaka-variants) |
| [taikyoku-shogi.com](https://taikyoku-shogi.com/) and its [explanatory article](https://note.com/nonakkan/n/n6bb0a081700c) | Japanese | Only an outline of the rules it adopted. It says piece moves follow Wikipedia, and that the lion rules and the two-go-betweens rule follow Shogitter. Its piece data could not be read |
| Old infoseek site (Web Archive) | Japanese | Could not be opened |
| [taikyoku-shogi.github.io](https://taikyoku-shogi.github.io/about) ([repo](https://github.com/taikyoku-shogi/taikyoku-shogi.github.io)) | English | Betza notation for all 301 kinds and the initial setup. It is English Wikipedia re-checked against *Sekai no Shogi* |
| [English Wikipedia, "Taikyoku shogi"](https://en.wikipedia.org/wiki/Taikyoku_shogi) | English | Rules text and the descriptions of the special pieces |
| [Games::Shogi::Taikyoku](https://metacpan.org/pod/Games::Shogi::Taikyoku) (CPAN) | English | Piece diagrams based on L. Lynn Smith's translation of around 2004. Used as an older reference |
| [jh85/taikyokushogi](https://github.com/jh85/taikyokushogi) | English | An earlier implementation based on English Wikipedia as of March 2026. Used as a copy of the English version |

Chinese-language pages were also searched. None had information of its own.

### Adoption policy

There are in effect only two lineages. The Japanese lineage runs from Japanese Wikipedia to Shogitter. The English lineage runs from L. Lynn Smith's translation to English Wikipedia and github.io. Counting sites does not give a real majority, so decisions were made in this order.

1. **Where both lineages agree, that reading is adopted.** This covers most of the specification.
2. **Where Shogitter alone differs, the other sources are followed.** There are 6 such points. Japanese Wikipedia agrees with the English lineage on them, so they were judged to be data-entry variation on the Shogitter side.
3. **Where the Japanese and English lineages split, the Japanese lineage is the default.** All the sources named for this project are Japanese-lineage, and move generation can be cross-checked against Shogitter's reference engine. The English readings are kept as alternatives.

Rule 3 applies to five points: the reading of the flying-slide pieces, the Free eagle, the Sword general, whether a range-capturing piece can capture a piece of equal or higher tier, and the promotion rule. Section 9 gives the status of each.

## 2. Board and initial setup

The board is 36 by 36 squares. Each side has 402 pieces, 804 in all. Shogitter and github.io agree on every square of the initial setup.

- **Coordinates**: Files are numbered 1 to 36 from the right as seen by Sente (the first player). Ranks are lettered from the top, which is Gote's back rank: a to z, then aa to jj. From the 27th rank on, the same letter is written twice. A square is written as file then rank. Sente's King is on `19jj` and Gote's King is on `18a`.
- **A side's own camp is 12 ranks**: The main force stands on the 10 ranks nearest the owner. The 11th rank holds 36 Pawns. The 12th rank holds 4 Dogs and 2 Go-betweens.
- **The promotion zone is 11 ranks**: A player's promotion zone is the 11 ranks farthest from that player: ranks a to k for Sente and ranks z to jj for Gote. The opponent's rank of Dogs and Go-betweens is outside the zone.
- **Gote's setup**: Sente's setup rotated by 180 degrees. Handed pieces stand on the left and right as seen by their owner, for both sides. These are the Left and Right general, Left and Right chariot, Left and Right dragon, Left and Right tiger, Left and Right mountain eagle, and the left and right Howling dog.
- **Not mirror-symmetric**: The Crown prince stands to the King's right and a Gold general to its left. Other mirror-image squares also hold different pieces: Kirin and Phoenix, White tiger and Turtle-snake, Deva and Dark spirit, and more.
- **Piece kinds**: 209 kinds stand in the initial setup and 92 appear only by promotion, 301 in total. Japanese Wikipedia's "207 kinds by name, 209 by function" is the same 209: this specification counts the Mountain eagle and the Howling dog as two kinds each, left and right.

Sente's 12 ranks are shown below. File 36 is on the left and file 1 on the right. The codes are those of the tables in section 3. The full SFEN is in section 7.

```text
    36 35 34 33 32 31 30 29 28 27 26 25 24 23 22 21 20 19 18 17 16 15 14 13 12 11 10  9  8  7  6  5  4  3  2  1
  |  .  .  .  .  . DO  .  .  .  . GB  .  .  . DO  .  .  .  .  .  . DO  .  .  . GB  .  .  .  . DO  .  .  .  .  . | y
  | PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA PA | z
  | LC SK VM FO LB VP VH CN DH DK KT HF SE SP VL IT CB LD RX CB IT VL SP SE HF KT DK DH CN VH VP LB FO VM SK RH | aa
  | CH SS VS WI RV MO FT HS WO OS EA BS ST LP TI BR IR GM GT IR BR TI LP ST BS EA OS WO HS FT MO RV WI VS SS CH | bb
  | EC BL EN HN OW CG CS SL BM BT OC SF BB OR SQ CL RD LH FE RD CL SQ OR BB SF OC BT BM SL CS CG OW HN EN VR EC | cc
  | TC VW SX DN FH IB AB EW WS YK OM CC WU EB IS IW TF PG CM TF IW IS SB NB CC OM YK WS EW AB IB FH DN SX VW TC | dd
  | WC WH HL SM PS WB FL IE FD PN YG SU BN WA FR KR CA GR LU HM PH FR WA BN SU YG PN FD IE FL WB PS SM HR WH WC | ee
  | SH CE BI RO SW YC MH VT SO LS CR CU UC RL VO GD GW DV DS GW GD VO RL UC CU CR LS SO VT MH YC SW RO BI CE SH | ff
  | SC VB KN PI CK PU HO OX CT DB SR GL LI FC GS ID WM GG VG WM ID GS FC LI GL SR DB CT OX HO PU CK PI KN VB SC | gg
  | GC SG UG RW BG RG LT LN BO WN FP RU OK PE WG FG CO KM PM CO FG WG PE OK RU FP WN BO RN RT RG BG RW UG SG GC | hh
  | RC WE TD YS FW RA FM MS RP US SN GV UT RB BD WR SI NK DE SI GU SD RB UT GV SN US RP MS FM RA FW YS TD FA RC | ii
  | LA TS RR WL FI LM TE BC UH FN ED CD FU FK RS LE GO KI CP GO RI RS FK FU WD ED FN UH BC TE RM FI WL RR WT LA | jj
```

## 3. Piece list

The tables give the code, move and promotion of the 209 initial kinds and the 92 promoted-only kinds. Except for the pieces listed in section 8, Shogitter and github.io agree on every move and promotion.

### Move notation

Directions are as seen by the piece's owner: F (forward), B (backward), L (left), R (right), FL and FR (diagonally forward), BL and BR (diagonally backward). The tables are written from Sente's side. For a Gote piece, rotate by 180 degrees.

| Symbol | Meaning |
| --- | --- |
| `F3` | Moves up to 3 squares forward. It cannot pass over a piece. `F1` is one square only |
| `F*` | Moves any number of squares forward. It cannot pass over a piece |
| `F!2` | Leaps to the 2nd square forward, over any piece in between. Only that square can be reached |
| `!(1,2)` | Leaps to the square 1 to the right and 2 forward (a knight's leap) |
| `F~` | Moves any number of squares forward, jumping over any number of pieces (5.4) |
| `F~3` | Moves any number of squares forward, jumping over at most 3 pieces (5.4) |
| `F#` | Moves forward by range capture (5.1) |
| `F^` | Slides forward and may turn 90 degrees once (5.3) |
| `lion` | Lion move (5.2) |

For every kind of move, the piece moves to the destination if it is empty and captures if it holds an enemy piece, except as restricted for range capture in 5.1. A square holding a friendly piece cannot be entered. A `;` in a move string only separates groups of moves: the piece has all of them.

The "Promotes to" column gives the piece after promotion. A name followed by `(=XX)` is also an initial kind, and the promoted piece moves as that kind does. A name without it is a promoted-only kind, whose move is in 3.2. "—" marks a piece that cannot promote.

### 3.1 Initial pieces (209 kinds)

Kinds are listed from Sente's back rank forward. Within a rank, the kinds that appear there for the first time are listed from the left (file 36). "Count" is the number per side.

**Rank jj (back rank): 23 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `LA` | Lance | 香車 | 2 | `F*` | White horse (=`WH`) |
| `TS` | Turtle-snake | 玄武 | 1 | `F1 B1 L1 R1 FL1 FR* BL* BR1` | Divine turtle |
| `RR` | Running rabbit | 走兎 | 2 | `F* B1 FL* FR* BL1 BR1` | Treacherous fox (=`TF`) |
| `WL` | Whale | 鯨鯢 | 2 | `F* B* BL* BR*` | Great whale |
| `FI` | Fire demon | 火鬼 | 2 | `F2 B2 L* R* FL* FR* BL* BR*` | Free fire |
| `LM` | Left mountain eagle | 左山鷲 | 1 | `F* B* L* R* FL* FR* BL* BR2 ; FL!2 BL!2` | Soaring eagle (=`SE`) |
| `TE` | Tengu | 天狗 | 2 | `FL^ FR^ BL^ BR^` | — |
| `BC` | Beast cadet | 獣曹 | 2 | `F2 L2 R2 FL2 FR2 BL2 BR2` | Beast officer (=`BO`) |
| `UH` | Running horse | 走馬 | 2 | `F* B1 FL* FR* ; BL!2 BR!2` | Free demon (=`FN`) |
| `FN` | Free demon | 奔鬼 | 2 | `F5 B5 L* R* FL* FR* BL* BR*` | Free king (=`FK`) |
| `ED` | Earth dragon | 地龍 | 2 | `F2 B1 FL1 FR1 BL* BR*` | Rain dragon (=`RA`) |
| `CD` | Ceramic dove | 鳩盤 | 1 | `F2 B2 L2 R2 FL* FR* BL* BR*` | — |
| `FU` | Free dream-eater | 奔獏 | 2 | `F* B* L5 R5 FL* FR* BL* BR*` | Free king (=`FK`) |
| `FK` | Free king | 奔王 | 2 | `F* B* L* R* FL* FR* BL* BR*` | Great general (=`GG`) |
| `RS` | Rear standard | 後旗 | 2 | `F* B* L* R* FL2 FR2 BL2 BR2` | Center standard (=`CT`) |
| `LE` | Left general | 左将 | 1 | `F1 B1 L1 R1 FL1 FR1 BL1 BR1` | Left army |
| `GO` | Gold general | 金将 | 2 | `F1 B1 L1 R1 FL1 FR1` | Rook (=`RO`) |
| `KI` | King | 玉将 | 1 | `F2 B2 L2 R2 FL2 FR2 BL2 BR2` | — |
| `CP` | Crown prince | 太子 | 1 | `F1 B1 L1 R1 FL1 FR1 BL1 BR1` | King (=`KI`) |
| `RI` | Right general | 右将 | 1 | `F1 B1 L1 R1 FL1 FR1 BL1 BR1` | Right army |
| `WD` | Wooden dove | 鳩槃 | 1 | `F2 B2 L2 R2 FL* FR* BL* BR*` ; leap to the 3rd diagonal square, then up to 2 more squares (5.5) | — |
| `RM` | Right mountain eagle | 右山鷲 | 1 | `F* B* L* R* FL* FR* BL2 BR* ; FR!2 BR!2` | Soaring eagle (=`SE`) |
| `WT` | White tiger | 白虎 | 1 | `F2 B2 L* R* FL*` | Divine tiger |

**Rank ii: 22 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `RC` | Reverse chariot | 反車 | 2 | `F* B*` | Whale (=`WL`) |
| `WE` | White elephant | 白象 | 1 | `F2 B2 L2 R2 FL2 FR2 BL2 BR2` | Elephant king |
| `TD` | Turtle dove | 山鳩 | 2 | `B1 L1 R1 FL5 FR5` | Great dove (=`GV`) |
| `YS` | Flying swallow | 飛燕 | 2 | `B1 FL* FR*` | Rook (=`RO`) |
| `FW` | Fowl officer | 禽吏 | 2 | `F2 L2 R2 FL3 FR3 BL3 BR3` | Fowl |
| `RA` | Rain dragon | 雨龍 | 2 | `F1 B* L* R* FL1 FR1 BL* BR*` | Great dragon (=`GD`) |
| `FM` | Forest demon | 森鬼 | 2 | `F3 B* L3 R3 FL* FR*` | Thunder runner |
| `MS` | Mountain stag | 山鹿 | 2 | `F1 B4 L2 R2 FL3 FR3` | Great stag (=`GS`) |
| `RP` | Running pup | 走狗 | 2 | `F* B* L1 R1` | Free leopard |
| `US` | Running serpent | 走蛇 | 2 | `F* B* L1 R1` | Free serpent |
| `SN` | Side serpent | 横蛇 | 2 | `F3 B1 L* R*` | Great shark |
| `GV` | Great dove | 大鳩 | 2 | `F3 B3 L3 R3 FL* FR* BL* BR*` | Wooden dove (=`WD`) |
| `UT` | Running tiger | 走虎 | 2 | `F* B* L2 R2` | Free tiger |
| `RB` | Running bear | 走熊 | 2 | `F* B* L2 R2` | Free bear |
| `BD` | Buddhist devil | 羅刹 | 1 | `B1 L1 R1 FL3 FR3` | Heavenly tetrarch |
| `WR` | Wrestler | 力士 | 1 | `FL3 FR3 BL3 BR3` | Heavenly tetrarch |
| `SI` | Silver general | 銀将 | 2 | `F1 FL1 FR1 BL1 BR1` | Vertical mover (=`VM`) |
| `NK` | Neighboring king | 近王 | 1 | `F1 L1 R1 FL1 FR1 BL1 BR1` | Front standard (=`FT`) |
| `DE` | Drunk elephant | 酔象 | 1 | `F1 L1 R1 FL1 FR1 BL1 BR1` | Crown prince (=`CP`) |
| `GU` | Guardian of the Gods | 金剛 | 1 | `F3 B3 L3 R3` | Heavenly tetrarch |
| `SD` | She-devil | 夜叉 | 1 | `B1 L3 R3 FL1 FR1` | Heavenly tetrarch |
| `FA` | Fragrant elephant | 香象 | 1 | `F2 B2 L2 R2 FL2 FR2 BL2 BR2` | Elephant king |

**Rank hh: 21 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `GC` | Gold chariot | 金車 | 2 | `F* B* L2 R2 FL1 FR1 BL1 BR1` | Playful parrot |
| `SG` | Side dragon | 横龍 | 2 | `F* L* R*` | Running dragon |
| `UG` | Running stag | 走鹿 | 2 | `B2 L* R* FL* FR*` | Free stag |
| `RW` | Running wolf | 走狼 | 2 | `F1 L* R* FL* FR*` | Free wolf |
| `BG` | Bishop general | 角将 | 2 | `FL# FR# BL# BR#` | Rain demon |
| `RG` | Rook general | 飛将 | 2 | `F# B# L# R#` | Flying crocodile |
| `LT` | Left tiger | 左虎 | 1 | `R* FL1 FR* BL1 BR*` | Turtle-snake (=`TS`) |
| `LN` | Left dragon | 左龍 | 1 | `L2 R* FR* BR*` | Vermillion sparrow (=`VR`) |
| `BO` | Beast officer | 獣吏 | 2 | `F3 L2 R2 FL3 FR3 BL3 BR3` | Beast bird |
| `WN` | Wind dragon | 風龍 | 2 | `L* R* FL* FR* BL1 BR*` | Free dragon |
| `FP` | Free pup | 奔狗 | 2 | `F* B* L2 R2 FL* FR* BL1 BR1` | Free dog |
| `RU` | Rushing bird | 行鳥 | 2 | `F2 L1 R1 FL1 FR1 BL1 BR1` | Free demon (=`FN`) |
| `OK` | Old kite | 古鵄 | 2 | `L1 R1 FL2 FR2 BL2 BR2` | Tengu (=`TE`) |
| `PE` | Peacock | 孔雀 | 2 | `BL2 BR2 ; FL^ FR^` | Tengu (=`TE`) |
| `WG` | Water dragon | 水龍 | 2 | `F* B* L* R* FL2 FR2 BL4 BR4` | Phoenix master (=`PM`) |
| `FG` | Fire dragon | 火龍 | 2 | `F* B* L* R* FL4 FR4 BL2 BR2` | Kirin master (=`KM`) |
| `CO` | Copper general | 銅将 | 2 | `F1 B1 FL1 FR1` | Side mover (=`SM`) |
| `KM` | Kirin master | 麟師 | 1 | `F* B* L3 R3 FL* FR* BL* BR* ; F!3 B!3` | — |
| `PM` | Phoenix master | 鳳師 | 1 | `F* B* L3 R3 FL* FR* BL* BR* ; FL!3 FR!3` | — |
| `RN` | Right dragon | 右龍 | 1 | `L* R2 FL* BL*` | Blue dragon (=`BL`) |
| `RT` | Right tiger | 右虎 | 1 | `L* FL* FR1 BL* BR1` | White tiger (=`WT`) |

**Rank gg: 19 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `SC` | Silver chariot | 銀車 | 2 | `F* B* FL2 FR2 BL1 BR1` | Goose wing |
| `VB` | Vertical bear | 竪熊 | 2 | `F* B1 L2 R2` | Free bear |
| `KN` | Knight | 桂馬 | 2 | `!(-1,2) !(1,2)` | Side soldier (=`SS`) |
| `PI` | Pig general | 豚将 | 2 | `B2 FL4 FR4` | Free pig |
| `CK` | Chicken general | 鶏将 | 2 | `F4 BL1 BR1` | Free chicken |
| `PU` | Pup general | 狗将 | 2 | `F4 BL1 BR1` | Free pup (=`FP`) |
| `HO` | Horse general | 馬将 | 2 | `F3 B1 FL1 FR1` | Free horse |
| `OX` | Ox general | 牛将 | 2 | `F3 B1 FL1 FR1` | Free ox |
| `CT` | Center standard | 中旗 | 2 | `F* B* L* R* FL3 FR3 BL3 BR3` | Front standard (=`FT`) |
| `DB` | Side boar | 横猪 | 2 | `F1 B1 L* R* FL1 FR1 BL1 BR1` | Free boar |
| `SR` | Silver rabbit | 銀兎 | 2 | `FL2 FR2 BL* BR*` | Whale (=`WL`) |
| `GL` | Gold stag | 金鹿 | 2 | `FL* FR* BL2 BR2` | White horse (=`WH`) |
| `LI` | Lion | 獅子 | 2 | `lion` | Furious fiend |
| `FC` | Fowl cadet | 禽曹 | 2 | `F3 L3 R3 FL3 FR3 BL3 BR3` | Fowl officer (=`FW`) |
| `GS` | Great stag | 大鹿 | 2 | `F* B* L* R* BL2 BR2 ; FL!2 FR!2` | Free stag |
| `ID` | Fierce dragon | 猛龍 | 2 | `F2 B2 L2 R2 ; FL# FR# BL# BR#` | Great dragon (=`GD`) |
| `WM` | Woodland demon | 林鬼 | 2 | `F* B* L2 R2 FL* FR* BL2 BR2` | Stone peng |
| `GG` | Great general | 大将 | 1 | `F# B# L# R# FL# FR# BL# BR#` | — |
| `VG` | Vice general | 副将 | 1 | `F!2 B!2 L!2 R!2 ; FL# FR# BL# BR#` | Great general (=`GG`) |

**Rank ff: 19 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `SH` | Stone chariot | 石車 | 2 | `F* B* L2 R2 FL1 FR1` | Walking heron |
| `CE` | Cloud eagle | 雲鷲 | 2 | `F* B* L1 R1 FL3 FR3` | Strong eagle |
| `BI` | Bishop | 角行 | 2 | `FL* FR* BL* BR*` | Dragon horse (=`DH`) |
| `RO` | Rook | 飛車 | 2 | `F* B* L* R*` | Dragon king (=`DK`) |
| `SW` | Side wolf | 横狼 | 2 | `L* R* FL1 BR1` | Free wolf |
| `YC` | Flying cat | 飛猫 | 2 | `B1 BL1 BR1 ; F!3 L!3 R!3 FL!3 FR!3` | Rook (=`RO`) |
| `MH` | Mountain hawk | 山鷹 | 2 | `F* B* L* R* FL* FR* BL2 BR2 ; F!2` | Horned falcon (=`HF`) |
| `VT` | Vertical tiger | 竪虎 | 2 | `F* B2` | Free tiger |
| `SO` | Soldier | 兵士 | 2 | `F* B* L* R*` | Cavalier |
| `LS` | Little standard | 小旗 | 2 | `F* B* L* R* FL2 FR2 BL1 BR1` | Rear standard (=`RS`) |
| `CR` | Cloud dragon | 雲龍 | 2 | `F1 B* L1 R1 FL* FR* BL* BR*` | Great dragon (=`GD`) |
| `CU` | Copper chariot | 銅車 | 2 | `F* B* FL3 FR3` | Copper elephant |
| `UC` | Running chariot | 走車 | 2 | `F* B* L* R*` | Cannon chariot |
| `RL` | Ram's-head soldier | 羊兵 | 2 | `B1 FL* FR*` | Tiger soldier |
| `VO` | Violent ox | 猛牛 | 2 | `F1 B1 FL* FR*` | Flying ox (=`FO`) |
| `GD` | Great dragon | 大龍 | 2 | `F3 B3 FL* FR* BL* BR*` | Ancient dragon |
| `GW` | Gold bird | 金翅 | 2 | `F* B* L3 R3 BL3 BR3 ; FL~3 FR~3` | Free bird |
| `DV` | Deva | 提婆 | 1 | `F1 B1 L1 R1 FL1 BL1 BR1` | King of teachings |
| `DS` | Dark spirit | 無明 | 1 | `F1 B1 L1 R1 FR1 BL1 BR1` | Buddhist spirit |

**Rank ee: 22 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `WC` | Wood chariot | 木車 | 2 | `F* B* FL1 BR1` | Wind snapping turtle |
| `WH` | White horse | 白駒 | 2 | `F* B* FL* FR*` | Great foal |
| `HL` | Howling dog (left) | 𠵇犬(左) | 1 | `F* B1` | Left dog |
| `SM` | Side mover | 横行 | 2 | `F1 B1 L* R*` | Free boar |
| `PS` | Prancing stag | 踊鹿 | 2 | `F1 B1 L2 R2 FL1 FR1` | Square mover (=`SQ`) |
| `WB` | Water buffalo | 水牛 | 2 | `F2 B2 L* R* FL* FR* BL* BR*` | Great dream-eater |
| `FL` | Ferocious leopard | 猛豹 | 2 | `F1 B1 FL1 FR1 BL1 BR1` | Bishop (=`BI`) |
| `IE` | Fierce eagle | 猛鷲 | 2 | `F1 L1 R1 FL2 FR2 BL2 BR2` | Soaring eagle (=`SE`) |
| `FD` | Flying dragon | 飛龍 | 2 | `FL!2 FR!2 BL!2 BR!2` | Dragon king (=`DK`) |
| `PN` | Poisonous serpent | 毒蛇 | 2 | `F2 B1 L2 R2 FL1 FR1` | Hook mover (=`HM`) |
| `YG` | Flying goose | 鳫飛 | 2 | `F1 B1 FL1 FR1` | Swallow's wings (=`SL`) |
| `SU` | Strutting crow | 烏行 | 2 | `F1 BL1 BR1` | Flying hawk |
| `BN` | Blind dog | 盲犬 | 2 | `B1 L1 R1 FL1 FR1` | Fierce stag (=`IS`) |
| `WA` | Water general | 水将 | 2 | `F1 B1 FL3 FR3` | Vice general (=`VG`) |
| `FR` | Fire general | 火将 | 2 | `F3 B3 FL1 FR1` | Great general (=`GG`) |
| `KR` | Kirin | 麒麟 | 1 | `F1 B1 FL1 FR1 BL1 BR1 ; L!2 R!2` | Gold bird (=`GW`) |
| `CA` | Capricorn | 摩羯 | 1 | `FL^ FR^ BL^ BR^` | Hook mover (=`HM`) |
| `GR` | Great turtle | 大亀 | 1 | `F* B* L3 R3 FL* FR* BL* BR* ; F!3 B!3` | Spirit turtle |
| `LU` | Little turtle | 小亀 | 1 | `F* B* L2 R2 FL* FR* BL* BR* ; F!2 B!2` | Treasure turtle |
| `HM` | Hook mover | 鉤行 | 1 | `F^ B^ L^ R^` | — |
| `PH` | Phoenix | 鳳凰 | 1 | `F1 B1 L1 R1 ; FL!2 FR!2 BL!2 BR!2` | Gold bird (=`GW`) |
| `HR` | Howling dog (right) | 𠵇犬(右) | 1 | `F* B1` | Right dog |

**Rank dd: 21 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `TC` | Tile chariot | 瓦車 | 2 | `F* B* FR1 BL1` | Running tile |
| `VW` | Vertical wolf | 竪狼 | 2 | `F* B3 L1 R1` | Running wolf (=`RW`) |
| `SX` | Side ox | 横牛 | 2 | `L* R* FR1 BL1` | Flying ox (=`FO`) |
| `DN` | Donkey | 驢馬 | 2 | `F2 B2 L2 R2` | Ceramic dove (=`CD`) |
| `FH` | Flying horse | 馬麟 | 2 | `FL2 FR2 BL2 BR2` | Free king (=`FK`) |
| `IB` | Fierce bear | 猛熊 | 2 | `F1 L1 R1 FL2 FR2` | Great bear |
| `AB` | Angry boar | 嗔猪 | 2 | `L1 R1 FL1 FR1 BL1 BR1` | Free boar |
| `EW` | Evil wolf | 悪狼 | 2 | `F1 L1 R1 FL1 FR1` | Poisonous wolf |
| `WS` | Wind horse | 風馬 | 2 | `F* B2 FL1 FR1` | Heavenly horse |
| `YK` | Flying chicken | 鶏飛 | 2 | `L1 R1 FL1 FR1` | Raiding hawk |
| `OM` | Old monkey | 古猿 | 2 | `B1 FL1 FR1 BL1 BR1` | Mountain witch |
| `CC` | Chinese cock | 淮鶏 | 2 | `B1 L1 R1 FL1 FR1` | Wizard stork |
| `WU` | Western barbarian | 西戎 | 1 | `F2 B2 L1 R1 FL1 FR1` | Lion dog (=`LD`) |
| `EB` | Eastern barbarian | 東夷 | 1 | `F2 B2 L1 R1 FL1 FR1` | Lion (=`LI`) |
| `IS` | Fierce stag | 猛鹿 | 2 | `F1 FL1 FR1 BL1 BR1` | Rushing boar |
| `IW` | Fierce wolf | 猛狼 | 2 | `F1 B1 L1 R1 FL1 FR1` | Bear's eyes |
| `TF` | Treacherous fox | 隠狐 | 2 | `F* B* FL* FR* BL* BR*` | Mountain crane |
| `PG` | Peng master | 鵬師 | 1 | `F* B* L5 R5 FL* FR* BL5 BR5 ; FL!3 FR!3` | — |
| `CM` | Center master | 中師 | 1 | `F* B* L3 R3 FL* FR* BL3 BR3 ; F!2 B!2 FL!2 FR!2` | — |
| `SB` | Southern barbarian | 南蛮 | 1 | `F1 B1 L2 R2 FL1 FR1` | Gold bird (=`GW`) |
| `NB` | Northern barbarian | 北狄 | 1 | `F1 B1 L2 R2 FL1 FR1` | Wooden dove (=`WD`) |

**Rank cc: 20 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `EC` | Earth chariot | 土車 | 2 | `F* B* L1 R1` | Reed bird |
| `BL` | Blue dragon | 青龍 | 1 | `F* B* L2 R2 FR*` | Divine dragon |
| `EN` | Enchanted badger | 変狸 | 2 | `F2 B2 L2 R2` | Ceramic dove (=`CD`) |
| `HN` | Horseman | 騎兵 | 2 | `F* B* L2 R2 FL* FR*` | Cavalier |
| `OW` | Swooping owl | 鴟行 | 2 | `F1 BL1 BR1` | Cloud eagle (=`CE`) |
| `CG` | Climbing monkey | 登猿 | 2 | `F1 B1 FL1 FR1` | Fierce stag (=`IS`) |
| `CS` | Cat sword | 猫刄 | 2 | `FL1 FR1 BL1 BR1` | Dragon horse (=`DH`) |
| `SL` | Swallow's wings | 燕羽 | 2 | `F1 B1 L* R*` | Gliding swallow |
| `BM` | Blind monkey | 盲猿 | 2 | `L1 R1 FL1 FR1 BL1 BR1` | Flying stag |
| `BT` | Blind tiger | 盲虎 | 2 | `B1 L1 R1 FL1 FR1 BL1 BR1` | Flying stag |
| `OC` | Ox chariot | 牛車 | 2 | `F*` | Plodding ox |
| `SF` | Side flier | 横飛 | 2 | `L* R* FL1 FR1 BL1 BR1` | Side dragon (=`SG`) |
| `BB` | Blind bear | 盲熊 | 2 | `L1 R1 FL1 FR1 BL1 BR1` | Flying stag |
| `OR` | Old rat | 老鼠 | 2 | `F1 BL1 BR1` | Mocking bird |
| `SQ` | Square mover | 方行 | 2 | `F* B* L* R*` | Strong chariot |
| `CL` | Coiled serpent | 蟠蛇 | 2 | `F1 B1 BL1 BR1` | Coiled dragon |
| `RD` | Reclining dragon | 臥龍 | 2 | `F1 B1 L1 R1` | Great dragon (=`GD`) |
| `LH` | Lion hawk | 獅鷹 | 1 | `lion ; FL* FR* BL* BR*` | — |
| `FE` | Free eagle | 奔鷲 | 1 | `F* B* L* R* FL* FR* BL* BR*` ; Free eagle multi-step move (5.6) | — |
| `VR` | Vermillion sparrow | 朱雀 | 1 | `F1 B1 L1 R1 FL* FR1 BL1 BR*` | Divine sparrow |

**Rank bb: 19 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `CH` | Chariot soldier | 車兵 | 2 | `F* B* L2 R2 FL* FR* BL* BR*` | Heavenly tetrarch king |
| `SS` | Side soldier | 横兵 | 2 | `F2 B1 L* R*` | Water buffalo (=`WB`) |
| `VS` | Vertical soldier | 竪兵 | 2 | `F* B1 L2 R2` | Chariot soldier (=`CH`) |
| `WI` | Wind general | 風将 | 2 | `F3 B1 FL1 FR1` | Fierce wind |
| `RV` | River general | 川将 | 2 | `F3 B1 FL1 FR1` | Huai river |
| `MO` | Mountain general | 山将 | 2 | `F1 B1 FL3 FR3` | Mount Tai |
| `FT` | Front standard | 前旗 | 2 | `F* B* L* R* FL3 FR3 BL3 BR3` | Great standard (=`GT`) |
| `HS` | Horse soldier | 馬兵 | 2 | `F* B1 L3 R3 FL* FR*` | Running horse (=`UH`) |
| `WO` | Wood general | 木将 | 2 | `FL2 FR2` | White elephant (=`WE`) |
| `OS` | Ox soldier | 牛兵 | 2 | `F* B1 L3 R3 FL* FR*` | Running ox |
| `EA` | Earth general | 土将 | 2 | `F1 B1` | White elephant (=`WE`) |
| `BS` | Boar soldier | 猪兵 | 2 | `F* B1 L2 R2 FL* FR*` | Running boar |
| `ST` | Stone general | 石将 | 2 | `FL1 FR1` | White elephant (=`WE`) |
| `LP` | Leopard soldier | 豹兵 | 2 | `F* B1 L2 R2 FL* FR*` | Running leopard |
| `TI` | Tile general | 瓦将 | 2 | `B1 FL1 FR1` | White elephant (=`WE`) |
| `BR` | Bear soldier | 熊兵 | 2 | `F* B1 L2 R2 FL* FR*` | Strong bear |
| `IR` | Iron general | 鉄将 | 2 | `F1 FL1 FR1` | White elephant (=`WE`) |
| `GM` | Great master | 大師 | 1 | `F* B* L5 R5 FL* FR* BL5 BR5 ; F!3 FL!3 FR!3` | — |
| `GT` | Great standard | 大旗 | 1 | `F* B* L* R* FL* FR* BL3 BR3` | — |

**Rank aa: 20 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `LC` | Left chariot | 左車 | 1 | `F* L1 FR* BL*` | Left iron chariot |
| `SK` | Side monkey | 横猿 | 2 | `B1 L* R* FL1 FR1` | Side soldier (=`SS`) |
| `VM` | Vertical mover | 竪行 | 2 | `F* B* L1 R1` | Flying ox (=`FO`) |
| `FO` | Flying ox | 飛牛 | 2 | `F* B* FL* FR* BL* BR*` | Fire ox |
| `LB` | Longbow soldier | 弩兵 | 2 | `F* B1 L2 R2 FL5 FR5` | Longbow general |
| `VP` | Vertical pup | 竪狗 | 2 | `F* B1 BL1 BR1` | Leopard king |
| `VH` | Vertical horse | 竪馬 | 2 | `F* B1 FL1 FR1` | Dragon horse (=`DH`) |
| `CN` | Cannon soldier | 炮兵 | 2 | `F7 B1 L3 R3 FL5 FR5` | Cannon general |
| `DH` | Dragon horse | 龍馬 | 2 | `F1 B1 L1 R1 FL* FR* BL* BR*` | Horned falcon (=`HF`) |
| `DK` | Dragon king | 龍王 | 2 | `F* B* L* R* FL1 FR1 BL1 BR1` | Soaring eagle (=`SE`) |
| `KT` | Sword soldier | 刀兵 | 2 | `B1 FL1 FR1` | Sword general |
| `HF` | Horned falcon | 角鷹 | 2 | `F* B* L* R* FL* FR* BL* BR* ; F!2` | Great hawk |
| `SE` | Soaring eagle | 飛鷲 | 2 | `F* B* L* R* FL* FR* BL* BR* ; FL!2 FR!2` | Great eagle |
| `SP` | Spear soldier | 鎗兵 | 2 | `F* B1 L1 R1` | Spear general |
| `VL` | Vertical leopard | 竪豹 | 2 | `F* B1 L1 R1 FL1 FR1` | Great leopard |
| `IT` | Fierce tiger | 猛虎 | 2 | `F*` | Great tiger |
| `CB` | Crossbow soldier | 弓兵 | 2 | `F5 B1 L3 R3 FL3 FR3` | Crossbow general |
| `LD` | Lion dog | 狛犬 | 1 | `F* B* L* R* FL* FR* BL* BR* ; F!3 B!3 L!3 R!3 FL!3 FR!3 BL!3 BR!3` | Great elephant |
| `RX` | Roaring dog | 吼犬 | 1 | `F* B* L* R* FL* FR* BL3 BR3 ; F!3 B!3 L!3 R!3 FL!3 FR!3` | Lion dog (=`LD`) |
| `RH` | Right chariot | 右車 | 1 | `F* R1 FL* BR*` | Right iron chariot |

**Rank z: 1 kind**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `PA` | Pawn | 歩兵 | 36 | `F1` | Gold general (=`GO`) |

**Rank y: 2 kinds**

| Code | Piece | Kanji | Count | Move | Promotes to |
| --- | --- | --- | --- | --- | --- |
| `DO` | Dog | 犬 | 4 | `F1 FL1 FR1` | Multi general |
| `GB` | Go-between | 仲人 | 2 | `F1 B1` | Drunk elephant (=`DE`) |

### 3.2 Promoted-only pieces (92 kinds)

These kinds are not in the initial setup and appear only by promotion. In SFEN a promoted piece is written as `+` followed by the code it had before promotion. A kind with several origins has one notation per origin.

| Notation | Piece | Kanji | Move |
| --- | --- | --- | --- |
| `+RI` | Right army | 右軍 | `F1 B1 L1 R* FL1 FR* BL1 BR*` |
| `+LE` | Left army | 左軍 | `F1 B1 L* R1 FL* FR1 BL* BR1` |
| `+FI` | Free fire | 奔火 | `F5 B5 L* R* FL* FR* BL* BR*` |
| `+WL` | Great whale | 大鯨 | `F* B* FL* FR* BL* BR*` |
| `+WT` | Divine tiger | 神虎 | `F* B2 L* R* FL*` |
| `+TS` | Divine turtle | 神亀 | `F1 B1 L1 R1 FL1 FR* BL* BR*` |
| `+WE` `+FA` | Elephant king | 象王 | `F2 B2 L2 R2 FL* FR* BL* BR*` |
| `+FW` | Fowl | 禽鳥 | `F* B2 L3 R3 FL* FR* BL* BR*` |
| `+FM` | Thunder runner | 雷走 | `F* B4 L4 R4 FL* FR*` |
| `+RP` | Free leopard | 奔豹 | `F* B* FL* FR* BL* BR*` |
| `+US` | Free serpent | 奔蛇 | `F* B* BL* BR*` |
| `+SN` | Great shark | 大鱗 | `F* B* L* R* FL5 FR5 BL2 BR2` |
| `+VT` `+UT` | Free tiger | 奔虎 | `B* L* R* FL* FR* BL* BR*` |
| `+VB` `+RB` | Free bear | 奔熊 | `F* B* FL* FR* BL* BR*` |
| `+BD` `+WR` `+GU` `+SD` | Heavenly tetrarch | 四天 | `F4 B4 L4 R4 FL4 FR4 BL4 BR4` |
| `+GC` | Playful parrot | 遊䳇 | `F* B* L5 R5 FL3 FR3 BL2 BR2` |
| `+SG` | Running dragon | 走龍 | `F* B5 L* R* FL* FR* BL* BR*` |
| `+GS` `+UG` | Free stag | 奔鹿 | `F* B* L* R* FL* FR* BL* BR*` |
| `+SW` `+RW` | Free wolf | 奔狼 | `F* L* R* FL* FR*` |
| `+BG` | Rain demon | 霖鬼 | `F3 B* L2 R2 BL2 BR2 ; FL~ FR~` |
| `+RG` | Flying crocodile | 飛鰐 | `FL3 FR3 BL2 BR2 ; F# B# L# R#` |
| `+BO` | Beast bird | 獣鳥 | `F* B2 L3 R3 FL* FR* BL* BR*` |
| `+WN` | Free dragon | 奔龍 | `B* L* R* FL* FR* BL* BR*` |
| `+FP` | Free dog | 奔犬 | `F* B* L2 R2 FL* FR* BL2 BR2` |
| `+SC` | Goose wing | 鴻翼 | `F* B* L3 R3 FL1 FR1 BL1 BR1` |
| `+PI` | Free pig | 奔豚 | `F* B* L2 R2 FL* FR* BL1 BR1` |
| `+CK` | Free chicken | 奔鶏 | `F* B* L2 R2 FL* FR* BL2 BR2` |
| `+HO` | Free horse | 奔馬 | `F* B* L2 R2 FL* FR* BL1 BR1` |
| `+OX` | Free ox | 奔牛 | `F* B* L2 R2 FL* FR* BL1 BR1` |
| `+AB` `+SM` `+DB` | Free boar | 奔猪 | `F* B1 L* R* FL* FR*` |
| `+LI` | Furious fiend | 奮迅 | `lion ; F3 B3 L3 R3 FL3 FR3 BL3 BR3` |
| `+WM` | Stone peng | 石鵬 | `L5 R5 FL* FR* BL* BR*` |
| `+SH` | Walking heron | 歩䳲 | `F* B* L2 R2 FL2 FR2` |
| `+CE` | Strong eagle | 勁鷲 | `F* B* L* R* FL* FR* BL* BR*` |
| `+HN` `+SO` | Cavalier | 騎士 | `F* B* L* R* FL* FR*` |
| `+CU` | Copper elephant | 銅象 | `F* B* L1 R1 FL1 FR1 BL1 BR1` |
| `+UC` | Cannon chariot | 炮車 | `F* B* L1 R1 FL* FR*` |
| `+RL` | Tiger soldier | 虎兵 | `F2 B1 FL* FR*` |
| `+GD` | Ancient dragon | 元龍 | `FL* FR* BL* BR* ; F~ B~` |
| `+GW` | Free bird | 奔翅 | `F* B* L* R* BL3 BR3 ; FL~3 FR~3` |
| `+DS` | Buddhist spirit | 法性 | `lion ; F* B* L* R* FL* FR* BL* BR*` |
| `+DV` | King of teachings | 教王 | `F~3 B~3 L~3 R~3 FL~3 FR~3 BL~3 BR~3` |
| `+WC` | Wind snapping turtle | 風鼈 | `F* B* FL2 FR2` |
| `+WH` | Great foal | 大駒 | `F* B* L2 R2 FL* FR*` |
| `+HL` | Left dog | 左犬 | `F* B1 BR*` |
| `+HR` | Right dog | 右犬 | `F* B1 BL*` |
| `+WB` | Great dream-eater | 大獏 | `F* B* L* R* FL* FR* BL* BR* ; L!3 R!3` |
| `+SU` | Flying hawk | 飛鷹 | `F1 FL* FR* BL* BR*` |
| `+LU` | Treasure turtle | 宝亀 | `F* B* L* R* FL* FR* BL* BR* ; F!2 B!2 L!2 R!2` |
| `+GR` | Spirit turtle | 霊亀 | `F* B* L* R* FL* FR* BL* BR* ; F!3 B!3 L!3 R!3` |
| `+TC` | Running tile | 走瓦 | `F* B* L2 R2` |
| `+IB` | Great bear | 大熊 | `F* B1 L1 R1 FL* FR*` |
| `+EW` | Poisonous wolf | 毒狼 | `F1 B1 L1 R1 FL1 FR1 BL1 BR1` |
| `+WS` | Heavenly horse | 天馬 | `F* ; !(-1,-2) !(-1,2) !(1,-2) !(1,2)` |
| `+YK` | Raiding hawk | 延鷹 | `F* L1 R1 FL1 FR1` |
| `+OM` | Mountain witch | 山母 | `B* FL* FR* BL* BR*` |
| `+CC` | Wizard stork | 仙鷦 | `B* L* R* FL* FR*` |
| `+IS` | Rushing boar | 行猪 | `F1 L1 R1 FL1 FR1 BL1 BR1` |
| `+IW` | Bear's eyes | 熊眼 | `F1 B1 L1 R1 FL1 FR1 BL1 BR1` |
| `+TF` | Mountain crane | 山鶻 | `F* B* L* R* FL* FR* BL* BR*` |
| `+EC` | Reed bird | 芦鳥 | `F* B* L2 R2 BL2 BR2` |
| `+VR` | Divine sparrow | 神雀 | `F1 B1 L1 R1 FL* FR1 BL* BR*` |
| `+BL` | Divine dragon | 神龍 | `F* B* L2 R* FR*` |
| `+SL` | Gliding swallow | 燕行 | `F* B* L* R*` |
| `+BM` `+BT` `+BB` | Flying stag | 飛鹿 | `F* B* L1 R1 FL1 FR1 BL1 BR1` |
| `+OC` | Plodding ox | 歬牛 | `F* B* FL1 FR1 BL1 BR1` |
| `+OR` | Mocking bird | 古時鳥 | `F* B* FL* FR*` |
| `+SQ` | Strong chariot | 強車 | `F* B* L* R* FL* FR*` |
| `+CL` | Coiled dragon | 蟠龍 | `F* B* BL* BR*` |
| `+CH` | Heavenly tetrarch king | 四天王 | `F~ B~ L~ R~ FL~ FR~ BL~ BR~` |
| `+WI` | Fierce wind | 暴風 | `F* B* L1 R1 FL* FR* BL* BR*` |
| `+RV` | Huai river | 淮川 | `F1 B1 L* R* FL* FR* BL* BR*` |
| `+MO` | Mount Tai | 泰山 | `F5 L5 R5 FL* FR* BL* BR*` |
| `+OS` | Running ox | 走牛 | `F* B2 L* R* FL* FR*` |
| `+BS` | Running boar | 走猪 | `F* B* L1 R1` |
| `+LP` | Running leopard | 走豹 | `F* L* R* FL* FR*` |
| `+BR` | Strong bear | 強熊 | `F* B2 L* R* FL* FR* BL* BR*` |
| `+RH` | Right iron chariot | 右鉄車 | `R1 FL* BL* BR*` |
| `+LC` | Left iron chariot | 左鉄車 | `L1 FR* BL* BR*` |
| `+FO` | Fire ox | 火牛 | `F* B* L1 R1 FL* FR* BL* BR*` |
| `+LB` | Longbow general | 弩将 | `F* B* L5 R5 FL* FR*` |
| `+VP` | Leopard king | 豹王 | `F5 B5 L5 R5 FL5 FR5 BL5 BR5` |
| `+CN` | Cannon general | 炮将 | `F* B2 L3 R3 FL* FR*` |
| `+KT` | Sword general | 刀将 | `B1 FL3 FR3` |
| `+HF` | Great hawk | 大鷹 | `B* L* R* FL* FR* BL* BR* ; F~` |
| `+SE` | Great eagle | 大鷲 | `F* B* L* R* BL* BR* ; FL~ FR~` |
| `+SP` | Spear general | 鎗将 | `F* B2 L3 R3` |
| `+VL` | Great leopard | 大豹 | `F* B1 L2 R2 FL3 FR3` |
| `+IT` | Great tiger | 大虎 | `F1 B* L* R*` |
| `+CB` | Crossbow general | 弓将 | `F* B2 L3 R3 FL5 FR5` |
| `+LD` | Great elephant | 大象 | `FL3 FR3 ; F~3 B~3 L~3 R~3 BL~3 BR~3` |
| `+DO` | Multi general | 雜将 | `F* B* FL* FR*` |

There are 195 promotions in all. A promoted piece whose kind is also an initial kind moves as that kind does in 3.1. An example is `+GO`, a Rook promoted from a Gold general. A promoted piece cannot promote again, so `+GO` and `RO` are treated as different pieces.

## 4. Promotion

Promotion is optional and takes place in the 11-rank promotion zone. Promotion by capture is not used. This is Shogitter's rule, and it is the decided rule. The reference engine's code confirms it: promotion is optional on a move that starts or ends in the zone, and forced on a move to a square from which the piece could never move again.

- **Promotion zone**: The 11 ranks farthest from the player. Ranks a to k for Sente and ranks z to jj for Gote.
- **Moves that can promote**: A move whose start square or end square is in the zone. The player chooses whether to promote. A move into the zone, a move inside it and a move out of it all qualify. This is Shogitter's implementation. Japanese Wikipedia only says that a piece can promote when it enters the enemy camp.
- **When the piece promotes**: After the move is finished. A piece that lands several times in one move can promote after its last step if any one of its steps (from one landing to the next) starts or ends in the zone. Squares jumped over, the squares a slide passes through, and the corner of a hook move do not count. Whether promotion is forced is decided by the final square. Of the multi-landing pieces only the Lion LI can promote: the Free eagle and the Lion hawk cannot, and the Furious fiend and the Buddhist spirit are already promoted. Its right to promote can therefore depend on the route: from 10l, 10l11l cannot promote, while 10l10k11l+ and even 10l10k10l+ (back on its own square) can. This is intended. All of this matches Shogitter's implementation.
- **Forced promotion**: An unpromoted piece must promote if it would have no move from its destination square on an empty board. This rule is the definition, and the following list is derived from it: the Pawn, Lance, Iron general, Stone general, Wood general, Ox chariot, Fierce tiger and Dog on the farthest rank; the Knight on either of the two farthest ranks; the Right chariot on the right-hand end of the farthest rank and the Left chariot on its left-hand end, as seen by the owner (Sente: RH on 1a, LC on 36a; Gote: rh on 36jj, lc on 1jj). Shogitter decides forced promotion by rank only and misses the two chariot squares.
- **One promotion only**: A promoted piece never reverts and never promotes again.
- **Pieces that cannot promote (14 kinds)**: King `KI`, Great general `GG`, Wooden dove `WD`, Ceramic dove `CD`, Tengu `TE`, Phoenix master `PM`, Kirin master `KM`, Peng master `PG`, Center master `CM`, Great master `GM`, Great standard `GT`, Hook mover `HM`, Lion hawk `LH`, Free eagle `FE`. These are the same 14 kinds that Japanese Wikipedia lists.
- **Promotions involving royals**: The Crown prince `CP` promotes to King, and the Drunk elephant `DE` promotes to Crown prince. Both are royals after promotion (section 6).

Other sources give other rules. github.io always promotes a piece that enters the zone, and taikyoku-shogi.com only says that promotion is automatic. English Wikipedia gives two versions side by side: promotion on a piece's first capture, and compulsory promotion on entering the zone. Japanese Wikipedia describes optional promotion and does not mention forced promotion. Only Shogitter spells out the form "forced only when the piece could not move again", and that form was chosen.

## 5. Special pieces

There are six kinds of move beyond ordinary steps, slides and leaps: range capture, the lion move, the hook move, the flying slide, the Wooden dove's leap, and the Free eagle's multi-step move. Taikyoku shogi has no effect that comes from a piece standing still, such as the Fire demon's burning or the Heavenly tetrarch's freezing in Tenjiku shogi.

### 5.1 Range capture (`#`)

Six kinds have it: Great general `GG`, Vice general `VG`, Bishop general `BG`, Rook general `RG`, Fierce dragon `ID` and Flying crocodile `+RG`. All sources agree on the tiers.

| Tier | Pieces |
| --- | --- |
| 4 | King and Crown prince (including the promoted King `+CP` and the promoted Crown prince `+DE`) |
| 3 | Great general |
| 2 | Vice general |
| 1 | Bishop general, Rook general, Fierce dragon, Flying crocodile |
| 0 | All other pieces |

- In a `#` direction the piece moves any number of squares. It can jump over any piece on the way whose tier is lower than its own, friend or enemy.
- Every piece jumped over is captured. Friendly pieces are removed from the board too. A range capture that jumps over friendly pieces only is legal and captures just those pieces: in the initial position 19gg19y is a legal move for Sente that removes seven Sente pieces and nothing else.
- A piece of equal or higher tier cannot be jumped over.
- The piece can land on an empty square or on an enemy piece, which it captures, except as in the next bullet. It cannot land on a friendly piece.
- An enemy piece of equal or higher tier can be captured as by an ordinary slide, provided nothing has been jumped over before it. Once at least one piece has been jumped over, the moving piece cannot land on that square and can go no farther than the square before it. In the initial position Sente's Great general can advance along file 19 as far as `19b`, but cannot land on `19a`, where the Crown prince stands. This is Shogitter's implementation. The English lineage says that a piece of equal or higher tier cannot be captured (section 9).
- Promotion changes the tier. A Bishop general (tier 1) that promotes to Rain demon becomes tier 0. A Fire general or a Vice general that promotes to Great general becomes tier 3.

In Shogitter's definitions, the Crown prince promoted from a Drunk elephant is missing from the list of pieces that cannot be jumped over. This specification puts both kinds of Crown prince in tier 4.

### 5.2 Lion move (`lion`)

Four kinds have it: Lion `LI` (including `+EB`, the Lion promoted from an Eastern barbarian), Furious fiend `+LI`, Lion hawk `LH` and Buddhist spirit `+DS`. It is the same move as the Lion's in Chu shogi.

- Within one move the piece may take up to two steps, each to one of the 8 adjacent squares. The direction may change between the steps.
- It can capture an enemy piece on the first step and another on the second.
- The second step may return to the starting square. If the first step captured, this is igui (capture without moving). If it did not, the move is a pass in place (jitto).
- It can also leap directly to any of the 16 squares two squares away, over any piece in between.
- The Furious fiend adds a slide of up to 3 squares in all directions, the Lion hawk adds diagonal slides, and the Buddhist spirit adds slides in all directions.

The special lion rules of Chu shogi (sen-jishi and the others) are not adopted. Section 6 gives the reason.

### 5.3 Hook move (`^`)

The Hook mover `HM` has it orthogonally, the Tengu `TE` and the Capricorn `CA` diagonally, and the Peacock `PE` diagonally forward.

- The piece slides any number of squares in the marked direction. On an empty square along the way it may turn 90 degrees once, to either side, and slide any number of squares more. It need not turn.
- It cannot jump over pieces. It stops where it captures. It captures at most one piece per move.
- The Peacock can start only in the two diagonally forward directions, but after turning it can also travel diagonally backward.

Shogitter and the English-lineage sources agree. The Capricorn moves as in the makadaishogi specification (a Bishop's move twice in one move, the second at a right angle, stopping on capture). Only its promotion differs. The Tengu also appears in Dai dai shogi and Tai shogi, where it can also step one square orthogonally. The Taikyoku table on Japanese Wikipedia has no orthogonal move and says the piece cannot reach squares off its own diagonals. English Wikipedia notes that the Capricorn may be able to step one square orthogonally, but no other source supports this.

### 5.4 Flying slide (`~` and `~3`)

| Symbol | Move | Pieces |
| --- | --- | --- |
| `~` | Moves any number of squares in that direction, jumping over any number of pieces in between | Great hawk `+HF` (forward), Great eagle `+SE` (diagonally forward), Heavenly tetrarch king `+CH` (all directions), Ancient dragon `+GD` (forward and backward), Rain demon `+BG` (diagonally forward) |
| `~3` | The same, but at most 3 pieces can be jumped over | Gold bird `GW` and Free bird `+GW` (diagonally forward), Great elephant `+LD` (orthogonally and diagonally backward), King of teachings `+DV` (all directions) |

- The piece can land on an empty square or on an enemy piece, which it captures.
- Pieces jumped over are not captured. Friendly and enemy pieces can both be jumped over, and tier plays no part.

`~` follows Japanese Wikipedia's wording, "can move any number of squares, jumping over any number of pieces". Shogitter reads it the same way. The English lineage reads it as "leap to the marked square (the 2nd square), then slide normally from there". Both lineages agree on `~3`. In the Japanese lineage the Treacherous fox and the Mountain crane are ordinary sliders with no jumping. Section 8 lists the differences.

### 5.5 Wooden dove `WD`

Besides moving up to 2 squares orthogonally and sliding diagonally, it can leap to the 3rd square diagonally. Pieces on the 1st and 2nd squares are jumped over. If an enemy piece is on the 3rd square, the dove captures it and stops there. If the 3rd square is empty, the dove can slide on up to 2 more squares in the same direction as an ordinary slide: it can capture on the 4th square, and it can reach the 5th square only if the 4th is also empty, capturing there too. Shogitter's implementation and github.io agree, and L. Lynn Smith's "leap 3 then step 2" is consistent with this.

### 5.6 Free eagle `FE`

It slides any number of squares in all directions. In addition, it can make several steps in succession along one line in a single move. Shogitter's definition is adopted as it is.

Choose one direction and number the squares in that direction 1, 2, 3, 4 from the nearest. 0 is the starting square. The table lists the squares landed on, in order.

| Direction | Landing sequences |
| --- | --- |
| Forward, backward, left, right, diagonally backward (9 sequences) | 1 / 1→0 / 1→2 / 1→2→1 / 1→2→3 / 1→3 / 2 / 2→1 / 2→3 |
| Diagonally forward (27 sequences) | 1 / 1→0 / 1→2 / 1→2→0 / 1→2→1 / 1→2→1→0 / 1→2→1→2 / 1→2→3 / 1→2→3→2 / 1→2→3→4 / 1→2→4 / 1→3 / 1→3→2 / 1→3→4 / 1→4 / 2 / 2→0 / 2→1 / 2→1→0 / 2→1→2 / 2→3 / 2→3→2 / 2→3→4 / 2→4 / 3 / 3→2 / 3→4 |

- An enemy piece on a landing square is captured. The piece cannot land on a friendly piece.
- Where the numbers skip, the squares in between are jumped over. Pieces on jumped squares are not captured.
- Landing on 0 means returning to the starting square. Returning after a capture is igui. Returning without a capture is a pass in place.
- The piece makes at most 4 steps in one move. If a step captures the opponent's last royal, the game ends at that point.

Compared with Japanese Wikipedia's enumeration of "3 moves' worth" and "4 moves' worth", all 20 of its diagonally forward sequences are included. In the other directions, Wikipedia's "jump over 1 and 2 to 3" is missing from Shogitter, and Shogitter's "2→1" is missing from Wikipedia. The English lineage reads the move as "leap to the 2nd or 3rd square (also the 4th when diagonally forward), then slide".

### 5.7 Handed pieces

The Left mountain eagle `LM` and the Right mountain eagle `RM` move as mirror images of each other, and both are inscribed 山鷲 on the piece face. The two Howling dogs move alike. The left one `HL` promotes to Left dog and the right one `HR` promotes to Right dog. SFEN distinguishes them by separate codes.

## 6. Winning, illegal moves and repetition

The side that captures all of the opponent's royals wins. The special lion rules of Chu shogi are not adopted.

### Winning and losing

- **Royals**: Four pieces are called royals: the King `KI`, the Crown prince `CP`, the King promoted from a Crown prince `+CP`, and the Crown prince promoted from a Drunk elephant `+DE`. A side can have at most 3 royals at the same time.
- **End of the game**: The side that has lost all its royals loses. The game ends the moment the last royal is captured, and the rest of a multi-step move is not played. The move is recorded with the landings actually made.
- **Check**: A player may leave a check unanswered, and may move a royal to a square where it can be captured. Checkmate is not an end condition in the rules.
- **No legal move**: The side to move loses.
- **Pieces in hand**: None. Captured pieces are removed from the game.
- **Passing**: There is no separate pass move. A move of a lion-move piece or the Free eagle that returns to its starting square without capturing has the effect of a pass. Examples are a step to an adjacent empty square and back, and the Free eagle's 2→0 diagonally forward, which works even when all eight neighbours are occupied.

The sources nearly agree on how the game is won. Shogitter, English Wikipedia and github.io say "capture all royals". Only Japanese Wikipedia says "the side that checkmates the last King or Crown prince wins". Capture is simpler to implement and to verify, so it was adopted.

### Repetition

When the same position (the pieces on the board and the side to move) occurs for the fourth time, the game is a draw. However, if every move made by one side between the first and the fourth occurrence of that position gave check, the side giving check loses. This is the same definition as perpetual check in standard shogi. A move gives check if the opponent is in check after it; a move that leaves an existing check in place, such as a pass, also counts. If both sides gave check with every move (possible here, because a check may be ignored), the game is a draw. Positions are compared by the SFEN board field and the side to move, so promoted pieces of different origin, such as +WE and +FA, make the positions different. Shogitter also includes the origin. Shogitter and taikyoku-shogi.com treat it the same way.

A side is in check when the opponent could capture all of that side's royals with its next single move. With one royal, this is the state in which that royal can be captured. With two or more royals, it is check only if all of them can be captured in one move. The only pieces that can capture two or more royals in one move are the pieces with the lion move (Lion, Furious fiend, Lion hawk, Buddhist spirit; at most 2 royals) and the Free eagle (at most 4 diagonally forward, at most 3 in the other directions). A range-capturing piece also captures several pieces in one move, but royals are tier 4 and cannot be jumped over, so the only royal it can capture is the one on its landing square. Under this definition, a side that loses by having its royals captured was always in check immediately before. Shogitter counts it as check when any one royal can be captured, whatever the number of royals, so this point differs from Shogitter.

### Illegal moves

- **Two Pawns or two Go-betweens on one file**: Not included as a rule. There are no pieces in hand, and Pawns and Go-betweens move only along their file, so two of them never stand on the same file. Shogitter has the rule, but the result is the same.
- **Pieces with no further move**: These never arise, because promotion is forced (section 4).

### Why the special lion rules are not adopted

Only 2 of the 7 sources include the special rules (sen-jishi, the protected lion, tsuke-gui and the like).

| Source | Special lion rules |
| --- | --- |
| Shogitter | Yes (as in Chu shogi. They apply to the Lion and to the Lion promoted from an Eastern barbarian) |
| taikyoku-shogi.com | Yes (its change log says they were added after looking at Shogitter and at Wikipedia's Chu shogi article) |
| Japanese Wikipedia | Not mentioned |
| English Wikipedia | Not mentioned |
| taikyoku-shogi.github.io | No |
| Games::Shogi::Taikyoku | Not mentioned |
| jh85/taikyokushogi | No |

Of the two, taikyoku-shogi.com followed Shogitter, so Shogitter is the only independent decision. Nothing in the descriptions that derive from *Sekai no Shogi* mentions the rules either. Taikyoku shogi has many pieces stronger than the Lion, so there is little point in restricting lion exchanges.

When move generation is cross-checked against Shogitter's reference engine, this difference shows up in positions that involve lions. Whether to add an option that turns the special rules on for cross-checking can be decided in step 3.

## 7. SFEN

The jh85/daishogi format (two-letter codes, four fields) is extended to the 36×36 board. Each of the 209 initial kinds has a unique code, and the 68 kinds shared with the three existing repos keep the same codes.

### 7.1 Format

```text
<board> <side to move> <lion-capture square> <move number>
```

- **Board**: The 36 ranks from a to jj, separated by `/`. Each rank is written from file 36 to file 1. A run of empty squares is a decimal number from 1 to 36, and each rank adds up to exactly 36 squares.
- **Rank names**: Ranks 1 to 26 are a to z, and ranks 27 to 36 are aa to jj. A square is written as file then rank, as in `19jj`. Digits and letters alternate, so squares are delimited unambiguously inside a move string as well. The taikyoku-shogi.github.io protocol uses the same rank names.
- **Pieces**: Always two letters. Upper case for Sente, lower case for Gote. A promoted piece is `+` followed by the code it had before promotion.
- **Side to move**: `b` is Sente and `w` is Gote.
- **Third field**: Always `-`, because the special lion rules are not used. Apart from repetition, the legal moves and the result depend only on the board and the side to move.
- **Move number**: For information only.

### 7.2 How the codes were chosen

The tables in section 3 are authoritative for the codes. Two letters are not enough for every name, and 80 codes cannot be guessed from the piece name.

| Group | Kinds | Content |
| --- | --- | --- |
| Shared with existing repos | 68 | 29 kinds from daishogi plus its 6 reserved codes (`WH` `WL` `HF` `SE` `CP` `FO`), 12 kinds from tenjikushogi, 21 kinds from makadaishogi |
| By rules 1 to 3 | 61 | The initials of a two-word name, the first two letters of a one-word name, or the first two letters of X in "X general" |
| By rule 4 | 28 | Collisions. The first letter is followed by a later consonant of the name: the consonants were tried in order and the first free one was used |
| Chosen by hand | 52 | Codes that were still confusing under rule 4. They follow the policy below |

The 52 hand-chosen codes follow this policy.

- **The six 猛 (Fierce) pieces** use I plus the initial of the noun: `ID` `IE` `IS` `IB` `IW` `IT`. 27 kinds have English names that start with F, and there are not enough F codes.
- **Five 走 (Running) pieces** whose R-plus-initial code was already taken use U plus a letter of the noun: `UH` `US` `UT` `UG` `UC`.
- **Four 飛 (Flying) pieces** whose F-plus-initial code was already taken use Y plus a letter of the noun: `YS` `YC` `YG` `YK`.
- **Left and right pairs** have matching codes: `LT`/`RT` (tiger), `LN`/`RN` (dragon), `HL`/`HR` (Howling dog), `LE`/`RI` (general).
- **Pieces that also appear in the other repos were given priority**: Great dragon `GD`, Southern barbarian `SB`, Front standard `FT` and others.
- **One code does not match the English name.** The Sword soldier is `KT`. The S codes had run out, so the code was taken from the Japanese reading of 刀 (katana).

For English names, the 68 shared kinds use the names in each repo, and the 141 new kinds and the promoted-only kinds use the names from taikyoku-shogi.github.io. 弩兵 as Longbow soldier and 弓兵 as Crossbow soldier look reversed against the meaning of the kanji, but they match English Wikipedia and were left as they are.

The same code can have a different move and promotion in each variant. In Taikyoku shogi `KI` moves 2 squares, `FI` does not burn, `BG` `RG` `VG` `GG` capture the pieces they jump over, and `FE` and `LD` move differently from Tenjiku shogi and Maka dai shogi. The Heavenly tetrarch (`+BD` and others) and the Heavenly tetrarch king (`+CH`) are different pieces. The code table can be shared, but the move and promotion tables must be specific to Taikyoku shogi.

### 7.3 Notation of promoted pieces

- A promoted piece has a separate notation for each origin. The Elephant king is written `+WE` or `+FA`, and the Flying stag `+BM`, `+BT` or `+BB`. The move is the same.
- `+CP` is the King promoted from a Crown prince, and `+DE` is the Crown prince promoted from a Drunk elephant. Both are royals.
- A `+` on any of the 14 kinds that cannot promote (section 4) is an error.
- An unpromoted piece on a square where promotion is forced (section 4), such as a `PA` on the farthest rank, is also an error.
- A position in which either side has no royal is an error.
- A run of empty squares written with a leading zero is an error.
- Other positions that cannot arise in play, such as two Pawns of one side on a file or more pieces than the initial setup holds, are accepted by the reader. A separate validator may reject them.

### 7.4 Initial position

```text
lawtrrwlfirmtebcuhfnedwdfufkrsrigocpkigolersfkfucdedfnuhbctelmfiwlrrtsla/rcfatdysfwrafmmsrpussngvutrbsdgusidenksiwrbdrbutgvsnusrpmsfmrafwystdwerc/gcsgugrwbgrgrtrnbownfpruokpewgfgcopmkmcofgwgpeokrufpwnbolnltrgbgrwugsggc/scvbknpickpuhooxctdbsrgllifcgsidwmvgggwmidgsfcliglsrdbctoxhopuckpiknvbsc/shcebiroswycmhvtsolscrcuucrlvogdgwdsdvgwgdvorluccucrlssovtmhycswrobicesh/wcwhhrsmpswbfliefdpnygsubnwafrphhmlugrcakrfrwabnsuygpnfdieflwbpssmhlwhwc/tcvwsxdnfhibabewwsykomccnbsbisiwtfcmpgtfiwisebwuccomykwsewabibfhdnsxvwtc/ecvrenhnowcgcsslbmbtocsfbborsqclrdfelhrdclsqorbbsfocbtbmslcscgowhnenblec/chssvswirvmofthswooseabsstlptibrirgtgmirbrtilpstbseaoswohsftmorvwivsssch/rhskvmfolbvpvhcndhdkkthfsespvlitcbrxldcbitvlspsehfktdkdhcnvhvplbfovmsklc/papapapapapapapapapapapapapapapapapapapapapapapapapapapapapapapapapapapa/5do4gb3do6do3gb4do5/36/36/36/36/36/36/36/36/36/36/36/36/5DO4GB3DO6DO3GB4DO5/PAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPAPA/LCSKVMFOLBVPVHCNDHDKKTHFSESPVLITCBLDRXCBITVLSPSEHFKTDKDHCNVHVPLBFOVMSKRH/CHSSVSWIRVMOFTHSWOOSEABSSTLPTIBRIRGMGTIRBRTILPSTBSEAOSWOHSFTMORVWIVSSSCH/ECBLENHNOWCGCSSLBMBTOCSFBBORSQCLRDLHFERDCLSQORBBSFOCBTBMSLCSCGOWHNENVREC/TCVWSXDNFHIBABEWWSYKOMCCWUEBISIWTFPGCMTFIWISSBNBCCOMYKWSEWABIBFHDNSXVWTC/WCWHHLSMPSWBFLIEFDPNYGSUBNWAFRKRCAGRLUHMPHFRWABNSUYGPNFDIEFLWBPSSMHRWHWC/SHCEBIROSWYCMHVTSOLSCRCUUCRLVOGDGWDVDSGWGDVORLUCCUCRLSSOVTMHYCSWROBICESH/SCVBKNPICKPUHOOXCTDBSRGLLIFCGSIDWMGGVGWMIDGSFCLIGLSRDBCTOXHOPUCKPIKNVBSC/GCSGUGRWBGRGLTLNBOWNFPRUOKPEWGFGCOKMPMCOFGWGPEOKRUFPWNBORNRTRGBGRWUGSGGC/RCWETDYSFWRAFMMSRPUSSNGVUTRBBDWRSINKDESIGUSDRBUTGVSNUSRPMSFMRAFWYSTDFARC/LATSRRWLFILMTEBCUHFNEDCDFUFKRSLEGOKICPGORIRSFKFUWDEDFNUHBCTERMFIWLRRWTLA b - 1
```

A script confirmed that Gote's ranks are Sente's ranks rotated by 180 degrees, that every rank has 36 squares, and that each side has 402 pieces.

### 7.5 Move notation (proposal)

| Form | Meaning | Example |
| --- | --- | --- |
| `<from><to>` | Ordinary moves and captures. Range capture, the hook move and the flying slide also use this form | `19z19y` |
| `<from><landing squares…>` | The lion move and the Free eagle's multi-step move. The squares landed on are listed in order. When the piece returns to its starting square, that square is written last | `12n11m12n` |
| Trailing `+` | The move promotes | `19l19k+` |

The examples only show the form. They are not moves from a particular position. A hook move does not record its corner. Only the piece on the landing square can be captured, and whether the move can promote is decided by its start and end squares, so different paths give the same result. Range capture is likewise determined by the start and end squares alone, because every piece jumped over is captured.

Different landing sequences of a lion or Free eagle move can give the same result: `10l11l`, `10l10k11l` and `10l11k11l` all put a Lion on `11l`. **Two moves are the same move when they lead to the same position**, the board (including any promotion) and the side to move. A move generator lists each move once, written with its canonical string: the fewest landings, and among those the string that comes first in ASCII order. A reader accepts every valid string for the move. Move counts (perft) count moves in this sense.

## 8. Differences between sources and the decisions taken

A mechanical comparison of Shogitter and github.io found agreement on the moves of 286 of the 301 kinds and on 191 of the 195 promotions. The rest, and the differences in the rules, were checked against the piece articles on Japanese Wikipedia and against L. Lynn Smith's translation (CPAN).

### 8.1 Points where only Shogitter differs

The other sources agree with one another, so they were followed. When move generation is cross-checked against the reference engine, differences will come from these 6 points and from the rule differences in 8.4.

| Item | Shogitter | Japanese Wikipedia | English Wikipedia and github.io | L. Lynn Smith's translation | Adopted |
| --- | --- | --- | --- | --- | --- |
| Promotion of the Iron, Stone, Tile and Earth generals | Running ox | White elephant (Stone general and Tile general articles) | White elephant | White elephant | White elephant |
| Fierce bear: 1 square forward | No | Yes | Yes | A different move (apparently swapped with the Angry boar) | Yes |
| Rain dragon (the initial piece): backward slide | No | Yes | Yes | Yes | Yes |
| Little turtle: sideways | 3 squares | 2 squares | 2 squares | 2 squares | 2 squares |
| Cloud eagle promoted from a Swooping owl: diagonally forward | 2 squares (the initial Cloud eagle has 3) | 3 squares | 3 squares | 3 squares | 3 squares |
| Left and right of Gote's Mountain eagles and Howling dogs | The same piece on the same file as Sente (mirrored) | Not mentioned | 180-degree rotation | — | 180-degree rotation |

### 8.2 Points where the Japanese and English lineages split

The Japanese lineage is the default. Each split comes from a different reading of the diagrams and notes in *Sekai no Shogi*, and could be settled by consulting the book.

| Item | Japanese Wikipedia | Shogitter | English Wikipedia and github.io | L. Lynn Smith's translation | Adopted |
| --- | --- | --- | --- | --- | --- |
| Great hawk (forward), Great eagle and Rain demon (diagonally forward) | Slides, jumping over any number of pieces | Same | Leaps to the 2nd square, then slides from there | Leaps to the 2nd square and then slides | Japanese lineage |
| Heavenly tetrarch king | Slides in all directions, jumping over any number of pieces. Jumped pieces are not captured | Same | Slides in all directions. In addition it can leap to the 2nd square and then slide | — | Japanese lineage |
| Ancient dragon (forward and backward) | Can jump over any number of squares | Jumps with no limit on the number of pieces | Jumps over at most 3 pieces | A triple-line arrow, with a note that its meaning is unknown | Japanese lineage |
| Treacherous fox and Mountain crane | Ordinary slides (for the Treacherous fox there is also another table with leaps) | Ordinary slides | Can leap to the 2nd or 3rd square (the Mountain crane also to the 4th) and then slide | Can leap and then slide | Japanese lineage |
| Free eagle | Successive steps along a line (3 moves' worth, 4 diagonally forward) | Same (with the differences in 5.6) | Leaps and then slides. Also igui | Lists both "leap and then slide" and "capture in succession" | Shogitter |
| Sword general | Diagonally forward 3, backward 1 | Same | Also 3 squares forward | Also 3 squares forward | Japanese lineage |
| Whether a range-capturing piece can capture a piece of equal or higher tier | Not mentioned | Yes, if nothing has been jumped over | No | Not mentioned | Shogitter |
| Promotion | A piece can promote on entering the enemy camp | Optional if the start or end square is in the zone. Forced when the piece could not move again | github.io: compulsory. Wikipedia: gives both that and "on the first capture". taikyoku-shogi.com: automatic promotion | A piece promotes on reaching the 11-rank enemy camp | Shogitter (decided) |

### 8.3 Other differences

| Item | Content | Adopted |
| --- | --- | --- |
| Left general and Right general | Shogitter, L. Lynn Smith's translation, and the Japanese Wikipedia table that carries the Left army description say "1 square in all directions". English Wikipedia and github.io say the Left general cannot move to the 3 squares on its left, and the reverse for the Right general. Japanese Wikipedia also has a table that says "all except left" | 1 square in all directions |
| Pieces jumped over in range capture | Japanese Wikipedia, Shogitter, English Wikipedia and github.io say all are captured, friend and enemy. L. Lynn Smith's translation has the piece only jump, as in Tenjiku shogi, and notes that "some sources say all are captured" | All are captured |
| Special lion rules | Adopted only by Shogitter and taikyoku-shogi.com (section 6) | Not adopted |
| Winning | Japanese Wikipedia says "the side that checkmates wins". The others say "capture all royals" | Capture all |
| Characters in piece names | 玉将 and 王将, 龍 and 竜, 酔象 and 醉象, 猫刄 and 猫刀 are spelling variants. Six promoted kinds contain characters that are not in Unicode. Shogitter uses substitute characters (仙鷦, 寺鳥, 遊母, 歩振, 右鵰, 尺鳥). github.io uses other characters (a variant of 仙鷦, 古時鳥, 遊䳇, 歩䳲, 石鵬, 芦鳥) | This document uses github.io's characters. The moves are the same |

The "Japanese Wikipedia" columns were read from the Taikyoku tables in the per-piece articles. Those articles also carry tables for other variants, and the Taikyoku table was identified by the name of the promoted piece. The diagrams could not be read, so only the text descriptions were used.

### 8.4 Summary of differences from Shogitter

The decided specification differs from Shogitter in 4 rules and 6 items of piece data. Promotion, the moves of the special pieces, the winning condition and the repetition count are the same as Shogitter.

| Kind | Item | Shogitter | This specification |
| --- | --- | --- | --- |
| Rule | Special lion rules | Yes | No |
| Rule | Definition of check | Any one royal can be captured, whatever the number of royals | All remaining royals can be captured in the next single move |
| Rule | Tier of the Crown prince promoted from a Drunk elephant | Not in the list of pieces that cannot be jumped over | Tier 4. It cannot be jumped over, like the initial Crown prince |
| Piece data | Promotion of the Iron, Stone, Tile and Earth generals | Running ox | White elephant |
| Piece data | Fierce bear: 1 square forward | No | Yes |
| Piece data | Rain dragon (the initial piece): backward slide | No | Yes |
| Piece data | Little turtle: sideways | 3 squares | 2 squares |
| Piece data | Cloud eagle promoted from a Swooping owl: diagonally forward | 2 squares | 3 squares |
| Piece data | Left and right of Gote's Mountain eagles and Howling dogs | Mirrored | 180-degree rotation |
| Rule | Forced promotion | Decided by rank only, so an unpromoted Right or Left chariot can get stuck in a corner | Decided by whether the piece would have a move; adds the two chariot corners |

- The difference in the definition of check matters only when judging repetition by continuous check.
- In this specification a position with no legal move at all is always a loss for the side to move. Shogitter makes it a loss only when that side is not in check.
- Only Shogitter prohibits two Pawns or two Go-betweens on a file, but neither can occur, so the result does not change.

## 9. Open points and undecided items

The eight points that the sources alone could not settle have all been decided as in the provisional proposal. The alternatives are kept as candidates for comparison.

### 9.1 Status of the points

The points are listed in order of their effect on play, largest first.

| # | Point | Status | Content |
| --- | --- | --- | --- |
| 1 | Promotion rule | Decided | Same as Shogitter. Optional in the 11-rank promotion zone, forced only when the piece could not move again |
| 2 | Reading of the flying-slide pieces (Great hawk, Great eagle, Heavenly tetrarch king, Ancient dragon, Rain demon, Treacherous fox, Mountain crane) | Decided | Japanese lineage. They slide, jumping over any number of pieces, and the Treacherous fox and the Mountain crane are ordinary sliders. The English readings are kept as candidates for comparison |
| 3 | Move of the Free eagle | Decided | Shogitter's multi-step move (5.6). The alternative also adds a "leap and then slide" move. According to L. Lynn Smith's translation, the original note lists both |
| 4 | Details of range capture | Decided | Jumped pieces are captured, friend and enemy. A piece of equal or higher tier can be captured if nothing has been jumped over, and cannot be landed on once at least one piece has been jumped over (Shogitter). The alternatives are that a landing capture is allowed for any tier (the same as `any`, the default in tenjikushogi), and that equal or higher tiers cannot be captured (English lineage) |
| 5 | Left general and Right general | Decided | 1 square in all directions. The alternative is that the piece cannot move to the 3 squares on the side of its name (English lineage) |
| 6 | Sword general | Decided | Diagonally forward 3, backward 1. The alternative adds 3 squares forward (English lineage) |
| 7 | Repetition and the definition of check | Decided | Check is the state in which all royals can be captured in the next single move. It also holds for a side with several royals, if a piece with the lion move or the Free eagle can capture them all. Fourfold repetition is a draw, and continuous check loses for the side giving check |
| 8 | Tengu and Capricorn | Decided | Diagonal hook move only. The Capricorn moves as in makadaishogi. The Tengu has no orthogonal move in Japanese Wikipedia's Taikyoku table either |

The alternatives for points 3 and 4, and the English readings not taken in point 2, can be compared through an option or by swapping the piece data.

### 9.2 Sources not read

- ***Sekai no Shogi***: Taikyoku shogi is said to be on pages 203 to 236. Seeing the book directly would very likely settle points 2, 3, 5 and 6.
- **Old infoseek site**: The Web Archive page could not be opened. Its content has not been checked.
- **Piece data of taikyoku-shogi.com**: Only the explanatory article was read. It says the moves are based on Japanese Wikipedia, so they are assumed to be the same as the Japanese lineage.
- **Piece articles on Japanese Wikipedia**: Only the 17 articles for the pieces in dispute were checked. For the other pieces, the evidence is that Shogitter and github.io agree.
- **Initial setup table**: The setup was not compared with the table on Japanese Wikipedia itself. What was confirmed is that Shogitter and github.io agree, and that the 10th rank matches the arrangement shown on another Japanese site.

### 9.3 Properties to check in Lean

- The initial setup has 36 squares in every rank and 402 pieces per side, and Gote's setup is Sente's rotated by 180 degrees.
- The 209 codes are unique, and each of the 195 `+XX` notations determines exactly one piece.
- Promotion stops after one step, and the move of every promoted piece is defined.
- The list of forced promotions is complete. That is, every piece has at least one move on an empty board from any square it can occupy unpromoted.
- The tiers form a total order, and range capture never produces a move that captures the mover's own royal.
- A side never has more than 3 royals, and a game that ends by capture ends with exactly one side at 0 royals.
- The move notation determines the result uniquely. A hook move gives the same result even when two paths exist, and lion moves and Free eagle moves are distinguished by their sequence of landing squares.
- Whether the Free eagle's landing sequences are closed, that is, whether every sequence stopped part-way is also in the table.
- Whether a position with no legal move can actually occur.
- A side that loses by having its royals captured was in check immediately before. The only pieces that can capture two or more royals in one move are the pieces with the lion move and the Free eagle.

### 9.4 Attached files

- `taikyoku_pieces.tsv` and `taikyoku_pieces.json`: For all 301 kinds, the code, piece name, count, move, promotion, how the code was chosen, Shogitter's piece IDs, and github.io's code and Betza notation.
- `taikyoku_startpos.sfen`: The initial position.

Both data files carry the move strings of this translation: `move_text_en` in the JSON, and the columns `move_en` and `promotes_to_en` in the TSV. The JSON also holds each move in structured form under `move`, and the rule tables under `special`: the Free eagle's landing sequences, the tiers (key `range_capture_ranks`), the forced promotions (the rule, and the squares derived from it for each piece), the royals and the kinds that cannot promote. The fields promoted\_notation and promotes\_to\_sfen give promotions in SFEN codes, and notes explains the two code systems and the structured move.

### 9.5 Decisions after the Lean check (2026-12-07)

A Lean 4 model of this specification found one contradiction and five gaps. All are now decided, and the text above has been revised accordingly.

| # | Finding | Decision | Where |
| --- | --- | --- | --- |
| C1 | The forced-promotion list missed the Right chariot and the Left chariot, which get stuck for good in one corner | Forced promotion is defined by the rule "no move from the destination on an empty board". The list is derived from it and now includes the two corners | 4, 7.3, JSON `special.forced_promotion` |
| G1 | Both sides give check with every move of a repetition | Draw. A move gives check if the opponent is in check after it, including a pass that keeps a check | 6 |
| G2 | A Lion's right to promote depends on its route | Kept, as Shogitter | 4 |
| G3 | Different landing sequences give the same result | Moves that lead to the same position are one move, written with a canonical string | 7.5 |
| G4 | Whether promoted pieces of different origin make positions different | They do: positions are compared by the SFEN board field and the side to move | 6 |
| G5 | Which SFEN strings are valid | No royal on a side and leading zeros are errors; other unreachable positions are accepted | 7.3 |

The wording points were also fixed: the Free eagle cannot promote (4), the exception for range capture (3, 5.1), a range capture of friendly pieces only is legal (5.1), passing (6), recording a move cut short by the end of the game (6), and the statement of the sixth property in 9.3. In the JSON, the structured move of the four lion kinds no longer repeats what `lion: true` includes, and `promoted_notation`, `promotes_to_sfen` and explanatory `notes` were added.

The Lean check established every property of 9.3 except the general proof of the seventh (the notation determines the result), which holds on every sampled position, and the termination of every game, which follows from fourfold repetition but was not formalized.
