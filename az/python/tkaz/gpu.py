"""The guard every script that touches CUDA calls first.

The machine these scripts were written on has two GPUs, and both under load trip a fuse. A
script therefore refuses to start unless exactly one GPU is visible:

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 .venv/bin/python ...
"""
import sys

import torch


def require_one_gpu():
    if not torch.cuda.is_available():
        sys.exit("no CUDA device is visible")
    n = torch.cuda.device_count()
    if n != 1:
        sys.exit("%d GPUs are visible; run with CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0" % n)
    return torch.device("cuda")
