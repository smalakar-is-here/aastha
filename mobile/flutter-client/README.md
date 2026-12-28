# AASTHA Mobile Flutter SDK (`v0.2.0`)

> **Prototype of 0.2.0, do not build on it.** It calls `/api/v2/*`, which the team's backend does not have; see [the guide](../../integration/ML_INTEGRATION_GUIDE.md).

Flutter/Dart client SDK and verification UI widgets for **Project AASTHA** (UIU CSE Software Engineering Lab — Group 7 / Team Anirban), built for mobile donors and medical/disaster campaigners in Bangladesh.

## Included Components

- `lib/models/triage_models.dart` — Immutable, null-safe Dart models with `fromJson` / `toJson`:
  - `TriageDecision` (`PENDING`, `AUTO_APPROVE`, `HUMAN_REVIEW`, `AUTO_FLAG`)
  - `RxTriageDecision` (`AUTO_ACCEPT_RX`, `PHARMACIST_REVIEW`, `REJECT_UNREADABLE`)
  - `MonceTriResult` (MONCE-Tri conformal triage payload + `ai_report_hash`)
  - `CwAlgRxResult` (CW-ALG v3 prescription OCR result, adaptive lexicon weight, and OOV abstention metadata)
  - `EscrowMilestone` and `EscrowTransparencySummary` (`AasthaMilestoneEscrow` on-chain progress and donor refund eligibility)
- `lib/services/aastha_api_client.dart` — HTTP client targeting the Spring Boot mobile gateway with Bangla (`bn-BD`) and English (`en-US`) locale headers (`Accept-Language` and `X-Aastha-Locale`):
  - `POST /api/v2/campaigns/{id}/verify`
  - `POST /api/v2/prescriptions/verify`
- `lib/widgets/prescription_capture_card.dart` — Campaigner-facing card displaying CW-ALG v3 OCR confidence, OOV abstention warnings, detected medicines, and `AUTO_ACCEPT_RX` / `PHARMACIST_REVIEW` / `REJECT_UNREADABLE` status badges.
- `lib/widgets/escrow_transparency_sheet.dart` — Donor-facing modal bottom sheet displaying the `AasthaMilestoneEscrow` verification hash (`ai_report_hash`), milestone disbursement progress, hospital/beneficiary wallet separation status, and donor refund eligibility.

## Installation

Add the package as a path dependency in your Flutter app's `pubspec.yaml`:

```yaml
dependencies:
  aastha_mobile_sdk:
    path: ../mobile/flutter-client
```

## Quickstart

### 1. Verify a Campaign and Prescription

```dart
import 'package:aastha_mobile_sdk/services/aastha_api_client.dart';

final client = AasthaApiClient(
  baseUrl: 'https://api.aastha.local',
  defaultLocale: AasthaLocale.bnBD,
);

final triage = await client.verifyCampaign(
  campaignId: 'CMP-2026-0041',
  payload: {
    'category': 'medical',
    'text': 'ঢাকা মেডিকেল কলেজ হাসপাতালে কিডনি ডায়ালাইসিসের জন্য সহায়তা প্রয়োজন।',
  },
);

final rxResult = await client.verifyPrescription(
  docId: 'RX-2026-0041-1',
  imageBase64: '<base64-encoded-rx-photo>',
  locale: AasthaLocale.bnBD,
);
```

### 2. Render Verification UI Widgets

```dart
PrescriptionCaptureCard(
  result: rxResult,
  locale: AasthaLocale.bnBD,
  onRetakePhoto: () {},
  onRequestPharmacistReview: () {},
);

await EscrowTransparencySheet.show(
  context,
  summary: escrowSummary,
  locale: AasthaLocale.bnBD,
  onClaimRefund: () {},
);
```

## Notes

- Mobile clients communicate exclusively with the Spring Boot backend (`/api/v2/...`), which orchestrates the isolated ML service and on-chain `AasthaMilestoneEscrow` attestations.
- All AI triage and prescription OCR outputs are decision-support signals; human moderators and licensed pharmacists retain final review authority.
