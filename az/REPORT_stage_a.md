# Stage A: report after the exit test

2026-12-09. Method: [`docs/az_training_v0.2.md`](../docs/az_training_v0.2.md), section 2. Run
directory: `az/data/run1/` (not in the repository). One GPU (GPU 0) throughout.

## Summary

- Every stop condition of the exit test is passed, by a wide margin. The search with 64
  simulations scores 98.75 % against its own policy and 99.5 % against the baseline player,
  without a loss in 400 games.
- The policy alone scores 6.25 % against the baseline. The copy is imperfect, and the search
  repairs it and goes beyond the player it was copied from.
- The baseline is therefore no yardstick for the search any more: 198 wins, 2 games without a
  winner, no loss. Section 6 proposes what to measure in its place.
- Five points where I chose or changed something are listed in section 5.

## 1. The games

200,000 games of the baseline player against itself, from the initial position, by the rules
alone, limit 10,000 plies. 20 parts of 10,000 games; 10 hours 15 minutes on 56 threads.

| | |
| --- | --- |
| Mean length, median | 2,456 plies, 2,240 |
| Ended by royal capture | 195,364 (97.7 %) |
| Ended at the move limit | 4,609 (2.3 %) |
| Ended by repetition | 27 |
| Sente wins, Gote wins | 48.6 %, 49.1 % |
| First royal falls at (median) | ply 1,246 |
| Endgame, from the first royal's fall (median) | 564 plies |
| Endgames shorter than 32 plies | 12.9 % |
| Median plies since the last capture or promotion | 5 |

The first part (10,000 games) is held out. The rows: 32 positions of every game, 6,079,241 for
training and 319,961 held out.

**The classes of E starts**, a game drawn first and then one of its endgame positions:
22.6, 18.7, 29.0, 25.3 and 4.4 % (on the 5,000 games of the proposal: 23.0, 18.7, 28.6, 25.3,
4.5 %). The code and v0.2 carry the new numbers.

**Material as a predictor of the result**, on these games (every 64th ply, 7 million plies):

| Plies before the end | up to 64 | up to 256 | up to 1,024 | more | all |
| --- | --- | --- | --- | --- | --- |
| AUC of material | 0.986 | 0.960 | 0.867 | 0.690 | 0.793 |

This is with every royal at its ordinary value; see section 5, point 1.

## 2. The learning curve

Runs of 20 minutes (about 2 million rows trained, cosine schedule), scored on the held-out games.

| Games | Policy loss | Value loss | AUC of value against results | First choice is a best move |
| --- | --- | --- | --- | --- |
| 25,000 | 5.084 | 0.480 | 0.873 | 64.5 % |
| 50,000 | 5.079 | 0.475 | 0.875 | 63.4 % |
| 100,000 | 5.075 | 0.473 | 0.876 | 62.3 % |

The value loss of the constant guess is 0.792, the AUC of material on the same rows 0.810. At
equal training time more games still help both heads a little, so all games were used. The
policy loss is against the smoothed target (ε = 0.1), which has a high floor; "first choice"
is the share of positions in which the move with the highest prior is one of the baseline's
best moves.

**Piece fate** (is the piece on a square captured within 16 plies; weight 0.1), 100,000 games,
20 minutes, three seeds each:

| | Without | With |
| --- | --- | --- |
| Policy loss | 5.075, 5.110, 5.088 | 5.062, 5.062, 5.068 |
| First choice is a best move | 62.3, 58.2, 64.0 % | 67.2, 66.7, 66.8 % |
| Value loss | 0.473, 0.473, 0.474 | 0.473, 0.475, 0.474 |
| Royal captured within 16 plies, AUC (mover's royal) | 0.852, 0.852, 0.857 | 0.863, 0.866, 0.860 |
| Fate AUC | – | 0.90, 0.90, 0.90 |

Every run with the target is better on the policy than every run without it, and the spread
between seeds is smaller. The value does not change.

## 3. The pre-training

Trunk R, size S (1.11 million parameters), batch 256, AdamW, learning rate 1e-3 with the plateau
rule, fate weight 0.1. 190,000 games. Held-out loss every 20 minutes of training.

| Minutes | Held-out loss | Policy | Value | First choice | In sharp positions | AUC of value |
| --- | --- | --- | --- | --- | --- | --- |
| 20 | 5.604 | 5.078 | 0.482 | 71.7 % | 87.7 % | 0.874 |
| 60 | 5.557 | 5.040 | 0.474 | 70.4 % | 90.4 % | 0.876 |
| 120 | 5.528 | 5.017 | 0.469 | 76.1 % | 91.1 % | 0.879 |
| 180 | 5.534 | 5.018 | 0.474 | 69.2 % | 90.5 % | 0.878 |
| 200 (learning rate 3.3e-4) | 5.502 | 4.992 | 0.468 | 81.8 % | 92.9 % | 0.880 |
| 220 | 5.497 | 4.990 | 0.466 | 81.9 % | 92.9 % | 0.880 |
| 240 | 5.496 | 4.988 | 0.466 | 83.0 % | 93.2 % | 0.880 |

The held-out loss is policy + value + 0.5 royal. 101,270 steps, 25.9 million rows, 4.3 passes
over the data. The run ended at the limit of four hours, not by the plateau rule: the learning
rate had been divided once, and the loss was still falling by 0.001 to 0.005 per 20 minutes.
The last checkpoint is the best and is the result.

On the held-out games at the end:

| Plies before the end | up to 64 | up to 256 | up to 1,024 | more | all |
| --- | --- | --- | --- | --- | --- |
| AUC of the value | 0.982 | 0.963 | 0.922 | 0.787 | 0.880 |
| AUC of material | 0.981 | 0.942 | 0.844 | 0.705 | 0.810 |

The value is calibrated on these games: of the positions it values at 0.15, 0.35, 0.55, 0.75 and
0.97 for the mover, the mover gets 0.16, 0.38, 0.57, 0.76 and 0.97 of the points. Royal captured
within 16 plies: AUC 0.90 for either side's royal; within 64 plies 0.86 and 0.85. Fate AUC 0.91.

## 4. The exit test

200 games per match, on 100 openings (24 plies of baseline play) with both colours, by the rules
alone, limit 10,000 plies, no noise, 64 simulations on every move of the search. The five
matches ran together on one server: 99 minutes, 26.3 million evaluations.

| Match | Won | No winner | Lost | Score | Stop if | |
| --- | --- | --- | --- | --- | --- | --- |
| Search against the policy alone | 195 | 5 | 0 | 98.75 % | below 55 % | passed |
| Policy alone against the baseline | 12 | 1 | 187 | 6.25 % | reported | |
| Search against the baseline | 198 | 2 | 0 | 99.5 % | below 25 % | passed |
| Search against `random` | 200 | 0 | 0 | 100 % | below 90 % | passed |
| Search against `avoid` | 200 | 0 | 0 | 100 % | below 90 % | passed |

The score against the policy is far from 50 %, so no second 200 games were played. The games
without a winner all ended at the move limit, but for one perpetual check in the second match.
Mean length of the games won by the search: 1,824 plies against the policy, 1,586 against the
baseline (the baseline against itself: 2,456), 81 against `random`, 210 against `avoid`.

**The audits**, on the games of the first two matches:

| | Search | Policy alone (first match) | Policy alone (second match) | Baseline (second match) |
| --- | --- | --- | --- | --- |
| Positions with a free royal | 223 | 0 | 14 | 231 |
| Free royal taken | 100 % | – | 100 % | 100 % |
| Left a royal to be taken when it could keep all, per 100,000 plies | 3.5 | 18.7 | 20.9 | 0 |
| Winning capture taken | 97.1 % | 96.3 % | 96.4 % | 99.9 % |
| Mean regret by the baseline's score, in Pawns | 0.19 | 0.21 | 0.27 | 0.01 |
| Moves a Pawn or more below the baseline's best | 1.9 % | 1.5 % | 2.4 % | 0.04 % |

The regret is measured by the baseline's own score, so the baseline is near zero by
construction, and a search that sees further will differ from it on purpose. What the table
shows about the policy alone: it leaves a royal to be taken, when it could have kept all, about
once in 5,000 of its moves, which is once in five games, against a player that always takes
it. The search does it a sixth as often. In the first match the policy never had a royal to
take for free.

**The value against real results** in these games. In the first match the AUC is 1.00 in every
class for the value and for material: the search is ahead in material early and stays ahead,
so this match does not test the value. In the second match (policy alone against the baseline)
the value is slightly below material up to 1,024 plies before the end (0.983 against 0.990,
0.965 against 0.977, 0.933 against 0.947) and above it further out (0.902 against 0.846). The
calibration there is off in one direction: positions the network values at 0.75 to 0.95 for the
policy player are won by it 17 to 28 % of the time. The value was learnt on games in which both
sides play alike, and here the side to move is the one that blunders. Self-play will correct
this for its own play; it is a reminder that the value is a value "under the players who made
the data".

## 5. What I chose or changed

1. **The material predictor.** As first written it summed the baseline's piece values, which
   count a side's last royal at ten times a royal's ordinary value. The side that has lost a
   royal then looks 3,300 ahead, and material predicts the wrong side: AUC 0.25 up to 64 plies
   before the end. Every royal now counts at its ordinary value. The line to beat is strong:
   0.986 in the nearest class. T8 as agreed (the value below material in that class, five
   iterations in a row) is a much higher bar than v0.2 made it look: on the held-out baseline
   games the value is level with material there (0.982 against 0.981), and in the exit test's
   second match it is just below (0.983 against 0.990). I left T8 as agreed.
2. **Piece fate is on** (weight 0.1) in the pre-training, on the evidence of section 2, and I
   keep it on in stage B for day 1 because the network was trained with it. v0.2 calls it a
   candidate to be decided on the first self-play records; that test is still made after
   iteration 4. The weight is one line in `config.json`.
3. **The held-out loss that sets the length of stage A leaves out the fate loss**, so that runs
   with and without it are stopped by the same number.
4. **The held-out games are the first 10,000**, not the last, so that the learning curve could
   be measured while the games were played.
5. **The pre-training stopped at four hours** while still improving slowly (section 3).

## 6. The baseline is no longer a yardstick for the search

v0.2 has three uses of the baseline: the policy alone against it at every iteration, the full
match once a day, and T6 on both. The policy alone has all its room ahead of it (6 %). The full
match is at 99.5 % before any self-play and can show a collapse but no progress.

For the first strength checkpoint I will play the 200 games against the baseline as agreed, and
add a match of the search with the network of iteration 12 against the search with the network
of stage A, on the same openings. That is the measure that can show whether a day of self-play
made the agent stronger. For days 2 and 3 I propose it as the daily match, with the baseline
match kept as a check against collapse.

## 7. The baseline's own numbers for the tripwires

1.19 million plies of baseline episodes from the first archive (20,000 games; 160,000 M entries
and 152,945 E entries), with the mix, the horizons and the options of self-play, digested by
the code that digests self-play.

| Episodes | Number | Mean plies | End with a real result | Without any capture or promotion |
| --- | --- | --- | --- | --- |
| O | 98 | 507 | 5.1 % | 0 % |
| M | 521 | 484 | 12.7 % | 0 % |
| E | 1,667 | 471 | 75.3 % | 1.9 % |
| Full games | 41 | 2,571 | 92.7 % | 0 % |

| Tripwire | Baseline | Fires |
| --- | --- | --- |
| T2: free royal taken | 100 % of 1,504 | below 95 % |
| T4: E episodes from starts within 512 plies of the royal's fall that end with a real result | 78.7 % of 1,167 | below 39.4 % |
| T5: median plies since the last capture or promotion | 6 | above 12 |
| T7: episodes without any capture or promotion | M 0 %, E 1.9 % | M above 5 %, E above 6.9 % |

No E episode of the baseline ended at bare royals. Winning capture taken: 99.8 %.

## 8. The two throwaway iterations

Added after the exit test. Both ran the whole loop on the pre-trained network: plan, self-play
next to the match of the policy alone, digest, rows, archive, scores, drift, training,
tripwires. One error came out and is fixed (the report of T2 read the baseline's number from
the wrong place). Their rows and networks are not used.

| | 1 | 2 |
| --- | --- | --- |
| Plies | 119,808 | 286,951 |
| Games in flight | 12 threads of 12 | 32 threads of 16 |
| Plies per second | 111 | 181 |
| Evaluations per second | 2,556 | 4,141 |
| E episodes that end with a real result (baseline: 75.3 %) | 62.5 % | 62.5 % |
| T4 (baseline: 78.7 %; fires below 39.4 %) | 67.4 % of 92 | 67.8 % of 199 |
| Free royal taken (T2 fires below 95 %) | 94.0 % of 100 | 96.0 % of 250 |
| Value loss on unseen rows, and the constant guess | 0.337, 0.826 | 0.322, 0.828 |
| AUC up to 64 plies before the end, value and material | 0.998, 0.990 | 0.998, 0.995 |
| Sampled root moves outside the prior's first 16 | 83.8 % | 82.2 % |
| Improved policy outside the prior's first 16 | 65.1 % | 63.2 % |
| Root test: moves removed | 0.18 % | 0.25 % |

**Games in flight.** I had planned about 144 games in flight, because with 512 a full game of
6,000 plies seemed to take hours. That was wrong: when the job list is empty the batches get
small and the games still running get fast. 32 threads of 16 games give the planned 181 plies a
second, and day 1 uses them.

**T2** fired in the first iteration (94 of 100; the six misses are in two endgame episodes) and
not in the second (240 of 250). These iterations were not armed. On day 1 it is.

**Self-play plays much worse than the same network in a match.** This is the finding of these
iterations, and no tripwire is defined on it.

| | Search in a match | Policy alone in a match | Self-play, throwaway 1 | Self-play, throwaway 2 |
| --- | --- | --- | --- | --- |
| Left a royal to be taken when it could keep all, per 100,000 plies | 3.5 | 19 to 21 | 127 | 90 |
| Winning capture taken | 97.1 % | 96.3 % | 70.0 % | 72.5 % |
| Mean regret by the baseline's score, in Pawns | 0.19 | 0.21 to 0.27 | 1.68 | 1.44 |

In a match the 16 candidates of a search are the 16 moves with the highest prior. In self-play
they are drawn with Gumbel noise, and the prior is flat in most positions: in 77 % of the
positions searched in full no move has a prior above 0.3, and the first 16 moves hold 5.6 % of
the prior in the median. That is what the baseline's play looks like: in a quiet position
hundreds of moves tie for its best score, and the target of stage A spreads evenly over them.
So 13 of the 16 candidates are moves from far down the list. Each gets a few visits, and the
final choice adds (50 + visits) times the value to the logit, so a candidate whose value came
out 0.04 higher than that of the prior's first move is played. The value is not that exact
after a few visits. On the plies searched in full of throwaway 1:

- the move played is the prior's first move in 16 % of the positions and outside its first 16
  in 66 %;
- where the prior is sharp (a move above 0.9; 4 % of the positions), that move is played in
  81 %, and the mean regret there is 8.5 Pawns;
- of the winning captures 32 % are not played; the move played instead is at rank 241 of the
  prior in the median, and the search valued it 0.10 above the position.

By the one measure here that does not depend on the baseline's judgement, leaving a royal to be
taken, self-play is four to six times worse than the policy alone. The plies searched in full
(16 candidates, 64 simulations) are no better than the fast ones.

I have not changed anything: the candidates, the noise and the weight of the value are the
design's (v0.3). Day 1 will show whether training on these games sharpens the policy and brings
the numbers down by itself; the report of every iteration has them. If it does not, the
settings to look at are the noise (`--gumbel`), the weight of the value (`--c-visit`), and
drawing the candidates from the prior's leading moves only.

## 9. Next

As instructed: two throwaway iterations of 100,000 plies, in which the number of games in
flight is tuned, then day 1 of stage B: 12 iterations and the first strength checkpoint. The
loop stops at any tripwire. I stop after day 1 and report; days 2 and 3 wait for your answer.
