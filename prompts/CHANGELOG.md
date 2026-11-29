# Changes to the drafting questions

Every change made on the practice walk-through, with what the practice read showed. The main walk-through is read once, after the questions are frozen.

## d-q1 (as first written), practice read, 2026-11-25

19 lines, 70 requests (both reads), $0.0038. Against the practice setup key: precision 84, recall 36, 39 open questions (17 "value source unclear", 14 "element unclear", 5 "names something not on the page list"). Two causes in the raw reads: the source question asked where a value comes from "going only by the line", and Jev was never shown the case's fields, so it answered "the line does not say" even for "find the patient by member ID"; and a line that acts on two pages (sign in, then enter the code) could only pick one page.

## d-q2, for the second practice read

- The source question now shows Jev the case fields with plain descriptions (`case_fields`) and asks which one holds the value.
- The single page pick is replaced by a yes-or-no question per page, so a line can act on more than one page.
- Bars unchanged.

## d-q2, practice read, 2026-11-25 (frozen)

136 requests in all so far, $0.009 for both practice reads. Against the practice setup key, scored with a key gap counting as a right question when the draft asks one (the scorer was corrected the same day to say so): precision 89, recall 65, 16 of the key's 17 gaps asked as open questions, 34 open questions in all. The answers that stayed between the bars were mostly lines that really are ambiguous ("use Edit to fix anything", "keep the dates to 90 days"), so the bars stay at 0.80 and 0.20. **d-q2 is frozen here; the main walk-through is read once with it.**
