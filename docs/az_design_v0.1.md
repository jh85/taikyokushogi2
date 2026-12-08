# Taikyoku Shogi AlphaZero: Design Proposal v0.1

2026-12-08

This is a proposal for review, not a decision: the network inputs, the architecture, the policy and value heads, the search and the self-play system for a Taikyoku Shogi AlphaZero agent on one RTX 3090. The training method (curriculum, value targets, truncation, auxiliary targets) is a separate document that follows once this design is agreed.

## 1. Goals and constraints

The first goal is a training run that demonstrably learns: a network-plus-search player that beats the random player with the 3-ply mate checker. Strength beyond that comes later.

**The game, as measured in step 3** (`engine/REPORT.md`):

- 36×36 board, 404 piece notations per side, up to 3 royals per side.
- 282 legal moves in the initial position and about 1,400 per position on average in random play.
- Random play with the mate checker lasts about 1,000 plies (median 954 to 1,052).

**Hardware:**

- One RTX 3090 (24 GB), shared by self-play inference and training.
- 32 cores / 64 threads and 128 GB RAM.
- Rented RTX 5090s (1 to 8) are an option once the method is shown to work on the 3090.

**Lessons from the dai shogi run** (same author, 15×15 board, standard AlphaZero scheme). Once the agent had learned not to leave its king open to capture, it stopped improving. Two causes were identified:

1. Games are so long that the final result is too weak a signal for the positions that precede it by hundreds of plies.
2. Most games reached the ply limit and were labelled as draws, so the value target was almost constant.

Taikyoku shogi is worse on both counts, so the design must make four things possible from the start. Which of them to use, and how, is decided in the training document.

- Search that improves the policy with very few simulations per move (Gumbel AlphaZero).
- Self-play that starts from any position, including middle-game and endgame positions.
- A game cut off by a training limit is treated as truncated, not as a draw.
- Targets richer than the final result: short-horizon values and auxiliary predictions.

**Proposed milestones:**

1. M1: wins at least 90 % of decisive games against the plain random player with the mate checker.
2. M2: the same against the `--avoid` variant, which never leaves all its royals open to capture.
3. M3: keeps beating its own earlier checkpoints, and beats a one-ply material-greedy player with the mate checker.

## 2. Principle: the engine computes what can be computed exactly

Exact knowledge is almost free here, so the network should learn only what cannot be computed. The engine builds a full legal move list in about 20 µs and tests "can this side capture all royals" in about 100 ns. One network evaluation will cost about 1 ms of GPU time.

The dai shogi runs (`jh85/daishogi`, `az/README.md`) point the same way. Each finding below is from that README.

| Finding in dai shogi | Consequence for this design |
| --- | --- |
| With 128 simulations the search left its last royal capturable on 15 to 235 moves per game, until "the mover can take the last royal" became a proven win in the tree | Royal safety is exact at every node from the start (6.2) |
| Capture audit: the agent took winning captures about 1 % of the time, no more often than random play, and such captures got 1 % of the visits | Threats and material are network inputs (3.2, 3.3), and every legal move carries engine-computed features (5.1) |
| Search-side "training wheels" (material blended into leaf values, a prior boost for winning captures) raised the share of winning captures taken to 63 to 75 % | Exact tactical knowledge was what was missing. Here it enters as features that the network learns to weigh. The wheels stay available as search options (6.4) |
| The value head memorised games: the ~1,000 positions of a game share one result | The system must produce many short games and limit value samples per game (section 9) |
| Once kings were safe, 46 to 62 of 64 games per iteration reached the ply cap | Truncation is recorded as such, never as a draw (sections 7 and 9) |
| KataGo-style auxiliary heads were not clearly above the noise in offline tests; blending the search value into the value target was | Auxiliary heads are cheap options here, not the core of the design (5.3) |

## 3. Input encoding

A position is given to the network as 1,296 square tokens, a few engine-computed planes and a global feature vector. There are no history planes and no one-hot piece planes.

**Frame.** The position is always shown from the side to move (the "mover"). When Gote is to move, the board is rotated by 180° and the colours are swapped, as in the dai shogi encoder. There is no mirror augmentation: neither the piece set nor the initial setup is left-right symmetric.

### 3.1 Square tokens: a movement descriptor for each piece

A square holds one of 809 values: empty, or one of 404 notations for either side. Each piece is represented by a fixed feature vector generated from `taikyoku_pieces.json`, not by one of 808 planes.

| Feature group | Size | Content |
| --- | --- | --- |
| Slides | 8 × 7 | For each direction in the mover's frame, a one-hot over the slide limits that occur: 1, 2, 3, 4, 5, 7, unlimited |
| Special slides | 8 × 4 | For each direction: flying slide `~`, `~3`, range capture `#`, hook move `^` |
| Leaps | 20 | One bit for each of the 20 leap offsets that occur in the data |
| Special moves | 3 | Lion move, Free eagle multi-step move, Wooden dove |
| Status | 8 | Tier (one-hot, 5), royal, promoted, can promote |
| Owner and value | 2 | Mover or opponent; provisional piece value (section 8, item 3) |

That is about 120 features. The same block is appended for the piece it promotes to (zeros if it cannot promote). A learned linear layer maps the descriptor to the trunk width. A learned embedding per piece, initialised at zero, is added so that the network can treat a piece individually once the data allow it.

The reason is data efficiency. There are 301 kinds but only 224 distinct movement patterns, and many differ by one direction or one square. With thousands of games, a rare piece seen a few hundred times should borrow from similar pieces.

### 3.2 Square planes computed by the engine

All come from two move generations per position: the mover's legal moves, and the opponent's moves in the same position with the side to move switched. Estimated cost: about 50 µs.

| Plane | Content |
| --- | --- |
| Capture threat by the mover | Number of mover moves that capture the piece on this square, clipped at 3 |
| Capture threat by the opponent | The same for the opponent. Pieces jumped by a range capture count, the capturer's own pieces included |
| Reach of the mover, reach of the opponent | Number of moves that end on this square, clipped |
| Last move | Three planes: its start square, its end square, the squares it captured |
| Geometry | Promotion zone of each side, and the rank and file as numbers |

A 3×3 convolution stack needs 35 layers to carry information across this board. These planes hand the network the long-range tactical facts directly.

### 3.3 Global features

A vector that enters the stem as a bias and feeds the value head.

- Number of royals of each side (one-hot, 1 to 3).
- Whether the mover is in check, and whether the opponent is (the mover then has a win in 1).
- Number of occurrences of this position so far (1, 2 or 3).
- Plies since the last capture or promotion, and the ply number, both on a log scale.
- Material of each side (sum of piece values) and number of pieces.
- Hanging material of each side: the summed value of its pieces under a capture threat.
- Number of legal moves of each side, on a log scale.

"Plies left before the limit" is deliberately absent. Whether it belongs here depends on how the training document treats the limit.

## 4. Network trunk and size

The proposal is a convolutional residual trunk with a few whole-board attention layers, in four sizes, with the main run on size L. The trunk type is the least certain choice in this document, so Phase 0 compares three candidates before anything is built on it.

### 4.1 Trunk candidates

| | Trunk | For | Against |
| --- | --- | --- | --- |
| H (proposed) | Bottleneck residual blocks (1×1 down to half width, two 3×3, 1×1 up, in the style of KataGo's nested-bottleneck nets), with a self-attention layer over all 1,296 squares after every fourth block. Attention uses a reduced inner width and a learned bias indexed by the offset between the two squares | Convolutions learn local shape cheaply and with little data. Attention connects any two squares in one step, which suits pieces that act along whole lines | Attention over 1,296 tokens is heavy in training memory. To be measured |
| T | Transformer over the 1,296 square tokens: the dai shogi network (`az/model.py`) at this board size | The code exists and attention is global from the first layer | Attention cost grows with the square of the token count: 33 times the dai shogi cost per layer. No locality prior, with far less data than Lc0 had. The Lc0 team reports that the position encoding inside attention decides how well such a network works |
| R | Residual blocks only, with KataGo's global-pooling bias | Fastest and simplest | Sees across the board only through the engine planes of 3.2 |

### 4.2 Size ladder for candidate H

Costs are counted in multiply-adds per evaluation. The speeds are estimates and Phase 0 replaces them with measurements. They assume about 10¹³ multiply-adds per second in fp16 on the 3090, which could be off by a factor of two either way. For comparison, the dai shogi transformer (256 × 6 on 225 squares, about 1.2 × 10⁹ multiply-adds) measured 5,600 to 6,600 evaluations per second on the GB10.

| Size | Width | Blocks | Attention layers | Parameters | Multiply-adds | Evaluations/s (est.) | Full games/day (est.) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S | 128 | 8 | 2 | 1 M | 1.6 × 10⁹ | 6,000 | 19,000 |
| M | 192 | 12 | 3 | 3 M | 4.6 × 10⁹ | 2,200 | 7,000 |
| L | 256 | 16 | 4 | 7 M | 10 × 10⁹ | 1,000 | 3,200 |
| XL | 384 | 20 | 5 | 18 M | 26 × 10⁹ | 400 | 1,300 |

"Full games per day" assumes 16 simulations per move, 1,000 plies per game, and 60 % of the GPU on self-play. Games started from archived middle-game and endgame positions are shorter, so the real count would be higher.

### 4.3 Which size

- **The 3090's limit is throughput, not memory.** All four sizes should fit in 24 GB for training. What differs is how many games a day they produce.
- **Bring-up and experiments on S.** An experimental arm then takes hours, not days. Every dai shogi failure was in the training scheme, not in network capacity, and the scheme is what must be iterated on first.
- **Main run on L.** It is the largest size at which one 3090 still produces a few thousand full-length games a day.
- **XL on rented GPUs only.**
- **Growing is cheap.** The input and output formats do not depend on the size, and positions are rebuilt from game records. A larger network can be trained on the existing records and take over when its loss catches up, as KataGo did.

Normalisation and activation are left to the implementer: BatchNorm folded into the convolutions at inference, or RMSNorm as in the dai shogi network, whichever benchmarks better.

## 5. Output heads

### 5.1 Policy: a scorer of the legal move list

The network does not output a fixed grid of moves. It scores each move of the engine's legal move list, so an illegal move cannot get probability and the output has about 1,400 entries, not millions.

For a move m of the piece on square f that ends on square t, captures the pieces on the squares X(m), and has promotion flag p:

```latex
\mathrm{logit}(m) = q(f)\cdot k(t) \;+\; p\; q_p(f)\cdot k_p(t) \;+\; \sum_{x \in X(m)} q_c(f)\cdot k_c(x) \;+\; w\cdot\phi(m)
```

Here q, k, q_p, k_p, q_c and k_c are linear projections of the trunk's vector at a square (64 to 128 dimensions), and φ(m) is a short vector of move features computed by the engine:

- Value of the enemy pieces captured, and value of the mover's own pieces captured (a range capture removes both).
- Value of the moving piece, and the value it gains by promoting.
- The opponent's reach on t and the mover's reach on t: is the destination attacked, and is it supported.
- The opponent's capture threat on f: does the move rescue the piece.
- Flags: gives check, captures a royal, is a pass, number of landings.

Reasons for this form:

- **It covers every move without special cases.** Under spec 7.5 two moves are the same when they lead to the same position, so (f, t, X, p) identifies a move. That includes lion and Free eagle moves, capture without moving (f = t, X not empty), the pass (f = t, X empty), hook moves and range captures.
- **It is small.** A from-to grid with a promotion copy would have 1,296 × 1,296 × 2 = 3.4 million logits per position, about 30 times the dai shogi head's 115,650.
- **It gives material a short path into the prior.** The dai shogi agent gave winning captures 1 % of its visits. With φ(m), "takes a valuable piece on an unattacked square" is close to a linear function of the inputs.

The policy target is a distribution over the same list. The order of the list depends only on the position, so a target is stored as (index, probability) pairs.

### 5.2 Value

Three logits for win, draw and loss from the mover's view, as in the dai shogi network. The scalar value used by the search is P(win) − P(loss). The head reads the mean and the maximum of the trunk over the board, the trunk vectors at the squares of each side's royals, and the global features of 3.3.

### 5.3 Auxiliary heads (training only)

The heads of `daishogi/az/model.py` carry over: short-term value at several horizons, material change over the next H plies, piece fate per square, opponent reply, and soft policy. The search never reads them. Which to train, and with what weight, belongs to the training document. In the dai shogi offline tests none of them lifted the value head clearly above the noise, so the design does not depend on them.

## 6. Search

The search is Gumbel AlphaZero with 16 to 64 simulations per move, with exact knowledge of endings and royal safety built into the tree.

### 6.1 Gumbel AlphaZero in place of PUCT

- **Root.** Sample m actions without replacement by adding Gumbel noise to the prior logits (proposed m = 16). Spend n simulations on them by sequential halving (n = 16 to 64). Play the survivor.
- **Policy target.** The improved policy built from the completed Q-values, not the visit counts.
- **Interior nodes.** The deterministic selection rule of the paper. No Dirichlet noise and no first-play-urgency constant.

The reason is the budget. A position has about 1,400 legal moves and the budget is tens of simulations, not hundreds. Visit-count targets are not guaranteed to improve the policy in that regime, and the Gumbel method was designed for it. The dai shogi runs used 128 PUCT simulations for each recorded move.

One caution: the improvement guarantee assumes correct action values. With an untrained value head the search is only as good as its exact knowledge, which is why 6.2 and the training method matter more than the search rule.

### 6.2 Exact knowledge in the tree

| Where | What | Cost |
| --- | --- | --- |
| Every node | Endings by the rules: all royals captured, the fourth occurrence of a position with its three outcomes, no legal move. Occurrences are counted exactly over the game history and the search path | Negligible |
| Every new node | If the mover can capture all of the opponent's royals (`canCaptureAllRoyals`), the node is a proven win and is not sent to the network | About 100 ns |
| Every new node | Each legal move is tested by make, `canCaptureAllRoyals`, unmake. A move that leaves all of the mover's royals capturable is a proven loss: it gets no prior, no target share and is never played, unless every move loses | About 0.3 ms per node (estimate) |
| Root | `findWinIn1`, then `findWinIn3`. A win found is played at once with a one-hot target, unless it would complete a fourth occurrence | 0.13 to 0.31 ms |
| Leaves with one royal each and nothing else | The value comes from the bare-royal table (`bare_royals.tkbr`) | A lookup |

The dai shogi search scored the first recurrence of a position inside the tree as a draw, and its first run then drifted into repetition shuffles. Here only a real fourth occurrence ends a line.

### 6.3 Batching

Many games run in parallel (256 to 1,024), and each contributes its pending leaves to one GPU batch. Sequential halving batches naturally: the first phase evaluates all m sampled root children at once. No virtual loss is needed. The tree is not reused between moves at first, because the root sample is redrawn at every move.

### 6.4 Options kept for the training method

All are off by default, and the training document decides which to use.

- Playout cap randomisation: most moves get a small unrecorded search, a random share get the full search and are recorded.
- The dai shogi training wheels: material blended into leaf values, and a prior boost for winning captures, with a taper schedule.
- A temperature on the root prior, and sampling of the move from the improved policy instead of playing the survivor.

## 7. System

The system keeps the structure of `daishogi/az`, which was itself ported from chushogi: C++ self-play workers, a Python GPU server, game records on disk, a PyTorch trainer and a loop script. The encoder, the network, the search and the wire format are new.

### 7.1 Data flow

1. A C++ worker runs many games. For each position to evaluate, it builds the request of section 3 and the legal move list with its features.
2. The GPU server batches requests from all workers, runs the network in half precision, and returns one logit per legal move plus the value.
3. The worker completes the search, plays the move and appends the ply to the game record.
4. The trainer rebuilds positions by replaying records through a C++ extension, which also derives the auxiliary labels.
5. The loop alternates self-play and training, and the server reloads the checkpoint when it changes.

### 7.2 Wire format

| Part | Content | Size at 1,400 moves |
| --- | --- | --- |
| Request: board | 1,296 piece ids (16 bits), the engine planes packed, the global vector | About 3 KB |
| Request: moves | Per move: f, t, promotion flag, the features φ. Captured squares as one pooled list | About 10 KB |
| Reply | One fp16 logit per move, three value logits | About 3 KB |

At 3,000 evaluations per second this is about 50 MB/s on loopback. The dai shogi request is 3,179 bytes. If TCP becomes the bottleneck, shared memory is the fallback. The server pads move lists to the longest in the batch.

### 7.3 Game records

A record is the start position, the moves and the search data for each ply. No planes are stored: the engine replays 50,000 plies in under a second.

- **Per game:** start SFEN and start type (initial position or an archive id), network id, search settings, end reason, final SFEN. A game stopped by a training limit is recorded as truncated, which is distinct from every kind of draw.
- **Per ply:** the move as an index and as its canonical string, the number of legal moves, and the kind of search (full or fast).
- **Per recorded ply:** the raw network value, the root search value, the improved policy as its top 64 (index, probability) pairs, and the visits and Q-value of every considered action.

### 7.4 Reuse from daishogi/az

| Port with small changes | Rewrite |
| --- | --- |
| `run_loop.py`, `selfplay_pool.py`, `eval_server.py`, `inference_batcher.py`, `buffer.py`, `train.py`, `optimizers.py` | Encoder (section 3) in C++ and Python |
| `heldout_loss.py`, `eval_match.py`, `checkpoint_tournament.py`, `run_status.py` | Network and heads (sections 4 and 5) |
| The capture audit, once piece values exist | Search (section 6), wire format and records |

### 7.5 Evaluation and tests

- **Matches** against the engine's random players (plain, with `--avoid`) and between checkpoints, from a fixed set of varied openings, reporting the score with a confidence interval and the end reasons.
- **Held-out loss** on games the network has not trained on, against the constant-guess baseline, as in dai shogi.
- **Tests** in the style of `daishogi/tests/az`: the C++ and Python encoders agree; a position and its rotated twin give the same request; records replay to the same ending; value perspective; proven wins and royal-safe lists; the move scorer's indices; Gumbel search takes a royal in one move for both sides.

## 8. Phase 0: measure before building self-play

Phase 0 replaces the estimates of this document with measurements and settles the trunk, using only the engine, the random players and supervised training. It needs no search and no self-play loop.

1. **Encoder.** Implement section 3 and the move features of 5.1 in C++ with a Python binding and its tests. Report the cost per position. The target is under 100 µs.
2. **Statistics from random-play records.** Distribution and maximum of the number of legal moves, captured squares per move, and request size. These size the buffers.
3. **Piece values.** No value table exists for this game. Fit one from random-play games by regressing the result on the material difference, and compare it with a compressed empty-board mobility count. Raw mobility alone will not do: it rates the Hook mover at 1,295 squares and the Free king at 139. The table is provisional and is refitted on self-play games later.
4. **Speed.** For trunks H, T and R at sizes S, M and L: evaluations per second in fp16 at batch 64 to 1,024 (eager, `torch.compile`, and TensorRT if practical), and training positions per second and peak memory at batch 128 and 256.
5. **Probe tasks.** Train size S of each trunk for equal GPU time on labels that random play provides, and score on unseen games:
   - Value: the winner of a decisive game, from positions in its last 100 plies.
   - Tactics: does the mover have a win in 3? The labels are exact (`findWinIn3`) and the positions are balanced. This tests long-range reasoning.
   - Policy: on positions with a win in 3, is the winning move in the head's top 1 and top 16? Sixteen matters because the search samples 16 moves.
   - Material: the change in material balance over the next 64 plies.
6. **Ablation.** Repeat the probes for the proposed trunk without the engine planes of 3.2 and without the move features φ. If they do not help, they go.
7. **Deliverable.** A table of the measurements, a recommendation for the trunk and for the main-run size, and the projected games per day at 16 and 32 simulations.

## 9. What the training method will need from this design

The training method is not decided here. These are the capabilities it is expected to ask for, so the system should not rule any of them out.

- **Starts from any position.** Self-play from any SFEN, and an archive of positions from earlier games with their ply, value and search disagreement, for middle-game and endgame starts.
- **Truncation and bootstrapping.** Truncated games are flagged. The raw value and the search value are stored at every recorded ply, so n-step and λ-return targets can be built offline, also from a lagged network.
- **Limits on value samples per game.** The policy loss uses every recorded row, while the value loss uses a bounded number of rows per game, as dai shogi's `--value-fraction` does.
- **Supervised pre-training.** The network can be trained on random-play games (winner, material, win in 3) before any self-play, with the Phase 0 probe code.
- **Adjudication with an audit share.** Clearly decided games may be stopped early, with a random share always played out to measure the error.
- **Exact tables as tools.** The bare-royal table is used like a tablebase: a source of exact values in search and in labels, never a rule.

## 10. Open questions for the coding agent

Please push back wherever you disagree, and propose alternatives with reasons. Nothing beyond Phase 0 should be implemented until the design is agreed.

1. **Trunk bake-off.** Are H, T and R the right candidates? Would you drop one or add one?
2. **Attention at 1,296 tokens.** Is a reduced-width attention layer with an offset-indexed bias practical with PyTorch's fused attention, in speed and in training memory?
3. **Move scorer.** Do you see a problem with the wire format, the padding, or the claim that (f, t, X, p) identifies a move? Is the number of legal moves bounded in practice?
4. **Royal-safe move lists.** What does the make, test, unmake pass really cost per node? Is there a cheaper exact method?
5. **A "defended" plane.** Can the generator cheaply report squares a side could recapture on, that is, reach onto its own pieces?
6. **Reuse.** Which parts of `daishogi/az` port as they are, and which would you rewrite? Is TCP adequate at about 15 KB per request?
7. **Inference runtime.** Eager fp16, `torch.compile` or TensorRT on the 3090? On the GB10, `torch.compile` was slower.
8. **Gumbel details.** Values of m and n, repetition inside the tree, and whether proofs deeper than win in 1 in the tree and win in 3 at the root are worth their cost.
9. **Contradictions.** Does anything here conflict with what the dai shogi runs showed, or with the engine as it is?

### References

- Danihelka, Guez, Schrittwieser and Silver, [Policy improvement by planning with Gumbel](https://openreview.net/forum?id=bERaNdoegnO), ICLR 2022.
- Wu, [Accelerating Self-Play Learning in Go](https://arxiv.org/abs/1902.10565), 2019. Auxiliary targets, playout cap randomisation, global pooling, growing the network on the same data.
- KataGo [release notes](https://github.com/lightvector/KataGo/releases?page=2): the nested residual bottleneck architecture (b18c384nbt).
- Monroe and the Leela Chess Zero team, [Mastering Chess with a Transformer Model](https://arxiv.org/abs/2409.12272), 2024. Square tokens, a source-destination policy head, and the role of the position encoding in attention.
- Trudeau and Bowling, [Targeted Search Control in AlphaZero for Effective Policy Improvement](https://arxiv.org/abs/2302.12359), AAMAS 2023. Self-play from archived positions.
- `jh85/daishogi`, `az/README.md`: the dai shogi training runs and experiments.
- `jh85/taikyokushogi2`, `engine/REPORT.md` and `engine/src/taikyoku.h`: the engine's measurements and API.
