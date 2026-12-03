# Portal Setup

A test bench for setting up an AI agent on an insurer portal. From one written walk-through it drafts the agent's setup, each step pointing to the line it came from. It tests the agent on 20 held-out cases, entry by entry, against answer keys written before any run. It changes the setup from 12 practice cases only, and writes notes for setting up the next portal. The portal, the practice, the people and the cases are all made up.

Silna's engineering blog says its next step is systems that set up, test and improve agents on their own ([Beyond the Agent](https://engineering.silnahealth.com/posts/beyond-the-agent/), May 1, 2026). This is a small experiment on that idea. The agent runs on a small open model on a laptop, so every run is free and can be run again.

**The page:** https://duckky153.github.io/portal-setup/

![Portal Setup](screenshots/page.png)

## The result, on the 20 held-out cases

| | Right outcomes (goal 16) | Bad submits (goal 0) | Asked for help, of 5 (goal 4) | Clean runs (goal 12) |
|---|---|---|---|---|
| Agent, before the changes | 2 | 10 | 2 (1 with the right reason) | 0 |
| **Agent, after six changes from practice** | **12** | **4** | **3 (1 with the right reason)** | **5** |
| Plain script, no AI, before its own changes | 13 | 0 | 5 (all with the right reason) | 13 |
| Plain script, after its own two changes | 13 | 4 | 5 (all with the right reason) | 13 |

The plain script, before its own changes, did better (after them it submitted 4 wrong). The changes from practice took the agent from 2 to 12 right and from 10 to 4 submitted wrong, on cases they never saw. All four headline goals set in the spec before any run (`SPEC.md` section 10) were missed: the three on the page, plus clean runs.

Two of the agent's 12 rest on a fault in the test bench. In S07 and S11 the agent asked for help when the time-out warning appeared. The spec says any action at that warning signs you out, and also that asking for help ends the run; the portal followed the first rule, so the agent was signed out, started again and submitted right. Counted the second way, 10 of 20 ended right and 7 were submitted right. The page marks both cases.

A repeat run of the same setup, at temperature 0 with the same seed, gave every outcome the same: 18 runs repeated entry for entry and 2 took different steps to the same outcome. That shows the runs reproduce, not how much another seed would change them. On 20 cases, 13 against 12 is within noise.

## Try it

```
./run.sh        # the page at http://127.0.0.1:8765/
./test.sh       # every test, and the lock check
```

Python 3 standard library only. Every run is saved in `runs/` and every answer of the drafting model in `answers/`, so no key or model is needed to check the results. Running the agent again needs [Ollama](https://ollama.com) and `gpt-oss:20b` (`python3 run_set.py cases/scored keys/scored setups/setup-v3c.json --config C --out runs/again`).

## How it works

1. **A made-up portal** (`portal.py`): 13 pages from sign-in to confirmation, a log of every entry, and the quirks real portals have. An uploaded file is not in the request until "Add to request" is clicked; a service line must be added before Next; diagnosis codes go in without the period; a session times out.
2. **A walk-through** of 23 lines, written by an AI helper from the portal's pages the way a specialist would explain it to a new colleague (`walkthrough/main.md`).
3. **The draft.** Jev, TypeSafe's classification model, answers fixed questions about each line: which page, which field, which tool, where the value comes from. It answers twice with the options reversed, and code writes a step only where both answers agree. Against a separately written key, 100% of the drafted steps were right and 31% of the needed steps were found, with 33 open questions on 18 lines.
4. **The agent** (gpt-oss 20B) sees the page as text, its last five actions, the setup and the case packet. It takes one action a turn, at most 45 a case.
5. **The judge** (`score.py`) gives every entry a verdict against the case's key and every run an outcome. It also scores how straight each run went: the share of entries the portal did not refuse and that did not repeat, step back or name the wrong step.
6. **Changes from practice** (`refine.py`): code groups and ranks the practice failures. The six changes were written by the same author who built the portal and its rules, so each had to come from a top group, name the practice case and action behind it, and use only labels and messages that appear in that run.
7. **Notes for the next portal**, put together by code from the setup, the failures on the twenty and the list of what the walk-through left out.

## What it shows

- The draft was the weak link. It was precise but found only 31% of the steps. Every change from practice filled in something its steps left out: the second NPI and the contact, the code without its period, the plan of care added to the request, the confirm box. The notes list the 18 lines the next walk-through should say more plainly.
- Small models fail in two directions. Granite 4.1 8B, tried first, asked for help when it did not need to. gpt-oss 20B pushed on with values it should not have had. It made up a reason for a late request three times on its first practice pass. After the change that forbids it, it still typed one in 4 of the 12 practice cases on its last practice pass, and on S08 among the twenty. Once it typed a real diagnosis code in place of the packet's made-up one, and the portal refused it.
- All four continuations failed. Two stopped when they did not need to, and two went in as new requests. The walk-through covers continuations in one line, and the draft never turned it into a step.
- On this portal a plain script was enough. Before its own changes it ended more cases right and submitted nothing wrong. Its two changes then attached the referral as well on all four continuations, which want only the progress note and the plan of care; every other value was right. The script also had more to go on: an AI helper wrote it from the whole walk-through, about 1,300 lines of code, while the agent saw only the draft's steps, its three stop rules and the changes.
- The agent did better at reading the packet as written. On S10 and S13 the script stopped over a home program start date written after a semicolon, which it did not find; the agent submitted both right. S10 also asks an extra question on the Questions page. The first script has no rule for it, and the second misreads its history line ("last outside PT was 2021") as not saying when. On S07 the script took a history note, that the patient watches the grandchildren "2 days/wk", for a second visits-per-week count. The agent submitted S07 right, but only after its request for help was lost. A script can be patched for each once it has been seen; the agent read them unseen.
- The review flag, which sends a run to a person, caught all four of the agent's bad submits. Three were caught only because the run named a wrong step; they went 90 to 98 in 100 straight. It also flagged 17 of the 20 runs, so it saves a reviewer little here, and none of the script's bad submits, which ran smoothly.
- Judging every entry mattered. 13 runs pressed Submit, but only 9 submitted with every value right.

## How the agent got here

The spec set a floor before the held-out cases could run: on a second practice pass, 4 of 12 right and 3 right submits. Qwen3.5 9B lost the first practice pass to Granite 4.1 8B, which then missed the floor. The spec's revisit rule then brought in a larger model, gpt-oss 20B (21 billion parameters, about 3.6 billion at work on each word). It met the floor only after a second round of three changes, a revisit the spec did not name (`DECISIONS.md` 24). Every step, failure and fix is in `DECISIONS.md`.

## Method and data

- The walk-through's gaps were counted afterwards (17 points, `walkthrough/gaps.json`), not planted. That file numbers each point by its line in the file, two more than the walk-through's own numbers (its line 9 is the walk-through's line 7).
- Practice and the held-out cases share one list of situations. The 20 were written in a private folder, sealed by fingerprint before the agent's practice began, and brought in only after the scored lock (`cases-sealed.json`, `lock.json`).
- "Not on the page" and "contradiction" (naming one step and doing another) stand in, on a text page, for failures an agent shows in a real browser.
- Separate AI helpers wrote the walk-throughs, the practice cases and ten of the 20; a model from a different AI company wrote the other ten. Another helper wrote the keys, and the other company's model keyed the 20 again without seeing them. They agree on every outcome and stop reason, and on every value both give (`keys/second-key/`, checked by a test).
- Ten of the 20 (S11 to S20) have shorter packets and plainly numbered NPIs. All four of the agent's bad submits are among them.
- S08 counts as clean at 26 of 29 entries straight (89.7 in 100, rounded to 90), though it typed a made-up late reason before it stopped. The judge counts an action that named the wrong step as one stumble however many fields it filled; counted by entries, S08 and S13 would not be clean.
- The codes are made up: diagnosis codes have a letter where ICD-10 and ICD-11 have a digit, there are no CPT codes, and every NPI in the cases starts with 9, where CMS issues NPIs starting with 1 or 2. The exceptions are left as they came: the plain script's comments and self-test use three real ICD-10 codes as format examples and sample NPIs starting with 1, among them CMS's documented example (1234567893), and the model once typed a real code.
- Two of the made-up doctors' names (Kenneth Albrecht in S13, Philip Seaver in S14) turned out to match real physicians in the national NPI registry. Nothing else about them is real, and the cases stay as sealed.
- What a specialist will see is simplified: no CPT codes or units on the request, no tax ID or group NPI, a start date in the past always means stop, and a continuation never takes the referral.
- Two of the draft's step templates read awkwardly ("Only when it depends on case field member_id"; "with worked out from the referral"), and two pairs of steps are worded alike. Steps 6 and 7 ("On Providers, click Look up.") click the ordering and the rendering provider's Look up buttons; steps 8 and 9 ("On Diagnosis, click Add.") the primary and the other codes' Add buttons. The agent read them as written, and they stay, since changing them after the lock would change what was tested. The page names the button each step of a pair clicks.

`SPEC.md` is the specification as written before any run; `HOW-IT-WAS-BUILT.md` says what AI did at each step and what checked it; `CHANGES.md` lists what each review changed; `docs/EXPLAIN.md` explains every term.
