const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("AasthaMilestoneEscrow", function () {
  let escrow;
  let admin, oracle, moderator, beneficiary, hospital, donor1, donor2, attacker;

  const TRIAGE = {
    PENDING: 0,
    AUTO_APPROVE: 1,
    HUMAN_REVIEW: 2,
    AUTO_FLAG: 3,
  };

  const STATUS = {
    ACTIVE: 0,
    COMPLETED: 1,
    FLAGGED: 2,
    CANCELLED: 3,
  };

  beforeEach(async function () {
    [admin, oracle, moderator, beneficiary, hospital, donor1, donor2, attacker] =
      await ethers.getSigners();

    const Factory = await ethers.getContractFactory("AasthaMilestoneEscrow");
    escrow = await Factory.deploy(admin.address, oracle.address, moderator.address);
    await escrow.waitForDeployment();
  });

  it("enforces strict beneficiary and hospital wallet separation on campaign creation", async function () {
    const amounts = [ethers.parseEther("0.5"), ethers.parseEther("0.5")];
    const descs = ["Admission deposit", "Surgery settlement"];

    await expect(
      escrow.createCampaign("CMP-2026-BAD", beneficiary.address, beneficiary.address, amounts, descs)
    ).to.be.revertedWithCustomError(escrow, "BeneficiaryAndHospitalMustDiffer");

    await expect(
      escrow.createCampaign("CMP-2026-0812", beneficiary.address, hospital.address, amounts, descs)
    ).to.emit(escrow, "CampaignCreated");

    const campaign = await escrow.getCampaign(1);
    expect(campaign.beneficiaryWallet).to.equal(beneficiary.address);
    expect(campaign.hospitalWallet).to.equal(hospital.address);
    expect(campaign.targetAmount).to.equal(ethers.parseEther("1.0"));
    expect(campaign.milestoneCount).to.equal(2n);
  });

  it("releases milestones directly to hospitalWallet only after AUTO_APPROVE + receipt hash", async function () {
    const m1 = ethers.parseEther("0.4");
    const m2 = ethers.parseEther("0.6");
    await escrow.createCampaign(
      "CMP-2026-0812",
      beneficiary.address,
      hospital.address,
      [m1, m2],
      ["Pre-op diagnostics", "Cardiac surgery"]
    );

    await escrow.connect(donor1).donate(1, { value: ethers.parseEther("1.0") });

    const receipt1 = ethers.keccak256(ethers.toUtf8Bytes("DMCH-RECEIPT-001"));

    // Blocked while triage is still PENDING
    await expect(
      escrow.connect(moderator).releaseMilestone(1, 0, receipt1)
    ).to.be.revertedWithCustomError(escrow, "ReleaseNotAuthorizedByTriage");

    // Anchor MONCE-Tri AUTO_APPROVE attestation
    const reportHash = ethers.keccak256(ethers.toUtf8Bytes("MONCE-TRI-REPORT-0812"));
    await expect(
      escrow.connect(oracle).submitAiTriageAttestation(1, reportHash, TRIAGE.AUTO_APPROVE, 720)
    ).to.emit(escrow, "AiTriageAttested");

    // Release milestone 0 -> hospitalWallet receives 0.4 ETH
    const hospitalBalBefore = await ethers.provider.getBalance(hospital.address);
    await expect(escrow.connect(moderator).releaseMilestone(1, 0, receipt1)).to.emit(
      escrow,
      "MilestoneReleased"
    );
    const hospitalBalAfter = await ethers.provider.getBalance(hospital.address);
    expect(hospitalBalAfter - hospitalBalBefore).to.equal(m1);

    // Duplicate release rejected
    await expect(
      escrow.connect(moderator).releaseMilestone(1, 0, receipt1)
    ).to.be.revertedWithCustomError(escrow, "MilestoneAlreadyReleased");
  });

  it("requires moderator approval before releasing HUMAN_REVIEW campaigns", async function () {
    const m1 = ethers.parseEther("0.5");
    await escrow.createCampaign(
      "CMP-2026-REV",
      beneficiary.address,
      hospital.address,
      [m1],
      ["Chemotherapy cycle 1"]
    );
    await escrow.connect(donor1).donate(1, { value: m1 });

    const reportHash = ethers.keccak256(ethers.toUtf8Bytes("MONCE-TRI-REVIEW"));
    await escrow.connect(oracle).submitAiTriageAttestation(1, reportHash, TRIAGE.HUMAN_REVIEW, 4200);

    const receiptHash = ethers.keccak256(ethers.toUtf8Bytes("HOSP-INV-99"));
    await expect(
      escrow.connect(moderator).releaseMilestone(1, 0, receiptHash)
    ).to.be.revertedWithCustomError(escrow, "ReleaseNotAuthorizedByTriage");

    const notesHash = ethers.keccak256(ethers.toUtf8Bytes("MOD-CALL-VERIFIED"));
    await expect(escrow.connect(moderator).approveHumanReview(1, notesHash)).to.emit(
      escrow,
      "HumanReviewApproved"
    );

    await expect(escrow.connect(moderator).releaseMilestone(1, 0, receiptHash)).to.emit(
      escrow,
      "MilestoneReleased"
    );
  });

  it("enables donor refunds when AI oracle issues AUTO_FLAG", async function () {
    const target = ethers.parseEther("1.0");
    await escrow.createCampaign(
      "CMP-2026-SYBIL",
      beneficiary.address,
      hospital.address,
      [target],
      ["Emergency treatment"]
    );

    await escrow.connect(donor1).donate(1, { value: ethers.parseEther("0.3") });
    await escrow.connect(donor2).donate(1, { value: ethers.parseEther("0.7") });

    // Refund blocked while ACTIVE
    await expect(escrow.connect(donor1).claimRefund(1)).to.be.revertedWithCustomError(
      escrow,
      "RefundNotAvailable"
    );

    // Oracle flags campaign -> transitions to FLAGGED
    const reportHash = ethers.keccak256(ethers.toUtf8Bytes("SYBIL-FLAG-REPORT"));
    await escrow.connect(oracle).submitAiTriageAttestation(1, reportHash, TRIAGE.AUTO_FLAG, 9450);

    const campaign = await escrow.getCampaign(1);
    expect(campaign.status).to.equal(STATUS.FLAGGED);

    // Donor1 claims full 0.3 ETH refund
    await expect(escrow.connect(donor1).claimRefund(1))
      .to.emit(escrow, "RefundClaimed")
      .withArgs(1, donor1.address, ethers.parseEther("0.3"));

    // Double refund prevented
    await expect(escrow.connect(donor1).claimRefund(1)).to.be.revertedWithCustomError(
      escrow,
      "RefundAlreadyClaimed"
    );
  });

  it("registers moderator-signed benign links and rejects unauthorized Sybil link spoofing", async function () {
    const linkPairHash = ethers.keccak256(ethers.toUtf8Bytes("CMP-2026-0812::CMP-2026-0812-PHASE2"));
    const evidenceHash = ethers.keccak256(ethers.toUtf8Bytes("HOSPITAL-REFERRAL-LETTER-0812"));

    // Attacker cannot register benign link directly
    await expect(
      escrow.connect(attacker).registerAttestedBenignLink(linkPairHash, evidenceHash, "0x")
    ).to.be.revertedWithCustomError(escrow, "UnauthorizedRole");

    // Moderator signs EIP-191 payload off-chain and backend/relayer submits it
    const chainId = (await ethers.provider.getNetwork()).chainId;
    const contractAddr = await escrow.getAddress();
    const payloadHash = ethers.solidityPackedKeccak256(
      ["address", "uint256", "bytes32", "bytes32"],
      [contractAddr, chainId, linkPairHash, evidenceHash]
    );
    const sig = await moderator.signMessage(ethers.getBytes(payloadHash));

    await expect(
      escrow.connect(attacker).registerAttestedBenignLink(linkPairHash, evidenceHash, sig)
    ).to.emit(escrow, "BenignLinkAttested");

    expect(await escrow.isBenignLinkAttested(linkPairHash)).to.equal(true);

    // Moderator can revoke if needed
    await expect(escrow.connect(moderator).revokeAttestedBenignLink(linkPairHash)).to.emit(
      escrow,
      "BenignLinkRevoked"
    );
    expect(await escrow.isBenignLinkAttested(linkPairHash)).to.equal(false);
  });
});
