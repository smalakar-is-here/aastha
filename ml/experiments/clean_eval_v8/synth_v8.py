"""Fourth synthetic benchmark (paper version 8): the generator of version 7 (synth_v7b.py) with real names and spellings.

Version 7 wrote 600 names (30 first and 20 last names) with spelling variants that we had made up. Here the words of a name
and their spellings come from real English-Bangla name pairs (name_pool.json, see make_name_pool.py):
  - The papers show the official name in English.
  - Every new appeal writes the name as somebody would who knows it by ear: the Bangla spelling is drawn from the spellings
    seen for the official one, and an appeal in Latin letters is spelled back from that.
  - As before, 35% of the appeals change the form: title, initial, other order, or only the first name.
Nothing else is changed. All persons, numbers and documents are fictitious; first and last names of different real persons
are combined. The rates of irregularities are still assumptions.
"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from dataclasses import dataclass

import synth_v7b as B
from aastha_ml.synth.generator import ILLNESS, Patient

POOL = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "name_pool.json"), encoding="utf-8"))
WOMEN = {"Begum", "Khatun", "Akter", "Akhter", "Aktar", "Akhtar", "Sultana", "Khanam", "Nahar", "Banu", "Parvin", "Parveen", "Jahan", "Yasmin", "Nasrin", "Rahnuma"}


def spellings(rows, a, b):
    d = defaultdict(lambda: ([], []))
    for r in rows:
        d[r[a]][0].append(r[b]), d[r[a]][1].append(r[2])
    return dict(d)


BN_OF = [spellings(POOL[k], 1, 0) for k in ("first", "last")]  # English word -> Bangla spellings and how often they were seen
EN_OF = [spellings(POOL[k], 0, 1) for k in ("first", "last")]  # Bangla word -> English spellings
WORDS = [([e for _, e, _ in POOL[k]], [n for *_, n in POOL[k]]) for k in ("first", "last")]


@dataclass
class Person(Patient):
    """Official name in English; the usual Bangla spelling is only used until the appeal is written."""

    @property
    def name_en(self) -> str:
        return f"{self.first} {self.last}"

    @property
    def name_bn(self) -> str:
        return " ".join(max(zip(*BN_OF[k][w][::-1]))[1] for k, w in enumerate((self.first, self.last)))


class BenchGenerator(B.BenchGenerator):
    def word(self, k: int, other_than: str = "") -> str:
        while True:
            w = self.r.choices(*WORDS[k])[0]
            if w != other_than:
                return w

    def patient(self) -> Person:
        p = super().patient()
        return Person(p.pid, self.word(0), self.word(1), p.illness, p.hospital, p.cost, p.phone, p.relation)

    def by_ear(self, p: Person, bangla: bool) -> tuple[str, str]:
        out = []
        for k, w in enumerate((p.first, p.last)):
            b = self.r.choices(*BN_OF[k][w])[0]
            out.append(b if bangla else self.r.choices(*EN_OF[k][b])[0])
        return out[0], out[1]

    def write_name(self, p: Person, bangla: bool, form: str) -> str:
        first, last = self.by_ear(p, bangla)
        woman = p.last in WOMEN
        if bangla and form == "initial":  # initials are not usual in Bangla script
            form = "first_only"
        title = ("মোছাঃ" if woman else "মোঃ") if bangla else ("Mst." if woman else "Md.")
        return {"title": f"{title} {first} {last}", "initial": f"{first[0]}. {last}", "order": f"{last} {first}", "first_only": first}.get(form, f"{first} {last}")

    def _build(self, p, docs, amount, faults, honest, link=None, old=None, text=""):
        """old = campaign whose text (given in `text`) is used again; otherwise a new text is written."""
        self.n_camp += 1
        if old:
            lang, written, marks = old.language, old.written, [h for h in old.honest if h in ("name_variant", "other_spelling")]
        else:
            text, lang = self.appeal(p, p.hospital, amount, p.illness)
            bangla = lang == "bn"
            form = self.r.choice(["title", "initial", "order", "first_only"]) if self._p("name_variant") else ""
            written = self.write_name(p, bangla, form)
            assert (p.name_bn if bangla else p.name_en) in text
            text = text.replace(p.name_bn if bangla else p.name_en, written, 1)
            marks = ["name_variant"] if form else []
            if not bangla and not form and written != p.name_en:
                marks.append("other_spelling")
        return B.Campaign(campaign_id=f"C{self.n_camp:05d}", source=self.r.choice(B.SOURCES), language=lang, text=text, payment_number=p.phone,
                          documents=docs, patient_id=p.pid, faults=faults, honest=honest + marks, person=p.pid,
                          linked_to=[link[0].campaign_id] if link else [], link_type=link[1] if link else None, written=written,
                          truth={"hospital": p.hospital, "amount": amount, "illness": p.illness, "name_en": written, "name_bn": written})

    def own_documents(self, p, faults):
        """As in version 7; a foreign name is drawn from the same pool, in 30% with the same family name."""
        if "name_mismatch" not in faults:
            return super().own_documents(p, faults)
        first, last = B.FIRST_EN, B.LAST_EN
        try:
            n = self.word(0, p.first)
            B.FIRST_EN, B.LAST_EN = [n], [self.word(1)]
            return super().own_documents(p, faults)
        finally:
            B.FIRST_EN, B.LAST_EN = first, last


assert ILLNESS  # imported so that a change of the shared list is noticed by the checksum of the block
relation = B.relation
