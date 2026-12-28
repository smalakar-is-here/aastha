"""Shared parts of the handwriting experiments (paper version 8): data, splits, images, synthetic words, candidates.

Two public datasets of handwritten words from Bangladeshi prescriptions:
  rx   RxHandBD (Zenodo 18478741, MIT): 4,463 training and 1,115 test images, 128 x 128, open vocabulary
  dhp  Doctor's Handwritten Prescription BD: 3,120 / 780 / 780 images, 78 medicine names

Rules of the experiments
  * Everything is chosen on training data. For rx: five contiguous blocks of the training images. The images are numbered
    in the order of collection and the official test set is itself one contiguous block, so a random split would be too easy.
    For dhp: the official validation part.
  * Copies of dhp test images are removed from every training set (copies.json, made by duplicates.py). For the selection
    runs, copies of dhp validation images are removed from the training part as well.
  * Test images are read by the final runs only. The jobs store the readings; fuse.py scores them once.
  * Labels are compared without regard to upper and lower case and to repeated spaces. Readers are trained on lower case.
"""
import csv
import glob
import io
import json
import os
import random
import re
import urllib.parse
import urllib.request
import zipfile

import cv2
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

RX_URL = "https://zenodo.org/api/records/18478741/files/RxHandBD.zip/content"
FOLDS = 5
cv2.setNumThreads(0)


def norm(s):
    return " ".join(str(s).lower().split())


# ---------- data ----------
def fetch_rx(target):
    """Download RxHandBD once and return the folder with the label sheets."""
    hit = glob.glob(f"{target}/**/Train_Label.csv", recursive=True)
    if not hit:
        os.makedirs(target, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(RX_URL, timeout=600).read())).extractall(target)
        hit = glob.glob(f"{target}/**/Train_Label.csv", recursive=True)
    return os.path.dirname(hit[0])


def load(rx_dir, dhp_root, copies):
    """All images of both datasets with their split, fold, and the marks for copies."""
    rows = []
    for split, d, c, n in (("train", "Train_Set", "Train_Label.csv", 4463), ("test", "Test_Set", "Test_Labels.csv", 1115)):
        t = pd.read_csv(f"{rx_dir}/{c}").dropna()
        assert len(t) == n, "RxHandBD label sheet changed"
        t = t.sort_values("Images", key=lambda s: s.str.extract(r"(\d+)")[0].astype(int))
        fold = np.empty(n, int)
        for k, idx in enumerate(np.array_split(np.arange(n), FOLDS)):
            fold[idx] = k
        for (a, b), k in zip(t.itertuples(index=False), fold):
            rows.append(("rx", split, a, norm(b), f"{rx_dir}/{d}/{a}", int(k) if split == "train" else -1))
    for d, p, split, n in (("Training", "training", "train", 3120), ("Validation", "validation", "val", 780), ("Testing", "testing", "test", 780)):
        c = glob.glob(f"{dhp_root}/**/{p}_labels.csv", recursive=True)[0]
        t = pd.read_csv(c)
        assert len(t) == n, "DHP-BD label sheet changed"
        for r in t.itertuples(index=False):
            rows.append(("dhp", split, str(r.IMAGE), norm(r.MEDICINE_NAME), os.path.join(os.path.dirname(c), f"{p}_words", str(r.IMAGE)), -1))
    df = pd.DataFrame(rows, columns=["set", "split", "image", "text", "path", "fold"])
    c = json.load(open(copies))
    key = df.split + "/" + df.image
    df["copy_of_test"] = df.set.eq("dhp") & key.isin(c["of_test"])
    df["copy_of_val"] = df.set.eq("dhp") & key.isin(c["of_val"])
    return df


def split(df, job):
    """job 'fold<k>': (training images, images to read). job 'full': everything but the test images, and the test images."""
    rx, dhp = df[df.set == "rx"], df[df.set == "dhp"]
    if job.startswith("fold"):
        k = int(job[4:])
        train = pd.concat([rx[(rx.split == "train") & (rx.fold != k)], dhp[(dhp.split == "train") & ~dhp.copy_of_test & ~dhp.copy_of_val]])
        read = pd.concat([rx[(rx.split == "train") & (rx.fold == k)], dhp[dhp.split == "val"]])
    elif job.startswith("full"):
        train = pd.concat([rx[rx.split == "train"], dhp[(dhp.split != "test") & ~dhp.copy_of_test]])
        read = df[df.split == "test"]
    else:
        raise ValueError(job)
    assert not (set(train.path) & set(read.path)), "a read image is in the training data"
    return train.reset_index(drop=True), read.reset_index(drop=True)


def medicines(path):
    """Brand and generic names of the public medicine list (CC0)."""
    import gzip
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    brand = sorted({norm(r["brand name"]) for r in rows if r["brand name"].strip()})
    gen = sorted({norm(g) for r in rows for g in re.split(r"[+,]", r["generic"]) if 3 < len(g.strip()) < 28})
    return brand, gen


# ---------- images ----------
def read_gray(path):
    return np.asarray(Image.open(path).convert("L"))


def background(g):
    return int(np.median(np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]])))


def shape(g, kind, height=192, stretch=2.4):
    """Undo the squash of rx images approximately (their original proportions are lost); keep dhp proportions within 1.5 and 5."""
    h, w = g.shape
    r = stretch if kind == "rx" else float(np.clip(w / h, 1.5, 5.0)) * stretch / 2.4
    return cv2.resize(g, (max(32, int(round(height * r))), height), interpolation=cv2.INTER_CUBIC if h < height else cv2.INTER_AREA)


def smooth_field(h, w, rng, n=4):
    return cv2.resize(rng.random((n, n)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)


def augment(g, rng):
    """Random but label-preserving changes. No mirror images."""
    h, w = g.shape
    bg = background(g)
    if rng.random() < 0.3:  # pen thickness
        k = np.ones((2, 2) if rng.random() < 0.6 else (3, 3), np.uint8)
        k = np.ones((k.shape[0] * max(1, h // 128), k.shape[1] * max(1, h // 128)), np.uint8)
        g = cv2.erode(g, k) if rng.random() < 0.5 else cv2.dilate(g, k)
    if rng.random() < 0.85:  # rotation, slant, size, position
        a, s, sh = np.deg2rad(rng.uniform(-6, 6)), rng.uniform(0.85, 1.12), rng.uniform(-0.25, 0.25)
        m = np.array([[np.cos(a) * s, (np.sin(a) + sh) * s, 0], [-np.sin(a) * s, np.cos(a) * s, 0]], np.float32)
        c = np.array([w / 2, h / 2], np.float32)
        m[:, 2] = c - m[:, :2] @ c + np.array([rng.uniform(-0.04, 0.04) * w, rng.uniform(-0.07, 0.07) * h])
        g = cv2.warpAffine(g, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=bg)
    if rng.random() < 0.35:  # elastic
        amp = rng.uniform(0.01, 0.035) * h
        dx, dy = (cv2.GaussianBlur(rng.uniform(-1, 1, (h, w)).astype(np.float32), (0, 0), h / 10) for _ in range(2))
        dx, dy = dx / (np.abs(dx).max() + 1e-6) * amp, dy / (np.abs(dy).max() + 1e-6) * amp
        xx, yy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        g = cv2.remap(g, xx + dx, yy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=bg)
    f = g.astype(np.float32)
    if rng.random() < 0.3:  # uneven light, gray paper as in the photographed part of RxHandBD
        f = f * (rng.uniform(0.55, 1.0) + rng.uniform(0, 0.25) * (smooth_field(h, w, rng) - 0.5))
    if rng.random() < 0.6:
        f = (f - 127) * rng.uniform(0.65, 1.3) + 127 + rng.uniform(-25, 25)
    if rng.random() < 0.25:
        f = f + rng.normal(0, rng.uniform(2, 10), f.shape)
    g = np.clip(f, 0, 255).astype(np.uint8)
    if rng.random() < 0.3:  # low resolution
        q = rng.uniform(0.25, 0.6)
        g = cv2.resize(cv2.resize(g, (max(16, int(w * q)), max(16, int(h * q))), interpolation=cv2.INTER_AREA), (w, h), interpolation=cv2.INTER_LINEAR)
    if rng.random() < 0.15:
        g = cv2.GaussianBlur(g, (0, 0), rng.uniform(0.5, 1.8))
    if rng.random() < 0.2:
        g = cv2.imdecode(cv2.imencode(".jpg", g, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(20, 75))])[1], cv2.IMREAD_GRAYSCALE)
    if rng.random() < 0.12:  # a line of the paper or a stray stroke
        y = int(rng.uniform(0.1, 0.95) * h)
        cv2.line(g, (0, y), (w, int(y + rng.uniform(-0.05, 0.05) * h)), int(rng.uniform(40, 200)), int(rng.integers(1, 4)))
    return g


VIEWS = (2.4, 1.9, 3.0)  # horizontal stretch of the three views that are read at test time


def view(path, kind, stretch=2.4, rng=None, height=192):
    """The image as a reader sees it. With rng: a random training view."""
    g = read_gray(path) if isinstance(path, str) else path
    if rng is None:
        return shape(g, kind, height, stretch)
    return augment(shape(g, kind, height, rng.uniform(1.7, 3.3)), rng)


# ---------- synthetic words ----------
FONTS = """Caveat;Caveat Brush;Patrick Hand;Indie Flower;Shadows Into Light;Shadows Into Light Two;Dancing Script;Satisfy;Kalam;Handlee;Gloria Hallelujah;
Covered By Your Grace;Reenie Beanie;Homemade Apple;Rock Salt;Nothing You Could Do;Cedarville Cursive;La Belle Aurore;Over the Rainbow;Just Another Hand;
Architects Daughter;Nanum Pen Script;Bad Script;Mr Dafoe;Sacramento;Marck Script;Zeyada;Waiting for the Sunrise;Swanky and Moo Moo;Sue Ellen Francisco;
Schoolbell;Permanent Marker;Loved by the King;Kristi;Dawning of a New Day;Crafty Girls;Coming Soon;Calligraffitti;Annie Use Your Telescope;Short Stack;
Sedgwick Ave;Gaegu;Hi Melody;Nanum Brush Script;Neucha;Delius;The Girl Next Door;Give You Glory;Walter Turncoat;Just Me Again Down Here;Rancho;
Amatic SC;Pangolin;Mali;Itim;Sriracha;Kavivanar;Merienda;Norican;Damion;Yellowtail;Cookie;Courgette;Allura;Alex Brush;Mr De Haviland;Mrs Saint Delafield;
Meddon;Bilbo;Stalemate;Ruthie;Qwigley;Aguafina Script;Condiment;Arizonia;Rouge Script;League Script;Vibur;Redressed;Julee;Fondamento;
Licorice;Fuzzy Bubbles;Square Peg;Mynerve;Send Flowers;Babylonica;Ole;Comforter;Oooh Baby;Water Brush;Ballet;Gwendolyn;Beau Rivage;Birthstone;
Playpen Sans;Edu SA Beginner;Edu NSW ACT Foundation;Edu TAS Beginner;Edu VIC WA NT Beginner;Edu QLD Beginner;Shantell Sans;Klee One;Yomogi;Zen Kurenaido;
Liu Jian Mao Cao;Long Cang;Zhi Mang Xing;Ma Shan Zheng;Grape Nuts;Gochi Hand;Sue Ellen Francisco;Mansalva;Kolker Brush;Hurricane;Whisper;Inspiration;Caramel""".replace("\n", "").split(";")


def fetch_fonts(target):
    """Handwriting fonts from Google Fonts (open licenses). Missing families are skipped."""
    os.makedirs(target, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor

    def one(name):
        p = f"{target}/{name.replace(' ', '_')}.ttf"
        if os.path.exists(p):
            return p
        for _ in range(3):
            try:
                q = urllib.request.Request("https://fonts.googleapis.com/css?family=" + urllib.parse.quote(name), headers={"User-Agent": "Mozilla/4.0"})
                url = re.search(r"url\((https?://[^)]+)\)", urllib.request.urlopen(q, timeout=30).read().decode())[1]
                data = urllib.request.urlopen(url, timeout=60).read()
                ImageFont.truetype(io.BytesIO(data), 40)
                open(p, "wb").write(data)
                return p
            except Exception:
                pass
        return None
    with ThreadPoolExecutor(8) as ex:
        return sorted(p for p in ex.map(one, dict.fromkeys(FONTS)) if p)


class Synth:
    """Words of the public medicine list and of the current training labels, written in handwriting fonts."""

    def __init__(self, fonts, brand, generic, labels):
        self.fonts, self.brand, self.generic, self.labels, self.cache = fonts, brand, generic, sorted(set(labels)), {}

    def text(self, rng):
        u = rng.random()
        if u < 0.2:
            return self.labels[rng.integers(len(self.labels))]
        w = self.brand[rng.integers(len(self.brand))] if u < 0.88 else self.generic[rng.integers(len(self.generic))]
        if len(w) > 16:
            w = w.split()[0]
        if rng.random() < 0.08:
            w = ("tab. ", "cap. ", "inj. ", "syp. ", "tab ", "cap ")[rng.integers(6)] + w
        elif rng.random() < 0.10:
            w = w + " " + ("5", "10", "20", "25", "40", "50", "100", "120", "150", "250", "500", "mg")[rng.integers(12)]
        return w

    def draw(self, text, rng):
        shown = text if rng.random() < 0.15 else text.upper() if rng.random() < 0.15 else text[:1].upper() + text[1:]
        for _ in range(4):
            key = (int(rng.integers(len(self.fonts))), int(rng.integers(28, 45)) * 2)
            if key not in self.cache:
                self.cache[key] = ImageFont.truetype(self.fonts[key[0]], key[1])
            font = self.cache[key]
            box = font.getbbox(shown)
            if box[2] - box[0] > 10 and box[3] - box[1] > 10:
                break
        gap, jump = rng.uniform(-0.04, 0.10) * font.size, rng.uniform(0, 0.05) * font.size
        if rng.random() < 0.5:  # letters one by one with small irregularities
            width = int(sum(font.getlength(c) + max(gap, -2) for c in shown) + 2 * font.size)
            im = Image.new("L", (width, int(font.size * 2.6)), 255)
            d, x = ImageDraw.Draw(im), font.size * 0.8
            for c in shown:
                d.text((x, font.size * 0.6 + rng.normal(0, jump)), c, font=font, fill=int(rng.integers(0, 60)))
                x += font.getlength(c) + gap
        else:
            im = Image.new("L", (int(font.getlength(shown) + 2 * font.size), int(font.size * 2.6)), 255)
            ImageDraw.Draw(im).text((font.size * 0.8, font.size * 0.6), shown, font=font, fill=int(rng.integers(0, 60)))
        g = np.asarray(im)
        ys, xs = np.where(g < 200)
        if len(ys) < 20:
            return np.full((64, 160), 255, np.uint8)
        m = [int(rng.uniform(0.03, 0.22) * font.size) for _ in range(4)]
        g = g[max(0, ys.min() - m[0]):ys.max() + m[1], max(0, xs.min() - m[2]):xs.max() + m[3]]
        return g


# ---------- candidates ----------
def candidates(hyps, lists, per_hyp=12, keep=24):
    """The hypotheses and the entries of each word list that look most like them."""
    from rapidfuzz import fuzz, process
    out = {}
    for name, words in lists.items():
        hit = {}
        for h in dict.fromkeys(hyps):
            for w, s, _ in process.extract(h, words, scorer=fuzz.ratio, limit=per_hyp) if h else []:
                hit[w] = max(s, hit.get(w, 0))
        out[name] = [w for w, _ in sorted(hit.items(), key=lambda t: (-t[1], t[0]))[:keep]]
    return out


def summary(recs, own, names78):
    """Accuracy on selection data: best reading (raw), best candidate over three views, and how often the truth is among the candidates."""
    out, seen = {}, set(own)
    for s in ("rx", "dhp"):
        q = [d for d in recs if d["set"] == s]
        if not q:
            continue
        raw = np.array([d["hyps"][0][0] == d["gold"] for d in q])
        best = np.array([max(d["ll"], key=lambda c: np.mean(d["ll"][c])) == d["gold"] for d in q])
        out[s] = {"n": len(q), "raw": float(raw.mean()), "views": float(best.mean()), "in_beams": float(np.mean([d["gold"] in [t for t, _ in d["hyps"]] for d in q])),
                  "in_candidates": float(np.mean([d["gold"] in d["ll"] for d in q]))}
        if s == "rx":
            k = np.array([d["gold"] in seen for d in q])
            out[s].update(seen=float(raw[k].mean()) if k.any() else 0.0, new=float(raw[~k].mean()) if (~k).any() else 0.0, share_seen=float(k.mean()))
        else:
            out[s]["closed"] = float(np.mean([max(names78, key=lambda c: np.mean(d["ll"][c])) == d["gold"] for d in q]))
    return out
