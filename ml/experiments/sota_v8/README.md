# Handwritten medicine names, paper version 8

Two public datasets: RxHandBD (4,463 training and 1,115 test images, open vocabulary) and DHP-BD (3,120 / 780 / 780 images,
78 names).

## Rules
- Everything is chosen on training data: five contiguous blocks of the training images for RxHandBD, the official validation
  part for DHP-BD. Copies of test and validation images leave the training data (`duplicates.py`, `copies.py`).
- The trainers print no accuracy for test images. The combination and its weights are frozen with file checksums
  (`fuse.py freeze`) before the test images are read, and the test is scored once.
- DHP-BD has exactly ten test images per name. This fact is not used.

## Files
| File | Purpose |
|---|---|
| `common.py`, `gpu_data.py` | data, splits, word lists, synthetic words, image changes on the GPU |
| `train_cls.py`, `train_trocr.py`, `train_vlm.py` | classifiers, TrOCR, vision-language models with LoRA |
| `fuse.py`, `test_fuse.py` | combination of the readers (`select`, `freeze`, `read`, `score`) and its test |
| `jobs.json`, `run.py`, `push.sh`, `status.sh`, `watch_done.sh` | Kaggle runs |
| `env.sh`, `queue.sh`, `watch.sh` | runs on the H200 server |

Results: `ml/results/sota_v8/` (H200) and `ml/results/kaggle/hw8-*`. In the logs, a kernel that is "COMPLETE" can still
contain failed jobs: look for `FAILED`. `hw8-r1b-q35` is such a case (memory full while reading); `hw8-r3-q35` repeats it.

## Choice for DHP-BD (written on 26 December 2026, 19:15 UTC, before any test image was scored)
On the 780 validation images all sensible combinations reach 99.1% to 99.4% (one or two images apart). The combination is
therefore fixed by a simple rule, not by the best value: the two larger TrOCR readers and the two best types of classifier trained with
synthetic words, `cnxv2B-syn` and `cnxS-syn`, three seeds each for the classifiers, weights from `fuse.py freeze`.

## Choice for RxHandBD (written on 26 December 2026, 20:32 UTC, before any test image was scored)
Over the five blocks of training images: `trocrL` 73.7%, `trocrB` 72.6%, `q3vl4b` 71.3%, all three with equal weights 75.3%. Fitted
weights (75.3%) and a bonus for listed words (75.3%) add nothing, so the combination uses equal weights and gives listed words no bonus (the lists only supply candidate spellings). Twice as many
synthetic words gave no clear gain (`trocrL-syn2` against `trocrL` on two blocks: 61.9% and 61.5%) and are not used.
Two more models were still training at this time (`pocrvl`, `q35-4b`). Each is added only if it raises the five-block result of the
combination with equal weights by at least one standard error (0.65 points). Final models: two seeds each, averaged.

**Outcome for `pocrvl` (26 December 2026, 21:10 UTC): left out because of a technical fault.** In the beam search of this model the
picture has no effect: it writes the same few words for every image (0.1% to 4.7% exact on RxHandBD). The scores for given
candidates do depend on the picture (97.7% and 98.2% on the DHP-BD validation images when choosing among the 78 names). The
free readings are therefore invalid and say nothing about the quality of PaddleOCR-VL. They must not be reported as its result.
The fifth block failed as well, and the trained adapters were not stored. The run was not repeated.

**`q35-4b`, note of 27 December 2026, 02:35 UTC.** The fifth block is finished (81.3% exact; `trocrL` 82.6%, `q3vl4b` 78.1% on the
same images), the other four are running. Because of the long queue its final training was started before the decision. The rule
above still decides whether it is used.

**Outcome for `q35-4b` (27 December 2026, 08:40 UTC, before any test image of RxHandBD was scored): not used.** All five blocks are finished
(72.55% alone). With it the combination reaches 75.73% (3,380 of 4,463), without it 75.33% (3,362): a gain of 0.40 points, below the 0.65 points the
rule asks for. The combination for RxHandBD is therefore `trocrL`, `trocrB` and `q3vl4b` with equal weights and no bonus for listed words. The final
runs of `q35-4b` (`hw8-f-q35`) are not used, and their readings are not scored.

## Analysis of the test (fixed on 27 December 2026, before any test image was read)
`final_stats.py` computes every number of the paper from the frozen readings: main results, planned comparisons, new and known words, error
rate, cut-offs. SHA-256 when it was fixed: `2caf0284899f45c7afb500dd5a4e2417d18079b7e383af0eec539032fcfd4f1d` (`fuse.py`: `7dc2beba3b51e64700bba63645208711d96ec3974ec7488d51a1e33dda6c0258`).
No image of one dataset has a copy among the test images of the other one, and RxHandBD has no copies of test images at all (`duplicates.json`).

**Failed final run (27 December 2026, 03:15 UTC, before any test image was scored).** `cnxv2B-syn` with seed 2 never started to learn:
its training loss stayed at 4.36, which is guessing among 78 names (ln 78 = 4.357); the other five classifiers ended between 1.03 and 1.13.
Rule: a final run whose training loss at the end is above 2 counts as failed and is replaced by the next seed. Seeds 3 and 4 are
trained together; seed 4 is used only if seed 3 fails as well. The decision uses the training loss, not the test labels.

**Second comparison on DHP-BD (fixed on 27 December 2026, 05:53 UTC, before any test image was read).** A public repository reports
99.16% on a cleaned test set of 714 images. `clean_subset.py` scores our frozen readings on the same images with the same corrected labels
(SHA-256 `760b1a1d839488bf7df15b7470b761215f8902714f65fa083f9ba283939cf6ff`; list of corrections
`label_fixes_shams.csv`: `aebf6f68481fbacbaecc808b98733db21b79f831cadfe7f041c1b0b4a9565fe3`). This is a secondary result; the main
result is the one on all 780 published test images.

**Replacement (27 December 2026, 06:11 UTC, before any test image was scored).** `cnxv2B-syn` with seed 3 learned normally (training loss 1.04) and
is used with seeds 0 and 1. Seed 4 learned as well (1.05) and is not used, as the rule says.

**Order of the final test (27 December 2026, 06:11 UTC, before any test image was scored).** The two datasets are frozen and scored separately,
each once. DHP-BD comes first: its combination was fixed on 26 December and does not depend on `q35-4b`. RxHandBD follows when the rule for
`q35-4b` has been applied. The result for DHP-BD changes nothing in the choice for RxHandBD.

## Result for DHP-BD (scored once, 27 December 2026, 06:12 UTC)
765 of 780 published test images are right: **98.1%** (95% interval 97.1 to 99.0). TrOCR-large alone: also 765. The combination therefore gains nothing
over its best model. On the cleaned test set of the public repository (714 images): 710 right, 99.4% (the repository reports 708, 99.2%).
Ten of the 15 errors are images whose label that repository had corrected before; the combination reads the corrected name in all ten.

Check made after the test (`near_copies.py`): the highest correlation with a training image is 0.89. In the quarter of test images that are least like any
training image 189 of 195 are right, in the most similar quarter 191 of 195. The name of the most similar training image is right for 36.7%.

## Result for RxHandBD (scored once, 27 December 2026, 08:42 UTC)
704 of 1,115 published test images are right: **63.1%** (95% interval 60.4 to 66.0). The three readers alone: `trocrL` 689 (61.8%), `trocrB` 674
(60.4%), `q3vl4b` 662 (59.4%). Planned comparisons: +1.3 points over `trocrL` (22 images repaired, 7 damaged, Holm-corrected p = 0.008) and +3.3
points over the correction rule of version 7 of the paper (59.8%; 74 repaired, 37 damaged, p = 0.001). Words that occur in the training labels:
511 of 684 (74.7%); other words: 193 of 431 (44.8%). Character error rate 20.0%.

The cut-offs do not transfer. The cut-off with 90% right readings on the training images accepts 31.3% of the test images, and 82.8% of these are
right; the one for 95% accepts 24.6%, and 83.9% are right.

Not everything here is untouched: the test images of RxHandBD were also scored in earlier versions of the paper (53.6% and 59.8%), with other models.
The models, weights and rules of this experiment were chosen without them.

## Comparisons added after both tests (27 December 2026)
They choose nothing and change nothing in the models.
- `other_results.py`: our frozen readings on the same images as two other projects. With the labels of MediLens (11 of the 780 DHP-BD test labels changed;
  it reports 98.1% and 98.3%): 776 right, 99.5%. Against Gemini 3.5 Flash-Lite (readings published by rxsafe) on the 128 of its 600 RxHandBD words that are
  test images: 69.5% against 53.1% (28 repaired, 7 damaged, p = 0.0005).
- `medialt_check.py`: the public model of MediAlt reads 81.7% of the published test images and 81.5% of 1,115 random training images. It learned from both
  parts, so its reported 78% is not a result on the published test part.
- All values of others and where they come from: `research/papers/main_paper/PUBLISHED_RESULTS_2026-12-27.md`.
