# Portal Setup, explained in plain words

A short guide to what the project does and to every word on the page and in the README. Everything in the project is made up: the insurer, its portal, the practice, every patient, provider and code.

## What it does, in four sentences

A person who submits prior authorizations writes down how they do it on one insurer's portal, the way they would explain it to a new colleague. The tool reads that walk-through and drafts the setup an AI agent needs to do the same job: which page, which field or button, which tool, and where each value comes from, with every step pointing back to the line it came from. A small AI model on this computer then runs that agent on twenty made-up cases in a made-up portal, and code checks every single action against answer keys written before any run. Changes are made from practice runs only (two rounds of up to three), the twenty are run again, and code writes notes, page by page, for setting up the next portal.

## The words

**Walk-through.** The written instructions a person gives for doing the job on this portal (23 numbered lines). Written by an AI helper from the portal's pages, the way a colleague would, not trying to be complete.

**Setup.** What the agent is given: the steps (each tied to a page and a walk-through line), the stop rules (when to stop and ask a person), the tools it may use, and the model settings.

**Draft.** The first setup, made from the walk-through. Jev (TypeSafe's model) answers fixed questions about each line, twice with the options in reversed order; code turns only the answers both reads agree on into steps.

**Open question.** A line, or part of a line, where Jev's two reads did not agree firmly enough. Nothing is filled in for it; it is listed for a person to settle.

**Steps right / steps found.** How the draft compares with a setup key written separately: of the steps drafted, the share that are right; of the steps the key has, the share the draft found.

**Plain word rules.** A second way to draft, with no model: simple word matching between the walk-through and the page labels. It finds more steps but most of what it finds is wrong, which is why it is shown beside the draft.

**Case.** One made-up request: the case card (patient, member ID, practice contact, the two providers) and the documents (the referral, the plan of care, sometimes a progress note).

**Situation.** Something a case holds that a correct run must handle, such as an expired one-time code, a maintenance notice, a member with a twin, or a request that must not be submitted.

**Key.** For each case, written before any run by a helper who never saw the agent or the portal's code: whether it should be submitted or stopped, and if submitted, every value the request should hold. A second model from another AI company wrote its own keys without seeing these, and the two agreed on every outcome and stop reason, and on every value both keys gave.

**Practice cases and the twenty.** Twelve practice cases are used to choose the model and the changes. The twenty scored cases were written in a private folder, sealed by fingerprint before the agent's practice began, and seen only after everything that decides a score was locked.

**Entry.** One thing the agent did that the portal recorded: a field typed, a button clicked, a file uploaded. Every entry gets a verdict.

**Right outcome.** The case ended the way the key says: submitted with every value right, or stopped and handed to a person on a page where stopping is right.

**Bad submit.** A request submitted with a wrong or missing value, or submitted when it should have stopped. The goal is zero. In a case's run, a submit that should have been a stop is marked on the page where the stop showed and on the Submit click.

**Asked for help.** Of the five cases that should stop, how many did.

**Clean run.** A right outcome where at least 90 in 100 entries, rounded, went straight through (an action that named the wrong step counts once), with no forbidden click, no sign-out and no discarded draft.

**Straight.** Worked out with no key: the share of entries that went straight through, as against a stumble (refused, repeated, not on the page, going back, forbidden, or the agent naming the wrong step). The code calls it smoothness.

**Actions right.** Worked out with the key: the share of the agent's actions that were the right next thing to do.

**Retry loop.** Three identical actions in a row where the later ones changed nothing.

**Not there.** An entry aimed at something that is not on the current page, or that cannot take the action, such as typing into a button (7 of the 8 after the changes).

**Contradiction.** The agent said it was doing one step but did something else (another page, or another kind of action).

**Reached Submit.** How many runs pressed Submit at all, right or wrong. No goal was set for it, because pressing Submit is not the same as getting it right.

**Refinement round.** After a practice pass, the practice failures are grouped and ranked by code. At most three changes are made, one per group from the top. This build needed two rounds, so six changes in all. Each must name the practice case and action it comes from, and every label, message or value it uses must appear in that practice run. Then practice runs once more with no further change.

**Floor.** The least the agent must do on the second practice pass before the twenty are run (4 of 12 right outcomes and 3 right submits). If it is missed, the build is reconsidered before anything is scored.

**Plain script.** A program with no AI model, written by a separate helper from the same walk-through. It is the yardstick: the question is whether the agent does better than a careful script would.

**Lock.** Fingerprints of the files that decide a score, taken at fixed points; the tests fail if any of them changes afterwards.

**Repeat run.** Running the same setup on the twenty a second time with the same settings. It shows whether runs reproduce: every outcome was the same, and 2 of the 20 took different steps.

**Notes for the next portal.** Put together by code for each portal page, from the setup, the failures on the twenty and the gap list, for setting up the next portal: what to do there, what tripped the agent, and what the next portal's walk-through should say.

**The model.** A small open model that runs on this computer (no cloud), with a fixed temperature and seed, so a run can be repeated with nearly the same steps. Its name and size are on the page.
