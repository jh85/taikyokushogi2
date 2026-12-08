# Measurements for the AlphaZero design review

Small programs behind the numbers in [`docs/az_design_review.md`](../../docs/az_design_review.md).
They measure; they are not part of an encoder, a network or a search, and they change nothing
in the engine.

| file | what it measures | result |
| --- | --- | --- |
| `measure.cpp` | games of the engine's random players: the number of legal moves per position, the captured squares of the moves, the royals of the side to move, whether (start, end, promotion, emptied squares) is different for every legal move. Then, on one thread: the cost per position of the move lists and count planes of section 3.2 of the design, of the royal-safety pass of 6.2, and of the mate checker | `results/engine.md` |
| `bench_ops.py` | GPU timings of the layer types of section 4 on a 36 × 36 board: bottleneck block, plain block, attention over the 1,296 squares with and without an offset bias, the dai shogi transformer block; then the size ladder of 4.2 as stacks of these layers; training speed and memory | `results/gpu_ops.md` |

## Run

```sh
cmake -S az/measure -B az/measure/build -DCMAKE_BUILD_TYPE=Release
cmake --build az/measure/build -j
az/measure/build/az-measure --games 10000 --stress-games 2000 --sample 20000 > az/measure/results/engine.md

python3 -m venv .venv && .venv/bin/pip install torch numpy
CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python az/measure/bench_ops.py > az/measure/results/gpu_ops.md
```

`az-measure` takes about 18 minutes on 64 threads: the games run on all threads, the timings
on one. The games and every count over all positions depend only on `--seed`. The two checks
made on a share of the positions, and the sample for the timings, also depend on which thread
plays which game, so their counts move a little from run to run. The timings depend on the
machine.

`bench_ops.py` refuses to run unless exactly one GPU is visible. On the machine these results
come from, two GPUs under load trip a fuse, so every GPU command here names one device.
