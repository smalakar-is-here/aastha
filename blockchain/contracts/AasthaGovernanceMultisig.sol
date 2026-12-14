// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Minimal interface to AasthaMilestoneEscrow for delegated high-value release execution.
interface IAasthaEscrowTarget {
    function releaseMilestone(
        uint256 campaignId,
        uint256 milestoneIndex,
        bytes32 receiptHash
    ) external;
}

/**
 * @title AasthaGovernanceMultisig
 * @author Project AASTHA — Team Anirban (UIU CSE Software Engineering Lab, Group 7)
 * @notice 2-of-3 Moderator Multi-Sig governance & EIP-712 typed benign-link attestation
 *         gatekeeper for Project AASTHA's milestone escrow layer.
 * @dev Enforces:
 *      1. 2-of-3 moderator quorum for high-value milestone releases (> highValueThreshold).
 *      2. 2-of-3 moderator emergency surge circuit-breaker (`pauseEscrow` / `unpauseEscrow`).
 *      3. EIP-712 domain-separated typed signatures for `BenignLinkAttestation` with
 *         per-moderator monotonic nonces, deadline expiry, and EIP-2 low-s malleability guards.
 */
contract AasthaGovernanceMultisig {
    // -------------------------------------------------------------------------
    // Constants
    // -------------------------------------------------------------------------
    uint256 public constant REQUIRED_APPROVALS = 2;
    uint256 public constant MODERATOR_COUNT = 3;

    string public constant EIP712_NAME = "AasthaGovernanceMultisig";
    string public constant EIP712_VERSION = "1";

    bytes32 public constant EIP712_DOMAIN_TYPEHASH =
        keccak256(
            "EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
        );

    bytes32 public constant BENIGN_LINK_TYPEHASH =
        keccak256(
            "BenignLinkAttestation(bytes32 campaignHash,bytes32 linkedHash,address moderator,uint256 nonce,uint256 deadline)"
        );

    /// @dev secp256k1 half-order N/2 for EIP-2 signature malleability protection.
    uint256 private constant _SECP256K1_HALF_N =
        0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0;

    uint256 private constant _NOT_ENTERED = 1;
    uint256 private constant _ENTERED = 2;

    // -------------------------------------------------------------------------
    // Immutable EIP-712 Cache
    // -------------------------------------------------------------------------
    bytes32 private immutable _NAME_HASH;
    bytes32 private immutable _VERSION_HASH;
    bytes32 private immutable _CACHED_DOMAIN_SEPARATOR;
    uint256 private immutable _CACHED_CHAIN_ID;

    // -------------------------------------------------------------------------
    // Domain Types
    // -------------------------------------------------------------------------
    struct MilestoneReleaseProposal {
        uint256 id;
        uint256 campaignId;
        uint256 milestoneIndex;
        uint256 amount;
        bytes32 receiptHash;
        address proposer;
        uint64 createdAt;
        uint8 approvalCount;
        bool executed;
    }

    struct BenignLinkRecord {
        bytes32 campaignHash;
        bytes32 linkedHash;
        address moderator;
        uint256 nonce;
        uint64 attestedAt;
        bool active;
    }

    // -------------------------------------------------------------------------
    // State Variables
    // -------------------------------------------------------------------------
    address[3] public moderators;
    mapping(address => bool) public isModerator;

    address public immutable escrowTarget;
    uint256 public immutable highValueThreshold;

    bool public paused;
    uint256 public pauseActionNonce;
    uint256 public nextProposalId = 1;
    uint256 private _reentrancyStatus;

    mapping(uint256 => MilestoneReleaseProposal) private _proposals;
    mapping(uint256 => mapping(address => bool)) public hasApprovedProposal;

    mapping(bytes32 => uint8) public circuitBreakerApprovalCount;
    mapping(bytes32 => mapping(address => bool)) public hasApprovedCircuitBreaker;

    /// @notice Per-moderator monotonic nonce for EIP-712 replay protection.
    mapping(address => uint256) public nonces;

    /// @notice Canonical pairHash -> attested benign-link record.
    mapping(bytes32 => BenignLinkRecord) private _benignLinks;

    // -------------------------------------------------------------------------
    // Custom Errors
    // -------------------------------------------------------------------------
    error ZeroAddress();
    error DuplicateModerator(address moderator);
    error InvalidThreshold();
    error NotModerator(address caller);
    error ReentrancyDetected();
    error EscrowIsPaused();
    error EscrowNotPaused();
    error EmptyHashNotAllowed();
    error BelowHighValueThreshold(uint256 amount, uint256 threshold);
    error ProposalNotFound(uint256 proposalId);
    error ProposalAlreadyExecuted(uint256 proposalId);
    error DuplicateApproval(bytes32 actionId, address moderator);
    error InsufficientApprovals(uint256 proposalId, uint8 currentApprovals, uint256 requiredApprovals);
    error IdenticalLinkHashes();
    error AttestationExpired(uint256 deadline, uint256 currentTimestamp);
    error InvalidNonce(uint256 expectedNonce, uint256 providedNonce);
    error InvalidSignatureParameters();
    error InvalidSignatureSigner(address expectedModerator, address recoveredSigner);

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------
    event MilestoneReleaseProposed(
        uint256 indexed proposalId,
        uint256 indexed campaignId,
        uint256 milestoneIndex,
        uint256 amount,
        bytes32 receiptHash,
        address indexed proposer
    );

    event MilestoneReleaseApproved(
        uint256 indexed proposalId,
        address indexed moderator,
        uint8 approvalCount
    );

    event MilestoneReleaseExecuted(
        uint256 indexed proposalId,
        uint256 indexed campaignId,
        uint256 milestoneIndex,
        uint256 amount,
        bytes32 receiptHash
    );

    event CircuitBreakerVoteCast(
        bytes32 indexed actionKey,
        bool indexed targetPausedState,
        address indexed moderator,
        uint8 approvalCount,
        bytes32 reasonHash
    );

    event EscrowPaused(bytes32 indexed reasonHash, address indexed triggeredBy, uint64 timestamp);
    event EscrowUnpaused(bytes32 indexed reasonHash, address indexed triggeredBy, uint64 timestamp);

    event BenignLinkAttestedEIP712(
        bytes32 indexed pairHash,
        bytes32 indexed campaignHash,
        bytes32 indexed linkedHash,
        address moderator,
        uint256 nonce,
        uint256 deadline
    );

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------
    modifier onlyModerator() {
        if (!isModerator[msg.sender]) {
            revert NotModerator(msg.sender);
        }
        _;
    }

    modifier whenNotPaused() {
        if (paused) {
            revert EscrowIsPaused();
        }
        _;
    }

    modifier nonReentrant() {
        if (_reentrancyStatus == _ENTERED) {
            revert ReentrancyDetected();
        }
        _reentrancyStatus = _ENTERED;
        _;
        _reentrancyStatus = _NOT_ENTERED;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------
    constructor(
        address[3] memory _moderators,
        uint256 _highValueThreshold,
        address _escrowTarget
    ) {
        if (_highValueThreshold == 0) {
            revert InvalidThreshold();
        }

        for (uint256 i = 0; i < MODERATOR_COUNT; i++) {
            address mod = _moderators[i];
            if (mod == address(0)) {
                revert ZeroAddress();
            }
            if (isModerator[mod]) {
                revert DuplicateModerator(mod);
            }
            moderators[i] = mod;
            isModerator[mod] = true;
        }

        highValueThreshold = _highValueThreshold;
        escrowTarget = _escrowTarget;
        _reentrancyStatus = _NOT_ENTERED;

        _NAME_HASH = keccak256(bytes(EIP712_NAME));
        _VERSION_HASH = keccak256(bytes(EIP712_VERSION));
        _CACHED_CHAIN_ID = block.chainid;
        _CACHED_DOMAIN_SEPARATOR = _buildDomainSeparator();
    }

    // -------------------------------------------------------------------------
    // 2-of-3 High-Value Milestone Release Governance
    // -------------------------------------------------------------------------

    /// @notice Proposes a high-value milestone release (> highValueThreshold) and casts the 1st approval.
    function proposeHighValueRelease(
        uint256 campaignId,
        uint256 milestoneIndex,
        uint256 amount,
        bytes32 receiptHash
    ) external onlyModerator whenNotPaused returns (uint256 proposalId) {
        if (amount <= highValueThreshold) {
            revert BelowHighValueThreshold(amount, highValueThreshold);
        }
        if (receiptHash == bytes32(0)) {
            revert EmptyHashNotAllowed();
        }

        proposalId = nextProposalId++;
        _proposals[proposalId] = MilestoneReleaseProposal({
            id: proposalId,
            campaignId: campaignId,
            milestoneIndex: milestoneIndex,
            amount: amount,
            receiptHash: receiptHash,
            proposer: msg.sender,
            createdAt: uint64(block.timestamp),
            approvalCount: 1,
            executed: false
        });

        hasApprovedProposal[proposalId][msg.sender] = true;

        emit MilestoneReleaseProposed(
            proposalId,
            campaignId,
            milestoneIndex,
            amount,
            receiptHash,
            msg.sender
        );
        emit MilestoneReleaseApproved(proposalId, msg.sender, 1);
    }

    /// @notice Casts an approval on a pending high-value release proposal; executes upon 2-of-3 quorum.
    function approveHighValueRelease(uint256 proposalId)
        external
        onlyModerator
        whenNotPaused
        nonReentrant
    {
        MilestoneReleaseProposal storage p = _proposals[proposalId];
        if (p.id == 0) {
            revert ProposalNotFound(proposalId);
        }
        if (p.executed) {
            revert ProposalAlreadyExecuted(proposalId);
        }
        if (hasApprovedProposal[proposalId][msg.sender]) {
            revert DuplicateApproval(bytes32(proposalId), msg.sender);
        }

        hasApprovedProposal[proposalId][msg.sender] = true;
        p.approvalCount += 1;

        emit MilestoneReleaseApproved(proposalId, msg.sender, p.approvalCount);

        if (p.approvalCount >= REQUIRED_APPROVALS) {
            _executeProposal(p);
        }
    }

    /// @notice Explicitly executes a proposal only if 2-of-3 approvals have been reached.
    function executeHighValueRelease(uint256 proposalId)
        external
        onlyModerator
        whenNotPaused
        nonReentrant
    {
        MilestoneReleaseProposal storage p = _proposals[proposalId];
        if (p.id == 0) {
            revert ProposalNotFound(proposalId);
        }
        if (p.executed) {
            revert ProposalAlreadyExecuted(proposalId);
        }
        if (p.approvalCount < REQUIRED_APPROVALS) {
            revert InsufficientApprovals(proposalId, p.approvalCount, REQUIRED_APPROVALS);
        }

        _executeProposal(p);
    }

    function _executeProposal(MilestoneReleaseProposal storage p) internal {
        // Checks-Effects-Interactions: mark executed before any external call.
        p.executed = true;

        emit MilestoneReleaseExecuted(
            p.id,
            p.campaignId,
            p.milestoneIndex,
            p.amount,
            p.receiptHash
        );

        if (escrowTarget != address(0)) {
            IAasthaEscrowTarget(escrowTarget).releaseMilestone(
                p.campaignId,
                p.milestoneIndex,
                p.receiptHash
            );
        }
    }

    // -------------------------------------------------------------------------
    // 2-of-3 Emergency Surge Circuit-Breaker (Pause / Unpause)
    // -------------------------------------------------------------------------

    /// @notice Votes to pause the escrow during an emergency surge; triggers at 2-of-3 approvals.
    function pauseEscrow(bytes32 reasonHash) external onlyModerator {
        if (paused) {
            revert EscrowIsPaused();
        }
        if (reasonHash == bytes32(0)) {
            revert EmptyHashNotAllowed();
        }

        bytes32 actionKey = keccak256(abi.encode("PAUSE", pauseActionNonce, reasonHash));
        if (hasApprovedCircuitBreaker[actionKey][msg.sender]) {
            revert DuplicateApproval(actionKey, msg.sender);
        }

        hasApprovedCircuitBreaker[actionKey][msg.sender] = true;
        uint8 count = ++circuitBreakerApprovalCount[actionKey];

        emit CircuitBreakerVoteCast(actionKey, true, msg.sender, count, reasonHash);

        if (count >= REQUIRED_APPROVALS) {
            paused = true;
            pauseActionNonce += 1;
            emit EscrowPaused(reasonHash, msg.sender, uint64(block.timestamp));
        }
    }

    /// @notice Votes to unpause the escrow after surge mitigation; triggers at 2-of-3 approvals.
    function unpauseEscrow(bytes32 reasonHash) external onlyModerator {
        if (!paused) {
            revert EscrowNotPaused();
        }
        if (reasonHash == bytes32(0)) {
            revert EmptyHashNotAllowed();
        }

        bytes32 actionKey = keccak256(abi.encode("UNPAUSE", pauseActionNonce, reasonHash));
        if (hasApprovedCircuitBreaker[actionKey][msg.sender]) {
            revert DuplicateApproval(actionKey, msg.sender);
        }

        hasApprovedCircuitBreaker[actionKey][msg.sender] = true;
        uint8 count = ++circuitBreakerApprovalCount[actionKey];

        emit CircuitBreakerVoteCast(actionKey, false, msg.sender, count, reasonHash);

        if (count >= REQUIRED_APPROVALS) {
            paused = false;
            pauseActionNonce += 1;
            emit EscrowUnpaused(reasonHash, msg.sender, uint64(block.timestamp));
        }
    }

    // -------------------------------------------------------------------------
    // EIP-712 Typed Benign-Link Attestation (Sybil Defense)
    // -------------------------------------------------------------------------

    /// @notice Returns the fork-safe EIP-712 domain separator.
    function domainSeparator() public view returns (bytes32) {
        if (block.chainid == _CACHED_CHAIN_ID) {
            return _CACHED_DOMAIN_SEPARATOR;
        }
        return _buildDomainSeparator();
    }

    function _buildDomainSeparator() internal view returns (bytes32) {
        return
            keccak256(
                abi.encode(
                    EIP712_DOMAIN_TYPEHASH,
                    _NAME_HASH,
                    _VERSION_HASH,
                    block.chainid,
                    address(this)
                )
            );
    }

    /// @notice Computes the EIP-712 struct hash for BenignLinkAttestation.
    function hashBenignLinkStruct(
        bytes32 campaignHash,
        bytes32 linkedHash,
        address moderator,
        uint256 nonce,
        uint256 deadline
    ) public pure returns (bytes32) {
        return
            keccak256(
                abi.encode(
                    BENIGN_LINK_TYPEHASH,
                    campaignHash,
                    linkedHash,
                    moderator,
                    nonce,
                    deadline
                )
            );
    }

    /// @notice Computes the EIP-712 digest (`\x19\x01 || domainSeparator || structHash`).
    function hashBenignLinkAttestation(
        bytes32 campaignHash,
        bytes32 linkedHash,
        address moderator,
        uint256 nonce,
        uint256 deadline
    ) public view returns (bytes32) {
        bytes32 structHash = hashBenignLinkStruct(
            campaignHash,
            linkedHash,
            moderator,
            nonce,
            deadline
        );
        return keccak256(abi.encodePacked("\x19\x01", domainSeparator(), structHash));
    }

    /// @notice Verifies an off-chain EIP-712 moderator signature and records a benign cross-campaign link.
    function submitBenignLinkAttestation(
        bytes32 campaignHash,
        bytes32 linkedHash,
        address moderator,
        uint256 nonce,
        uint256 deadline,
        uint8 v,
        bytes32 r,
        bytes32 s
    ) external whenNotPaused returns (bytes32 pairHash) {
        if (campaignHash == bytes32(0) || linkedHash == bytes32(0)) {
            revert EmptyHashNotAllowed();
        }
        if (campaignHash == linkedHash) {
            revert IdenticalLinkHashes();
        }
        if (!isModerator[moderator]) {
            revert NotModerator(moderator);
        }
        if (block.timestamp > deadline) {
            revert AttestationExpired(deadline, block.timestamp);
        }

        uint256 expectedNonce = nonces[moderator];
        if (nonce != expectedNonce) {
            revert InvalidNonce(expectedNonce, nonce);
        }

        if ((v != 27 && v != 28) || uint256(s) > _SECP256K1_HALF_N || r == bytes32(0) || s == bytes32(0)) {
            revert InvalidSignatureParameters();
        }

        bytes32 digest = hashBenignLinkAttestation(
            campaignHash,
            linkedHash,
            moderator,
            nonce,
            deadline
        );
        address recovered = ecrecover(digest, v, r, s);
        if (recovered == address(0) || recovered != moderator) {
            revert InvalidSignatureSigner(moderator, recovered);
        }

        // Consume nonce immediately for replay protection.
        nonces[moderator] = expectedNonce + 1;

        pairHash = canonicalLinkPairHash(campaignHash, linkedHash);
        _benignLinks[pairHash] = BenignLinkRecord({
            campaignHash: campaignHash,
            linkedHash: linkedHash,
            moderator: moderator,
            nonce: nonce,
            attestedAt: uint64(block.timestamp),
            active: true
        });

        emit BenignLinkAttestedEIP712(
            pairHash,
            campaignHash,
            linkedHash,
            moderator,
            nonce,
            deadline
        );
    }

    // -------------------------------------------------------------------------
    // View Helpers
    // -------------------------------------------------------------------------

    function canonicalLinkPairHash(bytes32 a, bytes32 b) public pure returns (bytes32) {
        return a < b ? keccak256(abi.encodePacked(a, b)) : keccak256(abi.encodePacked(b, a));
    }

    function getProposal(uint256 proposalId)
        external
        view
        returns (MilestoneReleaseProposal memory)
    {
        if (_proposals[proposalId].id == 0) {
            revert ProposalNotFound(proposalId);
        }
        return _proposals[proposalId];
    }

    function getBenignLink(bytes32 campaignHash, bytes32 linkedHash)
        external
        view
        returns (BenignLinkRecord memory)
    {
        return _benignLinks[canonicalLinkPairHash(campaignHash, linkedHash)];
    }

    function isBenignLinkAttested(bytes32 campaignHash, bytes32 linkedHash)
        external
        view
        returns (bool)
    {
        return _benignLinks[canonicalLinkPairHash(campaignHash, linkedHash)].active;
    }
}
