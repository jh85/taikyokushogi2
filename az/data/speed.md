# Speed with the real request format

NVIDIA GeForce RTX 3090, torch 2.15.0+cu132, one GPU. Positions: 2048 from `az/data/samples/baseline_test.bin` (games of the baseline player), 805 legal moves on average.

## 1. The encoder

| | |
| --- | --- |
| one position on one thread, copy to numpy included | 513 µs |
| legal moves per position | 822 |
| emptied squares per position, all moves together | 270 |
| request: board, planes, global features | 2.6 KB + 18.1 KB + 0.1 KB |
| request: moves (8 bytes each) and emptied squares (4 bytes each) | 7.7 KB |
| reply: one fp16 logit per move, three value logits | 1.7 KB |

## 2. The network: evaluations per second

Whole network (stem, trunk, value and short-horizon heads, move scorer with move features), random weights,
inference in fp16 with `channels_last`, batch 256 of the positions above. Compiled: `torch.compile` of the trunk.

| network | parameters | eager | compiled trunk | eager, without the move scorer | peak memory |
| --- | --- | --- | --- | --- | --- |
| R, size S | 1.1 M | 6820 | 10696 | 8004 | 0.6 GiB |
| H, size S, offset bias | 1.2 M | 4041 | 5473 | 4416 | 0.8 GiB |
| H, size S, position embedding | 1.5 M | 4735 | 7030 | 5261 | 1.0 GiB |
| T, 128 x 6 | 1.7 M | 3174 | 3997 | 3398 | 1.4 GiB |
| H, size M, offset bias | 3.3 M | 1945 | 2617 | 2049 | 1.3 GiB |
| H, size L, offset bias | 7.3 M | 1206 | 1665 | 1251 | 1.7 GiB |
| R, size L | 6.7 M | 1775 | 2612 | 1876 | 1.3 GiB |

## 3. The path of a request

Encode on C++ threads, convert and copy to the GPU, evaluate (H, size S, offset bias), copy the policy and value
logits back to the CPU. One Python thread drives it; batches of 256.

| encoder threads | positions per second, whole path | encode | to the GPU | network and reply |
| --- | --- | --- | --- | --- |
| 8 | 2786 | 26 ms | 3 ms | 63 ms |
| 16 | 2965 | 20 ms | 3 ms | 63 ms |
| 32 | 3058 | 18 ms | 3 ms | 63 ms |

The times are per batch of 256. "To the GPU" includes building the labels of the training code, which a server would not do.

## 4. A loopback socket

A frame of 256 requests is 7.3 MB, its reply 0.42 MB. One round trip over TCP on 127.0.0.1 takes 1.9 ms:
133746 positions per second through one connection, before any work is done on the frame.

## 5. Through a server

A server process with the network; client threads that send request frames (format of the design, 7.2, in
`tkaz/wire.py`) over TCP on loopback and wait for the reply. The server joins the waiting frames into a batch of
up to 512 positions. Frames are encoded beforehand from the positions above, so the encoder is not in these numbers.
Rounds of 10 seconds are repeated until two in a row agree within 5 %; the last one is reported. The mean batch
is over the whole run of a case, warm-up included.

| network | workers | positions per frame | frame | mean batch | evaluations per second |
| --- | --- | --- | --- | --- | --- |
| R, size S | 4 | 128 | 3.71 MB | 255 | 5786 |
| H, size S | 4 | 128 | 3.71 MB | 256 | 3649 |
| H, size S | 16 | 32 | 0.93 MB | 274 | 3640 |
| H, size S | 64 | 4 | 0.12 MB | 234 | 3120 |
| H, size S, compiled trunk | 4 | 128 | 3.71 MB | 256 | 4768 |
| H, size L | 4 | 128 | 3.71 MB | 252 | 1165 |
| H, size L, compiled trunk | 4 | 128 | 3.71 MB | 255 | 1576 |

H is with the offset bias, as in section 2. What the table says:

- The server delivers 85 to 97 % of what the same network does inside one process (section 2, eager: 6820, 4041
  and 1206): the copies and the Python loop cost little.
- Many small frames cost more: 64 connections with 4 positions each reach 86 % of 4 connections with 128.
- `torch.compile` keeps most of its gain through the server (31 % at size S, 35 % at size L), but it compiles the
  trunk again for every new batch size, which takes tens of seconds each time. In the first run of this benchmark
  the measured 10 seconds fell into such a compilation and showed 45 evaluations per second. A server that uses a
  compiled trunk has to pad its batches to a few fixed sizes.

## 6. Worker and server together

The real path, measured on 2026-12-08: `az/python/serve.py` with a size-S network of trunk R with fresh weights
on one GPU, and `tk-az play` with 32 threads of 16 games each: 512 episodes of 40 plies from the initial position,
a quarter of the plies searched in full (16 moves, 64 simulations), the others fast (4 moves, 8 simulations),
root test on. Nothing is trained here.

| | |
| --- | --- |
| evaluations per second | 4,258 |
| plies per second | 173 (15 million a day) |
| evaluations per search | 24.0 |
| positions per frame of a worker thread | 43.8 |
| positions per batch of the server | 422 |
| time of the server in its evaluation step | 118.2 of 118.5 seconds |
| CPU time of the worker | 5 threads busy of 32 |
| root test | 151,656 moves tested, 91 removed (0.06 %) |

- The server is the limit, as expected: the worker's threads wait for it. 4,258 is 74 % of the 5,786 of section 5.
  The positions differ: those of section 5 are spread over whole games, these are the first 40 plies, where a
  position has about 1,000 legal moves to score. The step timed in the server includes joining the frames and the
  copy to the GPU.
- With the stand-in for the network (`--stand-in hash`, the same episodes) the worker alone, encoder and search
  included, does 4,385 evaluations per second on 4 threads, 28,304 on 32 and 34,322 on 64: eight times what one GPU
  evaluates at size S. The encoder becomes the limit only with a network several times faster.
- One of the 512 games ended inside its 40 plies: with fresh weights the range-capturing pieces cut through both
  camps, Gote found a win in 3, Sente had only losing moves, Gote took the last royal. All three were decided by
  the exact part of the search, without the network.

