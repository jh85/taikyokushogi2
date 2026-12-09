# Review of the training method proposal v0.1

2026-12-08. Review of [`az_training_v0.1.md`](az_training_v0.1.md) by the coding agent.

I read the proposal against [`az_design_v0.3.md`](az_design_v0.3.md), the Phase 0 report
(`az/REPORT.md`) and, in `jh85/daishogi` (not changed), `az/README.md` and `az/train.py`. The facts
of part 3 are from 5,000 games of the baseline player against itself and from the Phase 0 sample
files. No network was trained and nothing was run on the GPU.

The parts follow your four requests.

## The short version

1. **The method is right in its main lines**, and each line has evidence behind it: start from a
   pre-trained network, cut episodes instead of calling them draws, begin where real results are
   near, build the value target from search values. I would keep all four.
2. **The largest gap: nothing in the tripwires is anchored to real results outside the endgame.**
   A value head trained on its own search values can have a low loss against its target and mean
   nothing. T3 compares the loss with a constant guess, and that does not catch it. Add a measure
   against real results: on the full games and on the endgame episodes that ended, how well does
   the value at ply t predict the real result, by distance to the end. See 2.1.
3. **Endgame episodes are not "a few hundred plies long" if start positions are drawn uniformly
   over positions.** Under baseline play only 52 % of them end within 1,024 plies, and 17.5 % of
   all endgame positions come from the 2.3 % of games that never end. Drawn uniformly over games
   first, 85 % end within 1,024 plies and an episode lasts 360 plies instead of 701. That is three
   times as many real results for the same plies. The archive also feeds itself: episodes that do
   not end put the most positions back. See 2.2 and part 3.
4. **A cut at 256 plies is too close to a λ horizon of 128.** 43 % of all the value target of
   such an episode rests on one search value, that of the cut position. See question 2.
5. **The exit test expects more than the evidence supports.** I do not expect "half or better"
   against the baseline from a copy of the baseline with a noisy value head. A better test is
   whether the search beats its own prior. See 2.4.
6. **Pre-training on "uniform over the baseline's best moves" gives every other move a prior near
   zero**, and the Gumbel sample is drawn from the prior, so self-play can hardly correct it.
   Smooth the target. See question 8.
7. **The CPU makes 23,000 baseline games an hour.** 50,000 is two hours; 200,000 is one night. See
   question 1.

## 1. The nine open questions

### Question 1. Baseline games: how many per hour, is 50,000 realistic, is it enough?

**Measured:** 4,000 games in 621 seconds on 64 threads: **23,200 games an hour**, 4.0 ms per ply
on a thread. 50,000 games take 2.2 hours. `tk-az samples` plays the games itself and writes the
labelled positions at the same rate.

**Realistic:** yes. Disk: the move records are 20 MB per 1,000 games, so 1 GB; a sample record is
2.7 KB, so 40 positions per game are 5.5 GB.

**Enough:** probably for the policy and the royal targets, uncertain for the value. The measure
that mattered in dai shogi was how often one game's result is trained on:

| | Uses of one game's result | Value head on unseen games |
| --- | --- | --- |
| dai shogi run1 | about 1,200 | memorised: 3.6 against 0.86 for the constant guess |
| dai shogi run4, 240 steps | about 975 | memorised |
| dai shogi run2 | about 240 | honest, but no better than the guess on decided games |
| This proposal: 50,000 games, 16 value rows each, 2 GPU-hours | about 230 | |
| The same with 200,000 games | about 60 | |

(Two GPU-hours at 1,629 positions per second are 11.7 million rows.)

So 50,000 games for two hours sits where dai shogi's value head was honest. The games are cheap
and GPU time is not, so I would not guess:

- Generate **200,000 games** in one night (8.6 hours, 4 GB of records).
- Train three short runs on 25,000, 50,000 and 100,000 of them, 20 minutes each, and score the
  value head on unseen games. If the loss still falls with more games, use them all.
- Set the length of stage A by the held-out loss, not by the clock.

Phase 0 gives a warning here. Its probes "reached their level in 20 minutes" because they had run
out of data, not because 20 minutes is enough: on 3,000 games the material head fitted the
training games and got worse on unseen ones as training went on.

### Question 2. λ and H: a horizon of 128 and cuts at 256, with 23 evaluations per move? All plies or recorded plies?

**The λ horizon of 128 is a reasonable start.** The evidence for the form is dai shogi's offline
test, where the pure search-value target over 256 plies ("td 256, L 1") did as well as the best
blend with the result (decisive AUC 0.675 against 0.680, and 0.654 for the result alone). That is
one offline training of 4,800 steps, not a self-play loop. The horizon is a trainer parameter: the
records hold the values and the target is rebuilt, so 32, 128 and 512 can be compared on the first
records without new self-play.

**The cut at 256 is too close to it.** In an episode cut at ply T, the position j plies before the
cut gets the share λ^j of its target from e, the search value of the cut position. Averaged over
the positions of the episode:

| Horizon H of a cut episode | Share of the episode's value target that is the one value e |
| --- | --- |
| 256 | 43 % |
| 512 | 25 % |
| 1,024 | 12 % |

With H = 256 almost half of what an O or M episode teaches the value head is one search of 64
simulations, shared by all its rows. That is the "one label for the whole game" of dai shogi in a
milder form, and the label is noisy. Three ways out, in my order of preference:

1. **Take e as the average of the root values of the last 16 plies** (turned to one view), not of
   one position. It costs nothing.
2. **H = 512 for O and M.** Then 25 %.
3. Give the value loss of a row the weight 1 − λ^j, so rows next to a cut count little.

I would do 1 and 2, and keep 3 as a parameter.

**All plies, not recorded plies only.** Two reasons:

- A root value is optimistic for the side to move: the survivor of a sequential halving is the
  best of several noisy estimates. Turned to one view, this bias changes sign from ply to ply and
  cancels in a sum over neighbouring plies. With recorded plies only (one in four, at random) it
  cancels on average only.
- Variance, as you say.

This has a consequence for the records: the raw value and the root value must be stored **at
every ply**, with the kind of search. Design 7.3 and 9 say "at every recorded ply". I will store
them at every ply; it is 24 bytes.

**With 23 evaluations per move the root value is a weak improvement on the raw value.** A fast
search (m = 4, n = 8) is the raw value averaged with eight leaf values under moves the prior
chose. The target is then close to the network's own opinion, smoothed over time. That is how
temporal-difference learning works, and it is slow: information from a real result travels about
one λ horizon per generation of the value function. From the end of a game to its opening is 2,450
plies, about 20 horizons. Expect the endgame values to become right first and the opening values
last, over many days. This is not an objection; it is what to expect when reading the curves.

**Missing definition:** which number is "the root search value"? I will store two: the value of
the move played (its Q after the search) and the mix of the raw value with the visited Q-values
that the Gumbel method uses for completing. The trainer chooses.

### Question 3. Bootstrap source: stored search values, or a lagged network from the start?

**Stored search values, to start with.** They are free, they include the search, and they are what
dai shogi's test used. Re-evaluating would cost about 45 minutes of GPU time per pass over the
window (16 million plies, one evaluation each) and gives the raw value without the search.

What to add from the start is a measurement, not the mechanism: at every iteration, on a sample of
the window, the difference between the stored root value and the current network's raw value, by
the age of the row. If the stored values of old rows drift far from what the current network says,
that is the signal for your reserve option, earlier than the loss curves show it.

### Question 4. Archive: uniform, or weighted by disagreement? Keep the history?

**Not by disagreement.** The search value and the raw value disagree most where the value head is
noisy, so the weighting would steer self-play towards positions the network understands least for
any reason, including positions that are only strange. It is also a second moving part in a loop
that already has one. Store the disagreement with every archive entry (it is free) and look at it
later.

**Not uniform over positions either.** See 2.2: uniform over positions favours long games and
episodes that do not end. I propose: draw a source game uniformly, then a position of it; and keep
with every entry its true ply, the plies since the first royal fell, the number of pieces and its
depth in the chain of continued episodes, so that the mix can be steered and audited.

**History: keep the counters and the last move, not the repetition history.**

- The ply number and the plies since the last capture or promotion are inputs of the network (design
  3.3). If an archived start resets them, the network sees in training only small values of both,
  and in matches large ones. Keeping them costs two numbers per entry.
- The last move costs one move per entry and fills three input planes.
- The repetition history is the expensive part (every position since the last capture or
  promotion), and it hardly matters: in 144,727 positions of baseline games not one had occurred
  before. An agent that shuffles will be different, and then a cut resets the count. That makes
  repetition draws rarer in cut episodes than in real games. I would accept that in the first run
  and watch the number of occurrences inside episodes.

### Question 5. Value rows and reuse: a quarter of the rows, four uses per position

**Four uses per position:** the window is 16 × 250,000 = 4 million rows and an iteration trains
1.02 million, so 4.1 uses. That is KataGo's region and I have no reason to change it.

**A quarter of the rows is safe, and probably more careful than needed.** Dai shogi's numbers are
about one result shared by all rows of a game. Here the shared part of a target is e, weighted by
λ^j. For an endgame episode of 700 plies: 175 recorded rows, a quarter of them, four uses each,
with a mean weight of 0.18 on e: about **30 effective uses of the one end label**. With all rows it
would be about 125. Both are below the 240 at which dai shogi's value head was still honest. The
other part of the target differs from row to row, and dai shogi trained its short-term head on
every row; that head generalised (correlation 0.84).

My reading: start with a quarter as proposed, measure the gap between trained and unseen episodes
in the first iterations as you say, and expect to raise the share. Train the short-term value head
on all rows from the start, as dai shogi did.

### Question 6. Is 200 games twice a day affordable? Is there a cheaper honest measure?

**Affordable:** 200 games against the baseline are 15.7 million evaluations, 45 minutes. Twice a
day plus 100 games against an old checkpoint (both sides search: 45 minutes) is 2.3 hours, 10 % of
the GPU.

**But twice a day buys little.** The score of 200 games has a standard error of 3.5 points, and the
agent will rarely move that far in half a day. I would play the 200 games once a day and pool
neighbouring days when reading them.

**A cheaper measure that is still honest: the policy alone against the baseline.** With no search
the agent needs one evaluation per move: 200 games cost 245,000 evaluations, **under a minute**. It
is not the agent's strength, but it is a real result against the yardstick, with the rule-level
limit, and cheap enough for every iteration. It also separates two questions that the full match
mixes: is the policy improving, and does the search add to it.

**T6 as written will fire by chance.** "Falls at 3 checkpoints in a row" happens in 4 % of all
windows of four checkpoints when nothing changes. With two checkpoints a day that is a false alarm
about once a fortnight. Better: fire when the score, pooled over two checkpoints (400 games), is
more than 10 points below the best pooled score before it.

### Question 7. Endgame first: is 60 % too much?

**No, with two conditions.** The reason for endgame first is strong: real results are near only
there, and the first royal decides 80 % of the games.

The risk you name is real but corrects itself, because the seed positions leave the archive after
16 iterations and the endgame positions then come from the agent's own episodes. What does not
correct itself is the second effect of 2.2: an archive that is fed mostly by its own endgame
episodes drifts towards the endings that do not end. The conditions:

1. **Endgame starts must keep coming from earlier play.** Under baseline play the first royal falls
   inside a 256-ply M episode in 18 % of them, about 2,000 a day at your budget, and the full games
   add 480. Count these "births" per iteration, and limit how far a chain of continued episodes may
   run from its birth.
2. **Move from B1 to B2 on a measurement, not on 30 million plies:** when the value head predicts
   the real result of unseen endgame episodes clearly better than material does, and the endgame
   episodes end by the rules at least as often as the baseline's.

### Question 8. Does copying a one-ply player build in a bias that self-play will not remove?

**In the value: a bias that self-play removes.** The stage A value says who wins under baseline
play. Every endgame episode that ends corrects it with a real result.

**In the policy: yes, as proposed, and it is easy to avoid.** The target "uniform over the
baseline's best moves" is exactly zero on all other moves, and cross-entropy drives their logits
down without limit. In stage B the root sample of 16 is drawn from the prior. A move with a prior
of e⁻¹⁰ is never sampled, so its value is never seen, and the improved policy gives it its prior
again. The search cannot repair what it never visits.

This matters most where the baseline is most sure of itself: the positions with a few best moves,
which are the captures and the escapes. A quiet move that is better than the obvious capture would
stay invisible.

**Proposal:** in stage A, mix the target with the uniform distribution over all legal moves:
(1 − ε) on the baseline's best moves, ε on all. With ε = 0.1, one or two of the 16 sampled moves
come from outside the baseline's set. Then watch, per iteration, how many of the sampled root moves
and how much of the improved policy lie outside the prior's top 16. If self-play does not widen
the prior by itself, your reserve option "a temperature on the root prior" is the next step.

In most positions the question does not arise: on average 54 % of the legal moves are "best" for
the baseline, and the target is nearly flat.

### Question 9. Contradictions with the dai shogi runs or with Phase 0

1. **"The Phase 0 probes reached their level in 20 minutes" does not support a stage A of two
   hours.** See question 1: they stopped because the data ran out.
2. **Phase 0 did not test what stage A asks of the value head.** The value probe used the last 100
   plies of won games, which is easy (98 %). Whether the result of a baseline game can be predicted
   from the middle of it is open. One number says there is something: a single scale on the piece
   values predicts the winner with a cross-entropy of 0.496 against 0.693 for a guess
   (`az/README.md`, the refit).
3. **Dai shogi's 500-ply cap gave almost no decided games, and here the O and M episodes are cut
   at 256.** This is not a contradiction, because a cut is not a draw here. But it means that O and
   M learn from bootstrap values alone, and the only real results they ever see are those of the
   10 % full games. That is the reason for 2.1.
4. **Dai shogi needed the search aids to get captures taken** (0 to 1 % without, 63 to 75 % with
   both). Here they are off and held in reserve, and pre-training is to do their work. That is a
   fair bet, and T2 with the capture audit will show within a day whether it holds. I would build
   the aids before the run starts, so that switching them on costs no time.
5. **The budget table assumes endgame episodes of 400 plies.** Under baseline play and uniform
   sampling over positions they last 701 (part 3).

## 2. What is wrong, risky, missing or over-engineered

In order of importance.

### 2.1 No measure is anchored to real results, except in the endgame

The value target of an O or M position is built from search values, which come from the same
value head. Such a loop can agree with itself and be wrong: the targets move with the network, and
the loss against them says how smooth the values are along a game, not whether they are true.

T3 ("value loss on unseen episodes worse than the constant guess") does not see this. A head that
predicts its own smoothed opinion beats any constant.

**What to add,** at every iteration, on episodes not yet trained on:

- For the **full games** and for the **endgame episodes that ended by the rules**: how well the
  raw value at ply t predicts the real result, as an AUC over decided games, in classes of the
  distance to the end (up to 64 plies, 256, 1,024, more).
- The same for a **material-only predictor** (the scale of question 9, point 2), as the line to
  beat.
- **Calibration:** among positions valued near v, the share actually won.

A tripwire on it: the AUC in the nearest class falls below the material predictor's for five
iterations.

The full games are 10 % of the plies and give about 480 results a day. That is enough for these
curves and it is the only place where an opening value meets a real result, so I would not reduce
that share.

### 2.2 The archive selects for endings that do not end

Two effects, both measured on baseline games (part 3):

- **Long games hold most of the positions.** 2.3 % of the games reach 10,000 plies; they hold
  17.5 % of all endgame positions, with 4 pieces left on average. A start drawn uniformly over
  endgame positions ends by the rules within 1,024 plies in 52 % of the cases; drawn over games
  first, in 85 %.
- **The archive feeds itself.** An episode that is cut at 1,024 plies puts 33 positions back, one
  that ends after 40 plies puts one or two. After the seed positions have left, the endgame
  archive consists of what its own episodes left behind, and each round shifts it towards the
  episodes that ran longest.

Consequences: fewer real results per ply than the budget assumes, a value head trained mostly on
endings with a handful of pieces, and a tripwire T4 that can fire because the archive drifted, not
because the agent got worse.

**Proposals:**

1. Draw a source game (or chain of episodes) uniformly, then a position of it.
2. Keep with every entry the plies since the first royal fell, the pieces left and the depth of
   the chain. Report the distribution at every iteration.
3. Take the full games as the reference: they show how the agent's own games are distributed over
   these classes. Steer the endgame sampling so that it does not run away from that distribution.
4. Compute T4 on a fixed class of starts (for instance up to 500 plies after the first royal), so
   that it measures the agent.
5. **End an episode when only one royal on each side is left and nothing else,** with the exact
   value of the bare-royal table as e. These positions are draws but for 312 of 30 million, and
   without this they run to the horizon. This is a training option, not a rule, off by default
   and named as such. It touches your open point R7, so it is yours to decide.

### 2.3 The cut and its one bootstrap value

Question 2. Average e over the last plies, and cut O and M at 512.

### 2.4 The exit test

"I expect about half or better, because the search adds a second ply and the root tests."

I do not. The pre-trained policy is an imperfect copy of the baseline: in Phase 0 its first choice
was one of the baseline's best moves in 79 % of the positions where that set is small. The search
then chooses among 16 sampled moves by a value head trained on game results, and in the Gumbel
method, with the constants of the paper, a difference of 0.03 in value weighs as much as two
units of logit. An untried value head
has more noise than that. The search will add real knowledge where royals are concerned and noise
elsewhere. The baseline makes no such errors: it plays one of its best moves every time. A score
of 30 % would not surprise me and would not mean that anything is broken; a score of 45 % would
not prove that everything works.

**A test that says more,** with the same games and about two hours:

| Match, 200 games each | What it shows | Stop if |
| --- | --- | --- |
| Search (64 simulations) against the policy alone | Whether the search improves on its own prior. This is the assumption the whole method rests on | The search scores below 55 % |
| Policy alone against the baseline | How good the copy is | Reported, no threshold |
| Search against the baseline | The yardstick | Below 25 % |
| Search against each random player | M1, as a check of the pipeline | Below 90 % |

And on the games of the first match, the audits of T2: a royal that can be taken for free is
taken, a royal is not left capturable.

### 2.5 The pre-training target has hard zeros

Question 8. Smooth it.

### 2.6 Tripwires: definitions and thresholds

- **T2** needs a definition of "free": I propose "the mover can capture a royal, and after the
  capture the opponent cannot capture the capturing piece or a royal of the mover". And the
  baseline's own number, measured by the same code, belongs next to it.
- **T4 and T5** compare with "the baseline's" numbers. These should be measured before the run,
  with the same code, on baseline episodes started from the same archive. I will produce them
  with the match runner.
- **T6:** question 6.
- **A tripwire that is missing:** the share of episodes in which nothing is captured or promoted at
  all. In baseline games the median number of plies since the last capture or promotion is 5, and
  107 after ply 3,000.

### 2.7 Missing

- **The definition of the root value** (question 2).
- **Proven results.** A root with a win in 1 or in 3 has an exact value, and so has a root where
  every move loses. These go into the λ-sum as exact values. They are the most reliable part of
  the target and should be counted in the reports.
- **Matches: with or without Gumbel noise?** I propose without: the 16 moves with the highest
  prior, sequential halving, the survivor. The 100 openings then give the variety. The opening set
  has to be made: I propose positions after 24 plies of baseline play, both colours.
- **How self-play and training share the GPU.** One after the other is simplest: an iteration is
  about 66 minutes of self-play and 11 of training. At the same time is faster by the idle time
  only.
- **The short-term value head cannot be pre-trained:** there are no search values in baseline
  games. It starts untrained in stage B.
- **What "the network that played it" means in the archive** when a checkpoint changes during an
  episode: the records carry the network id per ply; the archive entry should carry the id at that
  ply.

### 2.8 Over-engineered, or early

- **Disagreement-weighted archive sampling** (question 4).
- **Two strength checkpoints a day** (question 6).
- **The linear fade of stage A positions over 16 iterations** is fine but not needed as a
  schedule: stage A rows can simply be part of the window and leave it with the first iterations.
- Nothing else. The reserve table is the right place for the rest.

## 3. Facts checked now

5,000 games of the baseline player against itself (the 1,000 of Phase 0 and 4,000 new ones, seed
2026120802; `az/data/games/baseline_vs_baseline_4000.csv`), limit 10,000 plies.

### 3.1 Games per hour

| | |
| --- | --- |
| 4,000 games on 64 threads | 621 seconds |
| Games per hour | 23,200 |
| Time per ply on one thread | 4.0 ms |
| 50,000 games | 2.2 hours |
| 200,000 games | 8.6 hours |

### 3.2 The games

| | |
| --- | --- |
| Mean length; median | 2,450; 2,241 plies |
| Ended by capture of all royals; at the limit | 4,884; 116 (2.3 %) |
| Sente wins; Gote wins | 49.2 %; 48.5 % |
| Ply of the first royal capture: median; mean | 1,226; 1,416 |
| The taker of the first royal wins | 80.4 % of the decided games |
| From the first royal to the end, decided games: median; mean; 90 %; 99 % | 532; 873; 2,161; 4,399 plies |
| Longer than 4,000; 6,000; 8,000 plies | 8.2 %; 3.6 %; 2.6 % |
| Pieces left in the games at the limit | 4.4 on average, 13 at most |

### 3.3 Share of positions in each phase

| Phase | Share of the 12.2 million positions |
| --- | --- |
| O (the initial position) | 0.04 % |
| M (all royals on the board) | 57.8 % |
| E (a royal has fallen) | 42.2 % |

17.5 % of the E positions belong to the 116 games at the limit.

### 3.4 From a random endgame position to the end

The position is drawn after the first royal has fallen. "Ends" means by the rules.

| Ends within | Drawn uniformly over all E positions | Drawn over games first, then over the E positions of the game |
| --- | --- | --- |
| 64 plies | 5.3 % | 30.9 % |
| 128 plies | 10.0 % | 41.6 % |
| **256 plies** | **18.5 %** | **55.0 %** |
| **512 plies** | **32.4 %** | **70.1 %** |
| **1,024 plies** | **52.3 %** | **84.8 %** |
| 2,048 plies | 72.8 % | 94.9 % |
| 4,096 plies | 80.9 % | 97.4 % |
| ever | 82.5 % | 97.7 % |

Plies to the end, when the game ends:

| | 10 % | 25 % | median | 75 % | 90 % | 99 % | mean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Uniform over positions | 104 | 292 | 713 | 1,381 | 2,196 | 4,912 | 996 |
| Over games first | 4 | 38 | 190 | 592 | 1,218 | 2,794 | 438 |

What an episode with horizon H would be, under baseline play:

| Horizon | Mean length, uniform over positions | Cut | Mean length, over games first | Cut |
| --- | --- | --- | --- | --- |
| 256 | 230 plies | 81.5 % | 156 plies | 45.1 % |
| 512 | 418 | 67.5 % | 250 | 29.9 % |
| 1,024 | 701 | 47.6 % | 360 | 15.3 % |

For the budget of the proposal (7.2 million E plies a day, horizon 1,024):

| | Episodes a day | That end by the rules |
| --- | --- | --- |
| The proposal's figure (400 plies each) | 18,000 | |
| Uniform over positions | 10,300 | 5,400 |
| Over games first | 20,000 | 16,900 |

These are numbers for baseline play. The agent's episodes will differ; the difference between the
two ways of drawing will not go away.

### 3.5 Other facts

- **M episodes:** from a random M position the first royal falls within 256 plies in 17.8 % of the
  cases, within 512 in 33.7 %, within 1,024 in 58.3 %.
- **Repetition:** in 144,727 uniformly drawn positions of 3,000 baseline games, none had occurred
  before.
- **Plies since the last capture or promotion:** median 5, 90 % under 40, 99 % under 3,233. After
  ply 3,000: median 107, 90 % under 2,769.

## 4. Plan and time for the first run

### 4.1 Before stage A: the system

In parallel with this discussion, as you asked. Everything the proposal varies is a parameter.

| Part | Content | Time |
| --- | --- | --- |
| Search | Gumbel search with the exact knowledge of design 6.2, the aids of 6.4 as options, tests | 1 day |
| Worker | Many games stepped together, episodes from the initial position or an archive entry, horizons, the mix | 1 day |
| Server | The protocol of Phase 0 with the handshake and the checkpoint reload | half a day |
| Records and replay | Binary records, values at every ply, the reader, positions and targets rebuilt for the trainer | 1 day |
| Trainer and loop | Losses over the ragged move list, the λ-return as a parameter, the window, the loop | 1 day |
| Match runner and audits | Matches against the baseline, the random players and checkpoints; royal and capture audits; the measures of 2.1 | 1 day |

About five to six working days. Without a trained network the whole chain can be tested with
random weights: records replay to the same games, targets match a slow reference, the search takes
a royal when it can.

### 4.2 Stage A

| Step | Time | GPU |
| --- | --- | --- |
| 200,000 baseline games with samples (or 50,000) | 8.6 hours (2.2) | none |
| Three short runs for the learning curve of question 1 | 1 hour | 1 hour |
| Pre-training, to the held-out minimum | 2 to 4 hours | 2 to 4 hours |
| The exit test of 2.4 and the audits | 2 hours | 2 hours |
| The baseline's own numbers for T2, T4 and T5 | 1 hour | none |

**One day and one night.** Stop here if the search does not beat its own prior.

### 4.3 The first three days of stage B

An iteration is one million plies: about 66 minutes of self-play at the measured ceiling, and 11
minutes of training. With the evaluation that allows 17 iterations a day at most; your planning
figure of 12 leaves room for what the benchmark did not measure.

| When | What happens | What I would look at |
| --- | --- | --- |
| Before day 1 | Two iterations of 100,000 plies with all tripwires computed | That the loop, the records and the reports are right. These rows are thrown away |
| Day 1, iterations 1 to 12 | B1 mix. The window fills. Stage A rows are most of each batch at first | After iteration 1: the audits against the baseline's numbers, the share of episodes that end, the rate of the root test. After iteration 4: the gap between trained and unseen episodes (value share), the held-out test of piece fate, the λ horizons compared on the records |
| End of day 1 | The first strength checkpoint; the policy alone against the baseline at every iteration from the start | Whether T2 and the capture audit hold without the search aids |
| Day 2, iterations 13 to 24 | The window is full at 16; the seed positions leave the archive | The archive's distribution (2.2); births of endgame starts; the curves of 2.1 |
| Day 3, iterations 25 to 36 | 30 million plies are reached at iteration 30 | The move to B2, by the measures of question 7 |

GPU time per day at 12 iterations: self-play 13.2 hours at the measured ceiling, training 2.1
hours, evaluation 1.5 to 2.3 hours. The remaining six hours are the room for what the benchmark
did not measure.

What I would call success after three days: the value head predicts the result of unseen endgame
episodes better than material does; the audits are at the baseline's level without aids; the policy
alone holds its score against the baseline or gains. A gain of the searching agent against the
baseline within three days would be good news but is not needed to go on.

## 5. What I need from you

1. The cut and e: the average over the last 16 plies, and 512 for O and M?
2. The archive: drawn over games first, with the bookkeeping of 2.2?
3. Ending episodes at bare royals with the table's value (your R7)?
4. The pre-training target smoothed with ε = 0.1?
5. The exit test of 2.4 in place of the 40 % rule?
6. The measures of 2.1 and their tripwire?
7. 200,000 games, or 50,000?

The system is being built so that each of these is a setting. None of them holds up the work.
