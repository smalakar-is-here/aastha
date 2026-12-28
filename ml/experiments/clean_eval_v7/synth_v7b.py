"""Third synthetic benchmark (second corrected version), used for the results of paper v7.

synth_v7.py removed the two give-away warnings of the first benchmark, but its own first run showed two more traces of
the program that had nothing to do with the fault (found on 2026-12-26 with an example campaign and with twin_test.py):
  a. A campaign with stolen documents asked for exactly the amount of the campaign it had stolen from. The link
     classifier used this: with another amount it found 22% instead of 81% of these pairs.
  b. An honest family that appealed again always wrote a new text with a new amount, while a re-post by somebody else
     kept the amount and often the text. A model told the two apart with AUROC 0.92 although the facts are the same.
What is different here: a fault and an honest campaign that show the same facts are drawn by the same functions.
  1. ask()          every request that is not inflated on purpose follows from the printed cost in the same way
  2. again()        an appeal is repeated in the same way by the family and by somebody else
  3. copy_document  a copy is made from the picture that was posted (saved, cropped, compressed again), not from the
                    paper; rephoto=True draws a new photograph instead (used as a stress test)
  4. stolen pages   the claim follows what is printed on the stolen pages
  5. irregularities of repeated or stolen pages are derived from the pages that are really shown
  6. one foreign page: for the fault, too, it is any of the two pages (it had always been the cost estimate)
And one change that makes the links harder and closer to real posts: the papers show the official name, and every appeal
writes it in its own way in 35% of the cases, also when the same family appeals again. (Before, the papers carried the
variants and all appeals of a patient used the same spelling, so "same case" and "payment shared" were trivial.)
All people, numbers and documents are fictitious. Rates are assumptions.
"""
from __future__ import annotations

import base64
import dataclasses
import io
import random
from dataclasses import dataclass, field

from PIL import Image

from aastha_ml.document_ai.gazetteer import HOSPITALS
from aastha_ml.synth.generator import FAULTS, FIRST_BN, FIRST_EN, ILLNESS, LAST_BN, LAST_EN, SOURCES, Generator, Patient
from synth_v7 import DOC_FAULTS, EDITED_NAME, RATES, SECOND_FAULT, SPELLING, BenchCampaign, BenchDoc, page, photo, relation  # noqa: F401
from synth_v7 import BenchGenerator as First

PART = 0.30       # share of requests for only a part of the cost (no check is defined for this, so it is no irregularity)
SAME_TEXT = 0.5   # share of repeated appeals that use the old text again
SAME_PAPERS = 0.7 # share of honest repeats that show old pages again; the others have papers of the next treatment
WOMEN = {"Ayesha", "Fatema", "Nusrat", "Sharmin", "Rokeya", "Taslima", "Jannat", "Sumaiya", "Rina", "Shirin", "Priya", "Mitu", "Lipi"}
SPELLING_BN = {"Uddin": "উদ্দীন", "Hossain": "হোসাইন", "Ahmed": "আহমদ", "Akter": "আখতার", "Miah": "মিঞা", "Chowdhury": "চৌধুরি",
               "Mondal": "মণ্ডল", "Ali": "আলি", "Das": "দাশ", "Sheikh": "শাইখ"}


def picture(lines: list[str], page_seed: int, photo_seed: int, shares: list[int]) -> str:
    """The posted picture of a page: photographed once, then possibly saved and posted again several times."""
    b64 = photo(page(lines, page_seed), photo_seed)
    for s in shares:
        q = random.Random(s)
        img, m = Image.open(io.BytesIO(base64.b64decode(b64))), q.uniform(0, 0.03)
        w, h = img.size
        img = img.crop((int(w * m * q.random()), int(h * m * q.random()), int(w * (1 - m * q.random())), int(h * (1 - m * q.random()))))
        k = q.uniform(0.7, 1.0)
        buf = io.BytesIO()
        img.resize((int(img.width * k), int(img.height * k))).save(buf, format="JPEG", quality=q.randrange(40, 81))
        b64 = base64.b64encode(buf.getvalue()).decode()
    return b64


@dataclass
class Page(BenchDoc):
    photo_seed: int = 0
    shares: list[int] = field(default_factory=list)
    illness: str = ""
    cost: int = 0  # printed total; 0 if the page shows none


@dataclass
class Campaign(BenchCampaign):
    written: str = ""  # the name as the appeal writes it, if this is not the official name


class BenchGenerator(First):
    def __init__(self, seed: int, prevalence: float = 0.4, repeat_rate: float = 0.1, noise: float = 1.0, rephoto: bool = False) -> None:
        super().__init__(seed, prevalence, repeat_rate, noise)
        self.rephoto = rephoto

    # ---------- pages ----------
    def _render(self, lines: list[str]) -> str:
        self._last = (list(lines), self.r.randrange(2**31), self.r.randrange(2**31))
        return picture(*self._last, [])

    def document(self, p: Patient, doc_type: str, **kw) -> Page:
        d = Generator.document(self, p, doc_type, **kw)
        lines, seed, shot = self._last
        return Page(**dataclasses.asdict(d), lines=lines, page_seed=seed, origin=d.doc_id, photo_seed=shot,
                    illness=kw.get("illness") or p.illness, cost=p.cost if doc_type in ("cost_estimate", "invoice") else 0)

    def copy_document(self, d: Page, new_name: str | None = None) -> Page:
        self.n_doc += 1
        lines = [f"Patient Name: {new_name}" if new_name and ln.startswith("Patient Name:") else ln for ln in d.lines]
        again = self.r.randrange(2**31)
        shot, shares = (again, []) if self.rephoto else (d.photo_seed, [*d.shares, again])
        return dataclasses.replace(d, doc_id=f"D{self.n_doc:06d}", text="\n".join(lines), lines=lines, photo_seed=shot, shares=shares,
                                   image_b64=picture(lines, d.page_seed, shot, shares), true_patient=new_name or d.true_patient)

    def some_pages(self, docs: list[Page]) -> list[Page]:
        return list(docs) if len(docs) == 1 or self.r.random() < 0.5 else [self.r.choice(docs)]

    # ---------- what an appeal says ----------
    def spell(self, p: Patient, bangla: bool) -> str:
        """The name as people write it in a post: with a title, an initial, in another order or spelling, or only the first name."""
        kind = self.r.choice(["title", "initial", "order", "spelling", "first_only"])
        first, last = (FIRST_BN[p.first], LAST_BN[p.last]) if bangla else (p.first, p.last)
        if kind == "spelling" and (not bangla or p.last in SPELLING_BN):
            return f"{first} {SPELLING_BN[p.last] if bangla else self.r.choice(SPELLING[p.last])}"
        title = ("মোছাঃ" if p.first in WOMEN else "মোঃ") if bangla else ("Mst." if p.first in WOMEN else "Md.")
        return {"initial": first if bangla else f"{first[0]}. {last}", "order": f"{last} {first}", "first_only": first}.get(kind, f"{title} {first} {last}")

    def _build(self, p: Patient, docs, amount: int, faults, honest, link=None, old: BenchCampaign | None = None, text: str = "") -> Campaign:
        """old = campaign whose text (given in `text`) is used again; otherwise a new text is written."""
        self.n_camp += 1
        if old:
            lang, written = old.language, old.written
        else:
            text, lang = self.appeal(p, p.hospital, amount, p.illness)
            written = self.spell(p, lang == "bn") if self._p("name_variant") else ""
            if written:
                text = text.replace(p.name_bn if lang == "bn" else p.name_en, written, 1)
        return Campaign(campaign_id=f"C{self.n_camp:05d}", source=self.r.choice(SOURCES), language=lang, text=text, payment_number=p.phone,
                        documents=docs, patient_id=p.pid, faults=faults, honest=honest + (["name_variant"] if written else []), person=p.pid,
                        linked_to=[link[0].campaign_id] if link else [], link_type=link[1] if link else None, written=written,
                        truth={"hospital": p.hospital, "amount": amount, "illness": p.illness, "name_en": written or p.name_en, "name_bn": written or p.name_bn})

    def ask(self, cost: int, honest: list[str]) -> int:
        r, u, above = self.r, self.r.random(), min(1 - PART, RATES["asks_above_bill"] * self.noise)
        if u < above:
            honest.append("asks_above_bill")
            return int(round(cost * r.uniform(1.02, 1.35), -3))
        return int(round(cost * r.uniform(0.5, 0.98), -3)) if u < above + PART else cost

    @staticmethod
    def shown(p: Patient, docs: list[Page]) -> list[str]:
        """Irregularities that these pages show next to the claim of p (names: see _build)."""
        hs, out = {d.true_hospital for d in docs}, []
        if p.hospital not in hs:
            out.append("moved_hospital")
        elif len(hs) > 1:
            out.append("older_document")
        if any(d.illness != p.illness for d in docs):
            out.append("illness_wording")
        if not any(d.cost for d in docs):
            out.append("no_cost_document")
        return out

    def own_documents(self, p: Patient, faults: list[str]) -> tuple[list[Page], int, list[str]]:
        r, honest = self.r, []
        other_h = lambda: r.choice([h for h in HOSPITALS if h != p.hospital])  # noqa: E731
        types = ["cost_estimate", r.choice(["diagnostic_report", "prescription", "invoice"])]
        if "amount_inflated" not in faults and self._p("no_cost_document"):
            types = [r.choice(["diagnostic_report", "prescription"])]
            honest.append("no_cost_document")
        kw = [{} for _ in types]
        if "hospital_mismatch" in faults:
            h = other_h()
            for k in kw if r.random() < 0.6 else [r.choice(kw)]:
                k["hospital"] = h
        elif self._p("moved_hospital"):
            h = other_h()
            for k in kw:
                k["hospital"] = h
            honest.append("moved_hospital")
        elif len(kw) == 2 and self._p("older_document"):
            kw[r.randrange(2)]["hospital"] = other_h()
            honest.append("older_document")
        name = None
        if "name_mismatch" in faults:
            last = p.last if r.random() < 0.3 else r.choice(LAST_EN)
            name = f"{r.choice([f for f in FIRST_EN if f != p.first])} {last}"
        ill = None
        if "diagnosis_mismatch" in faults or self._p("illness_wording"):
            ill = r.choice([i for i in ILLNESS if i != p.illness])
            if "diagnosis_mismatch" not in faults:
                honest.append("illness_wording")
        for k in kw:
            k.update({a: b for a, b in (("name", name), ("illness", ill)) if b})
        amount = int(round(p.cost * r.uniform(1.2, 3.0), -3)) if "amount_inflated" in faults else self.ask(p.cost, honest)
        return [self.document(p, t, **k) for t, k in zip(types, kw)], amount, honest

    def again(self, src: Campaign, p: Patient) -> tuple[list[Page], int, list[str], Campaign | None, str]:
        """The appeal of src once more, by the family or by somebody else: pages, amount, irregularities, and the old text if it is used again."""
        docs = [self.copy_document(d) for d in self.some_pages(src.documents)]
        honest = self.shown(p, docs)
        if self.r.random() < SAME_TEXT:
            text = src.text.replace(src.payment_number, p.phone)
            if self.r.random() < 0.5:
                text = text.replace("Please", "Plz").replace("।", "!!", 1)
            return docs, src.truth["amount"], honest + [h for h in src.honest if h == "asks_above_bill"], src, text
        return docs, self.ask(max(d.cost for d in docs) or p.cost, honest), honest, None, ""

    # ---------- a block ----------
    def dataset(self, n: int) -> list[Campaign]:
        r = self.r
        out: list[Campaign] = []
        people: dict[str, Patient] = {}

        def put(*x):
            out.append(self._build(*x))

        while len(out) < n:
            clean = [c for c in out[-400:] if not c.faults]  # sources are recent honest campaigns
            if clean and r.random() < self.fault_rate:
                fault, src = r.choice(FAULTS), r.choice(clean)
                if fault == "duplicate_appeal":  # somebody else posts a genuine appeal again with another payment number
                    p = dataclasses.replace(people[src.person], phone=self.phone())
                    docs, amount, honest, old, text = self.again(src, p)
                    put(p, docs, amount, [fault], honest, (src, fault), old, text)
                    continue
                p = self.patient()
                if fault == "doc_reuse":  # a new person with the pages of src; the appeal says what the pages say
                    new = p.name_en if r.random() < EDITED_NAME else None
                    docs = [self.copy_document(d, new) for d in self.some_pages(src.documents)]
                    lo, hi = ILLNESS[docs[0].illness][2]
                    p = dataclasses.replace(p, hospital=docs[0].true_hospital, illness=docs[0].illness, cost=max(d.cost for d in docs) or r.randrange(lo, hi, 5_000))
                    people[p.pid] = p
                    honest = self.shown(p, docs)
                    put(p, docs, self.ask(p.cost, honest), [fault], honest, (src, fault))
                    continue
                faults, link = [fault], None
                if fault == "payment_shared":
                    p, link = dataclasses.replace(p, phone=src.payment_number), (src, fault)
                people[p.pid] = p
                if r.random() < SECOND_FAULT:
                    faults.append(r.choice([f for f in DOC_FAULTS if f != fault]))
                docs, amount, honest = self.own_documents(p, faults)
                put(p, docs, amount, faults, honest, link)
                continue
            if clean and r.random() < self.repeat_rate:  # the family appeals again
                src = r.choice(clean)
                p, new = dataclasses.replace(people[src.person], phone=src.payment_number), []
                if self._p("new_number"):
                    p, new = dataclasses.replace(p, phone=self.phone()), ["new_number"]
                if r.random() < SAME_PAPERS:
                    docs, amount, honest, old, text = self.again(src, p)
                    put(p, docs, amount, [], honest + new, (src, "repeat_campaign"), old, text)
                else:
                    q = dataclasses.replace(p, cost=int(round(p.cost * r.uniform(0.5, 1.0), -3)))
                    docs, amount, honest = self.own_documents(q, [])
                    put(p, docs, amount, [], honest + new + ["updated_papers"], (src, "repeat_campaign"))
                continue
            p, link, more = self.patient(), None, []
            if clean and self._p("shared_collector"):
                src = r.choice(clean)
                p, link, more = dataclasses.replace(p, phone=src.payment_number), (src, "shared_collector"), ["shared_collector"]
            people[p.pid] = p
            docs, amount, honest = self.own_documents(p, [])
            put(p, docs, amount, [], honest + more, link)
        return out
