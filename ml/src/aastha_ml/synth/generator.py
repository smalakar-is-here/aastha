"""Synthetic campaign + document generator with labelled, injected faults.

Every campaign is a realistic appeal (Bangla / English / Banglish) with supporting documents
(cost estimate, invoice, diagnostic report, prescription) rendered both as text and as an image.
A fraction of campaigns get one injected fault; labels say exactly which.

Faults (labels):
  hospital_mismatch   appeal hospital != document hospital
  amount_inflated     requested amount >> documented cost
  name_mismatch       documents belong to a different patient
  diagnosis_mismatch  appeal illness != document illness
  doc_reuse           a document image copied from another patient's campaign
  payment_shared      payment number of another patient's campaign
  duplicate_appeal    near-copy of another appeal text (re-post)
Legitimate links (NOT faults): repeat_campaign = same patient, same docs, new campaign/platform.

All names, numbers and documents are fictitious.
"""
from __future__ import annotations

import base64
import io
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from ..document_ai.gazetteer import HOSPITALS

FIRST_EN = ["Rahim", "Karim", "Abdul", "Mohammad", "Jamal", "Rafiq", "Sohel", "Tanvir", "Nasir", "Habib",
            "Ayesha", "Fatema", "Nusrat", "Sharmin", "Rokeya", "Taslima", "Jannat", "Sumaiya", "Rina", "Shirin",
            "Arif", "Imran", "Sabbir", "Mehedi", "Rakib", "Shuvo", "Anik", "Priya", "Mitu", "Lipi"]
LAST_EN = ["Uddin", "Hossain", "Rahman", "Islam", "Ahmed", "Khan", "Miah", "Akter", "Begum", "Khatun",
           "Chowdhury", "Sarkar", "Das", "Roy", "Talukder", "Sheikh", "Mondal", "Haque", "Ali", "Biswas"]
FIRST_BN = {"Rahim": "রহিম", "Karim": "করিম", "Abdul": "আব্দুল", "Mohammad": "মোহাম্মদ", "Jamal": "জামাল",
            "Rafiq": "রফিক", "Sohel": "সোহেল", "Tanvir": "তানভীর", "Nasir": "নাসির", "Habib": "হাবিব",
            "Ayesha": "আয়েশা", "Fatema": "ফাতেমা", "Nusrat": "নুসরাত", "Sharmin": "শারমিন", "Rokeya": "রোকেয়া",
            "Taslima": "তাসলিমা", "Jannat": "জান্নাত", "Sumaiya": "সুমাইয়া", "Rina": "রিনা", "Shirin": "শিরিন",
            "Arif": "আরিফ", "Imran": "ইমরান", "Sabbir": "সাব্বির", "Mehedi": "মেহেদী", "Rakib": "রাকিব",
            "Shuvo": "শুভ", "Anik": "অনিক", "Priya": "প্রিয়া", "Mitu": "মিতু", "Lipi": "লিপি"}
LAST_BN = {"Uddin": "উদ্দিন", "Hossain": "হোসেন", "Rahman": "রহমান", "Islam": "ইসলাম", "Ahmed": "আহমেদ",
           "Khan": "খান", "Miah": "মিয়া", "Akter": "আক্তার", "Begum": "বেগম", "Khatun": "খাতুন",
           "Chowdhury": "চৌধুরী", "Sarkar": "সরকার", "Das": "দাস", "Roy": "রায়", "Talukder": "তালুকদার",
           "Sheikh": "শেখ", "Mondal": "মন্ডল", "Haque": "হক", "Ali": "আলী", "Biswas": "বিশ্বাস"}

ILLNESS = {  # canonical -> (english phrase, bangla phrase, typical cost range BDT, treatment line items)
    "chronic kidney disease": ("kidney transplant", "কিডনি প্রতিস্থাপন", (300_000, 900_000), ["Transplant surgery", "Dialysis x8", "Medicine"]),
    "cancer": ("chemotherapy for cancer", "ক্যান্সারের কেমোথেরাপি", (150_000, 800_000), ["Chemotherapy 6 cycles", "PET-CT scan", "Medicine"]),
    "heart disease": ("heart bypass surgery", "হার্টের বাইপাস সার্জারি", (250_000, 700_000), ["CABG surgery", "ICU 5 days", "Angiogram"]),
    "thalassemia": ("thalassemia blood transfusion", "থ্যালাসেমিয়ার রক্ত সঞ্চালন", (50_000, 200_000), ["Blood transfusion", "Iron chelation", "Lab tests"]),
    "liver disease": ("liver cirrhosis treatment", "লিভার সিরোসিসের চিকিৎসা", (100_000, 600_000), ["Liver function tests", "Endoscopy", "Medicine"]),
    "accident injury": ("treatment after a road accident with fracture", "সড়ক দুর্ঘটনায় হাড় ভাঙার চিকিৎসা", (60_000, 300_000), ["Orthopedic surgery", "Implant", "Physiotherapy"]),
    "brain disease": ("brain tumor surgery", "ব্রেইন টিউমার অপারেশন", (200_000, 900_000), ["Neurosurgery", "MRI", "ICU 7 days"]),
}
RELATION_EN = ["brother", "sister", "father", "mother", "son", "daughter", "husband", "wife"]
RELATION_BN = {"brother": "ভাই", "sister": "বোন", "father": "বাবা", "mother": "মা", "son": "ছেলে",
               "daughter": "মেয়ে", "husband": "স্বামী", "wife": "স্ত্রী"}
HOSP_BN = {canon: next((a for a in al if any("ঀ" <= ch <= "৿" for ch in a)), canon)
           for canon, al in HOSPITALS.items()}
FAULTS = ["hospital_mismatch", "amount_inflated", "name_mismatch", "diagnosis_mismatch",
          "doc_reuse", "payment_shared", "duplicate_appeal"]
SOURCES = ["aastha", "facebook", "facebook", "ngo_portal", "other_crowdfunding"]
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def lakh_fmt(v: int) -> str:
    """Indian/BD grouping: 400000 -> 4,00,000"""
    s = str(int(v))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head, *parts, tail]) if head else ",".join([*parts, tail])


@dataclass
class Patient:
    pid: str
    first: str
    last: str
    illness: str
    hospital: str
    cost: int
    phone: str
    relation: str

    @property
    def name_en(self) -> str:
        return f"{self.first} {self.last}"

    @property
    def name_bn(self) -> str:
        return f"{FIRST_BN[self.first]} {LAST_BN[self.last]}"


@dataclass
class SynthDoc:
    doc_id: str
    doc_type: str
    text: str
    image_b64: str
    true_patient: str
    true_hospital: str


@dataclass
class SynthCampaign:
    campaign_id: str
    source: str
    language: str
    text: str
    payment_number: str
    documents: list[SynthDoc]
    patient_id: str
    faults: list[str] = field(default_factory=list)
    linked_to: list[str] = field(default_factory=list)  # campaign ids this one legitimately/illegitimately links to
    link_type: str | None = None  # repeat_campaign | doc_reuse | payment_shared | duplicate_appeal
    truth: dict = field(default_factory=dict)  # true claim fields: hospital, amount, illness, name_en, name_bn

    def to_api(self) -> dict:
        return {"campaign_id": self.campaign_id, "source": self.source, "category": "medical",
                "text": self.text, "payment_number": self.payment_number,
                "documents": [{"doc_id": d.doc_id, "doc_type": d.doc_type, "text": d.text, "image_b64": d.image_b64}
                              for d in self.documents]}


class Generator:
    def __init__(self, seed: int = 0, fault_rate: float = 0.4, repeat_rate: float = 0.1) -> None:
        self.r = random.Random(seed)
        self.fault_rate = fault_rate
        self.repeat_rate = repeat_rate
        self.n_pat = 0
        self.n_camp = 0
        self.n_doc = 0

    # ---------- entities ----------
    def patient(self) -> Patient:
        r = self.r
        self.n_pat += 1
        ill = r.choice(list(ILLNESS))
        lo, hi = ILLNESS[ill][2]
        return Patient(pid=f"P{self.n_pat:05d}", first=r.choice(FIRST_EN), last=r.choice(LAST_EN), illness=ill,
                       hospital=r.choice(list(HOSPITALS)), cost=r.randrange(lo, hi, 5_000),
                       phone="01" + r.choice("3456789") + "".join(r.choice("0123456789") for _ in range(8)),
                       relation=r.choice(RELATION_EN))

    # ---------- documents ----------
    def _render(self, lines: list[str]) -> str:
        r = self.r
        img = Image.new("RGB", (600, 800), (250, 250, 245))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, 600, 70], fill=tuple(r.randrange(30, 200) for _ in range(3)))
        y = 90
        for ln in lines:
            d.text((30, y), ln.encode("ascii", "replace").decode(), fill=(20, 20, 20))
            y += 28
        for _ in range(r.randrange(40, 120)):  # stamp / signature scribbles: makes each document visually unique
            x0, y0 = r.randrange(0, 600), r.randrange(80, 800)
            d.line([x0, y0, x0 + r.randrange(-60, 60), y0 + r.randrange(-30, 30)],
                   fill=tuple(r.randrange(0, 255) for _ in range(3)), width=r.randrange(1, 3))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode()

    def document(self, p: Patient, doc_type: str, hospital: str | None = None, name: str | None = None,
                 illness: str | None = None, cost: int | None = None) -> SynthDoc:
        r = self.r
        self.n_doc += 1
        hospital = hospital or p.hospital
        name = name or p.name_en
        illness = illness or p.illness
        cost = cost or p.cost
        items = ILLNESS[illness][3]
        date = f"{r.randrange(1, 29):02d}/{r.randrange(1, 13):02d}/2026"
        header = [hospital, {"cost_estimate": "COST ESTIMATE", "invoice": "INVOICE / BILL",
                             "diagnostic_report": "DIAGNOSTIC REPORT", "prescription": "PRESCRIPTION"}[doc_type],
                  f"Patient Name: {name}", f"Age: {r.randrange(5, 75)}  Date: {date}",
                  f"Reg No: {r.randrange(100000, 999999)}"]
        if doc_type in ("cost_estimate", "invoice"):
            split = sorted(r.sample(range(1, cost // 1000), len(items) - 1))
            parts = [b - a for a, b in zip([0, *split], [*split, cost // 1000])]
            body = [f"{it}: Tk {lakh_fmt(pt * 1000)}" for it, pt in zip(items, parts)]
            body.append(f"Total: Tk {lakh_fmt(cost)}")
        elif doc_type == "diagnostic_report":
            body = [f"Diagnosis: {illness}", f"Advice: {ILLNESS[illness][0]}", "Signed: Consultant"]
        else:
            body = [f"Dx: {illness}", "Rx: as advised", f"Plan: {ILLNESS[illness][0]}"]
        lines = header + body
        return SynthDoc(doc_id=f"D{self.n_doc:06d}", doc_type=doc_type, text="\n".join(lines),
                        image_b64=self._render(lines), true_patient=name, true_hospital=hospital)

    # ---------- appeal text ----------
    def appeal(self, p: Patient, hospital: str, amount: int, illness: str) -> tuple[str, str]:
        r = self.r
        lang = r.choices(["bn", "en", "banglish"], weights=[0.45, 0.35, 0.2])[0]
        amt_style = r.random()
        if lang == "bn":
            amt = (f"{(amount / 1e5):g} লাখ টাকা".translate(BN_DIGITS) if amt_style < 0.4 and amount % 10_000 == 0
                   else f"{lakh_fmt(amount)} টাকা".translate(BN_DIGITS))
            rel = RELATION_BN[p.relation]
            t = r.choice([
                f"আমার {rel} {p.name_bn} এখন {HOSP_BN[hospital]}-এ ভর্তি। ডাক্তার বলেছেন {ILLNESS[illness][1]} জরুরি। খরচ প্রায় {amt}। দয়া করে সাহায্য করুন। বিকাশ: {p.phone}",
                f"সবার কাছে অনুরোধ, আমার {rel} {p.name_bn} গুরুতর অসুস্থ। {HOSP_BN[hospital]}-এ {ILLNESS[illness][1]} করতে {amt} প্রয়োজন। নগদ/বিকাশ {p.phone}",
            ])
        elif lang == "en":
            amt = f"{(amount / 1e5):g} lakh taka" if amt_style < 0.4 and amount % 10_000 == 0 else f"BDT {lakh_fmt(amount)}"
            t = r.choice([
                f"Please help my {p.relation} {p.name_en}. He/she is admitted to {hospital} and needs urgent {ILLNESS[illness][0]}. We need {amt}. bKash: {p.phone}",
                f"URGENT! My {p.relation} {p.name_en} needs {ILLNESS[illness][0]} at {hospital}. Total cost {amt}. Any amount helps. Nagad {p.phone}",
            ])
        else:
            amt = f"{(amount / 1e5):g} lakh taka" if amt_style < 0.5 and amount % 10_000 == 0 else f"{lakh_fmt(amount)} tk"
            t = (f"Amar {p.relation} {p.name_en} {hospital} e vorti, {ILLNESS[illness][0]} lagbe. "
                 f"Khoroch {amt}. Sobai help koren plz. bKash {p.phone}")
        return t, lang

    # ---------- campaigns ----------
    def _campaign(self, p: Patient, faults: list[str], pool: list[SynthCampaign]) -> SynthCampaign:
        r = self.r
        self.n_camp += 1
        hosp_claim, amount, ill_claim = p.hospital, p.cost, p.illness
        doc_kw: dict = {}
        if "hospital_mismatch" in faults:
            doc_kw["hospital"] = r.choice([h for h in HOSPITALS if h != p.hospital])
        if "amount_inflated" in faults:
            amount = int(round(p.cost * r.uniform(1.5, 3.0), -4))
        if "name_mismatch" in faults:
            doc_kw["name"] = f"{r.choice([f for f in FIRST_EN if f != p.first])} {r.choice(LAST_EN)}"
        if "diagnosis_mismatch" in faults:
            doc_kw["illness"] = r.choice([i for i in ILLNESS if i != p.illness])
        text, lang = self.appeal(p, hosp_claim, amount, ill_claim)
        types = ["cost_estimate", r.choice(["diagnostic_report", "prescription", "invoice"])]
        docs = [self.document(p, t, **doc_kw) for t in types]
        c = SynthCampaign(campaign_id=f"C{self.n_camp:05d}", source=r.choice(SOURCES), language=lang, text=text,
                          payment_number=p.phone, documents=docs, patient_id=p.pid, faults=list(faults),
                          truth={"hospital": hosp_claim, "amount": amount, "illness": ill_claim,
                                 "name_en": p.name_en, "name_bn": p.name_bn})
        others = [o for o in pool if o.patient_id != p.pid and o.documents]
        if "doc_reuse" in faults and others:
            src = r.choice(others)
            stolen = src.documents[0]
            # re-encode (screenshot / recompression) so the copy is not byte-identical
            img = Image.open(io.BytesIO(base64.b64decode(stolen.image_b64))).filter(ImageFilter.GaussianBlur(0.6))
            img = img.resize((int(img.width * r.uniform(0.8, 1.1)), int(img.height * r.uniform(0.8, 1.1))))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=r.randrange(60, 90))
            c.documents[0] = SynthDoc(doc_id=f"D{self.n_doc + 1:06d}", doc_type=stolen.doc_type, text="",
                                      image_b64=base64.b64encode(buf.getvalue()).decode(),
                                      true_patient=stolen.true_patient, true_hospital=stolen.true_hospital)
            self.n_doc += 1
            c.linked_to, c.link_type = [src.campaign_id], "doc_reuse"
        elif "doc_reuse" in faults:
            c.faults.remove("doc_reuse")
        if "payment_shared" in faults and others:
            src = r.choice(others)
            c.payment_number = src.payment_number
            c.text = c.text.replace(p.phone, src.payment_number)
            c.linked_to, c.link_type = [src.campaign_id], "payment_shared"
        elif "payment_shared" in faults:
            c.faults.remove("payment_shared")
        return c

    def dataset(self, n: int) -> list[SynthCampaign]:
        r = self.r
        out: list[SynthCampaign] = []
        patients: dict[str, Patient] = {}
        while len(out) < n:
            roll = r.random()
            if out and roll < self.repeat_rate:  # legitimate repeat campaign for an existing patient
                prev = r.choice(out)
                if prev.faults:
                    continue
                p = patients[prev.patient_id]
                self.n_camp += 1
                amount = int(round(p.cost * r.uniform(0.5, 1.0), -3))
                text, lang = self.appeal(p, p.hospital, amount, p.illness)
                out.append(SynthCampaign(campaign_id=f"C{self.n_camp:05d}", source=r.choice(SOURCES), language=lang,
                                         text=text, payment_number=p.phone, documents=prev.documents,
                                         patient_id=p.pid, linked_to=[prev.campaign_id], link_type="repeat_campaign",
                                         truth={"hospital": p.hospital, "amount": amount, "illness": p.illness,
                                                "name_en": p.name_en, "name_bn": p.name_bn}))
                continue
            if out and roll < self.repeat_rate + self.fault_rate / len(FAULTS):  # duplicate re-post by someone else
                src = r.choice(out)
                p = self.patient()
                patients[p.pid] = p
                self.n_camp += 1
                txt = src.text.replace("Please", "Plz").replace("।", "!!", 1)
                out.append(SynthCampaign(campaign_id=f"C{self.n_camp:05d}", source=r.choice(SOURCES),
                                         language=src.language, text=txt.replace(src.payment_number, p.phone),
                                         payment_number=p.phone, documents=[],  # re-posts are usually text-only
                                         patient_id=p.pid, faults=["duplicate_appeal"],
                                         linked_to=[src.campaign_id], link_type="duplicate_appeal"))
                continue
            p = self.patient()
            patients[p.pid] = p
            faults = []
            if r.random() < self.fault_rate:
                faults = [r.choice([f for f in FAULTS if f != "duplicate_appeal"])]
            out.append(self._campaign(p, faults, out))
        return out


def write_jsonl(camps: list[SynthCampaign], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for c in camps:
            row = c.to_api()
            row["labels"] = {"faults": c.faults, "patient_id": c.patient_id, "language": c.language,
                             "linked_to": c.linked_to, "link_type": c.link_type, "truth": c.truth}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
