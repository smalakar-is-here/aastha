import 'package:meta/meta.dart';

/// MONCE-Tri campaign triage decision aligned with both the v0.2.0 REST API
/// schema and `AasthaMilestoneEscrow.TriageDecision` on-chain enum values.
enum TriageDecision {
  pending('PENDING', 0),
  autoApprove('AUTO_APPROVE', 1),
  humanReview('HUMAN_REVIEW', 2),
  autoFlag('AUTO_FLAG', 3);

  const TriageDecision(this.wireValue, this.onChainCode);

  /// Canonical JSON wire value (e.g. `AUTO_APPROVE`).
  final String wireValue;

  /// Integer enum value in `AasthaMilestoneEscrow.sol`.
  final int onChainCode;

  String toJson() => wireValue;

  static TriageDecision fromJson(Object? value) {
    if (value is int) {
      return TriageDecision.values.firstWhere(
        (e) => e.onChainCode == value,
        orElse: () => TriageDecision.humanReview,
      );
    }
    final normalized = value?.toString().trim().toUpperCase();
    return TriageDecision.values.firstWhere(
      (e) => e.wireValue == normalized,
      orElse: () => TriageDecision.humanReview,
    );
  }

  String label({bool bangla = false}) {
    switch (this) {
      case TriageDecision.pending:
        return bangla ? 'যাচাই অপেক্ষমাণ' : 'Pending Verification';
      case TriageDecision.autoApprove:
        return bangla ? 'স্বয়ংক্রিয় অনুমোদিত' : 'Auto Approved';
      case TriageDecision.humanReview:
        return bangla ? 'মডারেটর পর্যালোচনা প্রয়োজন' : 'Human Review Required';
      case TriageDecision.autoFlag:
        return bangla ? 'উচ্চ ঝুঁকি চিহ্নিত' : 'Auto Flagged';
    }
  }
}

/// CW-ALG v3 prescription triage outcome displayed to campaigners and reviewers.
enum RxTriageDecision {
  autoAcceptRx('AUTO_ACCEPT_RX'),
  pharmacistReview('PHARMACIST_REVIEW'),
  rejectUnreadable('REJECT_UNREADABLE');

  const RxTriageDecision(this.wireValue);

  final String wireValue;

  String toJson() => wireValue;

  static RxTriageDecision fromJson(Object? value) {
    final normalized = value?.toString().trim().toUpperCase();
    return RxTriageDecision.values.firstWhere(
      (e) => e.wireValue == normalized,
      orElse: () => RxTriageDecision.pharmacistReview,
    );
  }
}

/// On-chain campaign lifecycle status from `AasthaMilestoneEscrow.sol`.
enum EscrowCampaignStatus {
  active('ACTIVE'),
  completed('COMPLETED'),
  flagged('FLAGGED'),
  cancelled('CANCELLED');

  const EscrowCampaignStatus(this.wireValue);

  final String wireValue;

  String toJson() => wireValue;

  static EscrowCampaignStatus fromJson(Object? value) {
    final normalized = value?.toString().trim().toUpperCase();
    return EscrowCampaignStatus.values.firstWhere(
      (e) => e.wireValue == normalized,
      orElse: () => EscrowCampaignStatus.active,
    );
  }
}

/// Localized verification signal returned by MONCE-Tri.
@immutable
class VerificationSignal {
  const VerificationSignal({
    required this.code,
    required this.severity,
    required this.messageEn,
    required this.messageBn,
    this.evidence = const <String, dynamic>{},
  });

  final String code;
  final double severity;
  final String messageEn;
  final String messageBn;
  final Map<String, dynamic> evidence;

  factory VerificationSignal.fromJson(Map<String, dynamic> json) {
    return VerificationSignal(
      code: (json['code'] ?? '').toString(),
      severity: _asDouble(json['severity']),
      messageEn: (json['message_en'] ?? '').toString(),
      messageBn: (json['message_bn'] ?? '').toString(),
      evidence: json['evidence'] is Map<String, dynamic>
          ? Map<String, dynamic>.unmodifiable(
              json['evidence'] as Map<String, dynamic>,
            )
          : const <String, dynamic>{},
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'code': code,
      'severity': severity,
      'message_en': messageEn,
      'message_bn': messageBn,
      if (evidence.isNotEmpty) 'evidence': Map<String, dynamic>.from(evidence),
    };
  }

  @override
  bool operator ==(Object other) {
    return identical(this, other) ||
        (other is VerificationSignal &&
            other.code == code &&
            other.severity == severity &&
            other.messageEn == messageEn &&
            other.messageBn == messageBn &&
            _mapEquals(other.evidence, evidence));
  }

  @override
  int get hashCode =>
      Object.hash(code, severity, messageEn, messageBn, evidence.length);
}

/// Immutable response model for MONCE-Tri campaign triage (`/api/v2/campaigns/{id}/verify`).
@immutable
class MonceTriResult {
  const MonceTriResult({
    required this.schemaVersion,
    required this.campaignId,
    required this.triageDecision,
    required this.calibratedRiskScore,
    required this.riskScoreBps,
    required this.conformalAlpha,
    required this.conformalPredictionSet,
    required this.setSize,
    required this.uncertaintyFlag,
    required this.monotonicityVerified,
    required this.modalityContributions,
    required this.signals,
    required this.aiReportHash,
    required this.modelVersions,
    required this.evaluatedAt,
    required this.disclaimer,
  });

  final String schemaVersion;
  final String campaignId;
  final TriageDecision triageDecision;
  final double calibratedRiskScore;
  final int riskScoreBps;
  final double conformalAlpha;
  final List<TriageDecision> conformalPredictionSet;
  final int setSize;
  final bool uncertaintyFlag;
  final bool monotonicityVerified;
  final Map<String, double> modalityContributions;
  final List<VerificationSignal> signals;
  final String aiReportHash;
  final Map<String, String> modelVersions;
  final DateTime evaluatedAt;
  final String disclaimer;

  factory MonceTriResult.fromJson(Map<String, dynamic> json) {
    final rawSet = (json['conformal_prediction_set'] as List<dynamic>? ?? const <dynamic>[])
        .map(TriageDecision.fromJson)
        .toList(growable: false);

    final rawContrib = <String, double>{};
    if (json['modality_contributions'] is Map) {
      (json['modality_contributions'] as Map).forEach((key, value) {
        rawContrib[key.toString()] = _asDouble(value);
      });
    }

    final rawSignals = (json['signals'] as List<dynamic>? ?? const <dynamic>[])
        .whereType<Map<String, dynamic>>()
        .map(VerificationSignal.fromJson)
        .toList(growable: false);

    final rawVersions = <String, String>{};
    if (json['model_versions'] is Map) {
      (json['model_versions'] as Map).forEach((key, value) {
        rawVersions[key.toString()] = value.toString();
      });
    }

    return MonceTriResult(
      schemaVersion: (json['schema_version'] ?? '0.2.0').toString(),
      campaignId: (json['campaign_id'] ?? '').toString(),
      triageDecision: TriageDecision.fromJson(json['triage_decision']),
      calibratedRiskScore: _asDouble(json['calibrated_risk_score']),
      riskScoreBps: _asInt(json['risk_score_bps']),
      conformalAlpha: _asDouble(json['conformal_alpha'], fallback: 0.1),
      conformalPredictionSet: List<TriageDecision>.unmodifiable(rawSet),
      setSize: _asInt(json['set_size'], fallback: rawSet.length),
      uncertaintyFlag: json['uncertainty_flag'] == true,
      monotonicityVerified: json['monotonicity_verified'] == true,
      modalityContributions: Map<String, double>.unmodifiable(rawContrib),
      signals: List<VerificationSignal>.unmodifiable(rawSignals),
      aiReportHash: (json['ai_report_hash'] ?? '').toString(),
      modelVersions: Map<String, String>.unmodifiable(rawVersions),
      evaluatedAt: _parseDateTime(json['evaluated_at']) ?? DateTime.now().toUtc(),
      disclaimer: (json['disclaimer'] ?? '').toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'schema_version': schemaVersion,
      'campaign_id': campaignId,
      'triage_decision': triageDecision.toJson(),
      'calibrated_risk_score': calibratedRiskScore,
      'risk_score_bps': riskScoreBps,
      'conformal_alpha': conformalAlpha,
      'conformal_prediction_set':
          conformalPredictionSet.map((d) => d.toJson()).toList(growable: false),
      'set_size': setSize,
      'uncertainty_flag': uncertaintyFlag,
      'monotonicity_verified': monotonicityVerified,
      'modality_contributions': Map<String, double>.from(modalityContributions),
      'signals': signals.map((s) => s.toJson()).toList(growable: false),
      'ai_report_hash': aiReportHash,
      'model_versions': Map<String, String>.from(modelVersions),
      'evaluated_at': evaluatedAt.toUtc().toIso8601String(),
      'disclaimer': disclaimer,
    };
  }

  @override
  bool operator ==(Object other) {
    return identical(this, other) ||
        (other is MonceTriResult &&
            other.schemaVersion == schemaVersion &&
            other.campaignId == campaignId &&
            other.triageDecision == triageDecision &&
            other.calibratedRiskScore == calibratedRiskScore &&
            other.riskScoreBps == riskScoreBps &&
            other.conformalAlpha == conformalAlpha &&
            _listEquals(other.conformalPredictionSet, conformalPredictionSet) &&
            other.setSize == setSize &&
            other.uncertaintyFlag == uncertaintyFlag &&
            other.monotonicityVerified == monotonicityVerified &&
            _mapEquals(other.modalityContributions, modalityContributions) &&
            _listEquals(other.signals, signals) &&
            other.aiReportHash == aiReportHash &&
            _mapEquals(other.modelVersions, modelVersions) &&
            other.evaluatedAt == evaluatedAt &&
            other.disclaimer == disclaimer);
  }

  @override
  int get hashCode => Object.hash(
        schemaVersion,
        campaignId,
        triageDecision,
        calibratedRiskScore,
        riskScoreBps,
        aiReportHash,
        evaluatedAt,
      );
}

/// Extracted medicine entry from CW-ALG v3 prescription OCR.
@immutable
class RxMedicineEntry {
  const RxMedicineEntry({
    required this.brandName,
    required this.ocrConfidence,
    required this.lexiconSimilarity,
    required this.cwAlgScore,
    this.genericName,
    this.dosageForm,
    this.strength,
    this.regimen,
    this.box,
    this.oovAbstained = false,
  });

  final String brandName;
  final String? genericName;
  final String? dosageForm;
  final String? strength;
  final String? regimen;
  final double ocrConfidence;
  final double lexiconSimilarity;
  final double cwAlgScore;
  final List<int>? box;
  final bool oovAbstained;

  factory RxMedicineEntry.fromJson(Map<String, dynamic> json) {
    final rawBox = json['box'];
    final parsedBox = rawBox is List
        ? List<int>.unmodifiable(rawBox.map(_asInt))
        : null;

    return RxMedicineEntry(
      brandName: (json['brand_name'] ?? '').toString(),
      genericName: json['generic_name']?.toString(),
      dosageForm: json['dosage_form']?.toString(),
      strength: json['strength']?.toString(),
      regimen: json['regimen']?.toString(),
      ocrConfidence: _asDouble(json['ocr_confidence']),
      lexiconSimilarity: _asDouble(json['lexicon_similarity']),
      cwAlgScore: _asDouble(json['cw_alg_score']),
      box: parsedBox,
      oovAbstained: json['oov_abstained'] == true,
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'brand_name': brandName,
      'generic_name': genericName,
      'dosage_form': dosageForm,
      'strength': strength,
      'regimen': regimen,
      'ocr_confidence': ocrConfidence,
      'lexicon_similarity': lexiconSimilarity,
      'cw_alg_score': cwAlgScore,
      'box': box == null ? null : List<int>.from(box!),
      if (oovAbstained) 'oov_abstained': true,
    };
  }

  @override
  bool operator ==(Object other) {
    return identical(this, other) ||
        (other is RxMedicineEntry &&
            other.brandName == brandName &&
            other.genericName == genericName &&
            other.dosageForm == dosageForm &&
            other.strength == strength &&
            other.regimen == regimen &&
            other.ocrConfidence == ocrConfidence &&
            other.lexiconSimilarity == lexiconSimilarity &&
            other.cwAlgScore == cwAlgScore &&
            other.oovAbstained == oovAbstained);
  }

  @override
  int get hashCode => Object.hash(
        brandName,
        genericName,
        strength,
        cwAlgScore,
        oovAbstained,
      );
}

/// Word-level OCR recognition token from CW-ALG v3.
@immutable
class RxWordEntry {
  const RxWordEntry({
    required this.text,
    required this.ocrConfidence,
    required this.cwAlgScore,
    this.lexiconMatch,
    this.box,
  });

  final String text;
  final double ocrConfidence;
  final String? lexiconMatch;
  final double cwAlgScore;
  final List<int>? box;

  factory RxWordEntry.fromJson(Map<String, dynamic> json) {
    final rawBox = json['box'];
    final parsedBox = rawBox is List
        ? List<int>.unmodifiable(rawBox.map(_asInt))
        : null;

    return RxWordEntry(
      text: (json['text'] ?? '').toString(),
      ocrConfidence: _asDouble(json['ocr_confidence']),
      lexiconMatch: json['lexicon_match']?.toString(),
      cwAlgScore: _asDouble(json['cw_alg_score']),
      box: parsedBox,
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'text': text,
      'ocr_confidence': ocrConfidence,
      'lexicon_match': lexiconMatch,
      'cw_alg_score': cwAlgScore,
      'box': box == null ? null : List<int>.from(box!),
    };
  }

  @override
  bool operator ==(Object other) {
    return identical(this, other) ||
        (other is RxWordEntry &&
            other.text == text &&
            other.ocrConfidence == ocrConfidence &&
            other.lexiconMatch == lexiconMatch &&
            other.cwAlgScore == cwAlgScore);
  }

  @override
  int get hashCode => Object.hash(text, ocrConfidence, lexiconMatch, cwAlgScore);
}

/// Immutable response model for CW-ALG v3 prescription verification
/// (`/api/v2/prescriptions/verify`).
@immutable
class CwAlgRxResult {
  const CwAlgRxResult({
    required this.schemaVersion,
    required this.docId,
    required this.mode,
    required this.rawOcrText,
    required this.normalizedText,
    required this.overallConfidence,
    required this.adaptiveLexiconWeight,
    required this.requiresPharmacistReview,
    required this.rxDecision,
    required this.medicines,
    required this.words,
    required this.modelVersions,
    required this.evaluatedAt,
    required this.disclaimer,
    this.oovAbstained = false,
    this.oovAbstentionReason,
    this.oovTokens = const <String>[],
  });

  final String schemaVersion;
  final String docId;
  final String mode;
  final String rawOcrText;
  final String normalizedText;
  final double overallConfidence;
  final double adaptiveLexiconWeight;
  final bool requiresPharmacistReview;
  final RxTriageDecision rxDecision;
  final bool oovAbstained;
  final String? oovAbstentionReason;
  final List<String> oovTokens;
  final List<RxMedicineEntry> medicines;
  final List<RxWordEntry> words;
  final Map<String, String> modelVersions;
  final DateTime evaluatedAt;
  final String disclaimer;

  /// True when either the top-level payload or any extracted medicine triggered
  /// CW-ALG v3 out-of-vocabulary (OOV) abstention.
  bool get hasOovWarning =>
      oovAbstained ||
      oovTokens.isNotEmpty ||
      medicines.any((m) => m.oovAbstained);

  factory CwAlgRxResult.fromJson(Map<String, dynamic> json) {
    final medicines = (json['medicines'] as List<dynamic>? ?? const <dynamic>[])
        .whereType<Map<String, dynamic>>()
        .map(RxMedicineEntry.fromJson)
        .toList(growable: false);

    final words = (json['words'] as List<dynamic>? ?? const <dynamic>[])
        .whereType<Map<String, dynamic>>()
        .map(RxWordEntry.fromJson)
        .toList(growable: false);

    final rawVersions = <String, String>{};
    if (json['model_versions'] is Map) {
      (json['model_versions'] as Map).forEach((key, value) {
        rawVersions[key.toString()] = value.toString();
      });
    }

    final overallConfidence = _asDouble(json['overall_confidence']);
    final requiresReview = json['requires_pharmacist_review'] == true;
    final oovTokens = (json['oov_tokens'] as List<dynamic>? ?? const <dynamic>[])
        .map((e) => e.toString())
        .toList(growable: false);
    final oovAbstained = json['oov_abstained'] == true ||
        oovTokens.isNotEmpty ||
        medicines.any((m) => m.oovAbstained);

    final decision = json['rx_decision'] != null
        ? RxTriageDecision.fromJson(json['rx_decision'])
        : _deriveRxDecision(
            overallConfidence: overallConfidence,
            requiresPharmacistReview: requiresReview,
            oovAbstained: oovAbstained,
            hasText: (json['raw_ocr_text'] ?? '').toString().trim().isNotEmpty,
          );

    return CwAlgRxResult(
      schemaVersion: (json['schema_version'] ?? '0.2.0').toString(),
      docId: (json['doc_id'] ?? '').toString(),
      mode: (json['mode'] ?? 'auto').toString(),
      rawOcrText: (json['raw_ocr_text'] ?? '').toString(),
      normalizedText: (json['normalized_text'] ?? '').toString(),
      overallConfidence: overallConfidence,
      adaptiveLexiconWeight: _asDouble(json['adaptive_lexicon_weight']),
      requiresPharmacistReview: requiresReview,
      rxDecision: decision,
      oovAbstained: oovAbstained,
      oovAbstentionReason: json['oov_abstention_reason']?.toString(),
      oovTokens: List<String>.unmodifiable(oovTokens),
      medicines: List<RxMedicineEntry>.unmodifiable(medicines),
      words: List<RxWordEntry>.unmodifiable(words),
      modelVersions: Map<String, String>.unmodifiable(rawVersions),
      evaluatedAt: _parseDateTime(json['evaluated_at']) ?? DateTime.now().toUtc(),
      disclaimer: (json['disclaimer'] ?? '').toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'schema_version': schemaVersion,
      'doc_id': docId,
      'mode': mode,
      'raw_ocr_text': rawOcrText,
      'normalized_text': normalizedText,
      'overall_confidence': overallConfidence,
      'adaptive_lexicon_weight': adaptiveLexiconWeight,
      'requires_pharmacist_review': requiresPharmacistReview,
      'rx_decision': rxDecision.toJson(),
      'oov_abstained': oovAbstained,
      if (oovAbstentionReason != null)
        'oov_abstention_reason': oovAbstentionReason,
      if (oovTokens.isNotEmpty) 'oov_tokens': List<String>.from(oovTokens),
      'medicines': medicines.map((m) => m.toJson()).toList(growable: false),
      'words': words.map((w) => w.toJson()).toList(growable: false),
      'model_versions': Map<String, String>.from(modelVersions),
      'evaluated_at': evaluatedAt.toUtc().toIso8601String(),
      'disclaimer': disclaimer,
    };
  }

  static RxTriageDecision _deriveRxDecision({
    required double overallConfidence,
    required bool requiresPharmacistReview,
    required bool oovAbstained,
    required bool hasText,
  }) {
    if (!hasText || overallConfidence < 0.45) {
      return RxTriageDecision.rejectUnreadable;
    }
    if (requiresPharmacistReview || oovAbstained || overallConfidence < 0.85) {
      return RxTriageDecision.pharmacistReview;
    }
    return RxTriageDecision.autoAcceptRx;
  }

  @override
  bool operator ==(Object other) {
    return identical(this, other) ||
        (other is CwAlgRxResult &&
            other.schemaVersion == schemaVersion &&
            other.docId == docId &&
            other.mode == mode &&
            other.rawOcrText == rawOcrText &&
            other.normalizedText == normalizedText &&
            other.overallConfidence == overallConfidence &&
            other.adaptiveLexiconWeight == adaptiveLexiconWeight &&
            other.requiresPharmacistReview == requiresPharmacistReview &&
            other.rxDecision == rxDecision &&
            other.oovAbstained == oovAbstained &&
            other.oovAbstentionReason == oovAbstentionReason &&
            _listEquals(other.oovTokens, oovTokens) &&
            _listEquals(other.medicines, medicines) &&
            _listEquals(other.words, words) &&
            _mapEquals(other.modelVersions, modelVersions) &&
            other.evaluatedAt == evaluatedAt &&
            other.disclaimer == disclaimer);
  }

  @override
  int get hashCode => Object.hash(
        schemaVersion,
        docId,
        overallConfidence,
        rxDecision,
        oovAbstained,
        evaluatedAt,
      );
}

/// Immutable on-chain milestone record aligned with `AasthaMilestoneEscrow.sol`
/// and `blockchain_attestation.schema.json`.
@immutable
class EscrowMilestone {
  const EscrowMilestone({
    required this.milestoneIndex,
    required this.amountWei,
    required this.released,
    this.description = '',
    this.amountBdt,
    this.receiptHash,
    this.releasedAt,
  });

  final int milestoneIndex;
  final String description;

  /// Base-10 unsigned integer string (wei) for precision-safe EVM interop.
  final String amountWei;

  /// Optional BDT equivalent for donor-facing mobile displays in Bangladesh.
  final double? amountBdt;

  /// 32-byte hex digest (`0x...`) of the hospital invoice/receipt anchored on release.
  final String? receiptHash;
  final bool released;
  final DateTime? releasedAt;

  factory EscrowMilestone.fromJson(Map<String, dynamic> json) {
    return EscrowMilestone(
      milestoneIndex: _asInt(json['milestone_index']),
      description: (json['description'] ?? '').toString(),
      amountWei: (json['amount_wei'] ?? '0').toString(),
      amountBdt:
          json['amount_bdt'] == null ? null : _asDouble(json['amount_bdt']),
      receiptHash: json['receipt_hash']?.toString(),
      released: json['released'] == true,
      releasedAt: _parseDateTime(json['released_at']),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'milestone_index': milestoneIndex,
      if (description.isNotEmpty) 'description': description,
      'amount_wei': amountWei,
      if (amountBdt != null) 'amount_bdt': amountBdt,
      'receipt_hash': receiptHash,
      'released': released,
      'released_at': releasedAt?.toUtc().toIso8601String(),
    };
  }

  @override
  bool operator ==(Object other) {
    return identical(this, other) ||
        (other is EscrowMilestone &&
            other.milestoneIndex == milestoneIndex &&
            other.description == description &&
            other.amountWei == amountWei &&
            other.amountBdt == amountBdt &&
            other.receiptHash == receiptHash &&
            other.released == released &&
            other.releasedAt == releasedAt);
  }

  @override
  int get hashCode => Object.hash(
        milestoneIndex,
        description,
        amountWei,
        receiptHash,
        released,
        releasedAt,
      );
}

/// Aggregated on-chain transparency snapshot for `AasthaMilestoneEscrow`.
@immutable
class EscrowTransparencySummary {
  const EscrowTransparencySummary({
    required this.network,
    required this.chainId,
    required this.contractAddress,
    required this.campaignId,
    required this.onchainCampaignId,
    required this.beneficiaryWallet,
    required this.hospitalWallet,
    required this.aiReportHash,
    required this.triageDecision,
    required this.campaignStatus,
    required this.riskScoreBps,
    required this.milestones,
    this.txHash,
    this.moderatorVerified = false,
    this.targetAmountBdt = 0,
    this.totalRaisedBdt = 0,
    this.totalReleasedBdt = 0,
    this.donorContributionBdt = 0,
    this.refundClaimed = false,
    this.attestedAt,
  });

  final String network;
  final int chainId;
  final String contractAddress;
  final String campaignId;
  final int onchainCampaignId;
  final String beneficiaryWallet;
  final String hospitalWallet;
  final String aiReportHash;
  final String? txHash;
  final TriageDecision triageDecision;
  final EscrowCampaignStatus campaignStatus;
  final int riskScoreBps;
  final bool moderatorVerified;
  final double targetAmountBdt;
  final double totalRaisedBdt;
  final double totalReleasedBdt;
  final double donorContributionBdt;
  final bool refundClaimed;
  final List<EscrowMilestone> milestones;
  final DateTime? attestedAt;

  int get releasedMilestoneCount => milestones.where((m) => m.released).length;

  double get milestoneCompletionRatio =>
      milestones.isEmpty ? 0.0 : releasedMilestoneCount / milestones.length;

  /// Matches `AasthaMilestoneEscrow.sol`: beneficiary and hospital payout wallets
  /// are enforced to be distinct addresses on-chain.
  bool get hasDistinctHospitalWallet =>
      beneficiaryWallet.isNotEmpty &&
      hospitalWallet.isNotEmpty &&
      beneficiaryWallet.toLowerCase() != hospitalWallet.toLowerCase();

  /// Donor refund eligibility mirrored from `AasthaMilestoneEscrow.claimRefund`:
  /// active when the campaign is flagged or cancelled (or auto-flagged without
  /// moderator override) and the donor has an unclaimed contribution.
  bool get isRefundWindowOpen =>
      campaignStatus == EscrowCampaignStatus.flagged ||
      campaignStatus == EscrowCampaignStatus.cancelled ||
      (triageDecision == TriageDecision.autoFlag && !moderatorVerified);

  bool get isDonorRefundEligible =>
      isRefundWindowOpen && donorContributionBdt > 0 && !refundClaimed;

  factory EscrowTransparencySummary.fromJson(Map<String, dynamic> json) {
    final milestones = (json['milestones'] as List<dynamic>? ?? const <dynamic>[])
        .whereType<Map<String, dynamic>>()
        .map(EscrowMilestone.fromJson)
        .toList(growable: false);

    return EscrowTransparencySummary(
      network: (json['network'] ?? 'polygon_amoy').toString(),
      chainId: _asInt(json['chain_id'], fallback: 80002),
      contractAddress: (json['contract_address'] ?? '').toString(),
      campaignId: (json['campaign_id'] ?? '').toString(),
      onchainCampaignId: _asInt(json['onchain_campaign_id']),
      beneficiaryWallet: (json['beneficiary_wallet'] ?? '').toString(),
      hospitalWallet: (json['hospital_wallet'] ?? '').toString(),
      aiReportHash: (json['ai_report_hash'] ?? '').toString(),
      txHash: json['tx_hash']?.toString(),
      triageDecision: TriageDecision.fromJson(json['triage_decision']),
      campaignStatus: EscrowCampaignStatus.fromJson(json['campaign_status']),
      riskScoreBps: _asInt(json['risk_score_bps']),
      moderatorVerified: json['moderator_verified'] == true,
      targetAmountBdt: _asDouble(json['target_amount_bdt']),
      totalRaisedBdt: _asDouble(json['total_raised_bdt']),
      totalReleasedBdt: _asDouble(json['total_released_bdt']),
      donorContributionBdt: _asDouble(json['donor_contribution_bdt']),
      refundClaimed: json['refund_claimed'] == true,
      milestones: List<EscrowMilestone>.unmodifiable(milestones),
      attestedAt: _parseDateTime(json['attested_at']),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'network': network,
      'chain_id': chainId,
      'contract_address': contractAddress,
      'campaign_id': campaignId,
      'onchain_campaign_id': onchainCampaignId,
      'beneficiary_wallet': beneficiaryWallet,
      'hospital_wallet': hospitalWallet,
      'ai_report_hash': aiReportHash,
      'tx_hash': txHash,
      'triage_decision': triageDecision.toJson(),
      'campaign_status': campaignStatus.toJson(),
      'risk_score_bps': riskScoreBps,
      'moderator_verified': moderatorVerified,
      'target_amount_bdt': targetAmountBdt,
      'total_raised_bdt': totalRaisedBdt,
      'total_released_bdt': totalReleasedBdt,
      'donor_contribution_bdt': donorContributionBdt,
      'refund_claimed': refundClaimed,
      'milestones': milestones.map((m) => m.toJson()).toList(growable: false),
      if (attestedAt != null) 'attested_at': attestedAt!.toUtc().toIso8601String(),
    };
  }
}

double _asDouble(Object? value, {double fallback = 0.0}) {
  if (value is num) return value.toDouble();
  if (value is String) return double.tryParse(value) ?? fallback;
  return fallback;
}

int _asInt(Object? value, {int fallback = 0}) {
  if (value is int) return value;
  if (value is num) return value.toInt();
  if (value is String) return int.tryParse(value) ?? fallback;
  return fallback;
}

DateTime? _parseDateTime(Object? value) {
  if (value == null) return null;
  if (value is DateTime) return value.toUtc();
  if (value is String && value.trim().isNotEmpty) {
    return DateTime.tryParse(value)?.toUtc();
  }
  return null;
}

bool _listEquals<T>(List<T> a, List<T> b) {
  if (a.length != b.length) return false;
  for (var i = 0; i < a.length; i++) {
    if (a[i] != b[i]) return false;
  }
  return true;
}

bool _mapEquals<K, V>(Map<K, V> a, Map<K, V> b) {
  if (a.length != b.length) return false;
  for (final entry in a.entries) {
    if (!b.containsKey(entry.key) || b[entry.key] != entry.value) {
      return false;
    }
  }
  return true;
}
