# Review of the AlphaZero design proposal v0.1

2026-12-08. Review of [`az_design_v0.1.md`](az_design_v0.1.md) by the coding agent.

I read the proposal, `engine/REPORT.md`, `engine/src/taikyoku.h`, and in `jh85/daishogi`
(cloned next to this repository, not changed) `az/README.md`, the Python files of `az/` and
the C++ files of `src/az/`. I measured what could be measured cheaply; the programs and their
full output are in [`az/measure/`](../az/measure/). Nothing of the encoder, the network or the
search was implemented, and the spec, the data files and the engine are unchanged.

The parts follow your four requests. The measurements are in part 3; the other parts cite
them.

## The short version

1. **The direction is right.** Exact knowledge from the engine, a policy that scores the legal
   move list, piece descriptors instead of 808 planes, few simulations, truncation kept apart
   from draws: I would keep all of these.
2. **The largest gap: this game has two royals a side.** The exact royal safety of 6.2 is the
   main lesson taken from dai shogi, but it tests "can *all* royals be captured". With two
   royals that is almost never true. In random play the side to move has two royals in 99.4 %
   of the positions, is in check in 0.10 %, and can capture *one* royal in 25 % of them. The
   capture of the first royal decides the game (99.3 % of the decided games are won by the
   side that made it, on average 11.6 plies later), and nothing exact in the design sees it.
   See 2.1.
3. **The design does not yet say where the first learning signal comes from**, and that is
   what failed in dai shogi. I would add an engine-only player that knows material and single
   royals, before any network: as opponent, as data source and as a measure of what the exact
   features are worth. See 2.2.
4. **Gumbel with m = 16 and n = 16 is a one-ply search**: each of the 16 sampled moves gets
   one visit and nothing is halved. See question 8.
5. **Storing the top 64 entries of the improved policy loses the target** while the prior is
   flat. Store the prior of all moves instead. See question 8.
6. **Speed is better than estimated.** Size L runs at 1,610 to 1,900 evaluations per second in
   eager fp16 on the 3090 (trunk only), against the estimated 1,000. The transformer trunk is
   not ruled out by its cost. The offset bias costs 15 to 25 % of the speed. `torch.compile`
   gains 28 %. See part 3.
7. **Legal moves:** mean 1,430, at most 2,431 in 99 % of the positions, maximum 4,040 in 21.7
   million positions of random play. The move list should travel as a ragged list without
   padding.
8. **Less of `daishogi/az` carries over than 7.4 says.** The worker, the server protocol and
   the buffer change in kind, not in size. See question 6.
9. **One contradiction with a decision of this morning:** R8 makes a game at the move limit a
   draw for training; the design makes a game cut by a training limit "truncated, not a draw".
   Both can hold, with two different limits, but the design has to say so. See question 9.

## 1. The nine open questions

### Question 1. Trunk bake-off: are H, T and R the right candidates?

Keep all three, and make them one piece of code.

- **R and H are the same trunk.** H is R with an attention layer after every fourth block. One
  class with a parameter "attention after every k blocks" (0 gives R) costs nothing extra and
  makes the comparison clean.
- **T stays.** Before measuring I would have dropped it for cost. The measurement says
  otherwise: the dai shogi block at 1,296 tokens runs at 23 × 10¹² multiply-adds per second,
  better than the bottleneck block, so T at 256 × 6 evaluates 2,050 positions per second,
  about the same as H at size L (1,900). The "33 times the cost per layer" of 4.1 is true and
  does not hurt, because the fused attention kernel is efficient at this size. What still
  speaks against T is the missing locality prior with little data, and that is exactly what a
  probe task can show. The block exists, so keeping T is cheap.
- **One candidate I would add, as a variant of R: pooling along lines.** Pieces here act along
  ranks, files and diagonals. A layer that gives every square the mean and the maximum of the
  features on its rank, its file and its two diagonals (KataGo's global pooling, per line)
  costs about as much as a 1×1 convolution by my count, and has no term in the square of the
  board size.
  If it does as well as attention on the tactics probe, it is the cheaper long-range path. If
  you want to keep the bake-off small, test it only if H beats R.
- **Compare at one size.** Three trunks at three sizes with three runtimes is a large matrix.
  The speed part is now mostly measured (part 3). For the quality part I would run size S
  only, and choose the size afterwards from the speed table.

The comparison that matters more than H against R is item 6 of Phase 0, the engine planes on
and off. With the planes of 3.2, one-move tactics are already in the input, and R may be
enough for the first milestones.

### Question 2. Is attention over 1,296 tokens practical, with an offset-indexed bias?

Yes. Measured on the 3090 with `F.scaled_dot_product_attention`, inner width half the trunk
width, 4 heads; the bias is a learned table of 4 × 71 × 71 values, expanded to 4 × 1,296 ×
1,296 once per forward pass and given as an additive mask:

| | without bias | with offset bias |
| --- | --- | --- |
| one attention layer, width 256, inference, positions per second | 29,700 | 17,300 |
| size L (16 blocks, 4 attention layers), inference | 1,902 | 1,610 |
| size S (8 blocks, 2 attention layers), inference | 7,888 | 5,891 |
| size L, training at batch 256, positions per second | 544 | 404 |
| size L, training at batch 256, peak memory | 15.3 GiB | 18.0 GiB |
| size L without any attention, for comparison | 2,549 evaluations per second; training 776 per second, 13.0 GiB | |

- **Speed.** The bias takes the layer off the fastest path: one layer is 1.7 times slower with
  it. In the whole trunk that is 15 % at size L and 25 % at size S, because the convolutions
  dominate.
- **Memory.** Attention is not the heavy part. At size L and batch 256 the convolutions need
  13.0 GiB; four attention layers add 2.3 GiB without the bias and 5.0 GiB with it.
- **So it is affordable, and the question becomes whether the bias earns 15 to 25 %.** The
  alternative that keeps the fast path is to add a learned position embedding to the queries
  and keys only. I would let the tactics probe decide between "bias", "embedding" and "no
  attention".
- **A cheaper form of the same idea**, if attention helps but costs too much at size XL: each
  square attends only to the squares on its rank, file and diagonals (at most 4 × 35 instead
  of 1,295). That matches how the pieces move.

### Question 3. Move scorer: wire format, padding, the tuple (f, t, X, p), bound on the moves

**The tuple identifies a move. Checked:** in 4.7 million positions (every eighth position of
the four kinds of game in part 3), no two legal moves had the same start, end, promotion flag
and set of emptied squares. It also follows from the generator: it merges exactly the moves
that agree in these four.

**But f is not a property of every move.** A move that returns to its start without promoting
is one move whichever piece makes it (decision G6): the pass, and a capture without moving.
The engine then keeps the string that comes first in ASCII order, so f is the square of an
arbitrary piece among those that could make it. Measured: 41 % of such moves could be made by
another piece, and 44 % of the positions of random play contain one (96 % when no piece has
been traded). Two consequences:

- q(f) · k(t) scores the pass by the features of whichever Lion happens to come first. Give
  returning moves their own term: a learned vector in place of q(f), so the logit depends on
  the emptied squares and on the board as a whole, not on f.
- The choice by ASCII order is not the same in a position and in its rotated twin. With f in
  the formula, the test "a position and its rotated twin give the same request" (7.5) fails
  for these moves.

**Order of the list.** The engine's order depends only on the position, but it is the order of
the real board, so a position and its rotated twin list their moves in different orders. That
is harmless if every move carries its squares, which it does. For the stored targets I would
not rely on the engine's internal order at all: sort the list in the encoder by (f, t, p, X) in
the mover's frame. Then the targets survive any later change inside the generator, and the
twin test holds exactly. I expect the sort to cost about as much as one move list (not
measured).

**Padding: do not pad.** The longest list in a batch of 256 has about 2,600 moves (1 position
in 256 has more) against a mean of 1,430, so padding to the longest nearly doubles the head's
work. The scorer
does not need a rectangle. Concatenate the moves of all positions of a batch into one list
with a batch index, gather q and k rows by (batch, square), take the dot products, and add
the capture terms with one indexed add over the pooled (move, square) pairs. The reply is the
same flat list. In training, the softmax per position is a segment operation. This is a few
lines in PyTorch and has no upper limit on the list length.

**The features φ(m) need not travel.** Most of them are values of a per-square plane at f, t
or x: the opponent's reach on t, the mover's reach on t, the threat on f, the value of the
moving and of the captured piece. The server already has these planes and can gather them. On
the wire a move then needs f, t and one byte of flags (promotion, gives check, captures a
royal, number of landings): 5 bytes instead of about 7 plus features.

**Request size**, with u16 squares and one byte per count plane:

| part | bytes, mean position of random play | largest seen |
| --- | --- | --- |
| board, 1,296 piece ids | 2,592 | 2,592 |
| four count planes of 3.2, one byte per square | 5,184 | 5,184 |
| moves, 5 bytes each | 7,150 | 20,200 |
| emptied squares, pooled, 4 bytes each (move index, square) | 1,750 | 11,600 |
| total | about 17 KB | below 40 KB |

With all 804 pieces on the board the pooled list of emptied squares is longer than the move
list (1,816 squares for 1,117 moves on average), because one range capture empties up to 35
squares. So "about 15 KB" is right for the mean, and the format must not assume a small
capture list.

**Is the number of legal moves bounded in practice?** Yes, loosely. The maximum over 21.7
million positions of random play is 4,040, and 1 position in 10,000 has more than 3,200.
Positions without trades have fewer moves, not more (maximum 1,837 in 16 million): the count
grows when pieces are traded off and promoted pieces get room. I would use 16-bit counts,
buffers that grow, and a check, not a truncation. There is no proof of a small bound, and a
constructed position could exceed anything seen here.

**The linear term w · φ(m) is too weak for what it is meant to do.** "Take a piece if it is
worth more than what I lose on that square" is a product of features, not a sum. Dai shogi's
wheels worked with an exchange search, not with raw capture values (taking a defended Pawn
with a Lion "scores 40 − 1000"). Use a small MLP on φ(m), and add one engine-made feature: the
value captured minus the value of the moving piece if the destination is attacked.

### Question 4. Royal-safe move lists: what does the pass cost, and is there a cheaper exact method?

**Cost, measured** (one thread of the 2990WX, 20,000 positions of each kind):

| | random play | random play with `--avoid` | no trades (804 pieces) |
| --- | --- | --- | --- |
| the pass of 6.2: make, `canCaptureAllRoyals`, unmake, every legal move | 189 µs | 215 µs | 166 µs |
| the same when the mover has one royal | 816 µs | 776 µs | (none) |
| make and unmake alone | 41 µs | 40 µs | 50 µs |

So the estimate of 0.3 ms is a little high on average and low for the case that matters. The
check test costs about 100 ns when the victim has two royals (only lion moves and the Free
eagle can take two) and about 500 ns when it has one (every piece of the attacker is looked
at). The report's "about 100 ns" holds for the first case.

**It does not need to be cheaper.** At 2,000 evaluations per second the pass uses 0.4 of one
core, and 1.6 cores if every node were a one-royal node. The machine has 32.

**If it ever matters, three exact shortcuts, in order of effort:**

1. *List the possible attackers once per node.* For a royal on a given square, most pieces of
   the opponent cannot reach it on any board (the engine has this table: `mayReach`). List
   those that can, once, and test only them after each move. I measured this on the per-royal
   test of 2.1, which is the same loop: 1,838 µs fall to 313 µs per position, and the two
   ways count the same number of capturable royals over all moves.
2. *Two royals: skip the pass.* All royals can be captured in one move only by a lion-move
   piece or a Free eagle that can reach both. If no such piece of the opponent may reach both
   royal squares, every move that does not move a royal is safe without being made.
3. *Test only the moves that touch a square the test looked at.* Run the test once on the
   position and record the squares it read. A move that changes none of them cannot change
   the answer.

**Two corrections to the rule itself.**

- A move that leaves all royals capturable is not a loss if the move completes a fourth
  occurrence: the game ends there, before the capture. The design makes this exception for
  the win in 3 at the root and should make it here. It is one lookup.
- "Unless every move loses": then the node itself is decided. It is a loss in 2 for the side
  to move, should get that value, and should not be sent to the network.

### Question 5. A "defended" plane: can the generator report reach onto own pieces?

Yes, at almost no cost, with a small addition to the generator. A slide, a leap or a jump
already arrives at the friendly piece that blocks it and then drops the square. Reporting it
to the consumer of the moves is one call in four places, behind a compile-time flag, so the
existing consumers and the generated moves do not change. I estimate less than 5 µs per move
list. This is an addition to the engine, so it needs your agreement.

Without a generator change it is too slow: asking the engine's one-attacker test for every
pair of friendly pieces costs 272 µs per position in random play and 757 µs with all pieces
on the board.

Three cautions about what the plane means:

- **As a yes/no plane it says little.** By the pairwise test, 96 % of the mover's pieces are
  defended in every kind of position I measured. A count is better, and better still is the
  value of the cheapest attacker and of the cheapest defender of each square, which the same
  pass gives. "Hanging" is then a local function for the network.
- **It is not exact for range captures.** Whether a range-capturing piece can take on a square
  depends on the tier of what stands there and of what it jumps. The piece that would stand
  there after a capture is not the piece that stands there now. I would define the plane as
  "could capture here if an enemy piece of the lowest tier stood here" and say so.
- **No x-rays.** A piece behind the first defender does not count, and a capture can open a
  line. An exchange search would handle that; a plane does not.

### Question 6. Reuse of `daishogi/az`, and TCP

**TCP is adequate.** 2,000 requests of 17 KB a second are 34 MB/s on loopback. The limit is not
the socket but Python: `eval_server.py` handles one request per thread wake-up, and at several
thousand small requests a second the interpreter becomes the bottleneck long before the
network does. The remedy is in the protocol, not in the transport: one frame per worker step
that holds the pending positions of all games of that worker. The server then sees tens of
frames a second, each a few megabytes, and `inference_batcher.py` with its 1 ms wait is not
needed.

**What carries over:**

| file | verdict |
| --- | --- |
| `run_loop.py` | Port. The process control, the stop file, resume, the taper schedule of the wheels and the logging are independent of the game. Its options change |
| `optimizers.py` | Port as it is |
| `train.py` | Port the skeleton: the loop, the learning-rate schedule, autocast, checkpoints, `--value-fraction`. The loss over a ragged move list and the new targets are new |
| `checkpoint_tournament.py`, `run_status.py`, `heldout_loss.py` | Port the logic. They read records, so they follow the new record format |
| `eval_match.py` | Rewrite. It drives engines through a line protocol (`position`, `go az`, a referee process) that the Taikyoku engine does not have, and it resends the whole game for every move. A match runner inside the C++ worker, with the engine's `Game` as referee, is simpler and faster |
| `selfplay_pool.py` | Rewrite. It starts one process per game, and each process searches one position at a time. The design needs 256 to 1,024 games stepped together (6.3) |
| `eval_server.py`, `inference_batcher.py` | Rewrite the protocol and the batching. Keep the checkpoint reload and the idea of weights stored in half precision |
| `buffer.py` | Rewrite. It reads JSON records with planes inside. Here records hold no planes, positions are rebuilt by the C++ extension, and the targets are built offline |
| `model.py`, `encode.py`, `src/az/encode.*`, `src/az/mcts.*`, `src/az/selfplay.*` | New, as the design says. From `mcts.cpp` I would keep the repetition key that includes the real side to move, and the handling of proven results at the root |
| `capture_audit.py`, `material.py` | Port once piece values exist. They are the best diagnostic the dai shogi runs produced |

**One encoder, not two.** 7.5 asks that the C++ and Python encoders agree. If training rebuilds
positions through the C++ extension, there is no Python encoder to keep in step. I would keep
a slow Python reference for tests only, built from the engine's `golden` output, not a second
production encoder.

**Records.** JSON with one base64 block per sample was fine for dai shogi. Here a recorded ply
carries about 1,400 numbers of policy data (question 8), and a day produces a million
recorded plies. Use a binary format with a small Python reader, and put the network id on the
ply, not on the game, because the server reloads the checkpoint during a game.

### Question 7. Inference runtime

Eager fp16 with `channels_last` first, `torch.compile` when it is stable in the loop, TensorRT
not before the main run.

- **Eager** already runs size L at 1,600 to 1,900 evaluations per second (part 3). The
  convolutions reach 19 to 30 × 10¹² multiply-adds per second, two to three times the 10¹³
  assumed in 4.2.
- **`torch.compile`** was slower on the GB10. Here it is faster: size L, batch 256, 2,438
  against 1,902 evaluations per second, 28 % more, after a first call of a few seconds. The
  3090 is not memory-bound the way the GB10 is.
- **TensorRT** I did not measure; it is not installed, and I would not spend Phase 0 on it. If
  it is used later, export the trunk only, with a fixed shape. The move scorer has ragged
  inputs and should stay in PyTorch.
- **Weights stored in half precision without autocast**, as in dai shogi's server, is what I
  measured. I did not compare it with autocast on this machine.

### Question 8. Gumbel details

**m and n.** By the schedule of the paper, sequential halving spends the budget like this:

| m | n | phases: moves × visits each | most visits on one move |
| --- | --- | --- | --- |
| 16 | 16 | 16 × 1 | 1 |
| 16 | 32 | 16 × 1, 8 × 1, 4 × 2 | 4 |
| 16 | 64 | 16 × 1, 8 × 2, 4 × 4, 2 × 8 | 15 |
| 8 | 16 | 8 × 1, 4 × 1, 2 × 2 | 4 |
| 4 | 8 | 4 × 1, 2 × 2 | 3 |

With m = 16 and n = 16 nothing is halved: the search evaluates 16 sampled moves once and
picks the best. That is a legitimate setting, but it is a one-ply search and should be called
one. I would use m = 16, n = 64 for the recorded moves and m = 4, n = 8 for the others, with
playout cap randomisation on from the start: a quarter of the moves recorded gives 23
evaluations per move on average.

**The top 64 of the improved policy is the wrong thing to store.** The improved policy is the
softmax of prior logit plus a transformed value. For every move the search did not visit, the
value is the same number, so among those moves the improved policy is the
prior. While the prior is flat
over 1,400 moves, the top 64 hold a few percent of the mass, and a target cut to them tells
the network that 64 arbitrary moves are the good ones. Store instead what the target is made
of: the prior of every legal move (fp16, 2.9 KB per recorded ply, or one byte each), and for
the visited moves their visits and values, which 7.3 already lists. The trainer then rebuilds
the exact target, and can rebuild it with other constants.

**The sample of 16 out of 1,400 is the weak point, not the halving.** With a flat prior the 16
are random moves, and the best of 16 random moves is rarely a good move. This is where the
engine's knowledge has to enter: through φ(m), and, while the network is young, through a
prior boost for moves the engine can name (captures that win material, royal captures,
royal escapes). That is dai shogi's capture prior. It fits Gumbel without breaking it: the
boost changes the prior the sample is drawn from, and the network is trained towards the
improved policy, so it absorbs the boost and the taper can remove it.

**Repetition inside the tree.** Agreed: only a real fourth occurrence, counted over the game
and the path. Three details:

- The outcome of a fourth occurrence depends on who gave check on every move of the cycle, so
  the path must carry the check flags, not only the positions.
- Compare positions exactly, as the engine does, with the hash as a filter. Dai shogi's key
  bug (a position and its flipped twin sharing a key) cannot happen if the key is the
  engine's hash, which includes the side to move.
- The engine's `Game` cannot be used for this as it is: it has no undo, and a copy carries
  all positions since the last capture. The search needs a read-only query, "how many times
  has this position occurred, and with which check flags". That is a small addition to the
  engine's interface, not a change of behaviour.

Do not expect this to prevent repetition draws. With 64 simulations the tree never reaches a
fourth occurrence twelve plies away. What stopped the shuffles in dai shogi was sampling the
move, and the Gumbel noise at the root does the same job.

**Deeper proofs.**

- *At every node:* win in 1 only. It is the test that makes the node terminal.
- *At the root:* win in 1 and win in 3, as proposed. Measured cost 0.35 to 0.41 ms per
  position, once per move.
- *One step I would add, at the root only:* for each of the m sampled moves, does the opponent
  then have a win in 3? That is 16 × 0.4 ms = 6 ms per move, small against 64 evaluations,
  and it makes "I walk into a forced capture" a proven loss four plies deep.
- *In the tree:* not by default. In dai shogi, 4 to 5 million probes found 200 to 490 mates
  per iteration once the kings were safe.

**Batching (6.3): fewer games in parallel than proposed.** Visits to the same root move must
follow one another, because each depends on the backup of the one before. So a game hands the
GPU as many leaves per round as it has root moves left: 16, then 8, 4 and 2. A search with
n = 64 is 15 rounds with 4.3 leaves on average, and its first round has 16. With 1,024 games
the first round is 16,384 positions, ten seconds of size L and a frame of 280 MB. 64 to 256
games give batches of 300 to 4,000 positions, which is the range where the GPU is already at
full speed (part 3.4: batch size hardly matters from 64 up). The number of games should be
set from the batch size wanted, not the other way round.

**Small points.** No tree reuse is right at these budgets. The fast searches should not add
their moves to the buffer but may still feed the value target of the recorded plies around
them. Sampled moves that are proven losses should be removed before the sample is drawn, not
after.

### Question 9. Contradictions with the dai shogi runs or with the engine

**With the engine and its decisions:**

1. **Two royals.** `canCaptureAllRoyals` and "check" mean *all* royals, by the spec. The
   design reads them as dai shogi's "last royal". See 2.1.
2. **R8 against truncation.** By your decision R8, `trainingValue` returns 0 for a game at the
   move limit: a draw for training. The design (1, 7.3, 9) says a game cut by a training
   limit is truncated and never a draw. I think both are meant, with two limits: the rule
   level limit of 10,000 plies, where R8 applies, and a lower training horizon, where the
   game is cut, flagged, and its value bootstrapped. The design should state this, and the
   worker must not pass cut games through `trainingValue`.
3. **Dead input.** 3.3 gives the network "the opponent is in check (the mover then has a win
   in 1)". By 6.2 such a node is a proven win and never reaches the network. The feature is
   always zero.
4. **The check test costs 100 or 500 ns**, depending on the victim's royals (question 4).
5. **The win in 3 ignores repetition** in the opponent's reply (reading R1). A one-hot target
   for a "proven" win is then wrong in principle. It never happened in 400,000 games; I would
   keep it and know about it.
6. **The engine has no interface yet for three things the design assumes:** move generation
   for the side not to move (I measured it by switching the side in a copy, which works but
   leaves the hash stale), the repetition query of question 8, and the "defended" report of
   question 5. All three are additions.

**With the dai shogi runs:**

7. **The wheels were an exchange search, the design offers raw values.** See the end of
   question 3.
8. **Fewer simulations, and more trust in the search value.** The one target change that
   clearly helped in dai shogi was blending the root search value into the value target, with
   128 simulations behind that value. With 16 to 64 the root value is noisier. The design
   wants both; the training document has to weigh them.
9. **Auxiliary heads.** The README says none was clearly above the noise for the *value head*,
   and also that the short-term head itself generalised well (correlation 0.84 on unseen
   games) where the value head did not (0.45). I read that as: short-horizon targets are
   learnable where the final result is not. That is a reason to make them part of the core,
   not an option. See 2.3.
10. **"Main run on L."** Every dai shogi failure was in the scheme, as 4.3 says, and each game
    gives the value head one independent result. Both speak for staying on S until the
    second milestone, where S produces three to four times the games of L. See 2.5.

Not contradictions, checked and correct: 404 notations a side and 809 square values; 7 slide
limits (1, 2, 3, 4, 5, 7, unlimited) and 20 leap offsets in the data, closed under the 180°
turn; 224 distinct movement patterns; about 20 µs per move list; the multiply-add counts of
the size ladder; 282 moves in the initial position.

## 2. What is wrong, risky, missing or over-engineered

In order of importance.

### 2.1 The first royal is the game, and the design does not see it

Each side starts with a King and a Crown prince, and can make a third royal by promoting the
Drunk elephant. The rules, the engine and the design's exact knowledge all speak of capturing
*all* royals. Measured on 10,000 games of each random player:

| | random player | with `--avoid` |
| --- | --- | --- |
| the side to move has two royals | 99.4 % of the positions | 94.6 % |
| it is in check (all its royals can be captured) | 0.10 % | 0.16 % |
| it has a win in 1 | 0.10 % | 0.09 % |
| it can capture a royal | 25.4 % | 24.5 % |
| one of its own royals can be captured as the position stands | 25.2 % | 24.7 % |
| legal moves that leave one of its royals capturable | 27.1 % | 26.5 % |
| legal moves that leave all of its royals capturable (what 6.2 forbids) | 0.13 % | 0.23 % |
| mean ply of the first royal capture | 1,022 | 1,025 |
| plies from the first royal capture to the end, decided games | 11.6 | 110.6 |
| decided games won by the side that captured the first royal | 99.3 % | 92.7 % |

The three rows about the mover's own royals are from 20,000 sampled positions of each player,
the others from all positions.

What this says:

- The random players leave a royal capturable about a quarter of the time and do not take it.
  The mate checker does not help them: it only knows captures of the last royal.
- A game of random play is long because nobody takes the first royal, and short once somebody
  has. The 1,000 plies of step 3 are the waiting time for that accident.
- The exact layer of 6.2 acts in about 0.1 % of the positions. In dai shogi the same layer
  acted on the one royal that mattered.

Without a change I expect the dai shogi story again, one royal earlier: an agent that never
leaves its last royal capturable, leaves its first one capturable as often as random play
does, and does not take the opponent's.

What I would change:

- **Treat single royals in the features, exactly.** Inputs: for each side, the number of its
  royals that can be captured now. The threat planes of 3.2 hold this at the royal squares;
  make it a global feature too. Move features: the number of royals the move captures, and
  the number of the mover's royals that can be captured after it. The second needs a test per
  move and per royal: 1,838 µs per position done simply, 313 µs with the attackers listed
  once (question 4), 567 µs with all pieces on the board.
- **Do not make it a proof.** Losing one of two royals is not a loss, and sometimes it is
  right. It is a feature, a piece value, and a candidate for the prior boost of question 8.
- **Give a royal a value** in the piece table, and a larger one to the last royal.
- **Train on it.** "A royal of this side is captured within the next H plies" is a sharp
  target that differs from position to position. It belongs with the material target.
- **Review the milestones in this light.** The random player with the mate checker does not
  take a free royal and does not guard one. An agent that only learned "take a royal when
  you can, twice" passes M1. That is fine as a first milestone, and it should not be read as
  more.

### 2.2 The first learning signal is not in the design

The design defers the training method, which is reasonable, but two of its own choices cannot
be judged without it. Gumbel's guarantee needs action values that mean something, as 6.1 says.
At the start they mean nothing, the improved policy is then the prior plus noise, and the only
signal is the final result of a game of several hundred plies. That is the regime in which
the dai shogi agent took winning captures no more often than random play after more than 150
iterations.

I would put one thing before any network: **an engine-only player that knows material and
single royals.** One ply, with the mate checker: take a royal if you can, otherwise the move
with the best simple exchange result, do not leave a royal or a valuable piece capturable,
random among the rest. It is a day of work on top of the engine and it gives three things:

- **A real opponent.** If this player beats the random player 99 to 1, then M1 measures
  nothing, and M3's "material-greedy player" is the first milestone that does.
- **Data with meaning.** In random play the result is who stumbled into the first royal.
  Probe tasks and pre-training on such games teach the network to see royal accidents, and
  nothing about material. Games of the greedy player contain purposeful captures.
- **A ceiling for the exact features.** If a linear rule on φ(m) plays as this player does,
  the policy head can copy it within hours, and self-play starts from an agent that already
  takes and keeps pieces. If you prefer to keep such knowledge out of the agent, that is a
  decision worth making explicitly, with those 150 iterations as the price.

### 2.3 Short-horizon targets should be core, not optional

Section 1 lists "targets richer than the final result" as one of four things the design must
make possible, and 5.3 then says the design does not depend on them. With games of 1,000 to
5,000 plies and one result per game, I do not see how the value head learns from the result
alone. The dai shogi numbers say the same (question 9, point 9). I would make three targets
part of the first network: material change over the next 16 and 64 plies, a royal captured
within 16 and 64 plies for each side, and the short-term value. They cost one small head each
and every position gives an independent label.

### 2.4 Gumbel budget and the stored policy target

Covered under question 8: n = 16 with m = 16 is one ply; the top 64 of the improved policy is
not the target; the sample of 16 needs help from the engine while the prior is flat.

### 2.5 Throughput and the choice of size

Measured speeds are in part 3. They change the picture of 4.2 in three ways.

- **The network is about twice as fast as estimated**, before `torch.compile`. But the figures
  are for the trunk alone. Dai shogi lost about 20 % between the bare network and self-play.
- **Training needs less than 40 % of the GPU.** Size L trains 400 to 540 positions per second.
  If a quarter of the moves are recorded and each recorded position is used eight times,
  training needs about 20 % of the GPU, not 40 %.
- **Games get longer when the agent improves.** 1,000 plies is random play. In dai shogi,
  games ran to the cap as soon as the kings were safe. At a training horizon of 4,000 to
  5,000 plies, "games per day" falls by four to five.

With 23 evaluations per move (question 8), 80 % of the trunk speed, 80 % of the GPU, and the
offset bias:

| size | evaluations per second, trunk | moves per day | games of 1,000 plies per day | recorded positions per day |
| --- | --- | --- | --- | --- |
| S | 5,891 | 14.2 million | 14,200 | 3.5 million |
| M | 2,638 | 6.3 million | 6,300 | 1.6 million |
| L | 1,610 | 3.9 million | 3,900 | 1.0 million |
| XL | 760 | 1.8 million | 1,800 | 0.5 million |

The design's 3,200 games a day for L was therefore about right: the faster network and the
smaller training share are balanced by the larger search on the recorded moves.

I would start the main run on S and stay there until M2, then train M on the same records and
switch when its held-out loss is clearly lower, as 4.3 already describes for later.

"All four sizes should fit in 24 GB for training" is not quite true: XL runs out of memory at
batch 256 and needs 14.2 to 15.4 GiB at batch 128; L needs 15.3 to 18.0 GiB at batch 256, with
the inference server on the same card. At batch 128, L needs 7.7 to 9.1 GiB.

### 2.6 Missing

- **Piece values from random play will not mean much** (Phase 0, item 3). The result of a
  random game is decided by a royal accident, so a regression of the result on material
  measures which pieces cause accidents. I would start from mobility measured where the
  pieces actually stand: the mean number of legal moves of each kind in sampled positions.
  That handles the Hook mover without a special rule, because in real positions it is
  blocked. Refit on games of the greedy player, then on self-play.
- **The value of a stored target as three numbers.** The value head is win, draw, loss. A
  bootstrapped target for a truncated game must then be a triple too. Store the three
  probabilities of the raw and of the search value, not a scalar.
- **The network id per ply**, and a handshake between server and trainer, so that a change of
  code or checkpoint during a run cannot produce a mixed record. Dai shogi's run 5 crashed on
  this.
- **A guard for the two GPUs.** Every script that touches CUDA should refuse to start if more
  than one GPU is visible. `az/measure/bench_ops.py` does.
- **A cost for evaluation.** A match game is as long as a self-play game. 200 games against a
  fixed opponent at 64 simulations cost as many evaluations as about 300 self-play games at
  the mixed budget, two hours of size L. The plan should say how often.
- **Milestones that count all games.** M1 and M2 count "decisive games". An agent that wins 9
  of 10 decided games and lets 90 others run to the limit passes. In dai shogi the cap games
  were the problem, so the milestone should not leave them out: count all games, state the
  limit, and report how long the won games took.
- **One source for the piece descriptor.** The table of 3.1 should be generated from
  `taikyoku_pieces.json` by the same script that makes the engine's tables, with a checked-in
  copy and an "up to date" test, as for `piece_data.inc`.
- **The value head's royal slots.** Up to three royals a side means six slots with a presence
  mask, and an order for them that does not depend on the frame.

### 2.7 Over-engineered, or early

- **The size ladder as a Phase 0 subject.** Four sizes, three trunks and three runtimes is a
  matrix of 36. The speeds are measured now; what is left is quality at one size.
- **TensorRT.** Not before a main run exists whose throughput it would improve.
- **Shared memory as a fallback for TCP.** It will not be needed (question 6).
- **The bare-royal table at the leaves.** It is correct and free, and it answers 1 position in
  thousands of games. I would wire it in when the search exists, not design around it.
- **Nine capabilities in section 9.** Starts from any position, truncation flags and stored
  values are needed from the first day. Adjudication with an audit share, the archive with
  "search disagreement", and playout cap variants can wait until a run shows the need.

### 2.8 Smaller points on the inputs

- **3.1, descriptors.** Good. The tier must stay in it (range captures depend on it). The
  provisional piece value is an input that will be refitted: store the table in the
  checkpoint, so that a network is always fed the values it was trained with.
- **3.2, count planes.** Add, from the same two move lists, the value of the cheapest attacker
  of each square for each side. A count does not say whether a Pawn or a Lion attacks.
- **3.2, last move.** With starts from archived positions there is no last move. The planes
  must be allowed to be empty, and the network should see that case in training.
- **3.3, plies since the last capture or promotion.** Good, and it is exactly what the engine's
  repetition history already tracks.

## 3. Facts checked now

All programs are in `az/measure/`. Full output: `az/measure/results/engine.md` and
`az/measure/results/gpu_ops.md`.

### 3.1 Legal moves in random-play games

10,000 games of the engine's random player with the mate checker, 10,000 with `--avoid`
(limit 10,000 plies), and two stress tests of 2,000 games of 4,000 plies in which nothing is
ever captured ("quiet"; "quiet+" also promotes half of the time).

| | random | `--avoid` | quiet | quiet+ |
| --- | --- | --- | --- | --- |
| positions | 10,341,061 | 11,407,858 | 8,000,000 | 8,000,000 |
| pieces on the board, mean | 435 | 422 | 804 | 804 |
| legal moves, mean | 1,430 | 1,433 | 1,117 | 1,135 |
| median | 1,414 | 1,423 | 1,165 | 1,180 |
| 90 % of the positions have at most | 1,937 | 1,943 | 1,356 | 1,392 |
| 99 % | 2,431 | 2,433 | 1,479 | 1,527 |
| 99.9 % | 2,837 | 2,835 | 1,573 | 1,623 |
| 99.99 % | 3,179 | 3,199 | 1,662 | 1,701 |
| maximum | 3,770 | 4,040 | 1,827 | 1,837 |
| positions with more than 2,048 moves | 6.3 % | 6.5 % | none | none |
| emptied squares in all moves of a position, mean | 439 | 421 | 1,816 | 1,864 |
| the same, maximum | 2,479 | 2,501 | 2,907 | 2,678 |
| emptied squares of one move, maximum | 35 | 35 | 32 | 29 |
| moves that capture nothing | 86.2 % | 86.5 % | 60.5 % | 58.5 % |
| moves with more than one landing | 0.20 % | 0.19 % | 1.77 % | 1.67 % |
| promoting moves | 3.8 % | 3.7 % | 5.0 % | 3.1 % |
| positions with a pass among the legal moves | 80 % | 79 % | 98.5 % | 98.5 % |

By ply, the mean rises from 1,057 in the first 250 plies to about 1,670 between plies 1,250
and 1,750 and falls after that. The largest counts come between plies 500 and 1,750. The
position with 4,040 moves is in `results/engine.md`.

### 3.2 Cost per position, one thread

20,000 positions sampled from each kind of game. Microseconds per position:

| operation | random | `--avoid` | quiet |
| --- | --- | --- | --- |
| one legal move list | 27 | 26 | 36 |
| two move lists (the mover's, and the opponent's with the side to move switched) and the four count planes of 3.2 | 59 | 58 | 82 |
| make and unmake of every legal move | 41 | 40 | 50 |
| royal-safety pass of 6.2: make, `canCaptureAllRoyals`, unmake, for every legal move | 189 | 215 | 166 |
| the same pass with a second test per move: does it give check | 325 | 377 | 279 |
| per-royal test: after every legal move, how many of the mover's royals can be captured | 1,838 | 1,746 | 2,821 |
| the same with the possible attackers of each royal listed once per position | 313 | 300 | 567 |
| `findWinIn1`, then `findWinIn3` if there is none | 348 | 369 | 406 |
| "defended" by pairwise attack tests, mover's pieces only (no generator change) | 272 | 260 | 757 |
| legal moves per position in the sample | 1,428 | 1,430 | 1,117 |

- **Two move lists and the count planes of 3.2:** 59 µs in random play, 82 µs with all 804
  pieces on the board. The estimate was 50 µs. This is the two generations and four count
  arrays, not the whole encoder.
- **The royal-safety pass** and the per-royal test: see question 4 and 2.1.
- **A second test per move, "gives check"**, adds about as much as the first.
- What the design needs for every evaluated position (the two move lists and planes, the
  safety pass, the per-royal test with listed attackers, the check flag) adds up to about
  0.7 ms: 1.4 cores at 2,000 evaluations per second.

### 3.3 PyTorch and CUDA on the RTX 3090

It works. Python 3.14.4, PyTorch 2.15.0 with CUDA 13.2 and cuDNN 9.26, in `.venv` in the
repository (not committed), driver 620.73. With `CUDA_DEVICE_ORDER=PCI_BUS_ID
CUDA_VISIBLE_DEVICES=0` PyTorch sees one device, "NVIDIA GeForce RTX 3090", 23.6 GiB. Every
GPU command of this review ran with these two variables, one at a time; the second card was
never used.

### 3.4 Speed of the layers on the 3090

Not asked for, but it replaces the estimates of 4.2 and answers questions 2 and 7. Layers with
random weights, no encoder, no heads; inference in fp16, batch 256.

| size | width, blocks, attention layers | design's estimate | no attention | attention | attention with offset bias | training at batch 256, positions per second | training, peak memory |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S | 128, 8, 2 | 6,000 | 12,882 | 7,888 | 5,891 | 1,333 to 2,165 | 4.3 to 7.4 GiB |
| M | 192, 12, 3 | 2,200 | 4,568 | 3,251 | 2,638 | 641 to 916 | 9.0 to 11.9 GiB |
| L | 256, 16, 4 | 1,000 | 2,549 | 1,902 | 1,610 | 404 to 544 | 15.3 to 18.0 GiB |
| XL | 384, 20, 5 | 400 | 1,066 | 808 | 760 | out of memory (192 to 228 at batch 128) | 14.2 to 15.4 GiB at batch 128 |

The four speed columns are evaluations per second. The ranges in the training columns are with
and without the offset bias.

| layer, width 256 | multiply-adds per position | positions per second | multiply-adds per second |
| --- | --- | --- | --- |
| bottleneck block | 467 million | 41,200 | 19 × 10¹² |
| plain block, two 3×3 at full width | 1,529 million | 19,700 | 30 × 10¹² |
| attention, inner width 128 | 600 million | 29,700 | 18 × 10¹² |
| the same with offset bias | 600 million | 17,300 | 10 × 10¹² |
| dai shogi transformer block, 8 heads | 1,879 million | 12,300 | 23 × 10¹² |

- The engine timings of 3.2 ran with the machine idle. During this GPU benchmark one CPU thread
  of another job was busy; I do not expect that to matter on 32 cores.
- The times of the layers add up: the stacks run within 1 % of the sum of their layers.
- Batch size hardly matters between 64 and 1,024.
- A plain block costs 2.1 bottleneck blocks in time and has 3.3 times the multiply-adds. The
  bottleneck saves less time than its count suggests.
- The transformer trunk at 256 × 6 would run at about 2,050 evaluations per second and train
  462 positions per second at batch 128 (9.5 GiB).
- `torch.compile`: size L, 2,438 evaluations per second against 1,902.

## 4. Phase 0: plan and time

### What is already done

- Item 2 (statistics of legal moves, captured squares, request size): part 3.1 and question 3.
- Most of item 4 (speed): part 3.4. Left: the speed with the real stem and heads, and the
  round trip through the server.

### What I would change

1. **Add a step 0: the engine additions**, each an addition without a change of behaviour, and
   each needing your agreement: move generation for either side; the report of friendly
   blockers (question 5); the repetition query (question 8); the per-royal attack test with a
   list of possible attackers (question 4).
2. **Add a baseline player** (2.2) before the probes, and take the probe data from its games
   as well as from random play.
3. **Piece values** from mobility in real positions first, regression second (2.6).
4. **Probe tasks:** keep the four, add "a royal is captured within 16 plies, and whose". Say
   in the report that the value probe on random games is a test of seeing royal accidents.
5. **One size, three trunks, planes on and off.** Size S; R, H and T; R and H each with and
   without the engine planes and with and without φ(m). Equal GPU time per run.
6. **A decision at the end**, not only a table: go on with the design as amended, or not.

### Plan and time

Times are my estimates for the work as I would do it here, with the engine as it is. The GPU
hours are the part that cannot be compressed.

| step | content | work | machine time |
| --- | --- | --- | --- |
| 0 | Engine additions with tests; all golden data and the Lean comparison repeated | half a day | minutes |
| 1 | Baseline player; its matches against both random players; piece values from mobility | half a day | 1 hour, CPU |
| 2 | Encoder in C++ (descriptors generated from the JSON, planes, global features, move list in canonical order) with a C interface for Python, the slow Python reference for tests, the rotated-twin test | one day | minutes |
| 3 | Data: 20,000 games of each random player and of the baseline player; labels for the probes (win in 3 mined from about 10 million positions) | a quarter of a day | 2 hours, CPU |
| 4 | The three trunks at size S, the ragged move scorer, the probe heads, a training script | one day | minutes |
| 5 | Probe runs: 3 trunks, and for R and H the two ablations: 7 runs of 1.5 hours | a quarter of a day | 11 hours, GPU |
| 6 | Speed with stem and heads, `torch.compile`, round trip through a server with the real request format | half a day | 1 hour, GPU |
| 7 | Report with the recommendation | half a day | |

**About four working days, and one night of GPU time.** The risk is in step 2: the encoder is
the part where a silent mistake costs most later, and I would rather spend a second day on
its tests than save it. With that reserve, five days.

Phase 0 needs no decision from you beyond the engine additions of step 0. The points where I
would like your answer before Phase 0 ends are: single royals as features (2.1), the baseline
player and whether its knowledge may enter the agent (2.2), the two limits (question 9,
point 2), and the size of the first run (2.5).
