"""Images on the GPU: all words of a table are kept as small gray tensors; every random change is computed on the GPU.

Needed because the CPUs of both machines are slow (shared server) or few (Kaggle). Used by all three trainers.
"""
import hashlib
import os

import cv2
import numpy as np
import torch
import torch.nn.functional as F

import common as C

HS, WS = 128, 640  # canvas of the stored images
DEV = "cuda" if torch.cuda.is_available() else "cpu"
GPU = torch.cuda.get_device_name(0) if DEV == "cuda" else "cpu"
# number format: half precision on a T4 or P100, bfloat16 on newer cards and on processors that support it, else 32 bits
_AMX = DEV == "cpu" and any(x in open("/proc/cpuinfo").read() for x in ("amx_bf16", "avx512_bf16"))
DT = torch.float16 if any(x in GPU for x in ("T4", "P100")) else torch.bfloat16 if DEV == "cuda" or _AMX else torch.float32


def autocast():
    return torch.autocast(DEV, dtype=DT, enabled=DT != torch.float32)


def peak():
    return torch.cuda.max_memory_allocated() / 2**30 if DEV == "cuda" else 0.0


class Bank:
    """Gray images (N, 1, 128, 640) with their true size, paper color, kind (rx: squashed to a square) and text."""

    def __init__(self, items):
        n = len(items)
        self.x = torch.empty((n, 1, HS, WS), dtype=torch.uint8)
        self.size, self.bg, self.rx, self.text = torch.empty((n, 2)), torch.empty(n), torch.zeros(n, dtype=torch.bool), []
        for i, (g, kind, text) in enumerate(items):
            g = C.read_gray(g) if isinstance(g, str) else g
            h, w = g.shape
            s = min(HS / h, WS / w)
            if (h, w) != (HS, HS):
                g = cv2.resize(g, (max(8, min(WS, round(w * s))), max(8, min(HS, round(h * s)))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            b = C.background(g)
            c = np.full((HS, WS), b, np.uint8)
            c[:g.shape[0], :g.shape[1]] = g
            self.x[i, 0], self.size[i], self.bg[i], self.rx[i] = torch.from_numpy(c), torch.tensor([g.shape[1], g.shape[0]]), b, kind == "rx"
            self.text.append(text)

    def __len__(self):
        return len(self.text)

    def batch(self, idx, dev=DEV):
        idx = torch.as_tensor(idx)
        return self.x[idx].to(dev, non_blocking=True).float(), self.size[idx].to(dev), self.bg[idx].to(dev), self.rx[idx].to(dev), [self.text[i] for i in idx.tolist()]


def _draw(job):
    """Worker: draw a list of synthetic words."""
    n, seed, fonts, brand, generic, labels = job
    s, rng, items = C.Synth(fonts, brand, generic, labels or brand[:1]), np.random.default_rng([seed, 77]), []
    for _ in range(n):
        t = s.text(rng)
        while not labels and t == brand[0]:
            t = s.text(rng)
        g = s.draw(t, rng)
        sq = rng.random() < 0.6
        items.append((cv2.resize(g, (HS, HS), interpolation=cv2.INTER_AREA) if sq else g, "rx" if sq else "dhp", t))
    return items


def synthetic(n, brand, generic, labels, font_dir, cache_dir, seed=0):
    """n synthetic words; 60% are squashed to a square like RxHandBD. Drawn once in parallel, then cached."""
    from concurrent.futures import ProcessPoolExecutor
    key = hashlib.sha1(repr((n, seed, len(brand), len(generic), sorted(labels), "v3")).encode()).hexdigest()[:12]
    p, part = f"{cache_dir}/synthetic_{key}.pt", 500
    if os.path.exists(p):
        return torch.load(p, weights_only=False)
    fonts = C.fetch_fonts(font_dir)
    jobs = [(min(part, n - i), seed * 1000 + i // part, fonts, brand, generic, labels) for i in range(0, n, part)]
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as ex:
        b = Bank([x for q in ex.map(_draw, jobs) for x in q])
    os.makedirs(cache_dir, exist_ok=True)
    torch.save(b, p + f".{os.getpid()}"), os.replace(p + f".{os.getpid()}", p)
    return b


# views at test time: (stretch of rx images, share of the canvas that the word may fill)
VIEWS = ((2.4, 0.97), (1.9, 0.92), (3.0, 0.97))
SQUARE_VIEWS = ((0, 1.0), (0, 0.93), (0, 1.05))


def render(b, hw, train=False, view=0, square=False, gen=None):
    """Gray images (B, 1, H, W), 0..255. square: the word is squashed to fill the canvas, as TrOCR does."""
    x, size, bg, rx, _ = b
    B, (H, W), dev = len(x), hw, x.device

    def u(lo, hi, *s):
        return torch.rand((B, *s), device=dev, generator=gen) * (hi - lo) + lo

    def on(p):
        return torch.rand(B, device=dev, generator=gen) < p
    stretch, fill = (SQUARE_VIEWS if square else VIEWS)[view]
    r = size[:, 0] / size[:, 1]
    m = u(0.82, 1.03) if train else torch.full((B,), fill, device=dev)
    if square:
        hb, wb = H * m, W * m * (u(0.85, 1.1) if train else 1.0)
    else:
        a = torch.where(rx, u(1.7, 3.3) if train else torch.full_like(r, stretch), (r * (u(0.78, 1.28) if train else stretch / 2.4)).clamp(1.2, 6.0))
        hb = H * m
        wb = hb * a
        k = (W * m / wb).clamp(max=1.0)
        hb, wb = hb * k, wb * k
    yy, xx = torch.meshgrid(torch.arange(H, device=dev) + 0.5 - H / 2, torch.arange(W, device=dev) + 0.5 - W / 2, indexing="ij")
    xx, yy = xx[None].expand(B, -1, -1), yy[None].expand(B, -1, -1)
    if train:
        amp = (u(0.01, 0.035) * H * on(0.35))[:, None, None]
        d = F.interpolate(torch.randn((B, 2, 4, 9), device=dev, generator=gen), size=(H, W), mode="bicubic", align_corners=False)
        d = d / d.abs().amax((2, 3), keepdim=True)
        xx, yy = xx + d[:, 0] * amp, yy + d[:, 1] * amp
        geo = on(0.85).float()
        t, sh = torch.deg2rad(u(-6, 6)) * geo, u(-0.25, 0.25) * geo
        xx, yy = xx - (u(-0.04, 0.04) * W * geo)[:, None, None], yy - (u(-0.06, 0.06) * H * geo)[:, None, None]
        c, s = torch.cos(t)[:, None, None], torch.sin(t)[:, None, None]
        xx, yy = c * xx + s * yy, -s * xx + c * yy
        xx = xx - sh[:, None, None] * yy
    px = (xx / wb[:, None, None] + 0.5) * size[:, 0, None, None]
    py = (yy / hb[:, None, None] + 0.5) * size[:, 1, None, None]
    grid = torch.stack([2 * px / WS - 1, 2 * py / HS - 1], -1)
    bgv = bg[:, None, None, None]
    out = F.grid_sample(x - bgv, grid, mode="bilinear", padding_mode="zeros", align_corners=False) + bgv
    if not train:
        return out.clamp(0, 255)
    v = lambda t: t[:, None, None, None]  # noqa: E731
    k = 2 * int(torch.randint(1, 3 if H >= 160 else 2, (1,), device=dev, generator=gen)) + 1
    q = torch.rand(B, device=dev, generator=gen)
    thick, thin = -F.max_pool2d(-out, k, 1, k // 2), F.max_pool2d(out, 3, 1, 1)
    out = torch.where(v(q < 0.18), thick, torch.where(v(q > 0.88), thin, out))
    light = F.interpolate(torch.rand((B, 1, 3, 4), device=dev, generator=gen), size=(H, W), mode="bicubic", align_corners=False)
    out = torch.where(v(on(0.3)), out * (v(u(0.55, 1.0)) + v(u(0, 0.3)) * (light - 0.5)), out)
    out = torch.where(v(on(0.6)), (out - 127) * v(u(0.6, 1.3)) + 127 + v(u(-25, 25)), out)
    out = out + torch.randn_like(out) * v(u(0, 9) * on(0.3))
    f = float(torch.rand(1, device=dev, generator=gen)) * 0.35 + 0.25
    low = F.interpolate(F.interpolate(out, scale_factor=f, mode="bilinear", antialias=True, recompute_scale_factor=True), size=(H, W), mode="bilinear", align_corners=False)
    out = torch.where(v(on(0.3)), low, out)
    line = (torch.arange(H, device=dev)[None, :, None] - (u(0.05, 0.98) * H)[:, None, None] - (u(-0.06, 0.06))[:, None, None] * torch.arange(W, device=dev)[None, None, :]).abs() < u(0.6, 2.5)[:, None, None]
    out = torch.where(v(on(0.12)) & line[:, None], v(u(40, 200)), out)
    return out.clamp(0, 255)
