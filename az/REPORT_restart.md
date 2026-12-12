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
