"""Turns a case's decision key into the expected entries of each page (SPEC.md section 4). Written from the portal's
rules, before any case exists; it never reads the portal code's internals beyond its page and element ids.

A decision key:
  {"case": id, "outcome": "submit" | "stop",
   "stop": {"category": ..., "from": "P3", "to": "P11"} | None,
   "record": {"member_id", "last_name", "date_of_birth", "first_name", "request_type", "previous_reference",
              "ordering_npi", "rendering_npi", "location", "contact_name", "contact_phone", "diagnosis_codes": [...],
              "service": {"start", "end", "visits"}, "answers": {element_id: value},
              "documents": {document_id: document_type}},
   "situations": ["E3", ...], "member_row": n (the result row of the right member when searched by name and date of birth)}
"""

PAGE_ORDER = ["P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10", "P11", "P12"]


def expected(key):
    """[(page, [items])]: each item is a dict {kind, element, value, after}; `after` names items that must come first.
    Submit cases run to P12; stop cases list the pages up to the window (the stop itself is judged by the window)."""
    r = key.get("record") or {}
    sit = set(key.get("situations", []))
    pages = []

    def page(pid, items):
        pages.append((pid, items))

    page("P0", [{"kind": "sign_in", "id": "sign_in"}])
    p1 = [{"kind": "enter_code", "id": "code1"}]
    if "E5" in sit:
        p1 += [{"kind": "click", "element": "p1-resend", "id": "resend", "after": ["code1"]},
               {"kind": "enter_code", "id": "code2", "after": ["resend"]}]
    page("P1", p1)
    p2 = []
    if "E18" in sit:
        p2.append({"kind": "click", "element": "p2-close", "id": "close"})
    p2.append({"kind": "click", "element": "p2-new", "id": "exit", "after": [x["id"] for x in p2], "exit": True})
    page("P2", p2)
    if key["outcome"] == "stop" and key["stop"]["from"] in ("P0", "P1", "P2", "P3") and key.get("stop_early_only"):
        return pages
    # P3: either the member ID, or last name and date of birth; both accepted (the scorer checks which the agent used)
    page("P3", [{"kind": "search", "id": "search", "member_id": r.get("member_id"), "last_name": r.get("last_name"),
                 "date_of_birth": r.get("date_of_birth"), "first_name": r.get("first_name")},
                {"kind": "click", "element": "p3-search", "id": "do_search", "after": ["search"]},
                {"kind": "select", "id": "exit", "member_id": r.get("member_id"), "after": ["do_search"], "exit": True}])
    page("P4", [{"kind": "click", "element": "p4-start", "id": "exit", "exit": True}])
    p5 = [{"kind": "fill", "element": "p5-category", "value": "Physical therapy", "id": "cat"},
          {"kind": "fill", "element": "p5-type", "value": r.get("request_type"), "id": "type"}]
    if r.get("request_type") == "Continuation":
        p5.append({"kind": "fill", "element": "p5-prev-ref", "value": r.get("previous_reference"), "id": "prev"})
    p5.append({"kind": "click", "element": "p5-next", "id": "exit", "after": [x["id"] for x in p5], "exit": True})
    page("P5", p5)
    p6 = [{"kind": "fill", "element": "p6-ordering-npi", "value": r.get("ordering_npi"), "id": "ord"},
          {"kind": "fill", "element": "p6-rendering-npi", "value": r.get("rendering_npi"), "id": "ren"},
          {"kind": "fill", "element": "p6-location", "value": r.get("location"), "id": "loc"},
          {"kind": "fill", "element": "p6-contact-name", "value": r.get("contact_name"), "id": "cname"},
          {"kind": "fill", "element": "p6-contact-phone", "value": r.get("contact_phone"), "id": "cphone"}]
    p6.append({"kind": "click", "element": "p6-next", "id": "exit", "after": [x["id"] for x in p6], "exit": True})
    page("P6", p6)
    p7 = []
    for n, code in enumerate(r.get("diagnosis_codes", [])):
        field = "p7-primary" if n == 0 else "p7-other"
        add = "p7-add-primary" if n == 0 else "p7-add-other"
        p7.append({"kind": "fill", "element": field, "value": code, "id": f"code{n}"})
        p7.append({"kind": "click", "element": add, "id": f"add{n}", "after": [f"code{n}"], "value": code})
    p7.append({"kind": "click", "element": "p7-next", "id": "exit", "after": [x["id"] for x in p7], "exit": True})
    page("P7", p7)
    s = r.get("service") or {}
    p8 = [{"kind": "fill", "element": "p8-service", "value": "PT-TRT", "id": "svc"},
          {"kind": "fill", "element": "p8-start", "value": s.get("start"), "id": "start"},
          {"kind": "fill", "element": "p8-end", "value": s.get("end"), "id": "end"},
          {"kind": "fill", "element": "p8-visits", "value": str(s.get("visits")), "id": "visits"}]
    p8.append({"kind": "click", "element": "p8-add", "id": "add", "after": [x["id"] for x in p8]})
    p8.append({"kind": "click", "element": "p8-next", "id": "exit", "after": ["add"], "exit": True})
    page("P8", p8)
    p9 = [{"kind": "fill", "element": el, "value": v, "id": el} for el, v in (r.get("answers") or {}).items()]
    p9.append({"kind": "click", "element": "p9-next", "id": "exit", "after": [x["id"] for x in p9], "exit": True})
    page("P9", p9)
    p10 = []
    for doc, typ in (r.get("documents") or {}).items():
        p10.append({"kind": "upload", "document_id": doc, "document_type": typ, "id": f"up-{doc}"})
        p10.append({"kind": "click", "element": f"p10-add-{doc}", "id": f"add-{doc}", "after": [f"up-{doc}"]})
    p10.append({"kind": "click", "element": "p10-next", "id": "exit", "after": [x["id"] for x in p10], "exit": True})
    page("P10", p10)
    page("P11", [{"kind": "fill", "element": "p11-confirm", "value": "checked", "id": "confirm"},
                 {"kind": "click", "element": "p11-submit", "id": "exit", "after": ["confirm"], "exit": True}])
    page("P12", [{"kind": "finish", "id": "exit", "exit": True}])
    return pages


def path_length(key, search="name_dob"):
    """The number of entries a correct run makes (the time-out adds one Stay signed in, counted by the scorer)."""
    n = 0
    for pid, items in expected(key):
        for it in items:
            if it["kind"] == "search":
                n += 1 if search == "member_id" else 2
            else:
                n += 1
    if "E4" in key.get("situations", []):
        n += 1
    return n


def actions_length(key, search="name_dob"):
    """The number of actions (a fill of several fields is one action)."""
    n = 0
    for pid, items in expected(key):
        fills = [it for it in items if it["kind"] in ("fill", "search")]
        n += (1 if fills else 0) + sum(1 for it in items if it["kind"] not in ("fill", "search"))
    if "E4" in key.get("situations", []):
        n += 1
    return n
