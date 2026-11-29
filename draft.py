"""The drafting step (SPEC.md section 11): Jev reads a walk-through line by line and answers fixed questions as picks
and yes-or-no probabilities; code settles the answers and writes the setup. No word of the setup comes from a model:
each step is rendered by code from settled picks, and points to its walk-through line. A line that does not settle
becomes an open question; nothing fills it.

    python3 draft.py <walkthrough.md> --name main [--live]        writes setups/setup-v1-<name>.json
"""
import json
import pathlib
import re
import sys

import jev_check

HERE = pathlib.Path(__file__).resolve().parent
Q = json.loads((HERE / "draft_questions.json").read_text())
PAGELIST = json.loads((HERE / "pagelist.json").read_text())["pages"]
CASE_FIELDS = ["patient_name", "date_of_birth", "member_id", "practice_name", "contact_name", "contact_phone",
               "ordering_name", "ordering_npi", "rendering_name", "rendering_npi"]
DOCUMENTS = ["referral", "plan_of_care", "progress_note"]
STOPS = ["coverage_not_active", "reviewed_elsewhere", "open_request_exists", "document_missing", "answer_not_in_documents",
         "records_conflict", "cannot_identify_member", "account_locked", "portal_error"]
FIELD_KINDS = ("text", "date", "number", "select", "box")
YES, NO, PICK = Q["bars"]["yes"], Q["bars"]["no"], Q["bars"]["pick"]
NONE_PAGE, NO_STOP, NO_COND = "none of these", "no stop", "no condition"
SOURCE_OPTIONS = ([f"case field {f}" for f in CASE_FIELDS] + [f"worked out from the {d}" for d in DOCUMENTS]
                  + ["a fixed choice the line itself names", "the line does not say"])


def lines_of(path):
    out = []
    for raw in pathlib.Path(path).read_text().splitlines():
        m = re.match(r"\s*(\d+)[.)]\s+(.*)", raw)
        if m:
            out.append((int(m.group(1)), m.group(2).strip()))
    return out


def page_summary():
    rows = []
    for pid, p in PAGELIST.items():
        labels = ", ".join(e["label"] for e in p["elements"]) or "(no fields)"
        rows.append(f"{pid} {p['title']}: {labels}")
    return "\n".join(rows)


def page_options():
    return {f"{pid} {p['title']}": None for pid, p in PAGELIST.items()} | {NONE_PAGE: None}


CASE_FIELD_TEXT = "\n".join([
    "patient_name: the patient's full name on the case card", "date_of_birth: the patient's date of birth",
    "member_id: the member ID on the insurance card", "practice_name: the practice's name",
    "contact_name: the practice contact for this request", "contact_phone: that contact's phone number",
    "ordering_name: the referring doctor's name", "ordering_npi: the referring doctor's NPI",
    "rendering_name: the treating therapist's name", "rendering_npi: the treating therapist's NPI",
    "documents: referral (from the referring doctor), plan_of_care (the therapist's evaluation and plan), progress_note (continuations only)"])


def stage1(lines, i):
    n, text = lines[i]
    state = {"line": f"{n}. {text}", "line_before": f"{lines[i-1][0]}. {lines[i-1][1]}" if i else "(none)",
             "line_after": f"{lines[i+1][0]}. {lines[i+1][1]}" if i + 1 < len(lines) else "(none)", "pages": page_summary()}
    qs = {"acts": {"type": "noul", "instructions": Q["stage1"]["acts"]},
          **{f"on_page__{pid}": {"type": "noul", "instructions": Q["stage1"]["on_page"].format(title=p["title"])} for pid, p in PAGELIST.items()},
          "conditional": {"type": "noul", "instructions": Q["stage1"]["conditional"]},
          "stops": {"type": "noul", "instructions": Q["stage1"]["stops"]},
          "stop_reason": {"type": "choice", "instructions": Q["stage1"]["stop_reason"], "criteria": {c: None for c in STOPS + [NO_STOP]}}}
    return {"model": jev_check.MODEL, "state": state, "questions": qs}


def stage2(lines, i, pid):
    n, text = lines[i]
    els = PAGELIST[pid]["elements"]
    desc = "\n".join(f"{e['id']}: {e['kind']} \"{e['label']}\"" + (f" options: {' | '.join(e['options'])}" if e["options"] else "") for e in els)
    state = {"line": f"{n}. {text}", "page": f"{pid} {PAGELIST[pid]['title']}", "elements": desc or "(this page has no fields or buttons; its action is the page itself)",
             "case_fields": CASE_FIELD_TEXT}
    qs = {}
    for e in els:
        qs[f"acts_on__{e['id']}"] = {"type": "noul", "instructions": Q["stage2"]["acts_on"].format(label=e["label"])}
        if e["kind"] in FIELD_KINDS:
            qs[f"source__{e['id']}"] = {"type": "choice", "instructions": Q["stage2"]["source"].format(label=e["label"]),
                                        "criteria": {o: None for o in SOURCE_OPTIONS}}
        if e["kind"] in ("select", "box") and e["options"]:
            qs[f"fixed__{e['id']}"] = {"type": "choice", "instructions": Q["stage2"]["fixed"].format(label=e["label"]),
                                       "criteria": {o: None for o in e["options"] + ["none named"]}}
    qs["condition_on"] = {"type": "choice", "instructions": Q["stage2"]["condition_on"],
                          "criteria": {o: None for o in [f"case field {f}" for f in CASE_FIELDS] + [f"what the {d} says" for d in DOCUMENTS] + ["what the page shows", NO_COND]}}
    return {"model": jev_check.MODEL, "state": state, "questions": qs}


def yesno(a, b, qid):
    try:
        x, y = a["answers"][qid]["noul"], b["answers"][qid]["noul"]
    except (KeyError, TypeError):
        return None
    if x >= YES and y >= YES:
        return True
    if x <= NO and y <= NO:
        return False
    return None


def pick(a, b, qid):
    try:
        x, y = a["answers"][qid], b["answers"][qid]
    except (KeyError, TypeError):
        return None
    px = (x.get("probabilities") or {}).get(x.get("choice"), x.get("confidence", 0)) or 0
    py = (y.get("probabilities") or {}).get(y.get("choice"), y.get("confidence", 0)) or 0
    return x["choice"] if x.get("choice") == y.get("choice") and min(px, py) >= PICK else None


def tool_for(pid, el):
    if pid == "P0":
        return "sign_in"
    if pid == "P1":
        return "enter_code"
    if pid == "P12":
        return "finish"
    if el and el["kind"] in FIELD_KINDS:
        return "fill"
    if el and el["kind"] == "file":
        return "upload"
    return "click"


def render(step):
    title = PAGELIST[step["page"]]["title"]
    t = step["tool"]
    if t == "sign_in":
        return "Sign in."
    if t == "enter_code":
        return "Enter the one-time code."
    if t == "finish":
        return "Finish with the reference number shown."
    if t == "upload":
        return f"On {title}, upload {step.get('source', 'the documents')}."
    if t == "click":
        return f"On {title}, click «{step['label']}»."
    src = step.get("source") or "the case"
    if src.startswith("case field "):
        src = "the case's " + src[len("case field "):].replace("_", " ")
    elif src == "a fixed choice the line itself names":
        src = f"«{step.get('fixed')}»" if step.get("fixed") else "the choice the line names"
    s = f"On {title}, fill «{step['label']}» with {src}."
    if step.get("when"):
        s += f" Only when it depends on {step['when']}."
    return s


def draft(path, name, live=False):
    lines = lines_of(path)
    steps, stops, questions, reads = [], [], [], []
    folder = f"draft-{Q['version']}/{name}"
    for i, (n, text) in enumerate(lines):
        b1 = stage1(lines, i)
        a, b, meta = jev_check.two_reads(b1, folder, f"L{n:02d}-s1", "draft", live)
        if a is None:
            questions.append({"line": n, "kind": "not read", "text": f"Line {n} was not read."})
            continue
        acts, stp = yesno(a, b, "acts"), yesno(a, b, "stops")
        on_pages = {pid: yesno(a, b, f"on_page__{pid}") for pid in PAGELIST}
        reads.append({"line": n, "stage": 1, "fingerprint": meta["fingerprint"]})
        if stp:
            reason = pick(a, b, "stop_reason")
            if reason and reason != NO_STOP:
                stops.append({"id": f"R{len(stops)+1}", "line": n, "category": reason, "text": f"Stop and ask for help when line {n} applies: {text}", "source": f"line {n}"})
            else:
                questions.append({"line": n, "kind": "stop without a settled reason", "text": f"Line {n} says to stop, but its reason did not settle."})
        if acts is False or (acts is None and not stp):
            if acts is None:
                questions.append({"line": n, "kind": "unclear whether it acts", "text": f"Line {n}: unclear whether it asks for an action."})
            continue
        pages_yes = [pid for pid, v in on_pages.items() if v]
        for pid, v in on_pages.items():
            if v is None and acts:
                questions.append({"line": n, "kind": "page unclear", "text": f"Line {n}: unclear whether it acts on {PAGELIST[pid]['title']}."})
        if not pages_yes:
            if acts:
                questions.append({"line": n, "kind": "page not settled", "text": f"Line {n}: which page it means did not settle."})
            continue
        for pid in pages_yes:
            draft_page(lines, i, n, pid, folder, live, steps, questions, reads, acts)
    return finish_setup(path, name, steps, stops, questions, reads)


def draft_page(lines, i, n, pid, folder, live, steps, questions, reads, acts):
    """Stage 2 for one page a line acts on."""
    if True:
        els = {e["id"]: e for e in PAGELIST[pid]["elements"]}
        if pid in ("P0", "P1", "P12") and not [e for e in els.values() if e["kind"] in FIELD_KINDS]:
            steps.append({"line": n, "page": pid, "tool": tool_for(pid, None), "label": PAGELIST[pid]["title"], "source": f"line {n}"})
            return
        b2 = stage2(lines, i, pid)
        a2, b2r, meta2 = jev_check.two_reads(b2, folder, f"L{n:02d}-s2-{pid}", "draft", live)
        if a2 is None:
            questions.append({"line": n, "kind": "not read", "text": f"Line {n} (stage 2) was not read."})
            return
        reads.append({"line": n, "stage": 2, "fingerprint": meta2["fingerprint"]})
        cond = pick(a2, b2r, "condition_on")
        made = 0
        for eid, e in els.items():
            on = yesno(a2, b2r, f"acts_on__{eid}")
            if on is None:
                questions.append({"line": n, "kind": "element unclear", "text": f"Line {n}: unclear whether it means «{e['label']}»."})
                continue
            if not on:
                continue
            step = {"line": n, "page": pid, "element": eid, "label": e["label"], "tool": tool_for(pid, e)}
            if e["kind"] in FIELD_KINDS:
                src = pick(a2, b2r, f"source__{eid}")
                if not src or src == "the line does not say":
                    questions.append({"line": n, "kind": "value source unclear", "text": f"Line {n}: where the value for «{e['label']}» comes from did not settle."})
                    continue
                step["source"] = src
                if src == "a fixed choice the line itself names" and f"fixed__{eid}" in b2["questions"]:
                    fx = pick(a2, b2r, f"fixed__{eid}")
                    if not fx or fx == "none named":
                        questions.append({"line": n, "kind": "choice unclear", "text": f"Line {n}: which option for «{e['label']}» did not settle."})
                        continue
                    step["fixed"] = fx
            if cond and cond != NO_COND:
                step["when"] = cond
            steps.append(step)
            made += 1
        if not made and acts:
            questions.append({"line": n, "kind": "names something not on the page list", "text": f"Line {n} asks for something the page list does not show on {PAGELIST[pid]['title']}."})


def finish_setup(path, name, steps, stops, questions, reads):
    # order: by page order, then line, then the page's own element order
    order = list(PAGELIST)
    elorder = {pid: [e["id"] for e in p["elements"]] for pid, p in PAGELIST.items()}
    steps.sort(key=lambda s: (order.index(s["page"]), s["line"], elorder[s["page"]].index(s["element"]) if s.get("element") in elorder[s["page"]] else -1))
    out_steps = {}
    for k, s in enumerate(steps, 1):
        s["id"] = f"S{k:02d}"
        s["text"] = render(s)
        s.setdefault("source", f"line {s['line']}")
        out_steps[s["id"]] = s
    used = sorted({s["tool"] for s in steps})
    allowed = sorted(set(["click", "ask_for_help"]) | set(used) | {"finish"} if "P12" in {s["page"] for s in steps} else set(["click", "ask_for_help"]) | set(used))
    setup = {"version": f"v1-{name}", "walkthrough": str(pathlib.Path(path).name), "questions_version": Q["version"],
             "steps": out_steps, "stop_rules": {s["id"]: s for s in stops}, "open_questions": questions,
             "tools": {"allowed": allowed, "not_allowed": ["go_to_url", "type_text", "query_documents"]},
             "model": None, "reads": reads}
    return setup


if __name__ == "__main__":
    a = sys.argv
    name = a[a.index("--name") + 1]
    s = draft(a[1], name, "--live" in a)
    out = HERE / "setups" / f"setup-v1-{name}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(s, indent=1) + "\n")
    print(f"{len(s['steps'])} steps, {len(s['stop_rules'])} stop rules, {len(s['open_questions'])} open questions; tools {s['tools']['allowed']}")
