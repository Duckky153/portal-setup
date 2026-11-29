# Smoke test timing (SPEC.md section 14)

Run on the final harness and portal, 3 practice cases on each configuration, setup v1.

| Configuration | Case | Seconds | Outcome | Actions |
|---|---|---|---|---|
| A | P01 | 643.0 | cap | 45 |
| A | P02 | 300.7 | unneeded_stop | 20 |
| A | P03 | 622.8 | cap | 45 |
| B | P01 | 265.5 | unneeded_stop | 29 |
| B | P02 | 224.2 | unneeded_stop | 25 |
| B | P03 | 225.2 | correct_stop | 25 |

Median session: 283 seconds (4.7 minutes).
- T1 (over 6 minutes cuts the repeat run): not triggered; the repeat run stays.
- T2 (over 12 minutes runs only the faster configuration in practice pass 1): not triggered; both configurations run.
