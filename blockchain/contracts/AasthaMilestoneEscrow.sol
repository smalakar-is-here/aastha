// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title AasthaMilestoneEscrow
 * @author Project AASTHA — Team Anirban (UIU CSE Software Engineering Lab, Group 7)
 * @notice Milestone-gated medical & disaster fundraising escrow with on-chain AI triage
 *         attestation (MONCE-Tri), moderator-attested benign-link registry (Sybil defense),
 *         strict beneficiary/hospital wallet separation, and donor refund guarantees.
 * @dev Designed for Polygon PoS / Amoy testnet. Uses Checks-Effects-Interactions (CEI),
 *      a self-contained reentrancy lock, and explicit role-based access control.
 */
contract AasthaMilestoneEscrow {
    // -------------------------------------------------------------------------
    // Roles
    // -------------------------------------------------------------------------
    bytes32 public constant ADMIN_ROLE = keccak256("ADMIN_ROLE");
    bytes32 public constant AI_ORACLE_ROLE = keccak256("AI_ORACLE_ROLE");
    bytes32 public constant MODERATOR_ROLE = keccak256("MODERATOR_ROLE");

    mapping(bytes32 => mapping(address => bool)) private _roles;

    // -------------------------------------------------------------------------
    // Reentrancy Guard
    // -------------------------------------------------------------------------
    uint256 private constant _NOT_ENTERED = 1;
    uint256 private constant _ENTERED = 2;
    uint256 private _reentrancyStatus;

    // -------------------------------------------------------------------------
    // Domain Types
    // -------------------------------------------------------------------------
    enum TriageDecision {
        PENDING,
        AUTO_APPROVE,
        HUMAN_REVIEW,
        AUTO_FLAG
    }

    enum CampaignStatus {
        ACTIVE,
        COMPLETED,
        FLAGGED,
        CANCELLED
    }

    struct Milestone {
        uint256 amount;
        string description;
        bytes32 receiptHash;
        bool released;
        uint64 releasedAt;
    }

    struct Campaign {
        uint256 id;
        string externalCampaignId;
        address creator;
        address beneficiaryWallet;
        address payable hospitalWallet;
        uint256 targetAmount;
        uint256 totalRaised;
        uint256 totalReleased;
        CampaignStatus status;
        TriageDecision triageDecision;
        bytes32 aiReportHash;
        uint16 riskScoreBps;
        uint64 aiAttestedAt;
        bool moderatorVerified;
        address verifiedByModerator;
        uint64 createdAt;
        uint256 milestoneCount;
    }

    struct BenignLinkAttestation {
        bytes32 linkPairHash;
        bytes32 evidenceHash;
        address moderator;
        uint64 attestedAt;
        bool active;
    }

    // -------------------------------------------------------------------------
    // Storage
    // -------------------------------------------------------------------------
    uint256 public nextCampaignId = 1;

    mapping(uint256 => Campaign) private _campaigns;
    mapping(uint256 => mapping(uint256 => Milestone)) private _milestones;
    mapping(uint256 => mapping(address => uint256)) public donorContributions;
    mapping(uint256 => mapping(address => bool)) public refundClaimed;

    /// @notice Registry of moderator-attested benign cross-campaign links (mitigates Sybil fake-benign-link attacks).
    mapping(bytes32 => BenignLinkAttestation) private _benignLinks;

    // -------------------------------------------------------------------------
    // Custom Errors
    // -------------------------------------------------------------------------
    error UnauthorizedRole(bytes32 role, address account);
    error ReentrancyDetected();
    error ZeroAddress();
    error BeneficiaryAndHospitalMustDiffer();
    error InvalidMilestoneConfiguration();
    error CampaignNotFound(uint256 campaignId);
    error CampaignNotActive(uint256 campaignId);
    error InvalidDonationAmount();
    error InvalidTriageDecision();
    error InvalidRiskScoreBps(uint16 riskScoreBps);
    error EmptyHashNotAllowed();
    error MilestoneOutOfBounds(uint256 milestoneIndex);
    error MilestoneAlreadyReleased(uint256 milestoneIndex);
    error ReleaseNotAuthorizedByTriage(TriageDecision decision, bool moderatorVerified);
    error InsufficientEscrowBalance(uint256 requiredAmount, uint256 availableAmount);
    error RefundNotAvailable(CampaignStatus status, TriageDecision decision);
    error NoRefundableContribution(address donor);
    error RefundAlreadyClaimed(address donor);
    error InvalidModeratorSignature();
    error EthTransferFailed(address recipient, uint256 amount);

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------
    event RoleGranted(bytes32 indexed role, address indexed account, address indexed sender);
    event RoleRevoked(bytes32 indexed role, address indexed account, address indexed sender);

    event CampaignCreated(
        uint256 indexed campaignId,
        string externalCampaignId,
        address indexed beneficiaryWallet,
        address indexed hospitalWallet,
        uint256 targetAmount,
        uint256 milestoneCount
    );

    event DonationReceived(
        uint256 indexed campaignId,
        address indexed donor,
        uint256 amount,
        uint256 totalRaised
    );

    event AiTriageAttested(
        uint256 indexed campaignId,
        bytes32 indexed aiReportHash,
        TriageDecision decision,
        uint16 riskScoreBps,
        address indexed oracle
    );

    event HumanReviewApproved(
        uint256 indexed campaignId,
        address indexed moderator,
        bytes32 reviewNotesHash
    );

    event BenignLinkAttested(
        bytes32 indexed linkPairHash,
        bytes32 indexed evidenceHash,
        address indexed moderator,
        uint64 attestedAt
    );

    event BenignLinkRevoked(
        bytes32 indexed linkPairHash,
        address indexed moderator,
        uint64 revokedAt
    );

    event MilestoneReleased(
        uint256 indexed campaignId,
        uint256 indexed milestoneIndex,
        address indexed hospitalWallet,
        uint256 amount,
        bytes32 receiptHash
    );

    event CampaignFlaggedOrCancelled(
        uint256 indexed campaignId,
        CampaignStatus newStatus,
        address indexed actor,
        bytes32 reasonHash
    );

    event RefundClaimed(
        uint256 indexed campaignId,
        address indexed donor,
        uint256 refundAmount
    );

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------
    modifier onlyRole(bytes32 role) {
        if (!_roles[role][msg.sender]) {
            revert UnauthorizedRole(role, msg.sender);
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

    modifier campaignExists(uint256 campaignId) {
        if (campaignId == 0 || campaignId >= nextCampaignId) {
            revert CampaignNotFound(campaignId);
        }
        _;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------
    constructor(address initialAdmin, address initialOracle, address initialModerator) {
        if (initialAdmin == address(0)) revert ZeroAddress();
        _reentrancyStatus = _NOT_ENTERED;

        _grantRole(ADMIN_ROLE, initialAdmin);
        if (initialOracle != address(0)) {
            _grantRole(AI_ORACLE_ROLE, initialOracle);
        }
        if (initialModerator != address(0)) {
            _grantRole(MODERATOR_ROLE, initialModerator);
        }
    }

    // -------------------------------------------------------------------------
    // Role Management
    // -------------------------------------------------------------------------
    function hasRole(bytes32 role, address account) external view returns (bool) {
        return _roles[role][account];
    }

    function grantRole(bytes32 role, address account) external onlyRole(ADMIN_ROLE) {
        if (account == address(0)) revert ZeroAddress();
        _grantRole(role, account);
    }

    function revokeRole(bytes32 role, address account) external onlyRole(ADMIN_ROLE) {
        if (_roles[role][account]) {
            _roles[role][account] = false;
            emit RoleRevoked(role, account, msg.sender);
        }
    }

    function _grantRole(bytes32 role, address account) internal {
        if (!_roles[role][account]) {
            _roles[role][account] = true;
            emit RoleGranted(role, account, msg.sender);
        }
    }

    // -------------------------------------------------------------------------
    // Campaign Lifecycle
    // -------------------------------------------------------------------------

    /**
     * @notice Creates a new fundraising campaign with milestone tranches and strict
     *         beneficiary/hospital wallet separation.
     * @param externalCampaignId Off-chain campaign ID (e.g. "CMP-2026-0812").
     * @param beneficiaryWallet Patient/family identity wallet (cannot receive direct escrow payout).
     * @param hospitalWallet Verified hospital/provider settlement wallet receiving milestone tranches.
     * @param milestoneAmounts Ordered tranche amounts in wei.
     * @param milestoneDescriptions Human-readable milestone descriptions.
     */
    function createCampaign(
        string calldata externalCampaignId,
        address beneficiaryWallet,
        address payable hospitalWallet,
        uint256[] calldata milestoneAmounts,
        string[] calldata milestoneDescriptions
    ) external returns (uint256 campaignId) {
        if (beneficiaryWallet == address(0) || hospitalWallet == address(0)) {
            revert ZeroAddress();
        }
        if (beneficiaryWallet == hospitalWallet) {
            revert BeneficiaryAndHospitalMustDiffer();
        }
        uint256 count = milestoneAmounts.length;
        if (count == 0 || count != milestoneDescriptions.length || count > 20) {
            revert InvalidMilestoneConfiguration();
        }

        uint256 totalTarget = 0;
        campaignId = nextCampaignId++;

        for (uint256 i = 0; i < count; i++) {
            uint256 amt = milestoneAmounts[i];
            if (amt == 0) revert InvalidMilestoneConfiguration();
            totalTarget += amt;
            _milestones[campaignId][i] = Milestone({
                amount: amt,
                description: milestoneDescriptions[i],
                receiptHash: bytes32(0),
                released: false,
                releasedAt: 0
            });
        }

        _campaigns[campaignId] = Campaign({
            id: campaignId,
            externalCampaignId: externalCampaignId,
            creator: msg.sender,
            beneficiaryWallet: beneficiaryWallet,
            hospitalWallet: hospitalWallet,
            targetAmount: totalTarget,
            totalRaised: 0,
            totalReleased: 0,
            status: CampaignStatus.ACTIVE,
            triageDecision: TriageDecision.PENDING,
            aiReportHash: bytes32(0),
            riskScoreBps: 0,
            aiAttestedAt: 0,
            moderatorVerified: false,
            verifiedByModerator: address(0),
            createdAt: uint64(block.timestamp),
            milestoneCount: count
        });

        emit CampaignCreated(
            campaignId,
            externalCampaignId,
            beneficiaryWallet,
            hospitalWallet,
            totalTarget,
            count
        );
    }

    /**
     * @notice Accepts native coin donations (POL/ETH) into campaign escrow.
     */
    function donate(uint256 campaignId) external payable campaignExists(campaignId) nonReentrant {
        if (msg.value == 0) revert InvalidDonationAmount();
        Campaign storage c = _campaigns[campaignId];
        if (c.status != CampaignStatus.ACTIVE) revert CampaignNotActive(campaignId);

        c.totalRaised += msg.value;
        donorContributions[campaignId][msg.sender] += msg.value;

        emit DonationReceived(campaignId, msg.sender, msg.value, c.totalRaised);
    }

    // -------------------------------------------------------------------------
    // AI Triage Attestation & Moderator Governance
    // -------------------------------------------------------------------------

    /**
     * @notice Anchors the MONCE-Tri AI triage decision and report hash on-chain.
     * @dev If `decision == AUTO_FLAG`, campaign status automatically transitions to FLAGGED,
     *      unlocking donor refunds and blocking milestone releases.
     */
    function submitAiTriageAttestation(
        uint256 campaignId,
        bytes32 aiReportHash,
        TriageDecision decision,
        uint16 riskScoreBps
    ) external onlyRole(AI_ORACLE_ROLE) campaignExists(campaignId) {
        if (aiReportHash == bytes32(0)) revert EmptyHashNotAllowed();
        if (decision == TriageDecision.PENDING) revert InvalidTriageDecision();
        if (riskScoreBps > 10_000) revert InvalidRiskScoreBps(riskScoreBps);

        Campaign storage c = _campaigns[campaignId];
        if (c.status != CampaignStatus.ACTIVE) revert CampaignNotActive(campaignId);

        c.aiReportHash = aiReportHash;
        c.triageDecision = decision;
        c.riskScoreBps = riskScoreBps;
        c.aiAttestedAt = uint64(block.timestamp);

        if (decision == TriageDecision.AUTO_FLAG) {
            c.status = CampaignStatus.FLAGGED;
            emit CampaignFlaggedOrCancelled(campaignId, CampaignStatus.FLAGGED, msg.sender, aiReportHash);
        }

        emit AiTriageAttested(campaignId, aiReportHash, decision, riskScoreBps, msg.sender);
    }

    /**
     * @notice Moderator verification allowing milestone releases for HUMAN_REVIEW campaigns.
     */
    function approveHumanReview(
        uint256 campaignId,
        bytes32 reviewNotesHash
    ) external onlyRole(MODERATOR_ROLE) campaignExists(campaignId) {
        if (reviewNotesHash == bytes32(0)) revert EmptyHashNotAllowed();
        Campaign storage c = _campaigns[campaignId];
        if (c.status != CampaignStatus.ACTIVE) revert CampaignNotActive(campaignId);

        c.moderatorVerified = true;
        c.verifiedByModerator = msg.sender;

        emit HumanReviewApproved(campaignId, msg.sender, reviewNotesHash);
    }

    /**
     * @notice Registers a moderator-attested benign cross-campaign link on-chain.
     * @dev Mitigates Sybil fake-benign-link attacks: SNR-Gate only honors benign links
     *      anchored here by a verified MODERATOR_ROLE signer. Supports optional EIP-191
     *      moderator signature verification when relayed by a backend service.
     * @param linkPairHash Canonical keccak256 hash of sorted (campaignA, campaignB) pair.
     * @param evidenceHash Hash of off-chain verification evidence supporting the benign relation.
     * @param moderatorSignature Optional 65-byte EIP-191 signature from a MODERATOR_ROLE wallet.
     *                           If empty, msg.sender must hold MODERATOR_ROLE directly.
     */
    function registerAttestedBenignLink(
        bytes32 linkPairHash,
        bytes32 evidenceHash,
        bytes calldata moderatorSignature
    ) external {
        if (linkPairHash == bytes32(0) || evidenceHash == bytes32(0)) {
            revert EmptyHashNotAllowed();
        }

        address signer;
        if (moderatorSignature.length == 0) {
            if (!_roles[MODERATOR_ROLE][msg.sender]) {
                revert UnauthorizedRole(MODERATOR_ROLE, msg.sender);
            }
            signer = msg.sender;
        } else {
            bytes32 payloadHash = keccak256(
                abi.encodePacked(address(this), block.chainid, linkPairHash, evidenceHash)
            );
            bytes32 ethSignedHash = keccak256(
                abi.encodePacked("\x19Ethereum Signed Message:\n32", payloadHash)
            );
            signer = _recoverSigner(ethSignedHash, moderatorSignature);
            if (signer == address(0) || !_roles[MODERATOR_ROLE][signer]) {
                revert InvalidModeratorSignature();
            }
        }

        _benignLinks[linkPairHash] = BenignLinkAttestation({
            linkPairHash: linkPairHash,
            evidenceHash: evidenceHash,
            moderator: signer,
            attestedAt: uint64(block.timestamp),
            active: true
        });

        emit BenignLinkAttested(linkPairHash, evidenceHash, signer, uint64(block.timestamp));
    }

    /**
     * @notice Revokes a previously attested benign link if fraud is later discovered.
     */
    function revokeAttestedBenignLink(bytes32 linkPairHash) external onlyRole(MODERATOR_ROLE) {
        if (linkPairHash == bytes32(0)) revert EmptyHashNotAllowed();
        _benignLinks[linkPairHash].active = false;
        emit BenignLinkRevoked(linkPairHash, msg.sender, uint64(block.timestamp));
    }

    /**
     * @notice Flags or cancels a campaign, halting future releases and enabling donor refunds.
     */
    function flagOrCancelCampaign(
        uint256 campaignId,
        bool asFlagged,
        bytes32 reasonHash
    ) external onlyRole(MODERATOR_ROLE) campaignExists(campaignId) {
        if (reasonHash == bytes32(0)) revert EmptyHashNotAllowed();
        Campaign storage c = _campaigns[campaignId];
        if (c.status != CampaignStatus.ACTIVE) revert CampaignNotActive(campaignId);

        c.status = asFlagged ? CampaignStatus.FLAGGED : CampaignStatus.CANCELLED;
        emit CampaignFlaggedOrCancelled(campaignId, c.status, msg.sender, reasonHash);
    }

    // -------------------------------------------------------------------------
    // Milestone Release & Donor Refunds
    // -------------------------------------------------------------------------

    /**
     * @notice Releases a single milestone tranche directly to `hospitalWallet`.
     * @dev Requires `AUTO_APPROVE`, OR `HUMAN_REVIEW` with `moderatorVerified == true`,
     *      plus a non-zero off-chain hospital receipt/invoice hash.
     */
    function releaseMilestone(
        uint256 campaignId,
        uint256 milestoneIndex,
        bytes32 receiptHash
    ) external onlyRole(MODERATOR_ROLE) campaignExists(campaignId) nonReentrant {
        if (receiptHash == bytes32(0)) revert EmptyHashNotAllowed();

        Campaign storage c = _campaigns[campaignId];
        if (c.status != CampaignStatus.ACTIVE) revert CampaignNotActive(campaignId);

        bool allowed = (c.triageDecision == TriageDecision.AUTO_APPROVE) ||
            (c.triageDecision == TriageDecision.HUMAN_REVIEW && c.moderatorVerified);
        if (!allowed) {
            revert ReleaseNotAuthorizedByTriage(c.triageDecision, c.moderatorVerified);
        }

        if (milestoneIndex >= c.milestoneCount) {
            revert MilestoneOutOfBounds(milestoneIndex);
        }
        Milestone storage m = _milestones[campaignId][milestoneIndex];
        if (m.released) {
            revert MilestoneAlreadyReleased(milestoneIndex);
        }

        uint256 available = c.totalRaised - c.totalReleased;
        if (available < m.amount) {
            revert InsufficientEscrowBalance(m.amount, available);
        }

        // Effects before interaction
        m.released = true;
        m.receiptHash = receiptHash;
        m.releasedAt = uint64(block.timestamp);
        c.totalReleased += m.amount;

        if (c.totalReleased >= c.targetAmount) {
            c.status = CampaignStatus.COMPLETED;
        }

        emit MilestoneReleased(campaignId, milestoneIndex, c.hospitalWallet, m.amount, receiptHash);

        // Interaction: direct payout to verified hospital wallet
        (bool ok, ) = c.hospitalWallet.call{value: m.amount}("");
        if (!ok) {
            revert EthTransferFailed(c.hospitalWallet, m.amount);
        }
    }

    /**
     * @notice Allows donors to claim their unspent pro-rata refund if a campaign is
     *         flagged or cancelled.
     */
    function claimRefund(uint256 campaignId) external campaignExists(campaignId) nonReentrant {
        Campaign storage c = _campaigns[campaignId];
        bool refundable = (c.status == CampaignStatus.FLAGGED) ||
            (c.status == CampaignStatus.CANCELLED) ||
            (c.triageDecision == TriageDecision.AUTO_FLAG);
        if (!refundable) {
            revert RefundNotAvailable(c.status, c.triageDecision);
        }

        uint256 contributed = donorContributions[campaignId][msg.sender];
        if (contributed == 0) revert NoRefundableContribution(msg.sender);
        if (refundClaimed[campaignId][msg.sender]) revert RefundAlreadyClaimed(msg.sender);

        uint256 remainingPool = c.totalRaised - c.totalReleased;
        uint256 refundAmount = (contributed * remainingPool) / c.totalRaised;
        if (refundAmount == 0) revert NoRefundableContribution(msg.sender);

        // Effects before interaction
        refundClaimed[campaignId][msg.sender] = true;

        emit RefundClaimed(campaignId, msg.sender, refundAmount);

        (bool ok, ) = payable(msg.sender).call{value: refundAmount}("");
        if (!ok) {
            revert EthTransferFailed(msg.sender, refundAmount);
        }
    }

    // -------------------------------------------------------------------------
    // Read-Only Audit Helpers
    // -------------------------------------------------------------------------
    function getCampaign(uint256 campaignId) external view campaignExists(campaignId) returns (Campaign memory) {
        return _campaigns[campaignId];
    }

    function getMilestone(
        uint256 campaignId,
        uint256 milestoneIndex
    ) external view campaignExists(campaignId) returns (Milestone memory) {
        if (milestoneIndex >= _campaigns[campaignId].milestoneCount) {
            revert MilestoneOutOfBounds(milestoneIndex);
        }
        return _milestones[campaignId][milestoneIndex];
    }

    function getBenignLink(bytes32 linkPairHash) external view returns (BenignLinkAttestation memory) {
        return _benignLinks[linkPairHash];
    }

    function isBenignLinkAttested(bytes32 linkPairHash) external view returns (bool) {
        return _benignLinks[linkPairHash].active;
    }

    // -------------------------------------------------------------------------
    // Internal ECDSA Recovery
    // -------------------------------------------------------------------------
    function _recoverSigner(bytes32 ethSignedHash, bytes calldata signature) internal pure returns (address) {
        if (signature.length != 65) return address(0);
        bytes32 r;
        bytes32 s;
        uint8 v;
        assembly {
            r := calldataload(signature.offset)
            s := calldataload(add(signature.offset, 32))
            v := byte(0, calldataload(add(signature.offset, 64)))
        }
        if (v < 27) v += 27;
        if (v != 27 && v != 28) return address(0);
        return ecrecover(ethSignedHash, v, r, s);
    }
}
