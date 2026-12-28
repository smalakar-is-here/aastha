"""Corrected synthetic benchmark for the clean rerun (main paper v7).

aastha_ml.synth.generator.Generator is left unchanged so that old results stay reproducible.
What is different here, and why:

1. No label markers. In the old data a copied document was stored with EMPTY text, so the signal
   DOC_UNREADABLE fired on 60/60 copied-document cases and never elsewhere, and re-posts never had
   documents, so NO_EVIDENCE fired on 59/59 re-posts and never elsewhere (eval_v7 predictions).
   Here every campaign has at least one document and every document has readable text.
2. Honest irregularities. Real honest appeals also contain name variants, hospital transfers,
   requests above the bill, a changed payment number or a volunteer collecting for several
   patients. Their rates are ASSUMPTIONS (see RATES), scaled by `noise` for sensitivity tests.
3. Harder faults. Inflation starts at 1.2x (honest requests go up to 1.35x), a stolen document may
   have its name line replaced, the appeal is written to match the stolen document, re-posts may be
   rewritten, and some faulty campaigns carry two faults.
4. Page images look like letterheads (one layout per hospital) instead of random scribbles, so that
   perceptual hashing meets realistic template similarity.

All people, numbers and documents are fictitious.
"""
from __future__ import annotations

import base64
import dataclasses
import io
import os
import random
from dataclasses import dataclass, field
from functools import lru_cache

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from aastha_ml.document_ai.gazetteer import HOSPITALS
from aastha_ml.synth.generator import FAULTS, FIRST_EN, ILLNESS, LAST_EN, SOURCES, Generator, Patient, SynthCampaign, SynthDoc

RATES = {  # probability per campaign at noise = 1.0 (assumptions, not estimates from real appeals)
    "name_variant": 0.35,       # "Md. Rahim Uddin", "R. Uddin", "Uddin Rahim", "Rahim Udin", "Rahim"
    "asks_above_bill": 0.30,    # request = 1.02-1.35 x documented cost (travel, food, medicine)
    "older_document": 0.06,     # one of two documents comes from an earlier hospital
    "moved_hospital": 0.02,     # all documents come from an earlier hospital
    "illness_wording": 0.02,    # family names a different illness group than the documents
    "shared_collector": 0.03,   # honest volunteer or relative collects for several patients
    "no_cost_document": 0.10,   # only a prescription or report, no bill or estimate
    "new_number": 0.25,         # share of honest repeat appeals that switch to a new payment number
}
EDITED_NAME = 0.5      # share of stolen documents whose name line was replaced
REWRITTEN_REPOST = 0.5 # share of re-posts with new wording instead of a near-verbatim copy
SECOND_FAULT = 0.15
DOC_FAULTS = ["hospital_mismatch", "amount_inflated", "name_mismatch", "diagnosis_mismatch"]
SPELLING = {"Hossain": ["Hossen", "Hussain"], "Rahman": ["Rohman"], "Uddin": ["Udin"], "Islam": ["Eslam"],
            "Ahmed": ["Ahamed", "Ahmad"], "Khan": ["Kahn"], "Miah": ["Mia", "Mian"], "Akter": ["Akhter", "Aktar"],
            "Begum": ["Begom"], "Khatun": ["Khatoon"], "Chowdhury": ["Choudhury"], "Sarkar": ["Sarker"], "Das": ["Dash"],
            "Roy": ["Ray"], "Talukder": ["Talukdar"], "Sheikh": ["Shaikh"], "Mondal": ["Mandal"], "Haque": ["Hoque"],
            "Ali": ["Aly"], "Biswas": ["Bishwas"]}
W, H = 800, 1000
_FONTS = os.environ.get("AASTHA_FONTS", "/usr/share/fonts/truetype/dejavu")
_SANS, _BOLD = f"{_FONTS}/DejaVuSans.ttf", f"{_FONTS}/DejaVuSans-Bold.ttf"


@lru_cache(maxsize=64)
def _font(path: str, size: int):
    return ImageFont.truetype(path, size)


def page(lines: list[str], page_seed: int) -> Image.Image:
    """Printed page. The letterhead depends only on the hospital; stamp and signature on page_seed."""
    q, h = random.Random(page_seed), random.Random(lines[0])
    img = Image.new("RGB", (W, H), (252, 252, 248))
    d = ImageDraw.Draw(img)
    colour, style = tuple(h.randrange(20, 150) for _ in range(3)), h.randrange(3)
    size = 32
    while size > 18 and _font(_BOLD, size).getlength(lines[0]) > W - 160:
        size -= 1
    f = _font(_BOLD, size)
    if style == 0:
        d.rectangle([0, 0, W, 96], fill=colour)
        d.text((40, 30), lines[0], font=f, fill=(255, 255, 255))
    elif style == 1:
        d.text(((W - f.getlength(lines[0])) / 2, 32), lines[0], font=f, fill=colour)
        d.rectangle([40, 92, W - 40, 97], fill=colour)
    else:
        d.rectangle([40, 24, 104, 88], outline=colour, width=6)
        d.line([72, 34, 72, 78], fill=colour, width=8)
        d.line([50, 56, 94, 56], fill=colour, width=8)
        d.text((124, 36), lines[0], font=f, fill=(20, 20, 20))
    y = 140
    for ln in lines[1:]:
        d.text((60, y), ln, font=_font(_SANS, 24), fill=(20, 20, 20))
        y += 46
        if "Tk" in ln:
            d.line([60, y - 10, W - 60, y - 10], fill=(200, 200, 200), width=1)
    cx, cy, ink = q.randrange(520, 690), q.randrange(790, 890), q.choice([(40, 60, 160), (170, 40, 50), (70, 40, 130)])
    d.ellipse([cx - 66, cy - 66, cx + 66, cy + 66], outline=ink, width=4)
    d.ellipse([cx - 46, cy - 46, cx + 46, cy + 46], outline=ink, width=2)
    pts = [(80 + 18 * i + q.randrange(-6, 6), 880 + q.randrange(-32, 32)) for i in range(q.randrange(8, 14))]
    d.line(pts, fill=(20, 30, 90), width=3)
    return img.convert("L")  # hashing and OCR ignore colour; grey is about 3x faster to process


def photo(img: Image.Image, seed: int, copy: bool = False) -> str:
    """Phone-photo or screenshot of a page -> base64 JPEG. `copy` = someone re-shared an existing picture."""
    q = random.Random(seed)
    if copy:
        m = q.uniform(0, 0.03)
        img = img.crop((int(W * m * q.random()), int(H * m * q.random()), int(W * (1 - m * q.random())), int(H * (1 - m * q.random()))))
    img = img.rotate(q.uniform(-1.5, 1.5), expand=False, fillcolor=236)
    img = ImageEnhance.Brightness(img).enhance(q.uniform(0.85, 1.08)).filter(ImageFilter.GaussianBlur(q.uniform(0.2, 0.9)))
    s = q.uniform(0.75, 1.0)
    img = img.resize((int(img.width * s), int(img.height * s)))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=q.randrange(45, 81))
    return base64.b64encode(buf.getvalue()).decode()


@dataclass
class BenchDoc(SynthDoc):
    lines: list[str] = field(default_factory=list)
    page_seed: int = 0
    origin: str = ""  # id of the page this image shows (copies keep the origin of the source page)


@dataclass
class BenchCampaign(SynthCampaign):
    person: str = ""                                 # who the appeal is about
    honest: list[str] = field(default_factory=list)  # honest irregularities present


class BenchGenerator(Generator):
    def __init__(self, seed: int, prevalence: float = 0.4, repeat_rate: float = 0.1, noise: float = 1.0) -> None:
        super().__init__(seed=seed, fault_rate=prevalence, repeat_rate=repeat_rate)
        self.noise = noise

    def _p(self, key: str) -> bool:
        return self.r.random() < min(1.0, RATES[key] * self.noise)

    # ---------- documents ----------
    def _render(self, lines: list[str]) -> str:
        self._last = (list(lines), self.r.randrange(2**31))
        return photo(page(*self._last), self.r.randrange(2**31))

    def document(self, p, doc_type, **kw) -> BenchDoc:
        d = super().document(p, doc_type, **kw)
        lines, seed = self._last
        return BenchDoc(**dataclasses.asdict(d), lines=lines, page_seed=seed, origin=d.doc_id)

    def copy_document(self, d: BenchDoc, new_name: str | None = None) -> BenchDoc:
        self.n_doc += 1
        lines = list(d.lines)
        if new_name:
            lines = [f"Patient Name: {new_name}" if ln.startswith("Patient Name:") else ln for ln in lines]
        return BenchDoc(doc_id=f"D{self.n_doc:06d}", doc_type=d.doc_type, text="\n".join(lines),
                        image_b64=photo(page(lines, d.page_seed), self.r.randrange(2**31), copy=True),
                        true_patient=d.true_patient, true_hospital=d.true_hospital, lines=lines, page_seed=d.page_seed, origin=d.origin)

    def name_variant(self, p: Patient) -> str:
        r, k = self.r, self.r.choice(["prefix", "initial", "order", "spelling", "first_only"])
        return {"prefix": f"Md. {p.name_en}", "initial": f"{p.first[0]}. {p.last}", "order": f"{p.last} {p.first}",
                "spelling": f"{p.first} {r.choice(SPELLING[p.last])}", "first_only": p.first}[k]

    def phone(self) -> str:
        return "01" + self.r.choice("3456789") + "".join(self.r.choice("0123456789") for _ in range(8))

    # ---------- campaigns ----------
    def _build(self, p: Patient, docs, amount: int, faults, honest, link=None, text=None, lang=None) -> BenchCampaign:
        self.n_camp += 1
        if text is None:
            text, lang = self.appeal(p, p.hospital, amount, p.illness)
        return BenchCampaign(campaign_id=f"C{self.n_camp:05d}", source=self.r.choice(SOURCES), language=lang, text=text,
                             payment_number=p.phone, documents=docs, patient_id=p.pid, faults=faults, honest=honest,
                             person=p.pid, linked_to=[link[0].campaign_id] if link else [], link_type=link[1] if link else None,
                             truth={"hospital": p.hospital, "amount": amount, "illness": p.illness, "name_en": p.name_en, "name_bn": p.name_bn})

    def own_documents(self, p: Patient, faults: list[str]) -> tuple[list[BenchDoc], int, list[str]]:
        """Documents and requested amount for a campaign that shows its own pages (honest or with document faults)."""
        r, honest, kw = self.r, [], [{}, {}]
        other_h = lambda: r.choice([h for h in HOSPITALS if h != p.hospital])  # noqa: E731
        if "hospital_mismatch" in faults:
            h = other_h()
            kw[0]["hospital"] = h
            if r.random() < 0.6:
                kw[1]["hospital"] = h
        elif self._p("moved_hospital"):
            kw[0]["hospital"] = kw[1]["hospital"] = other_h()
            honest.append("moved_hospital")
        elif self._p("older_document"):
            kw[1]["hospital"] = other_h()
            honest.append("older_document")
        if "name_mismatch" in faults:
            last = p.last if r.random() < 0.3 else r.choice(LAST_EN)
            name = f"{r.choice([f for f in FIRST_EN if f != p.first])} {last}"
            kw[0]["name"] = kw[1]["name"] = name
        elif self._p("name_variant"):
            kw[0]["name"] = kw[1]["name"] = self.name_variant(p)
            honest.append("name_variant")
        if "diagnosis_mismatch" in faults or self._p("illness_wording"):
            kw[0]["illness"] = kw[1]["illness"] = r.choice([i for i in ILLNESS if i != p.illness])
            if "diagnosis_mismatch" not in faults:
                honest.append("illness_wording")
        amount = p.cost
        if "amount_inflated" in faults:
            amount = int(round(p.cost * r.uniform(1.2, 3.0), -3))
        elif self._p("asks_above_bill"):
            amount = int(round(p.cost * r.uniform(1.02, 1.35), -3))
            honest.append("asks_above_bill")
        types = ["cost_estimate", r.choice(["diagnostic_report", "prescription", "invoice"])]
        if "amount_inflated" not in faults and self._p("no_cost_document"):
            types, kw = [r.choice(["diagnostic_report", "prescription"])], kw[:1]
            honest.append("no_cost_document")
        return [self.document(p, t, **k) for t, k in zip(types, kw)], amount, honest

    def dataset(self, n: int) -> list[BenchCampaign]:
        r = self.r
        out: list[BenchCampaign] = []
        people: dict[str, Patient] = {}
        while len(out) < n:
            clean = [c for c in out[-400:] if not c.faults]  # sources are recent honest campaigns
            if clean and r.random() < self.fault_rate:
                fault = r.choice(FAULTS)
                if fault == "duplicate_appeal":  # re-post of a genuine appeal with another payment number
                    src = r.choice(clean)
                    p = dataclasses.replace(people[src.person], phone=self.phone())
                    docs = [self.copy_document(d) for d in r.sample(src.documents, r.randint(1, len(src.documents)))]
                    if r.random() < REWRITTEN_REPOST:
                        c = self._build(p, docs, src.truth["amount"], [fault], [], (src, fault))
                    else:
                        txt = src.text.replace("Please", "Plz").replace("।", "!!", 1).replace(src.payment_number, p.phone)
                        c = self._build(p, docs, src.truth["amount"], [fault], [], (src, fault), txt, src.language)
                    out.append(c)
                    continue
                p = self.patient()
                people[p.pid] = p
                if fault == "doc_reuse":  # new identity, appeal written to match the stolen documents
                    src = r.choice(clean)
                    s = people[src.person]
                    p = dataclasses.replace(p, hospital=s.hospital, illness=s.illness, cost=s.cost)
                    people[p.pid] = p
                    new = p.name_en if r.random() < EDITED_NAME else None
                    docs = [self.copy_document(d, new) for d in src.documents]
                    out.append(self._build(p, docs, src.truth["amount"], [fault], [], (src, fault)))
                    continue
                faults, link = [fault], None
                if fault == "payment_shared":
                    src = r.choice(clean)
                    p = dataclasses.replace(p, phone=src.payment_number)
                    people[p.pid] = p
                    link = (src, fault)
                if r.random() < SECOND_FAULT:
                    faults.append(r.choice([f for f in DOC_FAULTS if f != fault]))
                docs, amount, honest = self.own_documents(p, faults)
                out.append(self._build(p, docs, amount, faults, honest, link))
                continue
            if clean and r.random() < self.repeat_rate:  # honest repeat appeal for the same patient
                src = r.choice(clean)
                p, honest = people[src.person], []
                if self._p("new_number"):
                    p = dataclasses.replace(p, phone=self.phone())
                    honest.append("new_number")
                if r.random() < 0.7:
                    docs = [self.copy_document(d) for d in src.documents]
                    amount = int(round(p.cost * r.uniform(0.5, 1.0), -3))
                else:  # updated papers for the next treatment stage
                    q = dataclasses.replace(p, cost=int(round(p.cost * r.uniform(0.5, 1.0), -3)))
                    docs, amount, h2 = self.own_documents(q, [])
                    honest += h2
                out.append(self._build(p, docs, amount, [], honest, (src, "repeat_campaign")))
                continue
            p = self.patient()
            link = None
            shared = bool(clean) and self._p("shared_collector")
            if shared:
                src = r.choice(clean)
                p = dataclasses.replace(p, phone=src.payment_number)
                link = (src, "shared_collector")
            people[p.pid] = p
            docs, amount, honest = self.own_documents(p, [])
            out.append(self._build(p, docs, amount, [], honest + (["shared_collector"] if shared else []), link))
        return out


def relation(a: BenchCampaign, b: BenchCampaign) -> str:
    """Ground-truth relation of two campaigns (a factual link, not a verdict on honesty)."""
    same = a.person == b.person
    if not same and {d.origin for d in a.documents} & {d.origin for d in b.documents}:
        return "document_reuse"
    if not same and a.payment_number == b.payment_number:
        return "payment_shared"
    if same:
        return "same_case_consistent" if a.payment_number == b.payment_number else "payment_redirect"
    return "none"
