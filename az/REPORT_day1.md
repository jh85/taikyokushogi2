# Stage B, day 1: stopped by T2 in iteration 1

2026-12-09 and 2026-12-10. Method: [`docs/az_training_v0.2.md`](../docs/az_training_v0.2.md). Before this:
[`REPORT_stage_a.md`](REPORT_stage_a.md). Run directory: `az/data/run1/` (not in the
repository). One GPU (GPU 0) throughout. Every measurement from section 2 on is on the network
of stage A; nothing in the run was changed after the stop.

## Summary

- **Day 1 stopped after its first iteration.** T2 fired: a free royal was taken in 91.2 % of
  1,002 positions, and the limit is 95 %. No other tripwire fired. Iterations 2 to 12 and the
  strength checkpoint were not run. Nothing in the run was changed since.
- **The 91.2 % hides the real number.** In 823 of the 1,002 positions the capture wins the game
  and the root plays it by rule. In the other 179 the search decided, and it took the royal in
  91 (51 %).
- **The prior is right and the value is wrong.** The prior has the capture first, with 93 to
  95 %, and the search looks at it every time. The value prefers other moves, and not for its
  noise: after 512 visits for every sampled move, two thirds of the other moves are still
  valued above the capture (section 3). Why is open.
- **Your guess, checked.** In the baseline's games a royal under capture does cost the side to
  move 0.2 to 0.5 of the result. But the results still rank the capture the right way, and the
  network values the baseline's positions as the results say. The fault is in positions those
  games do not have.
- **The noise of the value in general** (section 4): 0.08 after 15 visits, where the moves of
  a position differ by 0.055.
- **Settings, by games** (sections 5 and 6). The audits favour a lower value weight; the
  matches say the opposite. Against the baseline the full weight with less noise lost no game
  of 400, half the weight 10, a quarter 23; head to head the lower weight scores 26 % and
  16 %. In my notes of the night I recommended a quarter from the audits. That was wrong.
- **Two weights** (section 8). The policy target at weight 1 is further from what exact values
  would give than the prior itself (cross-entropy +0.33 ± 0.08); at a quarter it is closer
  (−0.075 ± 0.025). The weight by the visits of the move does the same as a quarter. At the
  free royal the target has 44 % on the capture at weight 1 and 92 % at a quarter, with a
  prior of 95 %. One iteration trained with the target at a quarter leaves the prior on the
  capture at 91 %, where the run left 81 %.
- **The finalists in their own self-play** (section 9). Free royals taken where the search
  decides: 94 % (92 of 98) with half the noise, 93 % (82 of 88) with a quarter, 97 % (57 of
  59) with half the value weight. The search of a match: 92 % (36 of 39). The run: 51 %.
- **Recommendation** (section 10): self-play searches at the full value weight with a quarter
  of the Gumbel noise (`--gumbel 0.25`); the trainer builds the policy target at a quarter of
  the value weight; matches stay as they are; the target's weight is measured again at every
  strength checkpoint.
- **Two tripwires proposed** (section 9). T2a, the move played: below 90 % with at least 50
  positions. T2b, the target: more than 10 points below the prior over at least 20 full
  searches. Neither is fitted. **The recommended setting sits at the limit of T2a**: at 93 %
  it would fire by chance in 6 to 9 iterations of 100. I leave the limit.
- **The exit test** did not see any of this. Section 9 proposes two additions.
- **Waiting for your answer:** the settings, the tripwires, and the restart. The loop does not
  have the noise or the target's weight as settings yet.

## 1. What ran

`loop.py iterate --series iter --first 1 --last 12`, armed, started at 17:57. Iteration 1 took
96 minutes: 86 of self-play and 10 for the digest, the rows, the archive, the scores and 4,000
training steps. The loop then judged the tripwires and stopped itself.

| | Iteration 1 | Throwaway 2 | Throwaway 1 | Baseline player |
| --- | --- | --- | --- | --- |
| Plies | 1,193,758 | 286,951 | 119,808 | 1,191,678 |
| Plies per second | 231 | 181 | 111 | |
| Episodes: O, M, E, full | 99, 516, 1,275, 39 | | | 98, 521, 1,667, 41 |
| E episodes that end with a real result | 59.2 % | 62.5 % | 62.5 % | 75.3 % |
| T4: the same from starts within 512 plies of the fall (fires below 39.4 %) | 62.6 % of 891 | 67.8 % of 199 | 67.4 % of 92 | 78.7 % of 1,167 |
| T5: median plies since the last capture or promotion (fires above 12) | 5 | 5 | 5 | 6 |
| T7: E episodes without capture or promotion (fires above 6.9 %) | 0.9 % | 1.4 % | 1.6 % | 1.9 % |
| T2 as it was: free royal taken (fires below 95 %) | **91.2 % of 1,002** | 96.0 % of 250 | 94.0 % of 100 | 100 % of 1,504 |
| Left a royal to be taken when it could keep all, per 100,000 plies | 109 | 90 | 127 | 0.5 |
| Winning capture taken | 70.1 % | 72.5 % | 70.0 % | 99.8 % |
| Mean regret by the baseline's score, in Pawns | 1.57 | 1.44 | 1.68 | 0.01 |
| T3: value loss on unseen rows, and the constant guess | 0.346, 0.818 | 0.322, 0.828 | 0.337, 0.826 | |
| T8: AUC up to 64 plies before the end, value and material | 0.996, 0.991 | 0.998, 0.995 | 0.998, 0.990 | |
| AUC 65 to 256, 257 to 1,024, more than 1,024 plies before the end: value | 0.989, 0.978, 0.941 | | | |
| The same: material | 0.974, 0.929, 0.849 | | | |
| Policy alone against the baseline, 200 games | 6.25 % | 7.5 % | 6.75 % | |
| Sampled root moves outside the prior's first 16 | 82.9 % | 82.2 % | 83.8 % | |
| Improved policy outside the prior's first 16 | 64.1 % | 63.2 % | 65.1 % | |
| Births of endgame starts | 346 | 101 | 31 | |

All three columns of self-play are the network of stage A: the throwaway iterations did not
hand their networks on.

The self-play was faster than planned: 231 plies a second over the whole iteration, against
181 in the short throwaway run. The plan of an iteration overshoots its million plies by a
fifth, so 12 iterations as run would take about 19 hours.

Other numbers of the iteration, for the record:

- E starts by class: 21.7, 19.3, 28.9, 25.3, 4.8 % (asked: 22.6, 18.7, 29.0, 25.3, 4.4 %).
- The archive took 28,149 M and 116,974 E positions; 297 were left out as proven and 3,798 as
  lopsided. It now holds 188,149 M and 269,919 E entries, 68 % of them from baseline games.
- Rows: 297,668, one for every ply searched in full. The window was 92.6 % stage A rows.
- Drift has one point only (age 0): the search's value of a position is 0.056 above the
  network's on average.
- The network of iteration 1 was trained (4,000 steps) before the tripwires were judged. It
  exists (`iter/0001/net.pt`) and is used only in sections 7 and 8.

## 2. What T2 counted

The audit calls a royal free if the mover can capture it and afterwards the opponent can
capture neither the capturing piece nor a royal of the mover. It counted every such position.
There are two kinds. Where the capture wins the game the root plays it by rule (design v0.3: a
win in 1 or in 3), without the network. Elsewhere the search decides.

| Record set | Positions | The root decides by rule | The search decides | Taken by the search |
| --- | --- | --- | --- | --- |
| Iteration 1 | 1,002 | 823 | 179 | 91 (51 %) |
| Throwaway 2 | 250 | 211 | 39 | 29 (74 %) |
| Throwaway 1 | 100 | 88 | 12 | 6 (50 %) |
| All three (the network of stage A in self-play) | 1,352 | 1,122 | 230 | 126 (55 %) |
| Exit test, search against policy | 223 | 195 | 28 | 28 |
| Exit test, search against baseline | 252 | 198 | 54 | 54 |
| Exit test, search against random and against the royal-avoiding player | 400 | 400 | 0 | |
| The baseline player's own episodes | 1,504 | 1,366 | 138 | 138 (100 %) |

Five positions in six are decided by rule, so the old T2 could hardly fall below 85 %.

In all 230 positions that the search decided the opponent has two royals. By the kind of search
and by the network's value of the position before the move (win less loss, from −1 to 1):

| | Positions | Taken |
| --- | --- | --- |
| Full search (16 candidates, 64 simulations) | 52 | 29 (56 %) |
| Fast search (4 candidates, 8 simulations) | 178 | 97 (55 %) |
| Value within ±0.9: the game is open | 138 | 49 (36 %) |
| Value beyond ±0.9: the game is decided, in the network's eyes | 92 | 77 (84 %) |

**The exit test** never put this question. Its two audited matches have 82 positions that the
search decided. All were taken, and the network's value of the root was above 0.9 for the mover
in 79 of them and above 0.67 in the other three. A search that already sees a win takes
everything. The stop condition "the search takes free royals" passed on positions that could
hardly fail it. I should have looked at what was behind the 223.

## 3. Why the search passes over the capture

The records keep the detail of the full searches: 52 of the 230 positions.

- **The prior is right.** The capture is the prior's first move in all 52, with 93 % of the
  prior on average.
- **The search looks at it.** It is among the 16 candidates in all 52.
- **The value does not reward it.** Where the game is open (27 positions, 8 taken), 65 % of the
  other candidates have a higher value than the capture. The median of them is 0.07 above it,
  the best 0.22 above it, and they differ among themselves by 0.11 (standard deviation).
- **The others are not serious moves.** 89 % of the other candidates are from outside the
  prior's first 16: the Gumbel noise brought them in.
- **The value outweighs the prior.** The final choice adds the noise, the logit and
  (50 + visits) × value, with the value from 0 to 1. The capture's logit is about 9 above that
  of a move from the tail. A value that is 0.22 higher on the scale from −1 to 1 is worth 7 at
  15 visits. The tail move's noise covers the rest: without a high noise it would not be among
  the candidates.

After the 104 misses:

- The network's value of the position after the quiet move is 0.34 higher for the mover than
  its value of the position before it.
- In 42 the royal is still free two plies later: the opponent did not save it and the mover
  again did not take it. The 104 misses are in 38 episodes, and one endgame episode has 13.
- The mover never paid at once: in none of the 104 did the opponent capture a royal next.

**What I can and cannot say about the cause.** In the open positions the network's value of
the position rises by 0.24 with the capture (49 positions) and by 0.39 with the quiet move
that was played in its place (89 positions; the search chose that move for its high value, so
this number is inflated). So the value does see a gain in the capture, and it sees as much or
more in other moves. In the mover's eyes these positions are not good to begin with: it has
one royal against two in 166 of the 230. My first explanation was that the value counts a royal
under capture as lost already, because in the baseline's games it always is. The 0.24 does not
fit that, and I withdraw it.

**Noise, or a value that is wrong?** I traced the 230 positions as in section 4: the 16 moves
the search of the run samples, 512 visits each (`probe.py noise --free`). The value of the
other sampled moves against the capture's:

| 138 positions with the game open (prior on the capture 95 %) | After 1 visit | 15 | 64 | 512 |
| --- | --- | --- | --- | --- |
| The other moves' median value less the capture's | +0.096 | +0.088 | +0.057 | +0.069 |
| Their best value less the capture's | +0.207 | +0.200 | +0.190 | +0.175 |
| Share of the other moves valued above the capture | 69 % | 69 % | 64 % | 66 % |
| The capture has the best value | 22 % | 22 % | 24 % | 22 % |

It is the value, not its noise. After 512 visits for each move two thirds of the other moves
are still valued above the capture, as after one visit. A longer search does not find the
capture; with these values and no noise at all the capture is chosen in 65 % of these
positions, which is what the search of a match does on them (section 5). In the 92 decided
positions the capture has the best value in two of three and the differences are below 0.01.

**Your guess, checked on the baseline's games** (`probe.py threat`). In 2,750 held-out games I
took positions by the royals of both sides, found with the move handed over whether a royal of
the side to move can be captured (not asked: whether that capture is free), and set the real
results next to the value of the stage A network. All numbers are from the side to move, win 1
and loss −1.

| Position, from the side to move | Positions | Mean result | Keeps all royals with its move | Network's mean value (positions given to it) |
| --- | --- | --- | --- | --- |
| Two royals against one, none under capture | 138,556 | +0.53 | | +0.63 (5,570; their result +0.59) |
| Two royals against one, a royal under capture | 1,852 | +0.05 | 86 % | +0.04 |
| One royal each, a royal just lost | 861 | −0.34 | | −0.28 |
| Two royals each, none under capture | 168,848 | 0.00 | | −0.04 (5,524; their result +0.02) |
| Two royals each, a royal under capture | 2,014 | −0.21 | 86 % | −0.20 |
| One royal against two, a royal just lost | 2,847 | −0.59 | | −0.61 |

- **The correlation you expected is there, and it is large.** A royal under capture costs the
  side to move 0.47 of the result with two royals against one, and 0.21 with two each, although
  it saves the royal 86 % of the time. A side whose royal is attacked is being overrun.
- **It is not the cause.** The results still rank the two positions the right way: after the
  capture the side stands 0.39 (0.38) lower than with the royal under capture. And the network
  has learned exactly that: its values agree with the results in every class. On the baseline's
  positions it would take the royal.
- **So the fault is in positions the baseline's games do not have.** In the positions of the
  run the same network values the other moves above the capture, at any depth of its search.
  What makes these positions different for the value I have not found.

**What training on these games does to the policy.** The policy target of a search is the prior
reweighted by the values. In the 52 detailed searches:

| | Positions | Prior on the capture | Policy target on the capture |
| --- | --- | --- | --- |
| Game open (value within ±0.9) | 27 | 95 % | 38 % |
| Game decided | 25 | 91 % | 89 % |
| Royal not taken | 23 | 95 % | 25 % |
| Royal taken | 29 | 92 % | 93 % |

## 4. The noise of the value inside the search

600 positions drawn from the plies of iteration 1 that were searched in full, 316 of them open
(value within ±0.9). Each was searched again with the same 16 candidates as self-play draws
them, and every candidate got 512 visits (`tk-az play --even-visits 512`; 9,361 moves). The
first visits of a move do not depend on how many follow, so the values after 1 and after 15
visits are the ones the search of self-play sees. Values are win less loss, from −1 to 1.

| Open positions (5,031 moves) | After 1 visit | 2 | 4 | 8 | 15 | 64 | 256 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Difference from the value after 512 visits, root mean square | 0.154 | 0.098 | 0.091 | 0.084 | 0.081 | 0.063 | 0.030 |
| Of which the mean (too good for the mover) | 0.061 | 0.037 | 0.037 | 0.031 | 0.028 | 0.016 | 0.003 |
| The move with the best value is also the best after 512 visits (chance: 6 %) | 24 % | 27 % | 31 % | 32 % | 33 % | 46 % | |
| Correlation with the values after 512 visits, among the moves of a position | 0.35 | 0.46 | 0.53 | 0.57 | 0.60 | 0.69 | |

The values after 512 visits differ among the 16 moves of an open position by 0.055 (standard
deviation); the best is 0.07 above the median. In decided positions everything is six times
smaller (0.013 after 15 visits) and plays no part.

**The noise is as large as the differences it has to tell apart.** After 15 visits a value is
0.081 away from the reference, and the moves differ by 0.055. The values still carry
information: the correlation is 0.6, and the move with the best value after 15 visits is on
average 0.033 below the best after 512, where the median move is 0.070 below. In units of logit:

| Value weight (`--c-scale`) | Noise after 1 visit, in units of logit | After 15 visits | The spread among the moves, after 15 visits |
| --- | --- | --- | --- |
| 1 (the run) | 3.9 | 2.6 | 1.8 |
| 1/2 | 2.0 | 1.3 | 0.9 |
| 1/4 | 1.0 | 0.7 | 0.4 |
| 1/10 | 0.4 | 0.3 | 0.2 |

(The weight of a value from −1 to 1 is (50 + most visits) × c-scale / 2: 25.5 after the first
round, 32.5 at the end.)

**What this says about the weight, and what it does not.** At the weight of the run the noise
of one value is 2.6 to 3.9 units of logit, and the search sets the prior's favourite against
the best of 15 such values. A prior of 20 to 1 is 3 units. So the values overrule the prior,
noise included, unless the prior is much sharper than that. (At the free royal they overrule
it for another reason as well: section 3.) It does not follow that the weight is too high. In six or seven positions out of ten
the prior of this network is flat over hundreds of moves (section 5), and there the value is
all the search has. What the weight is worth in games is measured in section 6, and it is a
great deal.

**Thin values are too good.** A value after one visit is 0.06 higher than the same move's value
after 512, and after 15 visits still 0.03: the opponent's best replies are found later. In the
search all candidates of a round have the same visits, so this does not distort the choice. It
does distort the policy target, which sets the moves dropped after one visit (0.06 too good)
next to the two survivors (0.03 too good): at the present weight that is one unit of logit in
favour of the moves the search dropped.

## 5. Settings of the search, measured

Sixteen settings on the network of stage A: your eight (my six, m = 8 and m = 4) and eight more
that combine less noise with a lower value weight. Two measurements each, with the same seeds:

- **Starts with a free royal.** The 230 positions of section 2 that the search decided, each
  started 16 times: 961 full and 2,719 fast searches, 2,208 of them in open positions. These
  are positions the search of the run had steered into, often several from one episode. It is
  a hard sample, and not what an iteration under another setting will meet.
- **A sample of iteration 1's jobs.** The same 200 jobs (O, M and E, no full games), 87,000 to
  116,000 plies of self-play under the setting. The audits of section 1; the free royals that
  came up in this self-play itself; and from the full searches, how often a move with a prior
  above 0.9 is not played and how far the policy target is from the prior (half the sum of the
  absolute differences).

| Setting | Free royal taken on the starts: full | fast | game open | Prior on the capture → policy target (game open) | In the sample: free royals the search decided, taken | Royal left when it could keep all, per 100,000 plies | Winning capture taken | Mean regret, Pawns | Move with a prior above 0.9 not played |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| As in the run | 54.1 % | 57.7 % | 35.9 % | 95 % → 42 % | 10 of 20 | 96 | 69.5 % | 1.67 | 21.8 % |
| 8 candidates (m = 8, n = 64) | 55.9 % | 57.7 % | 36.6 % | 95 % → 47 % | 10 of 12 | 108 | 71.6 % | 1.69 | 21.0 % |
| 4 candidates (m = 4, n = 64) | 57.2 % | 57.7 % | 37.0 % | 95 % → 59 % | 10 of 13 | 78 | 71.0 % | 1.51 | 20.6 % |
| Noise 1/2 | 64.1 % | 71.5 % | 51.3 % | 95 % → 44 % | 11 of 11 | 36 | 89.9 % | 0.54 | 7.9 % |
| Noise 1/4 | 68.7 % | 78.9 % | 60.8 % | 95 % → 44 % | 17 of 19 | 26 | 93.1 % | 0.54 | 4.6 % |
| No noise (the search of a match) | 69.6 % | 84.1 % | 67.5 % | 95 % → 42 % | 15 of 15 | 44 | 94.7 % | 0.72 | 3.7 % |
| Value weight 1/4 | 85.1 % | 85.5 % | 82.0 % | 95 % → 93 % | 10 of 10 | 55 | 78.2 % | 0.99 | 7.2 % |
| Value weight 1/10 | 90.4 % | 91.3 % | 91.6 % | 95 % → 95 % | 11 of 11 | 37 | 80.0 % | 1.01 | 6.1 % |
| Noise 1/2, value weight 1/2 | 91.1 % | 92.0 % | 87.1 % | 95 % → 81 % | 15 of 15 | 29 | 94.8 % | 0.47 | 1.4 % |
| Noise 1/4, value weight 1/2 | 94.1 % | 95.7 % | 92.2 % | 95 % → 80 % | 10 of 10 | 17 | 95.3 % | 0.33 | 1.0 % |
| No noise, value weight 1/2 | 94.0 % | 95.3 % | 91.6 % | 95 % → 78 % | 13 of 13 | 18 | 95.9 % | 0.38 | 0.6 % |
| Noise 1/2, value weight 1/4 | 97.1 % | 98.5 % | 97.6 % | 95 % → 92 % | 15 of 16 | 6 | 94.9 % | 0.29 | 0.3 % |
| Noise 1/4, value weight 1/4 | 98.3 % | 99.2 % | 98.4 % | 95 % → 92 % | 7 of 7 | 4 | 96.8 % | 0.22 | 0.0 % |
| No noise, value weight 1/4 | 98.6 % | 99.2 % | 98.5 % | 95 % → 92 % | 8 of 8 | 11 | 97.0 % | 0.33 | 0.1 % |
| Noise 1/2, value weight 1/10 | 98.4 % | 98.9 % | 98.9 % | 95 % → 95 % | 13 of 13 | 9 | 94.9 % | 0.23 | 0.1 % |
| Material in the leaf value 1/4 | 10.6 % | 11.6 % | 10.0 % | 95 % → 17 % | 13 of 151 | 463 | 73.8 % | 4.39 | 20.5 % |

For comparison, the search of the exit test's match: 3.5 royals left per 100,000 plies, 97.1 %
of the winning captures taken, regret 0.19.

| Setting | Move played is the prior's first | outside its first 16 | Moves looked at outside the prior's first 16 | Policy target outside it | Policy target moved from the prior | Endgame episodes with a real result (119) |
| --- | --- | --- | --- | --- | --- | --- |
| As in the run | 16.8 % | 65.6 % | 83.6 % | 63.9 % | 14.3 % | 67 % |
| 8 candidates (m = 8, n = 64) | 16.7 % | 65.6 % | 78.0 % | 63.1 % | 9.1 % | 65 % |
| 4 candidates (m = 4, n = 64) | 16.8 % | 65.7 % | 73.4 % | 63.9 % | 5.6 % | 64 % |
| Noise 1/2 | 18.2 % | 64.9 % | 81.9 % | 69.3 % | 13.8 % | 61 % |
| Noise 1/4 | 20.7 % | 63.9 % | 79.3 % | 70.1 % | 13.3 % | 71 % |
| No noise (the search of a match) | 38.7 % | 0.0 % | 0.1 % | 58.8 % | 14.7 % | 76 % |
| Value weight 1/4 | 16.9 % | 66.4 % | 84.6 % | 66.3 % | 2.2 % | 56 % |
| Value weight 1/10 | 17.6 % | 65.4 % | 84.4 % | 65.6 % | 0.9 % | 55 % |
| Noise 1/2, value weight 1/2 | 19.0 % | 66.4 % | 83.7 % | 71.0 % | 5.6 % | 64 % |
| Noise 1/4, value weight 1/2 | 20.7 % | 64.7 % | 80.1 % | 70.6 % | 5.2 % | 63 % |
| No noise, value weight 1/2 | 44.4 % | 0.0 % | 0.1 % | 65.0 % | 6.7 % | 75 % |
| Noise 1/2, value weight 1/4 | 19.4 % | 66.4 % | 83.7 % | 71.0 % | 2.2 % | 66 % |
| Noise 1/4, value weight 1/4 | 20.6 % | 65.5 % | 80.7 % | 71.7 % | 2.1 % | 56 % |
| No noise, value weight 1/4 | 48.5 % | 0.0 % | 0.1 % | 67.7 % | 2.8 % | 72 % |
| Noise 1/2, value weight 1/10 | 18.5 % | 67.3 % | 84.2 % | 72.0 % | 0.8 % | 58 % |
| Material in the leaf value 1/4 | 17.1 % | 65.9 % | 84.1 % | 64.4 % | 9.6 % | 67 % |

What the tables say:

- **Fewer candidates do not help.** With m = 8 and m = 4 the search takes the royal as rarely as
  with 16. Each candidate gets more visits, the noise per value falls (section 4: 0.08 after 15
  visits, 0.06 after 64), and it is still above the spread among the moves. At the free royal
  the value prefers other moves at any number of visits (section 3).
- **Less noise repairs most of the audits at the full value weight.** With a quarter of the
  noise the winning capture is taken in 93 % (70 % in the run), the regret is a third, a royal
  is left a quarter as often, and a move with a prior above 0.9 is passed over in 4.6 % instead
  of 21.8 %. The free royals that came up in its own self-play were taken in 17 of 19, with
  half the noise in 11 of 11 (section 9 has a larger sample). On the hard starts they still spare
  the royal in 21 to 36 % of the searches, in 39 to 49 % when the game is open, and the policy
  target there has 44 % on the capture.
- **A lower value weight repairs the hard starts.** With less noise: 87 to 96 % at half the
  weight, 97 to 99 % at a quarter, and the policy target keeps 80 % or 92 % on the capture.
- **A lower value weight alone is not enough.** At a tenth of the weight the policy target is
  the prior (95 % on the capture), and the royal is still missed in 9 %. With full noise the
  move played is a draw from the policy target, and 5 to 7 % of the prior lies on hundreds of
  tail moves.
- **The audits lean towards the policy.** Winning captures and regret are measured by the
  baseline's score, and the policy is a copy of the baseline. A lower value weight brings the
  search closer to the policy, and these audits improve. Section 6 shows that the play gets
  weaker at the same time. The audits find gross faults; they do not rank settings.
- **How far the target moves is not what it teaches.** The policy target moves 14 % of its
  mass away from the prior at the full weight, 5 to 7 % at half, 2 to 3 % at a quarter. Section
  8 shows that most of the 14 % is noise.
- **Material in the leaf value is harmful as built.** The leaf's material sum counts a side's
  last royal at ten times an ordinary royal (the baseline's piece values). Taking one of two
  royals makes the other the last, so the opponent's material goes up by the capture. This is
  the fault that the material predictor of stage A had (section 5 of that report). The reserve
  option "material in leaf values" needs the corrected sum before it can be used.

**What the noise still explores.** The full searches of the sample, by the largest prior of the
position. In each cell: how often the move played is the prior's first, and how often it is
outside the prior's first 16.

| Largest prior | Share of the searches | Moves that count (1 / sum of squared priors) | As in the run | Noise 1/2 | Noise 1/4 | No noise |
| --- | --- | --- | --- | --- | --- | --- |
| Below 0.05 | 60 to 69 % | 600 to 660 | 1 %, 94 % | 1 %, 93 % | 2 %, 91 % | 22 %, 0 % |
| 0.05 to 0.15 | 5 to 8 % | 26 to 33 | 9 %, 24 % | 15 %, 9 % | 20 %, 6 % | 40 %, 0 % |
| 0.15 to 0.4 | 7 to 9 % | 7 | 23 %, 23 % | 35 %, 5 % | 41 %, 4 % | 58 %, 0 % |
| 0.4 to 0.9 | 14 to 18 % | 2 | 55 %, 25 % | 74 %, 7 % | 81 %, 3 % | 84 %, 0 % |
| Above 0.9 | 4 to 5 % | 1.2 | 78 %, 17 % | 92 %, 5 % | 95 %, 2 % | 96 %, 0 % |

In six or seven positions out of ten the prior is flat over hundreds of moves: the baseline
chooses at random among its quiet moves, and the network learned that. There any noise explores,
and a quarter of it as much as all of it. Where the prior has an opinion, the present setting
plays a move from outside the prior's first 16 in a quarter of the positions. Less noise takes
that away and still varies among the prior's first moves.

## 6. Matches

Three kinds, 200 full games each on the openings of the matches, by the rules alone, limit
10,000 plies. In the first two, side a searches as self-play does under a setting: with its
noise, a quarter of the moves in full and the rest fast. The audits are of side a. "Royals
lost" counts the royals of side a that were captured, by whether its move before could have
kept every royal.

**6.1 The search of self-play against the policy alone** (your item 4; side b as a match plays
it, `--b-match`).

| Setting of side a | Won, no winner, lost | Score | Free royal taken where the search decides | Royal left when it could keep all, per 100,000 plies | Winning capture taken | Mean regret, Pawns | Royals lost: avoidably, otherwise | Mean plies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| As in the run | 194, 4, 2 | 98 % | 29 of 34 | 9.9 | 81.7 % | 0.73 | 14, 14 | 2011 |
| Noise 1/2, value weight 1/2 | 200, 0, 0 | 100 % | 34 of 34 | 2.9 | 96.4 % | 0.18 | 1, 11 | 1742 |
| Noise 1/2, value weight 1/4 | 196, 0, 4 | 98 % | 25 of 25 | 2.6 | 96.5 % | 0.19 | 1, 29 | 1891 |
| Noise 1/4, value weight 1/4 | 200, 0, 0 | 100 % | 33 of 33 | 2.8 | 97.7 % | 0.21 | 2, 13 | 1786 |
| Noise 1/2, value weight 1/10 | 194, 1, 5 | 97.25 % | 36 of 37 | 3.5 | 96.9 % | 0.18 | 3, 40 | 2260 |
| For comparison, the exit test: the search of a match | 195, 5, 0 | 98.75 % | 28 of 28 | 3.5 | 97.1 % | 0.19 | | |

Every setting beats the policy alone, the present one too. The policy alone scores 6 % against
the baseline and does not punish what section 5 measured. This match does not separate the
settings: 4 losses in 200 against none in 200 happens by chance once in eight times.

**6.2 The search of self-play against the baseline player** (my addition, because 6.1 did not
separate them; the baseline takes a royal that is left to it).

| Setting of side a | Won, no winner, lost | Score | Free royal taken where the search decides | Royal left when it could keep all, per 100,000 plies | Winning capture taken | Mean regret, Pawns | Royals lost: avoidably, otherwise | Mean plies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| As in the run | 195, 2, 3 | 98 % | 59 of 68 | 24.7 | 77.0 % | 0.81 | 55, 22 | 2352 |
| Noise 1/2 | 200, 0, 0 | 100 % | 48 of 48 | 2.1 | 94.4 % | 0.25 | 3, 25 | 1910 |
| Noise 1/4 | 199, 1, 0 | 99.75 % | 59 of 60 | 2.1 | 96.0 % | 0.23 | 4, 13 | 1920 |
| Noise 1/2, value weight 1/2 | 198, 0, 2 | 99 % | 53 of 53 | 2.8 | 95.1 % | 0.22 | 6, 24 | 2113 |
| Noise 1/4, value weight 1/2 | 191, 1, 8 | 95.75 % | 46 of 46 | 1.9 | 96.5 % | 0.21 | 4, 34 | 2125 |
| Noise 1/2, value weight 1/4 | 187, 2, 11 | 94 % | 53 of 54 | 3.9 | 95.2 % | 0.21 | 9, 70 | 2543 |
| Noise 1/4, value weight 1/4 | 187, 1, 12 | 93.75 % | 52 of 52 | 3.3 | 96.6 % | 0.23 | 8, 49 | 2420 |
| For comparison, the exit test: the search of a match | 198, 2, 0 | 99.5 % | 54 of 54 | | | | | |

- **Less noise at the full value weight is the strongest:** 399 games won of 400, none lost,
  17 and 28 royals lost. Its games are also the shortest.
- **The value weight costs games.** No game lost in 400 at the full weight, 10 at half the
  weight, 23 at a quarter. The games get longer and more royals are lost to attacks that no
  single move could have met.
- **The present setting** wins 98 % as well. It lost 55 royals by moves that could have kept
  them, six times as many as any other setting, and the baseline could not make more of it.
- In these games the changed settings took 311 of the 313 free royals that the search decided,
  and the present setting 59 of 68.

**6.3 The search of a match with a lower value weight against the search of a match as it is**
(my addition). Both sides without noise, every move searched in full; they differ in the value
weight alone.

| Side a | Won, no winner, lost against the full value weight | Score | Winning capture taken | Mean regret, Pawns | Royals lost: avoidably, otherwise | Mean plies |
| --- | --- | --- | --- | --- | --- | --- |
| Value weight 1/2 | 40, 24, 136 | 26 % | 95.1 % | 0.20 | 26, 273 | 3,824 |
| Value weight 1/4 | 21, 23, 156 | 16.25 % | 96.8 % | 0.15 | 16, 303 | 3,440 |

The search with the lower weight loses three games in four or more, with the better audits.

**What the matches say.** The value at its full weight is what makes this search strong, noisy
as it is. Before these matches I had taken the measurements of sections 4 and 5 to mean that
the weight should come down to a quarter, and I wrote so in a progress note during the night.
That was wrong: it would have repaired the audit and made the player much weaker.

## 7. Training on iteration 1 without the policy loss on self-play rows

The question: does the value learn the cost of sparing a royal once it has seen spared royals?
Three networks, all trained from the network of stage A for 4,000 steps with the seed of
iteration 1, then measured on the starts with a free royal of section 5 with the unchanged
search:

- **As you specified:** the window of iteration 1 (92.6 % stage A rows), the value loss on a
  quarter of the rows, no policy loss on the self-play rows.
- **Concentrated (my addition):** the rows of iteration 1 only, the value loss on every row, no
  policy loss. Each row is drawn 3.4 times.
- **Iteration 1's own network:** trained as planned, with the policy loss. It was already there.

**The dose is small.** Of the 298,264 plies searched in full in iteration 1, 41 have a free
royal that the search decides and 19 come right after such a royal was spared. In the first arm
a self-play row is drawn once in four on average and carries the value loss in a quarter of its
draws, so about four of these 60 rows were ever used for the value. That is why I added the
second arm.

| Network | Free royal taken where the search decides: full | fast | game open | Prior on the capture → policy target (game open) | Value of the other moves less the capture's, median (game open) | Other moves valued above the capture |
| --- | --- | --- | --- | --- | --- | --- |
| Stage A | 54.1 % | 57.7 % | 35.9 % | 95 % → 42 % | +0.074 | 66 % |
| As specified, no policy loss on self-play rows | 55.7 % | 55.8 % | 32.5 % | 94 % → 39 % | +0.115 | 76 % |
| Concentrated, no policy loss | 55.7 % | 56.9 % | 31.5 % | 96 % → 40 % | +0.133 | 75 % |
| Iteration 1's own network, with the policy loss | 48.1 % | 49.8 % | 27.7 % | 81 % → 32 % | +0.103 | 74 % |

- **The value did not learn the cost.** In both arms the search takes the royal as rarely as
  before, and the value rates the other moves a little higher against the capture than before,
  not lower. The more of these rows it saw, the more so.
- **I think the reason is in the games, not in the dose.** In these episodes sparing a royal
  did not cost anything: the opponent never took a royal in return, and in 42 of 104 cases did
  not even move its own away. Both sides play with the same fault, so the outcomes agree with
  the value's belief. And the value target is built from the search's own values of the
  following positions, which carry the same belief. One iteration is thin evidence, and these
  starts are positions the networks were partly trained on; but nothing here suggests that the
  value corrects itself.
- **The policy loss does the damage quickly.** After one iteration as planned the prior on the
  capture is 81 % instead of 95 %, and the royal is taken in 48 % instead of 54 %. Leaving the
  policy loss off the self-play rows keeps the prior where it was.

So training on these records does not repair the fault, with or without the policy loss, and
with the policy loss it gets worse. Section 8 says where the damage to the policy comes from.

## 8. Two weights: the policy target under a weight of its own

Your point, and I had not separated them: the value weight does two jobs. It chooses the move,
and it builds the policy target. The matches of section 6 judge the first job and say 1. The
target can be judged apart, because training builds it again from the logits and values that a
record keeps.

**Why the target suffers more than the choice.** The target is softmax(logit + weight × value),
so noise of s units of logit does not average out: it multiplies a move's expected share by
about exp(s²/2). And every visited move carries the weight of the most visited one, 32.5 per
unit of value: the two finalists have noise of 2.6 units of logit, a move dropped after one
visit 5.0.

**On the traces of section 4.** 313 open positions with 16 traced moves (570 positions in all).
The halving of the search is played at weight 1 on the traced noise and values: 8 moves are
seen once, 4 three times, 2 seven times, 2 fifteen times. (The trace has no value after 3 and 7
visits; I took those after 4 and 8. With 2 and 4 in their place the target at weight 1 loses
0.79 and not 0.74, and no other line moves by more than 0.005.) The target is built from the
values the search has, under each rule, and set against the reference: the target at weight 1
from the values after 512 visits. Two measures: half the sum of the absolute differences, and the cross-entropy lost,
which is what a policy that learned this target loses against one that learned the reference.

| Target built with | Distance from the reference | Cross-entropy lost | Mass on the 8 moves seen once | Mass on the reference's best move |
| --- | --- | --- | --- | --- |
| Weight 1 (the run) | 27.0 % | 0.738 | 15.8 % | 21.1 % |
| Weight 1/2 | 15.0 % | 0.346 | 8.4 % | 23.4 % |
| Weight 0.35 (the best single weight) | 13.7 % | 0.327 | 7.1 % | 23.3 % |
| Weight 1/4 | 13.5 % | 0.337 | 6.6 % | 23.2 % |
| Weight 1/10 | 13.4 % | 0.374 | 6.1 % | 23.1 % |
| By the visits of the move: 0.11, 0.26, 0.29, 0.32 after 1, 3, 7, 15 visits | 13.3 % | 0.330 | 6.0 % | 23.4 % |
| The same, the mean of the noise taken off the value first | 14.1 % | 0.345 | 5.7 % | 22.6 % |
| No search: the prior | 13.6 % | 0.412 | 6.1 % | 22.9 % |
| The reference itself | 0 | 0 | 8.8 % | 29.5 % |

The weight by the visits is signal² / (signal² + noise² after that many visits), with the
numbers of section 4 for open positions (signal 0.055). Over all 570 positions the order is the
same (weight 1: 0.411; a quarter: 0.187; by the visits: 0.183; the prior: 0.228).

- **The target of the run is worse than no target.** It is further from the reference than
  the prior is (0.74 against 0.41 lost; the difference is 0.33 ± 0.08). It has 15.8 % on the
  moves the search saw once, where the reference has 8.8 % and the prior 6.1 %. Training on it
  moves the policy towards moves that were looked at once and had a lucky value.
- **A quarter to a half is the right size**, with the least loss at 0.35 and a flat bottom
  (0.33 to 0.35 from a quarter to a half). It gains 0.08 ± 0.025 on the prior.
- **The weight by the visits does as well as the best single weight, not better** (0.007 ±
  0.006 against a quarter).
- **The gain is small.** With 64 simulations and these values, the target tells the policy
  about a fifth of what the reference would (0.08 of 0.41). That is the true size of the
  improvement step at present, and v0.2 assumed more.

**On the searches with a free royal.** The 961 full searches from the starts of section 5,
searched at the full value weight with less noise. The share of the target on the capture:

| Search | Royal taken | Prior on the capture | Target at weight 1 | 1/2 | 1/4 | 1/10 | By the visits |
| --- | --- | --- | --- | --- | --- | --- | --- |
| As in the run | 520 of 961 | 94 % | 60 % | 82 % | 92 % | 94 % | 92 % |
| The same, game open (581) | 192 | 95 % | 42 % | 76 % | 92 % | 95 % | 92 % |
| Noise 1/2 | 616 of 961 | 94 % | 62 % | 82 % | 92 % | 94 % | 91 % |
| The same, game open | 253 | 95 % | 44 % | 76 % | 92 % | 95 % | 91 % |
| Noise 1/4 | 660 of 961 | 94 % | 62 % | 81 % | 92 % | 94 % | 91 % |
| The same, game open | 284 | 95 % | 44 % | 74 % | 92 % | 95 % | 91 % |
| No noise (the search of a match) | 669 of 961 | 94 % | 61 % | 80 % | 91 % | 94 % | 91 % |
| The same, game open | 295 | 95 % | 42 % | 72 % | 91 % | 95 % | 90 % |

- **It is the weight of the target that does it, not the candidates:** 42 to 44 % at weight 1
  whatever the noise of the search.
- **Half the weight still takes 20 points off the prior here; a quarter takes 3.**
- **Here it is not mostly the noise; in this the measurement differs from your reading.** On the
  trace of these positions (section 3: 512 visits for each sampled move, 138 open positions)
  the target at weight 1 built from the values after 512 visits has 54 % on the capture, and
  built from the values the search has, 42 %. Of the 53 points below the prior, noise makes 12.
  The other 41 are the value's lasting preference for other moves, which no number of visits
  removes. A quarter of the weight leaves 92 % with either set of values.

So the lower weight for the target has two reasons that should be kept apart. In ordinary
positions it removes noise that the exponential would turn into a bias (the traces above). At
the free royal it limits what a wrong value can do to a right prior.

**The measurement gives a quarter for the target.** On the traces it is within 0.01 of the
best single weight, and at the free royal it is the largest of the weights I tried that leaves
the target at the prior. The weight by the visits is as good on both and needs a table; I would
keep the single number.

**One training experiment with it (my addition).** Iteration 1 again as planned, with the
policy loss on all rows and the target of its rows built at a quarter of the weight
(`probe.py retrain --target-weight 0.25`). The rows are those of the run, from the search with
full noise. Then the starts with a free royal, with the search of the run unchanged, next to
the networks of section 7:

| Network (from stage A, 4,000 steps on the window of iteration 1) | Prior on the capture (game open) | Free royal taken: full | fast |
| --- | --- | --- | --- |
| Stage A | 95.3 % | 54.1 % | 57.7 % |
| No policy loss on the self-play rows | 93.9 % | 55.7 % | 55.8 % |
| Policy loss, target at a quarter of the weight | 90.8 % | 52.2 % | 54.2 % |
| Policy loss, target at weight 1 (the run's own network) | 81.1 % | 48.1 % | 49.8 % |

The target at a quarter keeps two thirds of what the run's target lost: 4.5 points go, against
14.2. It does not keep all of it, and 1.4 points go even without any policy loss. This is one
iteration on the rows of a search with full noise, so I would not read more into the 4.5 than
that the number has to be watched (section 9).

## 9. The finalists in their own self-play, and T2 as two tripwires

**Reported in two parts from now on**, as you decided: positions the root decides by rule, and
positions the search decides. The scan of a record says which for every ply (a searched ply by
what the root did, an engine player's ply by the position), the digest counts both, the report
of an iteration and the log line show both, and the tripwire is on the second. This is in the
code and tested. `reference.json` has to be written again before the next start, so that it
has the baseline's number for the second part (`loop.py reference`, two minutes).

**What an iteration would count.** The starts of section 5 are positions the search of the run
had got itself into. For the tripwires I needed the free royals that come up in a setting's own
self-play. Five settings played the same 600 jobs of iteration 1 (about 335,000 plies each).
The two with the full value weight then played the other 1,153 jobs that no sample had used,
so that they have nearly a whole iteration each (1,753 of its 1,890 jobs without full games).
The move played is what T2 counts; the target, in the searches made in full, is what training
consumes.

| Search, in its own self-play | Plies | Free royals the search decided | Taken | Left a royal when it could keep all, per 100,000 plies | Winning capture taken | Mean regret, Pawns |
| --- | --- | --- | --- | --- | --- | --- |
| As the run did (iteration 1, all jobs) | 1,193,758 | 179 | 91 (51 %) | 109 | 70.1 % | 1.57 |
| **Noise 1/2**, full value weight (1,753 jobs) | 1,015,600 | 98 | 92 (94 %) | 36 | 88.5 % | 0.51 |
| **Noise 1/4**, full value weight (1,753 jobs) | 984,895 | 88 | 82 (93 %) | 25 | 92.8 % | 0.42 |
| **Noise 1/2, value weight 1/2** (600 jobs) | 339,880 | 30 | 29 (97 %) | 16 | 93.6 % | 0.33 |
| **Noise 1/4, value weight 1/2** (600 jobs) | 338,864 | 29 | 28 (97 %) | 14 | 95.6 % | 0.27 |
| The search of a match: no noise, every move in full (600 jobs) | 269,544 | 39 | 36 (92 %) | 26 | 94.9 % | 0.50 |

In the searches made in full, the mean share on the capture of the prior and of the policy
target built under each rule (`probe.py target --records`):

| Search, in its own self-play | Full searches that decided a free royal | Taken | Prior on the capture | Target at weight 1 | at 1/2 | at 1/4 | by the visits of the move |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Noise 1/2, full value weight | 18 | 16 | 92 % | 81 % | 81 % | 84 % | 83 % |
| of them with the game open | 2 | 0 | 94 % | 0 % | 0 % | 23 % | 18 % |
| Noise 1/4, full value weight | 22 | 20 | 92 % | 80 % | 85 % | 91 % | 91 % |
| of them with the game open | 8 | 6 | 93 % | 67 % | 75 % | 90 % | 89 % |
| Noise 1/2, value weight 1/2 | 6 | 6 | 91 % | 92 % | 92 % | 91 % | 92 % |
| Noise 1/4, value weight 1/2 | 10 | 10 | 90 % | 90 % | 90 % | 90 % | 90 % |
| The search of a match | 14 | 13 | 92 % | 85 % | 88 % | 91 % | 91 % |

- **The move played.** Less noise takes the search from 51 % to 93 or 94 %, which is where
  the search of a match is on its own positions (92 %). It cannot take it further, because what
  is left is the value (section 3). With half the value weight 97 %.
- **Every miss but one is in an open game.** Decided games: 63 of 64 and 63 of 63 for the two
  full-weight settings. Open games: 29 of 34 and 19 of 25.
- **Misses come together.** Six misses in four episodes for either full-weight setting.
- **Few rows reach training.** 18 and 22 full searches in 1,753 jobs, so 20 to 24 in an
  iteration, and two to eight of them with the game open.
- **The target.** At the full weight it is 11 or 12 points below the prior. At a quarter it is
  1 point below with a quarter of the noise, and 8 points below with half the noise. Those 8
  points are two searches, in positions the mover's value puts at −0.6 and −0.75: prior on the
  capture 0.94 and 0.95, target 0.00 at the full weight and at half, 0.17 and 0.30 at a
  quarter. A quarter of the noise has one search of the kind (0.89, and 0.69 at a quarter of
  the weight).
- **The other audits** follow the noise and the weight as in section 5. The samples of 600
  jobs and of 200 jobs (section 5) share 63 jobs and are not to be added.

**Tripwire on the move played (T2a).** *Where the search decides, a free royal is taken in
fewer than 90 % of the positions of an iteration, with at least 50 positions.*

- From the baseline: 138 of 138.
- From the search of a match: 82 of 82 in the matches of the exit test, where it was winning,
  and 36 of 39 (92 %) in its own self-play above.
- **Where the settings sit.** The full weight with less noise: 94 % and 93 %, on nearly an
  iteration each. That is above the limit and close to it. An iteration has 90 to 100 such
  positions; at a true rate of 93.5 % it counts enough misses to fire in 6 to 9 iterations of
  100 by chance, and somewhat more often because misses come several to an episode. Half the
  value weight: 97 % on 59 positions, where it would fire once in a thousand. The search of a
  match in self-play sits at 92 %.
- **The recommended setting sits at this limit, and I leave the limit.** It is what the
  baseline and the search of a match give, not what the setting gives. The consequence is
  plain: T2a will stop the run now and then, for a fault of the value that is real.
- The difference between 174 of 186 (the full weight) and 57 of 59 (half) is itself not
  certain on these samples (Fisher's test, p = 0.5).

**Tripwire on the target (T2b).** *Over the full searches of an iteration in which the search
decides a free royal, the mean share of the policy target on the capture is more than 10
points below the mean prior on it; with at least 20 such searches, the last iterations taken
together until there are 20.*

- The target is the one training uses, built with the weight training uses.
- An iteration has 20 to 24 such searches under these settings (iteration 1 had 41), most of
  them in decided games, where target and prior agree at any weight. The difference is made by
  the open ones.
- From one search to the next, prior less target varies by 0.09 at a quarter of the weight on
  the 961 starts of section 8, and by 0.14 in the 56 full searches of the two full-weight
  settings' own games above (standard deviation). Over 20 searches the mean is then known to 2
  or 3 points, and ten points is "clearly below".
- That spread is not even. In most searches target and prior agree; in a few the value is so
  far off that a quarter of the weight does not hold the target either (two of 18 with half the
  noise: prior 0.94 and 0.95, target 0.17 and 0.30). One such search moves the mean of 20 by
  4 points.
- Where the weights sit, on the starts of section 8 (all, and with the game open): the full
  weight 32 and 52 points below the prior, half 13 and 21, a quarter 2 and 4, by the visits 3
  and 5.
- In the settings' own games, with the target at a quarter of the weight: a quarter of the noise is 1 point
  below the prior on 22 searches, half the noise 8 points on 18, the half-weight settings 0 on 6 and on 10, the
  search of a match 0 on 14. With the target at the full weight, as the run built it: 12 points
  on 22 searches (it would fire) and 10 on 18.
- **Half the noise sits near this limit too** (8 points, two searches make them). I leave it at
  10.

**Next to them, a number without a limit: the prior on the capture at the 230 starts.** It
is the erosion itself, measured on fixed positions, and it costs seconds: 95 % in the network of
stage A, 81 % after the one iteration of the run, 91 % after the same iteration with the target
at a quarter (section 8). I propose to report it at every iteration.

**The exit test.** It passed a network whose self-play search spared a free royal every second
time. Two additions would have shown it:

1. The stop condition "the search takes free royals" counts the positions the search decides,
   and they are counted in a sample of self-play as well as in the matches.
2. The other audits of the exit test are taken on that sample of self-play too. Section 8 of
   the stage A report found the difference only afterwards.

## 10. Recommendation

**The search of self-play: the full value weight, Gumbel noise a quarter (`--gumbel 0.25`).
The policy target: built by the trainer with a quarter of the value weight. Matches: as they
are.**

**Why this search.**

- **The value weight stays**, because it wins games (section 6): against the baseline no game
  lost in 400 at the full weight with less noise, 10 at half, 23 at a quarter; head to head
  the lower weight scores 26 % and 16 %.
- **Less noise** repairs what the run and the stage A report (its section 8) showed. In its own
  self-play (985,000 plies) a quarter of the noise takes 92.8 % of the winning captures where
  the run took 70 %, leaves a royal 25 times in 100,000 plies in place of 109, and passes over
  a move with a prior above 0.9 in 4.7 % in place of 21.8 %. It takes the free royal in 93 %
  where the run took it in 51 %. Against the baseline it lost 4 royals by moves that could
  have kept them, where the present setting lost 55.
- **Exploration stays where there is something to explore** (section 5): in six or seven
  positions out of ten the prior is flat, and any noise spreads over it.
- **A quarter of the noise and not a half.** On nearly an iteration each, a quarter leaves a
  royal 25 times in 100,000 plies against 36, takes 92.8 % of the winning captures against
  88.5 %, has a regret of 0.42 Pawns against 0.51, and passes over a move with a prior above
  0.9 in 4.7 % against 7.1 %. The free royals (93 and 94 %) and the matches against the
  baseline (199 and 200 won of 200) do not separate them. The target at a quarter of the weight
  stays at the prior with a quarter of the noise (91 %) and falls to 84 % with half, on few
  searches. What half the noise explores in addition is small and in the wrong place: where
  the prior is flat (69 % of the full searches) both play outside its first 16 in 91 or 92 %;
  where the largest prior is above 0.05, half the noise does so in 4 to 10 % and a quarter in
  2 to 6 %. Endgame episodes reach a real result in 63 % with a quarter and 59 % with half.

**Why this target.**

- At the full weight the target is further from what the search would say with exact values
  than the prior is; at a quarter it is closer than the prior, and within 0.01 of the best
  single weight (section 8).
- At the free royal the target at a quarter keeps the capture, on the starts (92 % where the
  prior has 95 %, and 44 % at the full weight) and in the setting's own games (91 % where the
  prior has 92 %, and 80 % at the full weight).
- One iteration trained with it leaves the prior on the capture at 91 %, where the run's
  target left 81 %.
- It is a small change. The trainer already builds the target from the record; the row
  builder has the weight as an option (`target_scale`), off by default. The worker, the search
  and the records are not touched. The loop needs a setting for it.

**The rule for the target's weight.** At every strength checkpoint the noise is measured again
(`probe.py noise`, 16 minutes) and the table of section 8 is made from it (`probe.py target`,
seconds). The target takes the weight, of a quarter, a half and one, that loses the least
cross-entropy there, if with it the target stays within 10 points of the prior on the starts
with a free royal. This is your "the weight follows the noise", applied to the target.

**What this does not repair.**

- The fault of the value is still there, in positions unlike the baseline's (section 3). At
  the full weight every search meets it now and then: 93 % of the free royals in its own games,
  with the limit of T2a at 90 %. T2a would fire by chance in 6 to 9 iterations of 100
  (section 9).
- The step the search adds to the policy is small at present (section 8: a fifth of what exact
  values would give). More simulations for each candidate would enlarge it; I have not
  measured what they cost against what they bring.

**If T2a is to be held with room,** the setting is the same noise with half the value weight:
28 of 29 free royals taken in its own games (57 of 59 with half the noise counted in), 92 to
96 % on the starts of section 5. Its price is in section 6: 10 games lost of 400 against the
baseline, and 26 % head to head. I do not recommend it; I name it because it is the
alternative.

**What I do not recommend.**

- A quarter of the value weight in the search (my note of the night): section 6.
- The prior boost of the reserve table: as you say, the prior already has the capture first,
  with 93 to 95 %, and the search looks at it every time.
- Fewer candidates (section 5).
- Material in the leaf value, until its sum is corrected for the last royal (section 5).
- Training on with the target of the run (sections 7 and 8).

**Decisions for you.**

1. The search of self-play: a quarter of the noise at the full value weight (recommended);
   or half the noise at the full weight; or a quarter of the noise at half the weight, which
   holds T2a with room and loses games.
2. The policy target: a quarter of the value weight (recommended), or the weight by the visits
   of the move; and the rule at the checkpoints.
3. T2a at 90 % with at least 50 positions, knowing that the recommended setting sits at it;
   T2b at 10 points with at least 20 full searches.
4. The prior on the capture at the 230 starts, reported at every iteration, without a limit.
5. The two additions to the exit test (section 9).
6. The restart: from the network of stage A, a new series, the archive from the seed, the
   reference written again. Before it I would put into the loop the noise, the target's
   weight, T2b and the number of point 4, with tests. Then one throwaway iteration under the
   new settings (half an hour), then day 1 as it was planned; twelve iterations take about 19
   hours at the size they have.
7. The comparison of value targets on iterations 1 to 4 of the restart (section 11).

## 11. The comparison on the first records

The comparison of v0.2 (4.2 and 5) was planned on iterations 1 to 4. I ran it on iteration 1
alone, since the records are there (`compare.py`, 100 minutes): seven networks from the network
of stage A, 4,000 steps each, differing only in the value target or in the fate loss, scored on
a held-out record file (8,817 rows, 2,134 of them in episodes with a real result).

| Variant | AUC of the value up to 64 plies before the end | 65 to 256 | 257 to 1,024 | Calibration error | Policy loss | AUC of the royal head | AUC of the fate head |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Mixed root value, horizon 128 (the plan) | 1.000 | 0.999 | 1.000 | 0.055 | 4.830 | 0.908 | 0.889 |
| Mixed, horizon 32 | 1.000 | 0.999 | 1.000 | 0.050 | 4.830 | 0.909 | 0.889 |
| Mixed, horizon 512 | 1.000 | 0.999 | 1.000 | 0.059 | 4.829 | 0.906 | 0.889 |
| Value of the move played, horizon 128 | 1.000 | 0.999 | 1.000 | 0.056 | 4.829 | 0.908 | 0.889 |
| Value of the move played, horizon 32 | 1.000 | 0.999 | 1.000 | 0.051 | 4.829 | 0.909 | 0.888 |
| Value of the move played, horizon 512 | 1.000 | 0.999 | 1.000 | 0.060 | 4.830 | 0.907 | 0.889 |
| Mixed, horizon 128, with the fate loss | 1.000 | 0.999 | 1.000 | 0.057 | 4.832 | 0.916 | 0.897 |
| Material alone | 0.999 | 0.978 | 0.914 | | | | |

**It decides nothing.** The variants do not differ in the value at all, and the held-out file
is too easy: 2,134 rows with a real result, none more than 1,024 plies before the end. The only
differences are the ones the fate loss must produce (its own head, and the royal head with it) and a calibration
that is a little better with the shorter horizon. One iteration from a search with a fault is
not the material for this choice. It should be run as planned on iterations 1 to 4 of the
restart, with more than one file held out.

## 12. State of the run and of the code

- **The run is as it stopped.** `az/data/run1/iter/0001/` is complete: records, digest, rows,
  report, network. The archive (`iter/archive`) has taken iteration 1's positions. Nothing after
  iteration 1 exists. Everything of this report is under `az/data/run1/probe/` and
  `az/data/run1/compare/`.
- **New code**, all with tests, pushed:
  - `tk-az play --even-visits K --trace-q FILE`: the measurement of section 4. A measurement,
    not a search; off by default.
  - `tk-az play --b-match`: side b plays as in a match whatever the other options say
    (section 6).
  - The scan of a record says where the root decides a free royal by rule; the digest, the
    report and T2 use it (section 9). The limit in the code is 90 % with at least 50 positions.
  - `Losses.selfplay_policy`: the trainer without the policy loss on self-play rows
    (section 7). Not used by the loop.
  - `rows.selfplay_part(target_scale=...)`: the policy target with a value weight of its own
    (section 8). Not used by the loop.
  - `az/python/probe.py`: the probes of sections 2 to 9 (`free`, `noise`, `settings`, `match`,
    `target`, `threat`, `retrain`).
  - `TKAZ_BUILD` names another build folder, so that a changed worker can be tested next to a
    run.
- **Not built yet, waiting for your decision:** the noise and the target's weight as settings
  of the loop, T2b, and the prior on the capture at the fixed starts in the report of an
  iteration.
- **Not changed:** the search settings of the loop, the engine, the rules, the records' format.
- **Errors of mine on the way:**
  - The explanation of the cause in my first note on the stop (the value counts a royal under
    capture as lost already): withdrawn in section 3.
  - The recommendation of a quarter of the value weight for the search, in my notes of the
    night: made from the audits before the matches of section 6 were played, and wrong.
  - A T2 limit of 80 % in a later note: fitted to the setting I preferred. The limit is back at
    90 %.
  - The loop's loss weights could not be overridden one at a time, which stopped the second
    arm of section 7 at its start. Fixed and tested; the loop itself was not affected.
- Days 2 and 3 wait for your answer, as before. So does the restart.
