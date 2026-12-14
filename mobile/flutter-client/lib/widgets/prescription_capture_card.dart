import 'package:flutter/material.dart';

import '../models/triage_models.dart';
import '../services/aastha_api_client.dart';

/// Displays CW-ALG v3 prescription OCR confidence, OOV abstention warnings,
/// and the `AUTO_ACCEPT_RX` / `PHARMACIST_REVIEW` / `REJECT_UNREADABLE` badge.
class PrescriptionCaptureCard extends StatelessWidget {
  const PrescriptionCaptureCard({
    super.key,
    required this.result,
    this.locale = AasthaLocale.enUS,
    this.onRetakePhoto,
    this.onRequestPharmacistReview,
  });

  final CwAlgRxResult result;
  final AasthaLocale locale;
  final VoidCallback? onRetakePhoto;
  final VoidCallback? onRequestPharmacistReview;

  bool get _isBn => locale.isBangla;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final badgeStyle = _badgeStyleFor(result.rxDecision);
    final confidencePct = (result.overallConfidence.clamp(0.0, 1.0) * 100);
    final lexiconWeightPct =
        (result.adaptiveLexiconWeight.clamp(0.0, 1.0) * 100);

    return Card(
      elevation: 1.5,
      margin: const EdgeInsets.symmetric(vertical: 8),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: badgeStyle.borderColor.withOpacity(0.45)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _buildHeader(theme, badgeStyle),
            const SizedBox(height: 14),
            _buildConfidenceSection(
              theme,
              confidencePct: confidencePct,
              lexiconWeightPct: lexiconWeightPct,
              accentColor: badgeStyle.foregroundColor,
            ),
            if (result.hasOovWarning) ...[
              const SizedBox(height: 12),
              _buildOovAbstentionWarning(theme),
            ],
            if (result.medicines.isNotEmpty) ...[
              const SizedBox(height: 14),
              _buildMedicinesList(theme),
            ] else if (result.normalizedText.trim().isNotEmpty) ...[
              const SizedBox(height: 14),
              _buildTextPreview(theme),
            ],
            if (onRetakePhoto != null || onRequestPharmacistReview != null) ...[
              const SizedBox(height: 16),
              _buildActionRow(),
            ],
            if (result.disclaimer.trim().isNotEmpty) ...[
              const SizedBox(height: 12),
              Text(
                result.disclaimer,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                  fontSize: 11,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(ThemeData theme, _RxBadgeStyle badgeStyle) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                _isBn
                    ? 'প্রেসক্রিপশন যাচাই (CW-ALG v3)'
                    : 'Prescription Verification (CW-ALG v3)',
                style: theme.textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                '${_isBn ? 'ডকুমেন্ট' : 'Doc'}: ${result.docId} • ${result.mode.toUpperCase()}',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(width: 8),
        Semantics(
          label: 'Prescription decision ${result.rxDecision.wireValue}',
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: badgeStyle.backgroundColor,
              borderRadius: BorderRadius.circular(20),
              border: Border.all(color: badgeStyle.borderColor),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  badgeStyle.icon,
                  size: 15,
                  color: badgeStyle.foregroundColor,
                ),
                const SizedBox(width: 6),
                Text(
                  result.rxDecision.wireValue,
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: badgeStyle.foregroundColor,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 0.3,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildConfidenceSection(
    ThemeData theme, {
    required double confidencePct,
    required double lexiconWeightPct,
    required Color accentColor,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              _isBn ? 'CW-ALG v3 OCR কনফিডেন্স' : 'CW-ALG v3 OCR Confidence',
              style: theme.textTheme.labelLarge?.copyWith(
                fontWeight: FontWeight.w600,
              ),
            ),
            Text(
              '${confidencePct.toStringAsFixed(1)}%',
              style: theme.textTheme.titleSmall?.copyWith(
                color: accentColor,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(6),
          child: LinearProgressIndicator(
            value: result.overallConfidence.clamp(0.0, 1.0),
            minHeight: 8,
            backgroundColor: theme.colorScheme.surfaceContainerHighest,
            valueColor: AlwaysStoppedAnimation<Color>(accentColor),
          ),
        ),
        const SizedBox(height: 6),
        Text(
          _isBn
              ? 'অ্যাডাপ্টিভ লেক্সিকন ওজন: ${lexiconWeightPct.toStringAsFixed(0)}%'
              : 'Adaptive lexicon weight: ${lexiconWeightPct.toStringAsFixed(0)}%',
          style: theme.textTheme.bodySmall?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
      ],
    );
  }

  Widget _buildOovAbstentionWarning(ThemeData theme) {
    final tokensLabel = result.oovTokens.isNotEmpty
        ? ' (${result.oovTokens.join(', ')})'
        : '';
    final defaultMsg = _isBn
        ? 'অপরিচিত ওষুধের নাম (OOV) শনাক্ত হওয়ায় সিস্টেম অনুমান থেকে বিরত থেকেছে$tokensLabel। নিরাপদ যাচাইয়ের জন্য ফার্মাসিস্ট রিভিউ প্রয়োজন।'
        : 'Out-of-vocabulary (OOV) medication token detected$tokensLabel. CW-ALG v3 abstained from forced brand matching; pharmacist verification is required.';

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFFFF8E1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFFFB300)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(
            Icons.warning_amber_rounded,
            color: Color(0xFFE65100),
            size: 20,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  _isBn
                      ? 'OOV অ্যাবস্টেনশন সতর্কতা'
                      : 'OOV Abstention Warning',
                  style: theme.textTheme.labelLarge?.copyWith(
                    color: const Color(0xFFBF360C),
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  result.oovAbstentionReason?.trim().isNotEmpty == true
                      ? result.oovAbstentionReason!
                      : defaultMsg,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: const Color(0xFF5D4037),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMedicinesList(ThemeData theme) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          _isBn ? 'শনাক্তকৃত ওষুধসমূহ' : 'Detected Medicines',
          style: theme.textTheme.labelLarge?.copyWith(
            fontWeight: FontWeight.w600,
          ),
        ),
        const SizedBox(height: 8),
        ...result.medicines.map((med) {
          final subtitleParts = <String>[
            if (med.genericName != null && med.genericName!.isNotEmpty)
              med.genericName!,
            if (med.strength != null && med.strength!.isNotEmpty) med.strength!,
            if (med.regimen != null && med.regimen!.isNotEmpty) med.regimen!,
          ];
          return Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(
              children: [
                Icon(
                  med.oovAbstained
                      ? Icons.help_outline_rounded
                      : Icons.medication_outlined,
                  size: 18,
                  color: med.oovAbstained
                      ? const Color(0xFFE65100)
                      : theme.colorScheme.primary,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        med.brandName,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      if (subtitleParts.isNotEmpty)
                        Text(
                          subtitleParts.join(' • '),
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: theme.colorScheme.onSurfaceVariant,
                          ),
                        ),
                    ],
                  ),
                ),
                Text(
                  '${(med.cwAlgScore.clamp(0.0, 1.0) * 100).toStringAsFixed(0)}%',
                  style: theme.textTheme.labelMedium?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          );
        }),
      ],
    );
  }

  Widget _buildTextPreview(ThemeData theme) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Text(
        result.normalizedText,
        maxLines: 3,
        overflow: TextOverflow.ellipsis,
        style: theme.textTheme.bodySmall,
      ),
    );
  }

  Widget _buildActionRow() {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        if (onRetakePhoto != null)
          OutlinedButton.icon(
            onPressed: onRetakePhoto,
            icon: const Icon(Icons.camera_alt_outlined, size: 18),
            label: Text(_isBn ? 'আবার ছবি তুলুন' : 'Retake Photo'),
          ),
        if (onRequestPharmacistReview != null &&
            result.rxDecision != RxTriageDecision.autoAcceptRx)
          FilledButton.tonalIcon(
            onPressed: onRequestPharmacistReview,
            icon: const Icon(Icons.local_pharmacy_outlined, size: 18),
            label: Text(
              _isBn ? 'ফার্মাসিস্ট রিভিউ পাঠান' : 'Send to Pharmacist',
            ),
          ),
      ],
    );
  }

  _RxBadgeStyle _badgeStyleFor(RxTriageDecision decision) {
    switch (decision) {
      case RxTriageDecision.autoAcceptRx:
        return const _RxBadgeStyle(
          backgroundColor: Color(0xFFE8F5E9),
          foregroundColor: Color(0xFF1B5E20),
          borderColor: Color(0xFF66BB6A),
          icon: Icons.verified_rounded,
        );
      case RxTriageDecision.pharmacistReview:
        return const _RxBadgeStyle(
          backgroundColor: Color(0xFFFFF3E0),
          foregroundColor: Color(0xFFE65100),
          borderColor: Color(0xFFFFA726),
          icon: Icons.fact_check_outlined,
        );
      case RxTriageDecision.rejectUnreadable:
        return const _RxBadgeStyle(
          backgroundColor: Color(0xFFFFEBEE),
          foregroundColor: Color(0xFFB71C1C),
          borderColor: Color(0xFFEF5350),
          icon: Icons.error_outline_rounded,
        );
    }
  }
}

class _RxBadgeStyle {
  const _RxBadgeStyle({
    required this.backgroundColor,
    required this.foregroundColor,
    required this.borderColor,
    required this.icon,
  });

  final Color backgroundColor;
  final Color foregroundColor;
  final Color borderColor;
  final IconData icon;
}
