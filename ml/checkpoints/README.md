# ml/checkpoints: mirror of the VM's ~/AASTHA/checkpoints (synced by ml/scripts/sync_from_vm.sh; gitignored)

| Folder | What | Result file |
|---|---|---|
| hw_cls_dhp_full/hw_cls_dhp_convnext_tiny.pt | ConvNeXt-tiny medicine-name classifier, 78 brands (seed 0) | ml/results/handwriting/hw_cls_dhp_full/ |
| hw_trocr_small_full/trocr_rxhand/ | TrOCR-small fine-tuned on RxHandBD (best val CER) | ml/results/handwriting/hw_trocr_small_full/ |
| ner_banglabert_full/ner_banglabert/ | BanglaBERT NER PER/ORG/LOC (best val micro-F1) | ml/results/ner/ner_banglabert_full/ |
| matcher_v1/ | XGBoost case-link matcher training artifacts | ml/results/vm/results/matcher_v1/ |
| hf/ | public base weights relayed from Hugging Face (trocr-base/small-handwritten, banglabert) | — |
| tessdata_best/ | Tesseract ben/eng/osd language data (from VM tools/) | — |
| *_probe/ | probe-run outputs (small) | — |

Serving copies (what the API loads) are staged into ml/models/ by ml/scripts/stage_models.py.
