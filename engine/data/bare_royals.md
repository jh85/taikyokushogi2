# The bare-royal endings

Every position with exactly one royal on each side and no other piece, solved by retrograde
analysis with the engine's move generator. Written by `taikyoku-engine tb stats`.

30,233,088 entries: 9 pairs of royal classes x 1296 x 1296 squares x 2 sides to move, of which 30,209,760 are
positions (the two royals on different squares). Largest distance in the table: 3 plies.

Royal classes: King-like is `KI` or `+CP` (2 squares in 8 directions, cannot promote); `CP` is the
Crown prince (1 square, can promote to `+CP` on a move that starts or ends in its promotion zone);
`+DE` is the promoted Drunk elephant (1 square, cannot promote).

Distance: plies until the capture, with the capture itself as 1. An odd distance is a win for the
side to move, an even one a loss for it.

## Results by pair of royals and side to move

| Sente | Gote | to move | positions | Sente wins | Gote wins | draws | distance 1 | distance 2 | distance 3 | wins in 3 or more |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| King-like | King-like | Sente | 1,678,320 | 19,460 | 0 | 1,658,860 | 19,460 | 0 | 0 | 0 |
| King-like | King-like | Gote | 1,678,320 | 0 | 19,460 | 1,658,860 | 19,460 | 0 | 0 | 0 |
| King-like | CP | Sente | 1,678,320 | 19,508 | 0 | 1,658,812 | 19,460 | 0 | 48 | 48 |
| King-like | CP | Gote | 1,678,320 | 8 | 9,940 | 1,668,372 | 9,940 | 8 | 0 | 0 |
| King-like | +DE | Sente | 1,678,320 | 19,508 | 0 | 1,658,812 | 19,460 | 0 | 48 | 48 |
| King-like | +DE | Gote | 1,678,320 | 8 | 9,940 | 1,668,372 | 9,940 | 8 | 0 | 0 |
| CP | King-like | Sente | 1,678,320 | 9,940 | 8 | 1,668,372 | 9,940 | 8 | 0 | 0 |
| CP | King-like | Gote | 1,678,320 | 0 | 19,508 | 1,658,812 | 19,460 | 0 | 48 | 48 |
| CP | CP | Sente | 1,678,320 | 9,962 | 0 | 1,668,358 | 9,940 | 0 | 22 | 22 |
| CP | CP | Gote | 1,678,320 | 0 | 9,962 | 1,668,358 | 9,940 | 0 | 22 | 22 |
| CP | +DE | Sente | 1,678,320 | 9,962 | 0 | 1,668,358 | 9,940 | 0 | 22 | 22 |
| CP | +DE | Gote | 1,678,320 | 0 | 9,940 | 1,668,380 | 9,940 | 0 | 0 | 0 |
| +DE | King-like | Sente | 1,678,320 | 9,940 | 8 | 1,668,372 | 9,940 | 8 | 0 | 0 |
| +DE | King-like | Gote | 1,678,320 | 0 | 19,508 | 1,658,812 | 19,460 | 0 | 48 | 48 |
| +DE | CP | Sente | 1,678,320 | 9,940 | 0 | 1,668,380 | 9,940 | 0 | 0 | 0 |
| +DE | CP | Gote | 1,678,320 | 0 | 9,962 | 1,668,358 | 9,940 | 0 | 22 | 22 |
| +DE | +DE | Sente | 1,678,320 | 9,940 | 0 | 1,668,380 | 9,940 | 0 | 0 | 0 |
| +DE | +DE | Gote | 1,678,320 | 0 | 9,940 | 1,668,380 | 9,940 | 0 | 0 | 0 |

All pairs together: 118,176 wins for Sente, 118,176 for Gote, 29,973,408 draws. Distance 1: 236,040. Distance 2: 32. Distance 3: 280.

Symmetry, as a check of the table: positions whose value differs from the value of the position
mirrored left to right: 0. Positions whose value differs from the value of the position turned by
180 degrees with the two sides exchanged: 0.

## The positions decided in more than one ply

| distance | positions | the royal that is lost: distance from the nearest edge | from the nearest corner |
| --- | --- | --- | --- |
| 2 | 32 | 0: 32 | 0: 32 |
| 3 | 280 | 0: 280 | 0: 280 |

Distance from the nearest corner: 0 means the royal stands on a corner square.

### Lost positions (the side to move must move into a capture)

| Sente | Gote | to move | Sente's royal | Gote's royal | value | SFEN |
| --- | --- | --- | --- | --- | --- | --- |
| King-like | CP | Gote | 34b | 36a | Sente wins in 2 | `cp35/2KI33/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | CP | Gote | 3b | 1a | Sente wins in 2 | `35cp/33KI2/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | CP | Gote | 35c | 36a | Sente wins in 2 | `cp35/36/1KI34/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | CP | Gote | 2c | 1a | Sente wins in 2 | `35cp/36/34KI1/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | CP | Gote | 35hh | 36jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/1KI34/36/cp35 w - 1` |
| King-like | CP | Gote | 2hh | 1jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/34KI1/36/35cp w - 1` |
| King-like | CP | Gote | 34ii | 36jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/2KI33/cp35 w - 1` |
| King-like | CP | Gote | 3ii | 1jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/33KI2/35cp w - 1` |
| King-like | +DE | Gote | 34b | 36a | Sente wins in 2 | `+de35/2KI33/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | +DE | Gote | 3b | 1a | Sente wins in 2 | `35+de/33KI2/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | +DE | Gote | 35c | 36a | Sente wins in 2 | `+de35/36/1KI34/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | +DE | Gote | 2c | 1a | Sente wins in 2 | `35+de/36/34KI1/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` |
| King-like | +DE | Gote | 35hh | 36jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/1KI34/36/+de35 w - 1` |
| King-like | +DE | Gote | 2hh | 1jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/34KI1/36/35+de w - 1` |
| King-like | +DE | Gote | 34ii | 36jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/2KI33/+de35 w - 1` |
| King-like | +DE | Gote | 3ii | 1jj | Sente wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/33KI2/35+de w - 1` |
| CP | King-like | Sente | 36a | 34b | Gote wins in 2 | `CP35/2ki33/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| CP | King-like | Sente | 36a | 35c | Gote wins in 2 | `CP35/36/1ki34/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| CP | King-like | Sente | 1a | 3b | Gote wins in 2 | `35CP/33ki2/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| CP | King-like | Sente | 1a | 2c | Gote wins in 2 | `35CP/36/34ki1/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| CP | King-like | Sente | 36jj | 35hh | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/1ki34/36/CP35 b - 1` |
| CP | King-like | Sente | 36jj | 34ii | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/2ki33/CP35 b - 1` |
| CP | King-like | Sente | 1jj | 2hh | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/34ki1/36/35CP b - 1` |
| CP | King-like | Sente | 1jj | 3ii | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/33ki2/35CP b - 1` |
| +DE | King-like | Sente | 36a | 34b | Gote wins in 2 | `+DE35/2ki33/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| +DE | King-like | Sente | 36a | 35c | Gote wins in 2 | `+DE35/36/1ki34/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| +DE | King-like | Sente | 1a | 3b | Gote wins in 2 | `35+DE/33ki2/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| +DE | King-like | Sente | 1a | 2c | Gote wins in 2 | `35+DE/36/34ki1/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` |
| +DE | King-like | Sente | 36jj | 35hh | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/1ki34/36/+DE35 b - 1` |
| +DE | King-like | Sente | 36jj | 34ii | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/2ki33/+DE35 b - 1` |
| +DE | King-like | Sente | 1jj | 2hh | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/34ki1/36/35+DE b - 1` |
| +DE | King-like | Sente | 1jj | 3ii | Gote wins in 2 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/33ki2/35+DE b - 1` |

### Won positions with a distance of 3 or more

| Sente | Gote | to move | positions | winning first moves that promote | that do not promote | example | line |
| --- | --- | --- | --- | --- | --- | --- | --- |
| King-like | CP | Sente | 48 | 0 | 64 | `cp2KI32/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` | 3 plies: 33a34b 36a36b 34b36b |
| King-like | +DE | Sente | 48 | 0 | 64 | `+de2KI32/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` | 3 plies: 33a34b 36a36b 34b36b |
| CP | King-like | Gote | 48 | 0 | 64 | `CP2ki32/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` | 3 plies: 33a34b 36a36b 34b36b |
| CP | CP | Sente | 22 | 24 | 0 | `cp1CP33/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` | 3 plies: 34a34b+ 36a36b 34b36b |
| CP | CP | Gote | 22 | 24 | 0 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/cp35/36/36/CP35 w - 1` | 3 plies: 36gg35hh+ 36jj36ii 35hh36ii |
| CP | +DE | Sente | 22 | 24 | 0 | `+de1CP33/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 b - 1` | 3 plies: 34a34b+ 36a36b 34b36b |
| +DE | King-like | Gote | 48 | 0 | 64 | `+DE2ki32/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36 w - 1` | 3 plies: 33a34b 36a36b 34b36b |
| +DE | CP | Gote | 22 | 24 | 0 | `36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/36/cp35/36/36/+DE35 w - 1` | 3 plies: 36gg35hh+ 36jj36ii 35hh36ii |

## Check in the drawn positions

A move gives check if the mover could capture the other royal with its next move. "Quiet" is a move
that does not give check. "Keeps the draw": the position after the move is a draw in the table.

| Sente | Gote | to move | drawn positions | side to move is in check | has a checking move that keeps the draw | has no quiet move that keeps the draw |
| --- | --- | --- | --- | --- | --- | --- |
| King-like | King-like | Sente | 1,658,860 | 0 | 0 | 0 |
| King-like | King-like | Gote | 1,658,860 | 0 | 0 | 0 |
| King-like | CP | Sente | 1,658,812 | 0 | 54,220 | 0 |
| King-like | CP | Gote | 1,668,372 | 9,520 | 0 | 0 |
| King-like | +DE | Sente | 1,658,812 | 0 | 54,220 | 0 |
| King-like | +DE | Gote | 1,668,372 | 9,520 | 0 | 0 |
| CP | King-like | Sente | 1,668,372 | 9,520 | 0 | 0 |
| CP | King-like | Gote | 1,658,812 | 0 | 54,220 | 0 |
| CP | CP | Sente | 1,668,358 | 0 | 11,312 | 0 |
| CP | CP | Gote | 1,668,358 | 0 | 11,312 | 0 |
| CP | +DE | Sente | 1,668,358 | 0 | 11,312 | 0 |
| CP | +DE | Gote | 1,668,380 | 0 | 0 | 0 |
| +DE | King-like | Sente | 1,668,372 | 9,520 | 0 | 0 |
| +DE | King-like | Gote | 1,658,812 | 0 | 54,220 | 0 |
| +DE | CP | Sente | 1,668,380 | 0 | 0 | 0 |
| +DE | CP | Gote | 1,668,358 | 0 | 11,312 | 0 |
| +DE | +DE | Sente | 1,668,380 | 0 | 0 | 0 |
| +DE | +DE | Gote | 1,668,380 | 0 | 0 | 0 |

Drawn positions in which the side to move has no quiet move that keeps the draw: 0.

## Decided positions played out

Every decided position of the table, played with the game rules of the engine (`Game`: capture of the
last royal, fourfold repetition, perpetual check). The winner plays every move that the table calls
best, the loser every legal move. A line fails if it does not end with the capture of the loser's
royal within the distance of the table.

| distance | positions | lines played | longest line (plies) | failures |
| --- | --- | --- | --- | --- |
| 1 | 236,040 | 254,652 | 1 | 0 |
| 2 | 32 | 120 | 2 | 0 |
| 3 | 280 | 1,248 | 3 | 0 |

## Drawn positions played out

9000 drawn positions drawn at random (seed 20261208), the same number for each pair of royals. From each, two
games of at most 400 plies, one with Sente and one with Gote as the attacker. The attacker plays a move
that does not lose, by one of three policies in turn: at random; a checking move if there is one,
otherwise at random; the move that brings its royal nearest to the other. The defender plays, at
random, a quiet move that keeps the draw. A game fails if the defender has no such move, if a
position is not a draw in the table, or if the game ends in any way other than a draw by repetition
or a loss of the attacker by its own perpetual check.

| games | plies | attacker's checks | defender to move in check | ended: 400 plies reached | ended: fourfold repetition, draw | ended: the attacker repeated with checks only and lost | failures |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 18,000 | 5,692,808 | 197,027 | 193,780 | 13,123 | 1,916 | 2,961 | 0 |
