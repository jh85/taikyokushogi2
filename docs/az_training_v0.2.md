# Taikyoku Shogi AlphaZero: Training Method v0.2

2026-12-09. Companion to [`az_design_v0.3.md`](az_design_v0.3.md). This is
[`az_training_v0.1.md`](az_training_v0.1.md) with the points of the review
([`az_training_review.md`](az_training_review.md)) that were accepted on 2026-12-09. It is the
method of the first run. v0.1 is kept as it was.

## Changes from v0.1

| | v0.1 | v0.2 | Where |
| --- | --- | --- | --- |
| 1 | 50,000 baseline games, two GPU-hours | 200,000 games; three short runs give the learning curve; the length is set by the held-out loss | 2 |
| 2 | Policy target of stage A: uniform over the baseline's best moves | The same mixed with the uniform distribution over all legal moves, ε = 0.1 | 2 |
| 3 | Exit test: about half against the baseline, stop below 40 % | Four matches; the test is whether the search beats its own policy | 2.1 |
| 4 | O and M episodes cut at 256 | Cut at 512 | 3.3 |
| 5 | The bootstrap value of a cut is the search value of the last position | The average of the root values of the last 16 plies and of the last position | 4.1 |
| 6 | Archive: uniform over positions within a phase | A source game or chain first, then a position of it. Bookkeeping per entry, a limit on the depth of a chain, classes of endgame starts | 3.2 |
| 7 | An archive start has no history | It keeps the ply counters and the last move, not the repetition history | 3.2 |
| 8 | Episodes run to the horizon with bare royals | A self-play episode stops when one royal a side and nothing else is left, with the exact value of the table. A training option, not a rule; not in matches | 3.1 |
| 9 | "The root search value" | Two values are stored at every ply. The λ-return starts with the value of the position (v_mix); the other one and three horizons are compared on the first records | 4.1 |
| 10 | Proven results not mentioned | A proven win or loss at the root goes into the λ-sum as an exact value | 4.1 |
| 11 | Short-term value on the rows of the value loss | The value loss on a quarter of the rows, the short-term head on all rows | 4.1, 4.3 |
| 12 | Stage A rows fade linearly over 16 iterations | No schedule: they fill the part of the window that self-play has not filled yet | 5 |
| 13 | No measure against real results outside the endgame | Three measures against real results at every iteration, with a tripwire; a drift measure | 6.1 |
| 14 | A strength checkpoint twice a day | The full match once a day; the policy alone against the baseline at every iteration | 6.2 |
| 15 | T6: the score falls at 3 checkpoints in a row | On pooled scores: more than 10 points below the best pooled score before | 6.3 |
| 16 | T2, T4, T5 against "the baseline's numbers" | Definitions, and the baseline's numbers measured with the same code before the run. T4 on a fixed class of starts. Two new tripwires, T7 and T8 | 6.3 |
| 17 | From B1 to B2 after 30 million plies | On two measures | 3.3 |
| 18 | Matches not specified | No Gumbel noise; openings after 24 plies of baseline play, both colours; the rules alone | 6.2 |
| 19 | Planning figure 12 million plies a day, endgame episodes of 400 plies | 15 million plies a day measured end to end; 12 iterations of one million plies fill a day | 7 |
| 20 | Self-play and training not ordered | One after the other on the one GPU | 5 |

**Changed after the run began** (each with its date; the text below is as agreed on 2026-12-09
except where it says so):

| Date | Change | Where |
| --- | --- | --- |
| 2026-12-09 | Two notes under the reserve table: the prior boost does not fit the cause of the T2 stop, and material in leaf values is harmful as built | 8 |
| 2026-12-09 | T2 is reported in two parts: free royals in positions the root decides by rule (a win in 1 or 3), and in positions the search decides. The tripwire is on the second part. Decided after day 1 stopped in its first iteration ([`az/REPORT_day1.md`](../az/REPORT_day1.md)); the limit there is a proposal | 6.1, 6.3 |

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
| Stage B2 | 20 % | 40 % | 30 % | 10 % |
| Horizon H in plies | 512 | 512 | 1,024 | 6,000 |

- **Full games** start from the initial position. They show what whole games of the current agent
  look like, they are the only episodes in which an opening is followed by its own ending, and
  they are the reference for the measures of 6.1 and for the classes of 3.2. A full game cut at
  6,000 plies is truncated like any other episode. Under baseline play that would be 3.6 % of
  them.
- **The move from B1 to B2** is made when two things hold at a strength checkpoint: the value head
  predicts the real result of unseen endgame episodes clearly better than material does (6.1),
  and endgame episodes end with an exact result at least as often as the baseline's from the same
  starts (T4). It is not tied to a number of plies.

### 3.4 Search

As in the design: m = 16 and n = 64 on a quarter of the moves, which are recorded with their
logits and visited moves, and m = 4 and n = 8 on the others. Both kinds store their values. The
root test of the sampled moves is on. The search aids of design 6.4 are off. They are built, so
that switching one on costs no time.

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
Free royals are counted in two parts (changed 2026-12-09): positions the root decides by rule, where
the capture is a win in 1 or in 3 and is played without the network, and positions the search
decides. Five in six are of the first kind.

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

**The policy alone against the baseline:** 200 games, one evaluation per move, about two minutes.
It is not the agent's strength, but it is a real result against the yardstick, cheap enough for
every iteration, and it separates two questions: is the policy improving, and does the search add
to it.

### 6.2 Once a day: the strength checkpoint

200 games against the baseline player, 64 simulations on every move, limit 10,000 plies. All
games count, a game without a winner as half, and the length of the won games is reported. About
45 minutes. From the third day on also 100 games against the checkpoint of two days before.

**Matches.** No Gumbel noise: the 16 moves with the highest prior, sequential halving, the
survivor. No aids and no bare-royal option: the rules alone. The openings are 100 positions after
24 plies of baseline play, each played with both colours.

At the first strength checkpoint attention and the sizes M and L are tested again on the self-play
records, by held-out loss (decision 1 on the Phase 0 report).

### 6.3 Tripwires

If one fires, the run stops and is looked at. The thresholds are provisional. "The baseline's"
numbers are measured before the run with the same code, on baseline episodes from the same
archive with the same horizons.

| | Signal | Fires when |
| --- | --- | --- |
| T1 | Exit test of stage A | A stop condition of 2.1 |
| T2 | A free royal is taken, in the positions the search decides (changed 2026-12-09; before: in all positions, below 95 %) | Proposed, not yet decided: in fewer than 90 % of such positions of an iteration, with at least 50 of them |
| T3 | Value loss on unseen episodes | Worse than the constant guess in 5 iterations in a row |
| T4 | E episodes that start within 512 plies of the first royal's fall and end with a real result | Fewer than half the baseline's share |
| T5 | Median number of plies since the last capture or promotion | More than twice the baseline's |
| T6 | Score against the baseline, pooled over two checkpoints | More than 10 points below the best pooled score before. Applied to the daily match and to the policy alone at every iteration |
| T7 | Episodes without any capture or promotion | More than twice the baseline's share, and at least 5 points more |
| T8 | AUC of the value against real results, up to 64 plies before the end | Below the material predictor's in 5 iterations in a row |

For T4 an end at the bare-royal table counts as a real result, for the agent and for the baseline
alike.

The milestones are those agreed in the design review: M1 against the random players, M2 more than
half against the baseline, M3 at least 90 % against the baseline.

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
| Prior boost for royal captures and winning captures, tapered to zero | T2 fires, or the capture audit is clearly below the agent's own numbers at the exit test after 12 iterations |
| Material in leaf values | The same, and the prior boost was not enough |
| A temperature on the root prior | The sampled root moves stay inside the prior's top 16 |
| A cut after N plies without a capture or promotion, or a discount slightly below 1 in the λ-return | T5 or T7 fires |
| Bootstrap values from a fresh, lagged network in place of the stored search values | The drift measure grows, or the value loss on unseen episodes rises while the policy loss falls |
| Play-outs by the baseline player from sampled M positions, on the CPU, which is idle during self-play | A second anchor for middle-game values, independent of the network. Not for now |
| A weight of 1 − λ^j on the rows before a cut | The value loss on rows near a cut stays high |
| Attention, and sizes M and L | At strength checkpoints, by held-out loss on the same records |

Found on day 1 (2026-12-09, [`az/REPORT_day1.md`](../az/REPORT_day1.md)), when T2 fired:

- The prior boost does not fit that cause. The prior already had the capture of the free royal
  first, with 93 to 95 %; the search passed over it because of the weight of a noisy value.
- Material in leaf values is harmful as it is built: the sum counts a side's last royal at ten
  times an ordinary one, so taking one of two royals raises the opponent's material. It needs the
  corrected sum before it can be used.
| Adjudication and resignation | Not before M3 |
| Potential-based reward shaping with material | Not planned. Pre-training and the λ-return serve its purpose |

## 9. Settled questions

The nine open questions of v0.1 are answered in the review, part 1, and the seven questions of its
part 5 were decided on 2026-12-09. What stays open is decided on records of the run:

1. Which root value and which horizon in the λ-return (4.1).
2. Piece fate as an auxiliary target (4.3).
3. The share of rows with the value loss (4.1).
4. The shares of the classes of endgame starts, once the agent's full games show their own (3.2).
5. Attention and the sizes M and L (6.2).

## References

- Sutton, [Learning to Predict by the Methods of Temporal Differences](https://doi.org/10.1007/BF00115009), Machine Learning 3, 1988.
- Trudeau and Bowling, [Targeted Search Control in AlphaZero for Effective Policy Improvement](https://arxiv.org/abs/2302.12359), AAMAS 2023. Self-play from archived positions.
- West, Maire, Browne and Denman, [Improved reinforcement learning with curriculum](https://doi.org/10.1016/j.eswa.2020.113515), Expert Systems with Applications 158, 2020. Endgame-first curriculum.
- Pardo, Tavakoli, Levdik and Kormushev, [Time Limits in Reinforcement Learning](https://arxiv.org/abs/1712.00378), 2018. Truncation is not termination.
- Wu, [Accelerating Self-Play Learning in Go](https://arxiv.org/abs/1902.10565), 2019. Short-term value targets, playout cap randomisation.
- Danihelka, Guez, Schrittwieser and Silver, [Policy improvement by planning with Gumbel](https://openreview.net/forum?id=bERaNdoegnO), ICLR 2022.
- `jh85/daishogi`, `az/README.md`: the dai shogi training runs.
- `az/REPORT.md` in this repository: the Phase 0 report.
