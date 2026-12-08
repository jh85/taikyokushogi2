# Probe runs of Phase 0

Made by `az/scripts/run_probes.sh` and `az/scripts/summarize_probes.py`. Every network is of size S (128 wide;
8 blocks, or 6 transformer layers), trained from scratch on the same sample files for the same time on one RTX 3090,
all tasks together, and scored on games it has not seen. One run each: differences of a point or two are within what
another seed would give.

| run | what | parameters | minutes | positions trained on | positions per second | peak memory |
| --- | --- | --- | --- | --- | --- | --- |
| R | residual blocks only | 1.11 M | 20 | 1.96 M | 1629 | 3.2 GiB |
| H_offset | attention after every 4th block, offset bias | 1.22 M | 20 | 1.08 M | 898 | 5.0 GiB |
| H_embed | the same, position embedding on queries and keys | 1.51 M | 20 | 1.46 M | 1214 | 3.6 GiB |
| H_none | the same, no position information in the attention | 1.18 M | 20 | 1.48 M | 1232 | 3.6 GiB |
| T | transformer, 128 wide, 6 layers | 1.70 M | 20 | 0.96 M | 804 | 5.2 GiB |
| R_noplanes | R without the engine planes | 1.11 M | 20 | 1.91 M | 1593 | 3.2 GiB |
| R_nophi | R without the move features | 1.11 M | 20 | 2.03 M | 1688 | 3.1 GiB |
| H_noplanes | H (offset bias) without the engine planes | 1.22 M | 20 | 1.07 M | 896 | 5.0 GiB |
| H_nophi | H (offset bias) without the move features | 1.22 M | 20 | 1.10 M | 916 | 5.0 GiB |

### Tactics: does the mover have a win in 3?

4635 positions of random games, a third of them with a win in 3 and no win in 1 (exact labels from `findWinIn3`). The policy columns are over the positions with a win. Guessing gives an accuracy of 66.7 %.

| run | AUC | accuracy | a winning move is the top move | in the top 16 | probability on winning moves |
| --- | --- | --- | --- | --- | --- |
| R | 0.9723 | 92.1 % | 86.2 % | 99.9 % | 84.8 % |
| H_offset | 0.9756 | 92.3 % | 88.2 % | 99.9 % | 85.5 % |
| H_embed | 0.9716 | 91.7 % | 87.6 % | 99.9 % | 85.2 % |
| H_none | 0.9732 | 92.1 % | 87.4 % | 99.9 % | 85.6 % |
| T | 0.9594 | 90.8 % | 72.0 % | 99.8 % | 64.0 % |
| R_noplanes | 0.9463 | 89.7 % | 79.8 % | 99.9 % | 75.7 % |
| R_nophi | 0.9734 | 92.1 % | 85.0 % | 99.6 % | 83.7 % |
| H_noplanes | 0.9506 | 89.7 % | 80.2 % | 99.9 % | 74.1 % |
| H_nophi | 0.9750 | 92.3 % | 86.7 % | 99.6 % | 84.6 % |

### Policy: the baseline player's best moves

17735 positions of games of the baseline player against itself. The target is the set of moves the player scores best (it plays one of them at random): 54 % of the legal moves on average, so a uniform guess scores that. The last three columns are over the 3700 positions with at most 4 best moves, where there is something to find.

| run | top move is one of them | probability on them | at most 4 best moves: top move is one | one in the top 16 | probability on them |
| --- | --- | --- | --- | --- | --- |
| R | 87.9 % | 89.6 % | 79.6 % | 95.2 % | 68.3 % |
| H_offset | 88.9 % | 89.0 % | 78.6 % | 95.0 % | 66.8 % |
| H_embed | 88.8 % | 89.6 % | 79.1 % | 95.2 % | 68.2 % |
| H_none | 89.1 % | 89.5 % | 79.4 % | 95.4 % | 68.1 % |
| T | 87.6 % | 88.1 % | 76.9 % | 94.3 % | 63.2 % |
| R_noplanes | 88.2 % | 89.1 % | 78.5 % | 94.7 % | 66.5 % |
| R_nophi | 89.8 % | 89.0 % | 76.1 % | 93.9 % | 65.8 % |
| H_noplanes | 88.7 % | 88.4 % | 77.9 % | 94.2 % | 64.0 % |
| H_nophi | 88.2 % | 88.2 % | 77.7 % | 95.2 % | 66.2 % |

### Value: the winner, from the last 100 plies of a won game

3355, 1682 and 3449 positions. Guessing gives 50 % and a cross-entropy of 0.693.

| run | random games: accuracy | cross-entropy | random against avoid: accuracy | cross-entropy | baseline games: accuracy | cross-entropy |
| --- | --- | --- | --- | --- | --- | --- |
| R | 77.3 % | 0.493 | 82.0 % | 0.448 | 98.0 % | 0.059 |
| H_offset | 77.6 % | 0.481 | 82.0 % | 0.417 | 98.0 % | 0.060 |
| H_embed | 78.4 % | 0.487 | 82.9 % | 0.431 | 97.3 % | 0.072 |
| H_none | 78.7 % | 0.485 | 82.8 % | 0.419 | 97.5 % | 0.065 |
| T | 77.5 % | 0.467 | 82.3 % | 0.409 | 95.8 % | 0.088 |
| R_noplanes | 76.0 % | 0.530 | 81.0 % | 0.450 | 97.2 % | 0.083 |
| R_nophi | 76.4 % | 0.552 | 81.5 % | 0.445 | 96.8 % | 0.069 |
| H_noplanes | 77.0 % | 0.486 | 80.3 % | 0.449 | 97.2 % | 0.072 |
| H_nophi | 77.4 % | 0.468 | 82.8 % | 0.420 | 97.8 % | 0.069 |

### Short horizons, on games of the baseline player

17735 positions. R² is the share of the variance of the (log-scaled) change in material balance that the network explains. A royal of the mover is captured within 16 plies in 2.1 % of the positions and within 64 in 8.0 %.

| run | material over 16 plies: R² | over 64 plies: R² | mover loses a royal within 16: AUC | within 64 | opponent loses a royal within 16: AUC | within 64 |
| --- | --- | --- | --- | --- | --- | --- |
| R | -0.002 | -0.207 | 0.904 | 0.892 | 0.902 | 0.898 |
| H_offset | 0.039 | -0.067 | 0.909 | 0.885 | 0.909 | 0.901 |
| H_embed | 0.014 | -0.131 | 0.910 | 0.889 | 0.902 | 0.896 |
| H_none | 0.015 | -0.116 | 0.909 | 0.892 | 0.901 | 0.899 |
| T | 0.009 | -0.095 | 0.874 | 0.866 | 0.877 | 0.876 |
| R_noplanes | -0.035 | -0.218 | 0.895 | 0.883 | 0.891 | 0.893 |
| R_nophi | 0.026 | -0.206 | 0.905 | 0.887 | 0.901 | 0.898 |
| H_noplanes | 0.023 | -0.065 | 0.889 | 0.876 | 0.885 | 0.890 |
| H_nophi | 0.030 | -0.094 | 0.910 | 0.891 | 0.902 | 0.900 |

### Over time

On the first 4,000 positions of each test file, every 5 minutes of training.

| tactics AUC | 5 min | 10 min | 15 min | 20 min |
| --- | --- | --- | --- | --- |
| R | 0.969 | 0.974 | 0.974 | 0.973 |
| H_offset | 0.961 | 0.972 | 0.975 | 0.976 |
| H_embed | 0.967 | 0.974 | 0.972 | 0.972 |
| H_none | 0.965 | 0.972 | 0.973 | 0.973 |
| T | 0.940 | 0.954 | 0.959 | 0.959 |
| R_noplanes | 0.946 | 0.946 | 0.946 | 0.945 |
| R_nophi | 0.966 | 0.973 | 0.974 | 0.973 |
| H_noplanes | 0.945 | 0.946 | 0.949 | 0.949 |
| H_nophi | 0.963 | 0.972 | 0.975 | 0.975 |

| win-in-3 top move | 5 min | 10 min | 15 min | 20 min |
| --- | --- | --- | --- | --- |
| R | 0.852 | 0.870 | 0.863 | 0.863 |
| H_offset | 0.828 | 0.855 | 0.882 | 0.885 |
| H_embed | 0.832 | 0.876 | 0.885 | 0.880 |
| H_none | 0.827 | 0.873 | 0.873 | 0.881 |
| T | 0.665 | 0.698 | 0.714 | 0.724 |
| R_noplanes | 0.784 | 0.781 | 0.794 | 0.794 |
| R_nophi | 0.838 | 0.863 | 0.864 | 0.856 |
| H_noplanes | 0.751 | 0.789 | 0.798 | 0.798 |
| H_nophi | 0.807 | 0.846 | 0.868 | 0.869 |

| baseline, at most 4 best moves: top move is one | 5 min | 10 min | 15 min | 20 min |
| --- | --- | --- | --- | --- |
| R | 0.772 | 0.794 | 0.782 | 0.804 |
| H_offset | 0.748 | 0.747 | 0.777 | 0.776 |
| H_embed | 0.733 | 0.771 | 0.772 | 0.792 |
| H_none | 0.746 | 0.785 | 0.788 | 0.792 |
| T | 0.713 | 0.751 | 0.752 | 0.765 |
| R_noplanes | 0.730 | 0.765 | 0.776 | 0.778 |
| R_nophi | 0.722 | 0.740 | 0.765 | 0.753 |
| H_noplanes | 0.726 | 0.763 | 0.771 | 0.771 |
| H_nophi | 0.686 | 0.706 | 0.755 | 0.774 |

| value accuracy on random games | 5 min | 10 min | 15 min | 20 min |
| --- | --- | --- | --- | --- |
| R | 0.789 | 0.795 | 0.795 | 0.782 |
| H_offset | 0.791 | 0.775 | 0.787 | 0.791 |
| H_embed | 0.793 | 0.793 | 0.786 | 0.797 |
| H_none | 0.789 | 0.795 | 0.783 | 0.795 |
| T | 0.767 | 0.769 | 0.781 | 0.783 |
| R_noplanes | 0.774 | 0.773 | 0.768 | 0.764 |
| R_nophi | 0.788 | 0.778 | 0.786 | 0.767 |
| H_noplanes | 0.780 | 0.794 | 0.784 | 0.785 |
| H_nophi | 0.778 | 0.784 | 0.786 | 0.793 |

