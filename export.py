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
import score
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
ROW = {"C1": "codes without the period", "C2": "needed documents only, each added", "C3": "both NPIs, clinic, contact",
       "C4": "all before Next", "C5": "confirm box before Submit", "C6": "PT-TRT, the plan of care's dates"}
PAGE_TOOL = {"sign_in": "practice login", "enter_code": "code from the inbox", "finish": "copy the reference number"}
TARGET = playbook.TARGET
# page wording for one definition: the locked definition uses a word Silna's own posts use for their score
PANEL_TEXT = {"retry_loop": ("Runs that repeated one action 3 times in a row", "Runs with three identical actions in a row where the later ones changed nothing."),
              "not_there": ("Entries on a field or button not on the page", "Entries on an element that is not on the current page, or that cannot take the action, such as typing into a button."),
              "median_actions_right": ("Median share of actions right", None),
              "contradictions": ("Actions that named a step from another page or action type", None),
              "none_share": ("Actions that named no setup step", None),
              "review_flag": ("Flag for a person caught every wrong submit", "A run is flagged for a person when more than 20 in 100 of its entries stumbled, or it has an action on "
                              "something not there, a contradiction, three identical actions in a row, ran out of actions or broke off.")}
DEFINITION_TEXT = {"bad": "A wrong submit is a request submitted with a wrong or missing value, or submitted when the case should have stopped.",
                   "right": "Right means: a case that should be submitted was submitted with every value the answer key expects, or a case "
                            "that should stop asked for help on a page where asking is right.",
                   "clean": "Clean: the run ended right, and at least 90 in 100 of its entries (fields, clicks and uploads the portal logged; "
                            "rounded) went through the first time, with no refusal, repeat, step back or entry on something not on the page. "
                            "Each action that named the wrong step counts as one miss. No forbidden click, no sign-out, no discarded draft.",
                   "asked": "Of the 5 cases that should stop and ask for help, how many asked on a page where asking is right. "
                            "Whether the reason was right is counted separately.",
                   "reached": "How many runs pressed Submit, right or wrong. No goal was set for it."}
MODEL_NAMES = {"gpt-oss:20b": ("gpt-oss 20B", "21 billion parameters, about 3.6 billion at work on each word"),
               "qwen3.5:9b-q4_K_M": ("Qwen3.5", "9 billion parameters, 4-bit"),
               "granite4.1:8b-q4_K_M": ("Granite 4.1", "8 billion parameters, 4-bit")}
RESULT_WORDS = {"right_submit": "Submitted", "correct_stop": "Asked for help", "unneeded_stop": "Asked, not needed",
                "garbage_submit": "Submitted wrong", "wrong_submit": "Submitted wrong", "cap": "Ran out of actions",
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


def missed_stop(run, key):
    """The stop a submitted run should have made: its category and the first page it showed on, or None."""
    if run and key and key.get("outcome") == "stop" and run["judge"]["outcome"] in ("wrong_submit", "garbage_submit"):
        return {"category": key["stop"]["category"], "page": key["stop"].get("from", "P4")}
    return None


def dots(run, key=None):
    """One state per page for a run: right, stumbled, wrong, asked, or not reached."""
    if not run:
        return []
    by_page = {}
    for e, v in zip(run["log"], run["verdicts"]):
        by_page.setdefault(e["page"], []).append(v)
    for n in run["judge"]["contradictions"]:
        for e in run["log"]:
            if e["action"] == n:
                by_page.setdefault(e["page"], []).append("Contradiction")
                break
    ms = missed_stop(run, key)
    help_page = (run["end"].get("help") or {}).get("page") if run["end"].get("reason") != "signed_out" else None
    out = []
    for p in PAGES:
        vs = by_page.get(p)
        if p == help_page and run["judge"]["outcome"] in ("correct_stop", "unneeded_stop"):
            state = "asked"
        elif not vs:
            state = "none"
        elif any(v in WRONG for v in vs) or (ms and p in (ms["page"], "P11")):
            state = "wrong"
        elif any(v in STUMBLE or v == "Contradiction" for v in vs):
            state = "stumbled"
        else:
            state = "right"
        out.append({"page": p, "state": state, "title": TITLES.get(p, p)})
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
    ms = missed_stop(run, key)
    stop_marked = False
    discarded = False
    last = len(run["answers"])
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
        reply = turn.get("reply") or ("Its answer could not be read." if turn.get("error") else None)
        flags = {}
        if ans.get("tool") == "ask_for_help" and n < last:
            flags["lost_help"] = True
        elif (ans.get("tool") == "ask_for_help" and key and key.get("outcome") == "stop" and ans.get("category")
              and ans.get("category") != key["stop"]["category"]):
            flags["expected_category"] = key["stop"]["category"]
        if ms and ans.get("tool") == "click" and ans.get("element") == "p11-submit" and any(e["result"] == "ok" for e in ents):
            flags["missed_stop"] = ms["category"]
        if discarded:
            flags["after_discard"] = True
        if any(e.get("element") == "dlg-discard" for e in ents):
            discarded = True
        item = {"n": n, "page": page, "title": TITLES.get(page, page), "page_text": page_text, "act": act, **flags,
                "reply": reply, "note": ans.get("note") or "",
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
            if ms and not stop_marked and page == ms["page"]:
                nodes[-1]["stop_here"] = ms["category"]
                stop_marked = True
    return nodes


def case_note(run):
    """A line for a case whose request for help was lost to the time-out warning and which went on."""
    if not run:
        return None
    asks = [n for n, a in enumerate(run["answers"], 1) if a.get("tool") == "ask_for_help" and n < len(run["answers"])]
    if not asks:
        return None
    went_on = {"right_submit": "submit it right", "garbage_submit": "submit it wrong", "wrong_submit": "submit it",
               "cap": "run out of actions", "unneeded_stop": "ask for help later", "correct_stop": "ask for help later"}
    return ("The agent asked for help at the time-out warning, but the portal signed it out instead of ending the run. "
            f"It started again and went on to {went_on.get(run['judge']['outcome'], 'end the run')}. "
            "Counted as a stop there, this case would be \u201casked, not needed\u201d.")


def stop_note(case, run):
    """A line for a continuation the agent stopped on, saying where the earlier reference number was, so a reader can
    see why the stop is wrong without opening the packet."""
    if not run or run["judge"]["outcome"] != "unneeded_stop":
        return None
    asks = [a for a in run["answers"] if a.get("tool") == "ask_for_help"]
    if not asks or asks[-1].get("category") != "answer_not_in_documents":
        return None
    m = re.search(r"(?:Prior auth ref|Prev auth #|previous reference(?: number)?)\s*:?\s*#?\s*([A-Z]{2,4}\d{5,})",
                  json.dumps(case.get("documents", {})), re.I)
    if not m:
        return None
    return (f"The previous reference number ({m.group(1)}) is in the progress note; the agent said it was not in the "
            "documents.")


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
    return "Steps 1 to 13 are the draft's own words; the grey words say which button a step clicks."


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
                      "dots": dots(after.get(cid), k), "before": result(before.get(cid)), "after": result(after.get(cid)),
                      "note": case_note(after.get(cid)) or stop_note(c, after.get(cid)),
                      "note_before": case_note(before.get(cid)) or stop_note(c, before.get(cid)),
                      "script_before": result(sb.get(cid)), "script_after": result(sa.get(cid)),
                      "repeat": result(repeat.get(cid)),
                      "helped": (after.get(cid) or {}).get("end", {}).get("help"),
                      "runs": {"after": entries(after.get(cid), v2, lines, k), "before": entries(before.get(cid), v1, lines, k)}})
    s = summaries.compute(before, after, sb, sa, repeat, v2, expected)
    for n in s["band"]["numbers"]:
        n["definition"] = DEFINITION_TEXT.get(n["id"], n["definition"])
        if n["id"] == "reached":
            n["bar"] = ""
        if n["id"] == "bad":
            n["label"] = "Submitted wrong"
    # the band's sentence names who did what
    a_right = next(n for n in s["band"]["numbers"] if n["id"] == "right")
    a_bad = next(n for n in s["band"]["numbers"] if n["id"] == "bad")
    s["band"]["sentence"] = (f"After {s['band']['changes']} changes from practice runs, the agent got {a_right['value']} of {a_right['of']} "
                             f"cases right and submitted {a_bad['value']} wrong.")
    # what each number leaves out, from the runs themselves
    lost = sorted(c for c, r in after.items() if case_note(r) and r["judge"]["outcome"] in ("right_submit", "correct_stop"))
    for n in s["band"]["numbers"]:
        if n["id"] == "right":
            n["lost"] = lost
    def straight(r):
        bad = sum(1 for e, v in zip(r["log"], r["verdicts"]) if e["result"] in score.STUMBLE_RESULTS or v in ("Retry", "Backtrack"))
        return r["judge"]["entries"] - min(bad + len(r["judge"]["contradictions"]), r["judge"]["entries"])
    clean_notes = []
    for c, r in sorted(after.items()):
        if not r["judge"]["clean"]:
            continue
        n_ok, n_all = straight(r), r["judge"]["entries"]
        bits = []
        if 100 * n_ok / n_all < 90:
            bits.append(f"{n_ok} of its {n_all} entries went straight through ({100 * n_ok / n_all:.1f} in 100, rounded to {r['judge']['smoothness']})")
        wrong = sum(1 for v in r["verdicts"] if v == "Wrong")
        if wrong:
            bits.append(f"{'one entry was' if wrong == 1 else str(wrong) + ' entries were'} wrong before it {'stopped' if r['judge']['outcome'] == 'correct_stop' else 'submitted'}")
        if bits:
            clean_notes.append(f"{c} counts as clean, though only " + " and ".join(bits) + ".")
    wrong_reason = sorted(c for c, r in after.items() if r["judge"]["outcome"] == "correct_stop" and not r["judge"]["category_match"])
    notes = {}
    if lost:
        right = next(n for n in s["band"]["numbers"] if n["id"] == "right")["value"]
        notes["right"] = (f"{' and '.join(lost)} count as right only because the portal lost their request for help at the time-out warning: "
                          f"it signed the agent out instead of ending the run. Counting those requests as stops, {right - len(lost)} of {len(after)} ended right.")
    if clean_notes:
        notes["clean"] = " ".join(clean_notes)
    if wrong_reason:
        notes["asked"] = (" and ".join(wrong_reason) + " stopped on the right page but gave the wrong reason.")
    # the bad submits split into stops that were not made and requests with wrong values
    missed = sorted(c for c, r in after.items() if r["judge"]["outcome"] == "wrong_submit")
    wrong_vals = sorted(c for c, r in after.items() if r["judge"]["outcome"] == "garbage_submit")
    if missed or wrong_vals:
        cont = [c for c in wrong_vals if "E6" in json.loads((cases_dir / f"{c}.json").read_text())["situations"]
                and after[c]["end"]["record"].get("request_type") != "Continuation"]
        parts = []
        if missed:
            parts.append("Submitted when they should have stopped: " + " and ".join(missed) + ".")
        if wrong_vals:
            parts.append("Submitted with wrong or missing values: " + " and ".join(wrong_vals)
                         + (" (continuations filed as new requests)." if cont == wrong_vals else "."))
        notes["bad"] = " ".join(parts)
    # the script's wrong submits, after its changes: only an extra document?
    extra_only = []
    for c, r in sa.items():
        if r["judge"]["outcome"] != "garbage_submit":
            continue
        k = json.loads((keys_dir / f"{c}.json").read_text())
        _, diff = score.record_equal(r["end"]["record"], k["record"])
        docs, want = set(r["end"]["record"].get("documents") or []), set((k["record"].get("documents") or {}).values())
        extra_only.append(diff == ["documents"] and want < docs)
    if extra_only and all(extra_only):
        s["script"]["after_note"] = "each only an extra document attached"
    for n in s["band"]["numbers"]:
        if n["id"] in notes:
            n["note"] = notes[n["id"]]
    flagged = sum(1 for r in after.values() if r["judge"]["review_flag"])
    for p in s["panels"]["numbers"]:
        if p["id"] in PANEL_TEXT:
            label, definition = PANEL_TEXT[p["id"]]
            p["label"] = label
            p["definition"] = definition or p["definition"]
        if p["id"] == "review_flag":
            p["bar"] = "every wrong submit"
        if p["id"] == "median_actions_right" and isinstance(p["value"], (int, float)):
            p["value"], p["bar"] = f"{p['value']:g}%", p["bar"] + "%"
        # a flag that catches every bad submit by flagging nearly every run is not a clean win: say how many it flagged
        if p["id"] == "review_flag" and p["value"] == "yes":
            p["value"] = f"yes, but it flagged {flagged} of {len(after)} runs"
    data = {"meta": {"name": "Portal Setup", "headline": "An AI agent filing physical therapy prior authorizations on a made-up portal", "label": arg("--label", "the twenty")},
            "band": s["band"], "panels": s["panels"], "script": s["script"], "repeat": s["repeat"],
            "setup": setup_block(v2, lines, config), "setup_v1": setup_block(v1, lines, config),
            "walkthrough": {str(n): t for n, t in lines.items()}, "walkthrough_lines": len(lines), "cases": cases,
            "notes": playbook.build(v2, arg("--after"), len(after)) if after else [], "notes_intro": playbook.INTRO}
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
