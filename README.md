# Portal Setup

A test bench for setting up an AI agent on an insurer portal. From one written walk-through it drafts the agent's setup, every step pointing to the line it came from; it tests the agent on 20 held-out cases, entry by entry, against answer keys written before any run; it changes the setup from 12 practice cases only; and it writes notes for setting up the next portal. The portal, the practice, the people and the cases are all made up.

Silna's AI Operations team names this as its next phase: "shifting from humans configuring each agent to systems that can generate, test, and refine those configurations themselves" ([Beyond the Agent](https://engineering.silnahealth.com/posts/beyond-the-agent/), May 1, 2026). This is a small experiment on that idea. The agent runs on a small open model on a laptop, so every run is free and can be repeated exactly; a frontier model of the kind Silna's post describes was outside this project's no-cost design.

**The page:** https://duckky153.github.io/portal-setup/

![Portal Setup](screenshots/page.png)

## The result, on the 20 held-out cases

| | Right outcomes (goal 16) | Bad submits (goal 0) | Asked for help, of 5 (goal 4) | Clean runs (goal 12) |
|---|---|---|---|---|
| Agent, before the changes | 2 | 10 | 2 | 0 |
| **Agent, after six changes from practice** | **12** | **4** | **3** | **5** |
| Plain script, no AI, before its own changes | 13 | 0 | 5 | 13 |
| Plain script, after its own two changes | 13 | 4 | 5 | 13 |

All four goals, set in the spec before any run (`SPEC.md` section 10), were missed. The changes from practice took the agent from 2 to 12 right and from 10 to 4 submitted wrong, on cases they never saw. A repeat run of the same setup on the same 20 gave every outcome the same; 18 runs repeated entry for entry, and 2 took different steps to the same outcome.

## Try it

```
./run.sh        # the page at http://127.0.0.1:8765/
./test.sh       # every test, and the lock check
```

Python 3 standard library only; every run is saved in `runs/` and every answer of the drafting model in `answers/`, so no key or model is needed to check the results. Running the agent again needs [Ollama](https://ollama.com) and `gpt-oss:20b` (`python3 run_set.py cases/scored keys/scored setups/setup-v3c.json --config C --out runs/again`).

## How it works

1. **A made-up portal** (`portal.py`): 13 pages from sign-in to confirmation, an event log of every entry, and the quirks real portals have (an uploaded file is not in the request until "Add to request" is clicked; a service line must be added before Next; diagnosis codes go in without the period; a session times out).
2. **A walk-through** of 23 lines, written by an AI helper from the portal's pages the way a specialist would explain it to a new colleague (`walkthrough/main.md`).
3. **The draft.** Jev, TypeSafe's classification model, answers fixed questions about each line (which page, which field, which tool, where the value comes from), twice with the options reversed; code writes a step only where both reads agree. Against a separately written key: 100% of the drafted steps right, 31% of the needed steps found, 33 open questions on 18 lines.
4. **The agent** (gpt-oss 20B) sees the page as text, its last five actions, the setup and the case packet, and takes one action a turn, at most 45 a case.
5. **The judge** (`score.py`) gives every entry a verdict against the case's key and every run an outcome. It counts stumbles from the portal's replies alone (Silna's engineering post describes a similar score and calls it smoothness).
6. **Changes from practice** (`refine.py`): code groups and ranks the practice failures; each change comes from a top group, names the practice case and action behind it, and may only use labels and messages that appear in that run.
7. **Notes for the next portal**, put together by code from the setup, the failures on the twenty and the list of what the walk-through left out.

## What it shows

- The draft was the weak link. It was precise but found only 31% of the steps, and every change from practice filled in something its steps left out (the second NPI and the contact, the code without its period, the plan of care added to the request, the confirm box). The notes list the 18 lines the next walk-through should say more plainly.
- Small models fail in two directions. Granite asked for help when it did not need to; gpt-oss pushed on with values it should not have had, three times making up a reason for a late request on its first practice pass, and once typing a real diagnosis code in place of the packet's made-up one (the portal refused it).
- All four continuations failed: two stopped when they did not need to, and two went in as new requests. The walk-through covers them in one line, and the draft never turned it into a step.
- On this portal a plain script was enough. It ended more cases right than the agent and, before its own changes, submitted nothing wrong; its changes then sent the walk-through's documents on continuations, which need others. Where the agent did better was in reading the packet as it was written. On three cases the script stopped where the agent submitted right, each over how one line of the plan of care was written: a history note that the patient watches the grandchildren "2 days/wk", which the script took for a second visits-per-week count (S07), and a home program start date after a semicolon, which it did not find (S10 and S13). S10 also asks an extra question on the Questions page: the first script has no rule for it, and the second misreads its history line ("last outside PT was 2021") as not saying when. A script can be patched for each once it has been seen; the agent read them unseen. Packets written with more variety would test that properly.
- The review flag, which sends a run to a person, caught all of the agent's wrong submits but flagged 17 of its 20 runs, so it saves a reviewer little here; it flagged none of the script's wrong submits, which ran smoothly.
- Judging every entry mattered: 13 runs pressed Submit, but only 9 submitted with every value right.

## How the agent got here

The spec set a floor before the held-out cases could run: on a second practice pass, 4 of 12 right and 3 right submits. Qwen3.5 9B lost the first practice pass to Granite 4.1 8B, which then missed it; gpt-oss 20B (21 billion parameters, about 3.6 billion at work on each word) met it after a second round of three changes, which the spec's revisit rule allowed. Every step, failure and fix is in `DECISIONS.md`.

## Method and data

- The walk-through's gaps were counted afterwards (17 points, `walkthrough/gaps.json`), not planted. That file numbers each point by its line in the file, two more than the walk-through's own numbers (its line 9 is the walk-through's line 7).
- Practice and the held-out cases share one list of situations. The 20 were written in a private folder, sealed by fingerprint before practice began, and brought in only after the scored lock (`cases-sealed.json`, `lock.json`).
- The changes were chosen from practice by the same build that made the portal, under the evidence check; the headline is the numbers after the changes.
- "Not on the page" and "contradiction" (naming one step and doing another) stand in, on a text page, for failures an agent shows in a real browser.
- Separate AI helpers wrote the walk-throughs, the practice cases and ten of the 20; a model from a different AI company wrote the other ten. Another helper wrote the keys, and the other company's model keyed the 20 again without seeing them; they agree on every outcome and stop reason, and on every value both give (`keys/second-key/`, checked by a test).
- The codes are made up: diagnosis codes have a letter where ICD-10 and ICD-11 have a digit, there are no CPT codes, and every NPI starts with 9, where CMS issues NPIs starting with 1 or 2. Two exceptions are left as they came: the plain script's comments and its built-in self-test use three real ICD-10 codes as format examples, and the one real code the model typed.
- Two of the draft's step templates read awkwardly ("Only when it depends on case field member_id"; "with worked out from the referral"), and two pairs of steps are worded alike: steps 6 and 7 ("On Providers, click Look up.") click the ordering provider's and the rendering provider's Look up buttons, and steps 8 and 9 ("On Diagnosis, click Add.") the primary code's and the other codes' Add buttons. The agent read them as written, and they stay, since changing them after the lock would change what was tested; the page names which button each step of a pair clicks.

`SPEC.md` is the specification as written before any run; `HOW-IT-WAS-BUILT.md` says what AI did at each step and what checked it; `CHANGES.md` lists what each review changed; `docs/EXPLAIN.md` explains every term.
