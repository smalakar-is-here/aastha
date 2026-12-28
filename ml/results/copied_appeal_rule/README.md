# The rule "same words, another payment number" (signal COPIED_APPEAL)

**Choice of the rule** (`dev_text_rule.py`, 6,000 new development campaigns, seeds 31001 to 31006, 3,538 of them honest):

| Same text means | Honest campaigns matched | Faulty copies matched, of 346 |
|---|---|---|
| identical words | 42, all the same patient again | 179 |
| 97% similar | 67, 8 of them unrelated | 207 |
| 92% similar | 1,212, most of them unrelated | 257 |

Identical words was chosen. Numbers and punctuation do not count.

**Effect** (`test_blocks.py`, the 10 test blocks of paper version 8, through the service, run once after the choice; `test_blocks.json`):
the scores do not change (66.8% found at 5% false alarms). 271 faulty and 62 honest repeated campaigns get the signal. One of the 10,000 campaigns,
an honest repeated one, moves from `low_concern` to `review_required`. The models already reported the others.

These generated appeals always name an illness. The rule matters where none can be read: `test_a_copied_appeal_always_goes_to_a_person`.

## Version 0.5.0

The rules became stricter: 97% the same words for appeals of 80 letters or more, the same words for another patient when a payment number is missing,
and a campaign whose documents tell nothing. On 6,000 new development campaigns (`dev_rules_050.py`, seeds 32001 to 32006) 11 honest strangers of 3,541 honest
campaigns were taken for a copy, and 207 real copies were found.

On the 10 test blocks (`test_blocks_050.py`, `test_blocks_050.json`, run once): scores unchanged; 14 honest and 5 faulty campaigns move from
`low_concern` to `review_required`. 227 of 4,069 faulty campaigns (5.6%) stay `low_concern`. All generated campaigns have documents and payment numbers, so the
rules for missing ones are only covered by tests with single examples.
