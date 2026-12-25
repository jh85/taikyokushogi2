# Taikyoku Shogi AlphaZero: Training Method v0.3

2026-12-10. Companion to [`az_design_v0.3.md`](az_design_v0.3.md). This is
[`az_training_v0.2.md`](az_training_v0.2.md) with what was decided on 2026-12-10, after day 1 of
stage B stopped in its first iteration ([`az/REPORT_day1.md`](../az/REPORT_day1.md)). It is the
method of the restart. v0.2 is kept as it was; its list of changes from v0.1 is there.

**Changed on 2026-12-11**, after the restart stopped at T2a in its second iteration and the capture
of a free royal was played out to real results ([`az/REPORT_restart.md`](../az/REPORT_restart.md),
sections 4 to 7). The changes are in the second table below and in the text of the sections
they name; the series of the restart goes on under them from its third iteration.

**Changed on 2026-12-14**, before days 2 and 3 of that series (sections 11 to 15 of the same
report): the condition for the move to B2, a mix half-way to it, the daily checkpoint, a rule
for the size of the network, and runs that do not depend on a session. Third table below.

**Changed on 2026-12-16**, after days 2 and 3 (`az/checkpoints`, and section 16 of the report):
the weight of the policy target and its rule, the rule for the size at every checkpoint, and
periods of two days. Fourth table below. Games that do not end are measured in section 17 of the
report; nothing of the method is changed on them yet.

## Changes from v0.2

| | v0.2 | v0.3 | Where |
| --- | --- | --- | --- |
| 1 | Gumbel noise of scale 1 at the root of self-play | Scale 1/4. The value weight of the search stays 1. Matches have no noise, as before | 3.4 |
| 2 | The policy target is built with the value weight of the search | With a value weight of its own, 1/4, measured again at every strength checkpoint by a rule | 4.2, 6.2 |
| 3 | T2: a free royal is taken in fewer than 95 % of all such positions | Counted where the search decides, not where the root decides by rule. Two tripwires: T2a on the move played, T2b on the policy target | 6.1, 6.3 |
| 4 | | The prior on the capture at 230 fixed starts with a free royal, reported at every iteration without a limit | 6.1 |
| 5 | Exit test: four matches | And a sample of self-play under the settings of the loop. Free royals where the search decides are a stop condition, in the matches and in the sample; the audits are taken on the sample too | 2.1 |
| 6 | Strength checkpoint: the search and the policy alone against the baseline | Also 200 games against the network of stage A, and the weight of the policy target | 6.2 |
| 7 | The value targets are compared on iterations 1 to 4 | On iterations 1 to 4 of the restart, with more than one file held out | 4.1 |
| 8 | Reserve: the prior boost when T2 fires | It does not fit what T2 found. Material in leaf values needs a corrected sum first | 8 |
| 9 | The material and hanging inputs of the network count a side's last royal at ten times an ordinary royal | Unchanged. Tested with every royal at its ordinary value: no better at the free royal, slightly worse on two held-out measures ([`az/REPORT_restart.md`](../az/REPORT_restart.md), section 1) | 2 |

## Changes of 2026-12-11

| | Until then | Now | Where |
| --- | --- | --- | --- |
| 1 | T2a and T2b stop the run when the search passes over free royals, or the policy target leaves them | They are reported numbers and stop nothing. A royal left when all could be kept is reported next to them. The captures the root plays by rule stay | 6.1, 6.3 |
| 2 | Exit test: free royals where the search decides are a stop condition | Reported | 2.1 |
| 3 | The weight of the policy target: the least cross-entropy lost among the weights that keep the target within 10 points of the prior at the starts with a free royal | The least cross-entropy lost, and a change only on a difference above two standard errors (2026-12-12). The number at the starts is reported | 4.2 |
| 4 | | An early reading of strength after iteration 4: 100 games against the network of stage A; stop below 35 % | 6.2, 6.3 |
| 5 | | At the strength checkpoint: the capture of a free royal and the best other move played out by the search of self-play, and positions of the baseline's games 8 to 256 plies before their end played out by it | 6.2 |
| 6 | | Every iteration reports its rows, its endgame episodes and the archive's endgame starts by the number of pieces on the board | 6.1 |
| 7 | Reserve: material in leaf values needs a corrected sum | The corrected sum exists (`--material-flat`) and was measured. It stays off: it forces a capture that results do not show to be better | 8 |

Why: at the 138 open fixed starts with a free royal, the capture is the worse of two moves in the
baseline's games (by 0.145 of a game), the network's values say so correctly, and in the agent's
own games the two moves are not told apart. So a search that passes over the capture is not shown
to be at fault, and nothing is repaired there. What the play-outs show as weak is the end of thin
games: a royal's lead on a board with few pieces is mostly not converted, and the episodes are
cut. Rows 4 to 6 measure that. No repair of it is part of the method yet.

## Changes of 2026-12-14

| | Until then | Now | Where |
| --- | --- | --- | --- |
| 1 | The move from B1 to B2 needs endgame episodes that end as often as the baseline's from the same starts | It needs the search to win won positions against the baseline as the defender as often as the baseline does: condition (2′) | 3.3 |
| 2 | Mix B1 until the move to B2 | From iteration 13 the mix B1.5, half-way: O 10 %, M 35 %, E 45 %, full games 10 %. Back to B1 if the value far from the end falls under the floor of day 1 three iterations in a row. The step to B2 is decided after a day of it | 3.3, 6.1 |
| 3 | The daily checkpoint: 200 games against the baseline, 200 against the network of stage A, the policy alone, the weight, two sets of play-outs | 200 games against the network of the previous checkpoint, 50 against the baseline alongside, where the games are won, the weight, two pairings of the finishing test. Against the network of stage A at the end of day 3 | 6.2 |
| 4 | Sizes M and L and attention are tested at the first checkpoint, by held-out loss | Tested by matches (2026-12-13): M beats S at equal steps and costs 2.1 times the time. The series stays at S for day 2; a rule decides the change to M after it | 6.5 |
| 5 | A day's run is started from a session and watched by it | Days run detached, as one run with a state, a lock and a log for every step (`days.py`). It goes on into the next day by rules and stops by rules | 6.4 |

Why: between two searches the first royal falls near ply 650 and three quarters of a game are
played after it; half the gain of self-play is in who takes that royal and half in what follows;
the agent's games are long because its search defends better than the baseline, not because it
cannot finish (it finishes won positions as often as the baseline against the same defender, and
sooner). So the old condition, which compared how often episodes end, moved away as the agent
improved, and an endgame-first mix is no longer needed as a repair. B2 was drawn up on the
baseline's games, where the royal falls in the middle of the game; it would give the phase that is
most of a real game half its share and halve the rows that are anchored in a real result, so the
step is taken half-way first.

**Changed on 2026-12-17** (sections 18 to 20 of the report): a bonus for the nearer win in the
choice of the move, tested in steps and switched on in self-play from an iteration that the
schedule of the series names, only if its tests passed. They did (sections 19.2, 20.6 and 21.1
of the report), and in the series `iter2` **the bonus acts from iteration 37**. Fifth table
below.

**Changed on 2026-12-18** (section 22.5 of the report), by the user's word: T9 counts among the
leads that have a winner, with new limits (row 7 of the fifth table, 6.1 and 6.3), and a
checkpoint reports how many of its match's games without a winner are led at the end (6.2,
point 6).

**Changed on 2026-12-20** (section 23.3 of the report), by the user's word: the rule that sends
the mix back to B1 has a floor named for the series as it is now, 0.94, from iteration 55 of
`iter2`, and the mix is B1.5 again from that iteration (3.3, "Back to B1"). The policy target
stays without the bonus; the test proposed for it (section 20.4) is withdrawn.

**Changed on 2026-12-24** (section 26 of the report), by the user's word: the rule that sends
the mix back to B1 is set aside, with its floor, after it had acted at the checkpoint after
iteration 84. With the bonus the games have become so short that a position 257 to 1,024
plies before the end is one of the opening or the middle game, and the class says little
about the value; B1 answers a lack of real results that the series no longer has (82 % of
the endgame episodes end). The mix is B1.5 from iteration 90. The schedule names an empty
floor from that iteration (`"floor": {"90": {}}`): the two AUCs stay in every report and
neither is judged. The guards on the value that do not move with the length of the game
stay: T3, T8 and the match.

## Changes of 2026-12-16

| | Until then | Now | Where |
| --- | --- | --- | --- |
| 1 | The weight of the policy target changes if one checkpoint shows another weight better by more than two standard errors | The measurements of the checkpoints since the weight last changed are taken together. By that the weight is 1/2 from iteration 37 | 4.2 |
| 2 | The rule for size M is applied once, after day 2 | At every checkpoint at size S. After iteration 36 (57.5 %) a network of size M is trained and has to win its match | 6.5 |
| 3 | The network of size M is trained on the window of the moment for as many steps as the series has had | On what the series' network was trained on, in its order: the same rows, the same steps on each | 6.5 |
| 4 | A checkpoint a day | A checkpoint every second day: after 24 iterations at size S, after 16 at size M. The run goes on from period to period by the same rules | 6.2, 6.4 |
| 5 | | On a network of a new size the weight of the policy target is measured before its first iteration | 4.2, 6.5 |
| 6 | T6 compares the policy alone with the best pooled score of all iterations before | After a change of size, with the best of the new network's own iterations | 6.3 |
| 7 | T4 is a tripwire: the run stops if fewer than half the baseline's share of endgame episodes end | T4 is reported and stops nothing. The guard against a network that cannot finish is condition (2′) at every checkpoint, on the same 400 positions each time: if it fails there, the run stops | 6.2, 6.3 |
| 8 | | Every checkpoint reports the games at the move limit, the plies from a lead that holds to the win, and, where a royal can be taken, the prior on the capture and whether the search looks at it | 6.2 |

Why 7 and 8 (`az/REPORT_restart.md`, section 17): the games that reach the move limit are decided
and not finished. One side leads by the value of both searches from about ply 1,200 and never
loses the lead (0 of 448 such games lost), and the way from the lead to the win grew from 1,500
to 2,470 plies over three checkpoints. Fewer endgame episodes end within their horizon for that
reason, with a value that is right and a network that gains; a stop by T4 would say nothing new.
What stays unchanged by decision of the same day: the horizon of endgame episodes (1,024), the
mix (B1.5, with its rule for going back to B1), and the move limit of the rules (10,000). The
number of games at the move limit is the measure of whether the side ahead learns to finish.

## Changes of 2026-12-17

Decided on the answers to sections 17 and 19 of `az/REPORT_restart.md`. Rows 3 to 8 hold from
the iteration at which the schedule of the series (`SERIES/schedule.json`, "near") switches the
bonus on, and not before: in the series `iter2` from iteration 37.

| | Until then | Now | Where |
| --- | --- | --- | --- |
| 1 | T4 a tripwire | (2026-12-16, evening) T4 reported; the guard F on the fixed set; the games at the limit reported | 6.2, 6.3 |
| 2 | | Every iteration reports the leads of self-play: episodes with a searched position valued at 0.9 or more for a side, and how many the side ahead wins, loses, and are cut | 6.1 |
| 3 | The search chooses by the value alone | Where the root is valued at 0.9 or more for its mover, a move whose position is nearer to the end by the network's head gets a bonus on its value in the choice of the move: 0.1 for a factor of two in the plies, at most 0.03, never against the capture of a royal. The recorded values and the policy target are without it | 3.4 |
| 4 | | Every network has a head over the plies to the end before it plays: one linear layer on its frozen body, fitted after the iteration; its numbers are reported | 3.4, 6.1 |
| 5 | | The records keep the nearness and the bonus of the root moves a search looked at | 3.4 |
| 6 | Matches without aids | The bonus is part of how the agent plays: the matches of a checkpoint are played with it on both sides, each network with its own head. The match that decides the size after iteration 36 was played without | 6.2 |
| 7 | | T9: the run stops if, with the bonus, more than 3.0 % of the leads of self-play that have a winner are lost in one iteration (with at least 300 such leads), or more than 2.0 % over four iterations together. Until 2026-12-18 (iterations 37 to 42) it counted among all leads: 1.5 % and 1.0 % | 6.1, 6.3 |
| 8 | | L: the run stops if in match 1 of a checkpoint played with the bonus more than 3 % of the first leads are lost | 6.2, 6.3 |

**A correction to the table of 2026-12-16.** "0 of 448 such games lost" counts leads *that hold*
(never again under 0.5): a lead that is lost again is by that definition not among them. Counted
from the first lead, whether it holds or not, the side ahead loses 1 of 150, 1 of 164 and 2 of
151 games of the three matches: 4 of 465. The guards of rows 7 and 8 count that way.

## Summary

1. **Start from a pre-trained network, not from random weights.** The network first learns from
   games of the baseline player.
2. **Self-play in segments.** An episode starts from the initial position or from an archived
   position and is cut after a few hundred plies. A cut is a truncation with a bootstrapped value,
   never a draw.
3. **Endgame first.** At the start most episodes begin after the first royal has fallen, where
   real results are near. The mix then moves towards earlier positions, on a measurement.
4. **The value target is a λ-return over later search values**, anchored on the real result when
   the game ends inside the episode.
5. **The baseline player is the yardstick and stays out of training.** Tripwires are checked at
   every iteration, and a failed one stops the run. Three of the measures compare the value head
   with real results.

## 1. What the evidence says

| Evidence | Source | Consequence here |
| --- | --- | --- |
| With the game result as the only value target, the value head memorised games and did not beat a constant guess on unseen games | dai shogi runs 1 to 5 | The value target differs from position to position (4.1) |
| Blending the search value into the value target was the one change clearly above the noise. The short-term value head generalised (correlation 0.84) where the result head did not (0.45) | dai shogi offline tests | The main value target is built from search values |
| Once kings were safe, games ran to the cap and taught "draw" | dai shogi runs 2 to 5 | No cap counts as a draw. Episodes are cut and bootstrapped |
| A 500-ply cap from the initial position gave almost no decisive games | dai shogi run 5 | Short episodes must start late in the game, not only at the start |
| The agent took winning captures no more often than random play, for more than 150 iterations | dai shogi capture audit | Pre-training on baseline games (2), and audits as tripwires (6) |
| Baseline against baseline, 5,000 games: 2,450 plies on average. The first royal falls at ply 1,226 (median), its taker wins 80 % of the decided games, and the end comes 532 plies later (median). 2.3 % of the games reach the limit of 10,000 plies | Review, part 3 | Phases are defined by the royals |
| From an endgame position drawn uniformly over positions, 52 % of the games end within 1,024 plies; drawn over games first, 85 %. The 2.3 % of games at the limit hold 17.5 % of the endgame positions | Review, 3.4 | The archive draws a game first (3.2) |
| Royal-capture targets work (AUC 0.90). Material-change targets show no signal | Phase 0, section 3 | Royal targets are core. Material change is off |
| The baseline player beats both random players 200 to 0 | Phase 0, section 6 | The baseline is the yardstick, not the random players |
| The CPU plays 23,200 baseline games an hour | Review, 3.1 | 200,000 games for stage A |
| Worker and server together, R at size S: 4,258 evaluations and 173 plies a second, 15 million plies a day; 1,629 trained positions a second | `az/data/speed.md`, section 6; Phase 0 | The budget of section 7 |

## 2. Stage A: pre-training on baseline games

The goal is a first network that already takes free royals and free material and does not leave
its own hanging, so that the search has a prior and a value that mean something from the first
self-play game.

- **Data.** 200,000 games of the baseline player against itself, from the initial position, by the
  rules alone with the limit of 10,000 plies. They are kept as game records. The first 10,000 games
  (the first of the twenty parts they are played in) are held out and never trained on, so that the
  learning curve can be measured while the later parts are still being played.
- **Rows.** 32 positions of every game, drawn evenly over the game: one from each 32nd of it.
- **Policy target.** (1 − ε) spread evenly over the baseline's best moves in the position, and ε
  spread evenly over all legal moves, with ε = 0.1. Without the second part every other move
  would get a prior near zero, and the root sample of the search is drawn from the prior. Where
  the baseline's mate checker chose the move, the target is that move, smoothed in the same way.
- **Value target.** The result of the game, on 16 of the 32 rows of a game. A game that reached
  the limit counts as a draw. A few rows per game and many games are the defence against
  memorising.
- **Auxiliary targets.** A royal of each side captured within 16 and within 64 plies, on all rows.
  The short-term value head cannot be pre-trained: there are no search values in baseline games.
- **The learning curve.** Three runs of 20 minutes on 25,000, 50,000 and 100,000 games, scored on
  the held-out games. If the value head still gains from more games, all are used.
- **Length.** Not fixed. The held-out loss is measured every 20 minutes. When it has not improved
  twice in a row, the learning rate is divided by 3; after the third such division, or after four
  hours, the run stops, and the checkpoint with the lowest held-out loss is the result.
- **Positions come from whole games, not from selected ones.** In the dai shogi puzzle experiments,
  value training on special positions made the network call every look-alike position won.

### 2.1 Exit test, before any self-play

Four matches of 200 games, from 100 openings with both colours (6.2), on the pre-trained network.

| Match | What it shows | Stop if |
| --- | --- | --- |
| Search (64 simulations) against the policy alone | Whether the search improves on its own prior. The whole method rests on this | The search scores below 55 % |
| Policy alone against the baseline | How good the copy is | Reported, no threshold |
| Search against the baseline | The yardstick | Below 25 % |
| Search against each of the two random players | M1, and a check of the pipeline | Below 90 % against either |

A game without a winner counts as half. If the score of the first match is within two standard
errors of 50 %, another 200 games are played, and the 400 games decide by the same threshold.
The royal audit and the capture audit of 6.1 are computed on the games of the first match.

**A sample of self-play** (new in v0.3): 600,000 plies under the settings of 3.4, from the first
archive, with the mix and the horizons of 3.3. On it the royal audit and the capture audit of 6.1,
and the free royals that the search decides (6.1).

The free royals that the search decides are reported, for the sample and for the matches of the
search, and stop nothing. (Until 2026-12-11 fewer than 80 % taken, of at least 50 positions, was a
stop condition. The exit test of the first run had no such count at all: its matches were all
won, and it passed a network whose self-play spared every second free royal. Section 6.1 says why
that is no longer read as a fault.)

## 3. Stage B: self-play in segments

### 3.1 Episodes

An episode starts from a start position. It ends when the game ends by the rules, or after H
plies. At a cut the last position gets a full search, and the record says "truncated".

**Bare royals.** A self-play episode also stops when each side has exactly one royal and no other
piece. The exact value of the bare-royal table (`engine/src/tablebase.h`) is its result. These
positions are draws but for 312 of 30 million, and without this they run to the horizon. This is a
training option and not a rule: it is off by default, the record says that the option was on and
that it ended the episode, and matches are played without it.

### 3.2 Start positions and the archive

| Phase | Definition | Start positions |
| --- | --- | --- |
| O | The initial position | The initial position itself |
| M | No royal has been captured in the game | Archive |
| E | At least one royal has been captured | Archive |

**What goes in.** Every eighth position of every episode, counted from a random first one. (v0.1
had every 32nd. In baseline games 13 % of the endings last fewer than 32 plies; at one position in
32 many of them would leave nothing in the archive.) The first archive is made from the
baseline games of stage A: from 20,000 of them, eight M positions and eight E positions each.

Not put in: a position where the search found a forced win or loss at the root, a position that
the bare-royal table covers, and, for M, a position with a search value beyond ±0.9, so that most
episodes start contested. Positions from baseline games have no search value and are not filtered
by it.

**What an entry keeps.** The position with its ply number, its plies since the last capture or
promotion, and the move before it. These are inputs of the network, and an entry that reset them
would show the network only small values in training. The repetition history is not kept: an
episode counts occurrences from its start. Also kept, for sampling and for the reports:

- the source: the game or chain it belongs to;
- its phase, and for E the plies since the first royal fell;
- the number of pieces on the board;
- its depth: how many episodes lie between it and its source game, and for E, how many lie
  between it and the episode in which the first royal fell;
- the network that played it, its search value and the network's own value.

**Chains.** A cut position can be a start again, so that the whole game is covered without any
long episode. A chain is everything that descends from one game: a baseline game, a full game, or
an O episode. Its depth is limited: no M entry deeper than 8 and no E entry deeper than 4 episodes
after the first royal fell. Without the limit the archive would feed on its own longest episodes.

**A sliding window.** Entries older than 16 iterations leave the archive, the entries from
baseline games included.

**Sampling.** A source game or chain is drawn first, then one of its positions. In other words an
entry is drawn with a weight of one over the number of entries of its chain in the phase. For E
this is applied within classes:

| Class | Plies since the first royal fell | Share of E starts |
| --- | --- | --- |
| E1 | 0 to 31 | 22.6 % |
| E2 | 32 to 127 | 18.7 % |
| E3 | 128 to 511 | 29.0 % |
| E4 | 512 to 2,047 | 25.3 % |
| E5 | 2,048 and more | 4.4 % |

The shares are those of full baseline games when a game is drawn first and then one of its
endgame positions, measured on the 200,000 games of stage A (on the 5,000 games of the proposal
they were 23.0, 18.7, 28.6, 25.3 and 4.5 %; drawn uniformly over positions they would be 2.8,
7.5, 23.3, 43.8 and 22.6 %). While the archive consists of baseline
games the classes change nothing, because drawing a game first gives these shares by itself. Their
purpose comes later: when the archive is fed by its own episodes, the class shares hold the
endgame starts where full games put them. At every iteration the report shows the same
distribution in the agent's own full games. The shares are a setting, to be changed at a strength
checkpoint if the agent's full games differ clearly from the baseline's.

M starts are drawn the same way, without classes; the distribution of their ply numbers is
reported.

**Births.** An endgame start is born when the first royal falls inside an O or M episode or a full
game. The number of births is reported at every iteration: endgame starts must keep coming from
earlier play.

### 3.3 Phase mix and horizons

Shares are of plies, not of episodes.

| | O | M | E | Full games |
| --- | --- | --- | --- | --- |
| Stage B1 | 5 % | 25 % | 60 % | 10 % |
| Stage B1.5 (from iteration 13 of series `iter2`) | 10 % | 35 % | 45 % | 10 % |
| Stage B2 | 20 % | 40 % | 30 % | 10 % |
| Horizon H in plies | 512 | 512 | 1,024 | 6,000 |

- **Full games** start from the initial position. They show what whole games of the current agent
  look like, they are the only episodes in which an opening is followed by its own ending, and
  they are the reference for the measures of 6.1 and for the classes of 3.2. A full game cut at
  6,000 plies is truncated like any other episode. Under baseline play that would be 3.6 % of
  them.
- **The move from B1 to B2** is made when two things hold at a strength checkpoint. (1) The value
  head predicts the real result of unseen episodes clearly better than material does (6.1).
  (2′) From positions of the latest iteration that the search values at 0.90 or more for a side
  (win less loss; the first such position of an episode, 400 episodes drawn at random), the
  search of self-play as the side ahead, against the baseline as the defender, wins within 1,024
  plies at least as often as the baseline does from the same positions: not lower by more than
  two standard errors of the difference, position by position (`endings.py leads`, `finish`).
  It is not tied to a number of plies.
- Until 2026-12-13 the second condition was that endgame episodes end with an exact result at
  least as often as the baseline's from the same starts. It cannot be what is wanted: the agent's
  episodes end less often because its defender is better (`az/REPORT_restart.md`, section 14),
  so the condition moves away as the agent improves. (2′) asks what it meant to ask, whether the
  agent brings a won endgame home, against a defender that does not get stronger with the agent.
  T4 stayed as a tripwire until 2026-12-16 and is a reported number since (6.3).
- **Condition (2′) is also the guard against a network that cannot finish** (since 2026-12-16).
  Every checkpoint measures it twice: on 400 positions of the latest iteration, as above, and on
  a fixed set, the 400 positions of iteration 12 with the baseline's own play-outs from them, so
  that only the side ahead changes from checkpoint to checkpoint. If it does not hold on the
  fixed set, the run stops (6.2, 6.4).
- **Both conditions held at the checkpoint after iteration 12** (2026-12-13: 77.8 % against
  77.5 % within 1,024 plies, +0.2 ± 2.4 points). The step is taken half-way first: **B1.5 from
  iteration 13**. Whether B2 follows is decided after a day of it, from where the games are won
  (`where.py`) and from the value against real results.
- **Back to B1.** Every iteration reports the AUC of the value against the real result on unseen
  rows more than 256 plies before the end of their episode, in two classes (257 to 1,024 plies,
  and more), each against its lowest value of day 1 (iterations 1 to 12: 0.979 and 0.766). If
  one of the two is under its floor in three iterations in a row, the mix goes back to B1 at the
  next checkpoint. It is a reported number and a rule for the checkpoint, not a tripwire. The
  reason for it: real results come from E episodes and full games only, and the mix B1.5 has a
  quarter fewer E plies than B1.
- **Set aside on 2026-12-24** (see the changes of that day above): from iteration 90 of
  `iter2` the rule judges nothing and changes the mix no more.
- **The floor named on 2026-12-20.** At the checkpoint after iteration 52 the rule sent the
  mix back to B1 (iterations 53 and 54 were played with it): the class of 257 to 1,024 plies
  had been under 0.979 in 15 of 16 iterations. But the floor of day 1 was measured at size S
  without the bonus for the nearer win. With the bonus the wins come sooner and the positions
  of the class are no longer the same: the AUC of the material in it fell from 0.940 to 0.833,
  that of the value from 0.984 to 0.969, and the real results rose (section 23.3 of the
  report). The rule keeps its form with a floor for the series as it is now, in the schedule
  of the series (`"floor": {"55": {"1024": 0.94}}`): **the value's AUC 257 to 1,024 plies
  before the end under 0.94 in three iterations in a row sends the mix back to B1 at the next
  checkpoint.** The count begins anew with the floor; iterations judged by an earlier floor
  are left out. The class of more than 1,024 plies is reported and has no floor now. The mix
  is B1.5 again from iteration 55. **A change of size or of the search names a new floor
  before it acts.**
- The mix of a series is in its schedule (`SERIES/schedule.json`), which says from which
  iteration on a mix holds; the report of an iteration names its mix.

### 3.4 Search

As in the design: m = 16 and n = 64 on a quarter of the moves, which are recorded with their
logits and visited moves, and m = 4 and n = 8 on the others. Both kinds store their values. The
root test of the sampled moves is on. The search aids of design 6.4 are off. They are built, so
that switching one on costs no time.

**The bonus for the nearer win** (2026-12-17; `az/REPORT_restart.md`, sections 17 to 21; on only
from the iteration the schedule of the series names: in `iter2` from iteration 37). The games that reach the move limit are
decided and not finished: among the moves of a won position the values differ by less than the
noise of the choice, and nothing prefers the move that ends the game. So:

- *The head.* Every network gets a head over the plies to the end of the game: one linear layer
  on the 256 numbers of its body, 26 classes spaced by the logarithm, an episode that was cut
  counted as "this class or a later one". It is fitted on the frozen network after the
  iteration, on 200,000 rows drawn evenly over all episodes of the last 16 iterations, a fifth
  of the episodes held out for its numbers (`left.py series`; two minutes). The network and its
  other heads are bit for bit what they would be without it; the server loads the network with
  the head from `net_near.pt` next to `net.pt`, and the iteration trains from `net.pt`.
- *The bonus.* Where the root is valued at 0.9 or more for its mover, at the root and at the
  nodes where the root's mover moves: 0.1 times (the nearness of the position after the move
  less the median of it over the visited moves of the node), capped at ±0.03, added to the
  value in the choice of the move only. The nearness is minus the mean of log2 of the plies by
  the head, so 0.1 is the bonus for a factor of two. A move that captures a royal never gets a
  negative bonus; a position won by the rules has the nearness 0, nearer than any other.
- *What it does not touch.* The values the search records, the value targets and the policy
  target are without the bonus. Whether the bonus enters the policy target is decided on a test
  with records of these iterations (report, 20.4). The records keep the nearness and the bonus
  of every root move a full search looked at, so the target can be built either way later.
- *Measured before it was switched on* (report, 19 to 21): from 800 positions that the search
  calls won, against the baseline as the defender, the search wins within 1,024 plies in 91.1 %
  with the bonus and in 72.0 % without, loses none in both, and wins in half the plies. Against
  the network itself as the defender: 79.4 % and 52.9 %, ten positions lost in both. Of the 85
  games at the move limit of three matches, played on, 23 are decided within 2,000 plies more
  with the bonus and 11 without.

**The Gumbel noise at the root has the scale 1/4** (v0.3; day 1 of the first run had 1). The
value weight of the search (c_scale) stays 1. What was measured on the network of stage A
(`az/REPORT_day1.md`, sections 5, 6 and 9):

- With scale 1 the search played a move from outside the prior's first 16 in a quarter of the
  positions where the prior had an opinion, took 70 % of the winning captures and passed over a
  move with a prior above 0.9 in 22 % of the searches. With 1/4: 93 %, and 5 %.
- Where the prior is flat, which is two positions in three, a quarter of the noise explores as
  much as all of it.
- A lower value weight makes the audits better and the player weaker: against the search at
  weight 1, the search at 1/2 scores 26 % and at 1/4 16 %.

### 3.5 What stays out of training

The baseline player takes no part in self-play. If the agent trained against it, the milestones
would measure how well the agent exploits one fixed opponent.

## 4. Targets

### 4.1 Value: a λ-return over search values

For the position at ply t of an episode that ends at ply T:

```latex
\mathrm{target}(t) = (1-\lambda)\sum_{k=t+1}^{T-1} \lambda^{\,k-t-1}\, v_k \;+\; \lambda^{\,T-t-1}\, e
```

- **v_k** is the root value at ply k, as three probabilities (win, draw, loss), turned to the view
  of the mover at ply t. The sum runs over all plies, the fast searches included.
- **Which root value.** A record stores two at every ply: the value of the move played after the
  search, and the value of the position, v_mix, which is the network's value mixed with the values
  of the moves the search visited. The run starts with v_mix: it is an average over all
  simulations and has the lower variance. The other one is the best of several noisy estimates.
  With a horizon of 128 plies a single v_k has a weight under 1 %, so the choice should matter
  little for the main target and more for the short-term one. The two are compared on the first
  records.
- **Proven results.** A root with a forced win in 1 or in 3, or one where every move loses, has an
  exact value, and it enters the sum as such.
- **e** is the real result if the game ended in the episode, by the rules or by the bare-royal
  table. In a cut episode e is the average of the root values of the last 16 plies and of the
  search of the last position, turned to one view. One search of 64 simulations would be too
  noisy for the weight it carries.
- **λ = 1 − 1/128**, a horizon of about 128 plies. Horizons of 32, 128 and 512 are compared on the
  first records, by the measures of 6.1: the records hold the values and the target is rebuilt.

What this does:

- Close to a real ending the target is almost the result. Hundreds of plies before it, the target
  is almost all bootstrap. Results reach early positions over many iterations through the value
  function, not through one shared label. From the end of a game to its opening is about 20
  horizons: the endgame values will become right first and the opening values last.
- It is the form of dai shogi's short-term value target, which generalised to unseen games.
- In an episode cut at 512 plies a quarter of the value target is the one value e, in one cut at
  1,024 an eighth. A weight of 1 − λ^j for the row j plies before a cut is a parameter, off.

The value loss is applied to a quarter of the rows, drawn anew in every batch, as dai shogi's
`--value-fraction` does. The share is tuned on the gap between the value loss on trained and on
unseen episodes; the review expects that it can be raised.

### 4.2 Policy

The improved policy, rebuilt in the trainer from the stored prior of every legal move and the
visits and values of the considered moves. Recorded plies only. A proven win at the root gives a
one-hot target.

**The target has a value weight of its own: 1/4** (v0.3). The search chooses its move with the
weight 1 and the trainer builds the target with 1/4. The value weight does two jobs, and they
want different sizes (`az/REPORT_day1.md`, section 8):

- The target puts the weighted value through an exponential, so the noise of a value does not
  average out, and every visited move carries the weight of the most visited one. At weight 1
  the target was further from the target that values after 512 visits give than the prior
  itself. At 1/4 it is closer than the prior.
- Where value and prior disagree, as at a free royal in the first run, the weight decides how
  much of the prior the target replaces: 95 % on the capture became 44 % at weight 1 and 92 % at
  1/4. (Until 2026-12-11 this was read as a wrong value destroying a right prior. Played out,
  the value is not wrong there: 6.1.)

**The rule for the weight.** At every strength checkpoint, on its network:

1. 600 positions of the latest iteration that were searched in full are searched again with the
   16 moves that self-play samples, 512 visits each (`probe.py noise`).
2. The target is built under the weights 1/4, 1/2 and 1 from the values the search has, and set
   against the target at weight 1 from the values after 512 visits: the cross-entropy lost.
3. The 230 fixed starts with a free royal (6.1) are searched 16 times each as self-play does it.
   For each weight: how far the target's share on the capture is below the prior's.

The weight changes to the one that loses least in step 2 only if that weight loses less than the
weight in use by more than two standard errors of the difference, taken position by position
(since 2026-12-12; at the first checkpoint 1/2 lost 0.0065 ± 0.0129 less than 1/4, and 1/4
stayed). Step 3 is reported and decides nothing. (Until 2026-12-11 the weight also had to leave
the target within 10 points of the prior in step 3.)
(`probe.py weight`; the loop reads the result from `SERIES/target_weight.json`.)

**The checkpoints together** (since 2026-12-16). The differences measured at the checkpoints
since the weight last changed are pooled, each weighted by the inverse of its variance; the
weight changes to the one whose pooled difference is the most standard errors above zero, if
that is more than two (`probe.pool_weight`; the measurements are kept in
`SERIES/target_weight_evidence.json`). The reason: after iterations 12, 24 and 36 the weight 1/2
lost less than 1/4 by 0.0066 ± 0.0129, 0.0059 ± 0.0045 and 0.0136 ± 0.0071, which is 0.5, 1.3
and 1.9 standard errors. No one of them passes the rule; together they are 0.0079 ± 0.0036, 2.2
standard errors. **The weight is 1/2 from iteration 37.** When the network changes its size the
evidence begins again: the weight is measured once on the new network before its first
iteration and stays unless another weight is better there by more than two standard errors.

### 4.3 Auxiliary targets

| Target | Status | Weight |
| --- | --- | --- |
| A royal of the mover, and of the opponent, captured within 16 and within 64 plies | Core | 0.5 |
| Short-term value: the formula of 4.1 with a horizon of 16 plies, on all rows | Core. Starts untrained in stage B | 0.25 |
| Piece fate: for each occupied square, is the piece captured within 16 plies | Candidate. Decided by a held-out test on the first records | 0.1 |
| Material change over 16 and 64 plies | Off. No signal in Phase 0 | 0 |

The policy loss and the value loss have weight 1. A target whose horizon reaches beyond a cut is
masked.

## 5. Replay and optimisation

- **An iteration** is one million plies of self-play, about 250,000 recorded positions, followed
  by 4,000 training steps at batch 256. Self-play and training run one after the other on the one
  GPU.
- **The window** is the last 16 iterations, about 4 million recorded positions. A position is then
  sampled about 4 times in its life.
- **Stage A rows.** While fewer than 16 iterations exist, the missing part of the window is filled
  with rows of stage A, 250,000 for each missing iteration. Their share falls as the iterations
  come in and is zero from iteration 16 on; there is no other schedule.
- **The self-play network** is the checkpoint of the previous iteration, so the bootstrap values
  always come from a slightly older network. The bootstrap source is the stored search values.
- **Optimiser.** AdamW with weight decay 0.01 and gradient clipping, as in the probes of Phase 0
  and in dai shogi's `train.py`. Stage A starts at a learning rate of 10⁻³; stage B runs at 10⁻⁴,
  the rate dai shogi's schedule settles at.

## 6. Evaluation and tripwires

### 6.1 At every iteration

On the new episodes, before they are trained on.

**The leads of self-play** (since 2026-12-17). A lead: the first searched position of an episode
that the search values at 0.9 or more for a side. Reported: the episodes with one, and how many
the side ahead wins, loses, and how many are cut at the horizon. In iterations 13 to 36 the side
ahead lost 62 of 18,201 leads (0.34 %; at most 5 of 802 in one iteration); among the 8,100
leads that have a winner that is 0.77 %. With the bonus for the nearer win the guard T9 (6.3)
is on the leads lost. Since 2026-12-18 it counts among the leads that have a winner: with the
bonus three leads in five end where two in five did, so the count among all leads rises without
any lead being played worse (the first four iterations with the bonus: 15 lost of 1,984 with a
winner, 0.76 %, the same rate as before; among all leads 0.45 % against 0.34 %). The count
among all leads stays in the report, without a limit. With the bonus the report also has the numbers of the
head of the network that played: the pairs of held-out positions it orders right by the plies
to the end, against the pieces on the board, in all positions and in decided ones.

**Against the targets.** Value loss against the constant guess, royal AUC, policy loss.

**Against real results** (review 2.1). On the full games and on the endgame episodes that ended
with a real result:

- how well the network's value at ply t predicts the result, as an AUC over decided games, in
  classes of the distance to the end: up to 64 plies, up to 256, up to 1,024, more;
- the same for a predictor that knows material only (the difference of the piece values of the
  two sides), as the line to beat. Every royal counts at the value it has while its side has
  another. The baseline's values count a side's last royal at ten times that, which is right for
  choosing moves and wrong for predicting: with it the side that has lost a royal looks far ahead,
  and the AUC up to 64 plies before the end of baseline games is 0.25. With the ordinary value it
  is 0.98 (up to 256 plies 0.96, up to 1,024 plies 0.87, more 0.70; 1,444 baseline games);
- calibration: among positions valued near v, the share actually won.

**Drift.** On a sample of the window, the difference between the stored root value of a row and
the current network's value of the same position, by the age of the row. If the stored values of
old rows drift far from what the network now says, that is the signal for the reserve option of
a lagged network.

**Royal audit.** A royal is free if the mover can capture it and, after the capture, the opponent
can capture neither the capturing piece nor a royal of the mover. Reported: how often a free royal
is taken, and how often a move leaves a royal of the mover capturable when another move would not.
Free royals are counted in two parts: positions the root decides by rule, where the capture is a
win in 1 or in 3 and is played without the network, and positions the search decides. Five in
six are of the first kind.

**The second kind is reported and not judged** (since 2026-12-11). Played out to real results
from the 138 open fixed starts, the capture is the worse of two moves in the baseline's games:
the side that takes the royal wins 41.5 % and the side that plays the best other move 54.1 %,
because the opponent guards its last royal and a thin board often does not catch it. The network
of stage A predicts this correctly, and in the agent's own games the two moves are not told
apart ([`az/REPORT_restart.md`](../az/REPORT_restart.md), section 4). An iteration reports:

- the positions and how many were taken, the episodes they are in and the episodes with a miss;
- in the searches made in full, the mean prior on the capture and the mean share of the policy
  target on it, the target built with the weight of 4.2;
- the network's prior on the capture at 230 fixed starts, before and after the training of the
  iteration. They are the positions with a free royal that the search of the first run decided;
  in 138 of them the first network of stage A held the game open (value within ±0.9). No limit.
  For that network the prior on the capture in the open ones was 95 %, and after the one
  iteration of the first run 81 %;
- next to these, how often a move leaves a royal to be taken when another move would have kept
  all, in 100,000 plies, with the baseline's number. Not judged either: it has not been played
  out.

**Capture audit.** By the baseline player's own score of a move (what it takes and promotes, less
what the opponent can then take): a capture is winning if it scores at least one Pawn above the
best move that captures nothing. Reported: how often a winning capture is played when there is
one, and the mean loss of the played move against the baseline's best. The baseline itself is at
100 % and 0 by construction, so the lines to compare with are the random player and the agent's
own numbers at the exit test.

**The search and the prior.** How many of the sampled root moves, and how much of the improved
policy, lie outside the prior's top 16. If self-play does not widen the prior by itself, a
temperature on the root prior is the next step. The rate of the root test.

**Episodes.** By kind of start: the share that ends with a real result, the share that is cut,
the plies since the last capture or promotion, the episodes without any capture or promotion,
repetition draws, the classes of the endgame starts, the depth of the chains, and the births.

**By the number of pieces on the board** (since 2026-12-11; both sides together, in the classes
fewer than 30, 30 to 59, 60 to 99, 100 to 149, 150 to 249, 250 to 399, 400 or more):

- the rows, and the rows of the endgame, with the share of each class in episodes that were cut;
- the E episodes by the pieces at their start: the share cut, the share that ended without a
  winner, the mean length;
- the E starts the archive offered: the share of each class among the entries and among the
  draws, the mean depth of their chains, the share from games of the baseline; and the entries
  the iteration added.

It shows whether the archive drifts towards boards on which nothing ends. (`tkaz/pieces.py`,
`loop.py pieces`.)

**The policy alone against the baseline:** 200 games, one evaluation per move, about two minutes.
It is not the agent's strength, but it is a real result against the yardstick, cheap enough for
every iteration, and it separates two questions: is the policy improving, and does the search add
to it.

### 6.2 Once a day: the strength checkpoint

Since 2026-12-14 (`checkpoint.py`; the record of each is written to `az/checkpoints` and
published when the checkpoint is done). Since 2026-12-16 the checkpoint is taken every second
day: after 24 iterations at size S, after 16 at size M.

1. **200 games against the network of the previous checkpoint**, the search on both sides. This
   is the measure of progress. A match against a fixed, weaker opponent stops telling two
   stronger networks apart: against the network of stage A the networks after iterations 4 and
   12 scored 71.5 % and 69.8 %, and against each other 58.2 %. With a standard error of about
   3.3 points, 200 games show a gain of that size at two and a half standard errors; 100 games
   would not.
2. **50 games against the baseline alongside**, on the same server (25 openings, both colours):
   the check against collapse. It adds no time.
3. **Where the games are won**, from the records of match 1 (`where.py`): the fall of the first
   royal, who takes it, and what follows. No GPU.
4. **The weight of the policy target** for the iterations that follow, by the rule of 4.2.
5. **Finishing**: the two pairings of condition (2′) of 3.3, the search and the baseline as the
   side ahead against the baseline as the defender. About 10 minutes. Since 2026-12-16 a second
   time on the fixed set (the 400 positions of iteration 12; the baseline's play-outs from them
   are played once and kept): **if condition (2′) does not hold on the fixed set, the run
   stops.** The page of a checkpoint shows the fixed set for every checkpoint so far.
6. **Games that do not end** (since 2026-12-16), from the records of match 1 (`limit.py`), no
   GPU:
   - the games at the move limit, and what they are at their end;
   - the games with a lead that holds (the mean value of the searches over 200 plies is 0.9 or
     more for a side and never again under 0.5 for it): how many the side ahead wins and loses,
     and the plies from the lead to the win;
   - (since 2026-12-18) the games without a winner, and how many of them are led at the end:
     the mean value of the searches over the last 200 plies is 0.9 or more for one side. In the
     matches without the bonus it was 29 of 60 (200 games), 13 of 25 and 20 of 38 (100 games
     each). With the bonus on both sides this is the number that says whether the remedy works
     in whole games;
   - the positions in which the mover can take a royal, for each of the two networks, in decided
     positions and in the others: the prior on the capture, whether it is first by prior,
     whether the search looks at it, whether it is taken; and the prior on the capture at the
     230 fixed starts of 6.1.

   Nothing of this is judged. The move limit of the rules stays at 10,000; the number of games
   that reach it (25, 44 and 57 of 200 after iterations 12, 24 and 36) is the measure of whether
   a remedy for games that do not end works.
7. **Against the network of stage A** once more at the end of day 3, as the fixed yardstick.
8. **With the bonus for the nearer win** (from the first checkpoint after self-play has it;
   2026-12-17). The matches are played with the bonus on both sides, each network with its own
   head: it is then part of how the agent plays and not an aid that is taken away. The finishing
   tests of point 5 stay without the bonus, so that the guard F means what it meant and shows
   whether the network itself learns to finish; both sets are played once more with the bonus
   and reported. From the records of match 1: the games in which a side comes to a first lead
   (the mean value over 200 plies 0.9 or more for the first time, whether it holds or not), and
   how many it loses; above 3 % the run stops (L in 6.3). The page says since which iteration
   the bonus acted and has the numbers of every head.

All games count, a game without a winner as half. The time of a match is the time of its longest
games, not the number of its games: all games run at once, and a game that reaches the move limit
plays 10,000 plies of 64 simulations one after another. 100 games took 3 hours, 200 games 4 hours
15 to 40 minutes. A shorter limit is not a neutral saving: counting games longer than 6,000 plies
as without a winner takes two points off the stronger side's score. More worker threads do not
shorten a match. So the checkpoint is about 4 hours 40 minutes, nearly all of it match 1.

**If the series is at size M** (6.5), the checkpoint has fewer games: 100 against the network
of the previous checkpoint, 50 against the baseline. That leaves a standard error of about 4.5
points on the measure of progress, in place of 3.3: a gain of 9 points is then at two standard
errors. The time is an estimate: 99 games with size M on one side took 4 hours 43 minutes, and
the match with size M on both sides will take longer; after 16 iterations of about 3 hours each
it stays well under a fifth of the machine's time.

**The run goes on into the next period without an answer** if no tripwire fired, match 1 is
at 45 % or more and condition (2′) holds on the fixed set; otherwise it stops (6.4). The match against the network of stage A was played
once more after iteration 36 (86.8 % ± 2.0) and is not part of the checkpoint.

Until 2026-12-13 the checkpoint was 200 games against the baseline, 200 against the network of
stage A, 200 of the policy alone against the baseline, the weight, and the two sets of play-outs
below; it took 6 hours 57 minutes after iteration 12. The policy alone is played at every
iteration anyway. The play-outs answered their questions (`az/REPORT_restart.md`, sections 4, 9
and 14) and are made on request.

**An early reading** (since 2026-12-11): after iteration 4, 100 games of the search with that
network against the search with the network of stage A, on the first 50 openings with both
colours. Below 35 % the run stops (`loop.py strength`). It is the only measure of progress that
rests on no premise, and two runs were stopped before it was ever taken.

**Two sets of play-outs** by the search of self-play against itself, with the checkpoint's
network (since 2026-12-11):

- The capture of a free royal: from the 138 open fixed starts, the position after the capture
  and after the best other move, three times each, cut after 1,536 plies (`truth.py`). If later
  networks show the capture to be better in their own games, the question of 6.1 comes back with
  evidence, and the value target is then the thing to change.
- How near the end a start must be: positions of 120 games of the baseline that a side won, 8,
  16, 32, 64, 128 and 256 plies before their end, each played out once, cut after 1,536 plies.
  Reported: the share that ends, within which horizon, and whether the side wins that won the
  game; the same for the network of stage A and for the baseline (`endings.py`). The classes of
  endgame starts are by the plies since the first royal fell (3.2); this is the other side of
  the question, and what an endgame-first mix needs to know.

**Matches.** No Gumbel noise: the 16 moves with the highest prior, sequential halving, the
survivor. No aids and no bare-royal option: the rules alone. The openings are 100 positions after
24 plies of baseline play, each played with both colours.

At the first strength checkpoint attention and the sizes M and L were to be tested again on the
self-play records, by held-out loss (decision 1 on the Phase 0 report). What was done instead,
and why a held-out loss does not decide it, is in 6.5.

### 6.3 Tripwires

If one fires, the run stops and is looked at. The thresholds are provisional. "The baseline's"
numbers are measured before the run with the same code, on baseline episodes from the same
archive with the same horizons.

| | Signal | Fires when |
| --- | --- | --- |
| T1 | Exit test of stage A | A stop condition of 2.1 |
| T3 | Value loss on unseen episodes | Worse than the constant guess in 5 iterations in a row |
| T4 | E episodes that start within 512 plies of the first royal's fall and end with a real result | Does not fire since 2026-12-16: reported. Until then: fewer than half the baseline's share |
| T5 | Median number of plies since the last capture or promotion | More than twice the baseline's |
| T6 | Score against the baseline, pooled over two checkpoints | More than 10 points below the best pooled score before. Applied to the daily match and to the policy alone at every iteration. After a change of size the best before is the best of the new network's own iterations (2026-12-16); the early reading "S" covers its first ones |
| T7 | Episodes without any capture or promotion | More than twice the baseline's share, and at least 5 points more |
| T8 | AUC of the value against real results, up to 64 plies before the end | Below the material predictor's in 5 iterations in a row |
| S | The early reading of strength: after iteration 4 against the network of stage A (6.2), and after the fourth iteration at a new size against the network it replaced (6.5) | The score is below 35 % |
| C | The checkpoint's match against the network of the previous checkpoint (6.2) | Below 45 %: the run does not go on into the next day |
| F | Condition (2′) on the fixed set of the finishing test, at every checkpoint (3.3, 6.2) | The search wins within 1,024 plies less often than the baseline by more than two standard errors of the difference: the run stops |
| T9 | Leads lost in self-play, in iterations played with the bonus for the nearer win, among the leads that have a winner (6.1; 2026-12-17, the count and the limits of 2026-12-18) | More than 3.0 % of the leads with a winner of one iteration that has at least 300 of them, or more than 2.0 % over the last four such iterations together (without the bonus 0.77 %; about four times and two and a half times that) |
| L | Leads lost in match 1 of a checkpoint played with the bonus (6.2; 2026-12-17) | More than 3 % of the first leads (without the bonus 4 of 465 in three matches): the run stops |

For T4 an end at the bare-royal table counts as a real result, for the agent and for the baseline
alike.

**There is no T2 any more.** Until 2026-12-11 it was on free royals: T2 in v0.2, then T2a (the
move played) and T2b (the policy target) in the restart. It stopped the first run in iteration 1 and the restart in
iteration 2. Both stops were by the method. The premise was wrong: that a royal which can be taken
for nothing should be taken came from what the baseline does (138 of 138), not from what its
games give (6.1). The numbers are still reported: the positions and how many were taken, for the
iteration and for the newest iterations that together have 800 positions; and the target against
the prior over the newest 20 searches made in full.

**T4 is reported and stops nothing** (since 2026-12-16). It was the tripwire on episodes that
end, and it would have fired within a period or two (48 % after iteration 36, 44 % at its
lowest, the limit 39.4 %) for a reason that is known: the endgame episodes end less often because
the way from a lead to the win is longer, between two searches that both defend well, and not
because the value or the network is failing (`az/REPORT_restart.md`, section 17). A lower limit
would have been fitted to what was seen. Every iteration still reports the number, with the
baseline's and with the side of the old limit it is on. What guards against a network that
cannot finish is F: condition (2′) on a fixed set of positions, against a defender that does not
change.

The milestones are those agreed in the design review: M1 against the random players, M2 more than
half against the baseline, M3 at least 90 % against the baseline.

### 6.4 Runs of more than a day

The series is one run that does not depend on a session (`days.py`, started by
`az/scripts/start_days.sh`). The run does one step after another: an iteration, a checkpoint, a
training, a match. Each step is a command of its own with its own log file; what the run decided
is in `RUN/days/state.json` and `RUN/days/log.txt`. The next step is found from the files on
disk, so a run that was interrupted is taken up by starting it again, and a lock keeps two runs
from working on one series. The rules it follows (since 2026-12-16; days 2 and 3, iterations 13
to 36, ran as two days with a checkpoint each):

- A period is two days of the machine and then the checkpoint: 24 iterations at size S, 16 at
  size M.
- After every iteration: stop if a tripwire fired (T3, T5, T6, T7, T8; not T4 since
  2026-12-16).
- With the bonus for the nearer win (2026-12-17): T9 after every iteration and L after the
  checkpoint stop the run like the others.
- After the checkpoint: stop if condition (2′) does not hold on the fixed set of the finishing
  test (since 2026-12-16), or if match 1 is below 45 %; the mix goes back to B1 if the rule of
  3.3 says so; the size by the rule of 6.5. Then the next period, without an answer. The run
  has no last period: it ends by one of these stops or by `days.py stop`.
- Everything uses GPU 0 only; the run sets that for its steps itself.

### 6.5 The size of the network

Measured on 2026-12-13 (`az/REPORT_restart.md`, section 13; `size.py`): the trunk R at sizes S
and M from fresh weights on the same rows.

- At equal steps the held-out losses differ in the third decimal, and M wins 62.6 % ± 2.7 of 199
  games against two networks of size S. A held-out loss does not decide a question of size; a
  match does.
- At equal time of training (half the steps) M scores 44.0 % ± 3.8: it is ahead only once it has
  had the steps.
- M costs 2.1 times the time, in self-play and in training: about 8 iterations a day in place
  of 17. L costs 3.5 times S and the attention trunk at size M 3.2 times; neither was trained.
- An M trained for two hours from fresh weights scores 38 % against the network of the series
  after iteration 12. A change of size has to start from a network that is as strong.

**The rule** (decided on 2026-12-14; since 2026-12-16 at every checkpoint at size S). If the
network at a checkpoint scores less than 62.6 % against the network of the checkpoint before,
two days of S are worth less than the size, and:

1. a network of size M is trained from fresh weights on what the series' network was trained
   on, in its order (`size.py train --as-the-series`): the steps of stage A on the rows of the
   baseline's games, then the 4,000 steps of every iteration on its window, with the share of
   stage A rows the window had. The last 4 record files of every iteration are held out. The
   learning rate falls on one cosine from 1e-3 to a twentieth of it, after a warm-up of 300
   steps. The network with the lowest held-out loss on the way (on the held-out rows of the last
   12 iterations) is the one kept, and an interrupted training goes on from its last score;
2. it plays 100 games against the series' network, and the series changes to it only if it
   scores more than 50 %;
3. before its first iteration the weight of the policy target is measured on it (4.2);
4. after its fourth iteration the early reading "S": 100 games against the network it replaced,
   stop below 35 %;
5. the change is an entry in the schedule of the series: the network that an iteration starts
   from. The rows, the window and the archive are those of the series and do not depend on the
   size.

Why the rows of point 1 (2026-12-16): as many steps as the series has had, on the window of the
moment alone, would pass over its 4 million rows fifteen times. In the order of the series every
row is passed over as often as the series passed over it, about four times, the steps at the
high learning rate fall on the oldest rows and the last ones on the newest, and the two networks
differ in their size and in the schedule of the learning rate, not in what they were shown. The
price is the steps on the baseline's games at the start, about 12 of the 24 hours.

After day 2 the score was 66.2 % and S went on; after day 3 it was 57.5 %, and the network of
size M is trained. If a checkpoint gains 62.6 % or more, S goes on and the question comes back
at the next one. The rule assumes that M's lead at 24,000 steps holds at 245,000; the match of
point 2 is there to catch it if it does not. L and the attention trunk wait until M is settled;
whether a network can be widened into the next size without a new training (it can be done so
that it computes the same function: tried on the network after iteration 12) is tested when a
step to L is in question.

## 7. Budget

The planning figure is 15 million plies a day, measured end to end with worker and server on one
GPU (opening positions, fresh weights; endgame positions have fewer moves and will differ).
Twelve iterations of one million plies are 80 % of it.

| Per day, in stage B1 | Plies | Roughly, under baseline play |
| --- | --- | --- |
| E episodes | 7.2 million | 20,000 episodes of 360 plies; 16,900 end with a real result |
| M episodes | 3.0 million | 6,300 episodes; the first royal falls in 2,100 of them |
| O episodes | 0.6 million | 1,200 episodes |
| Full games | 1.2 million | 490 games |
| Recorded positions | 3 million | 12 iterations |

| Per day | GPU time |
| --- | --- |
| Self-play, 12 million plies at 173 a second | 19.3 hours |
| Training, 12 × 4,000 steps | 2.1 hours |
| The policy alone against the baseline, 12 times | 0.4 hours |
| The full match | 0.75 hours |
| Reports that need the network (unseen rows, drift) | 0.3 hours |

That is 22.9 hours: a day holds 12 iterations and little else. Stage A needs about one night for
the games (CPU) and one day for the learning curve, the pre-training, the baseline's numbers and
the exit test.

## 8. Held in reserve

| Option | Use it when |
| --- | --- |
| Prior boost for royal captures and winning captures, tapered to zero | The capture audit is clearly below the agent's own numbers at the exit test after 12 iterations |
| Material in leaf values, every royal at its ordinary value (`--material-flat`) | The same, and the prior boost was not enough. Not for free royals (below) |
| A temperature on the root prior | The sampled root moves stay inside the prior's top 16 |
| A cut after N plies without a capture or promotion, or a discount slightly below 1 in the λ-return | T5 or T7 fires |
| Bootstrap values from a fresh, lagged network in place of the stored search values | The drift measure grows, or the value loss on unseen episodes rises while the policy loss falls |
| Play-outs by the baseline player from sampled M positions, on the CPU, which is idle during self-play | A second anchor for middle-game values, independent of the network. Not for now |
| A weight of 1 − λ^j on the rows before a cut | The value loss on rows near a cut stays high |
| Attention, and sizes M and L | At strength checkpoints, by held-out loss on the same records |

| Adjudication and resignation | Not before M3 |
| Potential-based reward shaping with material | Not planned. Pre-training and the λ-return serve its purpose |

Found on day 1 of the first run ([`az/REPORT_day1.md`](../az/REPORT_day1.md)):

- The prior boost does not fit what T2 found. The prior already had the capture of the free
  royal first, with 93 to 95 %, and the search looked at it every time. The value preferred
  other moves, after 512 visits as after one.
- Material in leaf values is harmful as it is built: the sum counts a side's last royal at ten
  times an ordinary one, so taking one of two royals raises the opponent's material. It needs
  the corrected sum before it can be used.
- More simulations for each candidate would enlarge the step the search adds to the policy,
  which is small at present. Not measured yet.

Found after the stop of the restart ([`az/REPORT_restart.md`](../az/REPORT_restart.md), sections 4
to 6):

- The corrected sum was built and measured. At a weight of 1/4 the search takes the free royal at
  96 to 98 % of the fixed starts and wins 197 to 200 of 200 games against the baseline; it does
  not make more episodes end. It stays off, because it forces a move that results do not show to
  be better.
- No value target moved the value at the free royal (horizon 512, half the real result, half a
  play-out by the baseline), and none has a reason to.

## 9. Settled questions

The nine open questions of v0.1 are answered in the review, part 1, and the seven questions of its
part 5 were decided on 2026-12-09. What stays open is decided on records of the run:

1. Which root value and which horizon in the λ-return (4.1). On iterations 1 to 4 of the restart,
   with more than one record file held out: one iteration of the first run did not separate the
   variants.
2. Piece fate as an auxiliary target (4.3).
3. The share of rows with the value loss (4.1).
4. The shares of the classes of endgame starts, once the agent's full games show their own (3.2).
5. Attention and the sizes M and L (6.2).
6. ~~Why the value of the first run preferred other moves to the capture of a free royal.~~
   Answered on 2026-12-11: in the baseline's games the other move is the better one, and the
   value says what those games say (6.1).
7. Why thin endgames do not end, and what to do about it: the horizon of the E episodes, the
   mix, the classes of endgame starts, the bootstrap at a cut. Measured first (6.1 by pieces, the
   play-outs near the end of 6.2, the baseline from endgame starts by pieces in
   `endings.py starts`); no repair before those are in.

## References

- Sutton, [Learning to Predict by the Methods of Temporal Differences](https://doi.org/10.1007/BF00115009), Machine Learning 3, 1988.
- Trudeau and Bowling, [Targeted Search Control in AlphaZero for Effective Policy Improvement](https://arxiv.org/abs/2302.12359), AAMAS 2023. Self-play from archived positions.
- West, Maire, Browne and Denman, [Improved reinforcement learning with curriculum](https://doi.org/10.1016/j.eswa.2020.113515), Expert Systems with Applications 158, 2020. Endgame-first curriculum.
- Pardo, Tavakoli, Levdik and Kormushev, [Time Limits in Reinforcement Learning](https://arxiv.org/abs/1712.00378), 2018. Truncation is not termination.
- Wu, [Accelerating Self-Play Learning in Go](https://arxiv.org/abs/1902.10565), 2019. Short-term value targets, playout cap randomisation.
- Danihelka, Guez, Schrittwieser and Silver, [Policy improvement by planning with Gumbel](https://openreview.net/forum?id=bERaNdoegnO), ICLR 2022.
- `jh85/daishogi`, `az/README.md`: the dai shogi training runs.
- `az/REPORT.md` in this repository: the Phase 0 report.
