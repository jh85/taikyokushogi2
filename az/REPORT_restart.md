# Taikyoku Shogi AlphaZero: the restart of stage B

2026-12-10. Follows [`REPORT_day1.md`](REPORT_day1.md). The method is
[`docs/az_training_v0.3.md`](../docs/az_training_v0.3.md).

This report is written in parts. Section 1 was written before the restart, when the test of the
inputs was finished. The sections after it are added when day 1 of the restart has ended.

## 1. The network's material inputs: tested, and kept as they are

**Result.** With every royal at its ordinary value in the four sums, a network is no better at
the free royal and equal on the main held-out measures. On two smaller measures it is slightly
worse, beyond the spread between seeds. By the rule set for this test the inputs stay as they
are, and the restart goes on with the network of stage A. Nothing was pre-trained again.

### 1.1 What was tested

Four of the 26 global inputs sum piece values: the material of each side and the value of its
pieces under capture. They count a side's last royal at 3,672 and a royal with a partner at 367,
so the material of a side rises when it loses one of two royals, and with one royal the input
hardly moves with the rest of the army.

Six networks were trained alike on the rows of stage A: 100,000 games, piece fate at weight 0.1,
7,300 steps of 256 rows (the 20 minutes of the learning curve, as a number of steps so that the
runs are equal). Three seeds read the inputs as they are, three read the four sums with every
royal at 367. The planes were not changed. A pair with the same seed starts from the same
weights and sees the same rows in the same order.

**How the corrected sums are built** is my choice, and it can be undone. The encoder was not
changed. A network with `royal_sums = "flat"` in its configuration computes the four numbers
itself in its first layer, from the square tokens and the two threat planes, and puts them in
place of the four the encoder sent. The worker, the frames, the records and the rows are the
same for both kinds, and a checkpoint says which kind it is, so a network cannot be trained with
one kind of input and played with the other. With the value of a last royal, the same code gives
the encoder's four numbers exactly (6,000 positions, difference 0), and the reference encoder
computes the corrected sums a second time for the test. The option is off by default.

### 1.2 The held-out measures

Held out: the games of stage A that no network was trained on. "As they are (earlier)" are the
three networks of the learning curve of stage A, which ran for 20 minutes and stopped at 7,226 to
7,312 steps; they show the spread a second time.

| Measure | As they are, seeds 1 to 3 | As they are (earlier) | Every royal at 367, seeds 1 to 3 | Difference of the means | Spread between seeds |
| --- | --- | --- | --- | --- | --- |
| Policy loss | 5.0636, 5.0653, 5.0658 | 5.0622, 5.0619, 5.0680 | 5.0629, 5.0648, 5.0670 | 0.0000 | 0.0016 |
| Value loss | 0.4740, 0.4745, 0.4746 | 0.4734, 0.4746, 0.4737 | 0.4740, 0.4746, 0.4745 | 0.0000 | 0.0003 |
| Royal loss | 0.0879, 0.0881, 0.0875 | 0.0879, 0.0875, 0.0876 | 0.0883, 0.0873, 0.0879 | 0.0000 | 0.0004 |
| First choice is a best move | 66.4, 66.6, 67.2 % | 67.2, 66.7, 66.8 % | 65.1, 66.0, 67.4 % | −0.5 points | 0.9 points |
| The same, where the best moves are few | 88.0, 88.4, 88.7 % | 89.0, 88.3, 88.2 % | 88.5, 88.5, 88.5 % | +0.1 points | 0.3 points |
| **Policy's share on the best moves, where they are few** | 68.46, 68.50, 68.51 % | 68.79, 68.52, 68.41 % | 68.38, 68.30, 68.24 % | **−0.19 points** | 0.05 points |
| AUC of the value against results, all positions | 0.8754, 0.8751, 0.8754 | 0.8758, 0.8753, 0.8754 | 0.8749, 0.8757, 0.8753 | 0.0000 | 0.0003 |
| **Up to 64 plies before the end** | 0.9802, 0.9796, 0.9802 | 0.9804, 0.9794, 0.9805 | 0.9794, 0.9793, 0.9792 | **−0.0007** | 0.0003 |
| 65 to 256 plies | 0.9596, 0.9584, 0.9593 | | 0.9582, 0.9591, 0.9594 | −0.0002 | 0.0006 |
| 257 to 1,024 plies | 0.9188, 0.9183, 0.9188 | | 0.9182, 0.9186, 0.9186 | −0.0001 | 0.0003 |
| More than 1,024 plies | 0.7802, 0.7809, 0.7804 | 0.7818, 0.7815, 0.7799 | 0.7808, 0.7817, 0.7807 | +0.0005 | 0.0005 |
| Royal captured within 16 plies, AUC: mover's, opponent's | 0.857, 0.862, 0.865; 0.867, 0.865, 0.871 | | 0.861, 0.864, 0.861; 0.862, 0.871, 0.868 | +0.001; −0.001 | 0.003; 0.004 |
| Within 64 plies | 0.834, 0.830, 0.837; 0.828, 0.826, 0.830 | | 0.835, 0.835, 0.834; 0.820, 0.832, 0.828 | +0.001; −0.001 | 0.003; 0.005 |
| Fate AUC | 0.9007, 0.8982, 0.9000 | | 0.8993, 0.8994, 0.9002 | 0.0000 | 0.0010 |

The spread is the standard deviation between seeds, pooled over the two kinds of the new runs.

- On the four main measures (policy loss, value loss, royal loss, AUC of the value) the two
  kinds are the same to the fourth decimal.
- Two measures are worse with the corrected sums, and in both every one of the three networks
  is at or below every one of the six networks with the inputs as they are: the policy's share
  on the best moves where they are few (0.2 points), and the AUC of the value in the last 64
  plies of a game (0.0007). Both are small. With 18 measures one such separation in some
  direction is not rare by chance; two in the same direction and none in the other is more
  than I can put down to chance.
- A reading of why, not tested: near the end of a game the value of a last royal in these sums
  is one more signal that a side is down to its last royal, or that this royal is under capture.
  The one-hots say the same, but the network of 7,300 steps uses both.

### 1.3 At the free royal

The 230 positions with a free royal that the search of the first run decided, traced as in
section 3 of the report of day 1: the 16 moves that self-play samples, each searched alone. The
138 open positions are the same for every network (those the network of stage A holds open), so
the rows can be compared. "Above the capture": the share of the other sampled moves whose value
is higher than the capture's.

| Network | Prior on the capture | After 1 visit: the others' median value less the capture's | Above the capture | After 512 visits: the median | The best other move less the capture | Above the capture | The capture has the best value |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Stage A, 4 hours (inputs as they are) | 95 % | | 69 % | | | 66 % | 22 % |
| As they are, seed 1 | 88 % | +0.100 | 70 % | +0.033 | +0.156 | 67 % | 21 % |
| seed 2 | 87 % | +0.006 | 59 % | +0.038 | +0.156 | 69 % | 21 % |
| seed 3 | 86 % | −0.024 | 46 % | +0.010 | +0.095 | 60 % | 27 % |
| Every royal at 367, seed 1 | 87 % | +0.064 | 64 % | +0.021 | +0.118 | 65 % | 22 % |
| seed 2 | 86 % | +0.012 | 62 % | +0.071 | +0.196 | 74 % | 20 % |
| seed 3 | 86 % | −0.051 | 37 % | +0.005 | +0.100 | 58 % | 26 % |
| Mean, as they are | 87 % | +0.027 | 58 % | +0.027 | +0.136 | 65 % | 23 % |
| Mean, every royal at 367 | 86 % | +0.008 | 54 % | +0.032 | +0.138 | 66 % | 23 % |

In the 92 decided positions the others are above the capture after 512 visits in 38, 25 and
17 % (as they are) and in 26, 33 and 16 % (every royal at 367).

- **The fault is there with both kinds of input, and as large.** After 512 visits two in three
  of the other moves are valued above the capture of a free royal, and the capture has the best
  value in under a quarter of the positions.
- The seeds differ more than the inputs do. Seed 3 is the best network of either kind, and
  after one visit it values the capture above the median of the other moves.
- So the guess that the inputs' treatment of the last royal causes the wrong value at the free
  royal is not confirmed. The cause is still open.

### 1.4 Where the run's positions lie, by the 26 global inputs

The table asked for whatever the test showed. The run's positions are those reached from the 230
starts: after the capture of the free royal, and after each of the other sampled moves. The
baseline's positions are those of the same four classes in its games (16 files of stage A).
A class is named by the royals of the side to move against the other side's. Each cell: mean in
the run's positions, mean in the baseline's, and the baseline's standard deviation in brackets.
Bold: the run's mean is more than one such deviation away. Inputs that are the same by the
definition of a class, or zero everywhere, are left out; the whole table, also with the corrected
sums, is in `az/data/run1/probe/globals.out` (`probe.py globals`).

| Input (as the encoder sends it) | After the capture: one royal each (run 194, baseline 861) | After the capture: one against two (75; 2,847) | After another move: two against one, a royal under capture (2,068; 1,852) | After another move: two each, a royal under capture (894; 2,014) |
| --- | --- | --- | --- | --- |
| The mover's last royal is under capture | 0.25, 0.61 (0.49) | 0.36, 0.72 (0.45) | | |
| Two royals of the mover under capture | | | 0.12, 0.09 (0.29) | 0.06, 0.25 (0.43) |
| Plies since the last capture or promotion (log) | 0, 0 | 0, 0 | 0.222, 0.131 (0.165) | **0.181, 0.050 (0.100)** |
| Ply (log) | 0.807, 0.780 (0.057) | 0.790, 0.719 (0.085) | 0.809, 0.774 (0.062) | **0.788, 0.583 (0.171)** |
| Material of the mover (log) | 0.743, 0.747 (0.005) | **0.744, 0.751 (0.007)** | 0.607, 0.625 (0.021) | **0.611, 0.662 (0.027)** |
| Material of the opponent (log) | 0.746, 0.749 (0.005) | **0.626, 0.649 (0.019)** | 0.746, 0.748 (0.005) | **0.627, 0.667 (0.023)** |
| Pieces of the mover / 402 | 0.087, 0.215 (0.211) | **0.101, 0.405 (0.267)** | 0.084, 0.245 (0.220) | **0.109, 0.659 (0.292)** |
| Pieces of the opponent / 402 | 0.175, 0.277 (0.190) | **0.219, 0.475 (0.215)** | 0.173, 0.258 (0.216) | **0.232, 0.689 (0.263)** |
| Value of the mover's pieces under capture (log) | **0.294, 0.552 (0.256)** | **0.417, 0.625 (0.202)** | 0.543, 0.546 (0.020) | 0.541, 0.570 (0.029) |
| Value of the opponent's pieces under capture (log) | 0.136, 0.289 (0.158) | **0.159, 0.361 (0.119)** | 0.144, 0.239 (0.163) | **0.180, 0.378 (0.110)** |
| Legal moves of the mover (log) | 0.586, 0.668 (0.123) | **0.608, 0.702 (0.089)** | **0.596, 0.702 (0.092)** | **0.622, 0.714 (0.050)** |
| Legal moves of the opponent (log) | 0.705, 0.742 (0.067) | 0.749, 0.762 (0.042) | 0.713, 0.721 (0.079) | 0.748, 0.743 (0.046) |

What it shows:

1. **The run's positions have far fewer pieces.** The side to move has 34 to 44 pieces where the
   baseline's positions of the same class have 86 to 265, the other side 70 to 93 against 104
   to 277. With two royals on the other side this is more than one deviation from the baseline's
   mean; with one it is inside the baseline's wide spread but at its low end. The run started
   from archived endgames and played on from them; the baseline loses its royals with most of
   the army still on the board.
2. **After the capture, the side that lost a royal is seldom in immediate danger in the run's
   positions.** Its last royal is under capture in 25 % and 36 % of them, against 61 % and 72 %
   of the baseline's. In the baseline's games a royal usually falls in an attack that goes on;
   in the run's positions the royal was simply left to be taken. The value of the mover's
   pieces under capture is lower for the same reason.
3. Fewer legal moves on the side to move in every class, and in the class with two royals each
   a much later ply and more plies since the last capture.
4. The compression of the material input with one royal is there as described: mean 0.743 to
   0.751 with a deviation of 0.005 to 0.007. With the corrected sums it is 0.555 to 0.602 with
   a deviation of 0.03. The test of 1.3 says the network does not need the difference.

Points 1 and 2 fit the finding of the report of day 1 that the value is wrong in positions unlike
the baseline's: a thin board in which a royal can be taken and nothing follows. They do not say
which of the differences the value reacts to. That needs positions in which one of them is
changed at a time, and it has not been done.

### 1.5 The decision

The rule was: adopt the corrected inputs if they are not worse on the held-out measures beyond
the spread between seeds; otherwise keep the inputs, say so, and go on with the network of stage
A.

They are worse on two measures beyond that spread, by small amounts, and better on none; and
they do not help where the help was looked for. **The inputs stay as they are.** The design
stays at v0.3 and the reference encoder's frame is unchanged. The option remains in the code,
tested, in case the question comes back.

One thing in the reading of the rule is mine. On the four main measures there is no difference
at all, and a reader who counts only those would say "not worse" and adopt. I counted all
measures of the held-out report. Had the corrected inputs shown any gain at the free royal I
would have put the two readings to you instead of deciding. Adopting would also have cost four
hours of pre-training and the measurements of the first report over again on a new network, for
no measured gain.

## 2. Before day 1: the exit test, the weight of the target, the throwaway iteration

Written on 2026-12-10 at the start of day 1.

### 2.1 The extended exit test

The network is that of stage A. Its four matches are those of the first exit test, taken over
and not played again: the same network, and a match has no noise and its own settings, which
did not change. What is new is counted on their records and on a sample of self-play under the
settings of the restart (Gumbel noise 1/4, full value weight): 1,157 episodes from the first
archive, 697,782 plies.

| | Result | Stop if |
| --- | --- | --- |
| Search against the policy alone | 98.8 % of 200 | below 55 % |
| Search against the baseline | 99.5 % of 200 | below 25 % |
| Search against the two random players | 100 %, 100 % | below 90 % |
| Free royals the search decides, in the two matches of the search | 82 of 82 taken | fewer than 80 %, with at least 50 |
| The same in the sample of self-play | 60 of 64 taken (93.8 %) | the same |

**Every stop condition is passed.**

| The sample of self-play | All plies | Searched in full | Searched fast | The baseline's reference |
| --- | --- | --- | --- | --- |
| Plies | 697,782 | 174,215 | 523,567 | 1,191,678 |
| Free royal: decided by rule, taken | 527, all | | | 1,366, all |
| Free royal: decided by the search, taken | 60 of 64 | 17 of 17 | 43 of 47 | 138 of 138 |
| A royal left when all could be kept, per 100,000 plies | 16.8 | 29.8 | 12.4 | 0.5 |
| Winning capture taken | 92.9 % | 90.7 % | 93.7 % | 99.8 % |
| Mean regret, Pawns | 0.39 | 0.42 | 0.38 | 0.008 |

The four misses are in three episodes (2, 1, 1), all in fast searches. In the 17 full searches
the prior had 89.3 % on the capture and the policy target 89.4 %. E episodes ended with a real
result in 64.4 % (765 episodes). The network's prior on the capture at the 230 fixed starts:
93.7 %, in the 138 open ones 95.2 %. This is the number the iterations report from here on.

### 2.2 The weight of the policy target by the rule

`probe.py weight` on the network of stage A, with 600 positions of the sample above. It is the
command the strength checkpoint will run.

| Weight of the target | Cross-entropy lost on the traces (the prior: 0.378) | Target on the capture at the fixed starts (prior 93.9 %) | Below the prior |
| --- | --- | --- | --- |
| 1/4 | 0.319 | 91.7 % | 2.2 points |
| 1/2 | 0.326 | 81.0 % | 13.0 points |
| 1 | 0.644 | 62.2 % | 31.8 points |

**The rule gives 1/4**, the weight day 1 starts with. Only 1/4 stays within 10 points of the
prior at the starts, and it also loses least. The noise of a value in open positions is as in
the first report: 0.149 after one visit and 0.071 after 15, against a spread of 0.048 among the
moves of a position after 512 visits.

### 2.3 The throwaway iteration, and what it says about T2a

One iteration of 155,830 plies and 500 steps, unarmed, in a series of its own. Every step of
the changed loop ran. Two of its numbers:

- The prior on the capture at the fixed starts went from 93.7 % to 92.5 % (open: 95.2 % to
  94.2 %) in the 500 steps.
- **The search took 6 of the 16 free royals it decided.** Ten misses in three episodes: 2, 4
  and 4. All four full searches among them passed over the capture; the prior had 96 % on it
  and the target at a quarter kept 90 %.

Sixteen positions are too few for T2a (it needs 50), and the iteration was unarmed. But it is
the same network and the same settings as the sample of 2.1, and it changes what I told you
about T2a:

| Samples of this setting on the network of stage A | Plies | Free royals the search decided | Taken | Episodes with a miss, and the misses in them |
| --- | --- | --- | --- | --- |
| Before the restart (report of day 1, section 9) | 985,000 | 88 | 82 | 4: six misses |
| The exit test | 698,000 | 64 | 60 | 3: 2, 1, 1 |
| The throwaway iteration | 156,000 | 16 | 6 | 3: 2, 4, 4 |
| Together | 1,839,000 | 168 | 148 (88.1 %) | 10 |

- By episodes, three with a miss in 156,000 plies where the other two samples have 0.4 per
  100,000: that happens by chance about once in 40. I found no difference between the samples
  other than their seeds and their size; the loop and the exit test call the same code with
  the same options.
- The pooling of T2a was designed on 93.2 % with runs of 1 to 3 misses. If the throwaway is
  the chance it may be, that still holds (the 90 % on 800 positions fires by chance in 1 to 2
  evaluations of 100 with the longer runs counted in, the 80 % line in 0.5 iterations of 100).
- If the true rate is what all samples together say, 88 to 90 %, the search is at the limit
  and not above it. Then the pooled line stops day 1 at about the ninth iteration in half the
  cases or more, and the 80 % line stops some iteration of the twelve in four cases of ten.
- I did not move the limit. You set it at 90 % knowing the search sits near it, and a stop
  there is the tripwire doing what it is for. Day 1 started with the tripwires as agreed.

## 3. Day 1 of the restart: stopped at T2a in the second iteration

2026-12-10, 17:32 to 20:34. Series `iter2`, armed, 1/4 noise, the target at 1/4.

| | Iteration 1 | Iteration 2 |
| --- | --- | --- |
| Network that played | stage A | after iteration 1 |
| Plies | 1,215,004 | 981,908 |
| Free royals decided by rule, all taken | 839 | 641 |
| **Free royals the search decided, taken** | 94 of 98 (95.9 %) | **106 of 134 (79.1 %): T2a, below 80 %** |
| In full searches, in fast ones | 21 of 22, 73 of 76 | 27 of 31, 79 of 103 |
| With the root's value above 0.9 or below −0.9 | 71 of 71 | 75 of 77 |
| With the root's value between | 23 of 27 | 31 of 57 |
| Episodes with such a position, with a miss; the misses | 98, 4; one each | 113, 17; eleven of 1, three of 2, one of 3, two of 4 |
| After a miss, a free royal was taken later in the episode | 0 of 4 | 8 of 17 |
| Full searches: prior on the capture, policy target (T2b) | 93.0 %, 93.3 % | 89.7 %, 88.8 % |
| Prior on the capture at the fixed starts after training (open ones) | 90.8 % (92.6 %) | 89.3 % (91.1 %) |
| Winning capture taken | 93.1 % | 94.1 % |
| A royal left when all could be kept, per 100,000 plies | 25.8 | 32.7 |
| Mean regret, Pawns | 0.41 | 0.50 |
| Endgame episodes with a real result; T4 | 60.5 %; 62.2 % | 60.8 %; 64.5 % |
| Value loss on unseen rows (the constant guess) | 0.348 (0.810) | 0.372 (0.834) |
| AUC of the value up to 64 plies before the end (material) | 0.994 (0.992) | 0.995 (0.988) |
| The policy alone against the baseline | 6.2 % | 8.8 % |

No other tripwire was near its limit. The strength checkpoint and the comparison of value targets
did not run: they need 12 and 4 iterations.

- **The network of stage A under the new settings is above the limit**: 95.9 % in a whole
  iteration. With the samples of section 2.3 that is 242 of 266 (91.0 %), and the throwaway's 6 of
  16 was chance.
- **One iteration of training brought the rate below 80 %.** The misses are in positions the
  network holds undecided, and there are twice as many such positions as before (57 against 27,
  in fewer plies). A miss leaves the royal free, so some of them are the same royal several times.
- **The dose was small.** The window of iteration 1 is 92.5 % rows of stage A, by the method:
  of the 1,024,000 rows of its 4,000 steps about 77,000 were rows of self-play, a quarter of them
  with the value loss.
- **The policy target is not what did it.** At 1/4 it is within a point of the prior in the
  iterations' own searches. At the fixed starts it is 2 to 3 points below, and the prior there
  falls by as much with every iteration, as you observed.

The three networks at the 230 fixed starts, measured after the stop (`probe.py noise --free`,
`probe.py weight`; the open positions are those the network of stage A holds open):

| Network | The royal taken in 3,680 searches of self-play | Prior on the capture, target at 1/4 (full searches) | Open starts, after 512 visits: other moves valued above the capture | The capture has the best value | Weight of the target by the rule |
| --- | --- | --- | --- | --- | --- |
| Stage A | 76.3 % | 93.9 %, 91.7 % | 66 % | 23 % | 1/4 |
| After iteration 1 | 71.3 % | 91.1 %, 88.4 % | 65 % | 24 % | 1/4 |
| After iteration 2 | 70.2 % | 89.5 %, 86.3 % | 70 % | 20 % | 1/4 |

At these positions the value says the same before and after the two iterations: two in three of
the other sampled moves are worth more than the capture. Section 4 measures whether that is wrong.

## 4. What the capture of a free royal is worth, by real results (A)

Written in the night of 2026-12-10 after your answer to the stop. **This section changes the
question.** We have said since day 1 that the value is wrong at the free royal. Measured by
real results it is not: in the baseline's games the capture is the worse of the two moves, the
network's values say so correctly, and in the agent's own games the two moves cannot be told
apart.

### 4.1 What was played

The 138 open fixed starts. In each the side to move can take one of the other side's two
royals for nothing; it has one royal itself in 103 of them and two in 35. Two positions follow:

- after the capture;
- after the other move: of the 15 other moves that the trace of the network of stage A sampled,
  the one with the best value after 512 visits. It is the kind of move the search plays when it
  passes over the capture.

Each was played out (`az/python/truth.py`):

1. by the baseline against itself, 200 times, to the end of the game by the rules. Nothing is
   cut: a game without a winner ran to the move limit of 10,000 plies;
2. by the search of self-play against itself, 8 times, under the settings of the restart and cut
   after 1,536 plies: with the network of stage A and with the network after iteration 2. (Three
   repetitions first; five more for each network when the first results pointed opposite ways.)

Results are for the side that had the choice: 1 a win, −1 a loss, 0 no winner.

### 4.2 The result

| Played out by | After the capture: won, lost, no winner, cut | After the other move | Won less lost: capture less other move |
| --- | --- | --- | --- |
| The baseline against itself (200 a position) | 41.5 %, 16.6 %, 41.9 %, – | 54.1 %, 14.7 %, 31.1 %, – | **−0.145 ± 0.021** |
| The search with the network of stage A (8) | 35.4 %, 9.5 %, 0.2 %, 54.9 % | 29.3 %, 8.2 %, 0 %, 62.6 % | +0.048 ± 0.022 |
| The search with the network after iteration 2 (8) | 31.4 %, 8.8 %, 1.2 %, 58.6 % | 37.5 %, 8.2 %, 0.4 %, 53.9 % | −0.066 ± 0.028 |

The error is the standard error over the 138 positions of the difference within a position; a
cut play-out counts as no winner. Among the play-outs of the search that reached a result, the
difference of the mean result is −0.014 ± 0.040 with the network of stage A and −0.122 ± 0.052
with the network after iteration 2.

| The network's value of the two positions | After the capture | After the other move | Difference | The capture is valued higher in |
| --- | --- | --- | --- | --- |
| Stage A, one evaluation | +0.226 | +0.343 | −0.117 ± 0.023 | 25 % of the positions |
| Stage A, after 512 visits (the trace) | +0.252 | +0.440 | −0.188 ± 0.020 | 21 % |
| After iteration 2, one evaluation | +0.264 | +0.395 | −0.131 ± 0.022 | 26 % |
| **The baseline's real results** | **+0.249** | **+0.394** | **−0.145 ± 0.021** | 22 % (worse in 74 %) |

- **In the baseline's games the capture is the worse move**, by 0.145 of a game. The side that
  takes the royal wins 41.5 % of the games; the side that plays the other move wins 54.1 %.
- **The network's values are right about this.** The network of stage A was trained on the
  baseline's games, and its mean values of the two positions are within 0.05 of the baseline's
  mean results, as is their difference. Position by position its value after 512 visits follows
  the baseline's result with a correlation of 0.96 after the capture and 0.93 after the other
  move, and it names the better of the two moves in 84 % of the positions. What we called a
  wrong value is a correct prediction of how the baseline's games go.
- **In the agent's own games neither move is better.** With the network of stage A the capture
  brings more wins inside 1,536 plies (35 % against 29 %) and the same share of the decided
  games (79 % against 78 %): it brings the result sooner, not a different one. With the network
  after iteration 2 the other move does a little better. The two differences have opposite
  signs and are each about two standard errors from zero.
- **One cell stands out:** with the network after iteration 2 and fewer than 30 pieces the
  other move is better by 0.101 ± 0.028 (among the play-outs with a result by 0.27 ± 0.07).
  It is one of eight cells of the table below, so I read it as a lead and not a finding: this
  network's games on thin boards may have begun to agree with its value.

By the board:

| | Baseline: capture less other | Stage A | After iteration 2 |
| --- | --- | --- | --- |
| The side with the choice has fewer than 30 pieces (73 positions) | −0.244 ± 0.024 | +0.051 ± 0.030 | −0.101 ± 0.028 |
| 30 pieces or more (65) | −0.034 ± 0.030 | +0.044 ± 0.033 | −0.027 ± 0.050 |
| It has one royal, the other side two (103) | −0.135 ± 0.021 | +0.039 ± 0.025 | −0.064 ± 0.031 |
| Two royals each (35) | −0.172 ± 0.056 | +0.075 ± 0.051 | −0.071 ± 0.063 |

### 4.3 Why the capture does worse in the baseline's games

What happens in the play-outs, by whether the side with the choice takes a (further) royal:

| | Baseline | Stage A (within 1,536 plies) | After iteration 2 |
| --- | --- | --- | --- |
| After the capture: the other side's last royal is never taken | 58.5 % | 64.6 % | 68.6 % |
| ... and those games end: no winner or cut, lost | 72 %, 28 % | 85 %, 15 % | 87 %, 13 % |
| After the other move: a royal is taken at the very next move | 8.7 % | 13.1 % | 7.7 % |
| ... a royal is taken at some time | 89.2 % | 74.3 % | 85.2 % |
| Mean plies of a play-out after the capture, after the other move | 3,564, 3,081 | | |

- After the capture the other side is on its last royal. The baseline values a last royal at
  ten ordinary ones and guards it, and on a thin board the attacker does not catch it: with
  fewer than 30 pieces, 69 % of the baseline's games after the capture have no winner at the
  move limit.
- While the other side has two royals the baseline values each like an ordinary piece and
  does not guard them. The royal that was free is saved at once in nine games of ten, but the
  side that waited still takes a royal later in nine games of ten, and wins more often.
- So "take the royal for nothing" is not a rule the baseline's games support, and the value
  learned what they say: against a side with two royals it is worth more to play on than to
  take one. This is knowledge about the baseline. Whether it holds between better players is
  not measured by anything here.

### 4.4 What this means for the stops

- **T2a counts as a fault something that costs nothing we can measure.** At the open positions
  the search passes over the capture because another move is worth as much or more, by its
  value and by results. The same holds for the T2 of the first run. The stops were by the
  method as agreed; what was wrong was the premise of the tripwire, mine as much as anyone's:
  the baseline takes every free royal (138 of 138), so I took the capture to be the right
  move without playing it out.
- The noise of the search's values (the report of day 1) is real, and the lower noise at the
  root and the target's own weight are still right for the reasons measured there. They were
  not repairs of a wrong value.
- **What the play-outs do show as a weakness is the end of thin games.** More than half of the
  agent's play-outs from these positions have no result after 1,536 plies, and in the
  baseline's games a third to two fifths have none at the move limit. A side that is a royal up
  on a thin board mostly does not win. That is where a royal is "underrated", and it is true
  of the play, not only of the value (section 5 has the value against real results by the
  number of pieces).

## 5. Which value target teaches it (B)

After section 4 the question is no longer which target teaches the value to prefer the capture:
nothing measured says it should. What B can still show is whether any target moves the value at
these positions at all, and what training on self-play does there.

### 5.1 Four networks

Each from the network of stage A, 4,000 steps of 256 rows, same seed (`compare.py --name targets`).
Two things are mine and differ from section 7 of the report of day 1:

- **Rows of self-play only**, of iterations 1 and 2 of the restart (481,040 rows; four record
  files of each iteration held out, 67,989 rows). The planned window of iteration 1 is 92.5 %
  rows of stage A, and the network it gave moves little at the fixed starts (first table
  below), so the four targets could not have differed there.
- **The play-outs are on a sample**: 40,000 rows, one play-out by the baseline from each to the
  end by the rules (mean 1,423 plies; 47 % won by the side to move, 47 % lost, 6 % without a
  winner). For this network these rows carry the value loss and the others none. A play-out for
  every row would have taken ten hours of CPU.

| Network | The royal taken at the fixed starts (3,680 searches of self-play) | In the open ones | Prior on the capture (full searches) | Open starts, 512 visits: other moves above the capture | The capture has the best value | Value after the capture less after the other move (section 4) | With fewer than 30 pieces |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Stage A | 76.3 % | 60.8 % | 93.9 % | 66 % | 23 % | −0.117 | −0.210 |
| After iteration 1 (the planned window) | 71.3 % | | 91.1 % | 65 % | 24 % | −0.140 | −0.204 |
| After iteration 2 | 70.2 % | | 89.5 % | 70 % | 20 % | −0.131 | −0.201 |
| 1. As planned (λ-return, horizon 128) | 69.2 % | 53.0 % | 82.8 % | 70 % | 24 % | −0.097 | −0.197 |
| 2. Horizon 512 | 69.8 % | 53.7 % | 83.2 % | 72 % | 22 % | −0.092 | −0.189 |
| 3. Half the target is the real result, where the episode has one | 69.3 % | 52.6 % | 82.0 % | 70 % | 22 % | −0.090 | −0.195 |
| 4. Half the target is a play-out by the baseline | 70.2 % | 53.9 % | 83.5 % | 73 % | 20 % | −0.119 | −0.215 |
| The baseline's real results (section 4) | | | | | | −0.145 | −0.244 |

Held out (episodes of the same iterations that no network trained on; 22,154 rows in episodes
with a real result):

| Network | AUC of the value against real results, all | More than 1,024 plies before the end | Calibration error | Policy loss | Royal captured within 16 plies, AUC |
| --- | --- | --- | --- | --- | --- |
| 1. As planned | 0.979 | 0.766 | 0.012 | 4.982 | 0.906 |
| 2. Horizon 512 | 0.979 | 0.767 | 0.012 | 4.982 | 0.905 |
| 3. Half the real result | 0.979 | 0.764 | 0.013 | 4.982 | 0.906 |
| 4. Half a baseline play-out | 0.979 | 0.779 | 0.015 | 4.982 | 0.903 |
| Material alone | 0.938 | 0.621 | | | |

- **No target moves the value at these positions.** The three targets from self-play leave the
  difference at −0.09, where stage A has −0.12; on thin boards all four networks stay at −0.19
  to −0.22. Horizon 512 and half the real result are the same as the planned target on every
  measure here.
- The play-out target keeps the value where the baseline's results are (−0.119), as it must,
  and is a little better far from the end of a game (0.779 against 0.766). It is not an anchor
  towards the capture: section 4 says the baseline's games point the other way.
- **What training on self-play does move is the policy.** With any target the prior on the
  capture at the fixed starts falls from 94 % to 82–83 %, and the search then takes the royal
  less often (open starts: 61 % to 53 %). This is the fall of 1.5 to 3 points an iteration that
  you saw, at full dose. The cause is not that the target sits a point below the prior in
  every search. The search plays another move at half of these positions, the policy target
  follows the search, and the policy learns it. By section 4 that is the policy learning what
  the results say, or at least nothing they contradict.

### 5.2 The value against real results, from the records alone

Rows searched in full of the endgame episodes of the restart that ended with a result of the
game (`truth.py calibration`). For the side to move; 1 a win. The two last columns are the
other rows of the class: those of episodes that were cut.

| Royals: side to move, other side | Pieces on the board | Rows | The network's value | Real result | Value less result | Rows of the class in cut episodes | The value there |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Iteration 1 (network of stage A)** | | | | | | | |
| 2, 1 | fewer than 60 | 1,052 | +0.548 | +0.757 | **−0.208** | 78 % | +0.472 |
| | 60 to 149 | 8,309 | +0.699 | +0.726 | −0.028 | 52 % | +0.613 |
| | 150 or more | 14,859 | +0.665 | +0.715 | −0.050 | 70 % | +0.431 |
| 1, 2 | fewer than 60 | 1,057 | −0.553 | −0.733 | **+0.181** | 78 % | −0.421 |
| | 60 to 149 | 8,298 | −0.682 | −0.706 | +0.024 | 53 % | −0.600 |
| | 150 or more | 14,879 | −0.671 | −0.707 | +0.036 | 70 % | −0.491 |
| 1, 1 | fewer than 60 | 2,126 | +0.042 | +0.019 | +0.023 | 81 % | +0.035 |
| | 60 to 149 | 7,213 | −0.007 | −0.007 | +0.001 | 42 % | +0.024 |
| | 150 or more | 8,616 | −0.022 | −0.006 | −0.016 | 67 % | −0.023 |
| **Iteration 2 (network after iteration 1)** | | | | | | | |
| 2, 1 | fewer than 60 | 682 | +0.502 | +0.729 | **−0.227** | 86 % | +0.345 |
| | 60 to 149 | 6,274 | +0.582 | +0.586 | −0.004 | 50 % | +0.427 |
| | 150 or more | 10,415 | +0.684 | +0.780 | −0.096 | 71 % | +0.367 |
| 1, 2 | fewer than 60 | 714 | −0.618 | −0.734 | +0.116 | 85 % | −0.391 |
| | 60 to 149 | 6,262 | −0.593 | −0.573 | −0.020 | 50 % | −0.455 |
| | 150 or more | 10,491 | −0.734 | −0.784 | +0.050 | 71 % | −0.468 |
| 1, 1 | fewer than 60 | 2,454 | −0.006 | +0.020 | −0.026 | 76 % | −0.032 |

- Where the episode ended, the value underrates the side with two royals by 0.2 on a thin
  board and by 0.00 to 0.10 elsewhere. So far this is what you expected.
- **But on a thin board four episodes in five did not end.** The rows that ended are the ones
  in which the royal lead was converted, and they are compared with a value that has to cover
  the others too. In the cut episodes the value is +0.35 to +0.47 for the side with two royals,
  and nothing here says that is too low: in the play-outs of section 4 from thin positions
  (which are of the class 1, 2 or 2, 2 before the capture) two thirds to three quarters had no
  result after 1,536 plies.
- A target with more of the real result can only use the episodes that have one. On thin boards
  that is one in five, and they are not a fair sample of the class.

## 6. The reserve option, corrected (C)

`--material-flat`: the material balance of the leaf-value aid with every royal at 367, an option
off by default and never on in a match. With it, taking one of two royals lowers the material
of the side that lost it, as it should. The search of self-play (noise 1/4) with the aid at 1/4
and 1/8 of the leaf value, `probe.py settings` and `probe.py match`:

| Network, aid | Free royal taken at the fixed starts: full, fast searches | Open starts | Policy target on the capture where the prior has 90–95 % (weight 1) | A royal left when all could be kept, per 100,000 plies | Winning capture taken | Mean regret, Pawns | Endgame episodes with a real result (261) | Free royals the search decided in the sample, taken | Against the baseline: won, no winner, lost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Stage A, none | 68.7 %, 78.9 % | 60.8 % | 44 % | 27.3 | 93.0 % | 0.48 | 60.5 % | 17 of 17 | 199, 1, 0 (day 1) |
| Stage A, 1/4 | 97.0 %, 98.2 % | 97.9 % | 92 % | 16.7 | 94.8 % | 0.31 | 55.2 % | 18 of 19 | 197, 1, 2 |
| Stage A, 1/8 | 91.1 %, 92.2 % | 89.7 % | 80 % | 18.7 | 93.6 % | 0.34 | 55.6 % | 13 of 13 | 200, 0, 0 |
| After iteration 2, none | 65.9 %, 71.8 % | 49.2 % | 36 % | 15.7 | 94.1 % | 0.35 | 57.5 % | 20 of 20 | 200, 0, 0 |
| After iteration 2, 1/4 | 95.9 %, 98.3 % | 97.1 % | 87 % | 6.9 | 94.9 % | 0.23 | 56.7 % | 22 of 22 | 199, 0, 1 |
| After iteration 2, 1/8 | 86.4 %, 89.6 % | 85.0 % | 71 % | 15.4 | 93.4 % | 0.38 | 58.6 % | 23 of 24 | 200, 0, 0 |

The fixed starts are 3,680 searches a row. The sample is 400 episodes of an iteration's plan
without the full games, about 230,000 plies a row. The games against the baseline are 200 by the
search of self-play with the aid, from the openings of the checkpoints. "Open starts" are those
the network of the row holds open, so their number differs between rows (2,016 to 2,928).

- **The aid does what it is for.** At 1/4 the search takes the free royal at 96 to 98 % of the
  fixed starts with either network; at 1/8 at 85 to 92 %. The policy target keeps the capture
  even at the full value weight.
- **It costs no strength that 200 games against the baseline can show**: 197 to 200 wins. That
  measure is nearly blind: every search wins there. A match of the search with the aid against
  the search without it would see more, and was not played.
- In self-play fewer royals are left en prise and the regret is lower at 1/4 with both networks.
  At 1/8 that holds for the network of stage A; with the network after iteration 2 the audits
  are those without the aid.
- **It does not make more games end.** The share of endgame episodes with a real result is the
  same or lower with the aid (55 % against 60 %, 57 to 59 % against 57 %; the standard error of
  each is 3 points).
- The sample is too small for T2a: 13 to 24 positions a row.

By section 4 the aid pushes the search towards a move that results do not show to be better. It
would make T2a pass. I do not see what else it would repair.

## 7. Where this leaves the run

### 7.1 What the night found

1. **The value at the free royal was not wrong.** In the baseline's games the capture is worse
   than the move the value prefers, by 0.145 of a game and by 0.244 on thin boards; the
   network predicts this correctly. In the agent's own games the differences are small and of
   opposite sign for the two networks (+0.05 and −0.07, each about two standard errors).
2. **T2 and T2a stopped the run twice for a behaviour that no result shows to be a fault.** The
   premise was that a royal that can be taken for nothing should be taken. It came from the
   baseline's behaviour, not from its results.
3. **No value target changes the value there**, and none has a reason to.
4. **Training on self-play moves the policy away from the capture** at these positions, a few
   points an iteration. That follows the search and agrees with the results.
5. **The corrected leaf-value aid forces the capture at no cost that the baseline can show**, and
   brings no more games to an end.
6. **What is measurably weak is the end of thin games.** From the open fixed starts more than
   half of the agent's play-outs have no result after 1,536 plies; in the endgame episodes of
   the restart four in five thin-board rows are in cut episodes; a side that is a royal up on a
   thin board mostly does not win, in the baseline's games (at the move limit) or the agent's.

### 7.2 What I would do, for your decision

Your three branches were: change the value target if the agent's own games show the difference
and a target moves the value; anchor on the baseline's play-outs if only they show it; C as the
fallback. None of the conditions is met. The baseline's play-outs show the opposite difference,
the agent's games show none, and no target moves the value. So I recommend none of the three
repairs, and this instead:

1. **Take T2a and T2b out of the tripwires and keep them as reported numbers.** The by-rule part
   stays as it is: a capture that is a win in 1 or in 3 is played without the network. If you
   want a stop on royals, the audit "a royal left when all could be kept" is closer to a fault
   that results would show, but it has not been played out either, so I would report it and not
   arm it.
2. **Keep the settings of the restart** (noise 1/4, the target at 1/4). They rest on the
   measurements of day 1 about the noise of values, which stand.
3. **Restart day 1 as it was**, and let the strength checkpoint say whether self-play helps:
   the match against the network of stage A is the first measure of progress that does not go
   through the baseline or through a premise. Two iterations in, nothing but T2a was near a
   limit.
4. **Add the measurement of section 4 to the strength checkpoint**, at three play-outs a
   position (an hour of GPU), with the checkpoint's network. If later networks show the capture
   to be better in their own games, the question comes back with evidence, and the value target
   is then the thing to change.
5. **Put the next measurement on thin endgames**, before any repair of them: how the share of
   cut episodes and of games without a winner depends on the number of pieces, for the baseline
   and the agent, at the horizons of the method and at longer ones; and what the endgame starts
   of the archive look like against the positions self-play reaches from them (section 1.4: the
   run's positions have 34 to 44 pieces for the side to move where the baseline's have 86 to
   265). The horizon of the endgame episodes, the mix, and the bootstrap at a cut all hang on
   that.

What would change this recommendation: play-outs in which the capture is clearly better in the
agent's own games (point 4 watches for it), or a loss of strength against the network of stage
A at the checkpoint.

What I have not measured and you may want before deciding:

- The play-outs of section 4 at positions other than the open fixed starts. Those are the
  positions with a free royal that the search of the first run decided and the network of
  stage A held open, so they are the domain of T2a, but they are from one iteration of one run.
- The "other move" is the best of 15 sampled moves by the value after 512 visits. A search
  that passes over the capture plays such a move, but not always that one.
- More than half of the agent's play-outs were cut. A longer cut would say whether the capture
  only brings the result sooner (as with the network of stage A) or changes it.
- Whether the aid of section 6 costs strength against the same search without it.

### 7.3 State of the run

Nothing was restarted. Series `iter2` has two iterations and stopped at T2a; its records, rows
and networks are kept. The networks of section 5 are in `az/data/run1/compare/targets`, the
play-outs of section 4 in `az/data/run1/probe/truth`. The code of the night: `az/python/truth.py`,
`compare.py` (two more targets, `--prepare`, `--keep-nets`), `probe.py taken` and two settings,
`--material-flat` in `tk-az play`. The engine is untouched. Tests pass (C++ 3 of 3; Python 583,
725 and the encoder's).

## 8. Day 1 continued: iterations 3 to 12 and the checkpoint

Written on 2026-12-12 after your answer to sections 4 to 7. Series `iter2` went on from iteration
3 under the changes you decided (`docs/az_training_v0.3.md`, "Changes of 2026-12-11"). No
tripwire fired. It stopped as ordered after iteration 12 and the checkpoint; days 2 and 3 have not
been started.

**In short.** Self-play makes the agent stronger: 70 % against the network of stage A, already
after four iterations and no more after twelve. The games that do not end are two different
things: endgames on full boards that end later than the horizon, and boards with fewer than about
20 pieces on which most games have no winner at the move limit under any player we have. The
value knows the second: it gives the thin boards the baseline's share of games without a winner,
and twelve iterations of self-play did not take that away.

### 8.1 What ran

| | When | Took |
| --- | --- | --- |
| Iterations 3 and 4 | 2026-12-11 09:50 to 12:40 | 85 minutes each |
| The early reading: 100 games against the network of stage A | to 15:42 | 3 hours |
| Iterations 5 to 12 | to 2026-12-12 03:08 | 86 minutes each |
| The checkpoint: three matches of 200 games | to 07:47 | 4 hours 40 minutes |
| ... the weight of the target | to 08:02 | 15 minutes |
| ... the capture of a free royal, 3 play-outs a position | to 08:59 | 57 minutes |
| ... positions near the end of the baseline's games, two networks | to 10:05 | 66 minutes |

The matches between two searches are what is slow: their games are long (8.2).

Three things in the changed method are my choice and yours to confirm or reverse:

- The exit test's stop on free royals is reported only, like T2a.
- The early stop is listed as "S" in the table of tripwires. T2 is not reused.
- The play-outs near the end are also made once with the network of stage A, so that the
  checkpoint's numbers have something to stand next to.

I saw no reason against continuing `iter2`: its archive, rows and networks were intact, and
iteration 2 had trained its network before the tripwire was read.

### 8.2 Strength

| Match, the search of a match on both sides | Won, no winner, lost | Score | Mean plies | Games at the move limit |
| --- | --- | --- | --- | --- |
| After iteration 4 against the network of stage A, 100 games | 66, 11, 23 | 71.5 % ± 4.2 | 3,734 | 10 |
| After iteration 12 against the network of stage A, 200 games | 127, 25, 48 | 69.8 % ± 3.0 | 4,003 | 22 (and 3 by repetition) |
| After iteration 12 against the baseline, 200 games | 200, 0, 0 | 100 % | 1,467 | 0 |
| Stage A against the baseline, 200 games (exit test) | 198, 2, 0 | 99.5 % | 1,670 | |
| The policy alone, after iteration 12, against the baseline | 14, 2, 184 | 7.5 % ± 1.8 | | |

- **Self-play helps.** The network after four iterations of self-play beats the network it came
  from by 71.5 to 28.5. This is the first measure of progress in the project that goes through
  neither the baseline nor a premise.
- **Iterations 5 to 12 added nothing that this match can see**: 69.8 % ± 3.0 against 71.5 % ±
  4.2. The two matches do not share all openings (the first 50 of 100), and they measure against
  stage A, not against each other. A match of the network after iteration 12 against the one
  after iteration 4 would say directly whether the last eight iterations gained anything. It was
  not ordered and not played; it costs three to four hours.
- **The policy alone improves slowly.** Against the baseline, by the network: 6.2 % (stage A),
  8.7, 4.8, 5.5, 4.3, 8.3, then 7.7, 10.7, 9.0, 12.0, 11.0, 8.3, and 7.5 % at the checkpoint.
  The first six average 6.3 % and the last seven 9.5 %; one match has a standard error of 1.8
  points.
- **A game between two searches is long**: 4,000 plies on average, against 1,470 against the
  baseline, and one in eight has no winner. That is the same fact as in section 9, in a match.

### 8.3 The twelve iterations

| Iteration | E episodes with a real result | T4: E from starts within 512 plies of the royal's fall | Value loss on unseen rows, the constant guess | AUC of the value up to 64 plies before the end, material | A royal left when all could be kept, in 100,000 plies | Winning capture taken | Mean regret, Pawns | Free royals the search decided, taken | Prior on the capture at the open fixed starts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 60.5 % | 62.2 % | 0.348, 0.810 | 0.994, 0.992 | 25.8 | 93.1 % | 0.41 | 94 of 98 | 92.6 % |
| 2 | 60.8 % | 64.5 % | 0.372, 0.834 | 0.995, 0.988 | 32.7 | 94.1 % | 0.50 | 106 of 134 | 91.1 % |
| 3 | 59.0 % | 61.4 % | 0.375, 0.809 | 0.994, 0.985 | 21.0 | 93.4 % | 0.41 | 92 of 104 | 91.2 % |
| 4 | 62.1 % | 64.6 % | 0.368, 0.810 | 0.995, 0.993 | 18.4 | 93.8 % | 0.43 | 106 of 131 | 87.2 % |
| 5 | 66.2 % | 69.4 % | 0.380, 0.825 | 0.995, 0.991 | 29.8 | 93.3 % | 0.49 | 84 of 112 | 87.4 % |
| 6 | 62.1 % | 65.5 % | 0.363, 0.815 | 0.998, 0.996 | 15.5 | 93.5 % | 0.37 | 85 of 104 | 84.7 % |
| 7 | 61.8 % | 65.3 % | 0.376, 0.798 | 0.995, 0.992 | 12.1 | 93.4 % | 0.40 | 88 of 95 | 85.8 % |
| 8 | 60.5 % | 65.9 % | 0.361, 0.796 | 0.997, 0.996 | 15.1 | 94.0 % | 0.39 | 94 of 104 | 86.3 % |
| 9 | 61.5 % | 65.0 % | 0.375, 0.817 | 0.999, 0.996 | 8.5 | 94.1 % | 0.30 | 80 of 83 | 85.4 % |
| 10 | 62.3 % | 66.4 % | 0.382, 0.812 | 0.996, 0.993 | 17.1 | 94.2 % | 0.47 | 74 of 122 | 86.5 % |
| 11 | 62.8 % | 66.2 % | 0.357, 0.813 | 0.998, 0.995 | 12.8 | 94.5 % | 0.35 | 97 of 112 | 82.2 % |
| 12 | 58.1 % | 63.1 % | 0.376, 0.826 | 0.993, 0.994 | 8.5 | 94.2 % | 0.33 | 82 of 86 | 84.4 % |
| Baseline | 75.3 % | 78.7 % | | | 0.5 | 100 % | 0 | | |

Each iteration is about a million plies. The prior is the network's after the iteration's
training.

- **Tripwires.** T4, the one to watch, is between 61 and 69 % in every iteration, against a limit
  of 39 % (half the baseline's 78.7 %), and does not move. T3: the value loss is at 0.36 to 0.38
  against 0.80 to 0.83, flat. T5: the median of the plies since the last capture or promotion is 5
  or 6 (baseline 6). T6: the policy alone, pooled over two iterations, is at 9.6 % in iteration 12
  against a best of 10.5 % before; it fires 10 points below. T7: 0.0 to 0.4 % of M episodes
  without a capture. T8: in iteration 12 the value's AUC is below the material's for the first
  time (0.993 against 0.994; it fires after five in a row).
- **What improves in self-play:** royals left to be taken fall from 26 to 33 per 100,000 plies
  to 9 to 17; the regret is 0.41 to 0.50 Pawns in iterations 1 to 5 and 0.30 to 0.47 after, 0.33 at
  the end; winning captures rise by a point. The baseline's 0.5 royals left is far away.
- **What does not move:** the share of episodes that end, in any class (section 9).
- The window has all twelve iterations now, 3.05 million rows of self-play, and 25 % rows of
  stage A.

### 8.4 The free royals, reported

Where the search decides it took 1,082 of 1,285 free royals in the twelve iterations, 84.2 %,
between 61 % (iteration 10) and 96 % (iteration 9). In the searches made in full the target at
weight 1/4 is within 0 to 4.5 points of the prior. The prior on the capture at the open fixed
starts fell from 92.6 % to 84.4 %.

The play-outs of section 4 with the network after iteration 12, three a position, cut after 1,536
plies:

| Played out by the search with | Play-outs a position | After the capture: won, lost, cut | After the other move | Won less lost, capture less other | With fewer than 30 pieces |
| --- | --- | --- | --- | --- | --- |
| The network of stage A | 8 | 35.4 %, 9.5 %, 54.9 % | 29.3 %, 8.2 %, 62.6 % | +0.048 ± 0.022 | +0.051 ± 0.030 |
| After iteration 2 | 8 | 31.4 %, 8.8 %, 58.6 % | 37.5 %, 8.2 %, 53.9 % | −0.066 ± 0.028 | −0.101 ± 0.028 |
| After iteration 12 | 3 | 32.6 %, 11.8 %, 55.1 % | 31.6 %, 8.9 %, 58.9 % | −0.019 ± 0.040 | −0.091 ± 0.044 |
| The baseline | 200 | 41.5 %, 16.6 %, – | 54.1 %, 14.7 %, – | −0.145 ± 0.021 | −0.244 ± 0.024 |

The picture of section 4 holds: in the agent's own games the capture is not shown to be better
or worse. On thin boards the two later networks both lean towards the other move, which is the
lead noted there; three play-outs a position do not settle it. The network after iteration 12
values the capture 0.073 ± 0.020 below the other move (stage A: 0.117).

In the matches of the checkpoint the search took every free royal it decided: 45 of 45 against
the baseline and 26 of 26 against the network of stage A.

### 8.5 The weight of the target: 1/2 by the rule, and I would not apply it

| Network | Cross-entropy lost at weight 1/4 | 1/2 | 1 | The prior alone | Target below the prior at the fixed starts: 1/4, 1/2, 1 |
| --- | --- | --- | --- | --- | --- |
| Stage A | 0.319 | 0.326 | 0.644 | 0.378 | 2.2, 13.0, 31.8 points |
| After iteration 2 | 0.350 | 0.382 | 0.761 | 0.394 | |
| After iteration 12 | 0.179 | 0.173 | 0.303 | 0.217 | 4.0, 12.3, 28.0 points |

By the rule as you set it, the least cross-entropy lost, the weight of the following iterations
is 1/2, and the checkpoint wrote that to `iter2/target_weight.json`. The difference it rests on
is 0.0065 ± 0.0129 over the 330 positions, and 1/2 is the better weight in 32 % of them. That is
half a standard error. **I recommend keeping 1/4** and adding to the rule that the weight changes
only when another loses less by more than two standard errors. Nothing has run under 1/2; to
keep 1/4, the file is deleted.

Worth noting in the same table: every loss is a little more than half of what it was at stage A.
The noise of a value after one visit fell from 0.149 to 0.098 and after fifteen from 0.071 to
0.062, on positions of the network's own play.

## 9. Games that do not end: three measurements

No repair was made. The three measurements you ordered, and one I added (9.4) because it was
cheap and answers the first question a repair would ask.

### 9.1 From the records: rows, episodes and the archive by the number of pieces

Pieces of both sides together. The baseline's column is its reference run: baseline episodes
from the first archive with the mix and horizons of self-play. E episodes of iterations 1 to 12
together, by the pieces at their start (horizon 1,024 plies):

| Pieces on the board at the start | Share of the E episodes: baseline, self-play | Cut: baseline | Cut: self-play, and its range over the iterations | Iterations 1 to 4, 9 to 12 | Ended without a winner, self-play | Of all cut E episodes: baseline, self-play |
| --- | --- | --- | --- | --- | --- | --- |
| Fewer than 30 | 4 %, 4 % | 71 % | 62 % (50 to 71) | 66 %, 59 % | 8.5 % | 12 %, 7 % |
| 30 to 59 | 4 %, 4 % | 21 % | 35 % (16 to 53) | 41 %, 31 % | 0 % | 3 %, 3 % |
| 60 to 99 | 8 %, 8 % | 13 % | 19 % (12 to 24) | 19 %, 19 % | 0 % | 4 %, 4 % |
| 100 to 149 | 13 %, 14 % | 7 % | 15 % (10 to 18) | 14 %, 16 % | 0 % | 3 %, 5 % |
| 150 to 249 | 24 %, 24 % | 11 % | 21 % (17 to 26) | 22 %, 21 % | 0 % | 11 %, 13 % |
| 250 to 399 | 25 %, 25 % | 31 % | 47 % (39 to 53) | 46 %, 51 % | 0 % | 31 %, 30 % |
| 400 or more | 22 %, 22 % | 39 % | 66 % (60 to 71) | 66 %, 67 % | 0 % | 35 %, 38 % |
| All | | 24.7 % | 38.5 % | | | |

The rows of the endgame, by the pieces on the board at the row:

| Pieces on the board | Share of the rows: baseline, self-play | Of them in cut episodes: baseline, self-play |
| --- | --- | --- |
| Fewer than 30 | 10 %, 6 % | 82 %, 84 % |
| 30 to 59 | 5 %, 5 % | 52 %, 66 % |
| 60 to 99 | 7 %, 9 % | 36 %, 48 % |
| 100 to 149 | 10 %, 14 % | 32 %, 46 % |
| 150 to 249 | 21 %, 24 % | 41 %, 59 % |
| 250 to 399 | 31 %, 27 % | 61 %, 76 % |
| 400 or more | 15 %, 15 % | 62 %, 84 % |

The archive's E starts, as offered to iteration 2 and to iteration 12:

| Pieces on the board | Share of the draws: iteration 2, 12 | Mean depth of the chain: 2, 12 | From games of the baseline: 2, 12 | Median plies since the royal fell: 2, 12 |
| --- | --- | --- | --- | --- |
| Fewer than 30 | 4.2 %, 3.9 % | 0.44, 0.96 | 51 %, 10 % | 2,598, 2,468 |
| 30 to 59 | 3.6 %, 3.8 % | 0.40, 0.91 | 48 %, 10 % | 959, 1,119 |
| 60 to 99 | 7.5 %, 8.2 % | 0.42, 0.94 | 50 %, 11 % | 556, 985 |
| 100 to 149 | 13.4 %, 14.5 % | 0.41, 0.94 | 55 %, 12 % | 475, 911 |
| 150 to 249 | 24.1 %, 24.4 % | 0.39, 0.93 | 57 %, 13 % | 530, 847 |
| 250 to 399 | 25.6 %, 23.7 % | 0.39, 0.85 | 56 %, 13 % | 543, 671 |
| 400 or more | 21.6 %, 21.5 % | 0.21, 0.53 | 69 %, 19 % | 172, 249 |

- **The archive does not drift towards thin boards.** The share of the draws by pieces is the same
  at iteration 12 as at iteration 2, to a point or two. The classes by the plies since the royal
  fell, with their fixed shares, hold it. What changes is where the entries come from (nine in ten
  from self-play now) and that they sit later in their games. Almost no entry is at the depth
  limit of 4 (0.1 % in one class); the mean depth is below 1.
- **Most cut episodes are not on thin boards.** Two thirds of the cut E episodes start with 250
  pieces or more, soon after the first royal fell; 7 % start with fewer than 30. On rows it is
  the same: the thin boards are 6 % of the rows of the endgame.
- **Self-play is cut more often than the baseline from the same starts**: 38.5 % against 24.7 %,
  and in every class but the thinnest. Its games are longer.
- **Nothing moves over the twelve iterations**, in any class.
- An end without a winner inside the horizon (the bare-royal table, a repetition) happens only
  below 30 pieces.

### 9.2 The baseline against itself from endgame starts, by pieces

E entries of the archive, 200 of each class from games of the baseline and 200 from self-play
(iterations 1 and 2), each played once to the end of the game by the rules: nothing is cut, the
move limit of 10,000 plies ends a game without a winner. A second run splits the thin boards, 300
starts a class and source (`endings.py starts`). On the CPU, three minutes.

| Pieces on the board | No winner at the move limit: starts from baseline games, from self-play | Median plies | Ended within 1,024 plies |
| --- | --- | --- | --- |
| 3 to 7 | 78 %, 85 % | 2,886, 2,212 | 20 %, 20 % |
| 8 to 11 | 43 %, 73 % | 1,681, 4,950 | 38 %, 13 % |
| 12 to 15 | 31 %, 54 % | 1,587, 2,930 | 40 %, 28 % |
| 16 to 19 | 27 %, 38 % | 1,236, 3,020 | 48 %, 22 % |
| 20 to 24 | 19 %, 18 % | 1,003, 1,244 | 51 %, 46 % |
| 25 to 29 | 19 %, 10 % | 757, 707 | 56 %, 59 % |
| 30 to 39 | 14 %, 15 % | 516, 967 | 65 %, 52 % |
| 40 to 59 | 6 %, 8 % | 302, 594 | 77 %, 61 % |
| 60 to 99 | 4 %, 6 % | 240, 332 | 81 %, 78 % |
| 100 to 149 | 2 %, 2 % | 202, 329 | 93 %, 84 % |
| 150 to 249 | 2 %, 2 % | 222, 484 | 90 %, 77 % |
| 250 to 399 | 1 %, 2 % | 706, 1,006 | 66 %, 51 % |
| 400 or more | 2 %, 0 % | 666, 1,100 | 59 %, 48 % |

No game ended without a winner in another way than the move limit. By the royals, on boards with
fewer than 60 pieces: one royal each, 42 % without a winner; two against one, 26 to 27 %.

- **Below about 20 pieces most games have no winner, and there is no edge**: the share rises
  from 6 % at 40 to 59 pieces to 80 % at 3 to 7.
- **These boards are lopsided.** With fewer than 30 pieces the smaller side has 1 to 5 of them
  on average, its royal included. The game is one side failing to catch a nearly bare royal on
  a board of 36 by 36.
- **Self-play's thin positions are harder than the baseline's own** between 8 and 19 pieces (73
  against 43 % without a winner at 8 to 11). They come later after the royal's fall (a median of
  1,800 to 2,600 plies against 1,100 to 2,000).
- **Above 250 pieces every game has a winner, but late**: a median of 700 to 1,100 plies, and
  only half to two thirds inside the horizon of 1,024.

### 9.3 Positions near the end of the baseline's games, played out by the search

120 games of the baseline that a side won (chunk c00, which no network trained on); the positions
8 to 256 plies before the end; each played out once by the search of self-play against itself,
cut after 1,536 plies, and by the baseline. The positions have a median of 168 to 224 pieces, and
in 93 to 72 % of them a royal has fallen.

| Plies before the end of the game | Ended within 512 plies: baseline, search stage A, search after iteration 12 | Within 1,024 | Within 1,536 | The side that won the game wins | The other side wins |
| --- | --- | --- | --- | --- | --- |
| 8 | 84 %, 65 %, 66 % | 90 %, 76 %, 80 % | 94 %, 84 %, 87 % | 90 %, 82 %, 81 % | 4 %, 2 %, 5 % |
| 16 | 78 %, 59 %, 68 % | 86 %, 72 %, 82 % | 92 %, 83 %, 88 % | 87 %, 77 %, 83 % | 5 %, 7 %, 4 % |
| 32 | 72 %, 60 %, 48 % | 89 %, 75 %, 68 % | 92 %, 82 %, 78 % | 87 %, 77 %, 74 % | 5 %, 5 %, 3 % |
| 64 | 64 %, 50 %, 48 % | 85 %, 70 %, 68 % | 94 %, 80 %, 75 % | 83 %, 77 %, 68 % | 10 %, 2 %, 6 % |
| 128 | 63 %, 39 %, 47 % | 87 %, 64 %, 66 % | 88 %, 75 %, 77 % | 81 %, 64 %, 73 % | 7 %, 10 %, 3 % |
| 256 | 52 %, 29 %, 42 % | 71 %, 53 %, 58 % | 82 %, 71 %, 69 % | 77 %, 63 %, 63 % | 5 %, 7 %, 5 % |

120 positions a row, so a share has a standard error of about 4 points.

- **Nearness to the baseline's end does not make a position that ends.** Eight plies before the
  end of a won game, the baseline itself ends the play-out within 64 plies in 38 % of the cases
  and the search in 22 to 27 %; 6 to 16 % are still open after 1,536 plies. The
  baseline's games end by a slip, not by force, so the plies before their end are a weak handle.
- **The side that won wins again in 63 to 83 %**, falling with the distance, and the other side
  in 2 to 10 %. The rest is not decided in 1,536 plies.
- **The search ends fewer games than the baseline from the same positions**, and later.
- **The two networks do not differ** beyond the error. Twelve iterations have not changed how
  the agent's games end.
- For the mix: the number of pieces separates what ends inside a horizon far better than the
  plies before the end or since the royal's fall. From E starts with 60 to 249 pieces four in five
  episodes end inside 1,024 plies (9.1), as many as from positions eight plies before the end
  of a baseline game.

### 9.4 Does the value know where games have no winner? (added)

The value head gives a win, no winner and a loss. At the starts of 9.2, the mean of the network's
three probabilities next to the baseline's results from them, for the side to move:

| Pieces on the board | Baseline: win, no winner, loss | The network of stage A | After iteration 12 |
| --- | --- | --- | --- |
| 3 to 7 | 10 %, 81 %, 9 % | 13 %, 78 %, 9 % | 9 %, 83 %, 8 % |
| 8 to 11 | 16 %, 58 %, 26 % | 22 %, 46 %, 32 % | 17 %, 50 %, 33 % |
| 12 to 15 | 33 %, 42 %, 24 % | 36 %, 32 %, 31 % | 32 %, 36 %, 32 % |
| 16 to 19 | 33 %, 33 %, 34 % | 38 %, 20 %, 42 % | 34 %, 23 %, 42 % |
| 20 to 24 | 46 %, 18 %, 36 % | 49 %, 12 %, 39 % | 46 %, 14 %, 40 % |
| 25 to 29 | 41 %, 15 %, 44 % | 46 %, 9 %, 45 % | 44 %, 10 %, 46 % |
| 30 to 59 | 50 %, 9 %, 41 % | 52 %, 4 %, 44 % | 51 %, 5 %, 44 % |
| 60 to 249 | 48 %, 2 to 6 %, 49 % | 49 %, 1 to 2 %, 50 % | 49 %, 1 to 2 %, 50 % |
| 250 or more | 49 %, 1 %, 50 % | 51 %, 0 %, 49 % | 51 %, 0 to 1 %, 49 % |

- **The value knows the thin boards.** Both networks give them nearly the baseline's share of
  games without a winner, a little less between 8 and 29 pieces.
- **Self-play has not eroded it.** After twelve iterations in which six in ten thin episodes were
  cut and their targets bootstrapped, the no-winner probability is where it was, or 1 to 5 points
  nearer the baseline's results.
- This is knowledge of the baseline's play, as in section 4. Whether better players would win
  these positions is not measured, and nothing here can measure it.

## 10. What I read from this, for your decision

1. **The loop works, as far as one day can show.** The agent gets stronger against its
   predecessor, the audits improve, no tripwire is near, and the value stays calibrated on
   real results. That was not known two days ago.
2. **"Games that do not end" is two things.**
   - On boards with 250 pieces or more the game has a winner, but after the horizon. That is a
     question of the horizon and the mix, and two thirds of the cut episodes are there. A cut is
     a truncation with a bootstrapped value, by design; it costs anchoring, not correctness.
   - On boards with fewer than about 20 pieces the game mostly has no winner at all, by any
     player we have, and the value says so. They are 4 % of the E episodes and 6 % of the rows
     of the endgame. I do not see a fault of training there. It may be a fact about the game on
     this board, or about players that cannot hunt a royal down; the bare-royal table covers
     only the last step of it.
3. **The agent's games are longer than the baseline's** from the same positions, and one game in
   eight between two searches reaches the move limit. Whether that is two better defenders or a
   failure to finish, the matches cannot say. It is the open question I would put next.

What I would do, in the order of what it costs:

1. **Keep the weight of the target at 1/4** (8.5), and amend the rule by two standard errors.
2. **A match of the network after iteration 12 against the one after iteration 4**, 200 games
   (about four hours), before days 2 and 3: it says whether iterations 5 to 12 gained anything.
   If not, more days of the same are not the best use of the machine, and the mix or the dose
   of an iteration is the thing to look at.
3. **Classes of E starts by pieces as well as by plies** is the change that the measurements
   point to for the mix: starts with 60 to 249 pieces end inside the horizon four times in five,
   those with 250 or more half the time. I would not make it before point 2, and it is your
   decision. A longer horizon for the full boards is the alternative; it costs plies.
4. **Leave the thin boards as they are.** They are few, the value is right about them under
   baseline play, and no measurement here shows a fault to repair.
5. **To tell finishing from defending**: positions that the agent's value calls clearly won
   (above 0.9, say), from its own games, played out by the search against the baseline and
   against itself. If it wins them against the baseline quickly and against itself slowly, the
   long games are defence. An hour or two at a checkpoint. Not run.

Not measured, and you may want it: the match of point 2; the play-outs of 9.3 with more than one
play-out a position; the baseline from thin starts with the search as the attacker, which would
say whether a better player converts what the baseline cannot.

State: series `iter2` has twelve iterations, its checkpoint is in `iter2/0012/checkpoint`, the
early match in `iter2/0004/strength`, the measurements of section 9 in `probe/endings`, the tables
by pieces in `iter2/pieces_1-12.out`. `iter2/target_weight.json` says 1/2 until you decide. The
engine is untouched. Tests pass. Nothing is running.

## 11. Before days 2 and 3: the decisions of 2026-12-12 and the match of iteration 12 against iteration 4

Your answer to sections 8 to 10 took five decisions and added two measurements. This section and
the next four report them in your order: the weight (11.1), the match (11.2), where the games are
won (12), the size of the network (13), finishing or defending (14), and then what I recommend
for days 2 and 3 (15). Nothing of a run was changed but the weight file; days 2 and 3 have not
been started.

### 11.1 The weight of the target stays at 1/4

- `iter2/target_weight.json` is deleted; the series reads 1/4 from its configuration again.
  Nothing ever ran under 1/2.
- The rule (`probe.choose_weight`, method document 4.2): the weight changes to the one that loses
  the least cross-entropy only if that weight loses less than the weight in use by more than two
  standard errors of the difference, taken position by position. On the traces of the checkpoint
  the new rule gives 1/4: 1/2 loses 0.0065 ± 0.0129 less.
- Your three confirmations need no change of code: the exit test's stop on free royals is
  reported only, the early stop is "S", and the play-outs near the end keep the network of
  stage A as a comparison.

### 11.2 The network after iteration 12 against the network after iteration 4

200 games, the search on both sides, the 100 openings with both colours, as the matches of the
checkpoint (`loop.py strength --iteration 12 --against 4`; 4 hours 14 minutes).

| | Won | No winner | Lost | Score |
| --- | --- | --- | --- | --- |
| After iteration 12 against after iteration 4 | 104 | 25 | 71 | 58.2 % ± 3.3 |

- **Iterations 5 to 12 did gain.** 58.2 % is two and a half standard errors above an even score.
  Section 8.2 said that the match against the network of stage A could not see a gain after
  iteration 4 (71.5 % ± 4.2, then 69.8 % ± 3.0). That was a statement about that match, and this
  one corrects the impression it left: a match against a fixed, weaker opponent stops telling
  two stronger networks apart. It is an argument for your checkpoint against the network of the
  previous checkpoint (15.3).
- The gain of eight iterations is smaller than that of the first four: the network after
  iteration 4 scored 71.5 % against the network it started from, the network after iteration 12
  scores 58.2 % against the one of eight iterations before. Two readings fit, and this match
  cannot tell them apart: the first iterations repair what the baseline's games could not
  teach, which is the cheap part; or the dose of an iteration is too small for the later ones.
- As Sente 56 won, 15 no winner, 29 lost; as Gote 48, 10, 42. The games have 3,908 plies on
  average, and 25 of the 200 reach the move limit: one game in eight has no winner, as before.

## 12. Where the games are won (A)

From the records of the three matches between two searches (`where.py`, no GPU;
`probe/where.json`). In the tables "a" is the newer network. A game here starts with two royals
a side (king and prince), so the first royal's fall does not end it.

| Match (a against b) | Games | A royal falls | The first royal falls at ply, median (quartiles) | Pieces on the board then, of 804 | a takes the first royal | a is ahead in material at ply 250, 500, 1,000 |
| --- | --- | --- | --- | --- | --- | --- |
| After 4 against stage A | 100 | 95 % | 646 (398 to 1,294) | 458 (254 to 566) | 71.6 % ± 4.6 | 66 %, 66 %, 68 % |
| After 12 against stage A | 200 | 96 % | 666 (339 to 1,770) | 452 (238 to 570) | 75.5 % ± 3.1 | 64 %, 70 %, 73 % |
| After 12 against after 4 | 200 | 94 % | 646 (372 to 1,334) | 466 (270 to 550) | 61.9 % ± 3.5 | 52 %, 55 %, 59 % |

| Match | After a takes the first royal: a wins, no winner, b wins (games) | After b takes it: b wins, no winner, a wins (games) | Score of the taker: a | b | Difference | Plies from the fall to the end, median (quartiles): a took it | b took it |
| --- | --- | --- | --- | --- | --- | --- | --- |
| After 4 against stage A | 82 %, 6 %, 12 % (68) | 56 %, 7 %, 37 % (27) | 85.3 % ± 4.0 | 59.3 % ± 9.1 | 26.0 ± 9.9 | 935 (142 to 3,296) | 1,342 (268 to 3,356) |
| After 12 against stage A | 78 %, 9 %, 13 % (145) | 62 %, 9 %, 30 % (47) | 82.4 % ± 2.9 | 66.0 % ± 6.6 | 16.5 ± 7.2 | 1,367 (363 to 4,421) | 704 (261 to 3,479) |
| After 12 against after 4 | 68 %, 9 %, 23 % (117) | 61 %, 6 %, 33 % (72) | 72.6 % ± 3.9 | 63.9 % ± 5.5 | 8.8 ± 6.7 | 1,199 (449 to 2,716) | 1,871 (701 to 3,322) |

The score of a match splits into the two parts. With the share of first royals that a takes and
the two tables of what follows, a's score is rebuilt to within two points (73 %, 71 %, 59 %).
Setting one part even shows what the other is worth:

| Match | a's score | If both converted the first royal alike | If both took the first royal equally often |
| --- | --- | --- | --- |
| After 4 against stage A | 71.5 % | 60 % | 63 % |
| After 12 against stage A | 69.8 % | 62 % | 58 % |
| After 12 against after 4 | 58.2 % | 54 % | 54 % |

- **The gain is in both parts, about half each.** Against the network of stage A the networks of
  self-play take the first royal in three games of four, and they also make more of it: 82 to
  85 % of the points after taking it, against 59 to 66 % for the network of stage A after it
  takes it. Either part alone would give about 60 %.
- **From iteration 4 to iteration 12 the part that is measured is the first royal.** The newer
  network takes it in 61.9 % ± 3.5 of the games, which is beyond three standard errors; what it
  makes of it is 8.8 points ± 6.7 more than the older one, which is not beyond two. Half the gain
  of eight points comes from each part by the arithmetic, but only the first is shown.
- **The lead comes early against stage A, and slowly between the two networks of self-play.**
  Against the network of stage A the newer network is ahead in material at ply 250 in two games
  of three (the openings end at ply 24). The network after 12 is ahead of the one after 4 in
  52 % of the games at ply 250, 55 % at ply 500 and 59 % at ply 1,000.
- **Most of a game is played after the first royal has fallen.** It falls at about ply 650, on a
  board that still holds 450 to 470 of the 804 pieces, and the game then goes on for a median of
  700 to 1,900 plies; a quarter of the games go on for more than 2,700 to 4,400 plies after it.
  A game between two searches has a median of 2,500 to 3,000 plies and a mean near 4,000.

What this says to the mix: the positions from which E episodes start (a royal has fallen) are
the phase in which three quarters of the plies of real games are played, and where half the gain
against stage A was made; the phase before it, which O and M episodes cover, decides who takes
the first royal, and it is the part in which the later iterations are shown to gain. Neither
part can be dropped. Section 15.2 comes back to it.

## 13. The size of the network (B)

### 13.1 What was trained

The trunk R at size S (width 128, 8 blocks, 1.1 million parameters) and at size M (width 192,
12 blocks, 3.0 million), each from fresh weights, on the same rows (`size.py`; `RUN/size`):

- the rows of iterations 1 to 12 without the last 4 of the 32 record files of every iteration
  (2.66 million rows), and rows of stage A at 27 % of the window, which is how the window of
  iteration 13 would mix them;
- held out: 60,000 rows of those last record files, 5,000 an iteration (19,746 of them in
  episodes with a real result), and 60,000 rows of chunk c00 of the baseline's games, which no
  network trained on;
- everything else as the network of stage A and the loop: the same inputs and heads, the losses
  of the loop, batches of 256, 300 steps of warm-up and a cosine from 1e-3 to a twentieth of it.

Four runs: S and M with 24,000 steps, S again with another seed, and M with 11,500 steps, which
is the number it makes in the 57 minutes that S needs for 24,000.

### 13.2 Held-out rows

| Network | Steps | Minutes | Self-play, held out: value loss | policy loss | first move | AUC of the value against real results | Baseline, held out: value loss | policy loss | first move | AUC of the value against real results |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S | 24,000 | 57 | 0.3868 | 5.0710 | 28.4 % | 0.976 | 0.4705 | 5.0191 | 75.4 % | 0.877 |
| S, second seed | 24,000 | 57 | 0.3873 | 5.0715 | 28.2 % | 0.975 | 0.4705 | 5.0188 | 76.2 % | 0.877 |
| M | 24,000 | 119 | 0.3858 | 5.0651 | 28.3 % | 0.976 | 0.4679 | 5.0071 | 77.5 % | 0.879 |
| M, the time of S | 11,500 | 57 | 0.3871 | 5.0791 | 26.3 % | 0.975 | 0.4698 | 5.0322 | 73.3 % | 0.878 |

A constant guess has a value loss of 0.795 and 0.790; material has an AUC of 0.910 and 0.812.
By the distance to the end the four networks do not differ in the third decimal (0.997, 0.996,
0.993 and 0.875 to 0.878 more than 1,024 plies before the end, on the rows of self-play); the
calibration error is 0.023 to 0.025 for all four.

- **At equal steps M is ahead by very little.** 0.001 to 0.003 in the value loss and 0.006 to
  0.012 in the policy loss. The two seeds of S differ by 0.0005, so the difference is real, and
  it is about what S gains from its last 4,000 to 8,000 steps.
- **At equal time M is behind**: its policy loss is 0.008 to 0.013 above that of S, and its
  first choice is a target move 2 points less often.
- On these numbers alone I would have said that M is not worth its cost. The matches say
  otherwise.

### 13.3 The matches

The search on both sides, 64 simulations a move, the openings with both colours, the rules alone
(`size.py match`).

| Match | Won | No winner | Lost | Score | Mean plies |
| --- | --- | --- | --- | --- | --- |
| M against S, both 24,000 steps | 39 | 41 | 19 | 60.1 % ± 3.7 | 6,213 |
| M against the second seed of S, both 24,000 steps | 51 | 28 | 21 | 65.0 % ± 4.0 | 5,659 |
| The two together | 90 | 69 | 40 | 62.6 % ± 2.7 | 5,934 |
| M with 11,500 steps against S with 24,000 (equal time) | 23 | 42 | 35 | 44.0 % ± 3.8 | 6,447 |
| M with 24,000 steps against the network of the series after iteration 12, first run | 27 | 22 | 51 | 38.0 % ± 4.2 | 4,806 |
| The same match, second run | 21 | 33 | 46 | 37.5 % ± 3.9 | 5,373 |

- The first match has 99 games: my script took the comment line of the openings file for an
  opening, so the last opening was played with one colour only. Corrected before the others.
- **M is clearly ahead of S at equal steps and equal rows**: 62.6 % ± 2.7 over 199 games,
  against two networks of size S that differ only in their seed. I played the second match
  because the first could have been the luck of one seed; it is not.
- Where M wins (`where.py`): it takes the first royal in 57 % of 81 games and 56 % of 87, which
  is within the error of an even share, and after taking it M wins 57 % and 71 % of the games,
  where S after taking it wins 37 % and 42 %. The audits of the records show no single cause:
  royals left to be taken do not separate the two (6.5 against 12.7 per 100,000 plies in the
  first match, 19.4 against 11.3 in the second); the mean loss of a capture is a little lower
  for M in both (0.22 against 0.25 pawns, 0.26 against 0.32).
- **At equal time of training M is not ahead**: 44.0 % ± 3.8 with half the steps, which is
  below an even score by one and a half standard errors. Here the match and the held-out losses
  agree. M's lead is the lead of a network that has had the same number of steps, at twice the
  time; in the loop the steps are the smaller part of the cost (20 of about 180 minutes of an
  iteration at M) and the plies the larger.
- **The M trained from fresh weights is behind the network of the series**: 38.0 % and 37.5 %.
  It is about as far behind the network after iteration 12 as the network after iteration 4 is
  (41.8 %, section 11.2). Since M beats the S of the same training by 62.6 %, an S trained this
  way would be further behind still: the series' network owes much to its longer training,
  the four hours of stage A and twelve iterations, and M makes up about half of it by its size.
- This match was played twice, and not by intent. A waiting job that I believed dead (the report
  of 16:15 said that both jobs had ended; they had not, one was caught in a wait that matched its
  own command line) started the match at the same moment as the job that replaced it, into the
  same folder. Each process counted its own games, so both scores stand; they are two plays of
  the same 100 openings and not 200 independent games. The record files were written by both at
  once and are not usable, so this match has no line in the tables of `where.py`. The other
  matches were each played by one process.
- Networks trained for an hour or two from scratch play less decisive games than those of the
  loop: 35 % of these games have no winner, against 12 % between the networks of the series.
- **At equal steps the held-out losses did not predict the matches.** Two networks whose losses
  differ in the third decimal are 60 to 65 % apart in play. I take from it that for a question
  of size or of the trunk the losses are not enough and a match is needed.

### 13.4 What M costs

| | S | M | M to S | L, fresh weights | Attention (trunk H) at size M, fresh weights |
| --- | --- | --- | --- | --- | --- |
| Parameters | 1.1 M | 3.0 M | | 6.7 M | 3.3 M |
| Training, rows a second | 1,787 | 857 | 2.08 times the time | not trained | not trained |
| Training, peak memory | 6.2 GiB | 12.5 GiB | | | |
| The server under the load of an iteration, evaluations a second | 5,882 | 2,791 | 2.11 times the time | 1,695 | 1,851 |
| Plies a second at the 23.0 evaluations a ply of iteration 12 | 256 | 121 | | 74 | 80 |
| Plies a day, self-play alone | 22.1 million | 10.5 million | | 6.4 million | 6.9 million |

- The speed through the server is measured under the load of a whole iteration (`size.py
  loaded`): the plan of iteration 12 with the threads and options of the loop, the server's
  count over 5 minutes. The server is then busy all the time with 500 positions a batch. The
  network after iteration 12 gives 5,875, the same as the fresh S, as it should. (A first
  measurement played 160 episodes to their end and showed 88 and 67 plies a second: its last
  games ran alone and the server waited. It is not used.)
- An iteration of the series took 86 minutes: 77 of self-play at 222 plies a second over the
  whole of it, and 10 for the network. At size M that is about 162 and 20 minutes: **16.7
  iterations a day at S, about 7.9 at M.**
- L and the attention trunk were not trained. Their cost is in the table, from networks with
  fresh weights.

## 14. Finishing or defending

The question of section 10: the agent's games are longer than the baseline's from the same
positions, and one game in eight between two searches has no winner. Is that because the search
cannot finish a won game, or because it defends a lost one for longer?

**The test** (`endings.py leads`, `finish`; `probe/endings/finish`). Of the 1,562 episodes of
iteration 12, 969 have a searched position that the search values at 0.90 or more for one side
(win less loss). From 400 of these episodes, drawn at random, the first such position is taken:
305 from E episodes, 78 from M, 17 from the others; a median of 230 pieces on the board. Each
position is played out four ways, cut after 2,048 plies: the side ahead and the defender are each
played by the search of self-play with the network after iteration 12, or by the baseline. One
play-out a position and pairing.

| The side ahead | The defender | The side ahead wins | within 256 plies | within 512 | within 1,024 | The defender wins | Cut at 2,048 | Plies of the wins, median (quartiles) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| search | search | 82 % | 23 % | 34 % | 57 % | 2 % | 16 % | 620 (231 to 1,178) |
| search | baseline | 94 % | 43 % | 59 % | 78 % | 0 % | 6 % | 317 (107 to 828) |
| baseline | search | 66 % | 20 % | 31 % | 46 % | 15 % | 19 % | 537 (207 to 1,109) |
| baseline | baseline | 93 % | 37 % | 52 % | 78 % | 2 % | 5 % | 420 (126 to 860) |

No play-out ended without a winner. Position by position, on the share that the side ahead wins:

| Changed | The other side | Difference |
| --- | --- | --- |
| The side ahead: the search in place of the baseline | the baseline defends | +1.0 ± 1.7 points |
| | the search defends | +16.8 ± 2.7 points |
| The defender: the search in place of the baseline | the search is ahead | −12.0 ± 2.0 points |
| | the baseline is ahead | −27.8 ± 2.6 points |

- **It is defending.** Against the same defender the search finishes at least as well as the
  baseline: as often against the baseline (94 % and 93 %) and sooner (a median of 317 plies
  against 420), and far more often against the search (82 % against 66 %, and it loses 2 % of
  these positions where the baseline loses 15 %). Against the same side ahead, the search as
  defender takes 12 to 28 points off the wins within 2,048 plies and doubles the length of the
  games that are still won (620 plies against 317).
- **So the long games are no failure to finish.** The 16 % of the search's own games that are
  cut here are games in which a better defender has not yet lost; whether they are lost later
  this test does not say. Of the positions valued at 0.99 or more (136), the search wins 96 %
  against itself; of those between 0.90 and 0.95 (192), 69 % with 4 % lost and 27 % cut.
- **The horizon, not the play, is what cuts the episodes.** The episodes these positions come
  from ended with a win of the side ahead in 48 % and were cut in 52 %; the same search, given
  2,048 plies from the same positions, wins 82 %.

By the number of pieces on the board (the side ahead wins, within 1,024 plies and within 2,048):

| Pieces | Positions | search against search | search against baseline | baseline against search | baseline against baseline | Plies of the wins of search against search, median (quartiles) |
| --- | --- | --- | --- | --- | --- | --- |
| Fewer than 60 | 30 | 60 %, 80 % | 80 %, 90 % | 27 %, 40 % | 73 %, 93 % | 339 (191 to 950) |
| 60 to 249 | 187 | 68 %, 90 % | 93 %, 99 % | 62 %, 79 % | 89 %, 96 % | 438 (146 to 1,010) |
| 250 or more | 183 | 45 %, 75 % | 62 %, 90 % | 33 %, 56 % | 67 %, 91 % | 854 (516 to 1,350) |

- On boards with 250 pieces or more, a position that the search already calls won takes the
  search a median of 854 plies to win against itself, and fewer than half are won within 1,024.
  An E episode from such a board, with its horizon of 1,024, is cut more often than not even
  when it starts from a won position; that is section 9.1 again, seen from the other side.
- By royals: where the side ahead has two royals and the other one (218 positions), the search
  wins 89 % against itself, in a median of 485 plies. Where both still have two (68), 62 %, in a
  median of 1,118.

Limits: one play-out a position; the positions are the first of their episode with a value of
0.90, so most are just above it (median 0.957); the search here is the search of self-play, with
its noise and its fast moves, not the search of a match.

## 15. What I recommend for days 2 and 3

### 15.1 The size

What is measured (section 13): from fresh weights on the same rows and with the same number of
steps, M beats S by 62.6 % ± 2.7 in play, though the held-out losses differ in the third decimal
only; and M costs 2.1 times the time, in self-play and in training alike, so a day has about 8
iterations at M where it has 17 at S.

What that does not yet say is which is stronger after the same days of the machine. Two things
bear on it:

- **The gain of an iteration is falling.** The first four iterations were worth 71.5 % against
  their start, the next eight 58.2 %. If that goes on, the eight more iterations a day that S
  can run are worth less than what M is ahead at equal rows, and M is the better use of days 2
  and 3. If the gain of an iteration held at the level of iterations 5 to 12, S would be level
  again after about a day and a half. Nothing here measures which it is.
- **A series at size M needs a network of size M to start from**, and it has to be at least as
  strong as the network after iteration 12, or the change gives up what day 1 gained. The M of
  section 13, with two hours of training from fresh weights, is not: it scores 38 % against the
  network of the series (13.3). A change today would put the series back to about where it was
  after iteration 4. An M that is level would need a training of the length the series' network
  has had, 150,000 steps and about 12 hours at size M, and then a match to show it; that is
  half a day and more before the first iteration at M.

**I recommend size S for day 2, and a rule for day 3.** Over the two days that are in view the
two sizes come out about even on the numbers we have, and the change has a risk that staying
has not: nothing of size M has run in the loop yet. But the case for M grows with every day in
which S gains less, and the checkpoint of day 2 measures exactly that:

- If the network after day 2 scores less against the checkpoint of day 1 than M's lead at equal
  rows (62.6 %), a day of S is by then worth less than the size, and day 3 begins with an M
  trained from fresh weights on the window of that moment, for as many steps as the series'
  network has had. The series changes to it only if it wins a match of 200 games against the
  network of size S.
- If the day gains more than that, S goes on, and the question comes back at the next
  checkpoint.

The rule assumes that M's lead at 24,000 steps holds at 150,000; the match before the change is
there to catch it if it does not. The match at equal time (44.0 % ± 3.8 for an M with half the
steps) says the same from the other side: M is ahead only once it has had the steps, so a
shorter training of M is no way to make the change cheaper. I would not train L or the attention trunk now: they cost 3.5
and 3.2 times S a ply (13.4), and M has to be settled first.

### 15.2 The mix

**A condition to replace the second one.** The method moves from B1 to B2 when (1) the value
predicts the real result of unseen episodes clearly better than material does, and (2) endgame
episodes end with an exact result at least as often as the baseline's from the same starts. You
are right that (2) cannot be what we want: section 14 shows that the agent's episodes end less
often because its defender is better, so (2) moves away as the agent improves. What (2) meant
to ask is whether the agent can bring a won endgame home. I propose to ask that against a
defender that does not get stronger with the agent:

> (2′) From positions of the latest iteration that the search values at 0.90 or more for a
> side, the search as the side ahead, against the baseline as the defender, wins within 1,024
> plies at least as often as the baseline does from the same positions; "at least as often" is
> not lower by more than two standard errors of the difference, position by position.

It is two of the four pairings of section 14, from 400 positions: 9 minutes on the GPU and half a
minute on the CPU. Today it reads 77.8 % against 77.5 %, a difference of +0.2 ± 2.4 points (and
+6.5 ± 2.7 within 512 plies, +1.0 ± 1.7 within 2,048): met.

Condition (1) on the unseen rows of iteration 12, by the distance to the end of the episode:

| Plies before the end | Up to 64 | 65 to 256 | 257 to 1,024 | More than 1,024 | All |
| --- | --- | --- | --- | --- | --- |
| AUC of the value against the real result | 0.989 | 0.992 | 0.989 | 0.907 | 0.979 |
| AUC of material | 0.989 | 0.983 | 0.948 | 0.722 | 0.935 |

Met everywhere but in the last 64 plies, where material is as good as anything (the class that
T8 watches). So with (2′) in place of (2), both conditions hold at this
checkpoint, and by the method's own rule the move to B2 is due.

**What I recommend: B2 from day 2.** The reasons, and what speaks against it:

- For: section 12. The part of the gain that is shown for iterations 5 to 12 is in who takes the
  first royal, and that is decided in the phase that O and M episodes cover, which has 30 % of
  the plies in B1 and 60 % in B2. Section 14: the endgame is not failing; the agent finishes as
  well as the baseline and defends much better. The reason for an endgame-first mix was that
  nothing could be learnt before the endgame was sound.
- For: O and M episodes are where endgame starts are born (17 % and 38 % of them saw the first
  royal fall in iteration 12). More of them keeps the archive fed from the agent's own play.
- Against: real results come from E episodes and full games only (58 % of the E episodes of
  iteration 12 ended with one, 5 % of the M episodes, none of the O episodes). B2 halves the E
  share, so the rows that are anchored in a real result fall by about half. The value has been
  calibrated on real results all through day 1; that is what could slip.
- Against: no measurement here ranks B1 against B2. A fork of eight iterations each and a match
  between the two would cost a day and most likely end inside its own error (the gain of eight
  iterations was 8 points, and a match of 200 games has a standard error of 3.3). I would not
  spend the day on it.

What I would watch under B2, all of it already in the report of every iteration: the value
against real results on unseen rows by the distance to the end (the table above), T3 and T8 as
they are, the births of endgame starts, and the number of episodes that end with a real result.
If the value against real results more than 256 plies before the end falls below its range of
day 1 for three iterations in a row, go back to B1; I would write that as a reported number and
a rule for the checkpoint, not as a tripwire. If you prefer a smaller step, a mix half-way
(O 10 %, M 35 %, E 45 %, full games 10 %) is the cautious version; the method has no such stage
today.

**Classes of E starts by pieces: my view is not now.**

- The archive does not drift by pieces (9.1), so there is no trend to correct.
- The E starts on full boards are not a fault of the draw. The first royal falls on a board with
  450 to 470 pieces (section 12), so an endgame start on a full board is where the endgames of
  real games begin. Those episodes are cut because a game from there takes long even when it is
  won: a median of 854 plies for the search against itself from a position it already calls won
  (section 14). Over the twelve iterations the starts with 250 pieces or more are 47 % of the E
  episodes and 60 % of the E plies, and 47 % to 66 % of them are cut.
- What a cut costs is anchoring, not correctness, and the anchor reaches less far than the
  horizon: the value target is a lambda-return with a horizon of 128 plies, so a real result at
  the end of an episode shapes the targets of its last few hundred plies only. The continuation
  of a cut episode is covered by the starts of the later classes, which the archive takes from
  the episodes themselves.
- Under B2 the question shrinks with the E share: full-board endgames would take about 18 % of
  all plies in place of 36 %.

If you want more real results from full boards all the same, the change the measurements support
is a horizon by pieces and not a different draw: 2,048 plies for E starts with 250 pieces or
more. From won positions on such boards the search wins 45 % within 1,024 plies and 75 % within
2,048. It costs plies: those episodes get longer, so at the same number of plies there are fewer
of them. I would take that up after a day of B2, with its numbers. The tables by pieces stay in
the report of every iteration.

### 15.3 The checkpoint

What the checkpoint after iteration 12 cost, 6 hours 57 minutes in all:

| Part | Time | What it used |
| --- | --- | --- |
| 200 games against the network of stage A | 4 h 38 min | 52 million evaluations |
| 200 games against the baseline, alongside | 1 h 36 min of those | 9.5 million |
| 200 games of the policy alone against the baseline, alongside | 16 min of those | |
| The weight of the target | 15 min | |
| Play-outs from the starts with a free royal | 57 min | |
| Play-outs near the end, two networks | 66 min | |

Two facts decide what is cheap:

- **The time of a match is the time of its longest games, not the number of its games.** All
  games run at once; a game that reaches the move limit plays 10,000 plies of 64 simulations
  one after another, and that takes 3 hours with 100 games running and more than 4 with 200:
  100 games took 3 h 02 min, 200 games 4 h 14 min and 4 h 38 min. Halving the games saves a
  third of the time and widens the standard error by 40 %.
- **A shorter limit is not a neutral saving.** Counting every game longer than 6,000 plies as
  without a winner, the match against stage A reads 67.8 % in place of 69.8 %, and the match of
  iteration 12 against iteration 4 reads 56.0 % in place of 58.2 %: the stronger side wins late.
  A limit of 8,000 gives 69.8 % and 56.8 % and saves a fifth of the time. I would keep the
  rules alone at 10,000.

**What I propose for every day**, close to your example:

1. 200 games against the network of the previous checkpoint, the rules alone. This is the
   measure of progress; section 11.2 shows why the opponent must move with the agent. With a
   standard error of 3.3 points it shows a gain of the size of iterations 5 to 12 at two and a
   half standard errors; 100 games would not.
2. 50 games against the baseline alongside it (25 openings, both colours), as the check against
   collapse. It adds no time: the first 50 games of the match of iteration 12 were over long
   before the other match.
3. The weight of the target, by the rule: 15 minutes.
4. The two pairings of 15.2 (search and baseline as the side ahead, the baseline defending):
   10 minutes. It is the number condition (2′) reads, and after the move to B2 it says whether
   finishing holds.
5. From the records of match 1, where the games are won (`where.py`), no GPU.

The threads of the worker do not make a match shorter (measured on 2026-12-13, the match of
iteration 12 against iteration 4 for five minutes each): with all 200 games running, 10 threads
of 20 games give 3,693 evaluations a second, 20 threads of 10 give 3,363 and 40 of 5 give 3,265.
With 24 games left, one game a thread is faster than the same games on 10 threads (1.55 against
1.08 plies a second for a game), so a worker that spread its last games over idle threads would
shorten the end of a match; that is a change of the worker and I have not made it.

Dropped from the daily checkpoint: the match against the network of stage A (it no longer tells
two networks apart; once more at the end of day 3, as the fixed yardstick), the 200 games of
the policy alone (every iteration already plays them), and the two sets of play-outs of
2026-12-11 (their questions are answered in sections 4, 9 and 14; on request). That is about
4 h 40 min in place of 6 h 57 min, and nearly all of it is match 1.

### 15.4 In short, and the state

| Question | What I recommend | What it rests on |
| --- | --- | --- |
| Size | S for day 2. M from day 3 if day 2 gains less than 62.6 % against the checkpoint of day 1, and only after an M of equal training has won a match against the S network | 13, 11.2 |
| Mix | B2 from day 2, with condition (2′) in place of (2); no classes by pieces, no other horizon | 12, 14, 9.1 |
| Checkpoint | 200 games against the previous checkpoint, 50 against the baseline alongside, the weight, two pairings of the finishing test; about 4 h 40 min | 11.2, 15.3 |
| Thin boards | Left as they are (your decision) | 9.2, 9.4 |

Not measured: any ranking of B1 against B2; the networks of the loop at size M (the comparison
is from fresh weights, with one to two hours of training); L and the attention trunk in play.

State: nothing of the series has changed since its checkpoint but the weight file, which is
gone. The method document has the new rule for the weight; the mix, the condition and the
checkpoint are proposals and are not in it. The match of iteration 12 against iteration 4 is in
`iter2/0012/strength_0004`, the numbers of section 12 in `probe/where.json`, the networks and
matches of section 13 in `size`, the play-outs of section 14 in `probe/endings/finish`. The
engine is untouched. Tests pass (595 checks). Nothing is running. Days 2 and 3 have not been
started.

## 16. Days 2 and 3

Added on 2026-12-16. Days 2 and 3 ran as one detached run from 02:51 on 14 December to 03:06 on
16 December, 27 steps, without a stop and without a tripwire. The record of each checkpoint is in
[`checkpoints/iter2_0024.md`](checkpoints/iter2_0024.md) and
[`checkpoints/iter2_0036.md`](checkpoints/iter2_0036.md), written and pushed by the run itself.

| | Day 2 | Day 3 |
| --- | --- | --- |
| Iterations | 13 to 24, size S, mix O 10 / M 35 / E 45 / full 10 | 25 to 36, the same |
| An iteration | 86 to 89 minutes (the first 100, beside my trials) | 86 to 89 minutes |
| Against the network of the checkpoint before, 200 games | 109 won, 47 without a winner, 44 lost: **66.2 % ± 2.9** | 85, 60, 55: **57.5 % ± 2.9** |
| Against the baseline, 50 games | 50 won | 50 won |
| Against the network of stage A, 200 games | | 161, 25, 14: **86.8 % ± 2.0** |
| Condition (2′), within 1,024 plies | holds: +3.2 ± 2.4 points | holds: +0.8 ± 2.6 |
| The weight of the target, 1/2 less 1/4 | 0.0059 ± 0.0045 less | 0.0136 ± 0.0071 less |
| The value far from the end under the floor of day 1 | in single iterations (19, 21) | in single iterations (25, 29) |
| The checkpoint took | 5 h 18 min | 8 h 00 min, with the match against stage A |
| Decision of the run | above 62.6 %: day 3 at size S | the plan was done |

The three steps from checkpoint to checkpoint, 69.8 %, 66.2 % and 57.5 %, are 146, 117 and 53
Elo; their sum, 315, is 86.0 %, and the match against the network of stage A gave 86.8 % ± 2.0.

**Where the gain was.** In both matches the newer network takes the first royal little more
often than the older (56 % and 52 %), and wins far more often after taking it than the older
does after taking it (83 % against 46 %, then 69 % against 45 %). On day 1 the gain was half in
who takes the first royal; now it is in what follows.

**What moved the wrong way.** The games get longer (3,908, 5,007, 5,657 plies against the
checkpoint before; 25, 44, 57 of 200 at the move limit), and fewer endgame episodes end (63 % at
iteration 13, 50 % at iteration 36; T4 at 48 % with its limit at 39.4 %). Section 17 is about
that.

**The decisions of 2026-12-16, and what runs.**

- *The weight of the policy target is 1/2 from iteration 37.* The rule now takes the checkpoints
  since the last change together: 0.0066 ± 0.0129, 0.0059 ± 0.0045 and 0.0136 ± 0.0071 pool to
  0.0079 ± 0.0036, 2.2 standard errors (method 4.2).
- *The rule for the size holds at every checkpoint.* 57.5 % is under 62.6 %, so a network of
  size M is being trained from fresh weights. **What I chose for it:** the training the series'
  network has had, in its order: the 101,270 steps of stage A on the rows of the baseline's
  games, then the 4,000 steps of every iteration from 1 to 36 on its window, 245,270 steps in
  all, on one cosine from 1e-3. Every row is passed over as often as the series passed over it
  (about four times, not fifteen), the high learning rate falls on the oldest rows and the last
  steps on the newest, and the two networks differ in size and in the schedule of the learning
  rate, not in what they were shown. The last 4 record files of every iteration are held out;
  the network with the lowest loss on the held-out rows of iterations 25 to 36 is kept. The cost
  of this choice is the steps on the baseline's games, which run at about 570 rows a second,
  slower than the 857 I measured on rows of self-play: about 25 hours in all, not 20. I judged
  that worth it against the other course, 144,000 steps on the rows of self-play alone, because
  a network of size M that loses its match for want of training costs two days at size S.
- *Then:* 100 games against the network of iteration 36; above 50 % the series goes on at size
  M (16 iterations, the weight measured on the new network before the first, the reading "S"
  after the fourth, the checkpoint with 100 games); if not, 24 iterations at size S and the
  checkpoint with 200 games. Then the next two days by the same rules.
- *The periods*, as you confirmed the same day: period after period, with no last one. The run
  ends by a tripwire, by a checkpoint under 45 %, by a reading under 35 %, or by your word
  (`days.py stop`).
- *T6 after a change of size*, as you decided the same day: the policy alone against the
  baseline is compared with the best of the new network's own iterations, not with the 23 % of
  size S (method 6.3). The early reading "S" covers the strength of its first iterations.

## 17. Games that do not end, once more

Added on 2026-12-16, on your five questions. The measurements are from the records of the three
matches against the checkpoint before (12 v 4, 24 v 12, 36 v 24; a is the newer network), from
the records of self-play, and from one set of play-outs. `python/limit.py`; the numbers are in
`probe/limit`. Sections 17.6 to 17.8 answer your message of the same day on why the games are
slow to end. Nothing of the method was changed.

**In short.**

- *Most games at the move limit are decided and not finished.* In about 150 of 200 games of
  every match one side comes to a lead by the value of both searches near ply 1,200 and never
  loses it: in 448 such games the side ahead does not lose once. What has grown is the time from
  that lead to the end: 1,500 plies in the median on day 1, 2,470 on day 3, and 16, 31 and 35
  games in which 8,000 plies were not enough. In those the side behind is taken down from some
  100 to 140 pieces to about 15 and keeps both its royals.
- *Played on for another 10,000 plies, 45 % of them end*, every one for the side that was ahead;
  the rest are open at ply 20,000.
- *The value is right; what is missing is a reason to finish.* In decided positions the search's
  values of its sixteen root moves are within 0.004 of each other.
- *The capture of a royal is not what is missed* (17.6, 17.7). It is among the root moves in 95 %
  to 100 % of the searches and is played when all moves are won. A number of mine in the note of
  this morning said otherwise and was wrong (17.5). In three quarters of the decided games at
  the limit no royal could be taken at all after the lead began.
- *I recommend* (17.8, 17.9): no change of the horizon and none of the mix; T4 reported, with
  the guard at the checkpoint; no change of the move limit on this evidence; and, as the remedy
  to test, a head for the plies to the end with a bonus for the shorter win, tried first on the
  records and then on the positions played on. Nothing of it is done.

### 17.1 The games at the move limit, from their records

| | 12 v 4 | 24 v 12 | 36 v 24 |
| --- | --- | --- | --- |
| Games at the move limit | 25 of 200 | 44 of 200 | 57 of 200 |
| Pieces on the board at the end, median (quartiles) | 70 (47 to 96) | 92 (48 to 116) | 79 (54 to 108) |
| - fewer than 20 | 2 | 3 | 3 |
| - 20 to 49 | 6 | 10 | 8 |
| - 50 to 99 | 11 | 13 | 29 |
| - 100 to 199 | 5 | 18 | 16 |
| - 200 to 399 | 1 | 0 | 1 |
| - 400 or more | 0 | 0 | 0 |
| No royal fell in the game | 11 | 21 | 32 |
| Royals at the end, a v b | 2 v 2: 11, 2 v 1: 7, 1 v 1: 4, 1 v 2: 3 | 2 v 2: 21, 1 v 2: 14, 2 v 1: 5, 1 v 1: 4 | 2 v 2: 33, 1 v 2: 17, 2 v 1: 4, 1 v 1: 3 |
| Value for one side over the last 1,000 plies (mean of both searches): 0.9 or more | 13 | 25 | 27 |
| - 0.5 to 0.9 | 7 | 10 | 16 |
| - under 0.5 | 5 | 9 | 14 |
| The two searches apart by less than 0.2 | 100 % | 100 % | 100 % |
| Plies since the last capture or promotion | 524 (379 to 989) | 332 (116 to 1,008) | 301 (104 to 734) |
| Captures and promotions in the last 1,000 plies | 4 (1 to 7) | 3 (1 to 8) | 6 (1 to 12) |
| - none | 6 | 11 | 11 |
| Pieces on the board at ply 2,000 | 248 (211 to 266) | 256 (196 to 303) | 294 (235 to 319) |
| - at ply 6,000 | 100 (80 to 127) | 124 (79 to 150) | 127 (88 to 163) |
| Plies at which the mover could take a royal and took none | 25 by a, 28 by b: 21 per 100,000 plies; 3 of 25 games with 10 or more; the most in a game 14, 11, 11; free by the audit's count 0 | 32 by a, 47 by b: 18 per 100,000 plies; 3 of 44 games with 10 or more; the most in a game 15, 14, 10; free by the audit's count 0 | 228 by a, 55 by b: 50 per 100,000 plies; 2 of 57 games with 10 or more; the most in a game 229, 21, 7; free by the audit's count 0 |
| - the same in the games that ended otherwise | 250 by a, 68 by b: 60 per 100,000 plies; 6 of 175 games with 10 or more; the most in a game 105, 16, 15; free by the audit's count 6 | 79 by a, 136 by b: 38 per 100,000 plies; 7 of 156 games with 10 or more; the most in a game 32, 14, 14; free by the audit's count 1 | 137 by a, 87 by b: 40 per 100,000 plies; 6 of 143 games with 10 or more; the most in a game 41, 24, 17; free by the audit's count 0 |

The value is the win less the loss of each search's mixed value, for the newer network, as the
searches of a and of b gave it over the last 1,000 plies; the two never differ by 0.2 or more.

| What the game is at its end | 12 v 4 | 24 v 12 | 36 v 24 |
| --- | --- | --- | --- |
| Both searches value it at 0.9 or more for one side | 12 | 22 | 25 |
| Fewer than 50 pieces, no such lead | 8 | 8 | 8 |
| 50 pieces or more, no such lead, a capture or promotion in the last 1,000 plies | 5 | 13 | 18 |
| 50 pieces or more, no such lead, none in the last 1,000 plies | 0 | 1 | 6 |

| Games one side leads | 12 v 4 | 24 v 12 | 36 v 24 |
| --- | --- | --- | --- |
| Games | 12 | 22 | 25 |
| The side ahead is a (the newer network) | 8 | 16 | 15 |
| It has more royals; as many | 2; 7 | 4; 14 | 7; 14 |
| Royals of the side behind: 1, 2, 3 | 2, 10, 0 | 5, 17, 0 | 8, 17, 0 |
| Pieces of the side ahead | 84 (74 to 102) | 85 (48 to 104) | 82 (51 to 100) |
| Pieces of the side behind | 12 (6 to 16) | 15 (4 to 28) | 18 (7 to 26) |
| Games in which the side ahead could take a royal at some ply and took none | 1 | 5 | 3 |
| Plies since the last capture or promotion | 909 (471 to 1,015) | 418 (192 to 1,559) | 337 (41 to 723) |
| Captures and promotions in the last 1,000 plies | 3 (1 to 6) | 2 (0 to 6) | 8 (2 to 17) |

- **Not thin boards.** 8, 13 and 11 of the games at the limit end with fewer than 50 pieces. The
  growth is on boards of 50 to 200 pieces: 16, 31, 45.
- **About half are led by one side** at 0.9 or more by both searches: 12, 22, 25. The side ahead
  has about 84 pieces and the side behind about 15, and the side behind has two royals in 10 of
  12, 17 of 22 and 17 of 25. The side ahead is the newer network in two thirds of them.
- **The rest are level or leaning**, and that part grows fastest: 13, 22 and 32 games without
  such a lead at the end, on boards of 50 pieces or more in 5, 14 and 24 of them. In 32 of the 57
  games of the last match no royal fell at all.
- **Still being fought.** The median game at the limit had a capture or promotion some 300 to
  500 plies before its end, and 3 to 6 of them in its last 1,000 plies; in 6, 11 and 11 games
  there was none.

### 17.2 A lead that holds: how such games end

The same over all 200 games of a match. A lead begins where the mean value over 200 plies
reaches 0.9 for a side and never again falls under 0.5 for it.

| A lead that holds to the end (the mean value over 200 plies 0.9 or more for a side, never again under 0.5) | 12 v 4 | 24 v 12 | 36 v 24 |
| --- | --- | --- | --- |
| Games with such a lead | 146 of 200 | 158 of 200 | 144 of 200 |
| It begins at ply, median (quartiles) | 1,151 (532 to 2,042) | 1,177 (690 to 2,155) | 1,262 (658 to 2,326) |
| Pieces then: the side ahead | 185 (123 to 238) | 178 (136 to 226) | 189 (120 to 235) |
| - the side behind | 137 (78 to 204) | 140 (94 to 196) | 148 (93 to 208) |
| The side behind has two royals or more then | 92 | 114 | 107 |
| The side ahead wins | 130 | 125 | 106 |
| - within 500 plies of the lead; 1,000; 2,000; 4,000 | 21; 47; 82; 112 | 25; 45; 65; 94 | 16; 27; 49; 73 |
| - plies from the lead to the win | 1,500 (721 to 2,888) | 1,846 (676 to 3,712) | 2,470 (934 to 4,582) |
| The side ahead loses | 0 | 0 | 0 |
| No winner | 16 (16 at the move limit) | 33 (31 at the move limit) | 38 (35 at the move limit) |
| - at the limit: plies since the lead began | 8,523 (7,283 to 9,100) | 8,316 (6,308 to 8,675) | 7,851 (6,037 to 8,822) |
| - pieces of the side behind when the lead began, and at the limit | 144 (85 to 184); 14 (6 to 17) | 96 (58 to 158); 17 (6 to 30) | 112 (58 to 172); 15 (7 to 25) |
| - captures and promotions since the lead began | 302 (128 to 350) | 176 (85 to 276) | 184 (104 to 306) |
| - the side behind had two royals when the lead began | 13 of 16 (of the games won: 79 of 130) | 26 of 31 (of the games won: 86 of 125) | 33 of 35 (of the games won: 73 of 106) |
| The lead is a's (the newer network): games, won, at the limit | 89, 77, 12 | 115, 93, 20 | 87, 65, 20 |
| The lead is b's: games, won, at the limit | 57, 53, 4 | 43, 32, 11 | 57, 41, 15 |
| Plies to the win: a ahead; b ahead | 1,640 (755 to 2,934); 1,416 (708 to 2,434) | 1,732 (573 to 3,634); 2,024 (951 to 3,902) | 2,060 (774 to 4,205); 2,625 (1,047 to 4,966) |

- **The value does not err here.** 146, 158 and 144 games have such a lead; the side ahead wins
  130, 125 and 106 of them and loses none. All the others reach the move limit or, in five
  games, end by repetition.
- **The lead comes early and the win late.** It begins near ply 1,200, with about 185 pieces
  against 140 and, in two thirds to three quarters of the games, both royals of the side behind
  still on the board. From there to the win is 1,500, 1,846 and 2,470 plies in the median, and
  the share won within 2,000 plies of the lead falls from 56 % to 41 % to 34 %.
- **Of the games at the limit, 16 of 25, 31 of 44 and 35 of 57 are such games**: decided some
  8,000 plies before the limit by the value of both sides, and not finished. In them the side
  behind had two royals when the lead began in 13 of 16, 26 of 31 and 33 of 35.

Who is slow? By the side that leads:

| The side ahead | The side behind | Leads | Won within 1,000 plies | 2,000 | 4,000 | Open after 8,000, or at the limit |
| --- | --- | --- | --- | --- | --- | --- |
| iteration 12 | iteration 4 | 89 | 30 % | 54 % | 73 % | 16 % |
| iteration 4 | iteration 12 | 57 | 35 % | 60 % | 82 % | 7 % |
| iteration 24 | iteration 12 | 115 | 31 % | 43 % | 61 % | 24 % |
| iteration 12 | iteration 24 | 43 | 21 % | 35 % | 56 % | 28 % |
| iteration 36 | iteration 24 | 87 | 21 % | 36 % | 54 % | 26 % |
| iteration 24 | iteration 36 | 57 | 16 % | 32 % | 46 % | 28 % |

Within a match the newer network converts a little faster than the older (36 % against 32 %
within 2,000 plies in the last one), and from match to match both get slower. The matches cannot
part the attacker from the defender, since both change together, and the leads of the two sides
are not alike (the weaker side leads less often and, I expect, by more). The finishing test of
the checkpoints can, since its defender is always the baseline: from positions the search calls
won, the search wins within 1,024 plies in 77.8 %, 75.3 % and 66.3 % after iterations 12, 24 and
36, and the baseline as the side ahead, from the same positions, in 77.5 %, 72.0 % and 65.5 %.
Both fall together, against a defender that has not changed. So the positions that the search
calls won have become harder to finish for any attacker, the baseline program included (the
endgame episodes start on fuller boards than on day 1, 17.4). That is not a worse attacker, and
it is not only a better defender. It also says that the search with the network finishes no
faster than the baseline does.

### 17.3 Their last positions, played on

85 last positions of games at the move limit (all 25 of the first match, 30 of the 44 and 30 of
the 57, drawn at random) were played on by the same two networks with the same colours, with the
search of a match, for another 10,000 plies. `limit.py play`. The kinds are those of 17.1, by
what the game was at ply 10,000.

| Match | Games at the limit | Positions played on | Decided | for a | for b | For the side the searches had ahead | Within 1,000 plies more | 2,500 | 5,000 | Plies more of the decided, median (quartiles) | Other ends |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 12 v 4 | all | 25 | 13 | 10 | 3 | 13 | 2 | 3 | 10 | 3,347 (2,769 to 4,309) | move-limit 12 |
| 12 v 4 | lead | 12 | 6 | 3 | 3 | 6 | 1 | 2 | 5 | 3,018 (1,791 to 3,327) | move-limit 6 |
| 12 v 4 | thin | 8 | 5 | 5 | 0 | 5 | 1 | 1 | 4 | 3,383 (3,170 to 4,309) | move-limit 3 |
| 12 v 4 | fought | 5 | 2 | 2 | 0 | 2 | 0 | 0 | 1 | 4,626 (4,111 to 5,142) | move-limit 3 |
| 24 v 12 | all | 30 | 12 | 5 | 7 | 12 | 2 | 4 | 8 | 3,182 (2,175 to 5,395) | move-limit 17, repetition 1 |
| 24 v 12 | lead | 15 | 7 | 3 | 4 | 7 | 0 | 2 | 4 | 3,482 (2,760 to 7,394) | move-limit 8 |
| 24 v 12 | thin | 6 | 2 | 1 | 1 | 2 | 1 | 1 | 2 | 1,928 (1,356 to 2,501) | move-limit 3, repetition 1 |
| 24 v 12 | fought | 9 | 3 | 1 | 2 | 3 | 1 | 1 | 2 | 3,120 (1,848 to 4,750) | move-limit 6 |
| 36 v 24 | all | 30 | 13 | 6 | 7 | 13 | 3 | 7 | 10 | 2,128 (1,211 to 4,771) | move-limit 17 |
| 36 v 24 | lead | 13 | 8 | 4 | 4 | 8 | 2 | 5 | 7 | 1,655 (1,131 to 3,982) | move-limit 5 |
| 36 v 24 | thin | 2 | 1 | 0 | 1 | 1 | 0 | 1 | 1 | 2,128 (2,128 to 2,128) | move-limit 1 |
| 36 v 24 | fought | 10 | 2 | 1 | 1 | 2 | 1 | 1 | 2 | 1,905 (1,354 to 2,456) | move-limit 8 |
| 36 v 24 | still | 5 | 2 | 1 | 1 | 2 | 0 | 0 | 0 | 8,100 (7,362 to 8,838) | move-limit 3 |

Together: of 85 positions 38 end, 21 for the newer network and 17 for the older; of the 40 led
at 0.9 or more 21, of the 16 thin ones 8, of the 24 fought ones 7, of the 5 still ones 2.

- **Nearly half would be decided: 38 of 85 (45 %)**, all by the capture of the royals: 7 within
  1,000 plies more, 14 within 2,500, 28 within 5,000. 46 are at the limit again at ply 20,000,
  and one ends by repetition.
- **Every one of the 38 is won by the side the two searches had ahead at ply 10,000**, also
  where it was ahead by little (under 0.9 in 14 of them, down to 0.33). No game turned.
- **Of the 40 games led at 0.9 or more, 21 are won and 19 are not**, after some 18,000 plies of
  lead.
- **Those that do not end grow quiet.** At ply 20,000 they have 50 pieces in the median (61 to
  86 at ply 10,000), 19 of the 46 are led at 0.9 or more and 19 others have fewer than 50
  pieces; in the two older matches the last capture is then 3,200 and 4,000 plies back, in the
  newest 320.

So the limit does cut games that would be decided, and always against the side that is ahead.
But twice the limit does not end the matter: more than half of them are open after 20,000 plies.

### 17.4 Self-play: the endgame episodes that are cut

| Endgame episodes of iterations | 1-12 | 13-24 | 25-36 |
| --- | --- | --- | --- |
| Episodes | 12,582 | 8,719 | 7,964 |
| Cut at the horizon | 4,848 (39 %) | 3,814 (44 %) | 3,924 (49 %) |
| Pieces at the start, median (quartiles) | 232 (134 to 381) | 235 (132 to 400) | 275 (137 to 436) |
| Pieces at the cut | 156 (86 to 236) | 176 (96 to 261) | 197 (112 to 271) |
| - fewer than 20 | 7 % | 5 % | 5 % |
| - 20 to 49 | 7 % | 7 % | 6 % |
| - 50 to 99 | 15 % | 14 % | 11 % |
| - 100 to 199 | 35 % | 32 % | 30 % |
| - 200 to 399 | 34 % | 41 % | 47 % |
| - 400 or more | 1 % | 1 % | 2 % |
| Value for one side at the cut (mean of the last 16 plies): 0.9 or more | 61 % | 55 % | 54 % |
| - 0.5 to 0.9 | 21 % | 23 % | 25 % |
| - under 0.5 | 18 % | 22 % | 21 % |
| Plies since the last capture or promotion at the cut | 10 (3 to 33) | 10 (3 to 31) | 9 (2 to 28) |
| Captures and promotions in a cut episode | 175 (113 to 223) | 172 (114 to 220) | 178 (122 to 225) |

| Pieces at the start | 1-12: episodes | cut | 13-24: episodes | cut | 25-36: episodes | cut |
| --- | --- | --- | --- | --- | --- | --- |
| fewer than 20 | 388 | 66 % | 226 | 65 % | 191 | 59 % |
| 20 to 49 | 412 | 42 % | 296 | 39 % | 274 | 46 % |
| 50 to 99 | 1,141 | 20 % | 844 | 24 % | 761 | 27 % |
| 100 to 199 | 3,428 | 15 % | 2,370 | 18 % | 1,870 | 18 % |
| 200 to 399 | 4,430 | 41 % | 2,798 | 46 % | 2,381 | 51 % |
| 400 or more | 2,783 | 66 % | 2,185 | 75 % | 2,487 | 78 % |

| Cut episodes: pieces at the cut | 1-12: value under 0.5 | 0.5 to 0.9 | 0.9 or more | 13-24: value under 0.5 | 0.5 to 0.9 | 0.9 or more | 25-36: value under 0.5 | 0.5 to 0.9 | 0.9 or more |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fewer than 20 | 4.6 % | 1.7 % | 1.1 % | 3.1 % | 1.3 % | 0.8 % | 3.2 % | 1.1 % | 0.6 % |
| 20 to 49 | 1.0 % | 1.4 % | 4.5 % | 0.9 % | 1.4 % | 4.5 % | 0.6 % | 1.1 % | 4.1 % |
| 50 to 99 | 1.4 % | 2.2 % | 11.4 % | 1.5 % | 2.2 % | 10.0 % | 0.8 % | 1.4 % | 8.7 % |
| 100 to 199 | 3.8 % | 5.9 % | 25.5 % | 3.9 % | 5.7 % | 22.1 % | 3.6 % | 5.6 % | 20.4 % |
| 200 to 399 | 7.3 % | 9.1 % | 18.1 % | 11.5 % | 12.5 % | 17.3 % | 12.0 % | 15.2 % | 20.2 % |
| 400 or more | 0.3 % | 0.4 % | 0.2 % | 0.6 % | 0.4 % | 0.3 % | 0.6 % | 0.7 % | 0.2 % |

- **The share that is cut rose from 39 % to 44 % to 49 %**, and all of the rise is on full
  boards: of the episodes that start with 200 to 399 pieces 41 %, 46 %, 51 % are cut, of those
  with 400 or more 66 %, 75 %, 78 %. Under 200 pieces little has moved (50 to 99 pieces: 20 %,
  24 %, 27 %; 100 to 199: 15 %, 18 %, 18 %), and episodes that start with fewer than 20 pieces
  are cut in 59 % to 66 %, as before.
- **More than half of the cut episodes are decided by the value at the cut**: 61 %, 55 %, 54 %
  at 0.9 or more for a side. They are cut in the middle of a fight, 9 or 10 plies after the last
  capture, with some 175 captures and promotions behind them.
- **A longer horizon buys fewer real results a ply, not more.** Counting the episodes of
  iterations 25 to 36 as if they had been cut earlier:

| Horizon | Episodes that end | Real results per 1,000 plies | On 200 pieces or more at the start: end | per 1,000 plies |
| --- | --- | --- | --- | --- |
| 256 | 25.7 % | 1.20 | | |
| 512 | 36.0 % | 0.92 | 19.5 % | 0.43 |
| 768 | 43.7 % | 0.80 | | |
| 1,024 | 50.7 % | 0.75 | 35.4 % | 0.43 |

  On full boards the rate is flat between 512 and 1,024 plies, 0.43 results per 1,000 plies; on
  day 1 it was 0.80 and 0.70. Section 17.2 says what a horizon of 2,048 would meet: between two
  searches without noise a third of the leads are won within 2,000 plies.

### 17.5 The two audit numbers

Both are one game. In game 179 of the match of iteration 36 against iteration 24 (at the move
limit, 57 pieces falling to 24 between plies 4,850 and 9,070) the older network, with two
royals, leaves one of them where it can be taken at 197 moves of the newer network between plies
7,200 and 9,072, and the newer network, with one royal, does not take it. The audit counts those
plies twice: as a royal left when all could be kept, for the older side, and as a capture lost,
at the royal's value of about 315 pawns, for the newer.

- **48.1 royals left per 100,000 plies** by the network of iteration 24: 272 in all, 173 in that
  game and 42 in one other. Without the five games with most it is 5.5, as in the other matches
  (4.4 to 14.3).
- **0.557 pawns lost a capture** by the network of iteration 36: 190 captures with a loss of 100
  pawns or more, where the other five readings have 46 to 61; 114 of them are in that game and
  20 in the other. Without losses of 10 pawns or more the mean is 0.050, as in the other
  readings (0.041 to 0.072).
- **What the search did there. I have to correct what I wrote in my note of this morning**, that
  the capture has a prior of 0.2 % and is never looked at. I had read the prior at the wrong
  index of the move list. (The check: at 112 plies at which a royal was taken, the move played
  is a capture of a royal by the index I use now in all 112, and by the one I used then in 2.)
  With the right one: the capture is the first move by prior in every one of the 197 positions
  (0.35, quartiles 0.32 to 0.50), the search looks at it in 180 of them, and it values it at
  −0.25 (−0.36 to −0.20) where the move it plays has 0.00. The royal is not free by the audit's
  count; after the capture none of the mover's royals could be taken in 195 of the 197. The
  other two games with many such plies are alike: a prior of 0.08 and 0.10, looked at every
  time, and valued 0.4 and 0.55 under the move played.

So the search sees this capture and declines it: a royal that can be taken at a price the value
does not think worth paying. Whether it is right, the record cannot say; it is the question of
sections 4 to 7 again. It is one long game of its kind and not a cause of the games at the
limit: over all games a royal could be taken and was not at 20 to 60 plies in 100,000, in games
at the limit no more often than in the others.

### 17.6 A royal that can be taken, in decided positions

Your question of 16 December. A position of a match counts as decided if the game has a lead
that holds to the end (17.2), the ply is after its beginning and the mover is the side ahead; a
position of self-play, where no end holds the lead, if the search's value for the mover is 0.9
or more. Where the capture takes the last royal the root's rule plays it without a search; those
are counted apart. "Looked at" means that the capture is one of the 16 root moves the search
gave simulations to: in a match the 16 with the highest prior, in self-play 16 drawn with noise.
`limit.py captures`; all searches of the matches are read, and of self-play the full ones.

| Decided positions in which the mover can take a royal | Positions | The capture ends the game or the ply is not searched (taken) | Searched, a royal that is not the last | Prior on the capture, median (quartiles) | First by prior | Among the root moves looked at | Played | The capture's value less the best other move's | Both 0.9 or more | Played then | The policy target on it less the prior |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Iteration 12, in the match 12 v 4 | 141 | 77 (77) | 64 | 0.86 (0.75 to 0.91) | 97 % | 100 % | 70 % | -0.01 (-0.25 to +0.00) | 59 % | 100 % | -0.204 ± 0.042 |
| Iteration 4, in the match 12 v 4 | 98 | 54 (54) | 44 | 0.84 (0.80 to 0.89) | 93 % | 100 % | 77 % | -0.00 (-0.04 to +0.00) | 77 % | 91 % | -0.112 ± 0.041 |
| Iteration 24, in the match 24 v 12 | 171 | 93 (93) | 78 | 0.81 (0.56 to 0.90) | 87 % | 97 % | 82 % | -0.00 (-0.01 to +0.00) | 82 % | 90 % | -0.004 ± 0.010 |
| Iteration 12, in the match 24 v 12 | 76 | 32 (32) | 44 | 0.70 (0.68 to 0.85) | 100 % | 100 % | 64 % | -0.02 (-0.33 to -0.00) | 55 % | 100 % | -0.284 ± 0.050 |
| Iteration 36, in the match 36 v 24 | 131 | 65 (65) | 66 | 0.64 (0.28 to 0.87) | 82 % | 98 % | 73 % | -0.00 (-0.05 to +0.00) | 74 % | 90 % | -0.031 ± 0.015 |
| Iteration 24, in the match 36 v 24 | 76 | 41 (41) | 35 | 0.85 (0.65 to 0.92) | 97 % | 100 % | 97 % | +0.00 (-0.00 to +0.00) | 89 % | 97 % | -0.012 ± 0.020 |
| Self-play of iteration 4 | 810 | 669 (669) | 33 | 0.88 (0.84 to 0.90) | 97 % | 97 % | 97 % | +0.00 (-0.00 to +0.02) | 88 % | 100 % | +0.005 ± 0.002 |
| Self-play of iteration 12 | 765 | 648 (648) | 33 | 0.82 (0.73 to 0.87) | 94 % | 97 % | 91 % | -0.00 (-0.01 to +0.00) | 97 % | 94 % | -0.009 ± 0.009 |
| Self-play of iteration 24 | 492 | 394 (394) | 24 | 0.83 (0.66 to 0.89) | 100 % | 100 % | 100 % | +0.00 (-0.00 to +0.00) | 100 % | 100 % | +0.014 ± 0.007 |
| Self-play of iteration 36 | 504 | 377 (377) | 43 | 0.46 (0.18 to 0.83) | 72 % | 95 % | 70 % | -0.00 (-0.00 to +0.00) | 93 % | 79 % | +0.004 ± 0.013 |

| The same in positions that are not decided | Positions | The capture ends the game or the ply is not searched (taken) | Searched, a royal that is not the last | Prior on the capture, median (quartiles) | First by prior | Among the root moves looked at | Played | The capture's value less the best other move's | Both 0.9 or more | Played then | The policy target on it less the prior |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Iteration 12, in the match 12 v 4 | 391 | 27 (27) | 364 | 0.75 (0.51 to 0.84) | 96 % | 100 % | 30 % | -0.25 (-0.39 to -0.11) | 0 % | 100 % | -0.448 ± 0.016 |
| Iteration 4, in the match 12 v 4 | 185 | 18 (18) | 167 | 0.84 (0.75 to 0.88) | 97 % | 97 % | 49 % | -0.23 (-0.44 to -0.06) | 3 % | 100 % | -0.424 ± 0.029 |
| Iteration 24, in the match 24 v 12 | 176 | 15 (15) | 161 | 0.65 (0.34 to 0.81) | 84 % | 99 % | 40 % | -0.15 (-0.32 to -0.04) | 2 % | 100 % | -0.257 ± 0.026 |
| Iteration 12, in the match 24 v 12 | 256 | 13 (12) | 243 | 0.81 (0.74 to 0.86) | 96 % | 99 % | 32 % | -0.27 (-0.39 to -0.12) | 1 % | 100 % | -0.515 ± 0.022 |
| Iteration 36, in the match 36 v 24 | 436 | 20 (20) | 416 | 0.34 (0.11 to 0.53) | 82 % | 96 % | 17 % | -0.25 (-0.38 to -0.11) | 2 % | 83 % | -0.234 ± 0.011 |
| Iteration 24, in the match 36 v 24 | 232 | 15 (15) | 217 | 0.64 (0.37 to 0.80) | 94 % | 99 % | 35 % | -0.23 (-0.37 to -0.05) | 0 % | 100 % | -0.298 ± 0.021 |
| Self-play of iteration 4 | 810 | 4 (0) | 192 | 0.87 (0.83 to 0.92) | 96 % | 100 % | 29 % | -0.31 (-0.45 to -0.15) | 0 % | - | -0.590 ± 0.027 |
| Self-play of iteration 12 | 727 | 3 (0) | 177 | 0.82 (0.74 to 0.88) | 98 % | 99 % | 41 % | -0.23 (-0.37 to -0.08) | 0 % | - | -0.443 ± 0.028 |
| Self-play of iteration 24 | 878 | 1 (0) | 201 | 0.49 (0.32 to 0.70) | 84 % | 100 % | 36 % | -0.12 (-0.25 to -0.04) | 0 % | - | -0.218 ± 0.018 |
| Self-play of iteration 36 | 1062 | 0 (0) | 255 | 0.38 (0.17 to 0.67) | 72 % | 100 % | 27 % | -0.17 (-0.30 to -0.05) | 1 % | 67 % | -0.199 ± 0.016 |

- **It is rare.** After the lead began the side ahead can take a royal that is not the last at
  108, 122 and 101 positions in 81, 95 and 83 games of a match, less than one position a game,
  and takes it at 79, 92 and 82 of them (73 %, 75 %, 81 %). The capture of the last royal is
  played every time.
- **The games at the limit are not games in which a royal stood to be taken.** Of the 16, 31 and
  35 games at the limit with a lead that holds, no royal of the side behind could be taken at any
  ply after the lead began in 13, 23 and 26. The side ahead passed a royal in 2, 4 and 3 of them,
  at 2, 19 and 3 positions.
- **The capture is among the root moves**: in 95 % to 100 % of the searches, by every network
  and in self-play. Its prior is under 1 % in 0 % to 7 % of them.
- **Its prior falls from checkpoint to checkpoint.** For the newer side in decided positions
  0.86, 0.81, 0.64, and it is the first move by prior in 97 %, 87 %, 82 %; in self-play 0.82,
  0.83, 0.46 (24 to 43 searches each: few). In positions that are not decided 0.75, 0.65, 0.34
  in the matches and 0.82, 0.49, 0.38 in self-play.
- **Its value against the other moves.** In decided positions the capture and the best other
  move differ by 0.00 in the median, and both are at 0.9 or more in 55 % to 100 % of the
  searches; the capture is then played in 90 % to 100 % of them in the matches (79 % in the
  self-play of iteration 36, on about 40 searches). In positions that are not decided the search
  values the capture 0.12 to 0.31 under the best other move and plays it in 17 % to 49 %.
- **The policy target.** In decided positions the target has as much on the capture as the prior
  (−0.03 to +0.01 for the networks of iterations 24 and 36 and in self-play): it neither feeds
  the capture nor starves it. (For the networks of iterations 4 and 12 in the matches it has
  0.11 to 0.28 less: their searches still found the capture worse in a quarter of these
  positions.) In positions that are not decided the target has 0.20 to 0.59 less
  on it than the prior. That is where the prior is taken down, and it is taken down because the
  search finds the capture worse there, not because it finds all moves alike.

**The prior on the capture at the 230 fixed starts** (a royal that is free by the audit's count;
138 of them open, the network's value within 0.9):

| The network after | Prior on the capture, all 230 starts | The 138 open starts |
| --- | --- | --- |
| stage A | 0.937 | 0.952 |
| iteration 1 | 0.908 | 0.926 |
| iteration 4 | 0.861 | 0.872 |
| iteration 8 | 0.867 | 0.863 |
| iteration 12 | 0.851 | 0.844 |
| iteration 16 | 0.799 | 0.775 |
| iteration 20 | 0.821 | 0.795 |
| iteration 24 | 0.809 | 0.774 |
| iteration 28 | 0.777 | 0.731 |
| iteration 32 | 0.693 | 0.626 |
| iteration 36 | 0.744 | 0.680 |
| mean of iterations 1 to 12 | 0.867 | 0.871 |
| mean of iterations 13 to 24 | 0.819 | 0.794 |
| mean of iterations 25 to 36 | 0.741 | 0.684 |

It falls by half a point an iteration, steadily since stage A: by 0.0047, 0.0041 and 0.0056 an
iteration on days 1, 2 and 3 (0.0075, 0.0064, 0.0082 at the open starts). At these starts the
capture is still the move with most of the prior by far.

**How far apart the root moves are** (`limit.py roots`, every 21st ply of every game):

| | Searches read | The best move's value, median | The best less the median of the 16 moves | The median move within 0.01 of the best | Moves at 0.9 or more | The move played has the best value | It is the first by prior |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Iteration 12, in the match 12 v 4: the side ahead in decided positions | 6111 | 0.988 | 0.005 (0.001 to 0.017) | 65 % | 84 % | 41 % | 35 % |
| Iteration 4, in the match 12 v 4: the side ahead in decided positions | 3175 | 0.994 | 0.004 (0.001 to 0.011) | 73 % | 91 % | 44 % | 42 % |
| Iteration 24, in the match 24 v 12: the side ahead in decided positions | 9304 | 0.990 | 0.003 (0.001 to 0.010) | 75 % | 89 % | 47 % | 38 % |
| Iteration 12, in the match 24 v 12: the side ahead in decided positions | 3964 | 0.986 | 0.007 (0.001 to 0.031) | 56 % | 78 % | 45 % | 36 % |
| Iteration 36, in the match 36 v 24: the side ahead in decided positions | 7980 | 0.985 | 0.004 (0.001 to 0.013) | 70 % | 85 % | 46 % | 39 % |
| Iteration 24, in the match 36 v 24: the side ahead in decided positions | 5360 | 0.986 | 0.005 (0.002 to 0.018) | 64 % | 84 % | 55 % | 34 % |
| Iteration 12, in the match 12 v 4: all other positions | 12469 | 0.016 | 0.052 (0.017 to 0.111) | 18 % | 2 % | 57 % | 29 % |
| Iteration 4, in the match 12 v 4: all other positions | 15401 | -0.584 | 0.086 (0.021 to 0.191) | 18 % | 0 % | 68 % | 28 % |
| Iteration 24, in the match 24 v 12: all other positions | 14520 | -0.137 | 0.055 (0.020 to 0.116) | 16 % | 2 % | 66 % | 27 % |
| Iteration 12, in the match 24 v 12: all other positions | 19848 | -0.762 | 0.031 (0.007 to 0.092) | 30 % | 1 % | 58 % | 33 % |
| Iteration 36, in the match 36 v 24: all other positions | 18934 | -0.178 | 0.049 (0.017 to 0.102) | 18 % | 1 % | 64 % | 24 % |
| Iteration 24, in the match 36 v 24: all other positions | 21534 | -0.486 | 0.048 (0.012 to 0.118) | 23 % | 1 % | 66 % | 30 % |

In a decided position the median of the 16 root moves is within 0.004 of the best one, and in
two searches of three within 0.01; elsewhere the distance is 0.05. With 64 simulations on 16
moves that is nothing the search can choose by.

### 17.7 Your reading, against the records

The reading has two halves, and the records part them.

**What holds.**

1. *Nothing prefers the faster win.* Measured twice: the time from the lead to the win grows
   while the lead is never lost (17.2), and in decided positions the search's values of the root
   moves are within 0.004 of each other (17.6). A cut episode ends in a bootstrap, so the time
   to the end enters no target. (The move limit is reached in an episode now and then, in 2 to 5
   of some 1,600 an iteration, as a draw; too few to act.)
2. *In decided positions the target does nothing for the capture of a royal*: it has as much on
   it as the prior.
3. *The prior on the capture falls over the iterations*: 0.94 to 0.74 at the fixed starts.

**What does not.**

4. *The capture is not lost to the search.* It is among the root moves in 95 % to 100 % of the
   searches. The 0.2 % was my error (17.5), and your reading was built on it; I am sorry for
   that.
5. *When every move is near 1 the capture is still played*, in 90 % to 100 % of the searches in
   the matches.
6. *The prior falls for another reason*: in positions that are not decided the search rates the
   capture a quarter point under the best other move, and the target follows the search.
7. *The games at the limit are not made of captures passed.* In three quarters of them the side
   ahead could take no royal at any ply after its lead began.

So the long games are long because the side ahead does not get to the royals, not because it
will not take them. The side behind is brought from some 100 to 140 pieces to 15 in 8,000 plies
and keeps both royals; captures and promotions come at some 25 in 1,000 plies over the lead and
at 3 to 6 in the last 1,000, and the side ahead has nothing that tells it which of sixteen won
moves brings the end nearer.

### 17.8 The two remedies

**b. Captures of a royal always among the sampled root moves.** The records speak against the
need, so I leave it out as a remedy: the capture is among them already in 95 % to 100 % of the
searches, the positions are less than one a game, and it would not touch the games at the limit.
It would be a search option of an hour's work. What I would do instead is watch the number: the
share "looked at" and the prior, from the records of every checkpoint, with the command that
made the tables above. If the prior goes on falling at half a point an iteration the share will
fall too, later.

**a. A head for the plies to the end, and a bonus for the shorter win.** This one answers what
was measured. What Leela Chess Zero does, from its source and not from memory:

- The head gives one number a position, not negative, the moves left in the game. It is trained
  with a Huber loss on the values divided by 20, with a weight of its own in the sum of the
  losses (`lczero-training`, `tf/tfprocess.py`).
- In the search (`lc0`, `src/search/classic/search.cc`, `GetMUtility`) a child's value gets a
  bonus: the child's moves left less the parent's, times a slope, capped (`MovesLeftSlope`
  0.0027, `MovesLeftMaxEffect` 0.0345, so the cap is reached at a difference of 13), with the
  sign that favours the shorter game for the side that wins and the longer for the side that
  loses, scaled up with the size of the value, and only where the parent's value is beyond a
  threshold (`MovesLeftThreshold` 0.8). The bonus is added to the value, not to the term of the
  prior.
- The pull request that brought it (lc0 #961, merged in March 2020) says what it is for: "This
  fixes the problem of trolling where lc0 either throws away pieces when losing or doesn't make
  progress when winning." Your memory is right. In which release it first came I could not
  confirm.

Four things are different here, and each is part of what it would take:

1. *Half of the endgame episodes are cut.* A head trained only on the episodes that end sees the
   fast endings and none of the slow ones: 374 to 648 episodes an iteration end by the capture
   of the royals, with 290 plies in the median and 1,800 at the 95th percentile, 180,000 to
   255,000 plies an iteration. It would call a position short for the very games that do not
   end. So the cut episodes have to count as what they are, "later than this": a head over
   classes of plies to the end (spaced by the logarithm, up to the move limit) with a loss that
   takes an ended episode as its class and a cut one as a lower bound.
2. *The scale.* In chess 13 plies are much. Here the way from the lead to the win is 1,500 to
   2,500 plies, and two root moves differ by little against the head's own noise. The bonus
   would go by the difference of the logarithms. Whether the difference between sister moves is
   signal at all is the first thing to test.
3. *Whether the bonus enters the policy target.* If it acts in the choice of the move only, the
   policy never learns to finish and the search has to find the way at every move with 64
   simulations. If it enters the target (as it does in Leela, whose target is the visits), the
   policy learns it, and a head that is wrong teaches the policy wrong. This is a change of 4.2
   of the method and yours to decide; the test below does not need it.
4. *The side that loses.* Leela also prefers the longer loss. Here the defence is not what is
   lacking; I would give the bonus to the side ahead only, at first.

**What it would take.** The head (a few thousand weights off the body), the target made from the
records when the rows are made (the format of the records does not change), a loss with a small
weight, one more number a position from the server, and the bonus in the search of `az` as an
option that is off by default; tests for each. About two days of work. The engine is not
touched. The head can be trained alone on the trunk of the series' network as it is, from the
records on disk, in about an hour of the GPU: the first test needs no self-play and changes
nothing in the series.

**The test, on the positions that are being played on.**

- *Step 0, records only.* Train the head on the frozen trunk of iteration 36 on the episodes of
  iterations 21 to 36, with episodes held out. Does it order positions by the real plies to the
  end? In the games of the three matches with a lead that holds: does its number fall as the
  lead goes on, and is it higher in the games that reach the limit than in those that are won?
  If it cannot tell these apart, the remedy ends here.
- *Step 1, play.* The 85 last positions of games at the limit, for which 17.3 is the arm without
  the bonus (the same networks, the same seeds), and the 400 positions of the checkpoint's
  finishing test, against the baseline. The side ahead plays with the bonus and without. The
  numbers: the share won within 1,000, 2,000, 4,000 and 10,000 plies, the plies to the win, and
  the leads lost (the value for the side ahead under 0.5, or the game lost): the bonus must not
  cost a win. I would name the limits before the test and not fit them: more wins within 2,000
  plies by more than two standard errors, and no more leads lost than without.
- *Step 2*, only after that and only on your word: in self-play.

For (b) the same positions would do, in an hour; I expect no difference.

**What I looked at and do not propose:** a discount, so that a win far off is worth less in the
value target. It needs no head, but it changes what the value says, and the value is the one
thing here that is right (no lead lost in 448); it cannot be switched off, and it cannot be
tested without training the network anew.

Sources for Leela Chess Zero:
[params.cc](https://raw.githubusercontent.com/LeelaChessZero/lc0/master/src/search/classic/params.cc),
[search.cc](https://raw.githubusercontent.com/LeelaChessZero/lc0/master/src/search/classic/search.cc),
[pull request 961](https://github.com/LeelaChessZero/lc0/pull/961),
[tfprocess.py](https://raw.githubusercontent.com/LeelaChessZero/lczero-training/master/tf/tfprocess.py).

### 17.9 What I recommend

On the points of your first order, with the numbers above. Nothing of it is done.

**1. The horizon of endgame episodes on full boards: leave it at 1,024.** I had named 2,048, and
the numbers speak against it. On boards of 200 pieces or more an episode gives 0.43 real results
in 1,000 plies at a horizon of 512 and of 1,024 alike (17.4). Between two searches without noise
a third of the leads are won within 2,000 plies (17.2), so 2,048 would not reach most of them
either. And the value at the cut is good: more than half of the cut episodes stand at 0.9 or
more for a side, and of 448 such leads in the matches none was lost, so the bootstrap of a cut
episode is a sound target. A longer horizon buys the same results at the same price a ply, and
fewer starts.

**2. The mix: not back towards B1.** The rule for going back stays as it is (the value far from
the end under the floor of day 1, three iterations in a row); it has not fired. What falls is
the share of endgame episodes that end, and it falls on full boards, where B1 has the same
horizon. Going back would give more episodes of the kind that are cut.

**3. T4: a number that is reported, and the guard at the checkpoint.** T4 stands at 48 % (44 %
at its lowest, in iteration 34) and fires under 39.4 %. On day 3 it fell by about half a point
an iteration, and one iteration's number has a standard error of 2.3 points: it will fire in
the next period or the one after. What it will say then is what this section has measured:
fewer endgame episodes end within 1,024 plies, because the way from a lead to the win is longer,
with a value that is right and a network that gained 58 % in two days. A stop for that tells
nothing new.

- I recommend that T4 be reported and stop nothing, as the free royals since 11 December.
- The guard against a network that cannot finish is then condition (2′) at every checkpoint: the
  search against the baseline as the side ahead, from the same positions, against the same
  defender. It has held three times, but by little: +0.3, +3.2 ± 2.4 and +0.8 ± 2.6 points. The
  search with the network finishes no faster than the baseline program does, which fits 17.6.
- I would add to it one thing: the same 400 positions at every checkpoint (those of iteration
  12), next to the new ones. Today the positions are new each time, and 77.8 %, 75.3 %, 66.3 %
  mix the attacker with the positions; on a fixed set only the attacker changes. It costs one
  more finishing run a checkpoint.
- A lower limit for T4 (a third of the baseline's share, say) would be a limit fitted to what we
  now see; I do not recommend it.

Your answer is wanted before T4 fires. If it fires first, the run stops there as ordered, and
only time is lost.

**4. The move limit of the rules: the evidence.**

- **What the limit cuts.** 25, 44 and 57 games of 200. Of these 16, 31 and 35 were decided by the
  value of both searches some 8,000 plies before (17.2). Played on for another 10,000 plies, 45 %
  end, every one for the side that was ahead; a third within 5,000 plies more; more than half
  are open at ply 20,000 (17.3).
- **What it costs the matches in score: little.** If every game at the limit with a lead that
  holds is counted for its leader, the three scores become 71.8 %, 68.5 % and 58.8 % in place of
  69.8 %, 66.2 % and 57.5 %: a point or two, under one standard error. Both sides have such
  games.
- **What it costs in time: much.** In the last match the 57 games at the limit are 29 % of the
  games and half of the plies.
- **In training it plays no part.** An episode reaches it 2 to 5 times in an iteration.
- **What a higher limit would buy.** At 20,000 plies somewhat under half of these games would
  end and the match would take about a third longer, for a score that moves by a point. A lower
  limit would save time and cut more games that are being won.

The decision is yours. My reading of the evidence: it does not speak for a change of the rule in
either direction. The games at the limit are not games the rule ends too early; they are games
our networks do not know how to end, and most of them stay so at twice the length. If the side
ahead learns to finish, their number falls by itself, and that number (57 of 200 today) is the
plainest measure of whether a remedy works. Should the time of the checkpoints become the
concern, a match could end a game early by the value for its own purposes without any change of
the rule; I do not propose it now.

**5. In what order.** All of it on your word: T4 first, since the run meets it first; then
step 0 of the plies-to-the-end head (17.8), which needs two days of my work and an hour of the
GPU next to the run and changes nothing in the series; then step 1 on the positions of 17.3.

### 17.10 The state

- The network of size M is in training since 07:11 on 16 December: 58,000 of 245,270 steps at
  14:27, the slow part on the baseline's rows to about 20:00, the end about 08:00 on
  17 December. Then the match of 100 games against the network of iteration 36, the decision on
  the size, and the next two days, by themselves (`days.py status`).
- The numbers of this section are in `probe/limit` of the run (`games_*.json`, `played.json`,
  `episodes.json`, `captures_matches.json`, `captures_selfplay.json`, `roots.json`); the
  commands are in the head of `python/limit.py`.
- Changed in the method on 16 December, on your decisions: the weight of the policy target and
  its rule, the rule for the size and what the M is trained on, the periods, T6 after a change
  of size. Nothing on the games that do not end. The engine is untouched. Tests pass (644
  checks).

## 18. The plies to the end: step 0, and the limits of step 1

Added on the evening of 2026-12-16, on your decisions of that evening: the horizon stays at
1,024; the mix stays; T4 is reported and stops nothing, and the guard is condition (2′) on the
same 400 positions at every checkpoint; the move limit stays at 10,000 and the games at the
limit are reported at every checkpoint; remedy b is left out and its numbers are watched; of
remedy a, steps 0 and 1 go ahead next to the run and step 2 waits for your word.

**In short.**

- *Your decisions are in the method and in the checkpoint* (18.1). On the fixed set condition
  (2′) holds after iterations 12, 24 and 36, by nothing: +0.2, -1.2 and +0.0 points.
- *Step 0: the head carries the signal* (18.2 to 18.5). One linear layer on the frozen network
  of iteration 36 orders 84 % of the pairs of held-out positions by their plies to the end (the
  pieces 77 %), falls as the win comes nearer in 85 % to 89 % of the games won and not in the
  games at the limit, and tells the two kinds apart in the first 250 plies of a lead in 76 % to
  86 % of the pairs. Between the root moves of a decided position it is coarse: about half of
  what it says there is noise.
- *The royal heads we have* (18.6) rise only in the last 250 plies before the win. Between
  sister moves they are sharp and almost free of noise, and silent in most positions. The head
  for 64 plies is the second arm of step 1.
- *One thing was found that changed the design of the bonus* (18.7): a position's number differs
  from the numbers after its moves by three times what the moves differ by among themselves.
  The bonus compares sister moves with each other, not a move with its parent as in Leela.
- *Step 1 is built and its limits are named here, before any game with the bonus is played*
  (18.8, 18.9). Nothing of it touches the series.

### 18.1 What was changed on your decisions

In the method ([`docs/az_training_v0.3.md`](../docs/az_training_v0.3.md), changes 7 and 8 of
2026-12-16, and 3.3, 6.2, 6.3, 6.4), in `python/tkaz/report.py`, `python/checkpoint.py` and
`python/days.py`. The run that is working takes the changes with its next step, since every
step is a process of its own; it was not stopped.

- **T4** is no tripwire any more. The report of an iteration gives the number, the baseline's
  and whether it is under half of it, as "reported".
- **The fixed set.** Every checkpoint plays the finishing test twice: from new positions as
  before, and from the 400 positions of iteration 12 (`probe/endings/finish`), with the
  baseline's play-outs from them kept, so that only the side ahead changes. If the search wins
  within 1,024 plies less often than the baseline by more than two standard errors on the fixed
  set, the checkpoint ends with exit code 3 and the run stops there. On the new positions the
  condition is reported.
- **Games that do not end**, at every checkpoint, from the records of its match: the games at
  the move limit and what they are, the games with a lead that holds with the plies from the
  lead to the win, the score if a lead at the limit counted as a win, and the positions in which
  a royal can be taken, with the prior on the capture and the share the search looks at.
- The two checkpoints that exist were made anew with these parts
  ([`checkpoints/iter2_0024.md`](checkpoints/iter2_0024.md),
  [`checkpoints/iter2_0036.md`](checkpoints/iter2_0036.md)); their matches were not played
  again.

The fixed set so far (the side ahead against the baseline as the defender, cut at 2,048 plies;
the baseline as the side ahead wins 77.5 % within 1,024):

| After iteration | The search wins | within 512 plies | within 1,024 | Loses | Cut | Plies of the wins, median (quartiles) | The search less the baseline within 1,024 | Condition (2′) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 12 | 94.2 % | 58.8 % | 77.8 % | 0.0 % | 5.8 % | 317 (107 to 828) | +0.2 ± 2.4 points | holds |
| 24 | 93.8 % | 58.2 % | 76.2 % | 0.2 % | 6.0 % | 322 (109 to 828) | -1.2 ± 2.5 points | holds |
| 36 | 91.8 % | 58.0 % | 77.5 % | 0.0 % | 8.2 % | 284 (96 to 786) | +0.0 ± 2.5 points | holds |

On the same positions the networks of iterations 12, 24 and 36 finish as often as one another
and as the baseline program: the guard holds, and the yardstick of step 1 starts from zero. (The
row of iteration 24 was added an hour after the rest of this section, when its play-outs were
done.)

### 18.2 Step 0: the head

`python/left.py`; everything is in `probe/left` of the run. Nothing of the series was changed:
the network of iteration 36 is frozen, and the head is one linear layer on the 256 numbers of
its body, the layer the value head reads.

- **Classes.** 26 classes of the plies to the end of the game, spaced by the logarithm, two
  classes for a factor of two (1, 2, 3, 4, 6, 8, 11, 16, ... 8,192 and more). The number the
  search would use is the mean of log2(plies) under the head.
- **Cut episodes as lower bounds.** An episode that ends gives its class. An episode that is cut
  at its horizon gives "this class or a later one": its loss is minus the logarithm of the
  probability of all classes from the bound up.
- **Rows.** One row in four of the self-play of iterations 21 to 36: 1,003,616 rows. The
  episodes are split by a hash: 798,556 rows to train on, 205,060 rows of 1,239 episodes held
  out. Of the held-out rows 21 % are in an episode that ended.
- **Three heads**, to measure the noise: one on all training episodes and one on each half of
  them. What the two halves agree on is in the features; what they do not is noise of the fit.
- **The royal heads** (your first addition). The network has four already: a royal of the mover
  and of the opponent captured within 16 and within 64 plies. They are used as they are. To
  measure their noise the same linear layer was trained anew for these targets, on all episodes
  and on the two halves. The layer trained anew is the network's head again: AUC 0.925, 0.893,
  0.923, 0.895 against 0.927, 0.895, 0.924, 0.896 of the network's, and a correlation of 0.99
  between the two. So its halves measure the noise of the network's own heads.

One thing went wrong on the way and is repaired: my first fit was not converged (it said 2.2 %
of the positions end within 16 plies where 0.5 % do). The bias now starts from the frequencies
of the classes, with the cut rows counted as "later", and the fit runs 40 passes. The numbers
below are from that fit.

### 18.3 Does it order positions by the plies to the end?

On the held-out episodes. "Pairs with a known order": two rows of which the shorter one is in an
episode that ended, so that it is known which is nearer to the end.

| Predictor of the plies to the end | Rank correlation with the real plies (ended episodes) | Pairs with a known order that it orders right |
| --- | --- | --- |
| The head | 0.685 | 84.2 % |
| Pieces on the board | 0.556 | 76.6 % |
| The size of the search's value | 0.520 | 79.3 % |
| The network's head: a royal captured within 64 plies | 0.589 | 76.2 % |

| Real plies to the end | Rows | Plies by the head, median (quartiles) | A royal captured within 64 plies, by the network's head |
| --- | --- | --- | --- |
| 1 to 15 | 919 | 125 (59 to 278) | 0.35 |
| 16 to 63 | 3,234 | 193 (104 to 428) | 0.24 |
| 64 to 255 | 9,952 | 360 (192 to 695) | 0.13 |
| 256 to 1,023 | 16,295 | 737 (408 to 1,386) | 0.06 |
| 1,024 and more | 13,043 | 1,980 (1,320 to 2,588) | 0.02 |

| The game ends within | Rows that have that many plies before their horizon | It does | The head says | AUC |
| --- | --- | --- | --- | --- |
| 16 plies | 201,565 | 0.5 % | 0.5 % | 0.951 |
| 64 plies | 190,123 | 2.1 % | 2.2 % | 0.935 |
| 256 plies | 143,740 | 8.8 % | 9.0 % | 0.908 |
| 512 plies | 79,961 | 21.7 % | 22.5 % | 0.873 |

- **It orders them**, better than the number of pieces, the size of the value or the royal head
  do: 84 % of the pairs. In decided positions (the search's value at 0.9 or more for a side:
  60,186 rows, 42 % in an episode that ended) it orders 79.4 % of the pairs, the pieces 60.7 %,
  the royal head 75.3 %. This is the case that matters, and there the pieces tell little.
- **It is calibrated** on whether the game ends within 16 to 512 plies: where it says 80 % or
  more, 83 % to 91 % end.
- **It is coarse.** The error on ended episodes is 1.69 in log2, a factor of 3.2. It squeezes
  the scale: a position 10 plies from the end is called 125, one beyond 1,024 is called 1,980.
  It tells "soon" from "far", not 300 plies from 400.
- The two halves' heads agree with a correlation of 0.85 over positions.

### 18.4 Along the games with a lead that holds

The games of the three matches in which a side comes to a lead that holds (17.2), at 40
positions a game after the lead began, the side ahead to move. The network is that of iteration
36 for all three matches. "At the limit": the game reaches the move limit with the lead.

| Match | Positions (games won, at the limit) | The head against the plies to the win, rank correlation | It falls as the lead goes on: games won | games at the limit | Royal within 16 plies: rank correlation | rises in games won | at the limit | Royal within 64: rank correlation | rises in games won | at the limit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 36 v 24 | 5,760 (106, 35) | 0.53 | 85 % | 51 % | 0.33 | 69 % | 60 % | 0.38 | 73 % | 57 % |
| 24 v 12 | 6,320 (125, 31) | 0.52 | 86 % | 35 % | 0.39 | 72 % | 45 % | 0.43 | 74 % | 42 % |
| 12 v 4 | 5,840 (130, 16) | 0.48 | 89 % | 12 % | 0.33 | 70 % | 81 % | 0.36 | 76 % | 81 % |

The heads by the real plies to the win, in the games won of 36 v 24 (the other two matches are
alike):

| Real plies to the win | Positions | Plies by the head, median (quartiles) | A royal of the side behind captured within 16 plies | within 64 | Pieces, median |
| --- | --- | --- | --- | --- | --- |
| 1 to 15 | 118 | 186 (86 to 441) | 0.13 | 0.29 | 128 |
| 16 to 63 | 159 | 279 (168 to 435) | 0.04 | 0.16 | 151 |
| 64 to 255 | 755 | 552 (326 to 813) | 0.02 | 0.08 | 168 |
| 256 to 1,023 | 1,332 | 868 (614 to 1,322) | 0.01 | 0.04 | 174 |
| 1,024 to 4,095 | 1,554 | 1,275 (852 to 1,700) | 0.00 | 0.02 | 200 |
| 4,096 and more | 322 | 1,487 (1,017 to 1,828) | 0.01 | 0.05 | 272 |

And the question of 17.8: at the same time since the lead began, does the head tell the games
that will be won from those that will reach the limit? The AUC is the share of pairs, one
position of each kind, in which the game that will be won is rated nearer to its end.

| Plies since the lead began | 36 v 24: plies by the head, games won later; at the limit | AUC of the head | of the royal head (64) | 24 v 12: AUC of the head | of the royal head | 12 v 4: AUC of the head | of the royal head |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 to 249 | 857; 2,000 | 0.86 | 0.67 | 0.81 | 0.64 | 0.76 | 0.64 |
| 250 to 499 | 793; 1,846 | 0.83 | 0.63 | 0.79 | 0.57 | 0.82 | 0.67 |
| 500 to 999 | 961; 1,821 | 0.76 | 0.53 | 0.79 | 0.55 | 0.79 | 0.66 |
| 1,000 to 1,999 | 1,005; 1,612 | 0.72 | 0.49 | 0.74 | 0.50 | 0.77 | 0.63 |
| 2,000 to 3,999 | 1,046; 1,648 | 0.76 | 0.51 | 0.67 | 0.55 | 0.69 | 0.58 |
| 4,000 and more | 918; 1,660 | 0.76 | 0.55 | 0.74 | 0.59 | 0.64 | 0.53 |

- **The head falls as the win comes nearer**, in 85 % to 89 % of the games that are won, and it
  does not fall in the games that reach the limit (12 % to 51 %). It moves with the game and
  not with the clock.
- **It knows early which games will not end.** In the first 250 plies of a lead it calls the
  games that will be won 860 to 910 plies from their end and those that will reach the limit
  1,600 to 2,000, and it tells them apart in 76 % to 86 % of the pairs. The number of pieces
  tells nothing there (AUC 0.3 to 0.5). The remedy does not end at step 0.
- **Its scale is squeezed here too**: 186 plies at 10 from the win, 1,500 at 4,000 and more.

### 18.5 Between the root moves of one position

This is the question the bonus stands on: two root moves of a decided position differ by little,
and the head is coarse. 1,044 decided positions of 87 games of the match 36 v 24 in which
iteration 36 is ahead, up to 12 a game, and the positions after each of the 16 root moves the
search looked at (16,677 moves). The search's values of these moves have a standard deviation of
0.0315 within a position, and the best is 0.0047 above the median (17.6).

| | Between the moves of a position: standard deviation | Range, median | The two halves' heads agree (correlation) | What both carry (signal), standard deviation | Noise of one half | Correlation with the search's value | with the prior's logit | The move played is the nearest | The nearest move less the move played, median (quartiles) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| The head, log2 of the plies to the end | 0.185 | 0.362 | 0.54 | 0.143 | 0.133 | +0.15 | +0.04 | 9 % | 0.11 (0.04 to 0.29) |
| The network's head: a royal of the side behind captured within 16 plies | 0.024 | 0.002 | 0.98 | 0.024 | 0.003 | -0.01 | -0.02 | 7 % | 0.00 (0.00 to 0.01) |
| within 64 plies | 0.027 | 0.013 | 0.98 | 0.026 | 0.004 | +0.01 | +0.01 | 7 % | 0.01 (0.00 to 0.02) |

- **The head differs between sister moves by more than its noise, but not by much more.** The
  moves of a position are 0.185 apart in log2 (a factor of 1.14), with a range of 0.36 (a
  factor of 1.28). Two heads trained on different episodes agree on this with a correlation of
  0.54: the part both carry has a standard deviation of 0.143, the noise of one of them 0.133.
  In the 872 positions without any capture among the moves the correlation is 0.43 (0.110 and
  0.127). The head trained on all episodes has less noise than a half; how much less I did not
  measure.
- **What it says is not what the search already knows.** The correlation with the search's
  value of the move is 0.15 and with the prior 0.04. The move played is the nearest by the head
  in 9 % of the positions, where chance gives 6 %: the search does not choose by it today.
- **A bonus of the size of the cap can turn the choice.** The move played has a score at the
  root that is 0.14 logits above that of the nearest move in the median (0.03 to 0.79), which is
  0.002 in value.
- **One error of the head, found here.** The position after the capture of a royal that is not
  the last is rated *farther* from the end than its sisters, by 0.59 in log2; after any other
  capture the difference is 0.00. There are only two such moves in the sample (both were
  played), so the number is weak, but the direction is plain and has a reason: the positions
  the head was trained on in which a royal has just fallen are positions of a side that still
  has one, far from the end. The royal heads do the same, for another reason: after the capture
  the royal that was attacked is gone, and the sisters still have it attacked (lower by 0.17 and
  0.18). A bonus must not count against the capture of a royal (18.7).

### 18.6 The heads we have: a royal captured within 16 and within 64 plies

Your two questions.

**Do they rise as the win comes nearer? Yes, but late.** In the games won the head for 64 plies
stands at 0.01 to 0.02 beyond 1,024 plies from the win, at 0.03 to 0.04 between 256 and 1,023,
at 0.07 to 0.08 between 64 and 255, at 0.15 to 0.16 between 16 and 63 and at 0.22 to 0.29 in
the last 15; the head for 16 plies at 0.00 to 0.02 until 64 plies before the win and 0.10 to
0.13 in the last 15. Over a whole game they rise in 69 % to 76 % of the games won, against 85 %
to 89 % for the new head, and they rise as often in the games at the limit of the first match
(81 %). At the start of a lead they tell the games that will be won from those at the limit in
64 % to 67 % of the pairs (the new head: 76 % to 86 %), and after 1,000 plies of lead not at
all. They are what they were trained to be: a view of 16 and 64 plies. On the way from the lead
to the win, 1,500 to 2,500 plies, they are silent for all but the last 250.

**Do they differ between sister moves by more than their noise? Yes, clearly, where they speak
at all.** The two halves agree with a correlation of 0.98: the part both carry is 0.024 and
0.026, the noise 0.003 and 0.004. This is far cleaner than the new head (0.54). But the
differences are small and rare: the median range between the sixteen moves of a position is
0.002 for 16 plies and 0.013 for 64. In most decided positions no move brings a royal within
64 plies, and the head says so of all sixteen.

**So the head for 64 plies carries a signal**: sharp and without noise near the capture,
nothing far from it. By your rule it is the second arm of step 1, as it is, without any new
head. Between sister moves it and the new head agree in part (a correlation of 0.61 of the
nearness by the one with the probability by the other, carried by the positions in which the
royal head speaks); far from the capture only the new head says anything. The head for 16 plies
says the same as the one for 64 with a shorter view (0.88 between sisters) and is not a third
arm.

### 18.7 What step 0 says, and what it changed in the design

**The remedy goes on to step 1, with two arms**: the new head, and the network's own head for a
royal captured within 64 plies.

**The bonus compares sister moves with each other.** In Leela a move's bonus is its child's
moves left less its parent's. I had built that, and before fixing its scale I measured it on
the 1,044 positions of 18.5: the head's number after a move less its number before it.

| | After a move less before it: median (quartiles) | Standard deviation | Of the mean over a position's moves | Between the moves of a position |
| --- | --- | --- | --- | --- |
| The head, log2 of the plies | +0.10 (-0.21 to +0.36) | 0.59 | 0.56 | 0.185 |
| A royal within 64 plies | 0.000 (-0.006 to +0.006) | 0.050 | | 0.027 |

A position and the positions after its moves have different sides to move, and the head rates
them apart by 0.56 in log2 from position to position, without a lean to either side (mean
+0.07). That is three times what the moves differ by among themselves. Against the parent's
number all sixteen moves would be beyond a cap of 0.3 on the same side in 24 % of the positions,
and the bonus would tell nothing there. So the bonus of a move is now its number less the
*median* of the numbers of the node's moves that the search looked at: the comparison that 18.5
measured. It also follows that a mean over the visits below a move, as in Leela, would mix
positions of both sides to move; the number of a move is that of the position it leads to, and
nothing deeper.

**The bonus never counts against the capture of a royal** (18.5): for such a move it is not
negative.

### 18.8 Step 1: what is built

- **The search** (`src/search.cpp`, options `--near-slope`, `--near-cap`, `--near-threshold`,
  `--near-win` of `tk-az play`; off by default). Where the root's value is at the threshold or
  more for its mover, a move of the root, and of every node below it at which that side moves,
  gets `slope × (its nearness − the median of its sisters')`, capped, added to its value in the
  choice of the move only. The values that are recorded and the improved policy, which is the
  policy target, are without it, as you ordered for the test. The side behind gets no bonus. A
  move that wins by the rules is as near as can be. A record played with the option says so in
  its game header (flag 8).
- **The server** answers a request that asks for it with two more numbers a position, the
  nearness of a win for the mover and for the opponent; what they are is said by the network
  file. Requests and answers of before are unchanged, and a network of the series has no such
  file.
- **With the option off nothing changes**: the records and the CSV of the new build are byte for
  byte those of the installed one (one thread, the same seed). With the option on and a
  threshold that is never reached, only the flag differs. The run's binaries in `az/build` were
  not rebuilt; the new build is in `az/build_near`.
- Tests: the search (5,476 checks), the worker (19,964,237), the server with both builds (61),
  `tests/test_left.py` (57), `tests/test_train.py` (652); no failure.

**The two arms and their settings**, fixed here and not fitted. One setting an arm; a second
setting after the results would be a new test with limits of its own.

| Arm | The nearness of a move | Slope | Cap | Threshold | A win by the rules |
| --- | --- | --- | --- | --- | --- |
| Plies | minus the mean of log2(plies to the end) under the new head, in the position after the move | 0.1 a unit of log2 | 0.03 | 0.9 | 0 (one ply) |
| Royal | the network's own head: a royal of the side behind captured within 64 plies | 0.6 a unit of probability | 0.03 | 0.9 | 1 |

- *The cap, 0.03 in value (win less loss).* It is the standard deviation of the search's values
  between the root moves of a decided position (0.0315) and near Leela's (0.0345). At the root
  it is one logit of the score in a full search and 0.8 in a fast one. It can turn the choice
  between moves the search values alike (the move played is 0.14 logits above the nearest move
  in the median); it cannot buy a move that the search values 0.06 lower.
- *The slope: the cap is reached at twice the standard deviation of the signal between sister
  moves* (18.5): 0.29 in log2 for the plies, a factor of 1.22; 0.05 in probability for the
  royal head. The same rule for both arms.
- *The threshold, 0.9*, is the value from which a position counts as decided everywhere in
  section 17.
- *What to expect of the plies arm, from 18.5:* the nearest of sixteen moves gets about +0.02,
  and about half of that is noise of the head. Its effect, if it has one, has to come from many
  moves in a row, each leaning a little.

For the positions played on, each network answers with its own head. The head was fitted on the
frozen networks of iterations 24, 12 and 4 as on that of 36, on the same rows:

| Network of iteration | Rank correlation with the real plies (ended episodes held out) | Pairs with a known order that it orders right | in decided positions | The two halves' heads agree | Error in log2 |
| --- | --- | --- | --- | --- | --- |
| 36 | 0.685 | 84.2 % | 79.4 % | 0.85 | 1.69 |
| 24 | 0.676 | 83.9 % | 78.8 % | 0.86 | 1.71 |
| 12 | 0.666 | 83.5 % | 78.5 % | 0.86 | 1.74 |
| 4 | 0.670 | 84.2 % | 78.5 % | 0.86 | 1.71 |

The four heads are alike: what the head reads is in the body of the network since iteration 4.
(The rows of iterations 12 and 4 were added when their fits were done, before any game with the
bonus.)

### 18.9 The limits of step 1, named before the test

Two tests. In both, the arm without the bonus is the same search from the same positions.

**F. Finishing against the baseline: the yardstick.** The finishing test of the checkpoint: 800
positions that the search values at 0.9 or more for a side (the 400 of the checkpoint after
iteration 36 and the 400 of the fixed set), the search of self-play with the network of
iteration 36 as the side ahead, the baseline as the defender, cut at 2,048 plies. Today the
search wins within 1,024 plies as often as the baseline does as the side ahead: +0.8 ± 2.6 and
+0.0 ± 2.5 points.

- *F1, the limit:* with the bonus the search wins within 1,024 plies in more positions than the
  baseline, by more than **three** standard errors of the difference taken position by
  position, on the 800 positions together; and the difference is above zero on each set of 400.
  Three and not two because you ask for "clearly"; with a standard error of about 1.8 points it
  means more than 5 points.
- *F2, that the gain is the bonus's:* it also wins within 1,024 plies in more positions than
  the same search without the bonus, by more than two standard errors. The search without the
  bonus is played once more for this with the new build, and the limit is against that run; the
  checkpoint's own run is reported next to it, so that the two show what a repeat alone changes.
- *F3, the bonus must not cost a win:* the side ahead with the bonus does not lose or draw more
  positions than without (today it loses none), and by the cut at 2,048 plies it does not win
  fewer by more than two standard errors.

Reported without a limit: the wins within 128, 512 and 2,048 plies, the plies of the wins, and
the ratio of the plies where both arms win.

**P. The last positions of games at the limit, played on** (17.3): the 85 positions, the same
two networks in the same colours, the search of a match, another 10,000 plies; both networks
answer with the nearness of the arm and the bonus acts for whichever side is ahead. Without the
bonus 38 of 85 end, 7 within 1,000 plies more and 14 within 2,500.

- *P1, the limit:* more games decided within 2,000 plies more than without the bonus, by more
  than two standard errors of the difference taken position by position.
- *P2:* no more leads lost than without. Of the 40 positions led at 0.9 or more, the games the
  side ahead loses (none without), and the games in which its value, as a mean over 200 plies,
  falls under 0.5 at some time; neither count may be higher than without.

**What follows.** An arm that passes F1, F2, F3, P1 and P2 is one I would propose for step 2,
on your word, with the question of the policy target for you to decide on its numbers. An arm
that passes F and not P, or P and not F, is reported as that and not proposed. If neither arm
passes F1, the remedy in this form ends, and I say so. The limits are not changed after the
results.

**What it costs.** A finishing run of 400 positions takes 13 minutes of the GPU alone and
longer next to the run; there are six (two sets, the search again, and the two arms). The
positions played on took 7 hours without the bonus, and take about that for each arm. All of it
runs detached on GPU 0 next to the run, with `TKAZ_BUILD` at the new build; the series' files
and binaries are not touched.

### 18.10 The state

- Changed in the method on the evening of 16 December, on your decisions: T4, the fixed set and
  its stop, what a checkpoint reports. The engine is untouched.
- The run: the network of size M is in training (128,000 of 245,270 steps at 20:50; the end is
  now expected about 06:00 on 17 December). Then its match of 100 games against the network of
  iteration 36, the decision on the size, and the next period, by themselves.
- Step 0 is done; its numbers are in `probe/left` of the run (`head_0036.json`,
  `games_0036.json`, `sisters_0036.json`), the commands in the head of `python/left.py`.
- Step 1: built and tested. Played so far: only the search *without* the bonus, once more, on
  the finishing positions (started before this section was pushed; it has no bonus). No game
  with the bonus has been played. The arms start when this section is pushed.
- Step 2 waits for your word.

## 19. Step 1: the bonus for the nearer win

Added on the night of 2026-12-16. The limits are those of 18.9, named and pushed before any game
with the bonus was played; none is changed here. This section has the finishing test (F). The
positions played on (P) are running and are added when they are done.

**In short.**

- *The yardstick you care most about is met, clearly.* With the bonus the search of iteration
  36 wins within 1,024 plies in 91.1 % (by the plies to the end) and 89.8 % (by a royal within
  64 plies) of the 800 positions; the baseline as the side ahead in 71.5 %, the same search
  without the bonus in 72.0 %. Against the baseline that is +19.6 ± 1.6 and +18.2 ± 1.6 points:
  twelve and eleven standard errors where the limit asked for three.
- *The games that were cut nearly vanish.* Without the bonus 84 of 800 positions are not won by
  2,048 plies; with it 7 and 13. The wins take half the plies: median 197 and 187 against 368.
- *The arm by the plies to the end passes F1, F2 and F3.* *The arm by a royal within 64 plies
  passes F1 and F2 and fails F3 by one position*: it loses one of the 800, where the search
  without the bonus loses none. By the rule of 18.9 it is reported and not proposed. The game
  is described in 19.4.
- *The two arms do the same work*: they differ by 1.4 ± 1.2 points within 1,024 plies and by
  nothing in the plies of the wins. The network's own head, with no fit, gains what the new
  head gains.
- *Nothing follows yet.* Whether an arm is proposed for step 2 needs P1 and P2 as well.

### 19.1 The finishing test

As named in 18.9: the 400 positions of the checkpoint after iteration 36 and the 400 of the
fixed set (iteration 12), each valued at 0.9 or more for a side by the search; the search of
self-play with the network of iteration 36 plays the side ahead, the baseline defends; cut at
2,048 plies. The arms differ in the options of the bonus and in nothing else; seed, positions
and network are the same. Bonus: where the root is valued at 0.9 or more for its mover, slope
0.1 for a factor of two in the plies (first arm) or 0.6 for a unit of probability (second arm),
cap 0.03.

All 800 positions:

| The side ahead, against the baseline as the defender | Wins | within 128 plies | within 512 | within 1,024 | Loses | Cut at 2,048 | Plies of the wins, median (quartiles) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| the baseline | 91.6 % | 22.1 % | 49.0 % | 71.5 % | 2.2 % (18) | 6.1 % (49) | 452 (140 to 951) |
| the search, the checkpoint's run | 89.6 % | 26.5 % | 52.5 % | 71.9 % | none | 10.4 % (83) | 368 (95 to 885) |
| the search, played again with the new build | 89.5 % | 26.5 % | 52.5 % | 72.0 % | none | 10.5 % (84) | 368 (95 to 885) |
| the search with the bonus by the plies to the end | 99.1 % | 40.9 % | 74.4 % | **91.1 %** | none | 0.9 % (7) | 197 (51 to 511) |
| the search with the bonus by a royal within 64 plies | 98.4 % | 41.5 % | 71.5 % | **89.8 %** | 0.1 % (1) | 1.5 % (12) | 187 (52 to 568) |

No game ends without a winner. Position by position, wins within so many plies, in points:

| | within 512 | within 1,024 | within 2,048 |
| --- | --- | --- | --- |
| the search again, less the baseline | +3.5 ± 1.8 | +0.5 ± 1.8 | -2.1 ± 1.3 |
| the search again, less the checkpoint's run | +0.0 ± 0.0 | +0.1 ± 0.2 | -0.1 ± 0.4 |
| by the plies to the end, less the baseline | +25.4 ± 1.8 | **+19.6 ± 1.6** | +7.5 ± 1.0 |
| by the plies to the end, less the search again | +21.9 ± 1.7 | **+19.1 ± 1.6** | +9.6 ± 1.1 |
| by a royal within 64, less the baseline | +22.5 ± 1.8 | **+18.2 ± 1.6** | +6.8 ± 1.1 |
| by a royal within 64, less the search again | +19.0 ± 1.6 | **+17.8 ± 1.6** | +8.9 ± 1.1 |

Each set of 400, wins within 1,024 plies:

| | the baseline | the search again | by the plies to the end | less the baseline | by a royal within 64 | less the baseline |
| --- | --- | --- | --- | --- | --- | --- |
| the positions of iteration 36 | 65.5 % | 66.2 % | 88.5 % | +23.0 ± 2.4 | 87.5 % | +22.0 ± 2.4 |
| the fixed set (iteration 12) | 77.5 % | 77.8 % | 93.8 % | +16.2 ± 2.2 | 92.0 % | +14.5 ± 2.2 |

The search played again repeats the checkpoint's run: 1 % of the positions differ in their
plies. What a repeat alone changes is nothing next to these differences.

### 19.2 Against the limits

| Limit of 18.9 | by the plies to the end | by a royal within 64 plies |
| --- | --- | --- |
| **F1**: within 1,024 plies more than the baseline by more than three standard errors on the 800 | +19.6 ± 1.6: 12 standard errors. **Passes** | +18.2 ± 1.6: 11 standard errors. **Passes** |
| F1: above zero on each set of 400 | +23.0 and +16.2. Passes | +22.0 and +14.5. Passes |
| **F2**: more than the same search without the bonus by more than two standard errors | +19.1 ± 1.6. **Passes** | +17.8 ± 1.6. **Passes** |
| **F3**: no more positions lost or drawn than without (none, none) | none lost, none drawn. Passes | **one lost**, none drawn. **Fails** |
| F3: wins by 2,048 plies not lower by more than two standard errors | +9.6 ± 1.1, higher. Passes | +8.9 ± 1.1, higher. Passes |

One lost position of 800 against none is not a difference that can be measured (the baseline
as the side ahead loses 18 of the same 800), and the arm wins 71 positions more than the search
without the bonus. But the limit says "not more than without", I named it before the test, and
it stands: the arm by a royal within 64 plies fails F3.

### 19.3 Where the gain comes from

Against the same search without the bonus, position by position:

| | by the plies to the end | by a royal within 64 plies |
| --- | --- | --- |
| Of the 84 positions cut at 2,048 plies without the bonus: won | 78, of them 55 within 1,024 plies | 76, of them 49 within 1,024 |
| Of the 716 won without the bonus: won | 715 (1 is cut) | 711 (4 are cut, 1 is lost) |
| Within 1,024 plies: only with the bonus / only without | 175 / 22 | 162 / 20 |
| Where both win: the bonus is shorter / equal / longer | 72 % / 7 % / 22 % | 70 % / 6 % / 24 % |
| Where both win: plies with the bonus over plies without, median | 0.57 | 0.56 |
| Shorter by a factor of two or more / longer by a factor of two or more | 324 / 61 | 320 / 54 |
| All plies played in the 800 games | 292,858 against 563,388 | 312,481 against 563,388 |

The gain is in every kind of position, and largest where the search without the bonus took
longest. Median plies of the win with the bonus, by the plies the search without the bonus
needed:

| The search without the bonus won in | Positions | its median | by the plies to the end | by a royal within 64 |
| --- | --- | --- | --- | --- |
| up to 128 plies | 212 | 47 | 36 | 29 |
| 129 to 512 | 208 | 280 | 139 | 144 |
| 513 to 1,024 | 156 | 765 | 342 | 338 |
| 1,025 to 2,048 | 140 | 1,390 | 484 | 525 |

So the search without the bonus was not held up by the defender: from the same positions,
against the same defender, with the same network and the same number of simulations, it wins
in half the plies once the choice between moves of equal value goes to the one nearer the end.
That is the reading of section 17 (the networks know they are winning and do not know how to
end), now seen from the other side.

Against the baseline as the side ahead: where both win, the search with the bonus takes 0.47
(first arm) and 0.50 (second arm) of the baseline's plies at the median and is shorter in 76 %
and 77 % of the positions; without the bonus the ratio was 0.99 and 50 %. Of the 67 positions
the baseline does not win (18 lost, 49 cut) the first arm wins all 67, the second 65.

**The two arms against each other.** Within 1,024 plies the plies to the end are ahead by
1.4 ± 1.2 points (within 512 by 2.9 ± 1.5, within 128 behind by 0.6 ± 1.4); where both win the
plies are equal (mean of the logarithm of the ratio -0.00 ± 0.04). They are not told apart by
this test, except by the one position lost.

**Is the gain a head fitted to these positions?** The head for the plies to the end was fitted
on one row in four of the self-play of iterations 21 to 36, and the 400 positions of iteration
36 are from that self-play; the fixed set of iteration 12 is not. The gain is there on the
fixed set too, and the second arm uses the network's own head, fitted to nothing here, and
gains the same. So it is not.

### 19.4 The position the second arm lost

Position 366 of the set of iteration 36: the side ahead has one royal left, the other side two;
the search valued it at 0.90. From it the baseline as the side ahead wins after 1,102 plies,
the search without the bonus after 1,880, the first arm after 892. The second arm loses its
royal at ply 75.

From the record: the game leaves the game without the bonus at its seventh search (ply 13).
Up to ply 69 the network values every position at 0.88 to 0.94 for the side ahead. At ply 69,
a full search, the move played is of the two most visited moves the one with the higher value,
0.93 against 0.80: the bonus, at most 0.03, did not decide between them. The baseline answers
with a capture. At ply 71 the network still says 0.95; the search, a fast one of 8 simulations,
finds its candidates losing and the value of the root falls to 0.36, under the threshold, so
no bonus acts there. At ply 73 every move loses.

So the bonus did not choose a move against the value at the end. It led the game into another
line, and in that line a danger to the last royal was two plies deep and the network's value
did not see it. I cannot say that the same would not have happened on that line without the
bonus, nor that the bonus is innocent of it: a search that hurries towards the other side's
royals with one royal of its own may meet such positions more often. One game cannot tell.
The first arm, which hurries as much, loses none of the 800.

### 19.5 What the bonus costs in value

The bonus is added in the choice of the move only. What the chosen moves give up in value, at
the full searches with the root at 0.9 or more, from the records (the values there are without
the bonus): the value of the best of the most visited moves less the value of the move played.

| | Searches with the root at 0.9 or more | The move played is the best of the most visited | Value given up: mean | 95th percentile | largest |
| --- | --- | --- | --- | --- | --- |
| without the bonus | 91.8 % | 52.8 % | 0.0007 | 0.004 | 0.06 |
| by the plies to the end | 86.4 % | 54.6 % | 0.0009 | 0.005 | 0.08 |
| by a royal within 64 plies | 87.1 % | 54.2 % | 0.0010 | 0.005 | 0.08 |

The search without the bonus gives up as much: among moves of a decided position the values
differ by less than the noise of the choice. The bonus spends that noise in one direction and
costs no value that can be measured here.

### 19.6 What this test does not show

- The defender is the baseline program, which does not defend as a network does. The games at
  the move limit are between two networks; whether the bonus ends those is test P.
- In this test nearly every search is above the threshold (the positions were chosen so). How
  the bonus behaves in a whole game, where the threshold is reached late or by the wrong side,
  is not tested; that would be step 2.
- The search here is the search of self-play, with its noise and its fast searches. P uses the
  search of a match.

### 19.7 The state

- F is played and judged: the arm by the plies to the end passes; the arm by a royal within 64
  plies fails F3 by one position and is not proposed, whatever P says. Its P is played all the
  same (it was started with the other), and reported.
- P: the 85 positions are being played on with both arms since 22:33 on 16 December, next to
  the training of the M on GPU 0; about seven hours or more. Limits P1 and P2 as in 18.9.
- Step 2, and whether the bonus enters the policy target, wait for your word, after P.
- The run: the M is in training; then its match, the decision on the size, the next period.

## 20. After your word of 17 December

Added in the night of 2026-12-17, on your answer to section 19: you take the arm by the plies
to the end; if it passes P1 and P2, step 2 begins without another word from you, in the choice
of the move only; the policy target is decided later on a test; and in either case one more
test is played, the finishing test with the network as the defender, with its limits named
before. This section starts with that test. What is built for step 2 follows below as it is
done.

### 20.1 Test D: finishing against the network, the limits named before

**The test.** The 800 positions of F (the 400 of the checkpoint after iteration 36 and the 400
of the fixed set). The side ahead is the search of self-play with the network of iteration 36,
once without the bonus and once with the bonus by the plies to the end, settings of 18.8. The
defender is the same network with the same search, **without the bonus in both arms**: the
server answers it with a nearness of zero, so that the two arms differ in the side ahead and
in nothing else. Cut at 2,048 plies, the seed of F, one play-out a position and arm. The arm by
a royal within 64 plies is not played; it is out by F3.

This differs from self-play in one thing: there the bonus acts for whichever side is ahead, so
a defender that turns the game gets it. Here it does not, so that a position lost with the
bonus is lost by the play of the side ahead and not finished sooner by the other.

**What is known before.** With the network of iteration 12 on the fixed set (section 14): the
side ahead wins 82 % against itself, 57 % within 1,024 plies, loses 2 %, and 16 % are cut. So
here, other than in F, the search without the bonus loses some positions, and a limit of "not
one more" would be decided by chance. I name the limit with its noise, now, and for that
reason.

- *D1, the bonus shortens the wins against a network too:* with the bonus the side ahead wins
  within 1,024 plies in more positions than without, by more than two standard errors of the
  difference taken position by position, on the 800 together; and the difference is above zero
  on each set of 400.
- *D2, the bonus must not cost the game:* the positions the side ahead loses or that end
  without a winner are not more than without by more than two standard errors of the
  difference taken position by position; and by the cut at 2,048 plies it does not win fewer
  by more than two standard errors.

Reported without a limit: the wins within 128, 512 and 2,048 plies, the plies of the wins, the
ratio of the plies where both arms win, and the same by the number of pieces.

**What follows.** By your word step 2 hangs on P alone. I add one thing, stricter than your
word, and say it before the result: **if D2 fails, I do not start step 2**, also if P passes.
D is the test nearest to what self-play meets, and a bonus that loses won games there would
write those games into the records of the series. The run then goes on without the bonus, and
you decide. D1 decides nothing: if it fails while P passes, step 2 begins as you ordered and
the failure stands at the head of the report. The limits are not changed after the results.

**Cost.** Two sides search, so about twice the evaluations of F for a ply: an hour or two for
the four runs, on GPU 0 next to the training of the M and the positions played on.

### 20.2 Step 2 as it is built

Built and tested in the night, while P and D play. **Nothing of it acts yet**: it is switched
on by one entry in the schedule of the series, which I write when the arm has passed P1 and P2
and D2 holds, for the first iteration that has not started then. Until then every file of the
series is made as before.

**1. Self-play with the bonus as tested.** Slope 0.1 for a factor of two in the plies, cap 0.03,
threshold 0.9, the side ahead only, never against the capture of a royal: the settings of 18.8,
now the constants of `loop.py`. The server answers from the network with its head; the
iteration trains from the network without it, so the head never enters the training.

**2. The head: fitted on the frozen network after each iteration.** This is my choice between
the two you named, for three reasons. The series' networks stay bit for bit what they would be
without the head, so at the next checkpoint whatever has changed is the bonus and not a new
loss in the training. It is what step 1 tested. And it can be taken away again without a trace.
Training the head in the loop with a small weight, so that the body learns for it, is a
separate change; it may be the better head (between sister moves half of what today's head
says is noise, 18.5), and I would test it by itself later.

It is not fitted as in step 0. Step 0 took whole parts of the rows, one in four: a million rows
of 5,000 episodes. Measured this night on those features, on the same held-out rows:

| Rows the head is fitted on | Rows | Pairs ordered right | in decided positions | Agreement with the head of step 0, decided positions |
| --- | --- | --- | --- | --- |
| step 0: all rows of one part in four, iterations 21 to 36 | 798,556 | 84.2 % | 79.4 % | |
| the same of iterations 29 to 36 | 388,541 | 83.9 % | 79.2 % | 0.93 |
| the same of iterations 33 to 36 | 194,239 | 84.7 % | 79.1 % | 0.90 |
| a quarter of the episodes | 199,796 | 81.5 % | 76.1 % | 0.89 |
| one row in 4 of all those episodes | 199,260 | 84.5 % | 79.5 % | 0.99 |
| one row in 8 | 99,784 | 84.4 % | 79.8 % | 0.98 |
| one row in 16 | 49,923 | 84.7 % | 79.9 % | 0.97 |

The rows of one episode say nearly the same thing; what counts is the number of episodes. So
the head of the series is fitted on 200,000 rows drawn evenly over *all* episodes of the last
16 iterations: four times the episodes of step 0 at a fifth of its cost. For the network of
iteration 36: 200,062 rows of iterations 21 to 36, 4,820 episodes held out, **85.8 %** of the
pairs ordered right (the pieces 76.2 %), **80.6 %** in decided positions (the pieces 61.4 %),
the two halves agree with 0.97; 136 seconds next to three other jobs on the GPU. With the head
of step 0 it correlates 0.96. Every network gets its head before it plays, by its file, so the
M gets one if the series changes to it. The numbers of 18.3 are in the report of every
iteration and in a table of the checkpoint page.

**3. From which iteration.** The page of the checkpoint says since which iteration the bonus
acted, and for each iteration whether it was on.

**4. Matches.** From the first checkpoint after the entry, the matches of the checkpoint are
played with the bonus on both sides, each network with its own head (the previous checkpoint's
network gets a head on the rows up to its own iteration). The match that decides the size is
played without; it does not go through this code.

**5. The records.** A game played with the bonus keeps, for every root move a full search
looked at, the nearness of the position after it and the bonus it had: two half floats a move
after the visited moves (`records.h`, a new flag; `records.py`, `Game.near`). The values in the
record are without the bonus, as before. With the option off the new build writes the same
bytes as the build of the run: checked on eight games with one thread, three builds. With the
option on it plays the games of step 1's build.

**6. The guard: 20.3.**

**7. At the checkpoint, next to what you named**, one choice of mine: the finishing tests stay
*without* the bonus, on the new positions and on the fixed set. With the bonus the search is 20
points above the baseline and the guard F could no longer fail; without it the test goes on
saying whether the network itself learns to finish, which is also what the test of the policy
target will ask. Both sets are played once more with the bonus and reported next to it.

**The build.** The run's binaries (`az/build`) are from the source before the bonus. When step
2 starts I put the new binaries in their place by a rename, which does not disturb a process
that has the old ones open. I say here that I will, because until now I had kept `az/build`
untouched.

**Tests.** `tkaz-worker-tests` 19,964,923 checks (the nearness in the records among them),
`tkaz-search-tests` 5,476, `test_records.py` 748, `test_train.py` 672 (the schedule, the leads,
T9, the first lead, the checkpoint's guard and page), `test_left.py` 64; no failures. One thing
is not tested yet: an iteration from end to end with the bonus on a small run. The GPU has no
room for it next to the M, P and D; it is played when D is done, before the entry is written.

### 20.3 The guard on leads lost: a correction, and the limits named before

**A correction first.** "None in 448 leads" (17.2, and the method document) is true and says
less than it seems. It counts leads *that hold*: the mean value over 200 plies is 0.9 or more
for a side and never again under 0.5. A lead that is lost again is by that definition not among
them, so the count could hardly have found one. Counted from the **first** lead, whether it
holds or not:

| Match | Games | A first lead | of them a lead that holds | The side ahead wins | loses | No winner | Its value later under 0.5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 12 v 4 | 200 | 150 | 146 | 132 | 1 | 17 | 6 |
| 24 v 12 | 200 | 164 | 158 | 124 | 1 | 39 | 9 |
| 36 v 24 | 200 | 151 | 144 | 106 | 2 | 43 | 8 |

**4 of 465 first leads are lost** (0.9 %), and in 23 the value of the side ahead falls under 0.5
at some time. The reading of section 17 stands (the games at the limit are decided and not
finished; 99 of 465 have no winner and 4 are lost), but "the side ahead does not lose once" was
too strong, and it was my definition that made it so. The guard counts from the first lead.

**In self-play** a lead is the first searched position of an episode that the search values at
0.9 or more for a side, as in the finishing test. Iterations 13 to 36, without the bonus:

| | Episodes | with a lead | The side ahead wins | loses | Cut at the horizon | Lost, of the leads | of those with a winner |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 24 iterations together | 38,092 | 18,201 | 8,038 | 62 | 10,100 | 0.34 % | 0.77 % |
| one iteration, lowest to highest | 1,544 to 1,662 | 690 to 865 | 283 to 379 | 0 to 5 | 380 to 483 | 0.00 % to 0.62 % | 0.00 % to 1.37 % |

The leads that are lost are thin ones: the value at the lead is 0.92 in the median and 0.95 or
more in one in nine, and the loss comes a median of 234 plies later.

**The limits**, named now, before any iteration with the bonus:

- **T9, self-play, after every iteration played with the bonus:** the run stops if more than
  **1.5 %** of the leads of the iteration are lost (12 of 750; the highest without the bonus
  was 5 of 802), or more than **1.0 %** over the last four iterations with the bonus together
  (three times the rate without). It counts of all leads and not of those with a winner,
  because with the bonus more episodes will end and more of them can be lost for that reason
  alone; if every cut lead ended at today's rate, 0.77 % would be lost, under both limits.
- **L, the match of the checkpoint, when it is played with the bonus:** the run stops if more
  than **3 %** of the first leads are lost (with 150 leads: 5 or more; without the bonus 1, 1
  and 2).

What they can see: T9 has about 750 leads an iteration and 3,000 over four, and sees a rate of
three times today's almost surely. L has 150 leads and is weak: at four times today's rate it
fires in about one match of two. Both numbers are in the page of every checkpoint whether a
guard fires or not, and the leads of self-play are in the report of every iteration from now
on, with or without the bonus.

### 20.4 The policy target: the test I propose

Not played and not built; it needs records of step 2. Your example is the design.

**The question.** Does a network trained on the policy target *with* the bonus finish faster
without help than one trained on the target without it?

**The two networks.** After eight iterations with the bonus (about two million full searches
with the nearness of their root moves, in 12,500 episodes; the bonus is other than zero in those
whose root is at 0.9 or more): from the network before the first of
them, two trainings on the same rows in the same order with the same seed and the steps of the
series for those iterations, as the M was trained (6.5 of the method).

- A: the policy target as it is, built from the recorded values.
- B: the same target with the bonus added to the values of the visited moves where the root
  was at 0.9 or more, by the rule of the search from the recorded nearness (slope, median, cap,
  never negative for the capture of a royal). Everything else of the row is the same.

A is not the series' own network, though it should be near it: it is trained anew so that the
two differ in the target and in nothing else.

**The test.** The finishing test with the bonus **off** in the search, on 800 positions (400 of
the last of those iterations and the fixed set), the baseline as the defender, cut at 2,048:
each network as the side ahead, the same positions and seed.

- *Q1, the policy has learned it:* B wins within 1,024 plies in more positions than A, by more
  than two standard errors of the difference taken position by position, on the 800 together,
  and the difference is above zero on each set of 400.
- *Q2, it costs no game:* B loses or draws no more positions than A by more than two standard
  errors, and by the cut at 2,048 does not win fewer by more than two standard errors.
- *Q3, it costs no strength:* a match of 200 games B against A, the search of a match with the
  bonus on both sides (as the agents then play): B is not below 50 % by more than two standard
  errors.

Reported without a limit: the same finishing test with the bonus on for both (does the target
add to the bonus, or is it the same thing twice); the prior of A and of B on the move the
search with the bonus played; the policy alone against the baseline.

**What follows.** If Q1, Q2 and Q3 pass, I would propose that the target with the bonus enters
the series, on your word. If Q1 fails, the bonus stays in the choice of the move only. If Q1
passes and Q2 or Q3 fails, it is reported and not proposed.

**What it costs.** Two trainings of 32,000 steps at size S, about 80 minutes each (an iteration
trains for 10), one after the other next to the run (more than twice that at size M); four finishing runs of 15 minutes;
the match, about five hours. Under a day in all, beside the run. I would start it when eight
iterations with the bonus exist, unless you want it sooner or on other limits.

One thing I do not know and the test would show: whether a target that has moved by at most
0.03 in value moves the prior at all. With the weight of the policy target at 1/2, 0.03 is
about one logit at 15 visits; between moves of equal value that is not small.
(Corrected on 18 December, 22.6: it is 0.49 of a logit, not about one; and the records show
how little the target moves.)

### 20.5 The state

- D: playing since 01:20; four runs of 400 positions, slower than I wrote, next to the M and P.
- P: playing since 22:33.
- The M: in training, the end about 06:00; then its match without the bonus, and the decision.
- Step 2: built as above, off. It is switched on for the first iteration that has not started
  when P1, P2 and D2 are passed; if one of them fails it stays off and you decide.
- The method document has the changes of this night as "Changes of 2026-12-17", marked as
  holding only from the iteration at which the bonus is switched on.

### 20.6 Test D: the result

Played from 01:20 to 06:31 on 17 December, as named in 20.1: the 800 positions, the network of
iteration 36 as the side ahead with the bonus and without, the same network without the bonus
as the defender, the search of a match, cut at 2,048 plies.

| The side ahead, the same network defending | Wins | within 128 plies | within 512 | within 1,024 | Loses | No winner | Cut at 2,048 | Plies of the wins, median (quartiles) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| the search without the bonus | 74.4 % | 13.6 % | 34.9 % | 52.9 % | 1.2 % (10) | 0 | 24.4 % (195) | 574 (206 to 1,161) |
| the search with the bonus | 92.6 % | 28.7 % | 60.1 % | 79.4 % | 1.2 % (10) | 0 | 6.1 % (49) | 295 (88 to 737) |

| Position by position, with the bonus less without | Wins within 512 plies | 1,024 | 2,048 | Lost or no winner |
| --- | --- | --- | --- | --- |
| the 800 | +25.2 ± 1.8 points | +26.5 ± 1.8 | +18.2 ± 1.6 | 10 against 10: 0.0 ± 0.5 |
| the 400 of iteration 36 | +20.5 ± 2.4 | +26.0 ± 2.6 | +21.2 ± 2.3 | 3 against 3: 0.0 ± 0.6 |
| the fixed 400 | +30.0 ± 2.7 | +27.0 ± 2.5 | +15.2 ± 2.2 | 7 against 7: 0.0 ± 0.8 |

- **D1 passes.** Within 1,024 plies the bonus wins 26.5 ± 1.8 points more, and more on each
  set. 241 positions are won within 1,024 only with it, 29 only without. Where both win (576
  positions) the game with the bonus has 0.53 of the plies in the median and is the shorter one
  in 74 %.
- **D2 passes.** Ten positions are lost with the bonus and ten without, none ends without a
  winner, and by the cut at 2,048 the bonus has won 18.2 ± 1.6 points more, not fewer.

So the gate I added in 20.1 is open: whether step 2 starts depends on P alone, as you said.

**The positions that are lost.** They are not the same ones: two are lost in both arms, eight
only with the bonus (seven of them won without it, one cut), eight only without (six of them
won with it, two cut). All ten that are lost with the bonus were won with it against the
baseline. Nine of the ten were thin leads, valued between 0.90 and 0.94 at the start. I read
the ten and ten as the rate at which a lead of 0.9 is lost between two equal players by the
chance of the game, and not as something the bonus does or prevents; with ten against ten the
test cannot see a difference smaller than about one point.

**Against the baseline and against itself.** Without the bonus the search wins within 1,024
plies in 72.0 % of these positions against the baseline (test F) and in 52.9 % against itself.
With the bonus: 91.1 % and 79.4 %. The network defends better than the baseline, and the gain
of the bonus is larger against it (26.5 points against 19.1). This is the case self-play
meets: there 44 % of the leads were won within the horizon in iterations 13 to 36.

**What it says about the guard T9, whose limits stay as named.** The positions of this test
are leads by T9's own definition. Played out by the search of a match, 1.0 % of them are lost
within 1,024 plies without the bonus and 0.9 % with it (8 and 7 of 800). In self-play 0.34 %
of the leads were lost. The difference has known causes that I have not separated: an episode
of self-play is cut at its horizon counted from its start and not from the lead, and its
search has noise and fast moves. I say it because 1.0 % is the limit of T9 over four
iterations: if self-play with the bonus came near the rate of this test, T9 would stop the run
without the bonus having cost a game. The limits were named before and I do not move them. If
T9 fires, the page will show the rate of the iterations before the bonus next to it, and you
decide.

### 20.7 The state at 06:40 on 17 December

- **P** is still playing. At 06:30, 51 of the 85 games of the arm by the plies to the end were
  finished and 65 of 85 of the other arm; I counted the games and did not look at their
  results. The games left are the long ones, up to 10,000 plies more. It was slower than the
  7 hours of the run without the bonus, because both arms play at once next to the M.
- **The M is later than I said, and my tests are the cause.** Alone on the GPU it trained at
  5 minutes for 1,000 steps; since F, P and D play beside it, at 9 to 13. At 06:10 it was at
  step 183,000 of 245,270. At today's pace it ends about 16:00, sooner when P is done. I had
  written 06:00 and then 08:00. The tests cost the M about six hours so far. I did not stop
  them for it, since you wanted P and D before step 2; say so if the M should have had the
  GPU first.
- **Step 2:** built, off. The test of one iteration and a checkpoint from end to end on a
  small run is playing now, with the build that has the nearness in the records.
- **The order of what comes:** P; the M's match against the network of iteration 36 (without
  the bonus) and the decision on the size; then iteration 37, which is the first iteration that
  has not started, with the bonus if the arm has passed P1 and P2 by then.

### 20.8 Step 2 tested from end to end

Played from 06:32 to 07:22 on a small run of its own (the network of stage A, 20,000 plies an
iteration, 30 steps of training, matches of 8 games cut at 400 plies), with the build that has
the nearness in the records: an iteration without the bonus, the entry in the schedule, an
iteration with it, and a checkpoint.

- Iteration 1, before the entry: played as before; the flags of its records are those of the
  run's records, no search has a nearness, the report has the leads and no T9.
- Iteration 2: the head was fitted on the network before it played (7 seconds here), the
  server answered from the network with the head, the iteration trained from the network
  without it. In its records 3,974 full searches have the nearness of their root moves
  (63,399 of 63,597 moves that were looked at; the rest are positions won by the rules or
  moves without a visit), the bonus is other than zero for 9,809 moves and nowhere above the
  cap of 0.03.
- The checkpoint: a head for each of the two networks, both matches with the options of the
  bonus, the finishing test without the bonus (the guard) and once more with it, the leads of
  the match and of self-play, and the page with its section on the bonus.

The numbers of this small run mean nothing: its head is fitted on 6,000 rows and its two
halves do not agree. T9 fired in it, on one lead lost of 19; with 19 leads one loss is 5 %.
In the series an iteration has about 750 leads.

With this, step 2 is built and tested. It waits for P.

## 21. P, and step 2 begins with iteration 37

### 21.1 P: the result

Played from 22:33 on 16 December to 08:38 on 17 December, as named in 18.9: the last positions
of the 85 games at the move limit of the three matches, played on by the same two networks for
up to 10,000 plies more, the search of a match, with the bonus on both sides and each network
with its own head, against the same positions played on without the bonus (17.3).

| 85 positions, played on | Decided | within 1,000 plies more | 2,000 | 4,000 | 10,000 | For the side the searches leaned to | Against it | Plies more of the decided, median (quartiles) | At the move limit again |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| without the bonus | 38 | 7 | 11 | 26 | 38 | 38 | 0 | 3,206 (1,566 to 4,982) | 46 (and 1 repetition) |
| the bonus by the plies to the end | 48 | 16 | 23 | 34 | 48 | 46 | 2 | 2,393 (545 to 4,448) | 37 |
| the bonus by a royal within 64 plies | 57 | 23 | 30 | 42 | 57 | 55 | 2 | 1,586 (387 to 4,017) | 27 (and 1 repetition) |

| Position by position, decided within | 1,000 plies more | 2,000 | 4,000 | 10,000 |
| --- | --- | --- | --- | --- |
| by the plies to the end, less without | +10.6 ± 4.7 points (13 more, 4 fewer) | **+14.1 ± 5.8** (19 more, 7 fewer) | +9.4 ± 6.2 (18 more, 10 fewer) | +11.8 ± 5.7 (17 more, 7 fewer) |
| by a royal within 64 plies, less without | +18.8 ± 5.2 (19 more, 3 fewer) | +22.4 ± 5.4 (22 more, 3 fewer) | +18.8 ± 6.6 (25 more, 9 fewer) | +22.4 ± 5.9 (24 more, 5 fewer) |

| The 40 positions led at 0.9 or more | The side ahead wins | within 2,000 plies more | Plies more of its wins, median (quartiles) | It loses | Its value under 0.5 at some time | The lowest it comes to |
| --- | --- | --- | --- | --- | --- | --- |
| without the bonus | 21 | 7 | 3,243 (1,465 to 4,771) | 0 | 0 | 0.70 |
| the bonus by the plies to the end | 30 | 19 | 1,065 (327 to 3,205) | 0 | 0 | 0.74 |
| the bonus by a royal within 64 plies | 35 | 24 | 596 (282 to 2,713) | 0 | 0 | 0.62 |

**The arm by the plies to the end, which you took:**

- **P1 passes.** Within 2,000 plies more it decides 23 games where 11 are decided without the
  bonus: +14.1 ± 5.8 points position by position, 2.4 standard errors. The limit was two. It
  is not far above it, and I say so.
- **P2 passes.** Of the 40 led positions the side ahead loses none, and in none does its value
  fall under 0.5; both counts were none without the bonus.

It has passed F1, F2, F3, P1 and P2, and D1 and D2.

**What the numbers say beyond the limits.**

- The gain is all in the led positions: 30 of 40 won where 21 were, 19 within 2,000 plies
  where 7 were, in a third of the plies. In the other 45 positions (thin leads, fought games,
  games standing still) the bonus changes nothing I can see: 18 decided against 17, 4 within
  2,000 plies in both. That is as built: it acts only where the root is at 0.9.
- Ten of the 40 led positions are still not won after 10,000 plies more with the bonus. These
  are the hardest positions the run has, and the bonus is not the whole remedy for them.
- Two games end against the side the searches leaned to at the start, where none did without
  the bonus. Both are positions that were not led at 0.9 (one thin, one fought), and both
  games turned long before they ended (after 5,956 and 4,649 plies more); without the bonus
  one of them was won by the other side and one reached the limit again. The arm by the
  royal has two such games too, in other positions. P2 does not count them, since it was
  named on the led positions; I put them here so that they are not lost. In a game that
  turns, the bonus then works for the side that came to be ahead.
- **The arm by a royal within 64 plies does better in this test**, and it is out all the same:
  it failed F3 (one position lost against the baseline), the limits are not changed after the
  results, and you took the first arm. For the record: 30 games within 2,000 plies against 23,
  +8.2 ± 4.5 points position by position, which is under two standard errors; of the led
  positions 35 won against 30. If you want it looked at again, it would be a new test with its
  own limits, and F3's question (a position lost in 800) would need more than 800 positions to
  answer.

### 21.2 Step 2 begins

All conditions are met: F, P and D passed, step 2 is built (20.2) and tested from end to end
(20.8), the limits of the guards were named before (20.3). At 08:40 on 17 December:

- **The run's binaries** in `az/build` are replaced by the tested build, by a rename; the old
  ones are next to them as `tk-az.before_near` and `libtkaz_c.so.before_near`. With the option
  off they write the same records (20.2).
- **The schedule of the series** has the entry `"near": {"37": {}}`: **the bonus acts from
  iteration 37**, the first iteration that has not started. No iteration was held for it: the
  run has played none since the checkpoint of iteration 36, because it waits for the M (your
  order of 16 December), and it goes on to iteration 37 by itself after the M's match and the
  decision on the size.
- The M's match against the network of iteration 36 is played without the bonus. If the M
  joins the series, iteration 37 fits the head on the M and plays with it. The early reading
  at size M (a match of 100 games after the first iterations at the new size, 6.5 of the
  method) is not a checkpoint's match and is played without the bonus, so that its limit of
  35 % means what it meant.
- The first checkpoint with the bonus in its matches is the one after iteration 60 if the
  series stays at size S (a period is 24 iterations), after iteration 52 if it goes on at size
  M (16 iterations).

**From iteration 37 on, every iteration reports** the leads of self-play and T9, and the
numbers of the head that played. **At the next checkpoint you read**, as you named: the games
at the move limit (57 of 200 at iteration 36), the plies from the lead to the win, the endgame
episodes with a real result, the finishing test on the fixed set (without the bonus, and once
more with it), the score against the previous checkpoint, and the leads lost in the match and
in self-play.

**What I expect, so that it can be held against what comes.** In self-play more of the leads
end within the horizon: 44 % were won in iterations 13 to 36; by test D I expect well above
half. The share of endgame episodes with a real result rises with it. Leads lost stay near
0.34 %; the warning of 20.6 about T9 stands. Games at the move limit in the checkpoint's match
fall, since the bonus plays in the match; by P not to zero, as a quarter of the led positions
stayed unwon over 10,000 plies. What I do not know: whether the policy learns anything of it
while the target is without the bonus (the test of 20.4 asks that, with the records of
iterations 37 to 44), and what the faster wins do to the value far from the end.

## 22. The M joins the series, and iteration 37 is the first with the bonus

### 22.1 The M's match and the decision on the size

The training of the network of size M on the series' own curriculum ended at 12:30 on
17 December: 245,270 steps, 29 hours, of which about seven are the cost of my tests beside it
(20.7). On its held-out rows of self-play: value loss 0.456 against 0.784 of a constant, AUC of
the value against real results 0.984 (the pieces 0.944).

**The match**, 100 games against the network of iteration 36, the search of a match, without
the bonus, as you said:

| | Won | Without a winner | Lost | Score |
| --- | --- | --- | --- | --- |
| the M | 54 | 25 | 21 | **66.5 % ± 4.0** (by pairs of openings ± 3.6) |
| as the first player | 28 | 15 | 7 | |
| as the second player | 26 | 10 | 14 | |

Of the 25 games without a winner 20 are at the move limit and 5 are repetitions. By the rule
(the M has to win its match; 6.5 of the method) **the series goes on at size M from iteration
37**. The run decided it at 16:50 without an answer, as ordered. A period at size M is 16
iterations: the next checkpoint is after iteration 52, with a match of 100 games against the
network of iteration 36; after iteration 40 there is the early reading (100 games against the
network of iteration 36, the run stops below 35 %), played without the bonus (21.2).

**The weight of the policy target**, measured once on the M as ordered: the target loses
0.0878 at 1/4, 0.0843 at 1/2 and 0.1444 at 1. The weight in use, 1/2, loses least; against it
1/4 is worse by 0.0035 ± 0.0103 and 1 by 0.0600 ± 0.0257. **The weight stays 1/2.**

### 22.2 Iteration 37

It changes two things at once, the size and the bonus, as your word allowed ("the M included
if the series changes to it"). **So nothing below can be laid to the bonus alone**: a stronger
network may finish more of its leads by itself. What separates the two are the finishing tests
of the checkpoint, which are played without the bonus and with it on the same positions.

**The head on the M**, fitted before it played (116 seconds): 200,062 rows of iterations 21 to
36, 4,820 episodes held out; it orders 85.3 % of the pairs right (the pieces 76.2 %), in
decided positions 80.2 % (the pieces 61.4 %); the two halves agree with 0.98. The network of
size S of iteration 36 had 85.8 % and 80.6 %.

| Self-play | Iterations 33 to 36 (S, without the bonus) | Iteration 37 (M, with the bonus) |
| --- | --- | --- |
| Episodes that end with a royal captured | 346 to 375 of about 1,575 | 499 of 1,579 |
| Endgame episodes with a real result | 45 % to 50 % | **64 %** |
| T4 (those from starts within 512 plies of the royal's fall) | 44 % to 48 % | 58 % |
| Leads (episodes with a position at 0.9 or more) | about 760 (iterations 13 to 36) | 718 |
| of them won by the side ahead | 44 % | **59 %** (425) |
| lost | 0.34 % | **0.28 %** (2) |
| cut at the horizon | 55 % | 41 % (291) |
| Plies played | 980,000 to 1,025,000 | 898,000 |
| Rows | 245,000 to 256,000 | 224,000 |
| Minutes: self-play, all | 77, 87 | 139, 160 |

- **T9 does not fire:** 2 of 718 leads lost, 0.28 %; the limits are 1.5 % for one iteration and
  1.0 % over four. No other tripwire fired; T6 is judged anew from this iteration, as ordered
  for a change of size (the policy alone against the baseline: 33.8 %; at size S it was 20 % to
  24 %).
- **The episodes are shorter**, so the iteration has a tenth fewer plies and rows than planned:
  the number of episodes is fixed before self-play from the plies they had. I leave it; say so
  if the iterations should be filled up to a million plies.
- **The time is the M's.** Self-play runs at 109 plies a second where size S had 215. The
  server's time in the network is 0.39 ms a position against 0.20, and nearly all the time of
  self-play is spent there. The head is one linear layer on numbers the network has anyway; I
  have not measured its cost by itself and see no sign of one. An iteration takes 2 hours 40
  minutes, 16 of them 43 hours.
- In the records of iteration 37 every full search has the nearness of its root moves, for the
  test of the policy target (20.4). At size M that test costs more than I wrote for size S:
  two trainings of 32,000 steps are about five and a half hours together on a GPU the run is
  using. I will give the cost again, and what it does to the run beside it, before I start it,
  after iteration 44.

### 22.3 The state at 20:10 on 17 December

- The run is in iteration 38, at size M, with the bonus in the choice of the move since
  iteration 37 and the policy target without it. Nothing waits for an answer.
- Next by itself: the reading after iteration 40 (it starts about 04:00 on 18 December and is
  a match of some hours), the checkpoint after iteration 52 (it starts about 16:00 on
  19 December).
- From me: the proposal of 20.4 again with its cost at size M when iteration 44 exists; the
  checkpoint's reading as you named it.

### 22.4 Iterations 38 to 40 and the early reading

**The reading** after iteration 40, as the method has it at a new size: 100 games of the
network of iteration 40 against the network of iteration 36 (size S), the search of a match,
without the bonus. **59.0 % ± 3.8**: 40 won, 22 lost, 38 without a winner (34 at the move
limit, 4 repetitions). It is not below 35 %, and the run went on at 09:23 on 18 December.

Next to the M's own match of yesterday against the same opponent (66.5 % ± 4.0, 25 games
without a winner) it is 7.5 points lower and has 13 more games without a winner. The
difference is 1.4 standard errors and decides nothing. I name it because of what it could be:
both matches are played without the bonus, and the network of iteration 40 comes from four
iterations of self-play in which the bonus finished the games. If a network that is used to
the bonus plays worse without it, this is where it would first show. The checkpoint after
iteration 52 answers it: its match is played with the bonus, its finishing tests with and
without. If you want the answer sooner, the same 100 games with the bonus on both sides are
about five hours beside the run and slow the run by about as much; I do not start them
without your word.

**Self-play, iterations 29 to 40.**

| Iteration | Leads | Won by the side ahead | Lost | Cut at the horizon | Plies from the lead to the win, median (quartiles) | Endgame episodes with a real result |
| --- | --- | --- | --- | --- | --- | --- |
| 29 to 36, size S, without the bonus | 690 to 762 | 39 % to 45 % | 1 to 4 (0.14 % to 0.58 %) | 55 % to 60 % | 219 to 251 (62 to 85, 445 to 545) | 45 % to 53 % |
| 37, size M, with the bonus | 718 | 59 % | 2 (0.28 %) | 41 % | 160 (47 to 360) | 64 % |
| 38 | 840 | 60 % | 1 (0.12 %) | 40 % | 168 (46 to 374) | 66 % |
| 39 | 873 | 58 % | 5 (0.57 %) | 41 % | 134 (39 to 372) | 65 % |
| 40 | 875 | 61 % | 7 (0.80 %) | 39 % | 139 (47 to 325) | 65 % |

- The wins come in about 0.6 of the plies and three leads in five are won within the horizon
  where two in five were. From iteration 38 the plan of an iteration counts with the shorter
  episodes, and the iterations have their million plies again (more episodes, more leads).
- **The leads lost rise: 2, 1, 5, 7.** T9 has not fired: 0.80 % in iteration 40 against the
  limit of 1.5 %, and 15 of 3,306 over the four iterations (0.45 %) against 1.0 %. The lost
  leads are thin ones as before (valued 0.90 to 0.96 at the lead). Seven of 875 is more than
  any iteration without the bonus had (at most 5); by chance alone, at the rate without the
  bonus, seven or more come about once in thirty iterations. Counted of the leads that have a
  winner it is 1.30 %, inside what the iterations without the bonus had (up to 1.37 %): more
  leads end, and so more of them end lost, which is the effect I named in 20.3.
- **A warning, as in 20.6.** If the next iterations stay at the rate of iteration 40, T9's
  limit of 1.0 % over four will be near, and the run would stop on a rate that, among the
  leads with a winner, is no higher than before the bonus. I do not move the limit. If you
  would rather have T9 count of the leads with a winner (limit to be named by you), say so
  before it fires; if it fires first, the run stops and you decide.
- No other tripwire fired. The policy alone against the baseline: 33.8 %, 35.5 %, 42.8 %,
  34.2 % (T6 is judged from four matches on, anew at this size).

### 22.5 Your answers of 18 December: T9 among the leads with a winner; iteration 41

**T9, as you decided it.** It counts among the leads that have a winner (won or lost by the
side ahead; the leads cut at the horizon are left out). The run stops if more than 3.0 % of
them are lost in one iteration that has at least 300 such leads, or more than 2.0 % over the
last four iterations with the bonus together. The count among all leads stays in the line of
every iteration and in the checkpoint's table, without a limit. L is unchanged.

| Iteration | Leads | with a winner | Lost | of all leads | of those with a winner | The last four together, of those with a winner |
| --- | --- | --- | --- | --- | --- | --- |
| 13 to 36, without the bonus | 18,201 | 8,100 | 62 | 0.34 % | 0.77 % | |
| 37 | 718 | 427 | 2 | 0.28 % | 0.47 % | |
| 38 | 840 | 507 | 1 | 0.12 % | 0.20 % | |
| 39 | 873 | 512 | 5 | 0.57 % | 0.98 % | |
| 40 | 875 | 538 | 7 | 0.80 % | 1.30 % | 15 of 1,984, 0.76 % |
| 41 | 818 | 492 | 4 | 0.49 % | 0.81 % | 17 of 2,049, 0.83 % |
| 42 | 850 | 510 | 2 | 0.24 % | 0.39 % | 18 of 2,052, 0.88 % |

- **It acts from iteration 43.** Iteration 42 was already playing when your answer came, with
  the old rule loaded (a step of the run reads the code when it starts), and is judged by
  the old rule when it ends at about 15:10 today. The old rule fires there only if iteration
  42 loses 13 leads or more (of about 850), or 19 or more for the four iterations together;
  iteration 41 lost 4. If it fires by the old rule and not by yours, I start the run again
  with iteration 43, on your word "from now on", and say so.
- In code: `T9_ONE, T9_FOUR, T9_LEAST = 0.030, 0.020, 300` in `az/python/tkaz/report.py`;
  the method document has it in 6.1, 6.3 and the table of 2026-12-17 (commit d2e2f74).

**The match with the bonus, sooner:** not played, as you say.

**What the checkpoint after iteration 52 will show next to its match** (commit 33865d0): of
the games without a winner, how many are led at the end. *Led at the end*: the mean value of
the searches over the last 200 plies is 0.9 or more for one side, which is the measure of a
lead in a match (17.2), taken at the end. The same count in the matches so far, all without
the bonus:

| Match, without the bonus | Games | Without a winner | at the move limit | by repetition | **Led at the end** | of them at the limit | by repetition |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Iteration 36 against 24 (size S) | 200 | 60 | 57 | 3 | **29** | 27 | 2 |
| The M against iteration 36 | 100 | 25 | 20 | 5 | **13** | 10 | 3 |
| Iteration 40 against 36, the reading | 100 | 38 | 34 | 4 | **20** | 16 | 4 |

- About half of the games without a winner are led at the end (62 of 123), and in all 62 the
  lead holds in the sense of 17.2 (never again under 0.5). The side behind has 18 to 23
  pieces in the median.
- The page of the checkpoint already had a stricter count, "both searches value it at 0.9 or
  more for one side" over the last 1,000 plies, for the games at the limit only: 25, 9 and 15
  in these three matches. The new count is the one you asked for; both stay in the page.
- If the remedy works in whole games, both numbers fall at the checkpoint: the games without
  a winner (38 of 100 in the reading) and the led ones among them (20).

**One fact about L, since you leave it as it is.** I named it when a checkpoint's match had
200 games. At 100 games there are about 77 first leads, and L (more than 3 %) fires at three
lost. At the rate without the bonus (6 of 618 first leads in the five matches so far, 0.97 %;
the M's match had 2 of 74) three or more come by chance in about one such match in 25; at
200 games it was one in 55. I do not change it. I say it so that a stop on three lost leads
is read with this in mind.

**Iteration 41.** 818 leads; the side ahead wins 488 (60 %), loses 4, 326 are cut (40 %).
Endgame episodes with a real result 64 %, T4 62 %, the policy alone against the baseline
36.8 %; 1,000,000 plies in 152 minutes, 173 with the training. No tripwire fired. The head of
the network of iteration 40 orders 84.6 % of the pairs (decided positions 77.9 %).

**Iteration 42** (added at 15:15). It ended at 15:11 and lost 2 of 850 leads, 2 of the 510
with a winner; the old rule did not fire, and no other tripwire did. The side ahead wins 508
(60 %), 340 are cut (40 %); endgame episodes with a real result 63 %, T4 60 %, the policy
alone 33.5 %. Iteration 43 started at 15:11 with your rule loaded.

**What comes.** Iteration 44 ends at about 21:00 today; then I restate the policy-target test
of 20.4 with its cost at size M before starting anything. Iteration 52 ends at about 20:00 on
19 December, four hours later than I wrote in 22.3: the reading took 285 minutes and an
iteration takes 173. The checkpoint follows by itself, and its match of 100 games with the
bonus on both sides takes about five hours, so its page is there in the morning of
20 December.

### 22.6 Iterations 43 and 44, and the policy-target test: what the records say before it is played

**Iterations 43 and 44**, the first two judged by T9 as you set it. No tripwire fired.

| Iteration | Leads | Won by the side ahead | Lost | of those with a winner | The last four together | Plies from the lead to the win, median (quartiles) | Endgame episodes with a real result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 41 | 818 | 60 % | 4 | 0.81 % | 0.83 % | 149 (39 to 332) | 64 % |
| 42 | 850 | 60 % | 2 | 0.39 % | 0.88 % | 152 (44 to 367) | 63 % |
| 43 | 858 | 60 % | 6 | 1.15 % | 19 of 2,061, 0.92 % | 132 (41 to 369) | 66 % |
| 44 | 857 | 61 % | 5 | 0.95 % | 17 of 2,051, 0.83 % | 160 (50 to 365) | 63 % |

The limits are 3.0 % and 2.0 %. The policy alone against the baseline: 38.5 % and 37.5 %; T6 is
judged at this size from iteration 40 on and is quiet (38.0 % pooled against a best of 39.1 %).
The heads order 84.9 % and 84.9 % of the pairs (decided positions 77.5 % and 77.6 %).

**The policy-target test of 20.4. Eight iterations with the bonus exist, and I have not started
it.** In 20.4 I wrote that I would start it now unless you said otherwise. Two things have
changed since, and both are yours to weigh, so I report them and wait for your word.

*1. What the records say, without any training* (CPU only, from the records of iterations 37
to 44; `target_shift.py` in my scratch folder, not in the repository). I built both targets
for every full search, A as the series builds it and B with the recorded bonus added to the
values of the visited moves. My copy of the target agrees with the search's own code to
1e-6, and the rule applied to the recorded nearness gives the recorded bonus for 99.2 % of
the moves (the rest are captures of a royal and moves ranked before the others were visited).

| | |
| --- | --- |
| Full searches in iterations 37 to 44 | 1,969,393 |
| of them with the root at 0.9 or more, where the bonus acts | 207,345 (10.5 %) |
| Largest shift of a move's logit in the target (the cap, at the weight of 1/2) | 0.49 |
| Target B against target A in those positions, total variation: median | 0.0013 |
| mean | 0.012 |
| share of positions above 0.05 | 8 % |
| The same over all rows that have a policy target, mean | 0.0013 |
| Share of the target on the moves the search looked at, A and B | 26.7 % and 26.8 % (the prior: 26.6 %) |
| Share of the target on the nearest of the moves looked at, A and B | 3.5 % and 3.9 % |
| The target's first move is that nearest move, A and B | 8 % and 35 % |
| Mean nearness under the target (−log2 of the plies to the end), A and B | −9.177 and −9.158 |

- **The two targets are almost the same.** In a position that is led, the values of the moves
  are all near 1, so target A is the prior again (26.7 % against 26.6 % on the moves looked
  at), and three quarters of the target lie on moves the search never looked at, which the
  bonus cannot touch. On the rest the bonus tilts in the right direction (the nearest move
  gains a fifth of its share), by an amount that changes the mean plies to the end under the
  target by about 1.3 %.
- **A correction to 20.4.** I wrote that 0.03 in value is "about one logit at 15 visits" at
  the weight of 1/2. It is 0.49: (50 + 15) × 1/2 × 0.03 / 2. I had left out the last halving.
- **What I conclude.** Two networks trained once on targets that differ by 1.2 % in a tenth of
  the rows will, as far as I can judge, finish alike within the standard error of the
  finishing test (1.8 points on 800 positions). Q1 would very probably fail, and the failure
  would not say whether the policy *can* learn to finish from its target, only that this
  bonus at this size does not teach it in one training. In the loop a tilt repeats, since
  every target is built on the prior before it; that the A/B design does not measure.

*2. What it costs at size M*, from the run's own times (20.4 was counted at size S and said
"under a day beside the run", the match "about five hours"):

| Part | Alone on the GPU |
| --- | --- |
| Two trainings of 32,000 steps (an iteration trains 4,000 in 20 minutes) | 5 h 20 min |
| Four finishing runs for Q1 and Q2, four more with the bonus on (reported) | about 4 h |
| The match of 200 games for Q3, both sides at size M (100 games of M against S took 260 minutes) | about 12 h |
| Together | about 21 h |

Beside the run, the run loses about as much as the test takes (my tests cost the M's training
seven hours that way, 22.1). Started now, it would move the checkpoint after iteration 52
from about 20:00 on 19 December to the evening of 20 December. You weighed five hours of the
run against a match this afternoon and chose the run; this is four times that.

**What I recommend.** Not to play the test of 20.4 as it stands, and to decide after the
checkpoint after iteration 52, which says whether the bonus in the choice of the move is
enough by itself. If it is, the policy target can stay as it is. If you then still want the
question answered, the test needs a target that differs enough to be seen. The choices I see,
none started:

- **(a) Leave the policy target as it is for now.** Nothing is played. The records keep the
  nearness, so nothing is lost by waiting.
- **(b) The same test with a steeper bonus in the target only** (for example four times the
  slope and the cap: up to two logits), judged first by Q1 and Q2 alone (about 9 h), the match
  only if both pass. It asks whether the policy can learn it at all; the limits Q1 to Q3
  would stay as named, and the size of the target's bonus would be named before.
- **(c) The test of 20.4 unchanged**, at the cost above, knowing what I expect of it.

The limits Q1 to Q3 are not changed by any of this; nothing of the test has been played.

**The run.** Iteration 45 started at 20:53. Iteration 52 ends at about 20:00 on 19 December;
the checkpoint follows by itself.

### 22.7 Your decision on the policy target; iterations 45 to 52; the match of the checkpoint, read early

**Your decision of 19 December.** (a): the policy target stays as it is. The test of 20.4 is
withdrawn in its present form; nothing of it was played. You decide on (b), the test with a
steeper bonus in the target only, after the checkpoint after iteration 52, from the games at
the move limit with the bonus on both sides and the plies from the lead to the win; and if
whole games do not end as the finishing tests promise, you want my view of what holds them up
before (b) is played. T9 stays as you set it.

**Iterations 45 to 52.** No tripwire fired.

| Iteration | Leads | Won by the side ahead | Lost | of those with a winner | The last four together | Endgame episodes with a real result | The policy alone against the baseline |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 45 | 909 | 62 % | 6 | 1.06 % | 0.89 % | 68 % | 33.8 % |
| 46 | 934 | 59 % | 4 | 0.72 % | 0.97 % | 63 % | 39.0 % |
| 47 | 869 | 61 % | 5 | 0.94 % | 0.92 % | 65 % | 44.8 % |
| 48 | 930 | 59 % | 6 | 1.08 % | 0.95 % | 68 % | 40.8 % |
| 49 | 897 | 59 % | 9 | 1.66 % | 1.10 % | 64 % | 47.0 % |
| 50 | 908 | 61 % | 4 | 0.72 % | 1.10 % | 67 % | 51.0 % |
| 51 | 943 | 61 % | 5 | 0.86 % | 1.07 % | 67 % | 54.5 % |
| 52 | 905 | 61 % | 6 | 1.08 % | 1.07 % | 67 % | 48.0 % |

T9's limits are 3.0 % and 2.0 %; the highest iteration is 1.66 % and the highest four together
1.10 %. The rate among leads with a winner is a little above the 0.77 % without the bonus
(45 of 4,443 in these eight iterations, 1.01 %). The heads order 84.8 % to 86.5 % of the pairs
(decided positions 77.6 % to 80.9 %).

**The checkpoint after iteration 52** started at 19:47 on 19 December and at 01:30 on
20 December is in its finishing runs with the bonus; its page follows. Its match is played,
and I read your two numbers from its records now (`limit.py`, the code of the page, CPU only).
The match: 100 games against the network of iteration 36, **with the bonus on both sides**,
each network with its own head.

**81.0 % ± 3.1**: 70 won, 22 without a winner, 8 lost. Against the baseline 50 of 50.

| Match against the network of iteration 36, or as named | Bonus | Games | At the move limit | Without a winner | of them led at the end | Leads that hold | of them open at the end | Plies from the lead to the win, median (quartiles) | Won within 2,000 plies of the lead |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Iteration 36 against 24, size S | no | 200 | 57 (28.5 %) | 60 | 29 | 144 | 38 (26 %) | 2,469 (934 to 4,581) | 34 % |
| The M of iteration 36 | no | 100 | 20 | 25 | 13 | 70 | 16 (23 %) | 2,579 (1,186 to 3,433) | 33 % |
| Iteration 40, the reading | no | 100 | 34 | 38 | 20 | 76 | 24 (32 %) | 2,595 (1,127 to 4,467) | 28 % |
| **Iteration 52, the checkpoint** | **yes** | 100 | **19** | 22 | **6** | 71 | 9 (13 %) | **1,684 (971 to 2,702)** | 48 % |

- **Where a side leads, the games now end.** Of the games without a winner, 6 are led at the
  end where 13 and 20 were; of the leads that hold, 13 % are open at the end where 23 % to
  32 % were; the win comes in about two thirds of the plies. This is what the finishing tests
  and self-play said, in whole games.
- **The games at the move limit are 19, as many as in the M's own match without the bonus
  (20), and fewer than in the reading (34).** By this number alone the remedy does not show.
  What these games are has changed:

| Games at the move limit, by the value over the last 1,000 plies as each network's own searches give it | The M of 36 | Iteration 40 | Iteration 52, with the bonus |
| --- | --- | --- | --- |
| Both at 0.9 or more for the same side | 9 | 15 | **2** |
| One at 0.9 or more, the other not | 3 | 3 | 2 |
| Both between 0.5 and 0.9 for the same side | 4 | 6 | 8 |
| Other | 4 | 10 | 7 |
| All | 20 | 34 | 19 |

- **My view of what holds the 19 up.** 15 of them are under 0.9 over their last 200 plies
  (three of these had been at 0.9 earlier and fell back to 0.7 or 0.8), and the bonus acts
  from 0.9 only. The 19 are thin endgames (69 pieces in the median, both sides together); in
  most of the 15 one side has more pieces and is valued at 0.5 to 0.9, and in five of them no
  piece was taken in the last 600 plies or more. So what is left at the limit is
  mostly not "ahead and does not finish" but "ahead and not sure of it": the value does not
  climb. Whether the value is right in these positions (they cannot be won) or too low (they
  can and it does not see how) I do not know; playing their last positions on, as in 17.3,
  would say. I have not done it.
- **Two cautions.** (1) The match differs from the reading in two things at once: the bonus,
  and twelve more iterations of training. The finishing runs of the checkpoint, with and
  without the bonus on the same positions, separate them; they are not all played yet.
  (2) Nineteen games are few: from 34 to 19 is 2.4 standard errors, from 20 to 19 is nothing.
- **L.** 75 games have a first lead; the side that first led loses 2 (2.7 %), against the
  limit of 3 %. One is the network of iteration 52 (led from ply 4,916, lost at 7,541), one
  the network of iteration 36. L does not fire; as I wrote in 22.5, one more would have fired it.
- **Without the bonus the network has not unlearned to finish; it finishes better.** In the
  checkpoint's own finishing runs, played without the bonus, the search wins 84.2 % of the
  fixed positions within 1,024 plies, +6.8 ± 2.3 points against the baseline's 77.5 %. At the
  checkpoints after iterations 12, 24 and 36 it was 77.8 %, 76.2 % and 77.5 %, never apart
  from the baseline. On the positions of iteration 52 it is 71.5 % against the baseline's
  65.0 % (+6.5 ± 2.8; after iteration 36: 66 % against 66 %). Condition (2′) holds on both.
  This is the question of the policy-target test answered from another side: a network
  trained on self-play that was played with the bonus finishes faster without help, though
  its policy target never had the bonus. But the size changed at the same iteration, and I
  have no finishing run of the M of iteration 36 without the bonus to tell the two apart.
  That run (400 fixed positions, about 20 minutes on the GPU beside the run) I can play on
  your word.

## 23. The checkpoint after iteration 52: the first with the bonus in its match

The page is `az/checkpoints/iter2_0052.md` (the record, written by the run). The checkpoint
took 359 minutes and ended at 01:46 on 20 December. Nothing stopped the run: the match is
above 45 %, condition (2′) holds on the fixed set, L did not fire. The run is in iteration 53.
The numbers of the match are those of 22.7, which I had read from the records; the page
agrees with them.

**One thing the run decided by itself, which I think you should look at: the mix went back
to B1 from iteration 53.** It is at the end of this section (23.3).

### 23.1 What you named, in your order

The bonus acted in self-play from iteration 37, in all 16 iterations of this period, in the
choice of the move only. The match of this checkpoint has it on both sides.

| | Checkpoint after iteration 36 (size S, no bonus) | After iteration 52 (size M, with the bonus) |
| --- | --- | --- |
| **Games at the move limit** | 57 of 200 (28.5 %) | **19 of 100 (19.0 %)** |
| Games without a winner; of them led at the end | 60; 29 | 22; **6** |
| **Plies from the lead to the win**, median (quartiles) | 2,469 (934 to 4,581) | **1,684 (971 to 2,702)** |
| Leads that hold: won within 2,000 plies; open at the end | 34 %; 26 % | 48 %; 13 % |
| **Endgame episodes with a real result**, in the last eight iterations of the period | 45 % to 53 % | **63 % to 68 %** |
| **The fixed set**, the search without the bonus, within 1,024 plies | 77.5 % (the baseline 77.5 %) | **84.2 %, +6.8 ± 2.3 points** |
| the same with the bonus | 93.8 % (test F, 19.2) | **94.0 %**, +9.8 ± 1.8 over the search without; 0 lost |
| The positions of the checkpoint's own iteration, without the bonus | 66 % (the baseline 66 %) | 71.5 % (the baseline 65.0 %), +6.5 ± 2.8 |
| the same with the bonus | 88.5 % (test F, 19.2) | 89.5 %, +18.0 ± 2.3 over the search without; 0 lost |
| **The score against the previous checkpoint** | 57.5 % ± 2.9 against iteration 24 (200 games) | **81.0 % ± 3.1** against iteration 36 (70 won, 22 without a winner, 8 lost) |
| Against the baseline | | 50 of 50 |

The M of iteration 36 scored 66.5 % ± 4.0 against the same network of iteration 36 without the
bonus (22.1); the reading after iteration 40 was 59.0 % ± 3.8 without the bonus (22.4).

- **Do whole games end as the finishing tests promise?** Where a side leads, yes, in the
  measure the games allow: the win comes in two thirds of the plies, half as many led games
  stay open, and of the games without a winner 6 are led at the end where 13 to 20 were. The
  finishing tests' "wins within 1,024 plies" cannot be met in whole games, where a lead
  begins with 167 pieces on the side behind in the median and two royals to take.
- **The games at the move limit are 19 of 100**, which is no fewer than the M had without the
  bonus (20) and fewer than the reading (34). Of the 19, 15 are under 0.9 at their end, where
  the bonus does not act (22.7). If this number is to fall further, it is in those games
  and not in the choice among winning moves.
- **The worry of 22.4 is answered.** A network that has learned from self-play with the bonus
  does not play worse without it: without the bonus it finishes better than any checkpoint
  before on the fixed set, the first time above the baseline by more than two standard
  errors. The bonus still adds 10 to 18 points on top. With the bonus the two networks
  finish alike (93.8 % and 94.0 % on the fixed set, 88.5 % and 89.5 % on their own
  positions): what the period has gained in finishing, it has gained without the bonus.
- **The policy target.** The network finishes faster without help although its policy target
  never had the bonus. Size and bonus came in together, so I cannot say which of the two it
  is (22.7; the finishing run of the M of iteration 36 that would separate them waits for
  your word). Either way I see nothing in this checkpoint that (b) would be needed for.

### 23.2 The guards, the heads, and what else the page shows

- **L:** 75 games have a first lead; the side ahead loses 2 (2.7 %), limit 3 %. Not fired.
- **T9:** quiet in all 16 iterations (22.7).
- **The heads** in the match: the network of iteration 52 orders 86.9 % of the held-out pairs
  (decided positions 82.1 %), the network of iteration 36 85.8 % (80.6 %). Over the period the
  heads of the series went from 85.3 % to 86.4 % (decided positions 80.2 %, down to 77.5 % at
  iteration 43, up to 80.9 %).
- **The weight of the policy target** stays 1/2 (at 1/4 the target loses 0.0801, at 1/2
  0.0752, at 1 0.1194).
- **A number that has moved far, which I report without a reading.** In the match, in decided
  positions where the mover can take a royal and the search decides, the network of iteration
  52 takes it in 41 % (prior on the capture 0.14 in the median). At the checkpoints before it
  was 73 % (iteration 36, prior 0.64) and 82 % to 97 % (iteration 24). The games are won
  faster all the same, and in 17.6 and section 7 the capture of a free royal was not better by
  real results; but a prior of 0.14 on a capture that is there is a change, and the bonus,
  which never counts against the capture of a royal, may still add to other moves. The royals
  left when all could be kept are 2.7 per 100,000 plies for the network of iteration 52
  against 15.1 for the network of iteration 36, the lowest so far.

### 23.3 The mix went back to B1 from iteration 53, by the rule of 3.3, and I doubt the rule's reason holds

The rule (method 3.3): if the AUC of the value against real results on unseen rows 257 to
1,024 plies before the end is under its lowest value of day 1 (0.979) in three iterations in
a row, the mix goes back from B1.5 to B1 at the next checkpoint. It was under it in 15 of the
16 iterations of this period, ten in a row at the end. The run wrote `"53": "B1"` into the
schedule and iteration 53 is playing with B1 (E 60 % of the plies instead of 45 %, M 25 %
instead of 35 %, O 5 % instead of 10 %).

The rule's reason was that B1.5 has fewer E plies and so fewer real results, and the value
far from the end might suffer. What the reports show:

| Unseen rows 257 to 1,024 plies before the end of an episode with a real result | Iterations 25 to 36 | Iterations 37 to 52 |
| --- | --- | --- |
| AUC of the value, mean (range) | 0.984 (0.975 to 0.993) | 0.969 (0.947 to 0.987) |
| AUC of the material, mean (range) | 0.940 (0.913 to 0.977) | 0.833 (0.800 to 0.881) |
| The value above the material | 0.044 | 0.136 |
| Such rows among 20,000 | 1,546 | 2,120 |

- The value fell by 0.015 and the material by 0.107. The positions of this class have
  changed: with the bonus the wins come sooner, so a position 257 to 1,024 plies before the
  end is now one in which less is decided, and the pieces say much less about it. The value
  has kept nearly all of its skill on harder positions; against the material it is better
  than before.
- There are more real results than before, not fewer (63 % to 68 % of the E episodes against
  45 % to 53 %; 2,120 rows of this class against 1,546), which is the opposite of the reason
  the rule was made for.
- The drop begins at iteration 37, with the bonus and the size together, and not with the mix,
  which had been B1.5 since iteration 13.

So the rule fired on a floor of day 1 that no longer measures the same positions. It is your
rule and the run kept it; I have not touched the schedule.

**Decision for you.** I recommend the mix B1.5 again from the next iteration not started, and
the rule either set aside or given a floor that you name from the iterations with the bonus
(for instance: the value's AUC in this class under 0.94, the lowest of iterations 37 to 52
being 0.947, three in a row). B1 does no harm in the meantime that I can see: it is the mix of
day 1 with more endgames. The other choice is to leave B1 as the rule has it. Each iteration
that passes plays about a million plies in the mix that then holds.

### 23.4 The state at 02:15 on 20 December

The run is in iteration 53 (mix B1, size M, with the bonus), started at 01:46. The next
checkpoint is after iteration 68, in about two days. Open with you: the mix (23.3); the
finishing run of the M of iteration 36 without the bonus, 20 minutes beside the run (22.7);
(b), which you decide. Nothing else waits.

### 23.5 Your decisions of 20 December, and the reading of the finishing run named before it is played

**Your decisions.** (1) The mix is B1.5 again from the next iteration not started, and the
rule keeps its form with a floor for the series as it is now: the value's AUC 257 to 1,024
plies before the end under 0.94 in three iterations in a row sends the mix back to B1 at the
next checkpoint; a change of size or of the search names a new floor before it acts. (2) The
finishing run of the M of iteration 36 without the bonus on the fixed set is played. (3) (b)
is withdrawn; the policy target stays as it is and the nearness stays in the records. And one
number to follow from the records, the capture of a royal in decided positions, by the next
checkpoint (23.7).

**The mix and the floor, as done** (commit 3848194).

- The next iteration not started was 55: iteration 54 had begun at 04:39 with B1, before your
  answer. So iterations 53 and 54 are played with B1 and **B1.5 holds again from iteration
  55**. The schedule of the series has `"mix": {"55": "B1.5"}` and
  `"floor": {"55": {"1024": 0.94}}`.
- The count of iterations in a row begins anew with the floor, and the decision at a
  checkpoint leaves out iterations judged by an earlier floor. Without this the eleven and
  twelve in a row that iterations 53 and 54 report under the floor of day 1 would have sent
  the mix back again after iteration 68.
- You named a floor for the class of 257 to 1,024 plies only. The class of more than 1,024
  plies is reported and has **no floor now** (its floor of day 1 was 0.766; in iterations 37
  to 52 it was 0.830 to 0.933). If you want one for it, name it.
- **The run's controlling process had to be started again** for the decision at the
  checkpoint to follow the new rule: it has been in memory since 16 December and decides the
  mix itself. I asked it to stop after iteration 54 (`days.py stop`) and start it again at
  once (`start_days.sh --again`); iteration 54 is not disturbed, and the gap is a few seconds.

**The finishing run: how I will read it, named before it is played.** The 400 fixed
positions, the search of the M of iteration 36 as the side ahead without the bonus, the
baseline as the defender, as at a checkpoint. Wins within 1,024 plies, compared position by
position with the two runs that exist: the network of iteration 36 at size S (77.5 %) and the
network of iteration 52 (84.2 %).

- **Size:** the M of 36 is not below the network of iteration 52 by more than two standard
  errors, and is above the S of 36 by more than two.
- **Self-play with the bonus:** the M of 36 is below the network of iteration 52 by more than
  two standard errors, and not above the S of 36 by more than two.
- **Both, or not told apart:** anything else. With 400 positions a standard error of a
  difference is about 2.3 points, and the whole gap is 6.7, so this is the likeliest
  outcome unless one cause carries nearly all of it.

It takes about 20 minutes on GPU 0 beside iteration 54 and slows that iteration by about as much.

### 23.6 The finishing run of the M of iteration 36: it is not the size

Played from 07:14 to 07:51 on 20 December: 37 minutes, not the 20 I had said, because it
shared the GPU with iteration 54, which took 190 minutes instead of about 173. The 400 fixed
positions, the search without the bonus as the side ahead, the baseline as the defender.

| The side ahead, without the bonus | Wins | within 512 plies | within 1,024 | Loses | Cut at 2,048 | Plies of the wins, median (quartiles) |
| --- | --- | --- | --- | --- | --- | --- |
| The network of iteration 36, size S | 91.8 % | 58.0 % | 77.5 % | 0 | 8.2 % | 284 (96 to 786) |
| **The M of iteration 36** | 94.8 % | 58.5 % | **76.8 %** | 0 | 5.2 % | 324 (88 to 770) |
| The network of iteration 52, size M | 96.0 % | 64.2 % | 84.2 % | 0 | 4.0 % | 325 (94 to 680) |

| Position by position | within 512 | within 1,024 | by the cut at 2,048 |
| --- | --- | --- | --- |
| The M of 36 less the S of 36 | +0.5 ± 2.4 | **−0.8 ± 2.4** | +3.0 ± 1.5 |
| The network of 52 less the M of 36 | +5.8 ± 2.6 | **+7.5 ± 2.2** | +1.2 ± 1.4 |

**By the reading named in 23.5: self-play with the bonus, and not the size.** The M of
iteration 36 is below the network of iteration 52 by 3.4 standard errors and is not above
the S of iteration 36 at all, within 1,024 plies. The change of size brought nothing to the
speed of finishing (it wins a few more positions by 2,048 plies, two standard errors); the
sixteen iterations after it brought all of the 6.7 points.

- **What this does and does not separate.** It separates the size from the sixteen
  iterations. Those iterations were played with the bonus, and I named the reading by that;
  strictly, it could also be sixteen more iterations of training of any kind. Against that:
  the 24 iterations from 13 to 36, without the bonus, did not move the fixed set at all
  (77.8 %, 76.2 %, 77.5 %).
- **For the policy target** this is the result you asked the test of 20.4 for, reached
  another way: the network trained on games that were played with the bonus finishes faster
  without help, with a policy target that never had the bonus. The value target and the
  positions the network sees come from games that end sooner, and that has been enough.

### 23.7 The capture of a royal, put to the games of self-play once more

You asked for it with the next checkpoint; the records were there, so it is here now, and
the checkpoint after iteration 68 will repeat it for its own period by itself
(`limit.py taken`, commit 50a3e72; CPU only, a few seconds an iteration).

**What is counted.** Self-play of iterations 37 to 52. Every position in which the mover can
take a royal and the search decides the move (a root that is played by rule, such as the
capture of the last royal, is left out): 22,430 positions, the capture **taken in 35.1 %**.
For each: the search's value of the position for the mover, whether a royal is taken, and
what becomes of the episode for the mover. Of every episode only the first such position in
each class of value is used below, so that the rows are of different episodes. "Won" is won
within the horizon of the episode; an episode cut at its horizon is neither won nor lost.

| Value of the position | Taken, of all such positions | Episodes: taken, not taken | The mover wins: taken | not taken | Taken less not taken | Plies to the win, median: taken | not taken | The mover loses: taken, not taken |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| under 0 | 23 % | 1,254; 1,488 | 6.0 % | 4.9 % | +1.1 ± 0.9 | 193 | 323 | 21.5 %; 22.0 % |
| 0 to 0.5 | 31 % | 1,255; 1,131 | 11.7 % | 12.4 % | −0.7 ± 1.3 | 245 | 373 | 4.9 %; 4.6 % |
| 0.5 to 0.9 | 37 % | 1,213; 885 | 25.8 % | 23.1 % | +2.8 ± 1.9 | 199 | 285 | 2.1 %; 1.0 % |
| 0.9 to 0.97 | 62 % | 554; 215 | 52.9 % | 49.3 % | +3.6 ± 4.0 | 141 | 165 | 0.9 %; 0.5 % |
| 0.97 to 0.99 | 67 % | 459; 136 | 76.9 % | 58.1 % | **+18.8 ± 4.7** | 89 | 105 | 0.4 %; 0.7 % |
| 0.99 or more | 81 % | 1,073; 122 | 87.5 % | 76.2 % | **+11.3 ± 4.0** | 37 | 79 | 0; 0 |

Like with like: within a class the mean value of the two groups differs by at most 0.06 below
0.9 and by at most 0.01 from 0.9 on, and the pieces on the board are alike (162 to 247 in the
decided classes). One thing was not alike: at 0.99 or more the positions where the royal is
not taken have less of the episode left (263 plies to the horizon in the median against
455), and a position near its horizon is cut more often whatever is played. So the same
table for positions with 256 plies or more left to the horizon:

| Value of the position | Episodes: taken, not taken | The mover wins: taken | not taken | Taken less not taken | Plies to the win, median: taken | not taken |
| --- | --- | --- | --- | --- | --- | --- |
| under 0 | 842; 1,033 | 7.8 % | 6.6 % | +1.3 ± 1.2 | 204 | 332 |
| 0 to 0.5 | 844; 783 | 15.6 % | 17.1 % | −1.5 ± 1.8 | 294 | 388 |
| 0.5 to 0.9 | 818; 588 | 33.7 % | 31.5 % | +2.3 ± 2.5 | 241 | 337 |
| 0.9 to 0.97 | 351; 141 | 71.2 % | 64.5 % | +6.7 ± 4.7 | 189 | 199 |
| 0.97 to 0.99 | 320; 88 | 92.5 % | 77.3 % | **+15.2 ± 4.7** | 103 | 154 |
| 0.99 or more | 688; 65 | 98.8 % | 95.4 % | +3.5 ± 2.6 | 48 | 114 |

**What the games say.**

- **In positions that are not decided (under 0.9), taking the royal changes the result of the
  episode by nothing that can be seen**: within two standard errors in every class, in both
  tables. Where the episode is won, it is won sooner after the capture (by 80 to 130 plies in
  the median). In the class of 0.5 to 0.9 the mover loses a little more often after it (2.1 %
  against 1.0 %, 25 and 9 episodes).
- **In decided positions the capture is followed by more wins within the episode and by
  sooner ones, and by no more losses.** The difference is clear between 0.97 and 0.99 (15 to
  19 points, three to four standard errors, with room or without). At 0.99 or more it is 11
  points in all positions and 3.5 ± 2.6 where the episode has room: there nearly everything
  is won either way, and what the capture buys is time (48 plies against 114). Between 0.9
  and 0.97 it is 4 to 7 points, inside two standard errors.
- **So the answer has changed since section 7 and 17.6**, where the capture of a free royal
  was not better by real results: in the games of these 16 iterations, where the search
  values the position at 0.97 or more, the side that takes the royal wins more of its
  episodes and wins them sooner.
- **It is a comparison of what the search chose, not a trial.** Where the search does not
  take, it may be because the capture is worse there (it loses the capturing piece, or
  another move wins at once), and such positions may be harder in themselves. The value and
  the pieces are alike in the two groups; what I cannot make alike is why the search
  refrained. A trial would play both moves from the same positions, on the GPU; you have not
  asked for it and I do not propose it now.

**How often it is taken, against the period before.** Iterations 25 to 36 (size S, no bonus),
the same count: 12,068 positions, taken in 39.6 %.

| Value of the position | Taken, iterations 25 to 36 | Taken, iterations 37 to 52 |
| --- | --- | --- |
| under 0 | 24 % | 23 % |
| 0 to 0.5 | 37 % | 31 % |
| 0.5 to 0.9 | 53 % | 37 % |
| 0.9 to 0.97 | 63 % | 62 % |
| 0.97 to 0.99 | 76 % | 67 % |
| 0.99 or more | 87 % | 81 % |
| A capture that is free by the audit's count | 87 % of 806 | 89.5 % of 1,606 |

- **In self-play the capture in decided positions is taken in 72 %** (2,357 of 3,291 at 0.9
  or more; 76 % in the period before). The 41 % of the checkpoint's match is another count:
  there "decided" is a lead that holds over 200 plies and the mover is the side ahead, in
  whole games against another network. The two do not contradict each other, but the fall in
  the match (82 %, 73 %, 41 % for the checkpoint's own network over three checkpoints) is steeper than in self-play (76 %
  to 72 %).
- Where it has fallen most in self-play is between 0.5 and 0.9: 53 % to 37 %. That is the
  class in which, by the table above, taking it makes no difference to the result.
- In the period before, the differences in decided positions point the same way with fewer
  episodes (+10.8 ± 7.9 between 0.97 and 0.99, +22.2 ± 8.6 at 0.99 or more).

The tables with every class and both periods: `RUN/probe/limit/taken_iter2_37-52.md` and
`taken_iter2_25-36.md`. I order nothing from this and change nothing; you said no repair.

## 24. The checkpoint after iteration 68

The page is `az/checkpoints/iter2_0068.md`. The checkpoint took 325 minutes and ended at
05:22 on 22 December. Nothing stopped the run: the match is above 45 %, condition (2′) holds
on the fixed set, L and T9 did not fire, and the rule for the mix found nothing under its
floor. The run is in iteration 69; the next checkpoint is after iteration 84.

### 24.1 The numbers you follow

The match: 100 games against the network of iteration 52, with the bonus on both sides.

| | After iteration 36 (S, no bonus) | After iteration 52 | After iteration 68 |
| --- | --- | --- | --- |
| **The score against the previous checkpoint** | 57.5 % ± 2.9 | 81.0 % ± 3.1 | **86.0 % ± 3.0** (80 won, 12 without a winner, 8 lost) |
| **Games at the move limit** | 57 of 200 | 19 of 100 | **11 of 100** |
| Games without a winner; of them led at the end | 60; 29 | 22; 6 | 12; **6** |
| **Plies from the lead to the win**, median (quartiles) | 2,469 (934 to 4,581) | 1,684 (971 to 2,702) | **1,110 (462 to 2,418)** |
| Leads that hold: won within 2,000 plies; open at the end | 34 %; 26 % | 48 %; 13 % | 61 %; 12 % |
| Mean plies of a game | | 4,492 | 3,020 |
| **Endgame episodes with a real result**, over the period | 45 % to 53 % | 63 % to 68 % | **64 % to 70 %** |
| **The fixed set**, without the bonus, within 1,024 plies | 77.5 % | 84.2 % | **84.0 %**, +6.5 ± 2.5 over the baseline |
| the same with the bonus | 93.8 % | 94.0 % | 95.2 %, +11.2 ± 1.8 over the search without; 0 lost |
| The positions of the checkpoint's own iteration, without the bonus | 66 % | 71.5 % | 74.8 %, +10.5 ± 2.4 over the baseline |
| the same with the bonus | 88.5 % | 89.5 % | 91.2 %, +16.5 ± 2.1 over the search without; 0 lost |
| The policy alone against the baseline, last iteration of the period | | 48.0 % | 72.8 % |
| Against the baseline, the search | 50 of 50 | 50 of 50 | 50 of 50 |

- **Whole games end sooner again.** The win comes 1,110 plies after the lead in the median
  where it took 1,684 a checkpoint ago and about 2,500 before the bonus; three leads in five
  are won within 2,000 plies; the games at the move limit are 11.
- **The fixed set without the bonus has not moved** (84.2 % to 84.0 %); the gain of the
  period before is kept and not added to. On the network's own positions it is 3 points more,
  inside the error.
- **The policy alone** went from 48 % to 73 % against the baseline over the period, the
  largest rise of that number in the series.
- **What the 11 games at the limit are.** At the last checkpoint 15 of 19 were under 0.9 at
  their end. Now 10 of the 11 are valued above 0.75 for one side by both networks, and 9 have
  a lead that holds, begun 8,551 plies before the end in the median. Four are at 0.9 or more
  by both searches; in three of those no piece was taken for 1,000 to 3,200 plies (the side
  behind has 6, 19 and 73 pieces and one or two royals). So what is left are again games
  that are led and not finished, fewer than before, and in them the bonus acts and does not
  suffice: the search does not find the way in, and the head's nearness does not show it.

### 24.2 The guards

- **L: 2 of 83 first leads lost (2.4 %), limit 3 %. Not fired; a third would have fired it.**
  Both are the network of iteration 68, and both are of a kind not seen before: **a lead that
  holds to the end and is lost** (0 of 665 such leads in the six matches before; 2 of 82
  now). In both games each side has one royal left, both searches value the position at 0.99
  for the network of iteration 68, and it plays a move after which the other side has a
  forced win in three and takes the last royal (plies 2,870 and 2,927). In one of them it had
  let the first of its two royals be taken eight plies earlier, at 0.95. The search of 64
  simulations did not see a loss three plies deep at its own royal. Whether the bonus has a
  part in it (it adds up to 0.03 to moves that the head calls nearer, among moves all valued
  at 0.99) I cannot say from two games; before the bonus, first leads were lost at the same
  rate (8 of 693 in the six matches before), though none of those that held.
- **T9:** quiet in all 16 iterations. Among leads with a winner 85 of 9,688 are lost over the
  period (0.88 %); the highest iteration is 1.54 %, the highest four together 1.16 %, against
  3.0 % and 2.0 %.
- **The mix.** Iterations 53 and 54 were played with B1, 55 to 68 with B1.5. The value's AUC
  257 to 1,024 plies before the end was 0.960 to 0.984 in those 14, never under the floor of
  0.94; the rule changed nothing. The class of more than 1,024 plies, which has no floor,
  was 0.827 to 0.944.
- **Condition (2′)** holds on both sets. **The weight of the policy target** stays 1/2.
- **The heads:** the network of iteration 68 orders 87.6 % of the held-out pairs (decided
  positions 82.3 %); over the period 86.2 % to 87.7 % (81.7 % to 82.9 %).

### 24.3 The capture of a royal: the number has moved further

The page has the count for its own period by itself now (iterations 53 to 68: 26,718
positions in which a royal can be taken and the search decides).

| Value of the position | Taken, iterations 25 to 36 | 37 to 52 | **53 to 68** | Won, taken less not taken, iterations 53 to 68 (first of every episode) | the same with 256 plies or more left |
| --- | --- | --- | --- | --- | --- |
| under 0 | 24 % | 23 % | 22 % | +0.9 ± 0.8 | +1.0 ± 1.1 |
| 0 to 0.5 | 37 % | 31 % | 26 % | −0.6 ± 1.5 | −1.4 ± 2.0 |
| 0.5 to 0.9 | 53 % | 37 % | **27 %** | **+8.3 ± 1.9** | **+7.9 ± 2.5** |
| 0.9 to 0.97 | 63 % | 62 % | **37 %** | +7.4 ± 3.4 | +8.1 ± 3.7 |
| 0.97 to 0.99 | 76 % | 67 % | **51 %** | +6.1 ± 3.5 | +5.6 ± 3.2 |
| 0.99 or more | 87 % | 81 % | **69 %** | +7.8 ± 2.4 | +1.2 ± 1.2 |
| All decided (0.9 or more) | 76 % | 72 % | **55 %** | | |
| All such positions | 39.6 % | 35.1 % | 30.8 % | | |

- **In self-play the capture in decided positions is now taken in 55 %, where it was 72 % a
  period ago and 76 % before the bonus.** In 23.7 I wrote that the fall in self-play was
  slight; over this period it is not. In the match it is 42 % for the network of iteration
  68 (41 % for iteration 52), with a prior of 0.09 on the capture in the median (0.14); the
  prior on the capture of the free royal at the fixed starts is 0.552 (0.626, and 0.744
  after iteration 36).
- **And where it is taken, the episode is won more often**, from 0.5 upwards: 6 to 8 points
  in every class, two to four standard errors. This period the class of 0.5 to 0.9 shows it
  too (+8.3 ± 1.9), where the period before showed nothing (+2.8 ± 1.9). At 0.99 or more the
  difference is in time and in episodes near their horizon, as before (43 plies to the win
  against 81; +1.2 ± 1.2 with room).
- **So the two lines cross:** the capture is followed by better results, by this comparison,
  and it is played less and less. The comparison is still of what the search chose and not a
  trial (23.7). I do not know why the share falls. Two things that could be looked at from
  the records without the GPU, if you want them: whether, in the positions where the capture
  is not taken, the bonus was what turned the choice (the records keep the bonus of every
  root move), and how the prior on the capture moves with the value of the position.
- You ordered no repair and I propose none here. If the trend goes on, the next checkpoint
  will show it; a trial that plays both moves from the same positions would settle whether
  the capture is the better move, on the GPU, and is yours to order.

### 24.4 The state at 06:00 on 22 December

The run is in iteration 69 (size M, mix B1.5, with the bonus in the choice of the move, the
policy target without it), started at 05:22. The next checkpoint is after iteration 84, on
24 December. Nothing waits for an answer; open for you if you want them: a floor for the
class of more than 1,024 plies, and the two looks at the capture named in 24.3.

## 25. The checkpoint after iteration 84

The page is `az/checkpoints/iter2_0084.md`. The checkpoint took 278 minutes and ended at
07:11 on 24 December. No guard stopped the run. **The rule for the mix acted: B1 from
iteration 85** (25.2). The run is in iteration 85; the next checkpoint is after iteration 100.

### 25.1 The numbers you follow

The match: 100 games against the network of iteration 68, with the bonus on both sides.

| | After iteration 52 | After iteration 68 | After iteration 84 |
| --- | --- | --- | --- |
| **The score against the previous checkpoint** | 81.0 % ± 3.1 | 86.0 % ± 3.0 | **86.0 % ± 3.2** (82 won, 8 without a winner, 10 lost) |
| **Games at the move limit** | 19 of 100 | 11 of 100 | **6 of 100** |
| Games without a winner; of them led at the end | 22; 6 | 12; 6 | 8; 4 |
| **Plies from the lead to the win**, median (quartiles) | 1,684 (971 to 2,702) | 1,110 (462 to 2,418) | **597 (348 to 1,453)** |
| Leads that hold: won within 2,000 plies | 48 % | 61 % | 82 % (60 of 73) |
| **Endgame episodes with a real result**, over the period | 63 % to 68 % | 64 % to 70 % | **69 % rising to 82 %** |
| **The fixed set**, without the bonus, within 1,024 plies | 84.2 % | 84.0 % | **85.0 %**, +7.5 ± 2.3 over the baseline |
| the same with the bonus | 94.0 % | 95.2 % | **98.0 %**, +13.0 ± 1.8 over the search without; 0 lost |
| The positions of the checkpoint's own iteration, with the bonus | 89.5 % | 91.2 % | 98.2 %; 0 lost |
| The policy alone against the baseline, over the period | to 48 % | 54 % to 73 % | 67 % to 79 % |
| First royal taken by the checkpoint's network | | 65 % | 73.5 % |

- **Whole games end sooner a third time:** 597 plies from the lead to the win, 6 games at the
  limit, four leads in five won within 2,000 plies.
- **Self-play ends more often by itself:** the endgame episodes with a real result rose
  through the whole period, from 69 % to 82 %, and T4 from 74 % to 89 %.
- **The fixed set without the bonus is where it was** (85.0 %); with the bonus it is at
  98 %, so little is left to measure there.

### 25.2 The guards, and the mix

- **L: 0 of 73 first leads lost.** The two lost leads of the last checkpoint have no
  successor in this match.
- **T9: quiet, and nearer its limits than before.** Among leads with a winner 159 of 14,789
  are lost over the period (1.08 %; the period before 0.88 %). The highest iterations are
  2.01 % (81) and 1.97 % (78) against 3.0 %; the highest four together 1.46 % against 2.0 %.
  The leads with a winner themselves rose from about 600 to about 1,500 an iteration.
- **The mix goes back to B1 from iteration 85, by the rule as you named it.** The value's
  AUC 257 to 1,024 plies before the end was under 0.94 in iterations 81, 82 and 83 (0.916,
  0.936, 0.932), and in 78 and 79 before (0.938, 0.937). It sank through the period, from
  0.967 to about 0.935, while the real results rose from 69 % to 82 %.
- **My view of it, as at the checkpoint after 52:** I cannot tell from this number whether
  the value has become worse far from the end, or whether the positions in that class have
  become harder ones as more episodes end by themselves (those that still take 257 to 1,024
  plies are the less clear ones). The match, the finishing sets and L show no harm. The rule
  acted as ordered and I have left it so; whether B1 stays is yours to decide. The floor
  of 0.94 goes on being counted in the reports; with B1 in use the rule has nothing more to
  change.
- **The head over the plies to the end is weaker:** it orders 85.0 % of the held-out pairs
  (87.6 % at the last checkpoint; in decided positions 81.8 % against 82.3 %), falling
  evenly through the period. The bonus with it still brings +13.0 points on the fixed set.
- **Condition (2′)** holds on both sets. **The weight of the policy target** stays 1/2.

### 25.3 The capture of a royal: taken less again

Iterations 69 to 84: 69,212 positions in which a royal can be taken and the search decides
(26,718 in the period before: such positions come two and a half times as often).

| Value of the position | Taken, 37 to 52 | 53 to 68 | **69 to 84** | Won, taken less not taken, 69 to 84 (first of every episode) | the same with 256 plies or more left |
| --- | --- | --- | --- | --- | --- |
| under 0 | 23 % | 22 % | 13 % | +0.5 ± 0.9 | +0.7 ± 1.1 |
| 0 to 0.5 | 31 % | 26 % | 14 % | +4.1 ± 1.7 | +3.8 ± 2.0 |
| 0.5 to 0.9 | 37 % | 27 % | 17 % | +7.8 ± 1.6 | +5.6 ± 1.9 |
| 0.9 to 0.97 | 62 % | 37 % | 29 % | **+10.4 ± 2.2** | **+12.7 ± 2.4** |
| 0.97 to 0.99 | 67 % | 51 % | 40 % | +7.3 ± 2.3 | +4.9 ± 2.0 |
| 0.99 or more | 81 % | 69 % | 61 % | +7.0 ± 1.5 | +1.5 ± 0.8 |
| All decided (0.9 or more) | 72 % | 55 % | **46 %** | | |
| All such positions | 35.1 % | 30.8 % | 20.4 % | | |

- Both lines go on as at the last checkpoint: the capture is taken less in every class, and
  where it is taken the episode is won more often, now from a value of 0 upwards and by up
  to 12.7 ± 2.4 points. The prior on the capture of the free royal at the fixed starts is
  0.523 (0.552); in the match the prior on a capture that can be taken is 0.07 in decided
  positions in the median.
- It remains a comparison of what the search chose. The two looks from the records and the
  trial on the GPU named in 24.3 are still open, and I have started neither.

### 25.4 The state at 07:30 on 24 December

The run is in iteration 85 (size M, mix B1 by the rule, with the bonus in the choice of the
move). The next checkpoint is after iteration 100, on 26 December. Open for you: whether the
mix stays B1 or goes back to B1.5 with another floor; the two looks at the capture and the
trial; a floor for the class of more than 1,024 plies.

## 26. After the checkpoint after iteration 84: the decisions of 24 December

**Decided by you on 24 December:** the mix is B1.5 again and the rule of 3.3 is set aside with
its floor; the two looks at the capture of a royal and the trial are ordered, no repair; T9
stays; the numbers for a mix further towards the opening and the middle game come with the
next checkpoint.

**The mix.** Iteration 89 was running when the decision came, so B1.5 holds from iteration
90 (85 to 89 are B1). The schedule names an empty floor from iteration 90: the reports go on
printing the two AUCs and judge neither, and the run changes the mix no more by itself.

### 26.1 Why the root test did not remove the losing move (the two games of 24.2)

It did what it is built to do; the games were lost one move earlier, deeper than it looks.

- **Game 71, ply 2,927.** Of 1,318 legal moves 1,317 leave the last royal to be taken at
  once and are removed before the search. The one move left was tested, the test fired, and
  it was played as the only move: "every move tested loses, one has to be played".
- **Game 0, ply 2,870.** The test fired on 32 of 32 moves tested. That is its budget (twice
  the 16 sampled moves); after it the next 16 moves by the prior enter the search untested,
  and one of them was played. It lost by force as well.
- So in both games the position was already lost when the test fired: the other side had a
  forced win in five after the network's move before (plies 2,868 and 2,925), valued at 0.99.
  The test looks three plies deep at the sampled moves; a win in five is outside it.
- **One limit of the test that these records show:** where 16 or more of the 32 tested moves
  lose, the moves after the 32nd are searched without a test. In game 0 I cannot say from
  the record whether one of the 1,811 moves never tested would have held.

### 26.2 The leads lost in self-play in iterations 69 to 84

From the game records: 189 leads lost of 15,410 with a winner (the reports count on the rows
of training and have 159 of 14,789). Every won episode of self-play ends by the rule at the
root (win in three, then win in one), so the question is whether the side ahead still
thought itself ahead at its last own move.

| The value at the last move the losing side's search decided | Lost leads | in a fast search | in a full search |
| --- | --- | --- | --- |
| **0.9 or more: lost by a move of that kind** | **29** | 21 | 8 |
| 0 to 0.9 | 73 | 60 | 13 |
| under 0: the lead was gone before | 87 | 65 | 22 |

- **29 of 189 (15 %)** are lost as the two games of the match were: valued at 0.9 or more
  and lost by force three plies later. The other 160 had turned before the end.
- **Of the 8 in a full search**, where the record keeps the test: in 3 the move played was
  itself proven lost (all moves left lose), in 5 the budget of 32 tests was used up (in 4 of
  them not every tested move lost, so the move played was one never tested).
- **The 21 in a fast search** have no record of the test. A fast search samples 4 moves and
  tests 8 at most, with 8 simulations.
- Over the periods the share of leads with a winner lost in this way is 0.07 % (iterations
  25 to 36), 0.13 %, 0.13 % and 0.19 % (69 to 84): 3, 12, 13 and 29 leads.

### 26.3 The two looks at the capture, from the records

Full searches only (a quarter of the positions; the fast ones keep no detail).

**Was the bonus what turned the choice? No.** In positions under 0.9 the bonus does not act,
and there the share taken fell most. In decided positions that were not taken, the capture
had the higher value without the bonus and the lower with it in 1 % (0.9 to 0.97), 9 % and
14 % (0.99 or more) in iterations 69 to 84; against that, in 15 %, 11 % and 9 % of those
that were taken the bonus was what made the capture the best. The two cancel.

**What the search does with the capture where it is not taken** (iterations 69 to 84):

| Value | Not taken | The capture is not among the sampled moves | Sampled and valued lower than the move played | by how much, median |
| --- | --- | --- | --- | --- |
| under 0 | 5,567 | 22 % | 75 % | 0.14 |
| 0 to 0.5 | 3,292 | 17 % | 81 % | 0.17 |
| 0.5 to 0.9 | 3,339 | 16 % | 80 % | 0.10 |
| 0.9 to 0.97 | 834 | 18 % | 75 % | 0.04 |
| 0.97 to 0.99 | 471 | 17 % | 68 % | 0.012 |
| 0.99 or more | 587 | 10 % | 66 % | 0.001 |

**How the prior on the capture moves** (median over the positions of the class):

| Value | Iterations 25 to 36 | 37 to 52 | 53 to 68 | 69 to 84 | Not sampled at all, 25 to 36 | 69 to 84 |
| --- | --- | --- | --- | --- | --- | --- |
| under 0 | 0.375 | 0.169 | 0.053 | 0.015 | 1 % | 20 % |
| 0 to 0.5 | 0.494 | 0.289 | 0.110 | 0.026 | 1 % | 15 % |
| 0.5 to 0.9 | 0.524 | 0.293 | 0.082 | 0.027 | 0 % | 13 % |
| 0.9 to 0.97 | 0.363 | 0.311 | 0.086 | 0.043 | 1 % | 13 % |
| 0.97 to 0.99 | 0.598 | 0.417 | 0.139 | 0.076 | 2 % | 11 % |
| 0.99 or more | 0.844 | 0.729 | 0.596 | 0.383 | 1 % | 4 % |

- **The policy is unlearning the capture in every class of the value**, also where the
  mover is behind and no bonus acts: from about one half to about 0.03 in four periods.
- **It follows the search's own values:** where the capture is sampled and not played, the
  search values it lower than the move played, by 0.10 to 0.17 below 0.9. The policy target
  is built from those values. So the question the trial has to answer is whether that
  valuation is right: whether the position after taking a royal is in truth worse than the
  position after the move the search prefers.

### 26.4 Royals left when all could be kept: the same thing from the other side

| Iterations | Royals left when all could be kept, per 100,000 plies | The opponent takes it at once |
| --- | --- | --- |
| 25 to 36 | 11.4 | 36 % |
| 37 to 52 | 12.5 | 42 % |
| 53 to 68 | 20.6 | 34 % |
| 69 to 84 | 42.1 | 27 % |

- Yes, as far as the records can say. A royal left to be taken is taken at once in 27 % of
  the cases, where it was 42 %; and it is left 3.4 times as often. A search of 64 simulations
  that gives the opponent's capture a prior of 0.02 seldom looks at it, so leaving the royal
  costs nothing in its tree.
- Two thirds of these royals are left by the side that is behind (value under 0), in every
  period. When the royal is taken, the side that left it loses the episode in 30 % and wins
  16 %; when it is not, 19 % and 12 % (iterations 69 to 84).

### 26.5 The trial: its size, its limits and its readings, named before it is played

- **Positions:** from self-play of iterations 69 to 84, where the mover can take a royal and
  a full search decided the move (not by rule); the first such position of an episode in its
  class of the value; drawn at random (seed 20261224): 80 under 0, 160 from 0 to 0.5, 200 in
  each of 0.5 to 0.9, 0.9 to 0.97, 0.97 to 0.99 and 0.99 or more. 1,040 positions.
- **Two episodes from each.** One begins after the capture (the one played, or the capture
  with the highest prior). The other begins after the best move that takes no royal: the
  move played where the capture was not taken, the most visited other move of the recorded
  search where it was. *This is my reading of "the capture forbidden at the first move":
  the other move comes from the record of the iteration's own search and not from a new
  search by the network of iteration 84. It needs no change of the program.*
- **Then** the search of self-play for both sides (the network of iteration 84 with its
  head, 64 and 8 simulations, a quarter full, noise 1/4, the bonus), the same seed in both
  episodes of a position, a horizon of 1,024 plies. `az/python/capture_trial.py`.
- **The measure:** the share of episodes the mover wins within the horizon, the capture less
  the other move, position by position, with its standard error. Next to it the same for
  the episodes lost, and the plies of the wins.
- **The readings**, for each of three groups (decided: 0.9 or more, 600 positions; 0.5 to
  0.9; 0 to 0.5): **the capture is the better move** if it wins more by over two standard
  errors and does not lose more by over two; **the worse move** if it wins less by over two;
  otherwise **not told apart**. The class under 0 is reported and not judged. With 600
  positions the standard error should be near 2.5 points, so a difference of the 7 to 10
  points of the records would show.
- **The cost:** 2,080 episodes, about 0.9 million plies by my estimate: about 2.3 hours of
  the run, and about 4.5 hours by the clock beside it. Under the three hours you named, so
  I start it. If it is not done after 8 hours by the clock I stop it and report what is there.

### 26.6 The trial's result: the capture is not the better move

Played from 19:31 to 22:46 on 24 December, all of it beside iteration 89: 2,080 episodes,
711,417 plies, 3.2 hours by the clock (I had said 0.9 million plies and 4.5 hours). It cost
the run about two hours: iteration 89 takes about 290 minutes where 170 are usual.

| Value of the position | Positions | The capture: the mover wins | loses | no winner | The other move: wins | loses | no winner | Won, capture less other | Lost, capture less other | Plies of the wins: capture | other |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| under 0 | 80 | 8.8 % | 72.5 % | 18.8 % | 10.0 % | 73.8 % | 16.2 % | -1.2 ± 4.5 | -1.2 ± 6.0 | 155 (43 to 285) | 197 (132 to 534) |
| 0 to 0.5 | 160 | 41.2 % | 24.4 % | 34.4 % | 45.6 % | 23.8 % | 30.6 % | -4.4 ± 5.0 | +0.6 ± 4.4 | 220 (128 to 498) | 365 (181 to 495) |
| 0.5 to 0.9 | 200 | 73.5 % | 6.0 % | 20.5 % | 72.0 % | 7.5 % | 20.5 % | +1.5 ± 4.0 | -1.5 ± 2.5 | 267 (146 to 468) | 330 (142 to 535) |
| 0.9 to 0.97 | 200 | 90.0 % | 1.5 % | 8.5 % | 93.0 % | 0.0 % | 7.0 % | -3.0 ± 2.4 | +1.5 ± 0.9 | 167 (62 to 348) | 171 (60 to 376) |
| 0.97 to 0.99 | 200 | 95.0 % | 1.5 % | 3.5 % | 95.0 % | 1.0 % | 4.0 % | +0.0 ± 2.1 | +0.5 ± 1.1 | 120 (40 to 272) | 131 (45 to 262) |
| 0.99 or more | 200 | 99.5 % | 0.0 % | 0.5 % | 100.0 % | 0.0 % | 0.0 % | -0.5 ± 0.5 | +0.0 ± 0.0 | 57 (18 to 121) | 79 (32 to 152) |
| **decided (0.9 or more)** | 600 | 94.8 % | 1.0 % | 4.2 % | 96.0 % | 0.3 % | 3.7 % | **-1.2 ± 1.1** | +0.7 ± 0.5 | 101 (37 to 243) | 116 (43 to 254) |

**By the readings named before: not told apart, in all three groups** (decided −1.2 ± 1.1;
0.5 to 0.9 +1.5 ± 4.0; 0 to 0.5 −4.4 ± 5.0). The 7 to 10 points of the records are not
there when both moves are played from the same positions; in decided positions a difference
of that size is excluded by more than seven standard errors.

**What the records showed was the search's own choice.** Apart by what the recorded search
had played:

| Group | The search had taken the royal: won, capture less other | It had not: won, capture less other | lost, capture less other |
| --- | --- | --- | --- |
| decided (0.9 or more) | +2.3 ± 1.2 (304) | **−4.7 ± 1.8** (296) | +2.0 ± 0.8 |
| 0.5 to 0.9 | +10.8 ± 5.9 (65) | −3.0 ± 5.3 (135) | +0.7 ± 3.4 |
| 0 to 0.5 | +7.5 ± 9.7 (40) | −8.3 ± 5.9 (120) | +2.5 ± 5.4 |

- Where the search took the royal, taking it is as good or better; where it did not, the
  capture forced on it does worse (in decided positions by 2.6 standard errors, and it loses
  more). **The search tells the two kinds of position apart, and rightly in the main.** The
  better results after a capture in the records came from that, not from the capture.
- **So the value has nothing to learn here that it has missed**, and your question of why
  it does not learn it from 69,000 positions falls away: the lower value of the capture in
  26.3 is, on the whole, true.
- **The wins come a little sooner after the capture:** where both episodes are won, by 6
  plies in the median in decided positions (quartiles −80 to +53), by 14 and 30 below.
- **What stays open:** the falling prior (26.3) and the royals left to be taken (26.4) are
  facts of the records and this trial does not judge them. It says only that in the
  positions where today's search declines a royal, declining is not a mistake. Whether
  royals are left too freely because the opponent's capture is seldom looked at is the
  other side of it and was not tried.
- **A limit of the trial:** the other move is that of the recorded search (my reading in
  26.5), and the play after it has the noise and the fast searches of self-play.

### 26.7 The root test: no untested move while a tested move holds (ordered on 24 December)

**Decided by you:** no repair of the capture, the falling share stays in the page as a number;
the hole of 26.1 and 26.2 in the root test is closed.

- **The change** (`az/src/search.cpp`, `sampleRoot`): the test still looks at 2 m moves at
  most (32 in a full search, 8 in a fast one). When that budget is used up, no further move
  is sampled if at least one tested move holds; the search then runs with fewer than m
  moves. Where every tested move loses, untested moves enter as before, since one has to
  be played. Of your two ways this is the simpler and the cheaper: it tests nothing more.
  It is one rule of the search, so it holds in full and in fast searches, in self-play and
  in matches.
- **Its cost: none.** It removes work. In 120 episodes played by the old and the new
  program with the same seed (the stand-in network, no GPU), all games are move for move
  the same; in 14 of them the new program evaluates a few positions fewer.
- **Tested:** the test of the root test now also checks, in every search, that the moves
  sampled and not removed are exactly the tested moves that hold whenever there is one
  (`az/tests/test_search.cpp`; the budget is used up in one of its 154 searches). All three
  test programs pass.
- **From when:** the program was built apart from the run's and put in its place at 23:50
  on 24 December, while self-play of iteration 90 was running with the old one. **It acts
  from iteration 91**, and in the matches and finishing runs of the checkpoint after
  iteration 100 on both sides. The old program is kept as `az/build/tk-az.before_roottest`.
- **What it does not close:** a loss deeper than three plies (the two games of 24.2 were
  lost five deep), and the case of game 0, where all 32 tested moves lose.

## 27. Checkpoints 100, 116 and 132: the run stopped by guard L; the repetitions; the mix

**State on 31 December.** The run stopped itself on 30 December at 15:10, after the
checkpoint after iteration 132: guard L (20.3) counted 2 of 58 first leads lost in the
checkpoint's match, 3.4 % against a limit of 3 %. It stays stopped on your word. Nothing was
changed. Everything below is read from the records, without the GPU. On 25 December a power
outage cut iteration 96 in its self-play; the run was started again and lost about 80 minutes.

### 27.1 The three checkpoints

The pages are `checkpoints/iter2_0100.md`, `iter2_0116.md`, `iter2_0132.md`.

| Checkpoint | Score against the checkpoint before | At the move limit | By repetition | Without a winner | Plies from the lead to the win | Fixed set within 1,024, without the bonus | with it | L: first leads lost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 84 | 86.0 % ± 3.2 | 6 | 2 | 8 | 597 | 85.0 % | 98.0 % | 0 of 73 |
| 100 | 78.5 % ± 3.8 | 8 | 3 | 11 | 311 | 89.2 % | 98.5 % | 1 of 69 |
| 116 | 84.5 % ± 3.3 | 6 | 3 | 9 | 320 | 89.5 % | 99.5 % | 0 of 69 |
| 132 | 68.5 % ± 4.0 | 7 | 16 | 23 | 296 | 91.5 % | 99.5 % | 2 of 58 |

The network still gains (4.7 standard errors above an even score, 50 of 50 against the
baseline) and finishing still improves. No tripwire of self-play fired (T9 at most 1.71 %
in one iteration since iteration 85). What changed at 132 is the 16 games by repetition.

### 27.2 The two lost leads

Both are the checkpoint's own network (iteration 132), and in both it held the lead for a
long time without ending the game.

- **Game 42** (9,836 plies). One royal each from ply 690, 197 pieces against 48. From ply
  980 to ply 7,595 **no piece is taken by either side**, and the value stands at 0.85 to
  0.89 for the network of 132: under the 0.9 from which the bonus acts. The lead by the
  guard's measure begins at ply 7,548. At ply 9,831 the other side plays a move its prior
  has at 0.67; at ply 9,832 the root test fires on 32 of 32 tested moves and the game is
  lost by a win in three. It is the case of 26.1 again (lost five deep, one move before the
  test sees it). The game was 164 plies from the move limit.
- **Game 45** (2,701 plies). One royal against two, but 145 pieces against 85 and four
  times the material. Both networks value it at about 0.9 for the network of 132 from ply
  900 to ply 2,226. Then, with no capture, the value falls from +0.88 to -0.34 within two
  plies: the search finds it, the network alone still says +0.85 one ply before. After that
  the other side takes 60 pieces in 300 plies. The value of both networks was wrong for
  1,300 plies, or right until one move; the record cannot say which.

**What I take from them.** Neither is a move the bonus chose against a better one, as far
as the records show. Both are leads that were not finished. The count itself is small: over
the five checkpoints before, 5 of 369 first leads were lost (1.4 %); at that rate 2 or more
in 58 comes about one time in five. The guard fired because there were fewer leads (58,
before 69 to 83), and there were fewer because 16 games ended by repetition.

### 27.3 The sixteen games by repetition

| | |
| --- | --- |
| No royal has fallen | 13 of 16 |
| Ended within 310 plies | 7; within 1,700: 14; the other two at plies 5,092 and 5,620 |
| The move that completes the fourth occurrence is valued a draw by its search (q = 0.00) | 16 of 16 |
| The side that completes it values itself at 0 or less | 16 of 16 (median -0.23; from -0.00 to -0.95) |
| Completed by the network of 132; of 116 | 11; 5 |
| The other side valued itself above +0.1 at its last search | 11 of 16 (up to +0.77) |
| A lead that holds, given away | 1 (game 44: the network of 116 led from ply 504) |

So these are not blind shuffles. The search knows the fourth occurrence is a draw
(`search.cpp`, by the rule), and **the side that is behind, or level, takes the draw**. The
side ahead lets it: it moves a piece to and fro and comes back to a position for the third
time; the reply that completes the repetition has a prior near zero, so its 15 simulations
on the move do not look at it.

**The to and fro has grown, in both networks.** The share of moves that undo the mover's
own last move, in the first 300 plies of the checkpoint's match:

| Checkpoint | 52 | 68 | 84 | 100 | 116 | 132 |
| --- | --- | --- | --- | --- | --- | --- |
| the checkpoint's network | 4.1 % | 2.2 % | 2.9 % | 3.5 % | 5.2 % | 9.7 % |
| the one before | 2.2 % | 3.1 % | 1.8 % | 3.0 % | 5.8 % | 9.1 % |

(The network of 116 undoes 5.2 % against 100 and 9.1 % against 132: it is the pair, not one
network.) A match has no noise at the root, which the design names as what keeps self-play
out of repetition (design v0.3, 5.3). **It no longer keeps self-play out of it:**

| Iterations | O episodes by repetition | M | E | Full games | Moves that undo the last, episodes from the opening position, first 300 plies (single iterations: 36 to 84; 92, 100; 108, 116; 124; 132) |
| --- | --- | --- | --- | --- | --- |
| 37 to 84 | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.3 % to 1.6 % |
| 85 to 100 | 0.7 % | 0.2 % | 0.2 % | 0.5 % | 2.3 % to 2.8 % |
| 101 to 116 | 12.9 % | 3.1 % | 0.6 % | 11.8 % | 3.3 % to 4.7 % |
| 117 to 124 | 10.6 % | 6.1 % | 0.7 % | 10.8 % | 5.4 % |
| 125 to 132 | 15.6 % | 7.2 % | 0.9 % | 16.4 % | 4.6 % |

It begins near iteration 100, is at 9 % of the O episodes in iteration 104, and swings
widely after that (45 % in iteration 111, 3 % in 121, 33 % in 126). In self-play it is the
same thing as in the match: of 1,036 such episodes of iterations 100 to 132 whose last
search is recorded, the completing move is valued a draw in all, and the side that
completes it values itself under 0 in 80 % to 92 %. The episodes are short (median 72 to
145 plies) and end with the board full.

**What it does to the training.** An episode that ends by repetition has a real result, a
draw. So about one opening episode in seven now teaches that the position, the board still
full, is worth 0, and the share of O episodes "with a real result" (27.4) counts them. I
have not measured what this does to the value; the mean absolute value in the first 300
plies of O and full episodes went from 0.48 (iteration 100) to 0.41 (132).

**What I do not know.** Why the side ahead began to move to and fro near iteration 100.
Three things changed shortly before: the mix went from B1 back to B1.5 (iteration 90), the
root test was closed for untested moves (91), and the episodes had become short and decided
(27.4). I have no evidence for any of them and name none as the cause.

### 27.4 The numbers for the mix (owed since 24 December)

**Episodes with a real result, and by repetition among them** (means of the iterations):

| Iterations | Mix | O: real | of it repetition | plies | M: real | repetition | plies | E: real | plies | Full: real | plies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 37 to 52 | B1.5 | 1 % | 0.0 | 510 | 6 % | 0.0 | 501 | 65 % | 545 | 90 % | 2,621 |
| 53 to 68 | B1, B1.5 | 3 % | 0.0 | 508 | 8 % | 0.0 | 498 | 68 % | 530 | 91 % | 2,407 |
| 69 to 84 | B1.5 | 33 % | 0.0 | 469 | 21 % | 0.0 | 474 | 75 % | 461 | 98 % | 1,050 |
| 85 to 89 | B1 | 55 % | 0.2 | 443 | 42 % | 0.0 | 432 | 83 % | 355 | 97 % | 736 |
| 90 to 100 | B1.5 | 60 % | 0.9 | 427 | 55 % | 0.3 | 393 | 85 % | 314 | 97 % | 694 |
| 101 to 116 | B1.5 | 73 % | 12.9 | 377 | 69 % | 3.1 | 347 | 86 % | 288 | 96 % | 656 |
| 117 to 132 | B1.5 | 73 % | 13.1 | 375 | 77 % | 6.7 | 312 | 84 % | 281 | 97 % | 597 |

Less the repetitions, 60 % of the O episodes and 70 % of the M episodes of iterations 117
to 132 end with a winner inside their horizon of 512 plies; in iterations 37 to 52 it was
1 % and 6 %.

**Full games of self-play, before and after the first royal falls** (median, quartiles):

| Iterations | Games | A royal falls | Ply of the first fall | Pieces on the board then | Plies from it to the end | Plies of the game | With a winner | By repetition |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 25 to 36 | 352 | 97 % | 1,419 (542 to 2,558) | 270 | 1,208 (376 to 2,222) | 3,005 | 80 % | 0 |
| 37 to 52 | 608 | 98 % | 1,041 (418 to 2,015) | 330 | 674 (137 to 1,731) | 2,236 | 90 % | 0 |
| 53 to 68 | 659 | 98 % | 850 (363 to 1,786) | 337 | 634 (136 to 1,640) | 1,983 | 91 % | 0 |
| 69 to 84 | 1,602 | 100 % | 358 (202 to 559) | 226 | 167 (47 to 473) | 624 | 98 % | 0 |
| 85 to 100 | 2,276 | 99 % | 308 (190 to 427) | 196 | 127 (41 to 299) | 464 | 97 % | 12 |
| 101 to 116 | 2,494 | 89 % | 290 (156 to 383) | 200 | 122 (39 to 300) | 405 | 84 % | 313 |
| 117 to 132 | 2,790 | 87 % | 311 (209 to 402) | 161 | 103 (33 to 222) | 408 | 84 % | 383 |

A full game of self-play is now 400 plies and no longer 3,000: the first royal falls near
ply 300 and the game ends some 100 plies later. About half of a full game's plies lie
before the first fall, as before.

**My proposal for the mix.** The reason that held the mix at B1.5 is gone: episodes from
the opening and the middle game used to be cut without a result (1 % and 6 % real), and now
most of them end. The game is decided in its first 300 to 400 plies, and that is where B2
(O 20, M 40, E 30, full 10) puts the weight. So I propose B2. **But not before the
repetitions are dealt with:** they sit in the O, the full and the M episodes, and B2 would
double the O episodes. Until then B1.5.

### 27.5 What I recommend, for your decision

1. **Guard L.** I would not read its firing as a fault of the bonus (27.2). The limit of
   3 % fires at 2 lost leads whenever fewer than 67 games have a lead. Whether to keep it
   as it is, or to count it over two checkpoints together, is yours to say; I do not move it.
2. **The repetitions are the thing to deal with before the run goes on**, in my view. The
   remedy I would test first is in the search alone and leaves the rule of the game as it
   is: inside the tree, a position that has already occurred in the game counts as a draw
   at its next occurrence, not only at the fourth. The side ahead then sees that going back
   is worth 0 and not its +0.3, and stops going back. It costs no GPU time in play. I have
   not built it. Before it acts I would name a test with its limits, as before: a match of
   the network of 132 with the change against itself without, and the count of repetitions
   and of moves that undo the last in both.
3. **The mix:** B2 after that, B1.5 until then (27.4).
4. **Not proposed:** a change to the bonus threshold for games like game 42 (a lead that
   stands at 0.86 to 0.89 for 6,600 plies). It is one game; the games at the move limit are
   7 of 100 and not rising.

The scripts of this section are scratch files and not in the repository; the numbers of
27.4's first table are those of the iterations' `report.json`.

## 28. Repetition in the tree: the two arms, their test and its limits

**Decided by you on 31 December** (your answer to section 27): guard L is counted over the
last two checkpoints together, with at least 100 first leads, limit 3 % (by that count 2 of
127, not fired); a change in the search is built and tested in two arms before the run goes
on, the rule of the game untouched; the mix stays B1.5 and becomes B2 from the first
iteration after four iterations in a row with fewer than 3 % of the O episodes ended by
repetition; two looks from the records come with this report (28.6, 28.7); the threshold of
the bonus stays. The run stays stopped until the test is played and then goes on by itself
by the rule of 28.3.

### 28.1 What was built

`SearchParams::repetition` (`az/src/search.h`), off by default; `tk-az play --repetition K`,
and `--b-repetition K` for agent b alone. A game record says in its flags that an agent
searched with it (32: arm A, 64: arm B).

- **Arm A (1), exact.** When a node below the root is made and is not decided, the search
  looks whether its mover has a move that completes a fourth occurrence, and keeps the best
  result the rule gives the mover for one (a draw; a win if the other side gave check
  throughout; its own loss is no claim). Every result that is carried up through the node
  then counts at least that for the node's mover, and so does the node's own value. Only
  moves that neither capture nor promote are looked at, and only where the positions that
  can still occur again are enough for a fourth occurrence (five before the node).
- **Arm B (2), a convention, on top of arm A.** A position below the root that has
  occurred before (in the game since the last capture or promotion, or on the path) is not
  searched: it counts as what the rule would give if it were the fourth occurrence. A
  mover who can take all royals there still wins first.
- **Not touched:** the root's own value and what is recorded of it; the rule of the game;
  the root test; the inputs of the network. With the option off the program plays as
  before: 40 games of self-play settings on the stand-in network are byte for byte those of
  the run's program.
- **Tests** (`az/tests/test_search.cpp`, `testRepetitionInTree`): a plain repetition (the
  move back is worth exactly the draw to the side ahead and is not played; with the option
  off the stand-in's win stands); a repetition by checks (the checking side's move back is
  exactly a loss); arm B (a position seen once counts as a draw and is not searched, arm A
  changes nothing there). All three test programs pass.
- **Cost:** on the stand-in network 40 games take the same time with either arm (the two
  runs side by side 4 min 38 and 4 min 45, alone without the option 4 min 4 and 4 min 9).
- **Found on the way, not changed:** in the royal-safety pass of a node below the root,
  the look whether an unsafe move ends the game by repetition counts the node's own
  position once too often (it compares the position after the move with the node's, which
  at that moment is the same object). The effect is that such a move keeps its prior where
  the position has occurred twice, not three times; when it is visited it is judged
  rightly, as a loss. The root is not affected. I left it as it is, so that the option off
  is the program of the run; say if you want it corrected.

### 28.2 The test

The network of iteration 132 with its head, the search of a match of the series (64
simulations, no noise, the bonus on both sides), played with `az/python/repetition_test.py`
into `RUN/probe/repetition/0132`:

| Set | Agent a | Agent b | Games |
| --- | --- | --- | --- |
| a | arm A | without | 100: the first 50 openings, both colours |
| b | arm B | without | 100: the same |
| none | without | without | 50: the same openings once (with one network and no noise the other colour is the same game) |

The set `none` is mine, not ordered: without it the games by repetition and at the move
limit of a match of this network against itself have nothing to be compared with. The
three sets together take five to six hours of the GPU, by the checkpoint's match.

### 28.3 The limits, named before it is played

In a set, a game by repetition is completed by the side that is behind (27.3). If the
changed side completes it, the unchanged side let it happen, and the change could not have
prevented it. So what an arm is held to is the games **the unchanged side completes**.

- **P1, the repetitions.** At most 3 of the 100 games end by a repetition that the
  unchanged side completes. (Those the changed side completes are counted and listed.)
- **P2, the score.** The changed side's score is not more than two standard errors under
  50 %. (A change worth nothing scores under 50 % half of the time; I cannot hold it to
  "not below" and learn anything.)
- **P3, the leads lost.** The changed side loses at most two more of its first leads than
  the unchanged side loses of its own.
- **P4, the plies.** The share of games at the move limit is not above that of the set
  `none` by more than two standard errors of the difference.
- **Reported, no limit:** the moves that undo the mover's own last move (the whole game and
  the first 300 plies; a move that stays on its square is not one), by side and game by
  game; the plies of the games; the games without a winner and how many are led at the end.

**An arm passes** if P1 to P4 hold. **What follows**, as you ordered: if arm A passes, arm
A goes into self-play and the matches and the run goes on from iteration 133. If arm A
does not and arm B does, arm B goes in. If both pass, **B is taken only if it clearly
wastes fewer plies**, which I name as: the changed side's share of moves that undo its
last, over the whole game, is lower in set b than in set a by more than two standard
errors of the difference. If neither passes, the run goes on as it was.

**In the run:** the schedule gets `"repetition": {"133": K}`; self-play and both sides of
the checkpoint's matches play with it. The finishing runs on the fixed set stay as they
are, so that condition (2′) means what it meant.

### 28.4 The result

Played 31 December, 00:53 to 05:12, network 132 against itself, the bonus on both sides.
"Changed" is the side with the arm.

| | Set a (arm A v none) | Set b (arm B v none) | Set none |
| --- | --- | --- | --- |
| Games | 100 | 100 | 50 |
| Score of the changed side | 52.5 % ± 4.1 | 48.0 % ± 4.3 | 51.0 % ± 6.1 |
| Games by repetition | 16 | 16 (and 1 by checks) | 7 (14 %) |
| completed by the changed side, by the other | 13, 3 | 13, 3 | 3, 4 |
| Undoing moves, whole game: changed, unchanged | 12.7 %, 10.5 % | 10.9 %, 12.6 % | 6.9 %, 13.7 % |
| the first 300 plies | 8.2 %, 8.4 % | 7.9 %, 7.7 % | 9.2 %, 6.9 % |
| First leads lost: changed, unchanged | 0 of 23, 0 of 25 | 0 of 22, 0 of 21 | 0 of 17, 0 of 10 |
| At the move limit | 17 | 10 | 6 (12 %) |
| Without a winner | 33 | 26 | 13 |
| Plies, median (with a winner) | 519 (514) | 548 (529) | 503 (499) |

By the limits of 28.3: **arm A passes** (P1: 3, at most 3; P2: 52.5 %; P3: 0 and 0; P4:
17 of 100 against 6 of 50, +5.0 points within 11.9). **Arm B passes** likewise (3; 48.0 %;
0 and 0; 10 of 100). B does not clearly waste fewer plies (10.9 % against 12.7 %, the
difference 1.8 points within 9.0). So by the rule **arm A went in**.

**What the limits did not ask, and what I must say: the test does not show that either
arm helps.**

- The games by repetition are as many as without the change (16 % and 16 % against 14 %).
  What changed is who completes them: the changed side 13 of 16. It now sees the draw in
  the tree, and where it values itself a little under zero it takes it: seven of the
  thirteen in set a are completed at -0.04 to -0.13, the earliest at ply 42. My P1 held
  the arm only to the games the other side completes, and so let this through; it was the
  wrong limit for your question.
- The to and fro is not less (8.2 % against 8.4 % in the first 300 plies; arm B 7.9 %
  against 7.7 %). To your question whether arm A is enough against it: no.
- No lead was lost in 250 games, by either side; the two of checkpoint 132 were not seen
  again. The score is even.

So the repetition is not a blindness of the search that seeing cures. The network values
the side a little behind under zero, a draw is zero, and the search, shown the draw,
prefers it. That is correct play by its own values. In self-play, where both sides now
see it, I expect the share of episodes by repetition not to fall and perhaps to rise, and
then the rule for B2 (four iterations under 3 %) does not come.

### 28.5 In the run

The follow-up did what was ordered, by itself: the run's program was replaced at 05:13
(the old one kept as `az/build/tk-az.before_repetition`), the schedule has
`"repetition": {"133": 1}`, and the run went on at 05:13 with iteration 133; its self-play
plays with `--repetition 1` on GPU 0. **Arm A and the correction of the royal-safety pass
(29.1) both act from iteration 133.** The program put in is the tested one with that
correction; the two play the same 40 stand-in games byte for byte with each option.

**What I would watch and propose** (nothing of it done): the share of O and M episodes by
repetition in iterations 133 to 136, reported as they come. If it is not under that of
125 to 132 (O 15.6 %), the remedy is in the value of the draw and not in seeing it: in
self-play only, a repetition without checks valued a little under zero for the side that
completes it (say -0.1 in the search; the recorded result stays a draw), so that a side
at -0.05 plays on. That touches what a draw is worth in training and is yours to decide;
it would need its own test with limits on the games by repetition as a whole.

### 28.6 Look one: why the side ahead goes to and fro

From the records of self-play, iterations 125 to 132 (and 69 to 76 for comparison): the
fully searched plies in which the search chose among two or more visited moves and the
move played takes nothing. A move **undoes** if it takes the piece back to the square it
came from with the mover's last move. First 300 plies of the game, by the search's value
for the mover:

| Value for the mover | Undoing moves, share of the quiet moves (69 to 76) | Where it undoes: the played move has the highest value of those visited | elsewhere | Played less the best other visited move, median: where it undoes | elsewhere | The played move is the prior's first: where it undoes | elsewhere |
| --- | --- | --- | --- | --- | --- | --- | --- |
| under -0.1 | 8.0 % (0.8 %) | 27 % | 34 % | -0.016 | -0.007 | 64 % | 38 % |
| -0.1 to +0.1 | 11.1 % (0.8 %) | 18 % | 32 % | -0.024 | -0.016 | 64 % | 47 % |
| +0.1 to +0.5 | 6.3 % (1.0 %) | 25 % | 42 % | -0.030 | -0.010 | 53 % | 31 % |
| +0.5 to +0.9 | 5.0 % (1.2 %) | 20 % | 33 % | -0.024 | -0.013 | 66 % | 41 % |
| +0.9 or more | 2.6 % (1.9 %) | 17 % | 20 % | -0.006 | -0.002 | 74 % | 46 % |

**The answer to your question is no.** Where the mover goes back, its other sampled moves
are not all lower: a visited move with a higher value is there more often than elsewhere,
and the move back is worth 0.02 to 0.03 less than the best of them at the median. What
carries the move back is the prior: it is the prior's first move in 53 % to 74 % of these
positions (31 % to 47 % elsewhere), with a prior of 0.20 to 0.24. The values of the
visited moves lie close together (the others are lower by 0.02 or more in about 60 %, as
elsewhere), and among moves that close the prior decides. So it is not waiting because
every move that commits looks worse. It is a habit of the policy that the search does not
contradict, and the policy target then confirms it. It is also not a matter of the side
ahead alone: the share is highest in level positions and for the side behind.

A limit of this look: only fully searched plies have their moves recorded (a quarter of
them), and I cannot tell from the record which of the other moves "commit".

### 28.7 Look two: does self-play still explore the opening

Episodes from the opening position (O and full), the noise at the root 0.25 throughout:

| Iteration | Episodes | Different positions at ply 20 (the most frequent) | at ply 50 | at ply 100 | Plies 0 to 19: the move played is the prior's first | in its first three | The first's prior | Plies 20 to 49: first | first three | Plies 50 to 99: first | first three |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 36 | 226 | 226 (1) | 226 | 226 | 13 % | 19 % | 0.09 | 29 % | 37 % | 26 % | 35 % |
| 52 | 238 | 238 (1) | 238 | 238 | 21 % | 38 % | 0.13 | 26 % | 36 % | 28 % | 37 % |
| 84 | 367 | 286 (9) | 367 | 367 | 68 % | 87 % | 0.40 | 55 % | 81 % | 51 % | 75 % |
| 100 | 399 | 276 (15) | 398 of 398 | 395 of 395 | 66 % | 94 % | 0.41 | 53 % | 79 % | 52 % | 77 % |
| 116 | 411 | 229 (15) | 410 of 411 | 399 of 399 | 74 % | 91 % | 0.43 | 55 % | 77 % | 50 % | 74 % |
| 132 | 410 | **75 (70)** | 387 of 401 | 390 of 390 | 80 % | 99 % | 0.54 | 63 % | 86 % | 45 % | 72 % |

(The played move's rank is of fully searched plies only.)

**It explores the first twenty plies hardly any more.** At iteration 132 the 410 episodes
are in 75 different positions at ply 20, and 70 of them in one; in the first twenty plies
the move played is among the prior's first three in 99 % of the searches. By ply 50 the
episodes have come apart again (387 different positions of 401), and by ply 100 all are
different. The narrowing begins between iterations 52 and 84, with the sharper policy
(the first move's prior 0.13, then 0.40, now 0.54), and it has fallen steeply between 116
and 132. Nothing is proposed here; the noise is yours to change. What I would watch is
the first number, and whether the games by repetition follow it: an opening that is
always the same is one both sides know to be level.

## 29. The opening of self-play: a look, a remedy proposed and its test

**Decided by you on 31 December (second message):** the count of occurrences in the
royal-safety pass is corrected at the next change of the program (29.1); a remedy for the
opening and a small test are proposed with this report (29.3, 29.4), for the episodes from
the opening position only. Nothing of 29.3 and 29.4 is built or played.

### 29.1 The royal-safety pass counts exactly

Corrected in `az/src/search.cpp` (the move is made on a copy, so the node's own position
is no longer counted as an occurrence of the position after the move). A new test
(`testSafetyCountsExactly`) fails on the program as it was and passes now: an unsafe move
into a position that has occurred twice, at a node below the root, is no longer visited.
The same check as before: 40 games of self-play settings on the stand-in network are byte
for byte the same with the option off and with either arm (the case does not arise in
them). The corrected program is the one the follow-up of the test puts in place of the
run's if an arm goes in; 28.5 says from which iteration it acts. The test of 28.2 itself
was started before and plays to its end with the program as it was.

### 29.2 Are the games by repetition the ones in the common line? No.

Episodes from the opening position; a position at ply 20 is **common** if five or more
episodes of its iteration are in it.

| Iterations | Episodes in common positions | of them by repetition | In the other positions | of them by repetition |
| --- | --- | --- | --- | --- |
| 101 to 116 | 1,941 | 16.1 % | 4,837 | 11.9 % |
| 117 to 132 | 4,730 | 10.1 % | 2,365 | 19.9 % |

The repetitions are not the common line's: in the last sixteen iterations they are twice
as frequent off it. What they follow is the iteration, in and off the line alike
(iteration 111: 42 % and 44 %; 121: 1 % and 5 %; 126: 33 % and 35 %): it is the network of
the iteration that takes the draw or does not. No episode ends by repetition before ply
20. So the two findings stand side by side, and the remedy for one is not the remedy for
the other. At ply 20 the search values the positions as level in and off the line (mean
absolute value 0.03 to 0.07).

### 29.3 The remedy I propose

Of your three candidates:

- **The noise at its full scale in the first plies (my proposal).** The moves stay the
  search's own, every position still has a searched target, and nothing but the first
  plies of the episodes from the opening position changes. It needs one option in the
  program (the scale of the noise at the root up to a ply of the game).
- **The first plies drawn from the prior without a search.** The cheapest, and the most
  different positions for sure; but those plies give no targets, and a move the search
  would have refused is played with its prior's probability. I would test it next to the
  first and take it only if the first does not open the game enough.
- **Episodes from the openings of the matches: I advise against these hundred.** They are
  what the strength is measured on; a network trained from them is no longer measured on
  positions it has not seen. Other openings made the same way (the baseline's play, another
  seed) would do, but they are openings the network does not choose, and with the first
  candidate they are not needed. By the search's own value the present hundred are fair:
  mean absolute value 0.14 over the first searches, 7 of 50 above 0.3, none above 0.5.

### 29.4 The test I propose, with its limits

The network of iteration 132, the settings of self-play, 200 episodes from the opening
position in each arm, cut at ply 64. About 50,000 plies in all: ten minutes of the GPU
beside the run, or before an iteration.

| Arm | The first plies |
| --- | --- |
| now | noise 0.25 throughout |
| N20 | noise 1.0 up to ply 20, 0.25 after |
| N30 | noise 1.0 up to ply 30, 0.25 after |
| P8 | plies 0 to 7 drawn from the prior, then as now |

- **Q1, different positions.** At ply 20 at least 140 different positions of 200 (the 70 %
  of iterations 84 and 100; now 18 %), at ply 50 at least 190.
- **Q2, not bad ones.** The position where the special plies end, valued by the searches
  of the eight plies after it under the settings of now: the mean absolute value is at
  most 0.15 and at most 15 % of the episodes are beyond 0.3 (the match openings: 0.14 and
  14 %; the arm `now` is reported next to it).
- **Reported:** the share of moves in the special plies that are among the prior's first
  three; the moves that undo the mover's last.

An arm passes with Q1 and Q2. If N20 passes I would take N20; else N30; else P8. Whether
the arm that passes goes into the run at once or after a checkpoint is yours to say.

### 29.5 The test played: N20 passes and is in from iteration 136

Played 31 December, 11:16 to 11:32, beside the run on GPU 0 (`az/python/opening_test.py`,
`RUN/probe/opening/0132`): the network of iteration 132 with its head, the settings of
self-play of iteration 133, 200 episodes from the initial position in each arm, cut at ply
64, the same jobs and seed.

| | now | N20 | N30 | P8 |
| --- | --- | --- | --- | --- |
| Different positions at ply 20 (the most frequent) | 40 of 200 (31) | 200 (1) | 200 (1) | 200 (1) |
| at ply 50 | 197 (2) | 200 | 200 | 200 |
| The position where the special plies end, by the 8 searches after it: mean absolute value | | 0.140 | 0.195 | 0.052 |
| beyond 0.3 | | 9 % | 21 % | 1 % |
| The same at ply 8: mean, beyond 0.3 | 0.019, 0 % | 0.064, 0 % | 0.064, 0 % | 0.052, 1 % |
| at ply 20 | 0.097, 0 % | 0.140, 9 % | 0.140, 10 % | 0.105, 6 % |
| at ply 30 | 0.185, 23 % | 0.183, 20 % | 0.195, 21 % | 0.176, 18.5 % |
| The move played in the special plies: the prior's first, among its first three | 81 %, 99 % (plies 0 to 19) | 50 %, 70 % | 49 %, 70 % | 39 %, 51 % |
| Moves that undo the mover's last | 3.2 % | 2.3 % | 1.9 % | 2.0 % |

By the limits of 29.4: **N20 passes** (Q1: 200 and 200; Q2: 0.140, at most 0.15, and 9 %,
at most 15 %). **N30 does not** (Q2: 0.195 and 21 %). **P8 passes** (0.052 and 1 %). By the
order you gave, **N20 is taken**.

What the limits did not ask and I should say:

- N20 passes Q2 narrowly (0.140 against 0.15). The positions it reaches at ply 20 are
  valued further from level than those of the arm `now` (0.097), as one expects of moves
  the search would not have chosen; none is beyond 0.5.
- N30's failure says little about N30. At ply 30 every arm is at 0.18 to 0.19 with about
  20 % beyond 0.3, the arm `now` included: by then the search's values of this network have
  spread whatever the opening was. Q2 at ply 30 was a limit the present play does not meet
  either; I named it without having looked.
- P8 gives the same 200 different positions with positions nearer to level, and its eight
  plies give no policy targets. It was third in the order and was not needed.

**In the run.** The schedule of the series has `"opening": {"136": {"gumbel": 1.0,
"plies": 20}}`: **from iteration 136 on**, the episodes that start from the initial
position (O and full) are searched with the noise at its full scale before ply 20 of the
game, and as before after it. Iteration 135 was already playing (since 10:56) and is as
before. The run's program was replaced at 11:32 by the one of 30.1 (the old one kept as
`az/build/tk-az.before_opening`); with the options off it plays byte for byte as the old
one. Every iteration now reports "the opening": the episodes from the initial position,
their different positions at ply 20 and the most frequent, and how many of them ended by
repetition. For the last three iterations, from the records:

| Iteration | Episodes from the initial position | Different positions at ply 20 (the most frequent) | Ended by repetition |
| --- | --- | --- | --- |
| 132 | 410 | 75 (70) | 42 (10.2 %) |
| 133 (arm A in) | 382 | 54 (73) | 46 (12.0 %) |
| 134 | 412 | 77 (86) | 21 (5.1 %) |

By start: iteration 133 O 13.0 %, M 4.3 %, E 0.3 %, full 10.2 %; iteration 134 O 5.5 %,
M 5.9 %, E 0.7 %, full 4.5 % (125 to 132: O 8.5 % to 32.7 %). As you say, two iterations
tell nothing about arm A.

## 30. The value of a draw by repetition in self-play: the option, its test and its limits

**Decided by you on 31 December (third message):** arm A stays in. The opening test of 29.4
is played beside the run and the arm that passes goes in by itself (29.5). A cost of the
draw by repetition is built now and tested as self-play, not as a match; it does not go
into the run, you decide with the numbers. One look from the records comes with it (30.5).
The rule for B2 stays. The run itself was restarted after the reboot at 10:56 on 31
December with iteration 135; nothing was lost (it had stopped itself after iteration 134).

### 30.1 What was built

`SearchParams::repetitionCost` (`az/src/search.h`), `tk-az play --repetition-cost C`, off
by default. With C > 0, **in the search only**, a fourth occurrence without checks (a
plain draw by the rule) counts as a draw for the share 1 - C and as a loss for the share C
for the side whose move completes it, and as a win for that share for the other side: win
less loss is -C for the side that completes. It acts in two places:

- a move that completes the fourth occurrence, at the root or below it, is worth -C to its
  mover (not 0);
- the claim of arm A: a node whose mover can complete a fourth occurrence is worth at
  least -C to that mover (not at least 0).

**Not touched:** the rule of the game; the result of an episode that does end by
repetition (a draw, recorded as before); a repetition by checks (the rule's loss and win);
a draw when both sides gave check throughout; arm B's convention; the matches and every
test of strength (the option is never given to them, and agent b of `--b-match` has it
off). A record says in a new byte of flags that an agent searched with it.

**Your three questions.**

- **The stored search values hold the cost.** It is in the tree, not in the choice alone:
  where a completing move or a claim is reached by the visits of a root, the values that
  are backed up contain -C in place of 0, and so do the three values a ply records (the
  value of the move played, the root's mixed value) and the values of the moves the search
  looked at. The network's own value of the root is as before.
- **The policy target holds it too, and that is how the option is meant to act.** The
  target is built from the recorded priors and the recorded values of the visited moves,
  so a completing move, and a move that walks into a claim of the opponent's that the
  opponent would take, get less of it or more of it by C.
- **The value target is touched, a little, and not through the result.** An episode by
  repetition still ends in a draw. But the value target of a position is the lambda-return
  over the search's values of the plies after it (each ply 1/128 of what is left), and a
  cut episode ends in the mean of the search's values of its last 16 plies. Where those
  values hold the cost, the target does. The size at one ply is at most C times the share
  of the root's visits that end in a completion or a claim; it is there only at plies
  where a fourth occurrence is within the tree's reach. The test counts the plies at which
  the completing move was there at all (30.4). If you want the value target wholly
  untouched, the search has to carry two sums, one for the choice and one to record, as
  the bonus for the nearer win does at the root; that is not built.

**Tests** (`testRepetitionCost` in `az/tests/test_search.cpp`): the completing move at the
root is worth exactly -C with and without arm A, a side at a loss still plays it, a side
ahead of -C does not, and the game it ends is a draw by the rule; below the root the claim
is worth exactly -C to its mover; a repetition by checks keeps the rule's result. All
three test programs pass. **With every new option off the program plays as the run's:** 40
games of self-play settings on the stand-in network are byte for byte the same, game by
game, without and with arm A.

Built with it, off by default as well:

- the two options for the opening of 29.3 (`--open-gumbel X --open-gumbel-plies K`,
  `--open-prior-plies K`), for episodes that start from the initial position only; their
  plies are marked in the record;
- a measurement, `--mark-repetition`: the record marks every ply at which the mover had a
  legal move that completes a fourth occurrence. It changes nothing in play (the same 40
  games are the same byte for byte). The stand-in games have no such ply, so the mark is
  checked in the test itself: the last ply of every episode that ends by repetition must
  carry it, and 30.4 says how many do not.

### 30.2 The test

The network of iteration 132 with its head, the settings of self-play of iteration 133
(noise 0.25, arm A, the bonus), 400 episodes from the initial position in each arm, cut at
ply 512, the same jobs and the same seed in every arm, all opened as the arm of 29.5:

| Arm | The draw by repetition in the search |
| --- | --- |
| c0 | 0 (the run as it is) |
| c1 | -0.1 for the side that completes it |
| c2 | -0.2 |

400 and not fewer: network 132 played iteration 133, where 13 % of the O episodes ended by
repetition; with 400 episodes a halving is about three standard errors. It is about 160,000
plies an arm, the three arms side by side on GPU 0 beside the run
(`az/python/draw_test.py`, into `RUN/probe/draw/0132`).

### 30.3 The limits, named before it is played

An arm with a cost is held to all of these, each against arm c0. "Two standard errors" is
of the difference between the two arms, over the episodes.

- **(a) The repetitions, as a whole.** The share of episodes ended by repetition, whoever
  completes them, is at most half of c0's, and lower by more than two standard errors.
- **(b) The plies are not spent another way.**
  - b1: the share of plies whose move leads to a position the episode has already seen is
    not higher by more than two standard errors;
  - b2: the share of moves that undo the mover's last is not higher by more than two
    standard errors;
  - b3: the share of episodes with a royal captured before the cut, and the share with one
    captured by ply 256, are neither lower by more than two standard errors.
  The ply of the first royal captured is reported (quartiles) without a limit: the
  episodes that no longer end by repetition go on and capture late, so the arms' medians
  are not of the same episodes.
- **(c) Declining does not cost more than c.** Over the plies at which the completing move
  was there and was not played: the mover's search value 16 plies later less its value at
  that ply is, in the mean, not under -c. (After the end of the episode the result stands
  for the later value: a win 1, a loss -1, no winner 0; in an episode cut before, the
  mover's last search.) Reported next to it: the same by the value at the ply, for the
  first such ply of an episode alone, and for c0, where a side declines too when it is
  ahead.

**Reported for all arms, no limit:** the moves that undo the mover's last, divided into
those that lead back into a position the episode has seen (the only ones the option can
act on) and those that are one side's alone; the different positions at ply 20; how the
episodes end; the plies of the episodes by repetition.

**Nothing follows by itself.** The option does not go into the run; you decide.

### 30.4 The test played: neither cost passes; the opening had already taken most of the repetitions

Played 11:33 to 14:00 beside the run on GPU 0 (`RUN/probe/draw/0132`, exit 0), three arms
of 400 episodes from the initial position, the network of iteration 132, opening N20, cut
at 512, the same seeds. The check of the mark holds: in every episode ended by repetition
the last ply is marked as one at which the mover could complete (0 not marked in all arms).

| | c = 0 | c = 0.1 | c = 0.2 |
| --- | --- | --- | --- |
| ended by repetition | 16, 4.0 % ± 1.0 | 17, 4.2 % ± 1.0 | 10, 2.5 % ± 0.8 |
| their plies (quartiles) | 81, 107, 168 | 107, 188, 352 | 223, 267, 341 |
| ended by royals / cut at 512 | 214 / 170 | 210 / 173 | 230 / 160 |
| different positions at ply 20 | 400 | 400 | 400 |
| plies that return to a position seen | 1.12 % ± 0.10 | 1.58 % ± 0.2 | 1.61 % ± 0.2 |
| moves that undo the mover's last | 4.61 % ± 0.20 | 4.94 % ± 0.2 | 4.75 % ± 0.3 |
| of them back into a position seen | 1281 of 7849, 16 % | 1622 of 8465, 19 % | 1570 of 8167, 19 % |
| of them one side's alone | 6568, 84 % | 6843, 81 % | 6597, 81 % |
| a royal captured before the cut | 78.0 % ± 2.1 | 77.5 % ± 2.1 | 82.0 % ± 1.9 |
| a royal captured by ply 256 | 35.0 % ± 2.4 | 35.2 % ± 2.4 | 35.5 % ± 2.4 |
| ply of the first royal (quartiles) | 174, 283, 361 | 171, 275, 358 | 176, 286, 366 |
| plies at which the completing move was there | 213 | 868 | 1090 |
| of them not played (episodes) | 197 (50) | 850 (56) | 1075 (51) |
| mover's value there, 16 plies later | +0.083, +0.117 | -0.015, +0.009 | -0.050, -0.014 |
| change | +0.034 ± 0.012 | +0.024 ± 0.004 | +0.036 ± 0.003 |
| change, the first such ply of an episode | +0.050 ± 0.020 | +0.110 ± 0.021 | +0.086 ± 0.028 |

**The limits.**

| Limit | c = 0.1 | c = 0.2 |
| --- | --- | --- |
| (a) repetitions at most half, and lower by two standard errors | fails (4.2 % against 4.0 %) | fails (2.5 % against 4.0 %: 1.2 standard errors) |
| (b1) returning plies not higher by two standard errors | holds (+0.46 points, limit 0.48) | holds (+0.49 points, limit 0.51) |
| (b2) undoing moves not higher | holds | holds |
| (b3) royal captures not lower | holds | holds |
| (c) declining costs not more than c | holds (+0.024) | holds (+0.036) |

Neither arm passes. Nothing goes into the run.

**What the numbers say.**

- **The arm without a cost is at 4.0 % already.** Iteration 132 had 10.2 % of its episodes
  from the initial position ended by repetition, and the same network with the opening N20
  has 4.0 %. (Iteration 134, without N20, had 5.1 %, so not all of that is the opening.)
  From 4 % a halving cannot meet the second half of limit (a) with 400 episodes: 2.0 %
  against 4.0 % is 1.7 standard errors. I chose 400 for a base of 10 %; the limit was too
  hard for the base that came. A cost of 0.2 may lower the share (10 against 16 episodes);
  this test does not show it.
- **The cost does not keep the episodes away from the repetition, it keeps them at it.**
  The episodes that come to a ply at which the fourth occurrence can be completed are as
  many in every arm (50, 56, 51 of 400 with such a ply declined). Without a cost the move
  is declined at 4 plies of such an episode, with 0.1 at 15, with 0.2 at 21. The episodes
  that do end by repetition end later (median ply 107, 188, 267). At these plies the mover
  sees itself a little under zero (661 of the 850 at c = 0.1 between -0.1 and 0; at
  c = 0.2, 623 there and 242 between -0.2 and -0.1): above -c, so it declines, and the
  position stays what it was.
- **That shows in (b1), which holds only just.** The plies that return to a position seen
  rise from 1.1 % to 1.6 % in both arms, under the limit by 0.02 points. The undoing moves
  that lead back into a position seen rise from 1281 to about 1600; those that are one
  side's alone do not change (6568, 6843, 6597), and they are four fifths of all undoing
  moves. The option cannot act on them, as you said.
- **Royal captures are not later and not fewer** (35 % by ply 256 in every arm), and not
  earlier either. The plies saved from the draws are not spent on reaching an end sooner.
- **Declining is not paid for:** the mover's value rises after it in every arm, and
  without a cost as well (+0.034). So the value at the edge of a repetition is a little
  too low for the mover in general; that is not an effect of the cost.

**My reading.** The cost works as built (the completing move is declined four to five
times as often), but in self-play it buys a longer stay at the same position, not a
different game. I would leave it out, and watch what N20 does in the run from iteration
136: each iteration now reports its different positions at ply 20 next to its share by
repetition. If the share stays near 4 %, there is little left for a cost to remove. If
you want c = 0.2 settled, it needs about 1,500 episodes an arm (five hours beside the
run for two arms), and limit (a) set against the base of 4 %.

### 30.5 The look from the records: the zero point of the value does not move

`az/python/zero_point.py`, no GPU. For every iteration from 101 to 132 (133 and 134 are in
the file as well), over the episodes from the initial position (O and full, the episodes
of 29.2): the mean of the search's value for the mover (the root's mixed value, win less
loss) over the searched plies 20 to 99 at which its absolute value is under 0.2; about
19,000 such plies an iteration.

| Over iterations 101 to 132 | Mean | Lowest, highest iteration | Standard deviation over the iterations | Correlation with the share of episodes by repetition |
| --- | --- | --- | --- | --- |
| Both sides together | -0.005 | -0.009, +0.001 | 0.002 | -0.36 |
| Sente as mover | -0.004 | -0.022, +0.017 | 0.010 | -0.30 |
| Gote as mover | -0.006 | -0.026, +0.010 | 0.009 | +0.15 |
| Both sides, plies 100 to 299 | -0.001 | -0.004, +0.001 | 0.001 | -0.16 |
| Both sides, plies 20 to 99, all searched plies (not the level ones alone) | -0.018 | -0.022, -0.010 | 0.003 | -0.08 |

The six iterations with the most episodes by repetition and the six with the fewest:

| Iteration | By repetition | Mover, both sides (plies 20 to 99, level) | Sente | Gote | Both sides, plies 100 to 299 | Mean of the episodes that end by repetition | of the others |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 111 | 43.1 % | -0.009 | -0.022 | +0.004 | -0.002 | -0.010 | -0.006 |
| 126 | 33.7 % | -0.005 | -0.018 | +0.007 | +0.000 | -0.004 | -0.004 |
| 112 | 26.5 % | -0.005 | -0.003 | -0.008 | -0.001 | -0.004 | -0.003 |
| 129 | 22.5 % | -0.004 | -0.012 | +0.004 | -0.003 | -0.003 | -0.001 |
| 114 | 22.5 % | -0.008 | -0.006 | -0.011 | -0.004 | -0.012 | -0.003 |
| 123 | 21.2 % | -0.006 | +0.005 | -0.017 | -0.001 | -0.002 | -0.004 |
| 117 | 5.0 % | -0.003 | +0.015 | -0.022 | -0.001 | -0.002 | -0.001 |
| 116 | 4.6 % | -0.007 | -0.006 | -0.008 | -0.002 | -0.009 | -0.004 |
| 103 | 4.5 % | -0.006 | -0.005 | -0.007 | -0.002 | +0.004 | -0.005 |
| 102 | 2.5 % | -0.006 | -0.003 | -0.008 | -0.002 | +0.004 | -0.004 |
| 121 | 2.4 % | -0.004 | -0.003 | -0.005 | +0.001 | +0.001 | -0.003 |
| 101 | 1.3 % | -0.002 | -0.006 | +0.003 | -0.002 | +0.011 | +0.001 |

**The answer to your question is no, or so little that it does not matter for c.**

- The mover is under zero on average in level positions, in every iteration but one, but
  by 0.005: the zero point lies between -0.009 and +0.001 in all 32 iterations, and at
  plies 100 to 299 between -0.004 and +0.001. It does not drift.
- What moves with the iteration is which side the network prefers: Sente as mover between
  -0.022 and +0.017, Gote between -0.026 and +0.010, the one against the other
  (correlation -0.92). That is a lean to one side and not a zero point: both sides do
  not think themselves behind together.
- The share by repetition follows the zero point weakly, in the direction you supposed
  (correlation -0.36 over 32 iterations, about two standard errors; without iteration
  111, which has the lowest zero and the most repetitions, -0.22). The whole range of the
  zero point is 0.01. Iterations 116 (4.6 %) and 114 (22.5 %) have the same -0.007 and
  -0.008.
- Within an iteration, the episodes that end by repetition are not ones in which the
  mover was valued lower before (-0.002 in the mean against the others; the episodes
  differ among themselves by 0.015).

So a drift is not what c has to exceed: 0.1 is ten times the largest zero point seen. What
c has to exceed is what the side that completes thinks of its own position at that moment:
in the match test seven of thirteen completed at -0.04 to -0.13 (28.4), and the test of
30.4 gives it for self-play. I do not know what makes one iteration's network take the
draw six times as often as the next one's; this look only says it is not the level of the
value in the first hundred plies.

## 31. After the draw test: the opening in the run, the rule for B2 taken out, the undoing moves that are one side's alone

Your answer to 30.4: the cost of a draw stays out and c = 0.2 is not settled further; arm A
stays in. This section holds the three things you asked for. All of it is from the records
(`az/python/undo_look.py`, no GPU; files in `RUN/probe/undo`).

### 31.1 The opening acts in the run from iteration 136

- **The schedule is taken.** `selfplay.json` of iterations 136, 137 and 138 holds
  `"opening": {"gumbel": 1.0, "plies": 20}` (135: none), and the program of self-play runs
  with `--open-gumbel 1.0 --open-gumbel-plies 20` (read from the process of iteration 138).
- **The plies are marked.** In 136, 137 and 138 every episode from the initial position
  (418, 389, 371) has the header's mark and exactly 20 plies marked as opening plies; no
  episode from an M or E start has either (2623, 2673 and the rest of 138). In 135: none.

Each iteration, episodes from the initial position (O and full):

| Iteration | Different positions at ply 20 | By repetition, O | By repetition, full | Plies that undo | one side's alone | back into a position seen |
| --- | --- | --- | --- | --- | --- | --- |
| 132 | 75 of 410 | 25 of 263, 9.5 % | 17 of 147, 11.6 % | 3.79 % | 6957, 3.19 % | 1313, 0.60 % |
| 133 | 54 of 382 | 33 of 254, 13.0 % | 13 of 128, 10.2 % | 4.91 % | 7473, 4.13 % | 1397, 0.77 % |
| 134 | 77 of 412 | 14 of 255, 5.5 % | 7 of 157, 4.5 % | 5.24 % | 9183, 4.26 % | 2095, 0.97 % |
| 135 | 76 of 385 | 37 of 241, 15.4 % | 15 of 144, 10.4 % | 4.55 % | 7068, 3.77 % | 1454, 0.78 % |
| **136** | 418 of 418 | 12 of 273, 4.4 % | 11 of 145, 7.6 % | 4.54 % | 8120, 3.83 % | 1518, 0.72 % |
| **137** | 389 of 389 | 21 of 243, 8.6 % | 9 of 146, 6.2 % | 4.62 % | 8434, 3.88 % | 1602, 0.74 % |
| **138** | 371 of 371 | 17 of 250, 6.8 % | 8 of 121, 6.6 % | 5.29 % | 8734, 4.33 % | 1939, 0.96 % |

- **The opening does what it was built for:** no two episodes are in the same position at
  ply 20.
- **The repetitions are fewer, but not at the test's 4 %.** O and full together: 6.6 % in
  136 to 138 (78 of 1178), against 10.1 % in 133 to 135 (119 of 1179) and 13.0 % in 129 to
  132. The test of 30.4 had 4.0 % ± 1.0 with the network of 132; the run is above that,
  and single iterations move by several points (O: 4.4 %, 8.6 %, 6.8 %).
- **The undoing moves are not changed by the opening** (4.5 % to 5.3 % of the plies, as
  before), and the division is the same: about five in six are one side's alone.

The command for the following iterations:
`.venv/bin/python az/python/undo_look.py read --run az/data/run1 --iterations 139 ...`, then `show`.

### 31.2 The rule for B2 is out of the run

`to_b2` and its call are removed from `az/python/days.py` (commit 4137457). The run was
stopped after iteration 138 and started again without the rule at 23:41 with iteration 139
(a line in the run's log). The rule could not have fired before: the O share was 4.4 %,
8.6 % and 6.8 % in 136 to 138. The mix is B1.5 and stays so until the checkpoint after 148.

One thing to know: after that checkpoint the run goes on by itself into iteration 149 if
the match is at 45 % or more. My proposal for the mix will be with the checkpoint's report;
if you want the run to wait there for your decision, say so and I stop it after the
checkpoint.

### 31.3 The undoing moves that are one side's alone: are they paid for

**Their share from iteration 69.** All episodes of the iteration; share of the plies.

| Iteration | Plies that undo | one side's alone | back into a position seen |
| --- | --- | --- | --- |
| 69 | 0.53 % | 0.52 % | 0.01 % |
| 77 | 0.91 % | 0.86 % | 0.05 % |
| 85 | 1.36 % | 1.24 % | 0.12 % |
| 93 | 1.64 % | 1.54 % | 0.10 % |
| 101 | 2.18 % | 2.00 % | 0.18 % |
| 109 | 2.77 % | 2.39 % | 0.38 % |
| 117 | 3.20 % | 2.83 % | 0.37 % |
| 125 | 3.98 % | 3.54 % | 0.44 % |
| 133 | 4.39 % | 3.77 % | 0.62 % |
| 138 | 4.79 % | 4.07 % | 0.72 % |

It has risen in every step, ninefold in 69 iterations, and it has not stopped rising. Where
they are, iterations 129 to 135, among the quiet searched plies (no capture, no promotion):

- by the mover's value: 6.8 % to 7.9 % where the mover is under -0.1, 2.9 % to 4.0 % where
  it is above zero: the side behind undoes twice as often as the side ahead;
- by the ply of the game: 8.1 %, 8.9 %, 7.3 %, 6.5 % in the first four hundreds, 4.2 % after
  ply 400; in level positions from the initial position 9.4 % in plies 100 to 299;
- full searches 4.1 %, fast searches 4.4 %: it is not the small search that does it.

**Does the side that loses undo more?** Episodes with a winner, the plies before either
side's value first passes 0.3 (at least 20 such plies; median 41 to 56), undoing moves
that are one side's alone as a share of the side's plies:

| Iterations | Episodes | Loser | Winner | Loser less winner, by episode |
| --- | --- | --- | --- | --- |
| 69 to 101 (five) | 1310 | 1.51 % | 1.27 % | +0.23 ± 0.12 points |
| 109, 117, 125 | 1373 | 3.85 % | 3.33 % | +0.62 ± 0.18 |
| 129 to 135 | 3001 | 3.39 % | 3.50 % | -0.33 ± 0.13 |
| 136 to 138 | 1069 | 4.87 % | 4.26 % | +0.21 ± 0.24 |
| 129 to 135, from the initial position only | 1994 | 2.66 % | 2.94 % | -0.67 ± 0.12 |
| 136 to 138, from the initial position only | 685 | 3.54 % | 3.44 % | -0.26 ± 0.22 |

No. The sign changes from one group to the next, and in the largest group the winner
undoes more. While the game is level, undoing does not tell who will lose.

**The value 16 plies later.** The mover's value 16 plies after the move less its value
there (after the end the result, as in 30.3), for the undoing moves that are one side's
alone, less the same for the other quiet moves in the same cell. A cell is the value there
(ten bands), the hundred of the game's ply and the start of the episode (initial position,
M, E). Standard errors over the episodes.

| Iterations | Plies | Change after undoing | After other quiet moves, same cells | Less |
| --- | --- | --- | --- | --- |
| 69 to 101 (five) | 60,348 | -0.0048 | +0.0025 | -0.0072 ± 0.0006 |
| 109, 117, 125 | 85,452 | -0.0067 | +0.0034 | -0.0101 ± 0.0006 |
| 129 to 135 | 251,966 | -0.0063 | +0.0034 | -0.0097 ± 0.0003 |
| 136 to 138 | 119,671 | -0.0073 | +0.0031 | -0.0103 ± 0.0005 |

- It is negative in every band of the value (129 to 135: -0.006 under -0.5, -0.008 to
  -0.014 between -0.5 and +0.1, -0.020 to -0.022 between +0.1 and +0.5, -0.009 above), in
  every part of the game (-0.013 to -0.019 before ply 400, -0.007 after) and for every
  start (initial position -0.013, M -0.014, E -0.004).
- The undoing moves that lead back into a position seen are the same: -0.008 ± 0.0006 in
  129 to 135, -0.010 ± 0.0008 in 136 to 138.
- This is a comparison and not a test. An undoing move may mark a position in which the
  mover has nothing better (the piece is driven back), and then the hundredth is the
  position's and not the move's.

**So: they are paid for, with a hundredth of the value each, and no more than that shows.**
The price has been the same since iteration 69, when they were half a percent of the
plies; what has grown is their number, not their price. With one ply in 25 that is 0.0004
of value a ply, and it does not decide who wins while the game is level.

**My view on a remedy: none now.**

- A cost in the search is the tool at hand, and 30.4 shows what such a cost buys: it is
  obeyed, and the side stays where it is by another move. An undoing move that is one
  side's alone has many substitutes (move the piece on, move another and back), so I would
  expect the same here, more so.
- The moves are most frequent where the mover is behind and has no way forward. That is
  the same picture as the repetitions: the side behind waits. If there is a cause to act
  on, it is there (what the value and the policy learn of positions a little under zero),
  and not at the undoing move itself.
- What I would do is keep the number in view: the share has risen for 69 iterations
  without a pause. I will give it with each iteration's numbers (31.1) and at the
  checkpoint after 148. If it passes, say, one ply in ten, or the price per move grows,
  that would be the time to look again, and then first at what the side behind does with
  its other moves.

## 32. For the checkpoint after 148

Decided on 1 January: the run does not stop at the checkpoint; at 45 % or more it goes on
into 149 on B1.5, and my proposal for the mix comes with the checkpoint's report. No
remedy for the undoing moves; their share and price are given with each checkpoint (mark:
one ply in ten, or a price that grows).

The page of a checkpoint (`az/python/checkpoint.py`) now says, with the matches:

- **whether both sides search with repetition in the tree.** From the checkpoint after 148
  they do: arm A, on both sides of the match against the previous checkpoint's network,
  as in self-play since 133. The baseline does not search. The checkpoints up to 132 were
  played without it on either side.
- **the games by repetition**, one line each: the plies, who completed the fourth
  occurrence, its search value at that ply, the mean of its last 20 searches and of the
  other side's (the numbers of 28.4).

For the comparison, the same from the records of the checkpoint after 132 (iteration 132
against 116, no arm on either side): 16 of 100 games by repetition; the network of the
checkpoint completes 11, the other side 5; 15 of the 16 are completed at a value under
zero, 8 at -0.2 or lower, 7 between -0.11 and zero.

## 33. The checkpoint after 148, the numbers of 136 to 148 and my proposal for the mix

The checkpoint ran on 2 January, 03:39 to 08:32; its page is `az/checkpoints/iter2_0148.md`.
No guard fired, and the run went on into iteration 149 on B1.5 at 08:32, as decided.

### 33.1 The match

| | After 132 (against 116) | After 148 (against 132) |
| --- | --- | --- |
| Repetition in the tree | neither side | arm A on both sides |
| Score | – | **75.0 % ± 3.8** (66 won, 18 without a winner, 16 lost) |
| Games by repetition | 16 of 100 | **4 of 100** |
| completed by the checkpoint's network, by the other | 11, 5 | 3, 1 |
| completed at a value under zero; at -0.2 or lower | 15; 8 | 2; 0 |
| At the move limit | 7 | 14 |
| First leads: won, lost, no winner | 52, 2, 4 of 58 | 66, **0**, 8 of 74 |
| Against the baseline | – | 50 of 50 |

- The score is 6.6 standard errors above even: the period with its two changes (arm A at
  133, the opening at 136) did not cost strength.
- The four games by repetition are all completed within 0.02 of zero (-0.01, +0.00, -0.00,
  +0.02): none is a side behind taking the draw. In the match the match's openings are
  used, not N20.
- No lead was lost. Fourteen games are at the move limit, five of them led at 0.9 or more
  at the end.
- Finishing: condition (2') holds on both sets (+21.8 ± 2.1 and +14.0 ± 2.2 points against
  the baseline). The weight of the policy target stays 0.5.

### 33.2 Iterations 136 to 148: the opening, the repetitions, the undoing moves

Episodes from the initial position (O and full). All thirteen iterations have every
episode in a different position at ply 20 but one pair in 146 (365 of 366).

| Iteration | By repetition, O | By repetition, full | Together | Plies that undo | one side's alone | back into a position seen |
| --- | --- | --- | --- | --- | --- | --- |
| 136 | 4.4 % | 7.6 % | 5.5 % | 4.54 % | 8120, 3.83 % | 1518, 0.72 % |
| 137 | 8.6 % | 6.2 % | 7.7 % | 4.62 % | 8434, 3.88 % | 1602, 0.74 % |
| 138 | 6.8 % | 6.6 % | 6.7 % | 5.29 % | 8734, 4.33 % | 1939, 0.96 % |
| 139 | 4.3 % | 4.7 % | 4.4 % | 5.11 % | 7488, 4.05 % | 1970, 1.07 % |
| 140 | 7.2 % | 9.4 % | 8.1 % | 6.43 % | 9489, 5.01 % | 2676, 1.41 % |
| 141 | 10.7 % | 9.3 % | 10.1 % | 6.22 % | 9850, 4.84 % | 2802, 1.38 % |
| 142 | 8.1 % | 15.0 % | 10.8 % | 5.94 % | 10722, 4.59 % | 3146, 1.35 % |
| 143 | 5.0 % | 9.4 % | 6.5 % | 5.96 % | 8229, 4.75 % | 2086, 1.21 % |
| 144 | 7.8 % | 6.0 % | 7.0 % | 5.93 % | 10602, 4.67 % | 2860, 1.26 % |
| 145 | 6.8 % | 7.7 % | 7.1 % | 5.99 % | 9204, 4.65 % | 2658, 1.34 % |
| 146 | 7.5 % | 8.7 % | 7.9 % | 5.80 % | 9372, 4.61 % | 2419, 1.19 % |
| 147 | 10.2 % | 10.8 % | 10.4 % | 6.31 % | 9343, 4.80 % | 2958, 1.52 % |
| 148 | 12.2 % | 17.6 % | 14.1 % | 6.99 % | 9868, 5.09 % | 3683, 1.90 % |

- **The repetitions are fewer than before the opening, but they are coming back.** 136 to
  148 together: 406 of 4952, 8.2 % (129 to 135: about 12 %). The last two iterations are
  at 10.4 % and 14.1 %, as high as before. The opening took away the episodes that
  repeated one line; it did not take away the reason to repeat.
- **The undoing moves, all episodes of the iteration:** 4.8 % of the plies at 138, 6.2 %
  at 148 (one side's alone 4.1 % to 4.8 %, back into a position seen 0.7 % to 1.5 %). That
  is 0.14 points an iteration, twice the pace of 69 to 138. Against the mark of one ply in
  ten: at this pace in about 27 iterations.
- **Their price has not grown:** -0.0093 ± 0.0002 in 136 to 148 (129 to 135: -0.0097),
  and -0.0089 ± 0.0003 for those that lead back. The side that loses does not undo more
  (by episode -0.07 ± 0.12 points).

### 33.3 The numbers for the mix

Means of the iterations; the first line is 27.4's last.

| Iterations | O: with a winner | by repetition | cut | plies | M: with a winner | by repetition | plies | E: with a winner | plies | Full: plies | by repetition |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 117 to 132 | 60 % | 13.1 % | 27 % | 374 | 70 % | 6.6 % | 312 | 83 % | 281 | 597 | 13.6 % |
| 133 to 135 | 55 % | 11.3 % | 34 % | 391 | 70 % | 4.9 % | 316 | 82 % | 287 | 673 | 8.3 % |
| 136 to 148 | **48 %** | 7.7 % | **44 %** | 418 | 67 % | 5.5 % | 319 | 80 % | 305 | 726 | 9.2 % |

The games have become longer: a full game is 726 plies and no longer 597, and an O
episode is now cut at its horizon of 512 plies in 44 % of the cases (27 % before). Fewer
than half of the O episodes end with a winner.

### 33.4 My proposal: the mix stays B1.5 for the period from 149

- **The reason I gave for B2 has become weaker, not stronger.** In 27.4 I proposed B2
  because most O and M episodes ended with a winner (60 % and 70 %). Now it is 48 % of the
  O episodes. B2 would double the episodes of the kind that is cut most and whose value
  target is then the search's own value.
- **The condition I set is not met.** B2 was to wait until the repetitions were dealt
  with. They are at 8 % over the period and at 14 % in the last iteration.
- **The run gains at B1.5:** 75 % against the checkpoint before, no lead lost, the
  endings hold.
- **A change now could not be read.** The period 133 to 148 has two changes; the next
  would be the first at one setting from start to end. After it the match, the share by
  repetition and the undoing moves can be set against this checkpoint's without a change
  in between.

So: B1.5 from 149 to 164, nothing else changed. What I would look at with the checkpoint
after 164, before any proposal: whether the O episodes go on getting longer and being cut
(that touches your thought of 1 January: a cut episode ends in the search's own value, so
a side a little behind has no reason to act), and whether the share by repetition stays
near 14 %.
