# Taikyoku Shogi AlphaZero: Design v0.3

2026-12-08

This is the design of the Taikyoku Shogi AlphaZero agent: the network inputs, the architecture, the policy and value heads, the search and the self-play system, on one RTX 3090. It is v0.2 with the decisions taken after Phase 0, and with the numbers measured in Phase 0 in place of the estimates. This copy in the repository is the master. [`az_design_v0.2.md`](az_design_v0.2.md), [`az_design_v0.1.md`](az_design_v0.1.md) and [`az_design_review.md`](az_design_review.md) are kept for history. The measurements cited here are in [`../az/REPORT.md`](../az/REPORT.md) (Phase 0), `az/data/`, the review and `az/measure/results/`.

The training method (curriculum, value targets, the training horizon, weights of the targets) is a separate document: [`az_training_v0.1.md`](az_training_v0.1.md) is a proposal under review. The parts of the system that do not depend on it are built now (section 7). No training run starts before the training method is agreed.

## Changes from v0.2

1. **Trunk: R at size S.** Attention stays in the code, switched off, and is tested again on self-play records at the first strength checkpoint, together with sizes M and L. The transformer T is dropped (4.1, 4.3).
2. **No offset bias** if attention comes back (4.1).
3. **The engine planes and the move features φ(m) stay**, on the evidence of Phase 0 (3.2, 5.1).
4. **The root test of the sampled moves stays**, and its rate is reported in self-play (6.2).
5. **Material-change targets are off** (weight 0); the code is kept. The royal targets are core. What replaces the material targets is decided in the training document (5.3).
6. **No compiled trunk in the first run.** When it is used, the server pads its batches to a few fixed sizes (4.3, 7.1).
7. **Measured numbers replace estimates:** the cost of the encoder (2, 3.2), the network and server speeds and the projection (4.2), the request and reply sizes (7.2), the cost and rate of the root test (6.2).
8. **Phase 0 is done.** Section 8 says what it was and what it found.
9. **A known limit, not fixed now:** the encoder takes 513 µs per position and scales 7 times on 32 threads. It becomes the limit once the trunk is compiled (10).

## Changes from v0.1 (in v0.2)

1. **Two royals.** Each side starts with two royals. The exact royal safety of v0.1 sees only the capture of all royals, which is rare. v0.2 adds exact facts about single royals as inputs, move features, a piece value and a training target. They are features, not proofs (1, 3.3, 5.1, 5.3).
2. **A baseline player** that knows material and single royals, built on the engine alone, comes before any network. Engine knowledge enters the agent in three ways with three lifetimes (section 2).
3. **Milestones** count all games and are measured against the baseline player (section 1).
4. **Two limits:** the rule-level limit of 10,000 plies, and a lower training horizon where a game is truncated (section 1).
5. **Policy head:** returning moves have their own term and no start square; the move list is sorted in the mover's frame and sent as a ragged list; plane-derived move features are gathered on the server; a small MLP on the move features; an exchange feature and two royal features per move (5.1).
6. **Inputs:** cheapest attacker and cheapest defender of each square, a "defended" report from the generator, per-royal features; "the opponent is in check" is dropped (3.2, 3.3).
7. **Search:** m = 16 and n = 64 on recorded moves, m = 4 and n = 8 on the others; the prior of every legal move is stored and the policy target is rebuilt in the trainer; two corrections to the royal-safety rule; a root test of the sampled moves; 64 to 256 games in parallel (section 6).
8. **Short-horizon targets are core**, not optional (5.3).
9. **Sizes:** the estimates of v0.1 are replaced by measurements. The first run is on size S, and growing is decided by data (section 4).
10. **System:** one production encoder in C++, binary records, value triples, a network id per ply, a guard against more than one visible GPU (section 7).
11. **Piece values** come from mobility measured in real positions, then from baseline games, then from self-play. No regression on random games (8, step 1).

## 1. Goals and constraints

The first goal is a training run that demonstrably learns. Strength beyond the milestones comes later.

**The game, as measured** (`engine/REPORT.md`, `az/measure/results/engine.md`):

- 36×36 board, 404 piece notations per side.
- Each side starts with two royals, the King and the Crown prince, and can make a third by promoting the Drunk elephant. The game is won by capturing all of them.
- 282 legal moves in the initial position. In random play: 1,430 on average, at most 2,431 in 99 % of the positions, 4,040 at most in 21.7 million positions.
- Random play with the mate checker lasts about 1,000 plies. That is the waiting time for the first royal capture: a royal can be captured in a quarter of all positions and the random players do not take it. The side that captures the first royal wins 99.3 % of the decided games, on average 11.6 plies later.

**Hardware:**

- One RTX 3090 (24 GB), shared by self-play inference and training. The machine has two, but both under load trip a fuse. Every script that touches CUDA refuses to start if more than one GPU is visible.
- 32 cores / 64 threads and 128 GB RAM.
- Rented RTX 5090s (1 to 8) are an option once the method is shown to work on the 3090.

**Lessons from the dai shogi run** (same author, 15×15 board, standard AlphaZero scheme). Once the agent had learned not to leave its king open to capture, it stopped improving. Two causes were identified:

1. Games are so long that the final result is too weak a signal for the positions that precede it by hundreds of plies.
2. Most games reached the ply limit and were labelled as draws, so the value target was almost constant.

Taikyoku shogi is worse on both counts, and it adds a third: the dai shogi lesson about the last royal does not carry over as it stands, because here the first royal decides. So the design provides, from the start:

- Search that improves the policy with few simulations per move (Gumbel AlphaZero).
- Self-play that starts from any position, including middle-game and endgame positions.
- A game cut off by the training horizon is treated as truncated, not as a draw.
- Short-horizon targets as part of the first network.
- Exact engine knowledge about material and about every single royal.

**Two limits.**

| Limit | Value | A game that reaches it | Used in |
| --- | --- | --- | --- |
| Rule-level limit | 10,000 plies (engine default) | ends without a winner; `trainingValue` gives 0 (decision R8) | matches, strength tests, any game played to the end |
| Training horizon | lower; set in the training document | is flagged as truncated, is never passed through `trainingValue`, and gets a bootstrapped value target | self-play for training |

**Milestones.** All games count, not only the decided ones. Each report states the limit and the length of the won games. Matches and strength tests always search with the network alone.

1. M1: wins at least 90 % of all games against each of the two random players (with the mate checker, plain and `--avoid`). A sanity check, no more: these players neither take a free royal nor guard one.
2. M2: wins more than half of all games against the baseline player (section 2).
3. M3: wins at least 90 % against the baseline player, and gains steadily against its own earlier checkpoints.

## 2. Principle: the engine computes what can be computed exactly

Exact knowledge is almost free here, so the network should learn only what cannot be computed. The engine builds a full legal move list in about 27 µs. One network evaluation costs 0.17 ms of GPU time for R at size S and 0.86 ms for H at size L, through the server (section 4). Everything the design asks of the engine per evaluated position costs about 0.7 ms of one core: 0.51 ms for the encoder, measured, and about 0.2 ms for the royal-safety pass.

The dai shogi runs (`jh85/daishogi`, `az/README.md`) point the same way. Each finding below is from that README.

| Finding in dai shogi | Consequence for this design |
| --- | --- |
| With 128 simulations the search left its last royal capturable on 15 to 235 moves per game, until "the mover can take the last royal" became a proven win in the tree | The capture of all royals is exact at every node (6.2). For single royals, see below |
| Capture audit: the agent took winning captures about 1 % of the time, no more often than random play, and such captures got 1 % of the visits | Threats and material are network inputs (3.2, 3.3), and every legal move carries engine-computed features (5.1) |
| Search-side "training wheels" (material blended into leaf values, a prior boost for winning captures after an exchange search) raised the share of winning captures taken to 63 to 75 % | Exact tactical knowledge was what was missing. Here it enters as features that the network learns to weigh, and as a tapered prior boost (6.4) |
| The value head memorised games: the ~1,000 positions of a game share one result | Short-horizon targets are core (5.3). The system produces many short games and limits value samples per game (section 9) |
| Once kings were safe, 46 to 62 of 64 games per iteration reached the ply cap | Truncation is recorded as such, never as a draw (sections 1, 7 and 9) |
| The short-term value head generalised to unseen games (correlation 0.84) where the main value head did not (0.45); blending the search value into the value target was the one change that lifted the value head above the noise | Targets that differ from position to position are learnable where the final result is not (5.3) |

**Single royals.** The rules, the engine's `canCaptureAllRoyals` and "check" speak of all royals. With two royals a side that is almost never true: in random play the side to move is in check in 0.10 % of the positions and can capture one royal in 25 %. The design therefore treats a single royal as the most valuable piece, exactly but without proofs:

- inputs and move features say, for every royal, whether it can be captured now and after each move (3.3, 5.1);
- the piece table gives a royal a value, and a larger one to the last royal (8, step 1);
- a training target says whether a royal of each side is captured within H plies (5.3).

Losing one of two royals is not a loss and is sometimes right, so none of this prunes a move.

**The baseline player.** A player built on the engine alone: one ply, with the mate checker. It takes a royal if it can, otherwise plays the move with the best simple exchange result, does not leave a royal or a valuable piece capturable, and chooses at random among the rest. It is the opponent of milestones M2 and M3, the source of the first meaningful games, and the measure of what the exact features are worth.

As built (`az/src/players.h`, `az/data/baseline_games.md`), it wins 200 of 200 games against each random player. Against itself, in 1,000 games: 2,480 plies on average, 2 % of the games at the limit of 10,000 plies, the first royal captured at ply 1,284 (median), and its taker wins 80 % of the decided games.

**Three lifetimes of engine knowledge.**

| Knowledge | Where it enters | Lifetime |
| --- | --- | --- |
| Exact engine features: threats, captures, per-royal attacks, proven results | Network inputs, move features, the tree (3, 5.1, 6.2) | Permanent |
| Games of the baseline player | Supervised pre-training of the network | At the start only |
| A prior boost for moves the engine can name | The self-play search (6.4) | Tapered to zero |

Matches and strength tests always search with the network alone. Every game record says which aids were on and at what strength (7.3).

## 3. Input encoding

A position is given to the network as 1,296 square tokens, a few engine-computed planes and a global feature vector. There are no history planes and no one-hot piece planes.

**Frame.** The position is always shown from the side to move (the "mover"). When Gote is to move, the board is rotated by 180° and the colours are swapped, as in the dai shogi encoder. There is no mirror augmentation: neither the piece set nor the initial setup is left-right symmetric.

### 3.1 Square tokens: a movement descriptor for each piece

A square holds one of 809 values: empty, or one of 404 notations for either side. Each piece is represented by a fixed feature vector generated from `taikyoku_pieces.json`, not by one of 808 planes.

| Feature group | Size | Content |
| --- | --- | --- |
| Slides | 8 × 7 | For each direction in the mover's frame, a one-hot over the slide limits that occur: 1, 2, 3, 4, 5, 7, unlimited |
| Special slides | 8 × 4 | For each direction: flying slide `~`, `~3`, range capture `#`, hook move `^` |
| Leaps | 20 | One bit for each of the 20 leap offsets that occur in the data (the set is closed under the 180° turn) |
| Special moves | 3 | Lion move, Free eagle multi-step move, Wooden dove |
| Status | 8 | Tier (one-hot, 5), royal, promoted, can promote |
| Owner and value | 2 | Mover or opponent; piece value |

As built that is 119 features without the last row. The same block is appended for the piece it promotes to (zeros if it cannot promote), and an owner flag: 239 numbers per token. The piece value is a plane (3.2), because the value of a royal depends on the position. A learned linear layer maps the descriptor to the trunk width. A learned embedding per piece, initialised at zero, is added so that the network can treat a piece individually once the data allow it.

The reason is data efficiency. There are 301 kinds but only 224 distinct movement patterns, and many differ by one direction or one square. With thousands of games, a rare piece seen a few hundred times should borrow from similar pieces.

- **One source.** The descriptor table is computed at start-up from the engine's own piece tables (`descriptorTable` in `az/src/encode.h`), so there is no second copy to keep up to date. It travels in the checkpoint with the value table.
- **Piece values.** The value table is provisional and will be refitted (8, step 1). It travels in the checkpoint, so a network is always fed the values it was trained with. A royal has a value, and the last royal of a side a larger one, so the value of a royal token depends on how many royals its side has.

### 3.2 Square planes computed by the engine

All come from two move generations per position: the mover's legal moves, and the opponent's moves in the same position with the side to move switched. Measured cost of the two lists and the count planes: 59 µs in random play, 82 µs with all 804 pieces on the board. The whole encoder as built (planes, defences, global features, the sorted move list with its per-move royal tests) takes 513 µs per position on one thread.

As built there are 14 planes of one byte per square: the ten engine planes of the table below (threat, cheapest attacker, reach, defence count and cheapest defender, each for both sides), the three planes of the last move, and the piece value. The geometry planes are added by the network's stem and do not travel.

**Phase 0:** without the ten engine planes a winning move in 3 is the network's first choice in 80 % of the positions instead of 86 to 88 %, in both trunks, and more training does not close the gap. They cost nothing on the GPU. They stay.

| Plane | Content |
| --- | --- |
| Capture threat by the mover | Number of mover moves that capture the piece on this square. Pieces jumped by a range capture count, the capturer's own pieces included |
| Capture threat by the opponent | The same for the opponent |
| Cheapest attacker, for each side | The value of the least valuable piece of that side with a move that captures the piece on this square. A count does not say whether a Pawn or a Lion attacks |
| Reach of the mover, reach of the opponent | Number of moves that end on this square |
| Defended, for each side | Number of that side's pieces that could capture on this square, for squares that hold a piece of that side, and the value of the cheapest of them. See below |
| Last move | Three planes: its start square, its end square, the squares it captured. Empty when the game starts from an archived position; the network sees that case in training |
| Geometry | Promotion zone of each side, and the rank and file as numbers |

**"Defended", and its limits.** The generator reports, for every slide, leap or jump that ends on a friendly piece, that square. The plane is built from these reports. It is defined as "this piece could capture here if an enemy piece of the lowest tier stood here", and it is not exact in three ways:

- A range capture depends on the tier of what stands on the square and of what is jumped. After a capture, the piece on the square is not the piece that stands there now.
- No x-rays: a piece behind the first defender does not count, and a capture can open a line.
- As a yes/no fact it says little: 96 % of a side's pieces are defended in every kind of position measured. Hence a count and the cheapest defender.

A 3×3 convolution stack needs 35 layers to carry information across this board. These planes hand the network the long-range tactical facts directly.

### 3.3 Global features

A vector that enters the stem as a bias and feeds the value head. As built it has 26 numbers.

- Number of royals of each side (one-hot, 1 to 3).
- For each side, the number of its royals that can be captured as the position stands.
- Whether the mover is in check (all its royals can be captured by one move).
- Number of occurrences of this position so far (1, 2 or 3).
- Plies since the last capture or promotion, and the ply number, both on a log scale.
- Material of each side (sum of piece values) and number of pieces.
- Hanging material of each side: the summed value of its pieces under a capture threat.
- Number of legal moves of each side, on a log scale.

"The opponent is in check" is not an input: such a node is a proven win (6.2) and never reaches the network. "Plies left before the training horizon" is deliberately absent; whether it belongs here depends on how the training document treats the horizon.

## 4. Network trunk and size

**Decision after Phase 0: R at size S.** One trunk class covers the three candidates that Phase 0 compared, and attention remains a parameter of it.

### 4.1 Trunk candidates

| | Trunk | For | Against |
| --- | --- | --- | --- |
| R | Bottleneck residual blocks (1×1 down to half width, two 3×3, 1×1 up), with KataGo's global-pooling bias | Fastest and simplest. With the planes of 3.2, one-move tactics are already in the input | Sees across the board only through the engine planes |
| H | R with a self-attention layer over all 1,296 squares after every k-th block (k = 4). The attention has a reduced inner width | Convolutions learn local shape cheaply and with little data. Attention connects any two squares in one step, which suits pieces that act along whole lines | 25 % of the throughput at size L |
| T | Transformer over the 1,296 square tokens: the dai shogi block (`az/model.py`) at this board size | The block exists, attention is global from the first layer, and its cost is no obstacle: 256 × 6 evaluates about 2,050 positions per second, as fast as H at size L | No locality prior, with far less data than Lc0 had. The Lc0 team reports that the position encoding inside attention decides how well such a network works |

R and H are the same code with the parameter "attention after every k blocks" (0 gives R). Three forms of position information in the attention are compared by the tactics probe: a learned bias indexed by the offset between the two squares, a learned position embedding added to the queries and keys only, and no attention at all.

A fourth candidate is tested only if H beats R: pooling along lines. Every square receives the mean and the maximum of the features on its rank, its file and its two diagonals. It costs about as much as a 1×1 convolution and has no term in the square of the board size. H did not beat R in Phase 0, so it was not tested.

**Phase 0 result** (size S, 20 minutes of training each on the same files, scored on unseen games; `az/data/probes.md`):

| Trunk | Trained positions per second | Win in 3: AUC | A winning move on top | A best move of the baseline on top (at most 4 best) | A royal of the mover captured within 16 plies: AUC |
| --- | --- | --- | --- | --- | --- |
| R | 1,629 | 0.972 | 86.2 % | 79.6 % | 0.904 |
| H, offset bias | 898 | 0.976 | 88.2 % | 78.6 % | 0.909 |
| H, position embedding | 1,214 | 0.972 | 87.6 % | 79.1 % | 0.910 |
| H, no position information | 1,232 | 0.973 | 87.4 % | 79.4 % | 0.909 |
| T | 804 | 0.959 | 72.0 % | 76.9 % | 0.874 |

Two runs of the same network with the same seed differed by 2.4 points in the fourth column, so R and the three forms of H cannot be told apart, and R is 1.4 to 1.7 times as fast.

- **R is the trunk of the first run.**
- **T is dropped.**
- **Attention stays in the code, switched off.** It is tested again on self-play records at the first strength checkpoint, in the comparison that decides between S, M and L. The probes of Phase 0 ask for tactics that the engine planes already show, so they may understate what attention adds; that test must not repeat this.
- **No offset bias** if attention comes back. It shows no gain and costs a quarter of the training speed and 1.4 GiB. The position embedding on queries and keys, or no position information, are the forms to test.
- **Starting with R does not close the door.** An attention layer starts with zero output. A trained R network whose weights are copied to their places in an H network gives the same outputs exactly (checked on the R network of Phase 0), so attention can be added to a trained network and trained on.

### 4.2 Sizes and speed, measured

**Trunk layers alone.** Layers with random weights on the 3090, trunk only (no stem, no heads), eager mode, `channels_last`, inference in fp16 at batch 256 (`az/measure/results/gpu_ops.md`). Evaluations per second:

| Size | Width | Blocks | Attention layers | Parameters | No attention (R) | Attention | Attention with offset bias | Training at batch 256, positions per second | Training, peak memory |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S | 128 | 8 | 2 | 1 M | 12,882 | 7,888 | 5,891 | 1,333 to 2,165 | 4.3 to 7.4 GiB |
| M | 192 | 12 | 3 | 3 M | 4,568 | 3,251 | 2,638 | 641 to 916 | 9.0 to 11.9 GiB |
| L | 256 | 16 | 4 | 7 M | 2,549 | 1,902 | 1,610 | 404 to 544 | 15.3 to 18.0 GiB |
| XL | 384 | 20 | 5 | 18 M | 1,066 | 808 | 760 | out of memory | (14.2 to 15.4 GiB at batch 128) |

The ranges in the training columns are with and without the offset bias.

- The offset bias costs 15 % of the speed at size L and 25 % at size S, and 2.7 GiB of training memory at size L.
- Attention is not the heavy part of training memory: at size L the convolutions need 13.0 GiB, the four attention layers 2.3 GiB without the bias.
- `torch.compile` gains 28 % at size L (2,438 against 1,902).
- Batch size hardly matters between 64 and 1,024.
- XL does not fit in 24 GB for training at batch 256. At batch 128 it needs 14.2 to 15.4 GiB. L at batch 128 needs 7.7 to 9.1 GiB.

**The whole network** (stem, trunk, value and short-horizon heads, the move scorer with φ(m)), on positions of baseline games with 805 legal moves on average, inference in fp16 (`az/data/speed.md`). Evaluations per second:

| Network | Parameters | In one process, eager | In one process, compiled trunk | Through the server, eager | Through the server, compiled trunk |
| --- | --- | --- | --- | --- | --- |
| R, size S | 1.1 M | 6,820 | 10,696 | 5,786 | |
| H, size S, position embedding | 1.5 M | 4,735 | 7,030 | | |
| H, size S, offset bias | 1.2 M | 4,041 | 5,473 | 3,649 | 4,768 |
| T, 128 × 6 | 1.7 M | 3,174 | 3,997 | | |
| H, size M, offset bias | 3.3 M | 1,945 | 2,617 | | |
| R, size L | 6.7 M | 1,775 | 2,612 | | |
| H, size L, offset bias | 7.3 M | 1,206 | 1,665 | 1,165 | 1,576 |

- The move scorer costs 15 % at size S (R: 6,820 against 8,004 without it) and 4 to 5 % at size L.
- The server (a process that joins the frames waiting on its loopback connections into one batch) delivers 85 to 97 % of what the network does in one process. Many small frames cost more: 64 connections with 4 positions each reach 86 % of 4 connections with 128.
- Training at size S, batch 128, all heads: 1,629 positions per second and 3.2 GiB for R.

**Projected self-play** with the search budget of 6.1 (23 evaluations per move on average), the measured speed through the server, and 80 % of the GPU on self-play:

| Network | Moves per day | Games of 1,000 plies | Games of 2,480 plies (the baseline's mean) | Recorded positions per day (a quarter) |
| --- | --- | --- | --- | --- |
| R, size S | 17.4 million | 17,400 | 7,000 | 4.3 million |
| H (offset), size S | 11.0 million | 11,000 | 4,400 | 2.7 million |
| H (offset), size S, compiled | 14.3 million | 14,300 | 5,800 | 3.6 million |
| H (offset), size L | 3.5 million | 3,500 | 1,400 | 0.9 million |
| H (offset), size L, compiled | 4.7 million | 4,700 | 1,900 | 1.2 million |

These are ceilings set by the GPU: nothing is searched in the benchmark. The CPU work per evaluation is about 0.7 ms, so R at size S needs three to four threads' worth if the work spreads over the threads. Games get longer when the agent improves, so "games per day" will fall; the moves per day will not. Training needs about 20 % of the GPU if a quarter of the moves are recorded and each recorded position is used eight times.

### 4.3 Which size

- **Start on S, with trunk R.** Every dai shogi failure was in the training scheme, not in network capacity, and each game gives the value head one independent result. S produces three to four times the games of L.
- **Growing is decided by data.** At each strength checkpoint, M and L are trained on the same records, and the run switches when the held-out loss of the larger network is clearly lower. Attention is tested in the same comparison (4.1). The input and output formats do not depend on the size or on the trunk, and positions are rebuilt from game records.
- **L is the target** for the main run on the 3090.
- **XL on rented GPUs only.**

**Runtime.** Eager fp16 with `channels_last`, weights stored in half precision. **No compiled trunk in the first run.** `torch.compile` gains 31 to 35 % through the server, but it compiles the trunk again for every new batch size, tens of seconds each time; a server that uses it must pad its batches to a few fixed sizes. No TensorRT; if it is used later, only the trunk is exported, with a fixed shape, and the move scorer stays in PyTorch.

As built, the residual blocks use BatchNorm and the attention layers GroupNorm.

## 5. Output heads

### 5.1 Policy: a scorer of the legal move list

The network does not output a fixed grid of moves. It scores each move of the engine's legal move list, so an illegal move cannot get probability and the output has about 1,400 entries, not millions.

For a move m of the piece on square f that ends on square t, captures the pieces on the squares X(m), and has promotion flag p:

```latex
\mathrm{logit}(m) = q(f)\cdot k(t) \;+\; p\; q_p(f)\cdot k_p(t) \;+\; \sum_{x \in X(m)} q_c(f)\cdot k_c(x) \;+\; g\big(\phi(m)\big)
```

For a move that returns to its start square without promoting (the pass, and a capture without moving):

```latex
\mathrm{logit}(m) = u\cdot \bar{k} \;+\; \sum_{x \in X(m)} u_c\cdot k_c(x) \;+\; g\big(\phi(m)\big)
```

Here q, k, q_p, k_p, q_c and k_c are linear projections of the trunk's vector at a square (64 to 128 dimensions), u and u_c are learned vectors that stand in place of q(f) and q_c(f), k̄ is a projection of the trunk's mean over the board, and g is a small MLP on the move features φ(m).

**Why returning moves are different.** Such a move is one move whichever piece makes it (decision G6). The engine keeps the string that comes first in ASCII order, so its start square is the square of an arbitrary piece among those that could make it: 41 % of these moves could be made by another piece, and 44 % of the positions of random play contain one. The choice is also not the same in a position and in its rotated twin. So these moves are keyed and scored without f.

**Move features φ(m):**

- Value of the enemy pieces captured, and value of the mover's own pieces captured (a range capture removes both).
- Value of the moving piece, and the value it gains by promoting.
- The opponent's reach on t and the mover's reach on t: is the destination attacked, and is it supported.
- The opponent's capture threat on f: does the move rescue the piece.
- The exchange feature: the value captured, minus the value of the moving piece if the destination is attacked.
- The number of royals the move captures.
- The number of the mover's royals that can be captured after the move.
- Flags: gives check, is a pass, number of landings.

Most of these are values of a per-square plane at f, t or x. The server has the planes and gathers them, so they do not travel. The engine computes and sends only what needs the move to be made: gives check, the mover's royals capturable after it, and the flags.

**The list.**

- (f, t, X, p) identifies a move: no two legal moves agreed in all four in 4.7 million positions, and the generator merges exactly the moves that do. For returning moves the key is (X) alone.
- The encoder sorts the list in the mover's frame by this key. The stored targets then do not depend on the generator's internal order, and a position and its rotated twin give the same request.
- The list is ragged. The moves of all positions of a batch are concatenated with a batch index; the scorer gathers rows by (batch, square), and the capture terms are one indexed add over the pooled (move, square) pairs. There is no padding and no upper limit on the length. In training, the softmax per position is a segment operation.
- Counts are 16 bits and buffers grow. A list is never truncated.

Reasons for this form:

- **It covers every move without special cases** other than the returning moves: lion and Free eagle moves, hook moves and range captures.
- **It is small.** A from-to grid with a promotion copy would have 1,296 × 1,296 × 2 = 3.4 million logits per position, about 30 times the dai shogi head's 115,650.
- **It gives material a short path into the prior.** The dai shogi agent gave winning captures 1 % of its visits. "Take a piece if it is worth more than what I lose on that square" is a product of features, which is why g is an MLP and the exchange feature is given.

The policy target is a distribution over the same list (6.1).

**Phase 0:** the scorer puts a winning move in 3 among its 16 best in 99.9 % of the positions that have one. Without φ(m) that is 99.6 %, and a best move of the baseline player is the first choice 0.9 to 3.5 points less often; φ(m) costs 2 to 4 % of the training speed. It stays. As built φ(m) has 20 numbers.

### 5.2 Value

Three logits for win, draw and loss from the mover's view, as in the dai shogi network. The scalar value used by the search is P(win) − P(loss). The head reads the mean and the maximum of the trunk over the board, the global features of 3.3, and the trunk vectors at the royal squares: six slots, three for each side, with a presence mask, each side's royals in the order of their squares in the mover's frame.

### 5.3 Short-horizon heads (core) and other auxiliary heads

Each of these targets differs from position to position, so every position gives an independent label. The search never reads these heads.

| Target | Horizons | Source | Status after Phase 0 |
| --- | --- | --- | --- |
| A royal of the mover is captured; a royal of the opponent is captured | 16 and 64 plies, each side | The game record | **Core.** AUC 0.89 to 0.91 on unseen baseline games, where the event happens in 2 % and 8 % of the positions |
| Short-term value: the search's root value averaged over the following plies, the final result or the bootstrapped value beyond the end | as in `daishogi/az/buffer.py` | The stored search values | Core. Not testable before there is a search |
| Material change, from the mover's view | 16 and 64 plies | The game record and the piece values | **Off: weight 0, code kept.** No network predicted it on unseen games: 4 % of the variance explained at 16 plies at best, and worse than the average at 64 |

What takes the place of the material targets is decided in the training document; piece fate per square (is the piece on this square captured within H plies) is the candidate. The other heads of `daishogi/az/model.py` (opponent reply, soft policy) remain options. The weights of all heads belong to the training document.

## 6. Search

The search is Gumbel AlphaZero with exact knowledge of endings and royal safety built into the tree.

### 6.1 Gumbel AlphaZero in place of PUCT

- **Root.** Sample m actions without replacement by adding Gumbel noise to the prior logits. Spend n simulations on them by sequential halving. Play the survivor.
- **Budget.** Playout cap randomisation is on from the start. A random share of the moves (a quarter, unless the training document says otherwise) gets the full search and is recorded; the others get a fast search and are not.

| Search | m | n | Phases: moves × visits each | Most visits on one move |
| --- | --- | --- | --- | --- |
| Full (recorded) | 16 | 64 | 16 × 1, 8 × 2, 4 × 4, 2 × 8 | 15 |
| Fast | 4 | 8 | 4 × 1, 2 × 2 | 3 |

  With m = 16 and n = 16, as v0.1 proposed, nothing is halved: that is a one-ply search.
- **Policy target.** The improved policy built from the completed Q-values, not the visit counts. It is not stored. The record keeps the prior of every legal move and, for the visited moves, their visits and values; the trainer rebuilds the target, and can rebuild it with other constants. (For every move the search did not visit, the completed value is the same number. While the prior is flat over 1,400 moves, a target cut to its top entries would name arbitrary moves.)
- **Interior nodes.** The deterministic selection rule of the paper. No Dirichlet noise and no first-play-urgency constant.

The reason is the budget. A position has about 1,400 legal moves and the budget is tens of simulations, not hundreds. Visit-count targets are not guaranteed to improve the policy in that regime, and the Gumbel method was designed for it.

Two cautions:

- The improvement guarantee assumes correct action values. With an untrained value head the search is only as good as its exact knowledge and its prior.
- With a flat prior the sample of 16 is 16 random moves. This is where engine knowledge has to enter: through φ(m), through pre-training, and through the tapered prior boost of 6.4.

### 6.2 Exact knowledge in the tree

| Where | What | Cost |
| --- | --- | --- |
| Every node | Endings by the rules: all royals captured, the fourth occurrence of a position with its three outcomes, no legal move. Occurrences are counted exactly over the game history and the search path, and the path carries the check flags, because the outcome of a fourth occurrence depends on who gave check throughout the cycle | Negligible |
| Every new node | If the mover can capture all of the opponent's royals (`canCaptureAllRoyals`), the node is a proven win and is not sent to the network | 100 ns if the victim has two royals, 500 ns if it has one |
| Every new node | The royal-safety pass: each legal move is tested by make, `canCaptureAllRoyals`, unmake. A move that leaves all of the mover's royals capturable is a proven loss: it gets no prior, no target share, is removed before the root sample is drawn, and is never played. **Exception:** a move that completes a fourth occurrence ends the game there and is judged by that rule. **If every move loses,** the node is a loss in 2 for the side to move: it gets that value and is not sent to the network | 0.17 to 0.22 ms per node on average, 0.8 ms when the mover has one royal |
| Root | `findWinIn1`, then `findWinIn3`. A win found is played at once with a one-hot target, unless it would complete a fourth occurrence | 0.35 to 0.41 ms |
| Root, each sampled move | Does the opponent then have a win in 3? If so the move is a proven loss. **Kept after Phase 0.** Every self-play run reports how often it fires | 3.5 ms per position for 16 moves on baseline games, 8.1 ms on random games |
| Leaves with one royal each and nothing else | The value comes from the bare-royal table (`bare_royals.tkbr`). Wired in after the search exists | A lookup |

**The root test, measured** (`az/data/root_test.tsv`): of 16 legal moves drawn uniformly on positions of baseline games, 0.13 % lose to a win in 3, and 0.39 % of the positions have such a move among the 16; on random games 0.39 % and 0.82 %. With a quarter of the moves recorded that is two or three positions in a game of 2,480 plies. The cost is CPU time, and the GPU is the limit.

The win in 3 ignores a repetition completed by the opponent's reply (reading R1 of the engine report). It never mattered in 400,000 games.

Only a real fourth occurrence ends a line. This does not prevent repetition draws: with 64 simulations the tree does not reach a fourth occurrence twelve plies away. What stopped the shuffles in dai shogi was sampling the move, and the Gumbel noise at the root does the same job.

### 6.3 Batching

Visits to the same root move follow one another, because each depends on the backup of the one before. So a game hands the GPU as many leaves per round as it has root moves left: 16, then 8, 4 and 2. A full search is 15 rounds with 4.3 leaves on average. 64 to 256 games run in parallel; the number is set from the batch size wanted (300 to 4,000 positions), not the other way round. No virtual loss is needed. The tree is not reused between moves, because the root sample is redrawn at every move.

### 6.4 Aids in self-play

All are off in matches and strength tests. Each is recorded in the game record with its strength.

- **Prior boost.** At the root and in the tree, moves the engine can name (captures that win material by the exchange feature, royal captures, moves that take a royal out of capture) receive a share of the prior. The boost changes the prior the sample is drawn from; the network is trained towards the improved policy, absorbs the boost, and the taper removes it. Tapered to zero on a schedule of the training document.
- **Options kept for the training method**, off by default: material blended into leaf values (dai shogi's other wheel); a temperature on the root prior; sampling the move from the improved policy instead of playing the survivor.

## 7. System

The system keeps the outline of `daishogi/az`: C++ self-play workers, a Python GPU server, game records on disk, a PyTorch trainer and a loop script. The worker, the protocol, the records and the buffer are new.

Everything the training method may vary is a parameter of the system and is written into the records: the start positions, the horizons, the mix of episode kinds, the value target, the weights of the losses, the search budgets and the search aids.

### 7.1 Data flow

1. A C++ worker thread runs many games. At each step it collects the pending positions of all its games, builds for each the request of section 3 and the sorted legal move list, and sends them as one frame.
2. The GPU server concatenates the frames of the workers, runs the network in half precision, gathers the plane-derived move features, and returns one logit per legal move plus the three value logits. With a compiled trunk it pads the batch to one of a few fixed sizes.
3. The worker completes the search, plays the move and appends the ply to the game record.
4. The trainer rebuilds positions by replaying records through the same C++ encoder, which also derives the labels of 5.3.
5. The loop alternates self-play and training, and the server reloads the checkpoint when it changes.

There is one production encoder, in C++. A slow Python reference exists for tests only.

### 7.2 Wire format

As built (`az/python/tkaz/wire.py`), on positions of baseline games with 805 legal moves on average:

| Part | Content | Mean position |
| --- | --- | --- |
| Board | 1,296 token ids (16 bits) | 2.6 KB |
| Planes | 14 planes of one byte per square | 18.1 KB |
| Global features | 26 numbers (32 bits) and the number of moves | 0.1 KB |
| Moves | Per move 8 bytes: f, t, flags, the number of emptied squares, royals captured, the mover's royals capturable after it | 6.4 KB |
| Emptied squares | Pooled list of (move index, square), 6 bytes each | 1.7 KB |
| **Request** | | **29 KB** |
| Reply | One fp16 logit per move, three value logits | 1.6 KB |

v0.2 expected 5 to 10 KB of planes; they are the larger part of a request. With all 804 pieces on the board the pooled list of emptied squares is longer than the move list (1,816 squares for 1,117 moves on average): one range capture empties up to 35 squares.

TCP on loopback is adequate: a frame of 256 requests makes a round trip in 1.9 ms before any work is done on it. The frame per worker step keeps the number of Python-side requests at tens per second. Each frame carries a format version and the network id; the reply echoes them.

### 7.3 Game records

A record is the start position, the moves and the search data for each ply, in a binary format with a small Python reader. No planes are stored.

- **Per game:** start SFEN and start type (initial position or an archive id), the engine version, the search settings, the aids that were on and their strength (prior boost, any other), the end reason, the final SFEN. A game cut at the training horizon is recorded as truncated, which is distinct from every kind of draw and from the rule-level limit.
- **Per ply:** the move as its canonical string and as its index in the sorted list, the number of legal moves, the kind of search (full or fast), and the network id, because the server reloads the checkpoint during a game.
- **Per recorded ply:** the raw network value and the root search value, each as three probabilities (win, draw, loss); the prior of every legal move; and the visits and value of every visited action.

### 7.4 Reuse from daishogi/az

| File | Verdict |
| --- | --- |
| `run_loop.py` | Port. Process control, the stop file, resume, the taper schedule and the logging are independent of the game |
| `optimizers.py` | Port as it is |
| `train.py` | Port the skeleton: the loop, the learning-rate schedule, autocast, checkpoints, `--value-fraction`. The loss over a ragged move list and the new targets are new |
| `checkpoint_tournament.py`, `run_status.py`, `heldout_loss.py` | Port the logic; they follow the new record format |
| `eval_match.py` | Rewrite: a match runner inside the C++ worker, with the engine's `Game` as referee |
| `selfplay_pool.py` | Rewrite: many games stepped together in one worker |
| `eval_server.py`, `inference_batcher.py` | Rewrite the protocol and the batching. Keep the checkpoint reload and the weights stored in half precision |
| `buffer.py` | Rewrite |
| `model.py`, `encode.py`, `src/az/encode.*`, `src/az/mcts.*`, `src/az/selfplay.*` | New. From `mcts.cpp`: the repetition key that includes the real side to move, and the handling of proven results at the root |
| `capture_audit.py`, `material.py` | Port once piece values exist |

### 7.5 Evaluation and tests

- **Matches** against the two random players, the baseline player and earlier checkpoints, from a fixed set of varied openings, with the rule-level limit, searching with the network alone. Reported: the score over all games with a confidence interval, the end reasons, and the length of the won games. A match of 200 games at 64 simulations costs about as much as 300 self-play games; the training document says how often.
- **Held-out loss** on games the network has not trained on, against the constant-guess baseline, as in dai shogi.
- **Handshake.** The server and the trainer exchange the format version, the network configuration and the network id, so that a change of code or checkpoint during a run cannot produce a mixed record.
- **GPU guard.** Every script that touches CUDA refuses to start if more than one GPU is visible.
- **Tests:** the C++ encoder against the slow Python reference; a position and its rotated twin give the same request; records replay to the same ending; value perspective; proven wins, the royal-safe list and its two exceptions; the move scorer's indices on ragged batches; the search takes the last royal in one move for both sides.

## 8. Phase 0: measured before building self-play

**Done.** The report is [`../az/REPORT.md`](../az/REPORT.md); its results are written into the sections above. In short: the inputs and targets carry a signal on unseen games (win in 3: AUC 0.97, a winning move on top in 86 to 88 %; a royal captured within 16 plies: AUC 0.90); R is the trunk; the engine planes and φ(m) stay; the material-change targets show no signal; R at size S gives 5,786 evaluations per second through a server. What Phase 0 does not show is that self-play training converges: the probes are supervised, on games of weak players.

Phase 0 was to settle the trunk and to test whether the inputs and targets of this design carry a signal, using only the engine, the random players, the baseline player and supervised training. It needed no search and no self-play loop. Its plan, as it stood in v0.2:

| Step | Content |
| --- | --- |
| 0 | **Engine additions**, each a new function or a compile-time option with its own tests; `generateLegal` and every existing output unchanged; `golden/` and the Lean comparison byte-identical afterwards. (a) Move generation for either side. (b) The report of friendly blockers for the "defended" planes. (c) A read-only repetition query: how often has this position occurred, and with which check flags. (d) The per-royal attack test with the possible attackers listed once per position |
| 1 | **Baseline player and piece values.** Piece values from mobility measured where the pieces actually stand (the mean number of legal moves of each kind in sampled positions), with a royal value and a larger one for the last royal; refitted on baseline games, later on self-play. The baseline player of section 2. Matches against both random players. **Baseline against baseline, 1,000 games:** the length distribution, the end reasons, how many reach 10,000 plies, and when the first royal falls. The training horizon and the curriculum are set from this. The records of all baseline games are kept: they are the first archive of middle-game and endgame start positions |
| 2 | **Encoder** in C++ (section 3 and the move list of 5.1) with a C interface for Python, the slow Python reference, and the tests of 7.5 that concern it. Cost per position reported |
| 3 | **Data.** Games of both random players and of the baseline player; the labels of the probes |
| 4 | **Networks.** The trunk class (R, H, T) at size S, the ragged move scorer, the probe heads, a training script |
| 5 | **Probe runs** at size S, equal GPU time each: R, H and T; R and H each also without the engine planes and without φ(m); the three forms of position information in the attention. Scored on unseen games |
| 6 | **Speed** with the real stem and heads, with `torch.compile`, and through a server with the real request format |
| 7 | **Report:** a table of the measurements, a recommendation for the trunk, the projected games per day, and a clear recommendation: go on with the design as amended, or not |

**Probe tasks:**

- Value: the winner of a decisive game, from positions in its last 100 plies. On random games this is a test of seeing royal accidents, and the report says so.
- Tactics: does the mover have a win in 3? The labels are exact (`findWinIn3`) and the positions are balanced. This tests long-range reasoning.
- Policy: on positions with a win in 3, is the winning move in the head's top 1 and top 16? On baseline games, is the baseline's move?
- Material: the change in material balance over the next 16 and 64 plies, on baseline games.
- Royals: is a royal captured within 16 plies, and whose?

## 9. What the training method will need from this design

The training method is not decided here; [`az_training_v0.1.md`](az_training_v0.1.md) is the proposal under review. These are the capabilities it is expected to ask for, and the system provides each as a parameter.

**Needed from the first day:**

- **Starts from any position.** Self-play from any SFEN. The first archive is the baseline games.
- **Truncation and bootstrapping.** Truncated games are flagged. The raw value and the search value are stored as triples at every recorded ply, so n-step and λ-return targets can be built offline, also from a lagged network.
- **Limits on value samples per game.** The policy loss uses every recorded row, while the value loss uses a bounded number of rows per game, as dai shogi's `--value-fraction` does.
- **Supervised pre-training** on games of the baseline player, with the Phase 0 code.
- **The taper** of the prior boost.

**Can wait until a run shows the need:** an archive with search disagreement, adjudication with an audit share, variants of the playout cap, the bare-royal table at the leaves.

## 10. Open points

**Decided after Phase 0:** the trunk is R at size S; no offset bias if attention comes back; the engine planes and φ(m) stay; the root test of the sampled moves stays; the material-change targets are off; no compiled trunk in the first run.

**Open, for the first strength checkpoint:** attention (position embedding or none) and sizes M and L, on self-play records, by held-out loss. The test should include positions whose tactics the engine planes do not already show.

**Known limit, not fixed now:** the encoder takes 513 µs per position on one thread, against the target of under 100 µs set in v0.1, and scales 5 times on 8 threads and 7 times on 32 (9,800 to 14,200 positions per second in batches). That is enough for R at size S uncompiled (5,786 evaluations per second). It becomes the limit once the trunk is compiled (10,696 in one process).

**Decided by the training document:** the training horizon; the share of recorded moves; the weights of the heads; what replaces the material targets; the value target (final result, bootstrapped, blended with the search value); the schedule of pre-training and of the taper; how often matches are played.

### References

- Danihelka, Guez, Schrittwieser and Silver, [Policy improvement by planning with Gumbel](https://openreview.net/forum?id=bERaNdoegnO), ICLR 2022.
- Wu, [Accelerating Self-Play Learning in Go](https://arxiv.org/abs/1902.10565), 2019. Auxiliary targets, playout cap randomisation, global pooling, growing the network on the same data.
- KataGo [release notes](https://github.com/lightvector/KataGo/releases?page=2): the nested residual bottleneck architecture (b18c384nbt).
- Monroe and the Leela Chess Zero team, [Mastering Chess with a Transformer Model](https://arxiv.org/abs/2409.12272), 2024. Square tokens, a source-destination policy head, and the role of the position encoding in attention.
- Trudeau and Bowling, [Targeted Search Control in AlphaZero for Effective Policy Improvement](https://arxiv.org/abs/2302.12359), AAMAS 2023. Self-play from archived positions.
- `jh85/daishogi`, `az/README.md`: the dai shogi training runs and experiments.
- `jh85/taikyokushogi2`: `engine/REPORT.md` and `engine/src/taikyoku.h` (the engine's measurements and API); `docs/az_design_review.md` and `az/measure/` (the review of v0.1 and its measurements); `az/REPORT.md` and `az/data/` (Phase 0).
