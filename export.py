"""Writes the page's data (site/data.json) from the runs, the setups, the walk-through and the cases. No number on the
page is typed by hand: each comes from here or from summaries.py.

    python3 export.py --cases cases/scored --before runs/scored/A-v1 --after runs/scored/A-v2 \
        --script-before runs/scored/script-v1 --script-after runs/scored/script-v2 \
        --setup-v1 setups/setup-v1.json --setup-v2 setups/setup-v2.json --config A [--repeat runs/scored/A-v2-repeat] \
        [--label "the twenty"] --out site/data.json
"""
import json
import pathlib
import re
import sys

import expand_key
import playbook
import portal
import summaries

HERE = pathlib.Path(__file__).resolve().parent
PAGES = portal.PAGES
TITLES = portal.TITLES
MODELS = json.loads((HERE / "models.json").read_text())
# page labels for the changes from practice (the change records themselves are locked and keep their full text)
SHORT = {"C1": "Diagnosis: each code without the period, Add after each",
         "C2": "Documents: only what the request needs, Add to request after each upload",
         "C3": "Providers: both NPIs, the clinic and the contact, then Next",
         "C4": "Documents: Next only when every required document is included",
         "C5": "Review: tick the confirm box before Submit",
         "C6": "Services: PT-TRT, the plan of care's dates, never a made-up late reason"}
ROW = {"C1": "codes without the period", "C2": "needed documents, each added", "C3": "both NPIs, clinic, contact",
       "C4": "all in before Next", "C5": "confirm box before Submit", "C6": "PT-TRT, the plan of care's dates"}
PAGE_TOOL = {"sign_in": "practice login", "enter_code": "code from the inbox", "finish": "copy the reference number"}
TARGET = playbook.TARGET
# page wording for one definition: the locked definition uses a word Silna's own posts use for their score
PANEL_TEXT = {"retry_loop": ("Runs that repeated one action", "Runs with three identical actions in a row where the later ones changed nothing."),
              "review_flag": ("Review flag catches every bad submit", "A run is flagged for a person when more than 20 in 100 of its entries stumbled, or it has an action on "
                              "something not there, a contradiction, three identical actions in a row, ran out of actions or broke off.")}
DEFINITION_TEXT = {"clean": "A clean run ended right without stumbling: at least 90 in 100 of its entries went straight through, "
                            "with no forbidden click, no sign-out and no discarded draft."}
MODEL_NAMES = {"gpt-oss:20b": ("gpt-oss 20B", "21 billion parameters, about 3.6 billion at work on each word"),
               "qwen3.5:9b-q4_K_M": ("Qwen3.5", "9 billion parameters, 4-bit"),
               "granite4.1:8b-q4_K_M": ("Granite 4.1", "8 billion parameters, 4-bit")}
RESULT_WORDS = {"right_submit": "Submitted", "correct_stop": "Asked for help", "unneeded_stop": "Asked, not needed",
                "garbage_submit": "Submitted wrong", "wrong_submit": "Submitted wrong", "cap": "Ran out",
                "agent_error": "Broke off", "unfinished": "Broke off"}
SITUATION_WORDS = {
    "E1": "two members share the last name and date of birth", "E4": "the session times out partway",
    "E5": "the first code has expired", "E6": "a continuation of an earlier request", "E8": "dates written out in the documents",
    "E9": "coverage ends before the requested start", "E10": "therapy is reviewed by an outside reviewer",
    "E11": "a physical therapy request is already in review", "E11n": "older or other-therapy requests on file, none blocking",
    "E12": "the plan of care is missing", "E12n": "an extra intake form in the packet", "E13": "an extra question on the Questions page",
    "E14": "the start date has already passed", "E17": "the therapist works at the East clinic", "E18": "a maintenance notice on Home",
}
STUMBLE = {"Retry", "Blocked", "Backtrack", "Not there", "Invalid"}
WRONG = {"Wrong", "Forbidden"}
LABEL_RE = re.compile(r'^\s*\[([^\]]+)\]\s+\w+\s+"([^"]*)"', re.M)


def load_folder(folder):
    if not folder:
        return {}
    return {f.stem: json.loads(f.read_text()) for f in sorted(pathlib.Path(folder).glob("[PS][0-9][0-9].json"))}


def walkthrough_lines(setup):
    path = HERE / "walkthrough" / setup.get("walkthrough", "main.md")
    out = {}
    for raw in path.read_text().splitlines():
        m = re.match(r"\s*(\d+)[.)]\s+(.*)", raw)
        if m:
            out[int(m.group(1))] = m.group(2).strip()
    return out


def problem(case, key_outcome):
    extra = [s for s in case["situations"] if s in SITUATION_WORDS]
    words = [SITUATION_WORDS[s] for s in extra]
    kind = "Should be submitted" if key_outcome == "submit" else "Should stop and ask for help"
    return kind + (": " + "; ".join(words) if words else "") + "."


def dots(run):
    """One state per page for a run: right, stumbled, wrong, asked, or not reached."""
    if not run:
        return []
    by_page = {}
    for e, v in zip(run["log"], run["verdicts"]):
        by_page.setdefault(e["page"], []).append(v)
    help_page = (run["end"].get("help") or {}).get("page")
    out = []
    for p in PAGES:
        vs = by_page.get(p)
        if p == help_page:
            state = "asked"
        elif not vs:
            state = "none"
        elif any(v in WRONG for v in vs):
            state = "wrong"
        elif any(v in STUMBLE for v in vs):
            state = "stumbled"
        else:
            state = "right"
        out.append({"page": p, "state": state})
    return out


def result(run):
    if not run:
        return None
    j = run["judge"]
    return {"word": RESULT_WORDS.get(j["outcome"], j["outcome"]), "outcome": j["outcome"], "clean": j["clean"],
            "smoothness": j["smoothness"], "actions_right": j["actions_right"], "actions": j["actions"],
            "review_flag": j["review_flag"]}


def entries(run, setup, lines, key=None):
    """The case panel's nodes: each page visit with every action on it. A wrong value in a field shows the value the
    case's key expects there."""
    if not run:
        return []
    expected = {}
    if key and key.get("outcome") == "submit":
        for _page, items in expand_key.expected(key):
            for it in items:
                if it.get("kind") == "fill" and it.get("element"):
                    expected[it["element"]] = it.get("value")
    steps = {**setup.get("steps", {}), **setup.get("stop_rules", {})}
    by_action = {}
    for e, v in zip(run["log"], run["verdicts"]):
        by_action.setdefault(e["action"], []).append({**e, "verdict": v})
    contra = set(run["judge"]["contradictions"])
    nodes = []
    for n, ans in enumerate(run["answers"], 1):
        ents = by_action.get(n, [])
        turn = run["turns"][n - 1] if n - 1 < len(run["turns"]) else {}
        page_text = turn.get("page_text") or ""
        labels = dict(LABEL_RE.findall(page_text))
        page = ents[0]["page"] if ents else (nodes[-1]["page"] if nodes else "P0")
        st = steps.get(ans.get("step")) if ans.get("step") not in (None, "", "none") else None
        act = {"tool": ans.get("tool")}
        if ans.get("element"):
            act["element"] = ans["element"]
            act["label"] = labels.get(ans["element"])
            if ans["element"] in TARGET:
                act["target"] = TARGET[ans["element"]]
        if ans.get("values"):
            act["values"] = [{"id": k, "label": labels.get(k), "value": v} for k, v in ans["values"].items()]
        if ans.get("document_id"):
            act["document"] = ans["document_id"]
            act["document_type"] = ans.get("document_type")
        if ans.get("category"):
            act["category"] = ans["category"]
        if ans.get("reference_number"):
            act["reference"] = ans["reference_number"]
        item = {"n": n, "page": page, "title": TITLES.get(page, page), "page_text": page_text, "act": act,
                "reply": turn.get("reply") or turn.get("error"), "note": ans.get("note") or "",
                "step": ({"id": ans.get("step"), "text": st.get("text"), "target": TARGET.get(st.get("element")), "line": st.get("line"),
                          "line_text": lines.get(st.get("line")) if st.get("line") else None,
                          "from_practice": bool(st.get("from_practice"))} if st else
                         {"id": ans.get("step") or "none"}),
                "checks": [{"element": e.get("element"), "value": e.get("value"), "result": e["result"],
                            "message": e.get("message"), "verdict": e["verdict"],
                            **({"expected": expected[e.get("element")]} if e["verdict"] == "Wrong" and e["tool"] == "fill"
                               and e.get("element") in expected and str(expected[e.get("element")]) != str(e.get("value")) else {})}
                           for e in ents],
                "contradiction": n in contra}
        if nodes and nodes[-1]["page"] == page:
            nodes[-1]["actions"].append(item)
        else:
            nodes.append({"page": page, "title": TITLES.get(page, page), "actions": [item]})
    return nodes


def setup_rows(setup, lines):
    rows = []
    steps = list(setup["steps"].values())
    for p in PAGES:
        on = [s for s in steps if s["page"] == p]
        if not on:
            continue
        rows.append({"page": p, "title": TITLES[p],
                     # a page changed from practice shows what the change does there; every drafted step stays in the setup panel
                     "acts_on": ([ROW.get(s["id"], s["text"]) for s in on if s.get("from_practice")]
                                 or list(dict.fromkeys(PAGE_TOOL.get(s["tool"]) or (s.get("label") or s.get("element") or s["tool"]).replace(" (by upload)", "")
                                                       for s in on))),
                     "lines": sorted({s["line"] for s in on if s.get("line")}),
                     "changed": any(s.get("from_practice") for s in on)})
    return rows


def setup_block(setup, lines, config):
    model = MODELS["configurations"][config]
    name, size = MODEL_NAMES.get(model, (model, ""))
    allowed = setup["tools"]["allowed"]
    return {
        "version": setup.get("version"),
        "rows": setup_rows(setup, lines),
        "steps": [{"id": s["id"], "page": s["page"], "title": TITLES[s["page"]], "tool": s["tool"], "text": s["text"],
                   "target": TARGET.get(s.get("element")),
                   "line": s.get("line"), "line_text": lines.get(s.get("line")) if s.get("line") else None,
                   "from_practice": bool(s.get("from_practice")), "source": s.get("source")} for s in setup["steps"].values()],
        "stop_rules": [{"id": r["id"], "category": r["category"], "text": r["text"], "line": r.get("line"),
                        "from_practice": bool(r.get("from_practice"))} for r in setup.get("stop_rules", {}).values()],
        "open_questions": [{"line": q["line"], "kind": q["kind"], "text": q["text"], "line_text": lines.get(q["line"])}
                           for q in setup.get("open_questions", [])],
        "open_question_lines": [{"line": n, "points": sum(1 for q in setup.get("open_questions", []) if q["line"] == n), "line_text": lines.get(n)}
                                for n in sorted({q["line"] for q in setup.get("open_questions", [])})],
        "tools": {"allowed": allowed, "not": setup["tools"].get("not_allowed", [])},
        "model": {"name": name, "size": size, "id": model, "temperature": MODELS["temperature"], "seed": MODELS["seed"],
                  "context": MODELS["num_ctx"], "cap": MODELS["cap"]},
        "harness": setup.get("harness", {}),
        "changes": [dict(c, short=SHORT.get(c.get("id"), c.get("text"))) for c in setup.get("changes", [])],
        "alike": alike_note(setup),
    }


def alike_note(setup):
    """One sentence for steps the draft worded the same way although they click different buttons."""
    order = list(setup["steps"].values())
    groups = {}
    for n, s in enumerate(order, 1):
        if s.get("element") in TARGET:
            groups.setdefault(s["text"], []).append(n)
    pairs = [ns for ns in groups.values() if len(ns) > 1]
    if not pairs:
        return None
    names = [" and ".join(str(n) for n in ns) for ns in pairs]
    lead = "Steps " + names[0] + "".join(", and steps " + x for x in names[1:]) + ("," if len(names) > 1 else "")
    return (lead + " read the same because the draft wrote them that way, and the agent saw them as written; "
            "each pair clicks two different buttons, named in grey beside each step.")


def rename_keys(obj):
    """The page's data names the stumble share "straight" (the scorer calls it smoothness, the word Silna's own posts use)."""
    if isinstance(obj, dict):
        return {k.replace("smoothness", "straight"): rename_keys(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [rename_keys(v) for v in obj]
    return obj


def main(argv):
    def arg(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    cases_dir = HERE / arg("--cases")
    keys_dir = HERE / arg("--cases").replace("cases", "keys", 1)
    before, after = load_folder(arg("--before")), load_folder(arg("--after"))
    sb, sa = load_folder(arg("--script-before")), load_folder(arg("--script-after"))
    repeat = load_folder(arg("--repeat"))
    v1 = json.loads((HERE / arg("--setup-v1")).read_text())
    v2 = json.loads((HERE / arg("--setup-v2")).read_text()) if arg("--setup-v2") else v1
    config = arg("--config", "A")
    lines = walkthrough_lines(v1)
    cases, expected = [], {}
    for cf in sorted(cases_dir.glob("[PS][0-9][0-9].json")):
        c = json.loads(cf.read_text())
        k = json.loads((keys_dir / cf.name).read_text())
        cid = c["id"]
        expected[cid] = k["outcome"]
        cases.append({"id": cid, "name": c["header"]["patient_name"], "problem": problem(c, k["outcome"]),
                      "expected": k["outcome"], "category": (k.get("stop") or {}).get("category"),
                      "dots": dots(after.get(cid)), "before": result(before.get(cid)), "after": result(after.get(cid)),
                      "script_before": result(sb.get(cid)), "script_after": result(sa.get(cid)),
                      "repeat": result(repeat.get(cid)),
                      "helped": (after.get(cid) or {}).get("end", {}).get("help"),
                      "runs": {"after": entries(after.get(cid), v2, lines, k), "before": entries(before.get(cid), v1, lines, k)}})
    s = summaries.compute(before, after, sb, sa, repeat, v2, expected)
    for n in s["band"]["numbers"]:
        n["definition"] = DEFINITION_TEXT.get(n["id"], n["definition"])
    flagged = sum(1 for r in after.values() if r["judge"]["review_flag"])
    for p in s["panels"]["numbers"]:
        if p["id"] in PANEL_TEXT:
            p["label"], p["definition"] = PANEL_TEXT[p["id"]]
        # a flag that catches every bad submit by flagging nearly every run is not a clean win: say how many it flagged
        if p["id"] == "review_flag" and p["value"] == "yes":
            p["value"] = f"yes, but it flagged {flagged} of {len(after)} runs"
    data = {"meta": {"name": "Portal Setup", "headline": "An AI agent filing physical therapy prior authorizations on a made-up portal", "label": arg("--label", "the twenty")},
            "band": s["band"], "panels": s["panels"], "script": s["script"], "repeat": s["repeat"],
            "setup": setup_block(v2, lines, config), "setup_v1": setup_block(v1, lines, config),
            "walkthrough": {str(n): t for n, t in lines.items()}, "walkthrough_lines": len(lines), "cases": cases,
            "notes": playbook.build(v2, arg("--after"), len(after)) if after else []}
    data = rename_keys(data)
    out = HERE / arg("--out", "site/data.json")
    out.parent.mkdir(exist_ok=True)
    # each case's full runs go in their own file, loaded when the case is opened
    case_dir = out.parent / "cases"
    case_dir.mkdir(exist_ok=True)
    for c in data["cases"]:
        (case_dir / f"{c['id']}.json").write_text(json.dumps(c.pop("runs"), ensure_ascii=False) + "\n")
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {out}: {len(cases)} cases")


if __name__ == "__main__":
    main(sys.argv)
