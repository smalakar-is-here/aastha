# Pair matcher: XGBoost vs hand rules (same test pairs)

Train {'campaigns': 3000, 'pairs': 566315, 'avg_candidates': 186.8} · Test {'campaigns': 1000, 'pairs': 65044, 'avg_candidates': 63.0}

**Macro F1 over link relations:** matcher 0.965 vs rules 0.916
**Macro F1 over fraud relations:** matcher 0.953 vs rules 0.888

| relation | n | matcher P / R / F1 | rules P / R / F1 |
|---|---|---|---|
| none | 64759 | 1.000 / 1.000 / 1.000 | 1.000 / 0.999 / 0.999 |
| same_case_consistent | 63 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| document_reuse | 85 | 0.859 / 1.000 / 0.924 | 0.857 / 0.988 / 0.918 |
| payment_shared | 71 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| payment_redirect | 66 | 0.880 / 1.000 / 0.936 | 0.595 / 1.000 / 0.746 |
| similar_text | 0 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 |

Feature importance (gain): doc_reused 4041.38, same_payment 1657.74, a_has_docs 1280.78, min_doc_hamming 875.48, name_sim 341.57, text_sim 258.01, same_hospital 245.7, name_vs_other_docs 116.41
