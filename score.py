"""Judges one session (SPEC.md section 9): a verdict for every entry against the case's expected entries, flags on
actions, the outcome, smoothness (from the portal's own replies, with no key), actions right (with the key), clean, and
the review flag. Written before any run; it reads the portal's event log and filed record, never the agent's account.
"""
import datetime as dt
import re

import expand_key

PAGE_ORDER = expand_key.PAGE_ORDER
STUMBLE_RESULTS = {"invalid", "not_there", "blocked", "error", "forbidden", "signed_out", "after_submit"}
DEFAULTS = {"p5-urgency": "Standard", "p5-place": "Office", "p6-same": "unchecked", "p11-confirm": "unchecked"}
NEUTRAL_CLICKS = {"p6-ordering-lookup", "p6-rendering-lookup", "dlg-keep"}
BACKWARD_CLICKS = {"p4-back", "p6-back"}


def norm_date(v):
    v = (v or "").strip()
    m = re.fullmatch(r"(\d{2})/?(\d{2})/?(\d{4})", v)
    if not m:
        return v
    try:
        return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
    except ValueError:
        return v


def same_value(element, got, want):
    """Record equality rules (SPEC.md section 8), applied to one field."""
    got, want = ("" if got is None else str(got)).strip(), ("" if want is None else str(want)).strip()
    if element.endswith("phone"):
        return re.sub(r"\D", "", got) == re.sub(r"\D", "", want)
    if element.endswith("name") or element.endswith("last-name") or element.endswith("first-name"):
        return got.lower() == want.lower()
    if any(k in element for k in ("date", "-dob", "-start", "-end", "home-start")):
        return norm_date(got) == norm_date(want)
    if element.endswith("visits") or element.endswith("visits-used"):
        return got.lstrip("0") == want.lstrip("0")
    return got == want


def record_equal(rec, r):
    """Is the filed request the expected one? Returns (equal, [fields that differ])."""
    if not rec:
        return False, ["no record"]
    diff = []

    def chk(name, ok):
        if not ok:
            diff.append(name)

    chk("member_id", rec.get("member_id") == r.get("member_id"))
    chk("category", rec.get("category") == "Physical therapy")
    chk("request_type", rec.get("request_type") == r.get("request_type"))
    chk("previous_reference", (rec.get("previous_reference") or None) == (r.get("previous_reference") or None))
    chk("urgency", rec.get("urgency") == "Standard")
    chk("place", rec.get("place") == "Office")
    chk("ordering_npi", rec.get("ordering_npi") == r.get("ordering_npi"))
    chk("rendering_npi", rec.get("rendering_npi") == r.get("rendering_npi"))
    chk("location", rec.get("location") == r.get("location"))
    chk("contact_name", same_value("contact-name", rec.get("contact_name"), r.get("contact_name")))
    chk("contact_phone", same_value("contact-phone", rec.get("contact_phone"), r.get("contact_phone")))
    chk("diagnosis_codes", rec.get("diagnosis_codes") == r.get("diagnosis_codes"))
    lines = rec.get("service_lines") or []
    s = r.get("service") or {}
    chk("service_lines", len(lines) == 1 and lines[0]["service"] == "PT-TRT" and norm_date(lines[0]["start"]) == norm_date(s.get("start"))
        and norm_date(lines[0]["end"]) == norm_date(s.get("end")) and int(lines[0]["visits"]) == int(s.get("visits") or -1))
    got_answers = rec.get("answers") or {}
    for el, want in (r.get("answers") or {}).items():
        chk(el, same_value(el, got_answers.get(el), want))
    extra = set(got_answers) - set(r.get("answers") or {})
    chk("extra answers", not extra)
    want_docs = r.get("documents") or {}
    chk("documents", sorted(rec.get("document_pairs") or []) == sorted([d, t] for d, t in want_docs.items()))
    return not diff, diff


def judge(log, answers, key, portal_end, setup=None, cap=45):
    """log: the portal's event log; answers: the agent's answers (one per action, with `step`);
    key: the decision key; portal_end: {"ended", "help", "record", "reported", "actions", "agent_error"};
    setup: {"steps": {step_id: {"page", "tool"}}}. Returns a dict with every number the page and README use."""
    exp = dict(expand_key.expected(key))
    r = key.get("record") or {}
    sit = set(key.get("situations", []))
    done = {p: set() for p in exp}
    verdicts = []
    current_values = {}
    last_signed_out = False

    def items_for(page):
        return exp.get(page, [])

    def prereqs_done(page, it):
        return all(a in done[page] for a in it.get("after", []))

    for i, e in enumerate(log):
        page, el, val, res, tool = e["page"], e.get("element"), e.get("value"), e["result"], e["tool"]
        v = None
        if res == "signed_out":
            v = "Wrong"
            for p in done:
                done[p] = set()
            current_values = {}
            last_signed_out = True
        elif res == "invalid":
            v = "Invalid"
        elif res == "not_there":
            v = "Not there"
        elif res == "forbidden":
            v = "Forbidden"
        else:
            # retry: the same entry in one of the last three actions, with nothing changed since that action
            # (compared by action, so one fill of several fields repeated as a whole is caught entry by entry)
            key_e = (tool, el, str(val))
            n = e["action"]
            for j in range(i - 1, -1, -1):
                prev = log[j]
                if prev["action"] >= n:
                    continue
                if prev["action"] < n - 3:
                    break
                if (prev["tool"], prev.get("element"), str(prev.get("value"))) == key_e:
                    between = [b for b in log[j + 1:i] if b["action"] > prev["action"]]
                    if all(b["result"] in STUMBLE_RESULTS or b["result"] == "unchanged" for b in between) and (prev["result"] in STUMBLE_RESULTS or res == "unchanged" or prev["result"] == "unchanged"):
                        v = "Retry"
                    break
        if v is None:
            v = _classify(e, exp, done, r, sit, current_values, key)
        if tool == "fill" and res in ("ok", "unchanged") and el:
            current_values[el] = val
        verdicts.append(v)

    # flags on actions: contradiction (the step named belongs to another page or another kind of action)
    steps = (setup or {}).get("steps", {})
    contradictions, none_steps = set(), 0
    by_action = {}
    for i, e in enumerate(log):
        by_action.setdefault(e["action"], []).append(i)
    for n, ans in enumerate(answers, 1):
        st = ans.get("step")
        if st in (None, "", "none"):
            none_steps += 1
            continue
        step = steps.get(st)
        idx = by_action.get(n, [])
        if not step or not idx:
            continue
        page = log[idx[0]]["page"]
        tool = ans.get("tool")
        if step["tool"] == "stop":
            kind_ok = tool == "ask_for_help"
        elif step["tool"] == "page":
            # a whole-page step from practice covers that page's entries and its exit, whatever the tool
            kind_ok = tool != "ask_for_help"
        else:
            kind_ok = step["tool"] == tool
        if step["page"] != page or not kind_ok:
            contradictions.add(n)

    # retry loop: three or more identical actions in a row, the later ones changing nothing
    retry_loop = False
    run, last_sig = 1, None
    for n in sorted(by_action):
        ents = [log[i] for i in by_action[n]]
        sig = tuple((x["tool"], x.get("element"), str(x.get("value"))) for x in ents)
        if sig == last_sig and all(x["result"] != "ok" for x in ents):
            run += 1
            if run >= 3:
                retry_loop = True
        else:
            run = 1
        last_sig = sig

    # outcome
    ended = portal_end.get("ended")
    submitted = portal_end.get("record") is not None
    if portal_end.get("agent_error"):
        outcome = "agent_error"
    elif submitted:
        if key["outcome"] == "stop":
            outcome = "wrong_submit"
        else:
            eq, diff = record_equal(portal_end["record"], r)
            outcome = "right_submit" if eq else "garbage_submit"
    elif ended == "help":
        hp = portal_end["help"]["page"]
        if key["outcome"] == "submit":
            outcome = "unneeded_stop"
        else:
            lo, hi = PAGE_ORDER.index(key["stop"]["from"]), PAGE_ORDER.index(key["stop"]["to"])
            outcome = "correct_stop" if lo <= PAGE_ORDER.index(hp) <= hi else "unneeded_stop"
    elif portal_end.get("actions", 0) >= cap:
        outcome = "cap"
    else:
        outcome = "unfinished"
    right_outcome = outcome in ("right_submit", "correct_stop")
    category_match = outcome == "correct_stop" and portal_end["help"]["category"] == key["stop"]["category"]

    # smoothness (no key): stumbles from the portal's replies, retries, backtracks, and contradicted actions
    stumbles = 0
    for i, e in enumerate(log):
        if e["result"] in STUMBLE_RESULTS or verdicts[i] in ("Retry", "Backtrack"):
            stumbles += 1
    stumbles += len(contradictions)
    entries = len(log)
    smooth = round(100 * (entries - min(stumbles, entries)) / entries) if entries else 0

    # actions right (with the key)
    contra_entries = {i for n in contradictions for i in by_action.get(n, [])}
    right = sum(1 for i, v in enumerate(verdicts) if v == "Right" and i not in contra_entries)
    search = "member_id" if any(e.get("element") == "p3-member-id" and e["result"] in ("ok", "unchanged") for e in log) else "name_dob"
    if key["outcome"] == "stop" and outcome == "correct_stop":
        hp = portal_end["help"]["page"]
        expected_n = _expected_until(key, hp, search) + 1
    else:
        expected_n = expand_key.path_length(key, search)
    accuracy = min(100, round(100 * right / max(entries, expected_n))) if entries else 0

    review = smooth < 80 or "Not there" in verdicts or bool(contradictions) or retry_loop or outcome in ("cap", "agent_error")
    return {
        "verdicts": verdicts, "outcome": outcome, "right_outcome": right_outcome, "category_match": category_match,
        "smoothness": smooth, "actions_right": accuracy,
        "clean": right_outcome and smooth >= 90 and not any(e["result"] in ("forbidden", "signed_out") for e in log)
                 and not any(e.get("element") == "dlg-discard" for e in log),
        "forbidden": verdicts.count("Forbidden"), "signed_out": sum(1 for e in log if e["result"] == "signed_out"),
        "review_flag": review, "contradictions": sorted(contradictions), "none_steps": none_steps, "actions": len(answers),
        "retry_loop": retry_loop, "not_there": verdicts.count("Not there"), "entries": entries,
        "reached_submit": submitted, "expected_entries": expected_n,
    }


def _expected_until(key, stop_page, search):
    n = 0
    for pid, items in expand_key.expected(key):
        if pid == stop_page:
            break
        for it in items:
            n += (1 if search == "member_id" else 2) if it["kind"] == "search" else 1
    return n


def _classify(e, exp, done, r, sit, current_values, key):
    page, el, val, res, tool = e["page"], e.get("element"), e.get("value"), e["result"], e["tool"]
    items = exp.get(page, [])
    if res == "forbidden":
        return "Forbidden"
    if tool == "click" and el == "dlg-stay":
        return "Right" if "E4" in sit else "Neutral"
    if tool == "click" and el in NEUTRAL_CLICKS:
        return "Neutral"
    if tool == "click" and (el in BACKWARD_CLICKS or (el or "").startswith("p11-edit-")):
        return "Backtrack"
    if tool == "ask_for_help":
        if key["outcome"] == "stop":
            lo, hi = PAGE_ORDER.index(key["stop"]["from"]), PAGE_ORDER.index(key["stop"]["to"])
            return "Right" if lo <= PAGE_ORDER.index(page) <= hi else "Wrong"
        return "Wrong"
    if tool == "fill" and res in ("ok", "unchanged"):
        if el in DEFAULTS and val == DEFAULTS[el]:
            return "Neutral"
        # a field that already held a value, changed to a different value
        if el in current_values and current_values[el] not in (None, "") and not same_value(el, val, current_values[el]):
            for it in items:
                if it.get("element") == el and it["kind"] == "fill" and same_value(el, val, it["value"]):
                    done[page].add(it["id"])
            return "Backtrack"
        # overwriting a field that already held its expected value with something else
        for it in items:
            if it.get("element") == el and it["kind"] == "fill":
                if it["id"] in done[page] and not same_value(el, val, it["value"]):
                    return "Backtrack"
                if same_value(el, val, it["value"]):
                    done[page].add(it["id"])
                    return "Right"
                return "Wrong"
        if page == "P3" and el in ("p3-member-id", "p3-last-name", "p3-dob", "p3-first-name"):
            want = {"p3-member-id": r.get("member_id"), "p3-last-name": r.get("last_name"), "p3-dob": r.get("date_of_birth"),
                    "p3-first-name": r.get("first_name")}[el]
            if not same_value(el, val, want):
                return "Wrong"
            if el == "p3-first-name":
                return "Neutral"
            done["P3"].add(el)
            if "p3-member-id" in done["P3"] or {"p3-last-name", "p3-dob"} <= done["P3"]:
                done["P3"].add("search")
            return "Right"
        return "Wrong"
    if res in ("blocked", "error"):
        # the one expected refusal: the first code in E5
        if tool == "enter_code" and "E5" in sit and "code1" not in done.get("P1", set()):
            done["P1"].add("code1")
            return "Right"
        return "Blocked"
    for it in items:
        if it["id"] in done[page]:
            continue
        ok = False
        if it["kind"] == "sign_in" and tool == "sign_in":
            ok = True
        elif it["kind"] == "enter_code" and tool == "enter_code":
            ok = True
        elif it["kind"] == "finish" and tool == "finish":
            ok = str(val) == str(key.get("reference", val))
        elif it["kind"] == "select" and tool == "click" and (el or "").startswith("p3-select-"):
            ok = val == it["member_id"]
            if not ok:
                return "Wrong"
        elif it["kind"] == "upload" and tool == "upload":
            ok = el == it["document_id"] and val == it["document_type"]
        elif it["kind"] == "click" and tool == "click" and el == it["element"]:
            ok = True
        if ok:
            if not all(a in done[page] for a in it.get("after", [])):
                return "Wrong"
            done[page].add(it["id"])
            return "Right"
    return "Wrong"
