#!/usr/bin/env python3
"""8-Scenario EVM-Semantics & EIP-712 Simulator for AasthaGovernanceMultisig.sol.

Verifies:
  1. 1-of-3 high-value milestone approval is insufficient (reverts on execute).
  2. Duplicate moderator approval on the same proposal reverts.
  3. 2-of-3 moderator approval executes and releases funds to hospital wallet.
  4. Valid EIP-712 BenignLinkAttestation signature succeeds and increments nonce.
  5. Expired EIP-712 deadline reverts.
  6. Replayed EIP-712 nonce reverts.
  7. Emergency surge 2-of-3 pauseEscrow circuit-breaker blocks operations.
  8. Emergency surge 2-of-3 unpauseEscrow restores normal operations.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils


class RevertError(Exception):
    """Raised when an EVM require/revert condition fails."""


# ---------------------------------------------------------------------------
# Pure-Python Keccak-256 (Ethereum / EVM compatible, distinct from NIST SHA3)
# ---------------------------------------------------------------------------
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_ROT = [
    [0, 36, 3, 41, 18],
    [1, 44, 10, 45, 2],
    [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56],
    [27, 20, 39, 8, 14],
]
_MASK64 = (1 << 64) - 1


def _rol64(val: int, shift: int) -> int:
    return ((val << shift) | (val >> (64 - shift))) & _MASK64


def _keccak_f1600(state: List[List[int]]) -> None:
    for rc in _RC:
        c = [state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol64(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x][y] ^= d[x]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rol64(state[x][y], _ROT[x][y])
        for x in range(5):
            for y in range(5):
                state[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y])
        state[0][0] ^= rc


def keccak256(data: bytes) -> bytes:
    rate = 136  # 1088 bits for Keccak-256
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0x00)
    padded.append(0x80)

    state = [[0] * 5 for _ in range(5)]
    for offset in range(0, len(padded), rate):
        block = padded[offset : offset + rate]
        for i in range(rate // 8):
            lane = int.from_bytes(block[8 * i : 8 * i + 8], "little")
            state[i % 5][i // 5] ^= lane
        _keccak_f1600(state)

    out = bytearray()
    for i in range(4):
        out.extend(state[i % 5][i // 5].to_bytes(8, "little"))
    return bytes(out)


def _abi_encode_uint256(val: int) -> bytes:
    return val.to_bytes(32, "big")


def _abi_encode_address(addr: str) -> bytes:
    raw = bytes.fromhex(addr.lower().removeprefix("0x"))
    assert len(raw) == 20
    return b"\x00" * 12 + raw


# ---------------------------------------------------------------------------
# secp256k1 Keypair & EIP-712 Signer
# ---------------------------------------------------------------------------
SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
SECP256K1_HALF_N = SECP256K1_N // 2


@dataclass
class ModeratorKey:
    label: str
    private_key: ec.EllipticCurvePrivateKey
    public_key: ec.EllipticCurvePublicKey
    address: str

    @classmethod
    def from_seed(cls, label: str, seed_bytes: bytes) -> "ModeratorKey":
        secret_int = int.from_bytes(keccak256(seed_bytes), "big") % (SECP256K1_N - 1) + 1
        priv = ec.derive_private_key(secret_int, ec.SECP256K1())
        pub = priv.public_key()
        nums = pub.public_numbers()
        pub_bytes = nums.x.to_bytes(32, "big") + nums.y.to_bytes(32, "big")
        addr = "0x" + keccak256(pub_bytes)[-20:].hex()
        return cls(label=label, private_key=priv, public_key=pub, address=addr)

    def sign_digest(self, digest: bytes) -> Tuple[int, int, int]:
        assert len(digest) == 32
        der_sig = self.private_key.sign(digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
        r, s = utils.decode_dss_signature(der_sig)
        # Normalize to EIP-2 low-s
        if s > SECP256K1_HALF_N:
            s = SECP256K1_N - s
        return (27, r, s)


# ---------------------------------------------------------------------------
# EVM-Semantics State Machine Mirroring AasthaGovernanceMultisig.sol
# ---------------------------------------------------------------------------
EIP712_NAME = "AasthaGovernanceMultisig"
EIP712_VERSION = "1"
EIP712_DOMAIN_TYPEHASH = keccak256(
    b"EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
)
BENIGN_LINK_TYPEHASH = keccak256(
    b"BenignLinkAttestation(bytes32 campaignHash,bytes32 linkedHash,address moderator,uint256 nonce,uint256 deadline)"
)


@dataclass
class MilestoneReleaseProposal:
    proposal_id: int
    campaign_id: int
    milestone_index: int
    amount: int
    receipt_hash: bytes
    proposer: str
    approvals: Set[str] = field(default_factory=set)
    executed: bool = False


class GovernanceMultisigVM:
    REQUIRED_APPROVALS = 2

    def __init__(
        self,
        moderator_keys: List[ModeratorKey],
        high_value_threshold: int,
        chain_id: int = 137,
        verifying_contract: str = "0x" + "aa" * 20,
        start_timestamp: int = 1_797_275_400,
    ) -> None:
        assert len(moderator_keys) == 3
        self.pubkeys_by_addr: Dict[str, ec.EllipticCurvePublicKey] = {}
        for mk in moderator_keys:
            if mk.address in self.pubkeys_by_addr:
                raise RevertError("DuplicateModerator")
            self.pubkeys_by_addr[mk.address] = mk.public_key

        self.moderators: Set[str] = set(self.pubkeys_by_addr.keys())
        self.high_value_threshold = high_value_threshold
        self.chain_id = chain_id
        self.verifying_contract = verifying_contract
        self.block_timestamp = start_timestamp

        self.paused = False
        self.pause_action_nonce = 0
        self.next_proposal_id = 1

        self.proposals: Dict[int, MilestoneReleaseProposal] = {}
        self.circuit_breaker_votes: Dict[bytes, Set[str]] = {}
        self.nonces: Dict[str, int] = {addr: 0 for addr in self.moderators}
        self.benign_links: Dict[bytes, Dict[str, object]] = {}
        self.released_to_hospital: Dict[int, int] = {}

    def _require(self, condition: bool, error_name: str) -> None:
        if not condition:
            raise RevertError(error_name)

    def domain_separator(self) -> bytes:
        encoded = (
            EIP712_DOMAIN_TYPEHASH
            + keccak256(EIP712_NAME.encode("utf-8"))
            + keccak256(EIP712_VERSION.encode("utf-8"))
            + _abi_encode_uint256(self.chain_id)
            + _abi_encode_address(self.verifying_contract)
        )
        return keccak256(encoded)

    def hash_benign_link_struct(
        self,
        campaign_hash: bytes,
        linked_hash: bytes,
        moderator: str,
        nonce: int,
        deadline: int,
    ) -> bytes:
        assert len(campaign_hash) == 32 and len(linked_hash) == 32
        encoded = (
            BENIGN_LINK_TYPEHASH
            + campaign_hash
            + linked_hash
            + _abi_encode_address(moderator)
            + _abi_encode_uint256(nonce)
            + _abi_encode_uint256(deadline)
        )
        return keccak256(encoded)

    def hash_benign_link_attestation(
        self,
        campaign_hash: bytes,
        linked_hash: bytes,
        moderator: str,
        nonce: int,
        deadline: int,
    ) -> bytes:
        struct_hash = self.hash_benign_link_struct(
            campaign_hash, linked_hash, moderator, nonce, deadline
        )
        return keccak256(b"\x19\x01" + self.domain_separator() + struct_hash)

    def propose_high_value_release(
        self,
        caller: str,
        campaign_id: int,
        milestone_index: int,
        amount: int,
        receipt_hash: bytes,
    ) -> int:
        self._require(caller in self.moderators, "NotModerator")
        self._require(not self.paused, "EscrowIsPaused")
        self._require(amount > self.high_value_threshold, "BelowHighValueThreshold")
        self._require(receipt_hash != b"\x00" * 32, "EmptyHashNotAllowed")

        pid = self.next_proposal_id
        self.next_proposal_id += 1
        self.proposals[pid] = MilestoneReleaseProposal(
            proposal_id=pid,
            campaign_id=campaign_id,
            milestone_index=milestone_index,
            amount=amount,
            receipt_hash=receipt_hash,
            proposer=caller,
            approvals={caller},
            executed=False,
        )
        return pid

    def approve_high_value_release(self, caller: str, proposal_id: int) -> None:
        self._require(caller in self.moderators, "NotModerator")
        self._require(not self.paused, "EscrowIsPaused")
        self._require(proposal_id in self.proposals, "ProposalNotFound")
        p = self.proposals[proposal_id]
        self._require(not p.executed, "ProposalAlreadyExecuted")
        self._require(caller not in p.approvals, "DuplicateApproval")

        p.approvals.add(caller)
        if len(p.approvals) >= self.REQUIRED_APPROVALS:
            self._execute_proposal(p)

    def execute_high_value_release(self, caller: str, proposal_id: int) -> None:
        self._require(caller in self.moderators, "NotModerator")
        self._require(not self.paused, "EscrowIsPaused")
        self._require(proposal_id in self.proposals, "ProposalNotFound")
        p = self.proposals[proposal_id]
        self._require(not p.executed, "ProposalAlreadyExecuted")
        self._require(len(p.approvals) >= self.REQUIRED_APPROVALS, "InsufficientApprovals")
        self._execute_proposal(p)

    def _execute_proposal(self, p: MilestoneReleaseProposal) -> None:
        p.executed = True
        self.released_to_hospital[p.campaign_id] = (
            self.released_to_hospital.get(p.campaign_id, 0) + p.amount
        )

    def pause_escrow(self, caller: str, reason_hash: bytes) -> None:
        self._require(caller in self.moderators, "NotModerator")
        self._require(not self.paused, "EscrowIsPaused")
        self._require(reason_hash != b"\x00" * 32, "EmptyHashNotAllowed")

        action_key = keccak256(b"PAUSE" + _abi_encode_uint256(self.pause_action_nonce) + reason_hash)
        votes = self.circuit_breaker_votes.setdefault(action_key, set())
        self._require(caller not in votes, "DuplicateApproval")
        votes.add(caller)
        if len(votes) >= self.REQUIRED_APPROVALS:
            self.paused = True
            self.pause_action_nonce += 1

    def unpause_escrow(self, caller: str, reason_hash: bytes) -> None:
        self._require(caller in self.moderators, "NotModerator")
        self._require(self.paused, "EscrowNotPaused")
        self._require(reason_hash != b"\x00" * 32, "EmptyHashNotAllowed")

        action_key = keccak256(b"UNPAUSE" + _abi_encode_uint256(self.pause_action_nonce) + reason_hash)
        votes = self.circuit_breaker_votes.setdefault(action_key, set())
        self._require(caller not in votes, "DuplicateApproval")
        votes.add(caller)
        if len(votes) >= self.REQUIRED_APPROVALS:
            self.paused = False
            self.pause_action_nonce += 1

    def submit_benign_link_attestation(
        self,
        campaign_hash: bytes,
        linked_hash: bytes,
        moderator: str,
        nonce: int,
        deadline: int,
        signature: Tuple[int, int, int],
    ) -> bytes:
        self._require(not self.paused, "EscrowIsPaused")
        self._require(
            campaign_hash != b"\x00" * 32 and linked_hash != b"\x00" * 32,
            "EmptyHashNotAllowed",
        )
        self._require(campaign_hash != linked_hash, "IdenticalLinkHashes")
        self._require(moderator in self.moderators, "NotModerator")
        self._require(self.block_timestamp <= deadline, "AttestationExpired")

        expected_nonce = self.nonces[moderator]
        self._require(nonce == expected_nonce, "InvalidNonce")

        v, r, s = signature
        self._require(v in (27, 28) and 0 < s <= SECP256K1_HALF_N and r > 0, "InvalidSignatureParameters")

        digest = self.hash_benign_link_attestation(
            campaign_hash, linked_hash, moderator, nonce, deadline
        )
        der_sig = utils.encode_dss_signature(r, s)
        try:
            self.pubkeys_by_addr[moderator].verify(
                der_sig, digest, ec.ECDSA(utils.Prehashed(hashes.SHA256()))
            )
        except Exception as exc:
            raise RevertError("InvalidSignatureSigner") from exc

        # Replay protection: consume nonce
        self.nonces[moderator] = expected_nonce + 1

        pair_hash = (
            keccak256(campaign_hash + linked_hash)
            if campaign_hash < linked_hash
            else keccak256(linked_hash + campaign_hash)
        )
        self.benign_links[pair_hash] = {
            "campaignHash": campaign_hash.hex(),
            "linkedHash": linked_hash.hex(),
            "moderator": moderator,
            "nonce": nonce,
            "active": True,
        }
        return pair_hash


def _expect_revert(fn, expected_error: str) -> bool:
    try:
        fn()
        return False
    except RevertError as err:
        return str(err) == expected_error


def main() -> None:
    mod1 = ModeratorKey.from_seed("mod1", b"aastha-moderator-key-1")
    mod2 = ModeratorKey.from_seed("mod2", b"aastha-moderator-key-2")
    mod3 = ModeratorKey.from_seed("mod3", b"aastha-moderator-key-3")

    vm = GovernanceMultisigVM(
        moderator_keys=[mod1, mod2, mod3],
        high_value_threshold=500_000,
    )

    passed = 0
    total = 8

    def check(name: str, condition: bool) -> None:
        nonlocal passed
        if not condition:
            raise AssertionError(f"Scenario failed: {name}")
        passed += 1

    # Scenario 1: 1-of-3 high-value milestone release is insufficient
    rcpt1 = keccak256(b"DMCH-ICU-RECEIPT-001")
    pid = vm.propose_high_value_release(mod1.address, 101, 0, 1_250_000, rcpt1)
    check(
        "01_1_of_3_insufficient",
        _expect_revert(
            lambda: vm.execute_high_value_release(mod1.address, pid),
            "InsufficientApprovals",
        )
        and not vm.proposals[pid].executed
        and vm.released_to_hospital.get(101, 0) == 0,
    )

    # Scenario 2: Duplicate signer on the same proposal reverts
    check(
        "02_duplicate_signer_reverts",
        _expect_revert(
            lambda: vm.approve_high_value_release(mod1.address, pid),
            "DuplicateApproval",
        ),
    )

    # Scenario 3: 2-of-3 approval executes and releases funds
    vm.approve_high_value_release(mod2.address, pid)
    check(
        "03_2_of_3_executes",
        vm.proposals[pid].executed and vm.released_to_hospital.get(101) == 1_250_000,
    )

    # Scenario 4: Valid EIP-712 BenignLinkAttestation succeeds and increments nonce
    c_hash_1 = keccak256(b"CMP-DHAKA-FLOOD-001")
    l_hash_1 = keccak256(b"CMP-HOSPITAL-DMCH-99")
    deadline_valid = vm.block_timestamp + 3600
    digest_1 = vm.hash_benign_link_attestation(
        c_hash_1, l_hash_1, mod1.address, 0, deadline_valid
    )
    sig_1 = mod1.sign_digest(digest_1)
    pair_1 = vm.submit_benign_link_attestation(
        c_hash_1, l_hash_1, mod1.address, 0, deadline_valid, sig_1
    )
    check(
        "04_eip712_valid_attestation",
        pair_1 in vm.benign_links and vm.nonces[mod1.address] == 1,
    )

    # Scenario 5: Expired EIP-712 deadline reverts
    c_hash_2 = keccak256(b"CMP-SYLHET-RELIEF-002")
    l_hash_2 = keccak256(b"CMP-NGO-BRAC-04")
    deadline_expired = vm.block_timestamp - 1
    digest_2 = vm.hash_benign_link_attestation(
        c_hash_2, l_hash_2, mod2.address, 0, deadline_expired
    )
    sig_2 = mod2.sign_digest(digest_2)
    check(
        "05_eip712_expired_deadline_reverts",
        _expect_revert(
            lambda: vm.submit_benign_link_attestation(
                c_hash_2, l_hash_2, mod2.address, 0, deadline_expired, sig_2
            ),
            "AttestationExpired",
        )
        and vm.nonces[mod2.address] == 0,
    )

    # Scenario 6: Replayed EIP-712 nonce reverts
    check(
        "06_eip712_replayed_nonce_reverts",
        _expect_revert(
            lambda: vm.submit_benign_link_attestation(
                c_hash_1, l_hash_1, mod1.address, 0, deadline_valid, sig_1
            ),
            "InvalidNonce",
        ),
    )

    # Scenario 7: Emergency surge 2-of-3 pauseEscrow blocks new proposals & attestations
    surge_reason = keccak256(b"SURGE-SYBIL-BURST-2026-12-14")
    vm.pause_escrow(mod1.address, surge_reason)
    still_active_after_1 = not vm.paused
    vm.pause_escrow(mod3.address, surge_reason)
    blocked_proposal = _expect_revert(
        lambda: vm.propose_high_value_release(mod2.address, 102, 0, 900_000, keccak256(b"rcpt2")),
        "EscrowIsPaused",
    )
    check(
        "07_emergency_surge_pause",
        still_active_after_1 and vm.paused and blocked_proposal,
    )

    # Scenario 8: Emergency surge 2-of-3 unpauseEscrow restores operations
    unpause_reason = keccak256(b"SURGE-MITIGATED-CLEAR")
    vm.unpause_escrow(mod2.address, unpause_reason)
    still_paused_after_1 = vm.paused
    vm.unpause_escrow(mod3.address, unpause_reason)
    digest_3 = vm.hash_benign_link_attestation(
        c_hash_2, l_hash_2, mod1.address, 1, deadline_valid
    )
    sig_3 = mod1.sign_digest(digest_3)
    pair_3 = vm.submit_benign_link_attestation(
        c_hash_2, l_hash_2, mod1.address, 1, deadline_valid, sig_3
    )
    check(
        "08_emergency_surge_unpause",
        still_paused_after_1
        and not vm.paused
        and pair_3 in vm.benign_links
        and vm.nonces[mod1.address] == 2,
    )

    print(f"GOVERNANCE_SIM_PASS {passed}/{total}")


if __name__ == "__main__":
    main()
