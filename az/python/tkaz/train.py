"""The trainer (docs/az_training_v0.2.md, 4 and 5): batches of rows with their targets, the losses,
one optimiser step, and the scores of a network on rows it was not trained on."""
import math
import queue
import threading
from dataclasses import asdict, dataclass

import numpy as np
import torch
import torch.nn.functional as F

from . import lib, model, records
from .rows import NSQ, ROW_POLICY, ROW_SET, ROW_SHORT, ROW_VALUE, SOURCE_BASELINE

G_ROYALS_MOVER, G_ROYALS_OPP = 0, 3               # global features: one-hot, the side has 1, 2, 3 or more royals
G_MATERIAL_MOVER, G_MATERIAL_OPP = 18, 19          # global features: log2(1 + material) / 16, royals included
DISTANCES = [(0, 64), (64, 256), (256, 1024), (1024, 1 << 30)]     # classes of the plies to the end
DISTANCE_NAMES = ["64", "256", "1024", "more"]


@dataclass
class Losses:
    """The weights of the losses and how the rows carry them."""
    policy: float = 1.0
    value: float = 1.0
    short: float = 0.25
    royal: float = 0.5
    fate: float = 0.0               # candidate (training v0.2, 4.3); the head is there either way
    value_fraction: float = 0.25    # the share of the rows of a batch that carry the value loss, drawn anew in every batch
    flagged_value_rows: bool = False    # stage A: the rows flagged ROW_VALUE carry it instead
    epsilon: float = 0.1            # a set of target moves is mixed with the uniform distribution over all legal moves
    cut_weight: bool = False        # weight 1 - boot on the value loss of a row (rows next to a cut count little)
    selfplay_policy: bool = True    # False, an experiment: the rows of self-play carry no policy loss


def targets_of(rows, policy, enc, w, rng):
    """The targets of a batch as numpy arrays. rows: ROW records; policy: their policy targets as stored;
    enc: the encoding of their positions (for the move counts)."""
    n = len(rows)
    begin = enc["move_begin"]
    counts = np.diff(begin)
    flags = rows["flags"]
    target = np.zeros(int(begin[-1]), np.float32)
    has_policy = (flags & ROW_POLICY) != 0
    if not w.selfplay_policy:
        has_policy &= rows["source"] == SOURCE_BASELINE
    for i in np.nonzero(has_policy)[0]:
        k = int(counts[i])
        if flags[i] & ROW_SET:
            target[begin[i]:begin[i + 1]] = w.epsilon / k
            target[begin[i] + policy[i].astype(np.int64)] += (1 - w.epsilon) / len(policy[i])
        else:
            if len(policy[i]) != k:
                raise ValueError("a row has a policy target for %d moves and %d legal moves" % (len(policy[i]), k))
            target[begin[i]:begin[i + 1]] = policy[i].view(np.float16)
    if w.flagged_value_rows:
        value_weight = ((flags & ROW_VALUE) != 0).astype(np.float32)
    else:
        value_weight = (rng.random(n) < w.value_fraction).astype(np.float32)
    if w.cut_weight:
        value_weight = value_weight * (1 - rows["boot"])
    gote = rows["sample"]["stm"] == 1
    fate = np.where(gote[:, None], rows["fate"][:, ::-1], rows["fate"])      # to the mover's frame
    return {
        "policy_target": target, "policy_rows": has_policy,
        "value_target": rows["value"], "value_weight": value_weight,
        "short_target": rows["short"], "short_rows": (flags & ROW_SHORT) != 0,
        "royal_target": (rows["royal"] == 1).astype(np.float32), "royal_known": rows["royal"] != 2,
        "fate_target": (fate == 2).astype(np.float32), "fate_known": (fate == 1) | (fate == 2),
    }


def to_torch(enc, targets, device):
    """(batch for the network, targets), on `device`."""
    t = lambda a, dtype=None: torch.as_tensor(np.ascontiguousarray(a if dtype is None else a.astype(dtype))).to(device, non_blocking=True)
    n = len(enc["board"])
    counts = np.diff(enc["move_begin"])
    moves = {
        "batch": t(np.repeat(np.arange(n), counts)),
        "from": t(enc["from"], np.int64), "to": t(enc["to"], np.int64),
        "flags": t(enc["flags"], np.int64), "ncap": t(enc["ncap"], np.int64),
        "royals_captured": t(enc["royals_captured"], np.int64), "royals_after": t(enc["royals_after"], np.int64),
        "cap_move": t(enc["cap_move"]), "cap_sq": t(enc["cap_sq"], np.int64),
    }
    batch = {"board": t(enc["board"], np.int64), "planes": t(enc["planes"]), "global": t(enc["global"]), "moves": moves}
    return batch, ({k: t(v) for k, v in targets.items()} if targets is not None else None)


def soft_cross_entropy(logits, target):
    """Per row: minus the sum of target times log-softmax."""
    return -(target * F.log_softmax(logits.float(), 1)).sum(1)


def losses(out, batch, t, w):
    """The losses of a batch, each already divided as the training method says: the policy loss by the rows
    that have a policy target; the value and the short-term loss by all rows of the batch, as dai shogi's
    --value-fraction does; the royal loss by the labels that are known; piece fate summed over the squares
    of a position and divided by the rows."""
    n = batch["board"].shape[0]
    mb = batch["moves"]["batch"]
    logp = model.segment_log_softmax(out["policy"], mb, n)
    r = {}
    r["policy"] = -(t["policy_target"] * logp).sum() / t["policy_rows"].sum().clamp(min=1)
    r["value"] = (soft_cross_entropy(out["value"], t["value_target"]) * t["value_weight"]).sum() / n
    r["short"] = (soft_cross_entropy(out["short"], t["short_target"]) * t["short_rows"]).sum() / n
    known = t["royal_known"]
    r["royal"] = (F.binary_cross_entropy_with_logits(out["royals"].float(), t["royal_target"], reduction="none") * known).sum() / known.sum().clamp(min=1)
    known = t["fate_known"]
    r["fate"] = (F.binary_cross_entropy_with_logits(out["fate"].float(), t["fate_target"], reduction="none") * known).sum() / n
    return r


def total_loss(ls, w):
    return w.policy * ls["policy"] + w.value * ls["value"] + w.short * ls["short"] + w.royal * ls["royal"] + w.fate * ls["fate"]


# ---------------------------------------------------------------- batches

class Window:
    """What batches are drawn from: blocks of rows, each with a weight. A row is drawn by first drawing a
    block by its weight and then a row of it (or of the given rows of it), uniformly."""

    def __init__(self):
        self.parts = []

    def add(self, block, weight=None, indices=None, limit=None):
        """indices: the rows of the block to draw from (default: all, or the first `limit`)."""
        size = len(indices) if indices is not None else min(len(block), limit) if limit is not None else len(block)
        if size > 0:
            self.parts.append((block, float(size if weight is None else weight), indices, size))
        return self

    def rows(self):
        return sum(p[3] for p in self.parts)

    def sample(self, rng, n):
        """(rows, policy targets) of n rows."""
        weight = np.array([p[1] for p in self.parts])
        split = rng.multinomial(n, weight / weight.sum())
        got, policy = [], []
        for (block, _w, indices, size), k in zip(self.parts, split):
            if k == 0:
                continue
            pick = rng.integers(0, size, k)
            r, p = block.take(pick if indices is None else indices[pick])
            got.append(r)
            policy += p
        return np.concatenate(got), policy


class Loader:
    """Random batches from a window, with their positions encoded and their targets built on background threads."""

    def __init__(self, window, batch_size, w, seed=0, workers=4, threads=8, prefetch=8):
        self.window, self.batch_size, self.w = window, batch_size, w
        self.q = queue.Queue(prefetch)
        self.stop = False
        self.error = None
        self.threads = [threading.Thread(target=self._work, args=(seed * 1000 + i, threads), daemon=True) for i in range(workers)]
        for th in self.threads:
            th.start()

    def _work(self, seed, threads):
        try:
            rng = np.random.default_rng(seed)
            enc = lib.Encoder(threads=threads)
            while not self.stop:
                rows, policy = self.window.sample(rng, self.batch_size)
                e = enc.encode(rows["sample"])
                item = (e, targets_of(rows, policy, e, self.w, rng))
                while not self.stop:
                    try:
                        self.q.put(item, timeout=0.5)
                        break
                    except queue.Full:
                        pass
        except Exception as e:      # the training loop is told
            self.error = e

    def next(self, device):
        while True:
            if self.error is not None:
                raise self.error
            try:
                e, targets = self.q.get(timeout=1.0)
                return to_torch(e, targets, device)
            except queue.Empty:
                pass

    def close(self):
        self.stop = True
        for th in self.threads:
            th.join()


# ---------------------------------------------------------------- the optimiser

class Trainer:
    """AdamW with weight decay on the matrices, mixed precision, gradient clipping."""

    def __init__(self, net, device, lr=1e-3, weight_decay=0.01, clip=2.0):
        self.net, self.device, self.clip, self.lr = net, device, clip, lr
        decay = [p for p in net.parameters() if p.ndim > 1]
        rest = [p for p in net.parameters() if p.ndim <= 1]
        self.opt = torch.optim.AdamW([{"params": decay, "weight_decay": weight_decay}, {"params": rest, "weight_decay": 0.0}], lr=lr)
        self.scaler = torch.amp.GradScaler(device.type, enabled=device.type == "cuda")
        self.steps = 0

    def set_lr(self, lr):
        self.lr = lr
        for g in self.opt.param_groups:
            g["lr"] = lr

    def step(self, batch, targets, w):
        """One step. Returns the losses as floats."""
        self.net.train()
        with torch.autocast(self.device.type, dtype=torch.float16, enabled=self.device.type == "cuda"):
            out = self.net(batch)
        ls = losses(out, batch, targets, w)
        loss = total_loss(ls, w)
        self.opt.zero_grad(set_to_none=True)
        self.scaler.scale(loss).backward()
        self.scaler.unscale_(self.opt)
        torch.nn.utils.clip_grad_norm_(self.net.parameters(), self.clip)
        self.scaler.step(self.opt)
        self.scaler.update()
        self.steps += 1
        r = {k: float(v.detach()) for k, v in ls.items()}
        r["total"] = float(loss.detach())
        return r

    def checkpoint(self, extra=None):
        """What a checkpoint file holds; the server reads "config" and "state" of it."""
        return dict({"config": self.net.config_dict(), "state": self.net.state_dict(), "optimizer": self.opt.state_dict(),
                     "scaler": self.scaler.state_dict(), "steps": self.steps, "lr": self.lr}, **(extra or {}))

    def restore(self, ck):
        self.net.load_state_dict(ck["state"])
        if "optimizer" in ck:
            self.opt.load_state_dict(ck["optimizer"])
            self.scaler.load_state_dict(ck["scaler"])
            self.steps = ck.get("steps", 0)
            self.set_lr(ck.get("lr", self.lr))


# ---------------------------------------------------------------- scores

def auc(score, positive):
    """Area under the ROC curve, ties counted half; nan if a class is missing."""
    score, positive = np.asarray(score, np.float64), np.asarray(positive, bool)
    pos, neg = int(positive.sum()), int((~positive).sum())
    if pos == 0 or neg == 0:
        return float("nan")
    _, inverse, counts = np.unique(score, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    rank = (ends - (counts - 1) / 2.0)[inverse]             # the mean rank of a group of equal scores, from 1
    return float((rank[positive].sum() - pos * (pos + 1) / 2) / (pos * neg))


def entropy_of_mean(target):
    """The loss of the best constant guess against soft targets: the entropy of their mean."""
    m = np.clip(np.asarray(target, np.float64).mean(0), 1e-12, 1)
    return float(-(m * np.log(m)).sum())


def material_of(enc, surplus=None):
    """Mover's material less the opponent's, from the global features: the sums of the piece values, with
    every royal at the value it has while its side has another (lib.material_for_prediction)."""
    g = enc["global"]
    surplus = lib.last_royal_surplus() if surplus is None else surplus
    side = lambda material, one_royal: np.exp2(16.0 * g[:, material].astype(np.float64)) - 1 - np.where(g[:, one_royal] > 0.5, surplus, 0.0)
    return side(G_MATERIAL_MOVER, G_ROYALS_MOVER) - side(G_MATERIAL_OPP, G_ROYALS_OPP)


def result_scores(value, material, result, plies_to_end, prefix=""):
    """How well a value (W - L for the mover) and material predict the real result of decided games, in
    classes of the distance to the end; and the calibration of the value. result: +1, 0, -1 for the mover."""
    r = {}
    decided = result != 0
    for name, (lo, hi) in zip(DISTANCE_NAMES, DISTANCES):
        sel = decided & (plies_to_end > lo) & (plies_to_end <= hi)
        r[prefix + "auc_value_" + name] = auc(value[sel], result[sel] > 0)
        r[prefix + "auc_material_" + name] = auc(material[sel], result[sel] > 0)
        r[prefix + "n_" + name] = int(sel.sum())
    r[prefix + "auc_value"] = auc(value[decided], result[decided] > 0)
    r[prefix + "auc_material"] = auc(material[decided], result[decided] > 0)
    r[prefix + "n"] = int(decided.sum())
    # calibration: by the value expected, (W - L + 1) / 2, in ten classes; the share of the points actually won
    expected = (np.asarray(value, np.float64) + 1) / 2
    actual = (np.asarray(result, np.float64) + 1) / 2
    table = []
    for b in range(10):
        sel = (expected >= b / 10) & ((expected < (b + 1) / 10) | (b == 9))
        table.append([int(sel.sum()), float(expected[sel].mean()) if sel.any() else float("nan"),
                      float(actual[sel].mean()) if sel.any() else float("nan")])
    r[prefix + "calibration"] = table
    return r


@torch.no_grad()
def evaluate(net, device, block, indices, w, batch_size=256, threads=24, real_results=None):
    """Scores of the network on rows of a block (`indices` into it), in evaluation mode.

    Against the targets: the losses as in training (the value loss on all rows), the loss of the best
    constant guess for the value and the short-term value, the AUC of the royal heads and of piece fate,
    how often the first choice is a target move. Against real results, on the rows for which
    real_results[i] is true (default: the rows of stage A): the scores of result_scores."""
    was_training = net.training
    net.eval()
    enc = lib.Encoder(threads=threads)
    rng = np.random.default_rng(0)
    acc = {}

    def add(key, values):
        acc.setdefault(key, []).append(np.asarray(values))

    w_all = Losses(**dict(asdict(w), value_fraction=1.0, flagged_value_rows=False, cut_weight=False))
    sums, rows_seen = {}, 0
    for a in range(0, len(indices), batch_size):
        rows, policy = block.take(indices[a:a + batch_size])
        e = enc.encode(rows["sample"])
        tn = targets_of(rows, policy, e, w_all, rng)
        batch, t = to_torch(e, tn, device)
        with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            out = net(batch)
        n = len(rows)
        ls = losses(out, batch, t, w_all)
        for k, v in ls.items():
            scale = {"policy": int(tn["policy_rows"].sum()), "royal": int(tn["royal_known"].sum())}.get(k, n)
            sums[k] = sums.get(k, 0.0) + float(v) * scale
            sums[k + "_n"] = sums.get(k + "_n", 0) + scale
        rows_seen += n
        value = F.softmax(out["value"].float(), 1).cpu().numpy()
        add("value", value[:, 0] - value[:, 2])
        add("value_target", rows["value"])
        add("material", material_of(e))
        add("result", rows["sample"]["result"])
        add("plies_to_end", rows["plies_to_end"])
        add("source", rows["source"])
        short = rows["flags"] & ROW_SHORT != 0
        add("short_target", rows["short"][short])
        add("royal_score", out["royals"].float().cpu().numpy())
        add("royal", rows["royal"])
        # policy: the first choice, and the probability on the target set or on the target's first choice
        mb = batch["moves"]["batch"]
        logits = out["policy"].float()
        logp = model.segment_log_softmax(logits, mb, n)
        top = torch.full((n,), -1e30, device=device).scatter_reduce(0, mb, logits, "amax")
        first = logits >= top[mb]
        target = t["policy_target"]
        ttop = torch.zeros(n, device=device).scatter_reduce(0, mb, target, "amax")
        is_set = torch.as_tensor((rows["flags"] & ROW_SET) != 0, device=device)
        good = torch.where(is_set[mb], target > 0.5 * ttop[mb], target >= ttop[mb]) & (ttop[mb] > 0)
        hit = torch.zeros(n, device=device).index_add(0, mb, (first & good).float()).clamp(max=1)
        mass = torch.zeros(n, device=device).index_add(0, mb, logp.exp() * good.float())
        entropy = -torch.zeros(n, device=device).index_add(0, mb, torch.where(target > 0, target * target.clamp(min=1e-30).log(), torch.zeros_like(target)))
        has = tn["policy_rows"]
        add("policy_hit", hit.cpu().numpy()[has])
        add("policy_mass", mass.cpu().numpy()[has])
        add("policy_entropy", entropy.cpu().numpy()[has])
        add("policy_set", (rows["flags"] & ROW_SET != 0)[has])
        add("policy_set_size", np.array([len(policy[i]) for i in np.nonzero(has)[0]]) / np.maximum(np.diff(e["move_begin"])[has], 1))
        # piece fate on a sample of the known squares
        known = tn["fate_known"]
        pick = known & (rng.random(known.shape) < 0.05)
        add("fate_score", out["fate"].float().cpu().numpy()[pick])
        add("fate", tn["fate_target"][pick])
    cat = {k: np.concatenate(v) for k, v in acc.items()}
    r = {"rows": rows_seen}
    for k in ("policy", "value", "short", "royal", "fate"):
        r["loss_" + k] = sums[k] / max(sums[k + "_n"], 1)
    r["value_constant"] = entropy_of_mean(cat["value_target"])
    if len(cat["short_target"]):
        r["short_constant"] = entropy_of_mean(cat["short_target"])
    for h, name in enumerate(("mover16", "mover64", "opp16", "opp64")):
        known = cat["royal"][:, h] != 2
        r["royal_auc_" + name] = auc(cat["royal_score"][known, h], cat["royal"][known, h] == 1)
        r["royal_rate_" + name] = float((cat["royal"][known, h] == 1).mean()) if known.any() else float("nan")
    r["fate_auc"] = auc(cat["fate_score"], cat["fate"] > 0.5)
    r["fate_rate"] = float(cat["fate"].mean()) if len(cat["fate"]) else float("nan")
    if len(cat["policy_hit"]):
        r["policy_first"] = float(cat["policy_hit"].mean())
        r["policy_mass"] = float(cat["policy_mass"].mean())
        r["policy_entropy"] = float(cat["policy_entropy"].mean())
        sharp = cat["policy_set"] & (cat["policy_set_size"] <= 0.02)
        if sharp.any():       # stage A: positions where the baseline's best moves are few
            r["policy_first_sharp"] = float(cat["policy_hit"][sharp].mean())
            r["policy_mass_sharp"] = float(cat["policy_mass"][sharp].mean())
            r["policy_sharp_n"] = int(sharp.sum())
    real = cat["source"] == SOURCE_BASELINE if real_results is None else np.asarray(real_results, bool)
    if real.any():
        r.update(result_scores(cat["value"][real], cat["material"][real], cat["result"][real], cat["plies_to_end"][real], "real_"))
    net.train(was_training)
    return r


def clean(d):
    """A dict of scores with nan as None, for JSON."""
    out = {}
    for k, v in d.items():
        if isinstance(v, float) and math.isnan(v):
            out[k] = None
        elif isinstance(v, list):
            out[k] = [[None if isinstance(x, float) and math.isnan(x) else x for x in row] for row in v]
        else:
            out[k] = v
    return out
