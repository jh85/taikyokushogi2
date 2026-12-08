#!/usr/bin/env python3
"""GPU timings of the layer types of docs/az_design_v0.1.md, section 4, on a 36 x 36 board.

Not a network: layers with random weights, timed one kind at a time, and then stacked in the
numbers of the size ladder (4.2) to see whether the times add up. No encoder, no heads.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 python az/measure/bench_ops.py > az/measure/results/gpu_ops.md

The script refuses to run unless exactly one GPU is visible.
"""

import argparse
import sys
import time

import torch
import torch.nn as nn
import torch.nn.functional as F

N = 36
L = N * N


class Bottleneck(nn.Module):
    """1x1 down to half width, two 3x3, 1x1 up, as in 4.1 (normalisation folded into the convolutions)."""

    def __init__(self, c):
        super().__init__()
        h = c // 2
        self.a = nn.Conv2d(c, h, 1)
        self.b = nn.Conv2d(h, h, 3, padding=1)
        self.c = nn.Conv2d(h, h, 3, padding=1)
        self.d = nn.Conv2d(h, c, 1)

    def forward(self, x):
        y = F.relu(self.a(x))
        y = F.relu(self.b(y))
        y = F.relu(self.c(y))
        return F.relu(x + self.d(y))

    @staticmethod
    def muladds(c):
        h = c // 2
        return L * (c * h + 9 * h * h * 2 + h * c)


class Plain(nn.Module):
    """Two 3x3 convolutions at full width (trunk R of 4.1 without its pooling)."""

    def __init__(self, c):
        super().__init__()
        self.a = nn.Conv2d(c, c, 3, padding=1)
        self.b = nn.Conv2d(c, c, 3, padding=1)

    def forward(self, x):
        return F.relu(x + self.b(F.relu(self.a(x))))

    @staticmethod
    def muladds(c):
        return L * 9 * c * c * 2


class BoardAttention(nn.Module):
    """Self-attention over the 1,296 squares inside a convolutional trunk, with a reduced inner width.
    bias: 'none', or 'offset' (a learned value per head and per offset between the two squares)."""

    def __init__(self, c, inner, heads, bias):
        super().__init__()
        self.heads, self.inner, self.bias = heads, inner, bias
        self.norm = nn.GroupNorm(1, c)
        self.qkv = nn.Conv2d(c, 3 * inner, 1)
        self.out = nn.Conv2d(inner, c, 1)
        if bias == "offset":
            self.table = nn.Parameter(torch.zeros(heads, (2 * N - 1) ** 2))
            ys, xs = torch.meshgrid(torch.arange(N), torch.arange(N), indexing="ij")
            y, x = ys.reshape(-1), xs.reshape(-1)
            idx = (y[:, None] - y[None, :] + N - 1) * (2 * N - 1) + (x[:, None] - x[None, :] + N - 1)
            self.register_buffer("idx", idx)

    def forward(self, x):
        b, c, h, w = x.shape
        q, k, v = self.qkv(self.norm(x)).reshape(b, 3, self.heads, self.inner // self.heads, h * w).unbind(1)
        q, k, v = (t.transpose(-1, -2) for t in (q, k, v))          # b, heads, L, d
        mask = self.table[:, self.idx].to(q.dtype) if self.bias == "offset" else None
        y = F.scaled_dot_product_attention(q, k, v, attn_mask=mask)
        y = y.transpose(-1, -2).reshape(b, self.inner, h, w)
        return x + self.out(y)

    @staticmethod
    def muladds(c, inner):
        return L * (c * 3 * inner + inner * c) + 2 * L * L * inner


class TransformerBlock(nn.Module):
    """One block of the dai shogi network (az/model.py) on 1,296 tokens: trunk T of 4.1."""

    def __init__(self, d, heads):
        super().__init__()
        self.n1 = nn.RMSNorm(d)
        self.attn = nn.MultiheadAttention(d, heads, batch_first=True)
        self.n2 = nn.RMSNorm(d)
        self.ffn = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(), nn.Linear(4 * d, d))

    def forward(self, x):
        h = self.n1(x)
        x = x + self.attn(h, h, h, need_weights=False)[0]
        return x + self.ffn(self.n2(x))

    @staticmethod
    def muladds(d):
        return L * (4 * d * d + 8 * d * d) + 2 * L * L * d


def sync():
    torch.cuda.synchronize()


def time_inference(net, x, seconds=1.5):
    """-> (positions per second, peak MiB) in half precision, inference mode."""
    net = net.half().eval()
    x = x.half()
    with torch.inference_mode():
        for _ in range(3):
            net(x)
        sync()
        torch.cuda.reset_peak_memory_stats()
        n, t0 = 0, time.perf_counter()
        while True:
            net(x)
            n += 1
            if n % 4 == 0:
                sync()
                if time.perf_counter() - t0 > seconds:
                    break
        sync()
        dt = time.perf_counter() - t0
    return n * x.shape[0] / dt, torch.cuda.max_memory_allocated() / 2**20


def time_training(net, x, steps=8):
    """-> (positions per second, peak MiB) for forward + backward + AdamW under fp16 autocast."""
    net = net.float().train()
    x = x.float()
    opt = torch.optim.AdamW(net.parameters(), lr=1e-4)
    scaler = torch.amp.GradScaler("cuda")

    def step():
        opt.zero_grad(set_to_none=True)
        with torch.autocast("cuda", dtype=torch.float16):
            loss = net(x).float().square().mean()
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()

    for _ in range(2):
        step()
    sync()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    for _ in range(steps):
        step()
    sync()
    dt = time.perf_counter() - t0
    return steps * x.shape[0] / dt, torch.cuda.max_memory_allocated() / 2**20


def guarded(f, *a, **k):
    try:
        return f(*a, **k)
    except torch.OutOfMemoryError:
        torch.cuda.empty_cache()
        return None
    finally:
        torch.cuda.empty_cache()


def fmt(v, digits=0):
    return "out of memory" if v is None else f"{v:,.{digits}f}"


def board(batch, c, tokens=False):
    if tokens:
        return torch.randn(batch, L, c, device="cuda")
    return torch.randn(batch, c, N, N, device="cuda").contiguous(memory_format=torch.channels_last)


def conv_net(layers):
    return nn.Sequential(*layers).cuda().to(memory_format=torch.channels_last)


def ladder(c, blocks, attn, bias, inner_div=2, heads=4):
    """`blocks` bottleneck blocks with an attention layer after every fourth, as in 4.2."""
    layers = []
    for i in range(blocks):
        layers.append(Bottleneck(c))
        if attn and (i + 1) % 4 == 0 and (i + 1) // 4 <= attn:
            layers.append(BoardAttention(c, c // inner_div, heads, bias))
    return conv_net(layers)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        sys.exit("exactly one GPU must be visible: set CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0")
    torch.backends.cudnn.benchmark = True
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    p = torch.cuda.get_device_properties(0)
    print("# GPU timings of the layer types of the design, 36 x 36 board\n")
    print(f"Written by `az/measure/bench_ops.py`. {p.name}, {p.total_memory / 2**30:.1f} GiB, one GPU visible. "
          f"PyTorch {torch.__version__}, cuDNN {torch.backends.cudnn.version()}, Python {sys.version.split()[0]}.")
    print("Random weights, eager mode, `channels_last`. Inference in fp16 (weights stored in fp16, `inference_mode`); "
          "training is forward, backward and AdamW under fp16 autocast with a dummy loss.\n")

    widths = [128, 256] if a.quick else [128, 192, 256, 384]
    batches = [256] if a.quick else [64, 256, 1024]

    print("## 1. One layer at a time, inference\n")
    print("Each row is a stack of 8 equal layers; the numbers are per layer. "
          "\"Multiply-adds per second\" is the layer's count times the measured rate.\n")
    print("| layer | width | multiply-adds per position | batch | positions per second per layer | multiply-adds per second | peak MiB |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    per_layer = {}

    def report(name, key, make, muladds, c, tokens=False, bs=batches):
        for b in bs:
            r = guarded(lambda: time_inference(make(), board(b, c, tokens)))
            if r is None:
                print(f"| {name} | {c} | {muladds / 1e6:,.0f} M | {b} | out of memory | | |")
                continue
            rate = r[0] * 8
            per_layer[(key, c, b)] = rate
            print(f"| {name} | {c} | {muladds / 1e6:,.0f} M | {b} | {rate:,.0f} | {rate * muladds / 1e12:.1f} x 10^12 | {r[1]:,.0f} |")

    for c in widths:
        report("bottleneck block", "bneck", lambda: conv_net([Bottleneck(c) for _ in range(8)]), Bottleneck.muladds(c), c)
    for c in widths:
        report("plain block (two 3x3)", "plain", lambda: conv_net([Plain(c) for _ in range(8)]), Plain.muladds(c), c)
    for c in widths:
        for bias in ("none", "offset"):
            report(f"attention, inner width {c // 2}, 4 heads, bias {bias}", "attn-" + bias,
                   lambda: conv_net([BoardAttention(c, c // 2, 4, bias) for _ in range(8)]),
                   BoardAttention.muladds(c, c // 2), c)
    for c in ([256] if a.quick else [128, 256]):
        report("transformer block (dai shogi), 8 heads", "tf",
               lambda: nn.Sequential(*[TransformerBlock(c, 8) for _ in range(8)]).cuda(),
               TransformerBlock.muladds(c), c, tokens=True, bs=[b for b in batches if b <= 256])

    print("\n## 2. The size ladder of 4.2, inference\n")
    print("Bottleneck blocks with an attention layer (inner width = half the width, 4 heads) after every fourth block. "
          "\"Sum of the layers\" is what section 1 predicts for the same batch.\n")
    print("| size | width | blocks | attention layers | bias | batch | positions per second | sum of the layers | peak MiB |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    sizes = [("S", 128, 8, 2), ("L", 256, 16, 4)] if a.quick else [("S", 128, 8, 2), ("M", 192, 12, 3), ("L", 256, 16, 4), ("XL", 384, 20, 5)]
    ladder_rate = {}
    for name, c, blocks, attn in sizes:
        for bias in ("none", "offset", "no attention"):
            for b in ([256] if a.quick else [64, 256]):
                n_attn = 0 if bias == "no attention" else attn
                r = guarded(lambda: time_inference(ladder(c, blocks, n_attn, bias if n_attn else "none"), board(b, c)))
                pred = None
                if ("bneck", c, b) in per_layer and (n_attn == 0 or ("attn-" + bias, c, b) in per_layer):
                    t = blocks / per_layer[("bneck", c, b)] + (n_attn / per_layer[("attn-" + bias, c, b)] if n_attn else 0)
                    pred = 1 / t
                if r:
                    ladder_rate[(name, bias, b)] = r[0]
                print(f"| {name} | {c} | {blocks} | {n_attn} | {bias if n_attn else '-'} | {b} | {fmt(r and r[0])} | {fmt(pred)} | {fmt(r and r[1])} |")

    print("\n## 3. Training: forward, backward and optimizer step\n")
    print("| size | bias | batch | positions per second | peak MiB |")
    print("| --- | --- | --- | --- | --- |")
    for name, c, blocks, attn in sizes:
        for bias in ("none", "offset", "no attention"):
            for b in ([128] if a.quick else [128, 256]):
                n_attn = 0 if bias == "no attention" else attn
                r = guarded(lambda: time_training(ladder(c, blocks, n_attn, bias if n_attn else "none"), board(b, c)))
                print(f"| {name} | {bias if n_attn else 'no attention'} | {b} | {fmt(r and r[0])} | {fmt(r and r[1])} |")
    for c, blocks in ([(256, 6)] if a.quick else [(128, 6), (256, 6), (256, 12)]):
        for b in ([64] if a.quick else [64, 128]):
            r = guarded(lambda: time_training(nn.Sequential(*[TransformerBlock(c, 8) for _ in range(blocks)]).cuda(), board(b, c, True)))
            print(f"| transformer {c} x {blocks} | - | {b} | {fmt(r and r[0])} | {fmt(r and r[1])} |")

    print("\n## 4. `torch.compile`\n")
    try:
        name, c, blocks, attn = sizes[-2] if not a.quick else sizes[-1]
        net = ladder(c, blocks, attn, "none").half().eval()
        x = board(256, c).half()
        compiled = torch.compile(net)
        with torch.inference_mode():
            t0 = time.perf_counter()
            compiled(x)
            sync()
            first = time.perf_counter() - t0
        r = time_inference(compiled, x)
        base = ladder_rate.get((name, "none", 256))
        print(f"Size {name}, bias none, batch 256: {r[0]:,.0f} positions per second compiled "
              f"(eager: {fmt(base)}); the first call took {first:.0f} s.")
    except Exception as e:  # torch.compile may not support this Python or lack a compiler
        print(f"`torch.compile` failed here: {type(e).__name__}: {str(e).splitlines()[0][:200]}")


if __name__ == "__main__":
    main()
