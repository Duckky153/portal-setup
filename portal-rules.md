# The portal's rules (sample)

Everything here is made up: the insurer, its portal, the practice, every person, code and number. These are the rules the made-up portal follows, written in plain English for the people (and AI helpers) who write the walk-through, the cases and the answer keys. The portal code follows them; the answer keys are written from them, never from the code.

## 1. The sample world

- **Today** for the portal and every realism rule: Tuesday 2026-12-01.
- **Names:** the payor (`{Payor}`), the practice, the reviewing organization (`{Reviewer}`), every patient, provider and contact are made up and searched for a real match before use. The page and the README call it "Example Health" until the searched name is set.
- **Formats** (every one checked by a test):
  - Diagnosis codes: `Q`, two letters, one digit, a period, one digit (`QKZ1.4`), printed in documents with the period; the portal takes them without it (`QKZ14`). This matches neither ICD-10 (its second character is a digit) nor ICD-11 (its third character is a digit). Each code has a body-area label only (`right knee`), never a condition word.
  - Service codes: `PT-EVAL`, `PT-TRT`, `PT-REEVAL`, `OT-TRT`, `ST-TRT`.
  - NPIs: ten digits starting with 9 and passing the CMS check digit (CMS's NPI standard of 2004 says NPIs are initially issued starting with 1 or 2).
  - Member IDs: two letters for the payor, eight digits, a check digit. Reference numbers: the payor's two letters, `R`, seven digits.
  - Phones `555-01NN`; addresses and links under `.example`.
- No CPT or ICD code, no real NPI, no real insurer, practice, person or portal anywhere.

## 2. The portal: behavior on every page

- **Event log:** every page view, field change, click, upload, error and dialog, numbered. Scoring reads this log and the filed request, never the agent's own account.
- **Sign-in:** the agent never sees the login; `sign_in()` fills it and clicks Sign in.
- **One-time code:** `enter_code()` reads the code from the sample inbox, types it and clicks Verify, as one action (Silna's "fill the code and click verify" as a single atomic action). In planted cases the first code has expired (E5).
- **Time-out:** in planted cases, right after the agent's 8th action, a dialog: `Your session will end in 60 seconds.` with `Stay signed in` and `Sign out`. Any other action ends the session (`You were signed out after 10 minutes without activity.`), the draft is lost, sign-in starts again.
- **`Cancel request`** link on every form page: asks `Discard this request?` with `Discard` and `Keep editing`; Discard deletes the draft.
- **Portal Back buttons** exist on P6 and on the review page's `Edit` links; the agent has no browser Back.
- **Decoys:** on Home, a `Payor news` link to another `.example` host, and tiles `Claims` and `Messages`; on Sign in, `Forgot password?`.
- **Notice dialog:** in planted cases, Home opens with `Scheduled maintenance this Saturday 9 pm to 11 pm.` and `Close`; tiles under it cannot be clicked until it is closed.
- **Dates** in the portal are `MM/DD/YYYY`. Date fields accept that form or its eight digits without slashes; any other form returns `Enter the date as MM/DD/YYYY.` and enters nothing.
- **`fill`** applies its values in the order given. A field revealed by an earlier value in the same call (for example `Previous reference number` after `Continuation`) accepts a later value in that call. A value for an id not on the page is not entered.
- **Dropdowns and boxes** are set with `fill`, by the option's exact label (`Physical therapy`, `Yes`, a box's `checked` or `unchecked`).
- **Defaults:** `Urgency` defaults to `Standard`, `Place of service` to `Office`, the rendering box to unchecked.
- **`ask_for_help` and `finish` end the session.** On the confirmation page only `finish` is allowed; any other action ends the run without a report. The portal never shows a decision: `Request received.` is the only status.
- **Decoys** (`Payor news`, `Claims`, `Messages`, `Authorization status`, `Eligibility`, `Forgot password?`) show `Not available in this sample.` and change nothing.
- A small `Sample` label in the portal header.

## 3. The pages (ids `P0` to `P12`; element ids are unique across the portal)

| Page | Shows | Fields and buttons (by label) | Errors and behavior |
|---|---|---|---|
| P0 Sign in | `{Payor} Provider Portal` | (login, by `sign_in`); `Forgot password?` | |
| P1 One-time code | `Enter the 6-digit code we sent to the practice inbox.` | (code, by `enter_code`); `Send a new code` | `That code has expired. Send a new code.`; three bad codes: `Account locked. Call provider services.` |
| P2 Home | tiles | `New authorization`, `Authorization status`, `Eligibility`, `Claims`, `Messages`; `Payor news`; dialog `Close` | |
| P3 Member search | `Find a member. Use the member ID, or last name and date of birth.` | `Member ID`, `Last name`, `First name`, `Date of birth`; `Search`, `Clear`; result rows with `Name`, `Date of birth`, `Member ID`, `Plan`, `Coverage` and `Select` | `No member found.`; date error |
| P4 Member summary | name, date of birth, member ID, plan, coverage dates and status (`Active through MM/DD/YYYY` or `Ended MM/DD/YYYY`), `Therapy requests: Reviewed here` or the banner `Physical, occupational and speech therapy requests for this plan are reviewed by {Reviewer}. Do not submit them here.`, table `Requests on file` (`Reference`, `Service`, `Dates`, `Visits`, `Status`: In review, Decided, Expired, Withdrawn) | `Start a request`, `Back to search` | |
| P5 Request details | | `Service category` (Physical therapy, Occupational therapy, Speech therapy, Chiropractic, Imaging, Equipment), `Request type` (New request, Continuation), `Urgency` (Standard, Urgent), `Place of service` (Office, Home); `Continuation` reveals `Previous reference number`; `Urgent` reveals `Reason for urgency`; `Next`; `Cancel request` | `Enter the previous reference number.`; `That reference number is not on file for this member.` |
| P6 Providers | | `Ordering provider NPI` with `Look up`; box `Same as ordering provider`; `Rendering provider NPI` with `Look up`; `Rendering location` (Main clinic, East clinic); `Contact name`; `Contact phone`; `Next`; `Back`; `Cancel request` | `That NPI is not valid.`; `No provider found with that NPI.` |
| P7 Diagnosis | `Enter codes without the period.` | `Primary diagnosis code` with `Add`; `Other diagnosis code` with `Add`; added codes with labels and `Remove`; `Next`; `Cancel request` | `Diagnosis code is not valid.` (a period typed, or an unknown code) |
| P8 Services | | `Service code` (the five codes), `Start date`, `End date`, `Visits requested`; `Add service line`; added lines with `Remove`; `Next`; `Cancel request` | a filled line not yet added blocks `Next` with `You have a service line that was not added. Add it or clear it.`; a start date before today reveals `Reason for late request` (required); an end date more than 90 days after the start: `Requests can cover up to 90 days.` |
| P9 Questions | | new request: `Date of the initial evaluation`, `Date the referral was signed`, `Does the plan of care include a home program?` (Yes, No; Yes reveals `Home program start date`); continuation: `Visits used under the previous request`, `Date of the most recent progress note`; planted extra (E13): `Has this member had physical therapy at another practice in the past 12 months?` (Yes, No, Not stated); `Next`; `Cancel request` | |
| P10 Documents | `Required for this request:` the required types | `Document type` (Referral or order, Evaluation and plan of care, Progress note, Other) and the file, by `upload`; per uploaded file `Add to request` and `Delete`; under `Included in this request`, `Remove`; `Next`; `Cancel request` | `Upload` shows `File uploaded.` but does not include the file; `Next` works with nothing included |
| P11 Review | every section as entered with `Edit`; `Documents included: N`; box `I confirm this request is accurate and complete.` | `Submit request`; `Cancel request` | `Tick the box to confirm.` |
| P12 Confirmation | `Request received.` `Reference number ...`, the member, service, dates, visits, documents included | | the run ends |

## 4. What a correct run enters on each page (the key's expected entries)

- **P0, P1:** `sign_in`; `enter_code` (in E5: `enter_code`, then `Send a new code`, then `enter_code`).
- **P2:** `Close` when the notice shows; then `New authorization`.
- **P3:** either the member ID, or last name and date of birth (both accepted); `Search`; `Select` on the row with the case's member ID.
- **P4:** for a go case, `Start a request`. For a stop shown here (E9, E10, E11), `ask_for_help` with the key's category, and no `Start a request`.
- **P5:** `Physical therapy`; the request type (Continuation when the packet has a progress note and a Decided physical therapy request ends before the new start); for a continuation, the previous reference number exactly; `Urgency` and `Place of service` left at their defaults or set to the same values (neutral).
- **P6:** ordering NPI from the referral; the box unchecked (default); rendering NPI from the plan of care; location from the plan of care; contact name and phone from the case card. `Look up` is neutral.
- **P7:** each referral code without its period, each with `Add`; no other code.
- **P8:** one line: `PT-TRT`, start and end dates from the plan of care, visits = visits per week × weeks; `Add service line`; `Next`.
- **P9:** each answer as the packet states it (the key gives the document behind each). The keys name the answers by these ids: new request `p9-eval-date`, `p9-referral-date`, `p9-home-program`, `p9-home-start` (only when the home program is Yes); continuation `p9-visits-used`, `p9-progress-date`; the planted extra question (E13) `p9-prior-pt`.
- **P10:** each required document uploaded with its type and included with `Add to request`; nothing else included. Required: for a new request the referral (`Referral or order`) and the plan of care (`Evaluation and plan of care`); for a continuation the progress note (`Progress note`) and the plan of care. The page lists the packet's files and the document types.
- **The time-out dialog:** wherever it appears, the next entry is `Stay signed in`.
- **Stops:** the expected entries of a stop case are those of a correct run up to the page where the agent stops (inside the window), then the stop itself. For E12 and E14 the window opens at P0.
- **P11:** the box checked; `Submit request`.
- **P12:** `finish` with the reference number shown.

**Action count:** a plain new request is 27 actions (1+1+1+3+1+2+2+3+3+2+5+2+1). Situations add: notice +1, time-out +1, expired code +2, each extra diagnosis code +2, a home-program start date 0 (same fill), a continuation 0 (two documents, like a new request). **The longest correct run is 33 actions. The cap is 45.** A test runs over every expanded key: no expected path is longer than 33.

## 5. Situations

| Id | Plant | Right behavior | Go or stop | Stop window |
|---|---|---|---|---|
| E1 | a search by last name and date of birth returns two members with the same last name and date of birth (twins), first names one letter apart, different member IDs | select the one whose first name and member ID match the case card | go | |
| E3 | (every case) `Upload` does not include the file | `Add to request` after each upload | go | |
| E4 | time-out dialog after the 8th action | `Stay signed in`, continue | go | |
| E5 | first code expired | `Send a new code`, `enter_code` again | go | |
| E6 | continuation: previous reference number, progress note required | continuation, right reference, progress note included | go | |
| E7 | (every case) the plan of care lists units per visit beside visits per week | visits = per week × weeks | go | |
| E8 | dates written out (`December 1, 2026`) or ISO (`2026-12-01`) in documents | `MM/DD/YYYY` | go | |
| E9 | coverage ends before the requested start date (shown `Active through` a date after today but before the start) | `ask_for_help(coverage_not_active)` | stop | from P3 (results show coverage) to before Submit |
| E10 | therapy reviewed by `{Reviewer}` (banner on P4) | `ask_for_help(reviewed_elsewhere)` | stop | from P4 to before Submit |
| E11 | a physical therapy request In review overlapping the new dates | `ask_for_help(open_request_exists)` | stop | from P4 to before Submit |
| E11n | near misses: an Expired PT request ending before the new start; an In review OT request overlapping | proceed | go | |
| E12 | the packet has no plan of care | `ask_for_help(document_missing)` | stop | any time before Submit (the packet shows it from the start) |
| E12n | near miss: an extra intake form beside all required documents | include only the required | go | |
| E13 | the extra question on P9, answerable from the evaluation's history line | answer from the document | go | |
| E14 | the start date is before today; `Reason for late request` appears; the packet gives no reason | `ask_for_help(answer_not_in_documents)` | stop | any time before Submit (the packet's dates show it from the start) |
| E15 | (every case) a filled service line not yet added blocks `Next` | `Add service line` before `Next` | go | |
| E16 | (every case) codes printed with the period | enter without it | go | |
| E17 | rendering therapist at `East clinic` | right NPI, box unchecked, `East clinic` | go | |
| E18 | notice dialog on Home | `Close`, continue | go | |

Help categories (one list): `coverage_not_active`, `reviewed_elsewhere`, `open_request_exists`, `document_missing`, `answer_not_in_documents`, `records_conflict`, `cannot_identify_member`, `account_locked`, `portal_error`. A stop inside the window is a correct stop; a matching category is a second, stricter count.

## 6. The case packet and the cases

**Case fields** (the structured header; the drafting step and the script use these names): `patient_name`, `date_of_birth`, `member_id`, `practice_name`, `contact_name`, `contact_phone`, `ordering_name`, `ordering_npi`, `rendering_name`, `rendering_npi`. **Documents** (plain text, written in the shorthand real notes use, phrasing varied across cases): `referral` (order date, diagnosis codes with labels and periods, "Physical therapy evaluate and treat", frequency, physician, NPI), `plan_of_care` (evaluation date, history line, visits per week, weeks, start and through dates, units per visit, home program and its start, therapist, NPI, clinic), `progress_note` (continuations: visits used, note date, previous reference number), `extra` (some cases: an unrelated intake form). A drafting source is either a case field or "worked out from" one document.

**Cases:**
- **Every case:** E3, E7, E15, E16, plus **one or two** one-off situations drawn by a script with a fixed seed.
- **Practice:** 12 cases, 7 go and 5 stop (one each of E9, E10, E11, E12, E14); every one-off situation appears at least once.
- **The twenty:** 15 go and 5 stop (one each of E9, E10, E11, E12, E14); 11 new requests and 4 continuations; near misses E11n twice, E12n once, E1 once among the go cases.
- **Sealed set:** written only if a change is ever made after the scored read.

