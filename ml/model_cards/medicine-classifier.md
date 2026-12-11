# Model card: handwritten medicine-name classifier (`convnext-medcls-v1`)

## What it does
It takes a crop of one handwritten medicine name from a prescription and returns the top-k names out of 78 brands, each with its generic name and a probability. It runs in `document_ai/handwriting.py`, through `POST /v1/documents/handwriting` with mode `medicine`, `word` or `page`. In page mode, only names with probability ≥ 0.80 are reported.

## Model
- Architecture: torchvision ConvNeXt-tiny, pretrained on ImageNet-1k (`IMAGENET1K_V1`), with a new 78-way head.
- Input: grayscale, letterboxed to 224×224 on white, copied to 3 channels, ImageNet normalisation.
- Weights: `ml/models/hw_medicine_cls/model.pt`. Class list, generic-name map and metrics are in `meta.json`.

## Training data
- **Doctor's Handwritten Prescription BD** (Kaggle mirror `mamun1113/doctors-handwritten-prescription-bd-dataset` of the Mendeley set): 4,680 word images, 78 classes, real handwriting from Bangladeshi prescriptions.
- Split: train 3,120 / val 780 / test 780.
- Check the dataset licence on the source page before any redistribution.

## Training setup
- AdamW, lr 3e-4, weight decay 0.05, OneCycle schedule, 30 epochs, label smoothing 0.1.
- Augmentation: small RandomAffine (±6°, 6% shift, 0.9–1.1 scale, shear 8).
- 3 seeds. Best epoch picked on validation top-1. Runtime 49 min for all seeds on the shared H200 slice.
- Code: `ml/experiments/kaggle/hw-cls-dhp/run.py`.

## Results (test set, 780 images)
| | top-1 | top-5 | macro-F1 |
|---|---|---|---|
| seed 0 | 0.918 | 0.964 | 0.915 |
| seed 1 | 0.927 | 0.968 | 0.925 |
| seed 2 | 0.929 | 0.967 | 0.928 |
| **mean ± sd** | **0.925 ± 0.005** | ≈0.966 | ≈0.923 |
| EasyOCR + lexicon baseline | 0.542 | | |

- **Leakage check:** 22 test images are byte-identical to training images. Without them (n = 758), top-1 is still 0.925 ± 0.005.
- Sources: `ml/results/handwriting/hw_cls_dhp_full/hw_cls_dhp.json`. The baseline is in `ml/results/vm/results/handwriting_easyocr/`.

## Limits
- **Closed vocabulary.** It only knows these 78 medicines. Any other medicine still gets one of the 78 names, often with high confidence. Treat the output as "looks like X", never as proof.
- Trained on single cropped words. On full pages, word boxes come from EasyOCR's text detector, and bad crops lower accuracy.
- The source dataset has few writers, so new handwriting styles may score lower than the test number.
- Use: a hint for verifiers comparing a prescription with the appeal's stated illness. Never a medical judgement.
