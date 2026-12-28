"""Case registry + cross-source linking.

Every analyzed campaign is registered with its claim fields, document hashes and payment HMAC.
A new campaign is compared to CANDIDATE past cases (blocking: same hospital, same payment, shared
name-sound token, or a near-identical document image) and each candidate pair is classified
(deck slide 12):

  same_case_consistent : same patient + hospital + diagnosis, consistent docs -> usually legitimate
  document_reuse       : same document image under a DIFFERENT patient/identity -> suspicious
  payment_shared       : same payment number used by campaigns for different patients -> suspicious
  payment_redirect     : same patient/story but a DIFFERENT payment number -> possible re-post scam
  similar_text         : near-duplicate appeal text -> duplicate posting, review

Pair classifier: the trained XGBoost matcher (matcher.py) when its model file exists, else the
hand-written rules in classify_pair(). The registry lives in memory; store.py keeps it in a database.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

import networkx as nx
import numpy as np
from rapidfuzz import fuzz, process

from ..common.names import name_similarity, skeleton
from ..common.schemas import CaseMatch, ExtractedFields
from ..common.text import normalize
from ..vision.reuse import HAMMING_REUSE, HASH_SIZE

COPY, COPY_LENGTH = 97, 80  # a copied appeal: 97% the same words; shorter texts must be identical
SAME_NAME = 0.75  # two names at least this similar count as the same (as in risk/scorer.py)
TEXT_DUP = 0.92  # appeals are templated; only near-verbatim copies count as re-posts
HASH_BITS = HASH_SIZE * HASH_SIZE
RELATIONS = ["none", "same_case_consistent", "document_reuse", "payment_shared", "payment_redirect", "similar_text"]


@dataclass
class CaseRecord:
    campaign_id: str
    source: str
    text: str
    fields: ExtractedFields
    doc_hashes: list[str] = field(default_factory=list)
    doc_fields: list[ExtractedFields] = field(default_factory=list)


def _text_key(t: str) -> str:
    """Appeal text without numbers/phones/punctuation: re-posts change the phone, keep the words."""
    return re.sub(r"[\d\W_]+", " ", normalize(t).lower()).strip()


def _hash_bits(h: str) -> np.ndarray:
    return np.unpackbits(np.frombuffer(bytes.fromhex(h), dtype=np.uint8))


def _min_hamming(a: list[str], b: list[str]) -> int:
    if not a or not b:
        return HASH_BITS
    A = np.stack([_hash_bits(x) for x in a])
    B = np.stack([_hash_bits(x) for x in b])
    return int((A[:, None, :] != B[None, :, :]).sum(-1).min())


def pair_features(a: CaseRecord, b: CaseRecord) -> dict[str, float]:
    """Features for a pair of cases (input to both the rules and the ML matcher)."""
    min_ham = _min_hamming(a.doc_hashes, b.doc_hashes)
    amt_a, amt_b = a.fields.amount_bdt, b.fields.amount_bdt
    doc_names_b = [d.patient_name for d in b.doc_fields if d.patient_name]
    return {
        "name_sim": name_similarity(a.fields.patient_name, b.fields.patient_name),
        "name_vs_other_docs": max((name_similarity(a.fields.patient_name, n) for n in doc_names_b), default=0.0),
        "same_hospital": float(bool(a.fields.hospital) and a.fields.hospital == b.fields.hospital),
        "same_diagnosis": float(bool(a.fields.diagnosis) and a.fields.diagnosis == b.fields.diagnosis),
        "same_payment": float(bool(a.fields.phone_hmac) and a.fields.phone_hmac == b.fields.phone_hmac),
        "both_have_payment": float(bool(a.fields.phone_hmac) and bool(b.fields.phone_hmac)),
        "min_doc_hamming": float(min_ham),
        "doc_reused": float(min_ham <= HAMMING_REUSE),
        "text_sim": fuzz.ratio(_text_key(a.text), _text_key(b.text)) / 100,
        "amount_ratio": (min(amt_a, amt_b) / max(amt_a, amt_b)) if amt_a and amt_b else 0.0,
        "cross_source": float(a.source != b.source),
        "a_has_docs": float(bool(a.doc_hashes)),
    }


FEATURES = list(pair_features(CaseRecord("a", "x", "", ExtractedFields()), CaseRecord("b", "x", "", ExtractedFields())))


def shared_facts(f: dict[str, float]) -> list[str]:
    shared = [k for k in ("same_hospital", "same_diagnosis", "same_payment", "doc_reused") if f[k]]
    if f["name_sim"] >= 0.6:
        shared.append("patient_name")
    if f["text_sim"] >= TEXT_DUP:
        shared.append("appeal_text")
    return shared


def classify_pair(f: dict[str, float]) -> tuple[str, float, list[str]] | None:
    """Hand-written rules (v0). Used when no trained matcher is available, and as the baseline."""
    shared = ["rule-based match"]
    name_match = f["name_sim"] >= 0.8
    # common names collide (many "Md. Rahim Uddin"s): a name alone does not make the same person
    same_case = name_match and (f["same_payment"] or f["doc_reused"] or (f["same_hospital"] and f["same_diagnosis"]))
    both_pay = f.get("both_have_payment", 1.0)

    if f["doc_reused"] and not name_match:
        return "document_reuse", 0.95, shared
    if f["same_payment"] and not name_match:
        return "payment_shared", 0.8, shared
    if same_case and both_pay and not f["same_payment"]:
        # same patient + same story, but donations go to a different number -> possible redirect / re-post scam
        return "payment_redirect", 0.75 + 0.2 * (f["text_sim"] >= TEXT_DUP), shared
    if same_case:
        return "same_case_consistent", 0.7 + 0.3 * f["name_sim"] * f["same_diagnosis"], shared
    if f["text_sim"] >= TEXT_DUP and (name_match or f["name_sim"] == 0.0):
        return "similar_text", f["text_sim"], shared
    return None


class CaseRegistry:
    def __init__(self, matcher=None) -> None:
        self.cases: dict[str, CaseRecord] = {}
        self.graph = nx.MultiGraph()
        self.matcher = matcher  # object with .classify(features) -> (relation, score, reasons) | None
        self._by_hosp: dict[str, set[str]] = defaultdict(set)
        self._by_pay: dict[str, set[str]] = defaultdict(set)
        self._by_name: dict[str, set[str]] = defaultdict(set)
        self._by_text: dict[str, set[str]] = defaultdict(set)
        self._texts: dict[str, str] = {}
        self._hash_ids: list[str] = []
        self._hash_bits: list[np.ndarray] = []

    # ---------- blocking ----------
    @staticmethod
    def _name_tokens(rec: CaseRecord) -> set[str]:
        names = [rec.fields.patient_name] + [d.patient_name for d in rec.doc_fields]
        return {t for n in names if n for t in skeleton(n).split() if len(t) >= 2}

    def candidates(self, rec: CaseRecord) -> set[str]:
        c: set[str] = set()
        if rec.fields.hospital:
            c |= self._by_hosp.get(rec.fields.hospital, set())
        if rec.fields.phone_hmac:
            c |= self._by_pay.get(rec.fields.phone_hmac, set())
        for t in self._name_tokens(rec):
            c |= self._by_name.get(t, set())
        if rec.doc_hashes and self._hash_bits:
            H = np.stack(self._hash_bits)
            for h in rec.doc_hashes:
                d = (H != _hash_bits(h)).sum(1)
                c |= {self._hash_ids[i] for i in np.nonzero(d <= HAMMING_REUSE * 2)[0]}
        c.discard(rec.campaign_id)
        return c

    def copies(self, rec: CaseRecord) -> list[str]:
        """Campaigns with (nearly) the same words but another payment number, or for another patient if a number is missing.

        Numbers and punctuation do not count. At 92% instead of 97% a third of the honest generated campaigns had such a "copy".
        """
        key, pay = _text_key(rec.text), rec.fields.phone_hmac
        if not key:
            return []
        same = set(self._by_text.get(key, ()))
        if len(key) >= COPY_LENGTH:
            same |= {cid for _, _, cid in process.extract(key, self._texts, scorer=fuzz.ratio, score_cutoff=COPY, limit=None)}
        return sorted(i for i in same if i != rec.campaign_id and self._is_copy(rec, self.cases[i]))

    @staticmethod
    def _is_copy(a: CaseRecord, b: CaseRecord) -> bool:
        if a.fields.phone_hmac and b.fields.phone_hmac:
            return a.fields.phone_hmac != b.fields.phone_hmac
        # without both numbers nobody can say that the number was changed: the same patient again is no warning
        return name_similarity(a.fields.patient_name, b.fields.patient_name) < SAME_NAME

    def classify(self, f: dict[str, float]) -> tuple[str, float, list[str]] | None:
        return self.matcher.classify(f) if self.matcher else classify_pair(f)

    def find_matches(self, rec: CaseRecord) -> list[CaseMatch]:
        out = []
        for cid in self.candidates(rec):
            f = pair_features(rec, self.cases[cid])
            res = self.classify(f)
            if res:
                rel, score, reasons = res
                out.append(CaseMatch(campaign_id=cid, score=round(score, 3), relation=rel,
                                     shared=shared_facts(f), reasons=reasons))
        return sorted(out, key=lambda m: -m.score)

    def remove(self, cid: str) -> bool:
        """Forget a campaign, with the hospital, payment and document nodes that only it had."""
        if self.cases.pop(cid, None) is None:
            return False
        for index in (self._by_hosp, self._by_pay, self._by_name, self._by_text):
            for key in [k for k, ids in index.items() if cid in ids]:
                index[key].discard(cid)
                if not index[key]:
                    del index[key]
        self._texts.pop(cid, None)
        kept = [(i, b) for i, b in zip(self._hash_ids, self._hash_bits) if i != cid]
        self._hash_ids, self._hash_bits = [i for i, _ in kept], [b for _, b in kept]
        around = [n for n in self.graph.neighbors(cid) if n not in self.cases]
        self.graph.remove_node(cid)
        self.graph.remove_nodes_from([n for n in around if self.graph.degree(n) == 0])
        return True

    def link(self, cid: str, matches: list[CaseMatch]) -> None:
        """Edges to the matching campaigns. Skips erased ones and pairs that are already linked."""
        for m in matches:
            if m.campaign_id in self.cases and not self.graph.has_edge(cid, m.campaign_id):
                self.graph.add_edge(cid, m.campaign_id, rel=m.relation, score=m.score)

    def add(self, rec: CaseRecord, matches: list[CaseMatch]) -> None:
        cid = rec.campaign_id
        self.remove(cid)  # sent again: the new version replaces the old one
        self.cases[cid] = rec
        if rec.fields.hospital:
            self._by_hosp[rec.fields.hospital].add(cid)
        if rec.fields.phone_hmac:
            self._by_pay[rec.fields.phone_hmac].add(cid)
        for t in self._name_tokens(rec):
            self._by_name[t].add(cid)
        if key := _text_key(rec.text):
            self._by_text[key].add(cid)
            self._texts[cid] = key
        for h in rec.doc_hashes:
            self._hash_ids.append(cid)
            self._hash_bits.append(_hash_bits(h))

        g = self.graph
        g.add_node(cid, kind="campaign", source=rec.source)
        if rec.fields.hospital:
            g.add_node(f"hosp:{rec.fields.hospital}", kind="hospital")
            g.add_edge(cid, f"hosp:{rec.fields.hospital}", rel="claims_hospital")
        if rec.fields.phone_hmac:
            g.add_node(rec.fields.phone_hmac, kind="payment")
            g.add_edge(cid, rec.fields.phone_hmac, rel="pays_to")
        for h in rec.doc_hashes:
            g.add_node(f"doc:{h}", kind="document")
            g.add_edge(cid, f"doc:{h}", rel="has_document")
        self.link(cid, matches)

    def subgraph(self, campaign_id: str, radius: int = 2) -> dict:
        if campaign_id not in self.graph:
            return {"nodes": [], "edges": []}
        sg = nx.ego_graph(self.graph, campaign_id, radius=radius)
        return {
            "nodes": [{"id": n, **d} for n, d in sg.nodes(data=True)],
            "edges": [{"source": u, "target": v, **d} for u, v, d in sg.edges(data=True)],
        }
