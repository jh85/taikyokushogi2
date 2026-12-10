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
