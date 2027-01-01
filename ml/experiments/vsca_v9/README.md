# Vocabulary-shift-corrected acceptance (VSCA), paper version 9

Written on 30 December 2026, before any reading of an RxHandBD test image was used by this method.

## The problem
Version 8 set a cut-off on training images at which 90% of the accepted words are right. On the test words it gives 82.8%. On the five training
blocks the same thing happens: 97% right on easy blocks, 69% on the hardest. The readers are right for 91% of the words that occur in their
training labels and for 39% of the others, and the share of new words runs from 12% to 58% over the blocks.

## The method (`vsca.py`)
1. A logistic model gives the probability that a reading is right (evidence of the readers, split into known and new spellings).
2. EM (Saerens et al., 2002) estimates the share of new words in the unlabeled batch. The class "the true word is new" is hidden: it is never observed in a batch.
3. The cut-off is set on calibration words that are weighted to this share. The *safe* form adds the largest underestimate seen between the calibration blocks.

Assumption: the evidence for known words, and that for new words, look alike in every batch; only the mix changes.

## Known before this plan (exploration on training blocks only)
- A prior from words that recur in the batch (`explore.py`) raised exact matches only from 75.3% to 75.7% and was dropped.
- Many confident "errors" are faults or conventions of the labels (`errors.py`): `carbimazofe` for carbimazole, `tab` for tablet. Therefore labels with
  equal dosage forms (`canon`) are the main measure of acceptance, exact labels the second one. This measure was introduced after looking at training blocks.
- The accuracy of the readers on the test words (63.1%), the result of the old cut-off (accepts 31.3%, 82.8% right) and the share of new test words (38.7%) are
  known from version 8. The method does not use them.

## Plan for the test (1,115 published test images as one batch, scored once)
- Main rule: `VSCA, safe`, three readers of version 8, target 90%, labels with equal dosage forms.
- H1: at least 88% of the accepted words are right, and the 95% interval (bootstrap over words) does not lie below 90%.
- H2: `VSCA, safe` is closer to the target than the readers' confidence and than the same score without correction.
- H3: `VSCA, safe` accepts more words than the cautious rule `score, worst block`.
- Success: H1 and H2. Partial: H2 only. Failure: neither. All rules, both targets, both kinds of labels and the single readers are reported whatever comes out.

## Plan for the use of the graphics processor
A. *New readers.* TrOCR-base is trained again on the five block splits with a new seed (5). VSCA is repeated with these readings; nothing in it is changed.
B. *Learning from accepted words.* The reader of a block is trained for three more epochs (learning rate 1e-5) in three arms: `ctl` only the old training images,
   `vsc` with the words of the unlabeled block that `VSCA` accepts at 90%, `raw` with those that the uncorrected score accepts. The accepted reading is the label;
   accepted images count twice. The true labels of the block are not used.
   Decision: `vsc` is used if it beats `ctl` on the 4,463 words by at least 0.65 points (one standard error, as in version 8) and the exact McNemar test gives p < 0.05.
   Only then is the final reader (`trocrB_full`) adapted to the test images and scored, once. If not, the result on the blocks is reported and the test images are not read again.
   The outcome of the acceptance test above does not change this rule.

## Result of the test (scored once, 30 December 2026, 16:51 UTC)
Partial success: H1 failed, H2 and H3 hold. `VSCA, safe` accepts 543 of 1,115 words (48.7%), 85.6% of them right (95% interval 82.7 to 88.6). Confidence of
the readers: 34.4% accepted, 81.5% right. Uncorrected score: 71.1%, 79.4%. Worst block: 42.9%, 86.8%. Known words are harder in the test images (76.3% right,
94.2% on the training images), which the rule cannot see. Checksums of everything above this heading: `frozen_sha256.txt` (README as it was then).

## Changes after the test
They touch no rule: `describe.py`, `figure.py` and `gpu_eval.py` were added (`gpu_eval.py` before any GPU run had a result); `queue.sh` tries a job up to six times;
DHP-BD is read from the original Kaggle archive (800 files compared with the workspace copy, identical); transformers 5.20.2 as in version 8, torch 2.16.

## Result on the blocks (1 January 2027, `gpu_eval.py`, 4,463 words, exact labels)
Right: reader before 3,250; `ctl` 3,278; `vsc` 3,341; `raw` 3,376. `vsc` against `ctl`: +1.41 points, 120 repaired, 57 damaged, p = 2.5e-6, so the decision rule is met.
`raw` against `ctl`: +2.20 points, p = 7e-12. `vsc` against `raw`: -0.78 points, p = 0.008: **the uncorrected score is the better source of training words.**
The final run still uses `vsc`, because the rule named it beforehand. `raw` is not tried on the test images.

## Plan for the final reader (written on 1 January 2027, before the run)
- `trocrB_full` (seed 0) is trained for three more epochs with the settings of the blocks (`job_final.txt`). Extra labels: the 603 test words that `VSCA` accepted at 90%
  on 30 December (`final_pseudo.py`; the same form of the rule as on the blocks, not the safe one). The labels of the test images are not used.
- Scored once with `final_score.py`. Main measure: exact labels, three views, against `trocrB_full` seed 0 before the adaptation. It helps if the gain is at least
  0.65 points and the exact McNemar test gives p < 0.05. Known and new words, accepted and other words, and equal dosage forms are reported whatever comes out.
- Limits: there is no `ctl` run on the test images, so the effect of three more epochs is only known from the blocks (+0.63 points). The reader learns from the images
  it is scored on, without their labels (transductive), and has to be compared as such.

## Result of the final reader (scored once, 1 January 2027, 18:04 UTC)
683 of 1,115 test words right instead of 675 (+0.72 points, 24 repaired, 16 damaged, p = 0.27). **The gain on the blocks is not confirmed on the test images**; the large
reader is not changed. Known words 502 (before 496), new words 181 (179). Checksums of everything above the heading "Result of the final reader": `frozen_final_sha256.txt`
(README as it was then). The test images must not be scored again.

## Notes on this public copy
- `AASTHA_DIR` in `jobs.txt`, `job_final.txt` and the result files stands for the folder of the project on the server. `frozen_gpu_sha256.txt` and
  `frozen_final_sha256.txt` were made before this replacement, so these two job files no longer have the listed checksums; the same holds for this README.
- Readings of single images and model weights are not in the repository (size). `train_adapt.py` makes them again; it needs the public datasets RxHandBD and DHP-BD.
