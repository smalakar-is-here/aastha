import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/triage_models.dart';
import '../services/aastha_api_client.dart';

/// Modal bottom sheet displaying on-chain `AasthaMilestoneEscrow` verification
/// hashes, milestone disbursement progress, and donor refund eligibility.
class EscrowTransparencySheet extends StatelessWidget {
  const EscrowTransparencySheet({
    super.key,
    required this.summary,
    this.locale = AasthaLocale.enUS,
    this.onClaimRefund,
    this.onOpenBlockExplorer,
  });

  final EscrowTransparencySummary summary;
  final AasthaLocale locale;
  final VoidCallback? onClaimRefund;
  final VoidCallback? onOpenBlockExplorer;

  bool get _isBn => locale.isBangla;

  /// Convenience helper to present [EscrowTransparencySheet] as a modal sheet.
  static Future<void> show(
    BuildContext context, {
    required EscrowTransparencySummary summary,
    AasthaLocale locale = AasthaLocale.enUS,
    VoidCallback? onClaimRefund,
    VoidCallback? onOpenBlockExplorer,
  }) {
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => EscrowTransparencySheet(
        summary: summary,
        locale: locale,
        onClaimRefund: onClaimRefund,
        onOpenBlockExplorer: onOpenBlockExplorer,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return DraggableScrollableSheet(
      initialChildSize: 0.78,
      minChildSize: 0.5,
      maxChildSize: 0.94,
      expand: false,
      builder: (context, scrollController) {
        return ListView(
          controller: scrollController,
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 28),
          children: [
            Center(
              child: Container(
                width: 40,
                height: 4,
                decoration: BoxDecoration(
                  color: theme.colorScheme.outlineVariant,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
            ),
            const SizedBox(height: 16),
            _buildHeader(theme),
            const SizedBox(height: 16),
            _buildVerificationHashCard(context, theme),
            const SizedBox(height: 16),
            _buildMilestoneProgressSection(theme),
            const SizedBox(height: 16),
            _buildRefundEligibilityCard(theme),
            if (onOpenBlockExplorer != null) ...[
              const SizedBox(height: 16),
              OutlinedButton.icon(
                onPressed: onOpenBlockExplorer,
                icon: const Icon(Icons.open_in_new_rounded, size: 18),
                label: Text(
                  _isBn ? 'ব্লক এক্সপ্লোরারে দেখুন' : 'View on Block Explorer',
                ),
              ),
            ],
          ],
        );
      },
    );
  }

  Widget _buildHeader(ThemeData theme) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                _isBn
                    ? 'অন-চেইন এসক্রো স্বচ্ছতা'
                    : 'On-Chain Escrow Transparency',
                style: theme.textTheme.titleLarge?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                'AasthaMilestoneEscrow • ${_formatNetwork(summary.network)} (Chain ${summary.chainId})',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(width: 8),
        Chip(
          label: Text(
            summary.triageDecision.label(bangla: _isBn),
            style: theme.textTheme.labelSmall?.copyWith(
              fontWeight: FontWeight.w700,
            ),
          ),
          visualDensity: VisualDensity.compact,
        ),
      ],
    );
  }

  Widget _buildVerificationHashCard(BuildContext context, ThemeData theme) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildHashRow(
            context,
            theme,
            label: _isBn ? 'AI রিপোর্ট হ্যাশ (bytes32)' : 'AI Report Hash (bytes32)',
            value: summary.aiReportHash,
          ),
          const Divider(height: 18),
          _buildHashRow(
            context,
            theme,
            label: _isBn ? 'এসক্রো কন্ট্রাক্ট' : 'Escrow Contract',
            value: summary.contractAddress,
          ),
          if (summary.txHash != null && summary.txHash!.isNotEmpty) ...[
            const Divider(height: 18),
            _buildHashRow(
              context,
              theme,
              label: _isBn ? 'অ্যাটেস্টেশন Tx হ্যাশ' : 'Attestation Tx Hash',
              value: summary.txHash!,
            ),
          ],
          const SizedBox(height: 10),
          Row(
            children: [
              Icon(
                summary.hasDistinctHospitalWallet
                    ? Icons.verified_user_outlined
                    : Icons.gpp_maybe_outlined,
                size: 16,
                color: summary.hasDistinctHospitalWallet
                    ? const Color(0xFF1B5E20)
                    : const Color(0xFFE65100),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  summary.hasDistinctHospitalWallet
                      ? (_isBn
                          ? 'হাসপাতাল ও সুবিধাভোগীর ওয়ালেট পৃথকভাবে যাচাইকৃত'
                          : 'Hospital & beneficiary wallets verified distinct on-chain')
                      : (_isBn
                          ? 'ওয়ালেট পৃথকীকরণ যাচাই অপেক্ষমাণ'
                          : 'Wallet separation pending verification'),
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildHashRow(
    BuildContext context,
    ThemeData theme, {
    required String label,
    required String value,
  }) {
    final displayValue = _shortenHash(value);
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: theme.textTheme.labelSmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                displayValue,
                style: theme.textTheme.bodyMedium?.copyWith(
                  fontFamily: 'monospace',
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
        IconButton(
          tooltip: _isBn ? 'কপি করুন' : 'Copy hash',
          icon: const Icon(Icons.copy_rounded, size: 18),
          onPressed: value.isEmpty
              ? null
              : () async {
                  await Clipboard.setData(ClipboardData(text: value));
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(
                        content: Text(
                          _isBn ? 'হ্যাশ কপি করা হয়েছে' : 'Copied to clipboard',
                        ),
                        duration: const Duration(seconds: 2),
                      ),
                    );
                  }
                },
        ),
      ],
    );
  }

  Widget _buildMilestoneProgressSection(ThemeData theme) {
    final total = summary.milestones.length;
    final released = summary.releasedMilestoneCount;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              _isBn ? 'মাইলস্টোন অগ্রগতি' : 'Milestone Progress',
              style: theme.textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w700,
              ),
            ),
            Text(
              '$released / $total ${_isBn ? 'ছাড়কৃত' : 'released'}',
              style: theme.textTheme.labelLarge?.copyWith(
                color: theme.colorScheme.primary,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        ClipRRect(
          borderRadius: BorderRadius.circular(6),
          child: LinearProgressIndicator(
            value: summary.milestoneCompletionRatio.clamp(0.0, 1.0),
            minHeight: 8,
          ),
        ),
        if (summary.targetAmountBdt > 0) ...[
          const SizedBox(height: 6),
          Text(
            _isBn
                ? 'সংগৃহীত: ৳${summary.totalRaisedBdt.toStringAsFixed(0)} • ছাড়কৃত: ৳${summary.totalReleasedBdt.toStringAsFixed(0)} / লক্ষ্য: ৳${summary.targetAmountBdt.toStringAsFixed(0)}'
                : 'Raised: BDT ${summary.totalRaisedBdt.toStringAsFixed(0)} • Released: BDT ${summary.totalReleasedBdt.toStringAsFixed(0)} / Target: BDT ${summary.targetAmountBdt.toStringAsFixed(0)}',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
        ],
        const SizedBox(height: 12),
        if (summary.milestones.isEmpty)
          Text(
            _isBn
                ? 'এখনো কোনো মাইলস্টোন যুক্ত হয়নি।'
                : 'No milestones registered yet.',
            style: theme.textTheme.bodySmall,
          )
        else
          ...summary.milestones.map((m) => _buildMilestoneTile(theme, m)),
      ],
    );
  }

  Widget _buildMilestoneTile(ThemeData theme, EscrowMilestone milestone) {
    final amountText = milestone.amountBdt != null
        ? (_isBn
            ? '৳${milestone.amountBdt!.toStringAsFixed(0)}'
            : 'BDT ${milestone.amountBdt!.toStringAsFixed(0)}')
        : '${milestone.amountWei} wei';

    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: milestone.released
            ? const Color(0xFFF1F8E9)
            : theme.colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: milestone.released
              ? const Color(0xFF81C784)
              : theme.colorScheme.outlineVariant,
        ),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            milestone.released
                ? Icons.check_circle_rounded
                : Icons.radio_button_unchecked_rounded,
            size: 20,
            color: milestone.released
                ? const Color(0xFF2E7D32)
                : theme.colorScheme.outline,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Expanded(
                      child: Text(
                        milestone.description.isNotEmpty
                            ? milestone.description
                            : '${_isBn ? 'মাইলস্টোন' : 'Milestone'} #${milestone.milestoneIndex + 1}',
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Text(
                      amountText,
                      style: theme.textTheme.labelMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
                if (milestone.receiptHash != null &&
                    milestone.receiptHash!.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(
                    '${_isBn ? 'রসিদ হ্যাশ' : 'Receipt'}: ${_shortenHash(milestone.receiptHash!)}',
                    style: theme.textTheme.bodySmall?.copyWith(
                      fontFamily: 'monospace',
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildRefundEligibilityCard(ThemeData theme) {
    final bool eligible = summary.isDonorRefundEligible;
    final bool windowOpen = summary.isRefundWindowOpen;
    final bool claimed = summary.refundClaimed;

    final Color bgColor;
    final Color borderColor;
    final Color accentColor;
    final IconData icon;
    final String title;
    final String body;

    if (claimed) {
      bgColor = const Color(0xFFE8F5E9);
      borderColor = const Color(0xFF66BB6A);
      accentColor = const Color(0xFF1B5E20);
      icon = Icons.check_circle_outline_rounded;
      title = _isBn ? 'রিফান্ড সম্পন্ন হয়েছে' : 'Refund Already Claimed';
      body = _isBn
          ? 'এই ক্যাম্পেইনের জন্য আপনার অনুদান ইতোমধ্যে রিফান্ড করা হয়েছে।'
          : 'Your escrowed contribution for this campaign has already been refunded.';
    } else if (eligible) {
      bgColor = const Color(0xFFFFF3E0);
      borderColor = const Color(0xFFFFA726);
      accentColor = const Color(0xFFE65100);
      icon = Icons.currency_exchange_rounded;
      title = _isBn ? 'রিফান্ডের জন্য যোগ্য' : 'Eligible for Donor Refund';
      body = _isBn
          ? 'ক্যাম্পেইনটি বাতিল বা ফ্ল্যাগড হওয়ায় আপনি ৳${summary.donorContributionBdt.toStringAsFixed(0)} রিফান্ড দাবি করতে পারবেন।'
          : 'This campaign is flagged or cancelled. You can claim your BDT ${summary.donorContributionBdt.toStringAsFixed(0)} contribution directly from escrow.';
    } else if (windowOpen) {
      bgColor = theme.colorScheme.surfaceContainerLow;
      borderColor = theme.colorScheme.outlineVariant;
      accentColor = theme.colorScheme.onSurface;
      icon = Icons.info_outline_rounded;
      title = _isBn ? 'রিফান্ড উইন্ডো সক্রিয়' : 'Refund Window Open';
      body = _isBn
          ? 'এই ক্যাম্পেইনের জন্য রিফান্ড চালু আছে, তবে আপনার অ্যাকাউন্টে দাবিযোগ্য কোনো অনুদান পাওয়া যায়নি।'
          : 'Refunds are enabled for this campaign, but no claimable contribution was found for the active donor.';
    } else {
      bgColor = const Color(0xFFE3F2FD);
      borderColor = const Color(0xFF64B5F6);
      accentColor = const Color(0xFF0D47A1);
      icon = Icons.shield_outlined;
      title = _isBn ? 'এসক্রো সুরক্ষিত' : 'Protected in Milestone Escrow';
      body = _isBn
          ? 'ক্যাম্পেইনটি সক্রিয় আছে। কোনো মাইলস্টোন বাতিল বা ফ্ল্যাগড হলে অব্যবহৃত তহবিলের রিফান্ড স্বয়ংক্রিয়ভাবে চালু হবে।'
          : 'Campaign funds remain protected in AasthaMilestoneEscrow. Refunds unlock automatically if the campaign is flagged or cancelled.';
    }

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: borderColor),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: accentColor, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  title,
                  style: theme.textTheme.titleSmall?.copyWith(
                    color: accentColor,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            body,
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurface,
            ),
          ),
          if (eligible && onClaimRefund != null) ...[
            const SizedBox(height: 12),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: onClaimRefund,
                icon: const Icon(Icons.replay_rounded, size: 18),
                label: Text(
                  _isBn ? 'রিফান্ড দাবি করুন' : 'Claim Escrow Refund',
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }

  static String _shortenHash(String hash) {
    final trimmed = hash.trim();
    if (trimmed.length <= 18) return trimmed.isEmpty ? '—' : trimmed;
    return '${trimmed.substring(0, 10)}...${trimmed.substring(trimmed.length - 8)}';
  }

  static String _formatNetwork(String network) {
    switch (network) {
      case 'polygon_pos':
        return 'Polygon PoS';
      case 'polygon_amoy':
        return 'Polygon Amoy';
      case 'arbitrum_one':
        return 'Arbitrum One';
      case 'hardhat_local':
        return 'Hardhat Local';
      default:
        return network;
    }
  }
}
