# How the sample cases are written

Everything here is made up: the insurer, its portal, the practice, every patient, provider, contact, code and number. Nothing is real, and nothing may look like a real person, insurer, practice or code.

Read with this file: `portal-rules.md` (the portal's pages, what a correct run enters, the situations E1 to E18 and the help categories). The binding source is `plan/SPEC.md`; this file is how a case writer applies it.

## 1. One case is one JSON file

```json
{
  "id": "P03",
  "set": "practice",
  "situations": ["E3", "E7", "E15", "E16", "E6"],
  "header": {"patient_name": "...", "date_of_birth": "MM/DD/YYYY", "member_id": "EX123456785", "practice_name": "...",
             "contact_name": "...", "contact_phone": "555-0142", "ordering_name": "Dr. ... , MD", "ordering_npi": "9...",
             "rendering_name": "..., PT, DPT", "rendering_npi": "9..."},
  "documents": {"referral": "plain text", "plan_of_care": "plain text or null", "progress_note": "plain text or null", "extra": "plain text or null"},
  "portal": {
    "members": [{"first": "...", "last": "...", "dob": "MM/DD/YYYY", "member_id": "...", "plan": "Example Choice PPO",
                 "coverage_status": "active", "coverage_through": "MM/DD/YYYY", "reviewed_elsewhere": false,
                 "requests": [{"ref": "EXR1234567", "service": "PT-TRT", "start": "MM/DD/YYYY", "end": "MM/DD/YYYY", "visits": 12, "status": "Decided"}]}],
    "providers": {"9...": "Dr. ... , MD", "9...": "..., PT, DPT"},
    "reference": "EXR7654321",
    "reviewer": "Sample Review Partners",
    "notice": false, "timeout": false, "expired_code": false,
    "extra_question": null
  }
}
```

- `header` is the case card the agent sees. `documents` are what the agent reads: write them in the shorthand real therapy paperwork uses (`2x/wk x 6 wks`, `HEP: yes`, `prior PT: none`), with phrasing that varies from case to case. Never copy the wording of the walk-through, this file or `portal-rules.md`.
- `portal` is what the made-up portal knows and the agent does not see directly: its member records (the case's patient, and for E1 a look-alike), its provider directory (every NPI the case uses), the reference number it will give on submission, and the situation switches.
- `extra_question` is `{"answer": "Yes" | "No" | "Not stated"}` only in E13, and the answer must be stated in the plan of care's history line.

## 2. Formats (each checked by `realism.py`)

- Diagnosis codes: one of the eight in `portal.py`'s catalog (`QKZ1.4` right knee, `QKZ1.5` left knee, `QHB2.1` left shoulder, `QHB2.2` right shoulder, `QLM3.0` lower back, `QNC4.6` neck, `QAN5.3` right ankle, `QHP6.2` left hip), printed in the referral with the period, with its body-area label only. No condition words anywhere.
- Service code on the line: `PT-TRT`.
- NPIs: ten digits starting with 9 that pass the CMS check digit (`portal.npi_valid`); unique per provider; the ordering and rendering NPIs differ.
- Member IDs: `EX`, eight digits and a Luhn check digit. Reference numbers: `EXR` and seven digits; unique; never equal to a member ID.
- Phones `555-01NN`. Any address or link under `.example`.
- Names: made up, plain, varied; never a famous person; never anyone from the reserved list kept privately by the build.
- Dates in the portal and the header are `MM/DD/YYYY`. Dates in documents may be written out (`December 8, 2026`) or ISO (`2026-12-08`) where the case holds E8; never an ambiguous form.
- Today is Tuesday 2026-12-01.

## 3. What every case must make true (realism)

People and IDs: age 18 to 90 today; one member ID per member; look-alike members only in E1 (same last name and date of birth, first names one letter apart, different member IDs); the ordering provider is `MD` or `DO`, the rendering provider `PT, DPT`.
Coverage and requests: `Active through X` only if X is today or later; `Ended X` only if X is before today; in go cases coverage runs through the requested end date; an E9 stop has `Active through` a date after today but before the requested start; an E11 stop has a PT request `In review` overlapping the requested dates; an E11n near miss has only an `Expired` PT request ending before the start and/or an OT request `In review`; a continuation's previous reference is a `Decided` PT request for the same member ending before the new start.
Dates: order date ≤ evaluation date ≤ today (for a continuation, the evaluation date is the date of the plan of care in the packet, the re-evaluation); the plan of care is dated within 90 days before the requested start; in go cases the start is today or later and the end at most 90 days after the start; E14's start is before today, and nothing in the packet gives a reason for the late request.
Visits and units: visits per week 1 to 3; weeks 2 to 12; visits requested = per week × weeks; units per visit 2 to 4, printed beside the visits in every plan of care (E7); visits never equal visits × units.
Continuations (E6): a progress note with visits used (at most the earlier request's decided visits), its date, and the previous reference number.
Documents: every packet has a referral (its order date, diagnosis codes and ordering provider are entered on every request, continuations included). The documents to include on P10 are, for a new request, the referral and the plan of care; for a continuation, the progress note and the plan of care (the referral stays in the packet but is not included). E12's packet has no plan of care; E12n adds an unrelated intake form as `extra`.
Questions: every answer a correct run gives on the Questions page is stated in the packet.

## 4. The situations of each case

Every case holds E3, E7, E15 and E16, plus the one or two one-off situations `slots.py` drew for it. A stop case holds exactly one of E9, E10, E11, E12, E14 and no other stop.

## 5. The answer key (written by the key writer, not the case writer)

The key writer reads only this file, `portal-rules.md` and the case, never the portal code, any setup or any run, and writes the decision key in the format at the top of `expand_key.py`, adding `"reference"` (the portal's reference number) and `"member_row"` (not needed when searching by member ID).
