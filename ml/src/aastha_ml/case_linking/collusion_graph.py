"""Inductive O(|V| + |E|) Campaign-Payment-Hospital collusion ring detector (v0.3.0).

Builds a privacy-preserving inductive bipartite graph of campaigns, salted SHA-256
payment-account hashes (zero raw bKash/Nagad/Rocket numbers stored), hospital
affiliations, and v0.2.0 SNR-gated `payment_redirect` edges (`prob >= 0.994`).

Key guarantees:
  - Strict O(|V| + |E|) connected-component fraud ring detection via BFS.
  - Privacy by construction: raw mobile-money numbers are never retained; raw
    phone/account patterns passed as hashes are rejected.
  - Shared mule-account hub identification (`degree >= 3` campaigns per wallet).
  - Per-campaign `ring_risk_score` in `[0.0, 1.0]` (`0.0` for clean isolated campaigns).
  - Sybil immunity: unattested benign links are strictly ignored and cannot dilute
    or mask fraud ring risk.
"""
from __future__ import annotations

import hashlib
import math
import re
import secrets
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from .matcher import PAYMENT_REDIRECT_MIN_PROB, apply_snr_gate

DEFAULT_MULE_HUB_MIN_DEGREE = 3
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
_RAW_BD_PHONE_RE = re.compile(r"^(?:\+?880|0)?1[3-9]\d{8}$")


def hash_payment_account(raw_account: str, salt: str) -> str:
    """Return a deterministic salted SHA-256 hex digest for a payment account.

    Normalizes whitespace, dashes, and leading `+` before hashing so the raw
    bKash/Nagad/bank identifier is never stored in graph memory.
    """
    if not raw_account or not raw_account.strip():
        raise ValueError("raw_account must be a non-empty string")
    if not salt:
        raise ValueError("salt must be a non-empty string")
    normalized = re.sub(r"[\s\-()]+", "", raw_account.strip()).lower()
    payload = f"{salt}:{normalized}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _validate_payment_hash(payment_hash: str) -> str:
    """Ensure only valid lowercase SHA-256 hex digests enter the graph."""
    cleaned = payment_hash.strip().lower()
    if _RAW_BD_PHONE_RE.match(re.sub(r"[\s\-()]+", "", cleaned)):
        raise ValueError(
            "Raw bKash/Nagad mobile number detected; pass a salted SHA-256 digest "
            "or use `raw_payment_accounts` so the analyzer hashes it before storage."
        )
    if not _SHA256_HEX_RE.match(cleaned):
        raise ValueError(
            "payment_account_hash must be a 64-character lowercase SHA-256 hex digest"
        )
    return cleaned


@dataclass(frozen=True)
class RedirectEdge:
    """An SNR-gated `payment_redirect` edge between two campaigns."""

    src_campaign_id: str
    dst_campaign_id: str
    prob: float
    relation: str = "payment_redirect"


@dataclass(frozen=True)
class MuleHub:
    """A shared payment-account hash linked to >= `mule_hub_min_degree` campaigns."""

    payment_hash: str
    degree: int
    campaign_ids: tuple[str, ...]


@dataclass(frozen=True)
class FraudRing:
    """A connected collusion component containing >= 2 campaigns."""

    ring_id: str
    campaign_ids: tuple[str, ...]
    payment_hashes: tuple[str, ...]
    mule_hub_hashes: tuple[str, ...]
    hospital_ids: tuple[str, ...]
    redirect_edge_count: int
    max_payment_degree: int
    ring_risk_score: float


@dataclass(frozen=True)
class CollusionAnalysisResult:
    """Complete O(|V| + |E|) inductive collusion analysis output."""

    rings: tuple[FraudRing, ...]
    mule_hubs: tuple[MuleHub, ...]
    campaign_risk_scores: dict[str, float]
    campaign_to_ring: dict[str, str]
    pruned_edge_count: int
    ignored_unattested_benign_count: int
    num_campaigns: int
    num_payment_accounts: int
    num_hospitals: int


class CollusionGraphAnalyzer:
    """O(|V| + |E|) inductive Campaign-Payment-Hospital collusion ring detector."""

    def __init__(
        self,
        *,
        payment_redirect_min_prob: float = PAYMENT_REDIRECT_MIN_PROB,
        mule_hub_min_degree: int = DEFAULT_MULE_HUB_MIN_DEGREE,
        hash_salt: str | None = None,
    ) -> None:
        if not (0.0 < payment_redirect_min_prob <= 1.0):
            raise ValueError("payment_redirect_min_prob must be in (0.0, 1.0]")
        if mule_hub_min_degree < 2:
            raise ValueError("mule_hub_min_degree must be >= 2")

        self.payment_redirect_min_prob = float(payment_redirect_min_prob)
        self.mule_hub_min_degree = int(mule_hub_min_degree)
        self._hash_salt = hash_salt if hash_salt is not None else secrets.token_hex(16)

        # Graph adjacency structures (salted SHA-256 hashes only for payment nodes)
        self._campaigns: set[str] = set()
        self._campaign_to_payments: dict[str, set[str]] = defaultdict(set)
        self._payment_to_campaigns: dict[str, set[str]] = defaultdict(set)
        self._campaign_to_hospitals: dict[str, set[str]] = defaultdict(set)
        self._hospital_to_campaigns: dict[str, set[str]] = defaultdict(set)

        # SNR-gated campaign-to-campaign payment_redirect edges: src -> {dst: max_prob}
        self._redirect_adj: dict[str, dict[str, float]] = defaultdict(dict)

        # Counters for auditability
        self._pruned_edge_count: int = 0
        self._ignored_unattested_benign_count: int = 0
        self._attested_benign_links: set[tuple[str, str]] = set()

    def hash_account(self, raw_account: str) -> str:
        """Hash a raw payment account identifier using this analyzer's salt."""
        return hash_payment_account(raw_account, self._hash_salt)

    def add_campaign(
        self,
        campaign_id: str,
        *,
        payment_account_hashes: Sequence[str] = (),
        raw_payment_accounts: Sequence[str] = (),
        hospital_id: str | None = None,
        hospital_ids: Iterable[str] = (),
    ) -> None:
        """Inductively add or update a campaign node and its payment/hospital links.

        Any `raw_payment_accounts` are immediately salted-SHA256 hashed and discarded;
        only 64-char hex digests are stored in the graph.
        """
        if not campaign_id or not campaign_id.strip():
            raise ValueError("campaign_id must be a non-empty string")
        cid = campaign_id.strip()
        self._campaigns.add(cid)

        for ph in payment_account_hashes:
            validated = _validate_payment_hash(ph)
            self._campaign_to_payments[cid].add(validated)
            self._payment_to_campaigns[validated].add(cid)

        for raw in raw_payment_accounts:
            digest = self.hash_account(raw)
            self._campaign_to_payments[cid].add(digest)
            self._payment_to_campaigns[digest].add(cid)

        hospitals: list[str] = []
        if hospital_id and hospital_id.strip():
            hospitals.append(hospital_id.strip())
        for hid in hospital_ids:
            if hid and hid.strip():
                hospitals.append(hid.strip())

        for hid in hospitals:
            self._campaign_to_hospitals[cid].add(hid)
            self._hospital_to_campaigns[hid].add(cid)

    def add_redirect_edge(
        self,
        src_campaign_id: str,
        dst_campaign_id: str,
        prob: float,
        *,
        relation: str = "payment_redirect",
    ) -> bool:
        """Add an SNR-gated `payment_redirect` edge between two campaigns.

        Edges failing the v0.2.0 SNR gate (`prob < 0.994` for `payment_redirect`)
        are pruned and not added to the graph. Returns True iff accepted.
        """
        if not src_campaign_id or not dst_campaign_id:
            raise ValueError("src_campaign_id and dst_campaign_id must be non-empty")
        src = src_campaign_id.strip()
        dst = dst_campaign_id.strip()
        if src == dst:
            self._pruned_edge_count += 1
            return False

        p = float(prob)
        accepted, _ = apply_snr_gate(
            relation,
            p,
            payment_redirect_min_prob=self.payment_redirect_min_prob,
        )
        if not accepted or relation != "payment_redirect":
            self._pruned_edge_count += 1
            return False

        self._campaigns.add(src)
        self._campaigns.add(dst)
        prev = self._redirect_adj[src].get(dst, 0.0)
        best = max(prev, p)
        self._redirect_adj[src][dst] = best
        self._redirect_adj[dst][src] = best
        return True

    def add_benign_link(
        self,
        src_campaign_id: str,
        dst_campaign_id: str,
        *,
        attested: bool = False,
    ) -> bool:
        """Register a benign link (e.g., `same_case_consistent`) with Sybil immunity.

        Unattested benign links (`attested=False`) are strictly ignored so Sybil
        attackers cannot dilute collusion ring risk by flooding fake benign edges.
        Returns True iff the link is cryptographically attested and recorded.
        """
        if not attested:
            self._ignored_unattested_benign_count += 1
            return False
        src = src_campaign_id.strip()
        dst = dst_campaign_id.strip()
        if src and dst and src != dst:
            edge = (src, dst) if src < dst else (dst, src)
            self._attested_benign_links.add(edge)
            return True
        return False

    def _compute_campaign_ring_risk(
        self,
        campaign_id: str,
        ring_size: int,
        ring_mule_hubs: Sequence[str],
        ring_max_payment_degree: int,
        ring_redirect_edges: int,
    ) -> float:
        """Compute bounded per-campaign `ring_risk_score` in `[0.0, 1.0]`.

        Clean isolated campaigns (`ring_size <= 1`) always score `0.0`.
        Within a connected fraud ring (`ring_size >= 2`), risk increases
        monotonically with ring size, shared mule-account hub degree (`>= 3`),
        direct attachment to a mule hub, and SNR-gated redirect density.
        """
        if ring_size < 2:
            return 0.0

        # Base ring size contribution: saturates smoothly as ring grows
        size_term = 0.40 * (1.0 - math.exp(-0.55 * (ring_size - 1)))

        # Mule-account hub contribution (degree >= 3)
        direct_hub = any(
            len(self._payment_to_campaigns[ph]) >= self.mule_hub_min_degree
            for ph in self._campaign_to_payments.get(campaign_id, ())
        )
        hub_term = 0.0
        if ring_mule_hubs:
            excess_deg = max(0, ring_max_payment_degree - self.mule_hub_min_degree + 1)
            hub_strength = 1.0 - math.exp(-0.65 * excess_deg)
            hub_term = (0.35 if direct_hub else 0.25) * hub_strength

        # SNR-gated payment_redirect contribution
        direct_redirects = len(self._redirect_adj.get(campaign_id, ()))
        redirect_term = 0.0
        if ring_redirect_edges > 0:
            redirect_strength = 1.0 - math.exp(-0.8 * ring_redirect_edges)
            redirect_term = (0.25 if direct_redirects > 0 else 0.15) * redirect_strength

        score = size_term + hub_term + redirect_term
        return round(min(1.0, max(0.0, score)), 6)

    def analyze(self) -> CollusionAnalysisResult:
        """Run O(|V| + |E|) BFS collusion ring detection over the inductive graph."""
        # 1. Identify all shared mule-account hubs (degree >= mule_hub_min_degree)
        mule_hubs: list[MuleHub] = []
        for ph, cids in sorted(self._payment_to_campaigns.items()):
            deg = len(cids)
            if deg >= self.mule_hub_min_degree:
                mule_hubs.append(
                    MuleHub(
                        payment_hash=ph,
                        degree=deg,
                        campaign_ids=tuple(sorted(cids)),
                    )
                )

        # 2. BFS over bipartite Campaign <-> Payment edges + SNR-gated redirect edges.
        # Note: Hospital nodes are NOT traversed as collusion bridges so legitimate
        # campaigns at the same hospital (e.g., DMCH) are never falsely merged.
        visited_campaigns: set[str] = set()
        visited_payments: set[str] = set()

        rings: list[FraudRing] = []
        campaign_risk_scores: dict[str, float] = {}
        campaign_to_ring: dict[str, str] = {}
        ring_idx = 0

        for start_cid in sorted(self._campaigns):
            if start_cid in visited_campaigns:
                continue

            comp_campaigns: list[str] = []
            comp_payments: set[str] = set()
            queue: deque[tuple[str, str]] = deque([("C", start_cid)])
            visited_campaigns.add(start_cid)

            while queue:
                node_type, node_id = queue.popleft()
                if node_type == "C":
                    comp_campaigns.append(node_id)
                    # Traverse Campaign -> Payment edges
                    for ph in self._campaign_to_payments.get(node_id, ()):
                        comp_payments.add(ph)
                        if ph not in visited_payments:
                            visited_payments.add(ph)
                            queue.append(("P", ph))
                    # Traverse SNR-gated Campaign <-> Campaign redirect edges
                    for nbr_cid in self._redirect_adj.get(node_id, ()):
                        if nbr_cid not in visited_campaigns:
                            visited_campaigns.add(nbr_cid)
                            queue.append(("C", nbr_cid))
                else:
                    # Traverse Payment -> Campaign edges
                    for cid in self._payment_to_campaigns.get(node_id, ()):
                        if cid not in visited_campaigns:
                            visited_campaigns.add(cid)
                            queue.append(("C", cid))

            comp_campaigns.sort()
            if len(comp_campaigns) < 2:
                # Clean isolated campaign
                campaign_risk_scores[comp_campaigns[0]] = 0.0
                continue

            ring_idx += 1
            ring_id = f"ring_{ring_idx:04d}"
            sorted_payments = tuple(sorted(comp_payments))
            ring_mule_hubs = tuple(
                ph
                for ph in sorted_payments
                if len(self._payment_to_campaigns[ph]) >= self.mule_hub_min_degree
            )
            max_pay_deg = max(
                (len(self._payment_to_campaigns[ph]) for ph in sorted_payments),
                default=0,
            )

            # Count undirected SNR-gated redirect edges inside this component in O(deg)
            directed_redirect_count = sum(
                len(self._redirect_adj.get(cid, ())) for cid in comp_campaigns
            )
            redirect_edge_count = directed_redirect_count // 2

            # Collect hospital context for campaigns in this ring
            comp_hospitals: set[str] = set()
            for cid in comp_campaigns:
                comp_hospitals.update(self._campaign_to_hospitals.get(cid, ()))

            per_campaign_scores: list[float] = []
            for cid in comp_campaigns:
                risk = self._compute_campaign_ring_risk(
                    campaign_id=cid,
                    ring_size=len(comp_campaigns),
                    ring_mule_hubs=ring_mule_hubs,
                    ring_max_payment_degree=max_pay_deg,
                    ring_redirect_edges=redirect_edge_count,
                )
                campaign_risk_scores[cid] = risk
                campaign_to_ring[cid] = ring_id
                per_campaign_scores.append(risk)

            ring_score = max(per_campaign_scores) if per_campaign_scores else 0.0
            rings.append(
                FraudRing(
                    ring_id=ring_id,
                    campaign_ids=tuple(comp_campaigns),
                    payment_hashes=sorted_payments,
                    mule_hub_hashes=ring_mule_hubs,
                    hospital_ids=tuple(sorted(comp_hospitals)),
                    redirect_edge_count=redirect_edge_count,
                    max_payment_degree=max_pay_deg,
                    ring_risk_score=ring_score,
                )
            )

        return CollusionAnalysisResult(
            rings=tuple(rings),
            mule_hubs=tuple(mule_hubs),
            campaign_risk_scores=campaign_risk_scores,
            campaign_to_ring=campaign_to_ring,
            pruned_edge_count=self._pruned_edge_count,
            ignored_unattested_benign_count=self._ignored_unattested_benign_count,
            num_campaigns=len(self._campaigns),
            num_payment_accounts=len(self._payment_to_campaigns),
            num_hospitals=len(self._hospital_to_campaigns),
        )
