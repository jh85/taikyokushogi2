# Phase 0 report: measurements before self-play

2026-12-08. Design: [`../docs/az_design_v0.2.md`](../docs/az_design_v0.2.md), section 8. Build and
commands: [README.md](README.md). The reports of the earlier steps (`../REPORT.md`,
`../engine/REPORT.md`) are unchanged.

## Summary

**Recommendation: go on with the design as amended, with the four changes below.**

- **The inputs and targets carry a signal.** After 20 minutes of training at size S, on games the
  network has not seen: it tells positions with a win in 3 from positions without (AUC 0.97), puts a
  winning move on top in 86 to 88 % of them and among its 16 best in 99.9 %; it puts one of the
  baseline player's best moves on top in 79 % of the positions where there are at most four; it
  sees a royal capture coming within 16 plies with an AUC of 0.90.
- **Trunk: R, the residual blocks without attention, at size S.** No probe separates R from H by
  more than two runs of the same network differ from each other, and R evaluates 1.4 to 1.7 times
  as many positions per second. The transformer T is clearly worse and is dropped.
- **The engine planes earn their place.** Without them the winning move is on top in 80 % instead
  of 86 to 88 %, and more training does not close the gap. The move features φ(m) help a little
  and cost 2 to 4 % of the speed: kept.
- **Speed:** through a server with the real request format, R at size S gives 5,786 evaluations per
  second: 17 million moves a day with the search budget of the design, 7,000 games of the baseline
  player's length.
- **The root test of the sampled moves** finds a loss in 3 in 0.4 % of the positions of baseline
  games, at 3.5 ms per position on the CPU. My recommendation is to keep it.

Changes I propose to the design:

1. **Start with R, not H.** Attention stays in the code as it is (one parameter) and is tested
   again on self-play records at the first strength checkpoint, together with sizes M and L. A
   trained R network can be continued as H without loss (section 2.3).
2. **No offset bias** if attention comes back: it shows no gain and costs a quarter of the
   training speed.
3. **The material-change targets are not ready to be "core".** No network predicts them on unseen
   games (section 3). The royal targets work. What to do with the material targets belongs in the
   training document.
4. **A server with a compiled trunk must pad its batches to a few fixed sizes** (section 4).

What Phase 0 does not show: that self-play training converges. The probes are supervised, on games
of weak players, 20 minutes each, one run per variant. They rule out a dead input or head; they
do not test the training scheme, which is where dai shogi failed.

A power outage interrupted the probe queue. Section 7 says what was repeated and why the results
are still comparable.

## 1. What was done

| Step | Content | State | Where |
| --- | --- | --- | --- |
| 0 | Engine additions | done; `golden/` and the Lean comparison byte-identical, checked at that step | commits `fc1eeea`, `8d60958`, `0b351a8`, `c49a895` |
| 1 | Baseline player, piece values, matches, 1,000 games baseline against baseline | done | `data/baseline_games.md`, `data/piece_values.tsv`, `data/piece_values_refit.tsv` |
| 2 | Encoder in C++ with a C interface, slow Python reference, tests | done; 513 µs per position on one thread | `src/encode.h`, `python/tkaz/reference_encoder.py` |
| 3 | Data: games of both random players and of the baseline player, probe labels | done; 312,352 training and 31,884 test positions, from different games | `scripts/make_samples.sh` |
| 4 | Networks: one class for R, H and T, the move scorer, probe heads, training script | done | `python/tkaz/model.py`, `python/train_probe.py` |
| 5 | Nine probe runs at size S, 20 minutes each | done | `data/probes.md` |
| 6 | Speed with the real stem and heads, with `torch.compile`, through a server | done | `data/speed.md` |
| 7 | This report | | |

Tests at the end of the phase, all passing: `ctest -R az_`; `python/tests/test_encoder.py` (44
positions, 14,291 moves against the reference encoder); `python/tests/test_model.py` (the move
scorer against a per-move loop); `python/tests/test_wire.py` (a request frame packed and unpacked).
The engine was not touched after step 0.

## 2. The trunk

### 2.1 Probe results

Size S (128 wide, 8 blocks; T: 6 layers), trained from scratch on the same files for 20 minutes
on one RTX 3090, all tasks together, scored on unseen games. The full tables, with every column and
the scores after 5, 10 and 15 minutes, are in [`data/probes.md`](data/probes.md).

| run | trained positions per second | win in 3: AUC | a winning move on top | a best move of the baseline on top (at most 4 best) | winner of random games | mover loses a royal within 16 plies: AUC |
| --- | --- | --- | --- | --- | --- | --- |
| R | 1,629 | 0.972 | 86.2 % | 79.6 % | 77.3 % | 0.904 |
| H, offset bias | 898 | 0.976 | 88.2 % | 78.6 % | 77.6 % | 0.909 |
| H, position embedding | 1,214 | 0.972 | 87.6 % | 79.1 % | 78.4 % | 0.910 |
| H, no position information | 1,232 | 0.973 | 87.4 % | 79.4 % | 78.7 % | 0.909 |
| T | 804 | 0.959 | 72.0 % | 76.9 % | 77.5 % | 0.874 |
| R without the engine planes | 1,593 | 0.946 | 79.8 % | 78.5 % | 76.0 % | 0.895 |
| R without φ(m) | 1,688 | 0.973 | 85.0 % | 76.1 % | 76.4 % | 0.905 |
| H (offset) without the engine planes | 896 | 0.951 | 80.2 % | 77.9 % | 77.0 % | 0.889 |
| H (offset) without φ(m) | 916 | 0.975 | 86.7 % | 77.7 % | 77.4 % | 0.910 |

**How large is the noise?** The outage gave a measurement of it. H with the offset bias was run
twice with the same seed (the first run was cut off after 16.6 minutes). At the 10-minute
evaluation the two runs put a winning move on top in 87.9 % and 85.5 % of the positions; at 15
minutes in 88.3 % and 88.2 %. So a difference of two points in that column between two single
runs means nothing. The AUC of the tactics probe agreed within 0.002 at every evaluation. (These
evaluations during a run use the first 4,000 positions of each test file.)

### 2.2 Reading

- **T is out.** It is behind on every task, by 14 points on the winning move, and it is the
  slowest to train.
- **R and H cannot be told apart.** All three H variants are 1 to 2 points ahead of R on the
  winning move, which is the size of the noise. R is level or ahead on the baseline's moves, and
  level on the value and on the royals. Attention does not replace the engine planes either: without
  them H scores 80.2 % and R 79.8 %.
- **The three forms of position information do not differ** (88.2, 87.6 and 87.4 %). The offset
  bias is the expensive one: 898 trained positions per second against 1,232, 5.0 GiB against
  3.6 GiB, and 4,041 evaluations per second against 4,735.
- **R is faster**: 1,629 trained positions per second against 898 to 1,232, and 6,820 evaluations
  per second in one process against 4,041 to 4,735 (through the server 5,786 against 3,649).
- **Equal time is not equal data.** R saw 1.96 million positions, H with the offset bias 1.08
  million. Compared at about a million positions each (R after 10 minutes, H after 20), H is at
  88.5 % and R at 87.0 % on the winning move, again inside the noise. In self-play the faster
  network also produces more data in the same time, so equal time is the fairer comparison.
- **The fourth candidate, pooling along lines, was not tested.** The design tests it only if H
  beats R.

Limits of this comparison: the training sets are small (46,275 tactics positions, which R passed
over 13 times and H 7 times), and R's tactics scores stop rising after 10 minutes while its
training loss on that task still falls (0.16 to 0.10). The probes may be too small, or too short,
to show what attention would do in a long run. That is the reason for the next section.

### 2.3 Why starting with R does not close the door

In this code H is R with attention layers put in after every fourth block, and an attention layer
starts with zero output. I checked it on the trained R network of the probe: with its weights
copied to their places in an H network (any of the three variants), every policy and value
output is identical, difference 0. So attention can be added to a trained R network at a strength
checkpoint and trained on from there, on the same records that decide between S, M and L.

### 2.4 Engine planes and φ(m)

| | with | without the engine planes | without φ(m) |
| --- | --- | --- | --- |
| R: win in 3, AUC | 0.972 | 0.946 | 0.973 |
| R: a winning move on top | 86.2 % | 79.8 % | 85.0 % |
| R: a best move of the baseline on top (at most 4 best) | 79.6 % | 78.5 % | 76.1 % |
| H: win in 3, AUC | 0.976 | 0.951 | 0.975 |
| H: a winning move on top | 88.2 % | 80.2 % | 86.7 % |
| H: a best move of the baseline on top (at most 4 best) | 78.6 % | 77.9 % | 77.7 % |

- **Planes: keep.** The loss without them is 6 to 8 points on the winning move, in both trunks,
  and the runs without planes stand still from the fifth minute (AUC 0.946, 0.946, 0.946, 0.945
  for R). They cost nothing on the GPU. They are 18.1 KB of the 28.5 KB of a request.
- **φ(m): keep, as a small gain.** 3.5 points on the baseline's moves for R, 0.9 for H, and the
  winning move is among the 16 best in 99.9 % instead of 99.6 %. Nothing on the other tasks. The
  cost is 2 to 4 % of the training speed.

## 3. The heads

- **Policy.** Section 2. On all positions of baseline games the target is 54 % of the legal moves
  on average, so only the positions with at most four best moves say anything; the table uses those.
- **Value.** 76 to 79 % on the last 100 plies of random games and 96 to 98 % on those of baseline games
  (guessing: 50 %). As the design says, on random games this tests seeing royal accidents. On
  baseline games the end of a won game is lopsided in material, so 98 % is not evidence of
  judgement.
- **Royals within 16 and 64 plies.** AUC 0.89 to 0.91 for R and H, for both sides and both
  horizons, where the event happens in 2 % and 8 % of the positions. This target works.
- **Material change over 16 and 64 plies: no signal.** The best network explains 4 % of the
  variance at 16 plies at the end of its run. At 64 plies every network is worse than predicting
  the average, and most get worse as training goes on (R: −0.03 after 5 minutes, −0.21 after 20) while its training loss
  falls: it is fitting the 3,000 training games. Between two equal players the change is
  symmetric around zero with a wide spread (standard deviation 23 Pawns at 16 plies, 44 at 64).
  Phase 0 cannot say whether the target is mostly chance between equal players or needs far more
  games. Either way it should not be relied on as it stands.

## 4. Speed and projected games per day

Details: [`data/speed.md`](data/speed.md).

- **Encoder:** 513 µs per position on one thread. In batches it scales 5 times on 8 threads and
  7 times on 32: 9,800 to 14,200 positions per second.
- **A request** is 28.5 KB on average (805 legal moves), its reply 1.7 KB.
- **Through a server** (frames encoded beforehand, 4 connections with 128 positions each):

| network | evaluations per second | of the same network in one process |
| --- | --- | --- |
| R, size S | 5,786 | 85 % |
| H (offset), size S | 3,649 | 90 % |
| H (offset), size S, compiled trunk | 4,768 | |
| H (offset), size L | 1,165 | 97 % |
| H (offset), size L, compiled trunk | 1,576 | |

- **`torch.compile`** gains 31 to 35 % through the server, but it compiles the trunk again for
  every new batch size, tens of seconds each time. The first run of the benchmark measured 45
  evaluations per second for that reason. A server with a compiled trunk has to pad its batches
  to a few fixed sizes.

**Projection**, by the design's formula with the measured server speed: 23 evaluations per move on
average, 80 % of the GPU on self-play. A game of the baseline player against itself lasts 2,480
plies on average.

| network | moves per day | games of 1,000 plies | games of 2,480 plies | recorded positions per day (a quarter) |
| --- | --- | --- | --- | --- |
| R, size S | 17.4 million | 17,400 | 7,000 | 4.3 million |
| H (offset), size S | 11.0 million | 11,000 | 4,400 | 2.7 million |
| H (offset), size S, compiled | 14.3 million | 14,300 | 5,800 | 3.6 million |
| H (offset), size L | 3.5 million | 3,500 | 1,400 | 0.9 million |
| H (offset), size L, compiled | 4.7 million | 4,700 | 1,900 | 1.2 million |

The design expected 14.2 million moves a day at size S with the offset bias. Measured, that
network gives 11.0 million, or 14.3 million compiled; R gives 17.4 million uncompiled.

These are ceilings set by the GPU: nothing is searched in the benchmark. The CPU work per
evaluation is about 0.7 ms (0.5 ms for the encoder, 0.2 ms for the royal-safety pass), so R at
size S needs three to four threads' worth, if the work spreads over the threads. With a compiled
R at size S (10,696 evaluations per second in one process) the encoder's poor scaling would
become the limit and would be the next thing to improve.

## 5. The root test of the sampled moves

`tk-az roottest` draws 16 legal moves on each position of a test file and asks of each whether the
opponent then has a win in 3 ([`data/root_test.tsv`](data/root_test.tsv)).

| positions | moves drawn from | moves that lose in 3 | positions with such a move | moves that leave all royals capturable | CPU time per position |
| --- | --- | --- | --- | --- | --- |
| baseline games (17,735) | all legal moves | 0.13 % | 0.39 % | 1.39 % | 3.5 ms |
| baseline games (17,735) | the baseline's best moves | 0.12 % | 0.38 % | 0.04 % | 2.8 ms |
| random games (6,343) | all legal moves | 0.39 % | 0.82 % | 0.43 % | 8.1 ms |

The positions are mostly drawn evenly over the games (84 % of the baseline file; the rest are from
the last 100 plies).

The test fires in one position in 250. With a quarter of the moves recorded, that is two or three
positions in a game of 2,480 plies where the search would otherwise spend visits on, and could
play, a move that loses all royals by force. It costs 3.5 ms of CPU time per recorded move, and
the GPU is the limit, not the CPU. **I recommend keeping it** and reporting its rate in self-play,
as the design says. It is a close call: if you read 0.4 % as "almost never", dropping it loses
little.

## 6. The baseline games, for the training horizon

1,000 games of the baseline player against itself, limit 10,000 plies
([`data/baseline_games.md`](data/baseline_games.md)). The records are kept
(`data/games/baseline_vs_baseline.records.txt`, 20 MB, not in the repository; the command in the
README writes the same file again).

- **Length:** mean 2,480 plies, median 2,299, 90 % of the games under 3,951. 20 games (2.0 %)
  reach the limit, with 4 pieces left on average.
- **A horizon of 4,000 plies** would cut 95 of the 1,000 games, **6,000** would cut 34, **8,000**
  would cut 23.
- **The first royal** falls at ply 1,284 (median). The side that takes it wins 80 % of the decided
  games. From there to the end is 516 plies in the median but 906 on average: the long games are
  long endgames.
- **Against the random players** the baseline wins 200 of 200 in both matches, in 72 and 283 plies
  on average.
- **Sente wins** 51.4 %, Gote 46.6 %.

## 7. The power outage

The queue of nine runs was started at 14:34. R finished at 14:54. The power went at about 15:12,
with the second run (H with the offset bias) 16.6 minutes into its 20. After the reboot:

- The sample files, both archives of best moves, the repository and R's result were checked and
  found intact. R was not repeated.
- The other eight runs were started again from zero at 15:35, in the same order, on GPU 0 alone.
- The repeated run trained at 898 positions per second, against 900 at the moment the first one
  was cut off, so the machine was as fast after the reboot as before. Its first 500 steps were 5
  seconds slower (the sample files were read from disk again), which is 0.4 % of a run.
- During R's run I was debugging the server benchmark on the CPU (4 threads). R's rate stayed
  between 1,623 and 1,659 positions per second (running average) throughout.

## 8. Open points for you

1. **Trunk:** R at size S, attention off and kept in the code, tested again on self-play records
   with M and L. Or H from the start, if you want attention in from the first day: then with the
   position embedding or with nothing, not the offset bias.
2. **Root test:** keep (my recommendation) or drop.
3. **Material targets:** drop them, keep them at a low weight, or replace them. For the training
   document.
4. **The design document** is your master copy; I have not changed it. If you accept these points
   I will write them into a v0.3, or you can.

Next, by the design: the training document, then the search and the self-play loop. Neither is
started.
