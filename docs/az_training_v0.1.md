# Taikyoku Shogi AlphaZero: Training Method Proposal v0.1

2026-12-08. Companion to `docs/az_design_v0.2.md` (v0.3 once the Phase 0 decisions are written in). This is a proposal for review, not a decision.

## Summary

1. **Start from a pre-trained network, not from random weights.** The network first learns from games of the baseline player.
2. **Self-play in segments.** An episode starts from the initial position or from an archived position and is cut after a few hundred plies. A cut is a truncation with a bootstrapped value, never a draw.
3. **Endgame first.** At the start most episodes begin after the first royal has fallen, where real results are near. The mix then moves towards earlier positions.
4. **The value target is a λ-return over later search values**, anchored on the real result when the game ends inside the episode.
5. **The baseline player is the yardstick and stays out of training.** Tripwires are checked at every iteration, and a failed one stops the run.

## 1. What the evidence says

| Evidence | Source | Consequence here |
| --- | --- | --- |
| With the game result as the only value target, the value head memorised games and did not beat a constant guess on unseen games | dai shogi runs 1 to 5 | The value target differs from position to position (4.1) |
| Blending the search value into the value target was the one change clearly above the noise. The short-term value head generalised (correlation 0.84) where the result head did not (0.45) | dai shogi offline tests | The main value target is built from search values |
| Once kings were safe, games ran to the cap and taught "draw" | dai shogi runs 2 to 5 | No cap counts as a draw. Episodes are cut and bootstrapped |
| A 500-ply cap from the initial position gave almost no decisive games | dai shogi run 5 | Short episodes must start late in the game, not only at the start |
| The agent took winning captures no more often than random play, for more than 150 iterations | dai shogi capture audit | Pre-training on baseline games (2), and audits as tripwires (6) |
| Baseline against baseline: 2,480 plies on average. The first royal falls at ply 1,284 (median), its taker wins 80 % of the decided games, and the end comes 516 plies later (median) | Phase 0, section 6 | Phases are defined by the royals. Endgame episodes are a few hundred plies long |
| Royal-capture targets work (AUC 0.90). Material-change targets show no signal | Phase 0, section 3 | Royal targets are core. Material change is off |
| The baseline player beats both random players 200 to 0 | Phase 0, section 6 | The baseline is the yardstick, not the random players |
| R at size S: 5,786 evaluations per second through the server, at most 17 million moves a day, and 1,629 trained positions per second | Phase 0, section 4 | The budget of section 7 |

## 2. Stage A: pre-training on baseline games

The goal is a first network that already takes free royals and free material and does not leave its own hanging, so that the search has a prior and a value that mean something from the first self-play game.

- **Data.** About 50,000 games of the baseline player against itself. The number depends on what the CPU can produce (question 1).
- **Policy target.** Uniform over the baseline's best moves in the position.
- **Value target.** The result of the game, on at most 16 positions per game, drawn evenly over the game. A few rows per game and many games are the defence against memorising.
- **Auxiliary targets.** A royal of each side captured within 16 and within 64 plies.
- **Length.** About two GPU-hours at size S. The Phase 0 probes reached their level in 20 minutes.
- **Positions come from whole games, not from selected ones.** In the dai shogi puzzle experiments, value training on special positions made the network call every look-alike position won.

**Exit test, before any self-play.** The pre-trained network with the Gumbel search plays 200 games against the baseline. I expect about half or better, because the search adds a second ply and the root tests. A score far below half means something is broken, and self-play does not start.

## 3. Stage B: self-play in segments

### 3.1 Episodes

An episode starts from a start position. It ends when the game ends by the rules, or after H plies. At a cut, the last position gets a full search and its search value is the bootstrap value. The record says "truncated".

### 3.2 Start positions and the archive

| Phase | Definition | Start positions |
| --- | --- | --- |
| O | The initial position | The initial position itself |
| M | Both sides still have all their royals | Archive |
| E | At least one royal has fallen | Archive |

- **What goes in.** Every 32nd position of every episode, and the last position of every cut episode, with its phase, the network that played it and its search value. The first archive is made from the baseline games.
- **Chaining.** Cut positions go into the archive, and later episodes continue from them. The whole game is covered without any long episode.
- **A sliding window.** Positions older than 16 iterations leave the archive, the seed positions included.
- **Sampling.** Uniform within a phase. Positions that are over, bare royals, or a forced win at the root are skipped. For M, positions with a search value beyond ±0.9 are skipped, so that most episodes start contested.
- **No history.** An episode that starts from an SFEN has no earlier positions: occurrences are counted from one and the last-move planes are empty.

### 3.3 Phase mix and horizons

Shares are of plies, not of episodes.

| | O | M | E | Full games |
| --- | --- | --- | --- | --- |
| Stage B1: the first 30 million plies | 5 % | 25 % | 60 % | 10 % |
| Stage B2: after that | 20 % | 40 % | 30 % | 10 % |
| Horizon H in plies | 256 | 256 | 1,024 | 6,000 |

- **Full games** start from the initial position. They show what whole games of the current agent look like, and they are the only episodes in which an opening is followed by its own ending. A full game cut at 6,000 plies is truncated like any other episode. Under baseline play that would be 3.4 % of them.
- **The move from B1 to B2** is reviewed at each strength checkpoint. It can come earlier or later than 30 million plies if the tripwires or the held-out value loss say so.

### 3.4 Search

As in the design: m = 16 and n = 64 on a quarter of the moves, which are recorded, and m = 4 and n = 8 on the others. The root test of the sampled moves is on. The search aids of design 6.4 (prior boost, material in leaf values) are off.

### 3.5 What stays out of training

The baseline player takes no part in self-play. If the agent trained against it, the milestones would measure how well the agent exploits one fixed opponent.

## 4. Targets

### 4.1 Value: a λ-return over search values

For the position at ply t of an episode that ends at ply T:

```latex
\mathrm{target}(t) = (1-\lambda)\sum_{k=t+1}^{T-1} \lambda^{\,k-t-1}\, v_k \;+\; \lambda^{\,T-t-1}\, e
```

- v_k is the root search value at ply k, as three probabilities (win, draw, loss), turned to the view of the mover at ply t.
- e is the real result if the game ended in the episode. Otherwise it is the search value of the cut position.
- λ = 1 − 1/128, a horizon of about 128 plies.

What this does:

- Close to a real ending the target is almost the result. Hundreds of plies before it, the target is almost all bootstrap. Results reach early positions over many iterations through the value function, not through one shared label.
- It is the form of dai shogi's short-term value target, which generalised to unseen games.
- Every ply contributes its search value, the fast searches included. One fast search is noisy; the sum averages over many.

The value loss is applied to a quarter of the rows at the start, as dai shogi's `--value-fraction` does. The share is tuned on the gap between the value loss on trained and on unseen episodes.

### 4.2 Policy

The improved policy, rebuilt in the trainer from the stored prior of every legal move and the visits and values of the considered moves. Recorded plies only. A proven win at the root gives a one-hot target.

### 4.3 Auxiliary targets

| Target | Status | Weight |
| --- | --- | --- |
| A royal of the mover, and of the opponent, captured within 16 and within 64 plies | Core | 0.5 |
| Short-term value: the formula of 4.1 with a horizon of 16 plies | Core | 0.25 |
| Piece fate: for each occupied square, is the piece captured within 16 plies | Candidate. Decided by a held-out test on the first records | 0.1 |
| Material change over 16 and 64 plies | Off. No signal in Phase 0 | 0 |

The policy loss and the value loss have weight 1. A target whose horizon reaches beyond a cut is masked.

## 5. Replay and optimisation

- **An iteration** is one million plies of self-play, about 250,000 recorded positions, followed by 4,000 training steps at batch 256.
- **The window** is the last 16 iterations, about 4 million recorded positions. A position is then sampled about 4 times in its life.
- **Stage A positions** stay in the window for the first 16 iterations, with a share that falls linearly to zero.
- **The self-play network** is the checkpoint of the previous iteration, so the bootstrap values always come from a slightly older network.
- **Optimiser and learning rate** as in dai shogi's `train.py`, unless you see a reason to change them.

## 6. Evaluation and tripwires

**At every iteration**, on the new episodes before they are trained on:

- Value loss against the constant guess, royal AUC, policy loss.
- Royal audit: how often a free royal is taken, and how often a royal is left capturable.
- Capture audit, against the baseline player's own numbers.
- Episode statistics: share of E episodes that end by the rules, plies without a capture or promotion, repetition draws, share of cut episodes, rate of the root test.

**Twice a day**, a strength checkpoint: 200 games against the baseline player from 100 openings with both colours, 64 simulations on every move, limit 10,000 plies. All games count, and the length of the won games is reported. That is about 45 minutes of GPU time at size S.

**Once a day**, 100 games against the checkpoint of two days before.

**Tripwires.** If one fires, the run stops and is looked at. The thresholds are provisional.

| | Signal | Fires when |
| --- | --- | --- |
| T1 | Exit test of stage A | Below 40 % against the baseline |
| T2 | A royal that can be taken for free is taken | In fewer than 95 % of such positions |
| T3 | Value loss on unseen episodes | Worse than the constant guess in 5 iterations in a row |
| T4 | E episodes that end by the rules | Fewer than half the baseline's share at the same horizon |
| T5 | Median number of plies without a capture or promotion | More than twice the baseline's |
| T6 | Score against the baseline | Falls at 3 checkpoints in a row |

The milestones are those agreed in the design review: M1 against the random players, M2 more than half against the baseline, M3 at least 90 % against the baseline.

## 7. Budget

The planning figure is 12 million moves a day, 70 % of the ceiling measured in Phase 0.

| Per day, in stage B1 | Plies | Roughly |
| --- | --- | --- |
| E episodes | 7.2 million | 18,000 episodes, if they last 400 plies on average |
| M episodes | 3.0 million | 11,700 episodes |
| O episodes | 0.6 million | 2,300 episodes |
| Full games | 1.2 million | 480 games |
| Recorded positions | 3 million | 12 iterations |
| Training | | 12 × 4,000 steps, about 2 GPU-hours |
| Evaluation | | about 2.5 GPU-hours |

## 8. Held in reserve

| Option | Use it when |
| --- | --- |
| Prior boost for royal captures and winning captures, tapered to zero | T2 fires, or the capture audit is below the baseline's after 12 iterations |
| Material in leaf values | The same, and the prior boost was not enough |
| A cut after N plies without a capture or promotion, or a discount slightly below 1 in the λ-return | T5 fires |
| Bootstrap values from a fresh, lagged network in place of the stored search values | The value loss on unseen episodes rises while the policy loss falls |
| Attention, and sizes M and L | At strength checkpoints, by held-out loss on the same records |
| Adjudication and resignation | Not before M3 |
| Potential-based reward shaping with material | Not planned. Pre-training and the λ-return serve its purpose |

## 9. Open questions for the coding agent

Please push back wherever you disagree, and propose alternatives with reasons.

1. **Baseline games.** How many per hour can the CPU produce? Is 50,000 realistic, and is it enough?
2. **λ and H.** Are a horizon of 128 plies and cuts at 256 sensible with 23 evaluations per move? Should the sum run over all plies or over recorded plies only?
3. **Bootstrap source.** Are stored search values good enough, or should the trainer evaluate the bootstrap positions with a lagged network from the start?
4. **Archive.** Uniform sampling within a phase, or more weight on positions where the search value and the raw value disagree? Is it worth keeping the history for archive starts?
5. **Value rows and reuse.** How do you read dai shogi's numbers for this setup: a quarter of the rows, 4 uses per position?
6. **Cost of evaluation.** Is 200 games twice a day affordable? Is there a cheaper measure that is still honest?
7. **Endgame first.** Is 60 % too much? The agent could become good at endings that weak play reaches, and never see the endings its own play would reach.
8. **Pre-training.** Does copying a one-ply player build in a bias that self-play will not remove?
9. **Contradictions** with the dai shogi runs or with Phase 0.

## References

- Sutton, [Learning to Predict by the Methods of Temporal Differences](https://doi.org/10.1007/BF00115009), Machine Learning 3, 1988.
- Trudeau and Bowling, [Targeted Search Control in AlphaZero for Effective Policy Improvement](https://arxiv.org/abs/2302.12359), AAMAS 2023. Self-play from archived positions.
- West, Maire, Browne and Denman, [Improved reinforcement learning with curriculum](https://doi.org/10.1016/j.eswa.2020.113515), Expert Systems with Applications 158, 2020. Endgame-first curriculum.
- Pardo, Tavakoli, Levdik and Kormushev, [Time Limits in Reinforcement Learning](https://arxiv.org/abs/1712.00378), 2018. Truncation is not termination.
- Wu, [Accelerating Self-Play Learning in Go](https://arxiv.org/abs/1902.10565), 2019. Short-term value targets, playout cap randomisation.
- Danihelka, Guez, Schrittwieser and Silver, [Policy improvement by planning with Gumbel](https://openreview.net/forum?id=bERaNdoegnO), ICLR 2022.
- `jh85/daishogi`, `az/README.md`: the dai shogi training runs.
- `az/REPORT.md` in this repository: the Phase 0 report.
