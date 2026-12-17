"""The network of docs/az_design_v0.3.md: stem, one trunk class for the candidates R, H and T,
the scorer of the legal move list, the value head, the short-term value head and the other
short-horizon heads."""
import math
from dataclasses import asdict, dataclass

import torch
import torch.nn as nn
import torch.nn.functional as F

from . import lib

N = 36
NSQ = N * N

SIZES = {  # width, blocks, attention layers (design 4.2)
    "S": (128, 8, 2), "M": (192, 12, 3), "L": (256, 16, 4), "XL": (384, 20, 5),
}
ENGINE_PLANES = 10      # threat, cheapest, reach and defence planes: the first ten of lib.PLANES
COUNT_PLANES = [0, 1, 4, 5, 6, 8]
THREAT_MOVER, THREAT_OPP = 0, 1                       # planes: moves of a side that capture the piece on the square
G_MATERIAL_MOVER, G_MATERIAL_OPP, G_HANGING_MOVER, G_HANGING_OPP = 18, 19, 22, 23     # global features (encode.h)
PHI = 20                # move features


@dataclass
class Config:
    trunk: str = "H"            # R: residual blocks; H: with attention after every `attn_every` blocks; T: transformer
    width: int = 128
    blocks: int = 8
    attn_every: int = 4         # H only
    attn_pos: str = "offset"    # H only: offset (bias by the offset between two squares), embed (position embedding on queries and keys), none
    heads: int = 4
    t_layers: int = 6           # T only
    policy_dim: int = 64
    use_planes: bool = True     # the engine planes of design 3.2
    use_phi: bool = True        # the move features of design 5.1
    # The value of a royal in the material and hanging sums of the global features. "last": as the encoder
    # sends them, a side's last royal at the value of a last royal (the networks up to stage A of run 1).
    # "flat": every royal at the value it has next to another royal; the network computes the four
    # numbers itself, from the board and the threat planes (tested on 2026-12-10 and not adopted: az/REPORT_restart.md, section 1).
    royal_sums: str = "last"
    # A test (az/REPORT_restart.md, section 18), 0 in every network of the series: a head over this many
    # classes of the plies to the end of the game (az/python/left.py).
    left_classes: int = 0

    @staticmethod
    def of_size(size, trunk="H", **kw):
        width, blocks, _ = SIZES[size]
        return Config(trunk=trunk, width=width, blocks=blocks, **kw)


class ConvBN(nn.Module):
    def __init__(self, cin, cout, k):
        super().__init__()
        self.conv = nn.Conv2d(cin, cout, k, padding=k // 2, bias=False)
        self.bn = nn.BatchNorm2d(cout)

    def forward(self, x):
        return self.bn(self.conv(x))


class Bottleneck(nn.Module):
    """1x1 down to half width, two 3x3, 1x1 up. With `pool`, the mean and the maximum over the board
    of the first 3x3's output are added to it as a bias (KataGo's global pooling)."""

    def __init__(self, c, pool):
        super().__init__()
        h = c // 2
        self.a, self.b, self.c, self.d = ConvBN(c, h, 1), ConvBN(h, h, 3), ConvBN(h, h, 3), ConvBN(h, c, 1)
        self.pool = nn.Linear(2 * h, h) if pool else None
        nn.init.zeros_(self.d.bn.weight)

    def forward(self, x):
        y = F.relu(self.a(x))
        y = F.relu(self.b(y))
        if self.pool is not None:
            g = torch.cat([y.mean((2, 3)), y.amax((2, 3))], 1)
            y = y + self.pool(g.to(y.dtype))[:, :, None, None]
        y = F.relu(self.c(y))
        return F.relu(x + self.d(y))


class BoardAttention(nn.Module):
    """Self-attention over the 1,296 squares, with half the trunk's width inside."""

    def __init__(self, c, heads, pos):
        super().__init__()
        inner = c // 2
        self.heads, self.inner, self.pos = heads, inner, pos
        self.norm = nn.GroupNorm(1, c)
        self.q = nn.Conv2d(c, inner, 1)
        self.k = nn.Conv2d(c, inner, 1)
        self.v = nn.Conv2d(c, inner, 1)
        self.out = nn.Conv2d(inner, c, 1)
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.out.bias)
        if pos == "offset":
            self.table = nn.Parameter(torch.zeros(heads, (2 * N - 1) ** 2))
            ys, xs = torch.meshgrid(torch.arange(N), torch.arange(N), indexing="ij")
            y, x = ys.reshape(-1), xs.reshape(-1)
            self.register_buffer("idx", (y[:, None] - y[None, :] + N - 1) * (2 * N - 1) + (x[:, None] - x[None, :] + N - 1),
                                 persistent=False)
        elif pos == "embed":
            self.embed = nn.Parameter(torch.randn(1, c, N, N) * 0.02)

    def forward(self, x):
        b = x.shape[0]
        h = self.norm(x)
        hp = h + self.embed.to(h.dtype) if self.pos == "embed" else h
        split = lambda t: t.reshape(b, self.heads, self.inner // self.heads, NSQ).transpose(-1, -2)
        q, k, v = split(self.q(hp)), split(self.k(hp)), split(self.v(h))
        mask = self.table[:, self.idx].to(q.dtype) if self.pos == "offset" else None
        y = F.scaled_dot_product_attention(q, k, v, attn_mask=mask)
        return x + self.out(y.transpose(-1, -2).reshape(b, self.inner, N, N))


class TransformerBlock(nn.Module):
    """One block of the dai shogi network on 1,296 tokens."""

    def __init__(self, d, heads):
        super().__init__()
        self.n1, self.n2 = nn.RMSNorm(d), nn.RMSNorm(d)
        self.attn = nn.MultiheadAttention(d, heads, batch_first=True)
        self.ffn = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(), nn.Linear(4 * d, d))

    def forward(self, x):
        h = self.n1(x)
        x = x + self.attn(h, h, h, need_weights=False)[0]
        return x + self.ffn(self.n2(x))


class Net(nn.Module):
    def __init__(self, cfg, tables):
        """tables: dict with descriptor (tokens x features), value (tokens), last_royal, promotion (tokens)."""
        super().__init__()
        self.cfg = cfg
        c, d = cfg.width, cfg.policy_dim
        desc = torch.as_tensor(tables["descriptor"], dtype=torch.float32)
        value = torch.as_tensor(tables["value"], dtype=torch.float32)
        promo = torch.as_tensor(tables["promotion"], dtype=torch.long)
        self.register_buffer("desc", desc)
        self.register_buffer("royal", desc[:, 1 + 56 + 32 + 20 + 3 + 5] > 0)          # the royal flag of the own block
        self.register_buffer("mine", desc[:, 0] > 0)
        # value gained by promoting, in the units of a value code (log2(1 + v) / 16 * 16 / 255)
        gain = torch.where(promo > 0, value[promo] - value, torch.zeros_like(value)).clamp(min=0)
        self.register_buffer("promo_gain", torch.log2(1 + gain) / 12)
        ys, xs = torch.meshgrid(torch.arange(N), torch.arange(N), indexing="ij")
        geo = torch.stack([(ys < 11).float(), (ys >= N - 11).float(), ys / (N - 1.0), xs / (N - 1.0)]).reshape(1, 4, NSQ)
        self.register_buffer("geo", geo, persistent=False)
        if cfg.royal_sums not in ("last", "flat"):
            raise ValueError("royal_sums is last or flat")
        self.register_buffer("piece_value", value.double(), persistent=False)
        self.last_royal_value = float(tables["last_royal"])
        # ---- stem
        self.token = nn.Linear(desc.shape[1], c)
        self.piece = nn.Embedding(desc.shape[0], c)
        nn.init.zeros_(self.piece.weight)
        self.plane = nn.Linear(len(lib.PLANES) + 4, c)
        self.glob = nn.Linear(26, c)
        # ---- trunk
        if cfg.trunk == "T":
            self.pos = nn.Parameter(torch.randn(1, NSQ, c) * 0.02)
            self.layers = nn.ModuleList([TransformerBlock(c, cfg.heads) for _ in range(cfg.t_layers)])
            self.final = nn.RMSNorm(c)
        else:
            self.stem_bn = nn.BatchNorm2d(c)
            layers = []
            for i in range(cfg.blocks):
                layers.append(Bottleneck(c, pool=i % 2 == 1))
                if cfg.trunk == "H" and cfg.attn_every and (i + 1) % cfg.attn_every == 0:
                    layers.append(BoardAttention(c, cfg.heads, cfg.attn_pos))
            self.layers = nn.ModuleList(layers)
        # ---- policy: scorer of the legal move list
        self.q, self.k = nn.Linear(c, d), nn.Linear(c, d)
        self.qp, self.kp = nn.Linear(c, d), nn.Linear(c, d)
        self.qc, self.kc = nn.Linear(c, d), nn.Linear(c, d)
        self.u = nn.Parameter(torch.randn(3, d) * 0.02)       # in place of q, q_p (unused), q_c for a returning move
        self.kbar = nn.Linear(c, 3 * d)                       # from the trunk's mean: the "square" of a returning move
        self.phi = nn.Sequential(nn.Linear(PHI, 64), nn.ReLU(), nn.Linear(64, 64), nn.ReLU(), nn.Linear(64, 1))
        # ---- value and the other heads: board mean and maximum, global features, six royal slots
        self.slot = nn.Linear(c, 32)
        pooled = 2 * c + 26 + 6 * 33
        self.body = nn.Sequential(nn.Linear(pooled, 256), nn.ReLU())
        self.value = nn.Linear(256, 3)        # win, draw, loss for the mover
        self.tactic = nn.Linear(256, 1)       # the mover has a win in 3
        self.material = nn.Linear(256, 2)     # change of the material balance over 16 and 64 plies
        self.royals = nn.Linear(256, 4)       # mover loses a royal within 16, 64; opponent loses one within 16, 64
        self.short = nn.Linear(256, 3)        # the short-term value: win, draw, loss over the next plies
        self.fate = nn.Linear(c, 1)           # per square: the piece on it is captured within the fate horizon
        # ---- a test, in no network of the series: the plies to the end of the game, and what the server
        # answers as the nearness of a win (nearness()). near_mode is set by the one who loads the network.
        self.near_mode = None
        if cfg.left_classes > 0:
            self.left = nn.Linear(256, cfg.left_classes)
            self.register_buffer("left_centers", torch.zeros(cfg.left_classes))      # log2 of the plies of each class

    # -- pieces of forward

    def trunk(self, board, planes, glob):
        """board: (B, 1296) long; planes: (B, 14, 1296) uint8; glob: (B, 26). Returns (B, 1296, C) and the float planes."""
        cfg = self.cfg
        p = planes.float()
        counts = torch.log1p(p) / math.log(256.0)
        feats = p / 255.0
        feats[:, COUNT_PLANES] = counts[:, COUNT_PLANES]
        net_in = feats
        if not cfg.use_planes:
            net_in = feats.clone()
            net_in[:, :ENGINE_PLANES] = 0
        x = self.token(self.desc[board]) + self.piece(board)
        x = x + self.plane(torch.cat([net_in, self.geo.expand(p.shape[0], -1, -1)], 1).transpose(1, 2))
        x = x + self.glob(glob)[:, None, :]
        if cfg.trunk == "T":
            x = x + self.pos
            for layer in self.layers:
                x = layer(x)
            return self.final(x), feats
        x = x.transpose(1, 2).reshape(-1, cfg.width, N, N).contiguous(memory_format=torch.channels_last)
        x = F.relu(self.stem_bn(x))
        for layer in self.layers:
            x = layer(x)
        return x.flatten(2).transpose(1, 2), feats

    def score_moves(self, f, feats, board, mv):
        """Logit of every move of the batch. mv: dict with batch, from, to, flags, ncap, royals_captured,
        royals_after (one entry per move) and cap_move, cap_sq (one per emptied square)."""
        b = f.shape[0]
        d = self.cfg.policy_dim
        mean = f.mean(1)
        kbar = self.kbar(mean).reshape(b, 3, d)
        u = self.u.to(f.dtype)

        def table(lin, extra):      # (B, 1297, d): one row per square, and the row of a returning move
            return torch.cat([lin(f), extra[:, None, :]], 1)

        mb, mf, mt = mv["batch"], mv["from"], mv["to"]
        flags = mv["flags"]
        promote = (flags & lib.FLAG_PROMOTE).bool()
        returning = (flags & lib.FLAG_RETURNING).bool()
        q = table(self.q, u[0].expand(b, -1))
        k = table(self.k, kbar[:, 0])
        logit = (q[mb, mf] * k[mb, mt]).sum(-1)
        qp = self.qp(f)
        kp = self.kp(f)
        pm = promote.nonzero().squeeze(1)
        logit = logit.index_add(0, pm, (qp[mb[pm], mf[pm]] * kp[mb[pm], mt[pm]]).sum(-1))
        qc = table(self.qc, u[2].expand(b, -1))
        kc = self.kc(f)
        cm, cs = mv["cap_move"], mv["cap_sq"]
        cb = mb[cm]
        logit = logit.index_add(0, cm, (qc[cb, mf[cm]] * kc[cb, cs]).sum(-1))
        if not self.cfg.use_phi:
            return logit
        return logit + self.phi(self.move_features(feats, board, mv).to(f.dtype)).squeeze(-1)

    def move_features(self, feats, board, mv):
        """phi(m): gathered from the planes at the start, the end and the emptied squares of a move."""
        mb, mf, mt = mv["batch"], mv["from"], mv["to"]
        flags = mv["flags"]
        promote = (flags & lib.FLAG_PROMOTE).float()
        returning = (flags & lib.FLAG_RETURNING).bool()
        here = (~returning).float()
        f0 = mf.clamp(max=NSQ - 1)
        t0 = mt.clamp(max=NSQ - 1)
        P = {name: feats[:, i] for i, name in enumerate(lib.PLANES)}
        at_f = lambda name: P[name][mb, f0] * here
        at_t = lambda name: P[name][mb, t0] * here
        code_value = lambda c: torch.pow(2.0, c * (255.0 / 16.0)) - 1        # a value plane back to a value
        # what the move takes: enemy pieces, and its own (a range capture)
        cm, cs = mv["cap_move"], mv["cap_sq"]
        cb = mb[cm]
        cap_value = code_value(P["value"][cb, cs])
        cap_mine = self.mine[board[cb, cs]].float()
        zeros = torch.zeros(mb.shape[0], device=mb.device, dtype=cap_value.dtype)
        took = zeros.index_add(0, cm, cap_value * (1 - cap_mine))
        lost = zeros.index_add(0, cm, cap_value * cap_mine)
        mover_token = board[mb, f0]
        mover_value = code_value(P["value"][mb, f0]) * here
        gain = self.promo_gain[mover_token] * promote * here
        mover_after = mover_value + (torch.pow(2.0, gain * 12) - 1)
        # can the opponent capture on the destination: by landing there if it is empty, by a recapture if it holds its piece
        dest_enemy = ((board[mb, t0] > lib.NNOT) & ~returning).float()
        attacked = torch.where(dest_enemy > 0, P["def_opp"][mb, t0], P["reach_opp"][mb, t0]) * here
        attacked = torch.where(returning, zeros, attacked)
        exchange = took - lost - torch.where(attacked > 0, mover_after, zeros)
        slog = lambda x: torch.sign(x) * torch.log2(1 + x.abs()) / 12
        landings = ((flags >> lib.FLAG_LANDINGS_SHIFT) & 3).float() / 3
        cols = [
            slog(took), slog(lost), slog(mover_value), gain, slog(exchange),
            attacked, torch.where(dest_enemy > 0, P["def_value_opp"][mb, t0], P["cheap_opp"][mb, t0]) * here,
            at_t("reach_mover"), at_f("threat_opp"), at_f("cheap_opp"), at_f("def_mover"), at_t("threat_mover"),
            mv["royals_captured"].float(), mv["royals_after"].float() / 2,
            (flags & lib.FLAG_CHECK).bool().float(), (flags & lib.FLAG_PASS).bool().float(), returning.float(), promote,
            landings, torch.log1p(mv["ncap"].float()) / 4,
        ]
        return torch.stack(cols, 1)

    def sums(self, board, planes, flat=True):
        """The material of the mover and of the opponent, and the value of the pieces of each that a move of
        the other side captures: (B, 4), as the global features 18, 19, 22, 23 send them (log2(1 + v) / 16).
        flat: every royal at its ordinary value; otherwise a side's only royal at the value of a last
        royal, which is what the encoder computes."""
        with torch.autocast(board.device.type, enabled=False):
            occupied = board > 0
            mine = self.mine[board]
            theirs = occupied & ~mine
            v = self.piece_value[board]
            if not flat:
                royal = self.royal[board]
                for side in (mine, theirs):
                    alone = (royal & side).sum(1, keepdim=True) == 1
                    v = torch.where(royal & side & alone, torch.full_like(v, self.last_royal_value), v)
            hit_mine, hit_theirs = planes[:, THREAT_OPP] > 0, planes[:, THREAT_MOVER] > 0
            total = torch.stack([(v * mine).sum(1), (v * theirs).sum(1), (v * (mine & hit_mine)).sum(1), (v * (theirs & hit_theirs)).sum(1)], 1)
            return (torch.log2(1 + total) / 16).float()

    def globals_of(self, board, planes, glob):
        """The global features as this network reads them."""
        if self.cfg.royal_sums == "last":
            return glob
        glob = glob.float().clone()
        glob[:, [G_MATERIAL_MOVER, G_MATERIAL_OPP, G_HANGING_MOVER, G_HANGING_OPP]] = self.sums(board, planes)
        return glob

    def pooled(self, f, board, glob):
        b = f.shape[0]
        royal = self.royal[board]
        mine = self.mine[board]
        order = torch.arange(NSQ, 0, -1, device=f.device)
        slots = []
        for side in (mine, ~mine):
            score, idx = ((royal & side).long() * order).topk(3, dim=1)      # the first three royals in square order
            present = (score > 0).to(f.dtype)
            vec = self.slot(torch.gather(f, 1, idx[:, :, None].expand(-1, -1, f.shape[2]))) * present[:, :, None]
            slots += [vec.reshape(b, -1), present]
        x = torch.cat([f.mean(1), f.amax(1), glob.to(f.dtype)] + slots, 1)
        return self.body(x)

    def forward(self, batch):
        glob = self.globals_of(batch["board"], batch["planes"], batch["global"])
        f, feats = self.trunk(batch["board"], batch["planes"], glob)
        h = self.pooled(f, batch["board"], glob)
        out = {"value": self.value(h), "tactic": self.tactic(h).squeeze(-1), "material": self.material(h), "royals": self.royals(h),
               "short": self.short(h), "fate": self.fate(f).squeeze(-1)}
        if self.cfg.left_classes > 0:
            out["left"] = self.left(h)
        if "moves" in batch:
            out["policy"] = self.score_moves(f, feats, batch["board"], batch["moves"])
        return out

    def nearness(self, out):
        """For the test of the bonus for the nearer win (SearchParams::nearSlope): [n, 2], how near a win is
        for the mover and for the opponent, higher is nearer, from the outputs of forward(). By near_mode:
        "left": minus the mean of log2(plies to the end) under the head, the same for both sides;
        "royal16", "royal64": the probability that a royal of the other side is captured within that many
        plies. Without a mode: zeros."""
        mode = self.near_mode
        if mode == "left":
            m = (torch.softmax(out["left"].float(), 1) * self.left_centers).sum(1)
            return torch.stack([-m, -m], 1)
        if mode in ("royal16", "royal64"):
            p = torch.sigmoid(out["royals"].float())            # mover within 16, 64; opponent within 16, 64
            k = 0 if mode == "royal16" else 1
            return torch.stack([p[:, 2 + k], p[:, k]], 1)
        if mode is not None:
            raise ValueError("unknown nearness %r" % mode)
        return torch.zeros(out["value"].shape[0], 2, device=out["value"].device)

    def config_dict(self):
        return asdict(self.cfg)


def segment_log_softmax(logits, batch, n):
    """log-softmax of the moves of each position. logits, batch: one entry per move; n: number of positions."""
    logits = logits.float()
    top = torch.full((n,), -1e30, device=logits.device).scatter_reduce(0, batch, logits, "amax")
    z = logits - top[batch]
    total = torch.zeros(n, device=logits.device).index_add(0, batch, z.exp())
    return z - total.log()[batch]
