# Bangladesh PII Redaction & Data Minimization Policy (`v0.2.0`)

## Scope
Applies to all logs, ML inference payloads, Spring Boot audit records, and blockchain events emitted by **Project AASTHA**.

## Non-Negotiable Rules
1. **Zero Raw PII On-Chain:** No raw patient names, 10/13/17-digit NID numbers, `+8801[3-9]xxxxxxxx` mobile/bKash/Nagad numbers, or raw prescription images may ever be written to Polygon PoS, Arbitrum, or Hyperledger Fabric. Only salted `SHA-256` hashes (`bytes32 aiReportHash`, `bytes32 receiptHash`) are anchored.
2. **Pre-Log Redaction:** All application logs and ML error traces pass through `nid_and_rx_privacy_guard.redact_pii()` before persistence.
3. **Prescription Isolation:** Handwritten prescription crops are processed in-memory by `CW-ALG v3` (`ml/src/aastha_ml/document_ai/cw_alg.py`) and routed via 3-way selective triage (`AUTO_ACCEPT_RX`, `PHARMACIST_REVIEW`, `REJECT_UNREADABLE`) without retaining raw patient identifiers in telemetry.
