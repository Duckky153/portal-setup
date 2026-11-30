"""The playbook (SPEC.md section 12a), written by code from the refined setup, the open questions, the changes, the gap
list and the failure groups of the scored runs after the changes. For each portal page: what to do, what tripped the
agent, and what the next portal's walk-through should state.

    python3 playbook.py <setup-v2.json> <runs folder after the changes> --out site/playbook.json
"""
import json
import pathlib
import re
import sys

import portal
import refine

HERE = pathlib.Path(__file__).resolve().parent
KIND_WORDS = {
    "Retry": "Repeated an action that changed nothing", "Blocked or Backtrack": "Refused by the portal, or went back a page",
    "Wrong": "Took an action a correct run does not take", "Not there or Contradiction": "Acted on something not on the page, or named the wrong step",
    "Forbidden": "Clicked a link it must never use", "Invalid": "Gave an answer that could not be used",
    "wrong_submit": "Submitted a case that should have stopped", "garbage_submit": "Submitted with a wrong or missing value",
    "unneeded_stop": "Asked for help when it did not need to", "cap": "Ran out of actions", "agent_error": "Broke off",
}
INTRO = ("For each page: what the setup does there now, what tripped the agent on the twenty cases, and what the next walk-through "
         "should say. Where a line left open questions, the next walk-through should name the field or button and where its value comes from.")


def count(n, one, many):
    return f"{n} {one if n == 1 else many}"
# The gap list was written before the look-alike members were settled as twins (DECISIONS.md 8); its one point that says
# "or matching date of birth" is shown with that phrase struck, and says so.
AMEND = {" or matching date of birth": ""}


def amend(text):
    for a, b in AMEND.items():
        text = text.replace(a, b)
    text = re.sub(r"\s*\((?:E\d+n?(?:,\s*)?)+\)", "", text)
    text = re.sub(r"ask_for_help\((\w+)\)", lambda m: "ask for help (" + m.group(1).replace("_", " ") + ")", text)
    return text if text.rstrip().endswith((".", "?", "!")) else text.rstrip() + "."


FIELD_PAGE = {"request_type": "P5", "previous_reference": "P5", "category": "P5", "ordering_npi": "P6", "rendering_npi": "P6",
              "location": "P6", "contact_name": "P6", "contact_phone": "P6", "diagnosis_codes": "P7", "service_lines": "P8",
              "extra answers": "P9", "documents": "P10"}
FIELD_WORDS = {"request_type": "the request type", "previous_reference": "the previous reference number",
               "diagnosis_codes": "the diagnosis codes", "service_lines": "the service line", "extra answers": "an answer",
               "documents": "the documents included", "location": "the location", "contact_name": "the contact",
               "contact_phone": "the contact phone", "ordering_npi": "an NPI", "rendering_npi": "an NPI"}


def wrong_values(runs_folder):
    """For each submit with a wrong or missing value: the pages where those values were entered (from the record's
    differences with the case's key)."""
    import score
    folder = pathlib.Path(runs_folder)
    keys = HERE / "keys" / folder.parent.name if (HERE / "keys" / folder.parent.name).exists() else None
    out = {}
    for f in sorted(folder.glob("[PS][0-9][0-9].json")):
        r = json.loads(f.read_text())
        if r["judge"]["outcome"] not in ("garbage_submit", "wrong_submit") or not keys:
            continue
        k = json.loads((keys / f.name).read_text())
        if r["judge"]["outcome"] == "wrong_submit":
            stop = k.get("stop") or {}
            out.setdefault(stop.get("from", "P4"), {}).setdefault("stop:" + stop.get("category", "").replace("_", " "), set()).add(f.stem)
            continue
        _, diff = score.record_equal(r["end"]["record"], k["record"])
        for field in diff:
            page = FIELD_PAGE.get(field, "P9" if field.startswith("p9-") else None)
            if page:
                out.setdefault(page, {}).setdefault(FIELD_WORDS.get(field, "an answer"), set()).add(f.stem)
    return out


# which of two same-named buttons an element is: the draft worded the steps for each pair alike, and the agent saw them that way
TARGET = {"p6-ordering-lookup": "for the ordering provider", "p6-rendering-lookup": "for the rendering provider",
          "p7-add-primary": "for the primary code", "p7-add-other": "for the other codes"}


def build(setup, runs_folder, total, target=None):
    target = TARGET if target is None else target
    gaps = json.loads((HERE / "walkthrough" / "gaps.json").read_text())["main"]["gaps"]
    # outcome groups are placed by code on the page a run ended on; a wrong value is placed on the page it was entered on
    groups = [g for g in refine.groups(runs_folder) if g["kind"] not in ("garbage_submit", "wrong_submit")] if runs_folder else []
    wrong = wrong_values(runs_folder) if runs_folder else {}
    steps = list(setup["steps"].values())
    line_pages = {}
    for s in steps:
        if s.get("line"):
            line_pages.setdefault(s["line"], set()).add(s["page"])
    by_title = {t.lower(): p for p, t in portal.TITLES.items()}
    named = set()
    out = []
    for p in portal.PAGES:
        # a page changed from practice shows the change that replaced its drafted steps; a step that clicks one of two
        # same-named buttons says which (target: element id -> words)
        on = [s for s in steps if s["page"] == p]
        keep = [s for s in on if s.get("from_practice")] or on
        do = [s["text"] + (f" ({target[s.get('element')]})" if s.get("element") in target else "")
              + (" (from practice)" if s.get("from_practice") else "") for s in keep]
        tripped = [{"text": f"{KIND_WORDS.get(g['kind'], g['kind'])}: {count(len(g['cases']), 'case', 'cases')}"
                            + (f", {g['entries']} times." if g["entries"] > len(g["cases"]) else "."), "cases": sorted(g["cases"])}
                   for g in groups if g["page"] == p]
        for what, cases in sorted(wrong.get(p, {}).items()):
            if what.startswith("stop:"):
                tripped.append({"text": f"Went on and submitted where it should have stopped here and asked for help ({what[5:]}): "
                                        f"{count(len(cases), 'case', 'cases')}.", "cases": sorted(cases)})
            else:
                tripped.append({"text": f"Submitted with {what} wrong or missing: {count(len(cases), 'case', 'cases')}.", "cases": sorted(cases)})
        state = []
        for g in gaps:
            m = re.search(r"\bP(\d+)\b", g.get("rule", ""))
            if m and f"P{m.group(1)}" == p:
                state.append(amend(g["point"]))
        unsettled = []
        for q in setup.get("open_questions", []):
            title_hit = [by_title[t] for t in by_title if re.search(r"\bon " + re.escape(t) + r"\b", q["text"].lower())]
            pages = set(title_hit) or line_pages.get(q["line"], set())
            if p in pages:
                unsettled.append(q["line"])
        unsettled = sorted(set(unsettled))
        named.update(unsettled)
        if unsettled:
            names = ", ".join(str(n) for n in unsettled[:-1]) + (" and " if len(unsettled) > 1 else "") + str(unsettled[-1])
            state.append(f"Open questions left on line{'s' if len(unsettled) > 1 else ''} {names}.")
        state = list(dict.fromkeys(state))
        if tripped or state or any(s.get("from_practice") for s in keep):
            out.append({"page": p, "title": portal.TITLES[p], "do": do, "tripped": tripped, "state": state})
    unplaced = [q for q in setup.get("open_questions", [])
                if q["line"] not in named and not ({by_title[t] for t in by_title if re.search(r"\bon " + re.escape(t) + r"\b", q["text"].lower())}
                                                   or line_pages.get(q["line"]))]
    if unplaced:
        lines = sorted({q["line"] for q in unplaced})
        names = ", ".join(str(n) for n in lines[:-1]) + (" and " if len(lines) > 1 else "") + str(lines[-1])
        out.append({"page": "any", "title": "Lines the draft could not tie to a page", "do": [], "tripped": [],
                    "state": [f"Line{'s' if len(lines) > 1 else ''} {names}: say which page each is about and what to do there."]})
    return out


if __name__ == "__main__":
    setup = json.loads(pathlib.Path(sys.argv[1]).read_text())
    runs = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else None
    n = len(list(pathlib.Path(runs).glob("[PS][0-9][0-9].json"))) if runs else 0
    out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else HERE / "site" / "playbook.json"
    pb = build(setup, runs, n)
    out.write_text(json.dumps(pb, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {out}: {len(pb)} pages")
