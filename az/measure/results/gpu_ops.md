# GPU timings of the layer types of the design, 36 x 36 board

Written by `az/measure/bench_ops.py`. NVIDIA GeForce RTX 3090, 23.6 GiB, one GPU visible. PyTorch 2.15.0+cu132, cuDNN 92600, Python 3.14.4.
Random weights, eager mode, `channels_last`. Inference in fp16 (weights stored in fp16, `inference_mode`); training is forward, backward and AdamW under fp16 autocast with a dummy loss.

## 1. One layer at a time, inference

Each row is a stack of 8 equal layers; the numbers are per layer. "Multiply-adds per second" is the layer's count times the measured rate.

| layer | width | multiply-adds per position | batch | positions per second per layer | multiply-adds per second | peak MiB |
| --- | --- | --- | --- | --- | --- | --- |
| bottleneck block | 128 | 117 M | 64 | 97,458 | 11.4 x 10^12 | 93 |
| bottleneck block | 128 | 117 M | 256 | 104,097 | 12.2 x 10^12 | 369 |
| bottleneck block | 128 | 117 M | 1024 | 106,079 | 12.4 x 10^12 | 1,459 |
| bottleneck block | 192 | 263 M | 64 | 52,979 | 13.9 x 10^12 | 140 |
| bottleneck block | 192 | 263 M | 256 | 55,438 | 14.6 x 10^12 | 552 |
| bottleneck block | 192 | 263 M | 1024 | 55,985 | 14.7 x 10^12 | 2,190 |
| bottleneck block | 256 | 467 M | 64 | 40,171 | 18.8 x 10^12 | 188 |
| bottleneck block | 256 | 467 M | 256 | 41,232 | 19.3 x 10^12 | 735 |
| bottleneck block | 256 | 467 M | 1024 | 41,600 | 19.4 x 10^12 | 2,922 |
| bottleneck block | 384 | 1,051 M | 64 | 21,225 | 22.3 x 10^12 | 286 |
| bottleneck block | 384 | 1,051 M | 256 | 21,581 | 22.7 x 10^12 | 1,109 |
| bottleneck block | 384 | 1,051 M | 1024 | 21,682 | 22.8 x 10^12 | 4,386 |
| plain block (two 3x3) | 128 | 382 M | 64 | 64,626 | 24.7 x 10^12 | 86 |
| plain block (two 3x3) | 128 | 382 M | 256 | 65,799 | 25.1 x 10^12 | 329 |
| plain block (two 3x3) | 128 | 382 M | 1024 | 66,208 | 25.3 x 10^12 | 1,301 |
| plain block (two 3x3) | 192 | 860 M | 64 | 31,650 | 27.2 x 10^12 | 132 |
| plain block (two 3x3) | 192 | 860 M | 256 | 32,036 | 27.5 x 10^12 | 498 |
| plain block (two 3x3) | 192 | 860 M | 1024 | 32,290 | 27.8 x 10^12 | 1,954 |
| plain block (two 3x3) | 256 | 1,529 M | 64 | 19,602 | 30.0 x 10^12 | 183 |
| plain block (two 3x3) | 256 | 1,529 M | 256 | 19,681 | 30.1 x 10^12 | 668 |
| plain block (two 3x3) | 256 | 1,529 M | 1024 | 19,793 | 30.3 x 10^12 | 2,612 |
| plain block (two 3x3) | 384 | 3,440 M | 64 | 9,315 | 32.0 x 10^12 | 284 |
| plain block (two 3x3) | 384 | 3,440 M | 256 | 9,363 | 32.2 x 10^12 | 1,015 |
| plain block (two 3x3) | 384 | 3,440 M | 1024 | 9,445 | 32.5 x 10^12 | 3,929 |
| attention, inner width 64, 4 heads, bias none | 128 | 257 M | 64 | 38,835 | 10.0 x 10^12 | 122 |
| attention, inner width 64, 4 heads, bias none | 128 | 257 M | 256 | 41,103 | 10.6 x 10^12 | 489 |
| attention, inner width 64, 4 heads, bias none | 128 | 257 M | 1024 | 41,696 | 10.7 x 10^12 | 1,945 |
| attention, inner width 64, 4 heads, bias offset | 128 | 257 M | 64 | 20,656 | 5.3 x 10^12 | 238 |
| attention, inner width 64, 4 heads, bias offset | 128 | 257 M | 256 | 21,593 | 5.6 x 10^12 | 605 |
| attention, inner width 64, 4 heads, bias offset | 128 | 257 M | 1024 | 21,834 | 5.6 x 10^12 | 2,060 |
| attention, inner width 96, 4 heads, bias none | 192 | 418 M | 64 | 31,783 | 13.3 x 10^12 | 183 |
| attention, inner width 96, 4 heads, bias none | 192 | 418 M | 256 | 33,710 | 14.1 x 10^12 | 733 |
| attention, inner width 96, 4 heads, bias none | 192 | 418 M | 1024 | 34,254 | 14.3 x 10^12 | 2,917 |
| attention, inner width 96, 4 heads, bias offset | 192 | 418 M | 64 | 17,677 | 7.4 x 10^12 | 299 |
| attention, inner width 96, 4 heads, bias offset | 192 | 418 M | 256 | 18,436 | 7.7 x 10^12 | 848 |
| attention, inner width 96, 4 heads, bias offset | 192 | 418 M | 1024 | 18,722 | 7.8 x 10^12 | 3,033 |
| attention, inner width 128, 4 heads, bias none | 256 | 600 M | 64 | 27,935 | 16.8 x 10^12 | 247 |
| attention, inner width 128, 4 heads, bias none | 256 | 600 M | 256 | 29,705 | 17.8 x 10^12 | 974 |
| attention, inner width 128, 4 heads, bias none | 256 | 600 M | 1024 | 30,268 | 18.2 x 10^12 | 3,890 |
| attention, inner width 128, 4 heads, bias offset | 256 | 600 M | 64 | 16,532 | 9.9 x 10^12 | 361 |
| attention, inner width 128, 4 heads, bias offset | 256 | 600 M | 256 | 17,300 | 10.4 x 10^12 | 1,090 |
| attention, inner width 128, 4 heads, bias offset | 256 | 600 M | 1024 | 17,588 | 10.6 x 10^12 | 4,006 |
| attention, inner width 192, 4 heads, bias none | 384 | 1,027 M | 64 | 15,790 | 16.2 x 10^12 | 370 |
| attention, inner width 192, 4 heads, bias none | 384 | 1,027 M | 256 | 16,621 | 17.1 x 10^12 | 1,465 |
| attention, inner width 192, 4 heads, bias none | 384 | 1,027 M | 1024 | 16,784 | 17.2 x 10^12 | 5,837 |
| attention, inner width 192, 4 heads, bias offset | 384 | 1,027 M | 64 | 12,574 | 12.9 x 10^12 | 485 |
| attention, inner width 192, 4 heads, bias offset | 384 | 1,027 M | 256 | 13,102 | 13.5 x 10^12 | 1,581 |
| attention, inner width 192, 4 heads, bias offset | 384 | 1,027 M | 1024 | 13,268 | 13.6 x 10^12 | 5,952 |
| transformer block (dai shogi), 8 heads | 128 | 685 M | 64 | 18,944 | 13.0 x 10^12 | 268 |
| transformer block (dai shogi), 8 heads | 128 | 685 M | 256 | 19,269 | 13.2 x 10^12 | 1,058 |
| transformer block (dai shogi), 8 heads | 256 | 1,879 M | 64 | 12,223 | 23.0 x 10^12 | 540 |
| transformer block (dai shogi), 8 heads | 256 | 1,879 M | 256 | 12,299 | 23.1 x 10^12 | 2,118 |

## 2. The size ladder of 4.2, inference

Bottleneck blocks with an attention layer (inner width = half the width, 4 heads) after every fourth block. "Sum of the layers" is what section 1 predicts for the same batch.

| size | width | blocks | attention layers | bias | batch | positions per second | sum of the layers | peak MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S | 128 | 8 | 2 | none | 64 | 7,447 | 7,486 | 123 |
| S | 128 | 8 | 2 | none | 256 | 7,888 | 7,967 | 489 |
| S | 128 | 8 | 2 | offset | 64 | 5,579 | 5,589 | 162 |
| S | 128 | 8 | 2 | offset | 256 | 5,891 | 5,901 | 528 |
| S | 128 | 8 | 0 | - | 64 | 12,109 | 12,182 | 93 |
| S | 128 | 8 | 0 | - | 256 | 12,882 | 13,012 | 367 |
| M | 192 | 12 | 3 | none | 64 | 3,094 | 3,116 | 188 |
| M | 192 | 12 | 3 | none | 256 | 3,251 | 3,274 | 737 |
| M | 192 | 12 | 3 | offset | 64 | 2,518 | 2,524 | 239 |
| M | 192 | 12 | 3 | offset | 256 | 2,638 | 2,637 | 788 |
| M | 192 | 12 | 0 | - | 64 | 4,367 | 4,415 | 141 |
| M | 192 | 12 | 0 | - | 256 | 4,568 | 4,620 | 554 |
| L | 256 | 16 | 4 | none | 64 | 1,835 | 1,847 | 257 |
| L | 256 | 16 | 4 | none | 256 | 1,902 | 1,913 | 985 |
| L | 256 | 16 | 4 | offset | 64 | 1,563 | 1,562 | 321 |
| L | 256 | 16 | 4 | offset | 256 | 1,610 | 1,615 | 1,049 |
| L | 256 | 16 | 0 | - | 64 | 2,486 | 2,511 | 195 |
| L | 256 | 16 | 0 | - | 256 | 2,549 | 2,577 | 740 |
| XL | 384 | 20 | 5 | none | 64 | 789 | 794 | 400 |
| XL | 384 | 20 | 5 | none | 256 | 808 | 815 | 1,493 |
| XL | 384 | 20 | 5 | offset | 64 | 742 | 746 | 477 |
| XL | 384 | 20 | 5 | offset | 256 | 760 | 764 | 1,570 |
| XL | 384 | 20 | 0 | - | 64 | 1,051 | 1,061 | 305 |
| XL | 384 | 20 | 0 | - | 256 | 1,066 | 1,079 | 1,125 |

## 3. Training: forward, backward and optimizer step

| size | bias | batch | positions per second | peak MiB |
| --- | --- | --- | --- | --- |
| S | none | 128 | 2,114 | 2,222 |
| S | none | 256 | 2,165 | 4,401 |
| S | offset | 128 | 1,280 | 3,840 |
| S | offset | 256 | 1,333 | 7,589 |
| S | no attention | 128 | 3,516 | 1,892 |
| S | no attention | 256 | 3,694 | 3,741 |
| M | none | 128 | 913 | 4,616 |
| M | none | 256 | 916 | 9,197 |
| M | offset | 128 | 630 | 6,139 |
| M | offset | 256 | 641 | 12,164 |
| M | no attention | 128 | 1,342 | 3,934 |
| M | no attention | 256 | 1,356 | 7,840 |
| L | none | 128 | 540 | 7,883 |
| L | none | 256 | 544 | 15,666 |
| L | offset | 128 | 397 | 9,312 |
| L | offset | 256 | 404 | 18,420 |
| L | no attention | 128 | 756 | 6,728 |
| L | no attention | 256 | 776 | 13,363 |
| XL | none | 128 | 228 | 14,518 |
| XL | none | 256 | out of memory | out of memory |
| XL | offset | 128 | 192 | 15,727 |
| XL | offset | 256 | out of memory | out of memory |
| XL | no attention | 128 | 309 | 12,416 |
| XL | no attention | 256 | out of memory | out of memory |
| transformer 128 x 6 | - | 64 | 730 | 2,439 |
| transformer 128 x 6 | - | 128 | 743 | 4,848 |
| transformer 256 x 6 | - | 64 | 459 | 4,877 |
| transformer 256 x 6 | - | 128 | 462 | 9,681 |
| transformer 256 x 12 | - | 64 | 230 | 9,345 |
| transformer 256 x 12 | - | 128 | 231 | 18,554 |

## 4. `torch.compile`

Size L, bias none, batch 256: 2,438 positions per second compiled (eager: 1,902); the first call took 1 s.
