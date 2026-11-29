"""The key-reading agent: follows a case's expected entries exactly. It is a test of the portal, the expander and the
scorer (the join test), never a rival to the real agent."""
import expand_key
import portal as portal_mod


def run(case, key, cap=45):
    """Runs the case with actions taken from the key; returns (portal, answers)."""
    p = portal_mod.Portal(case)
    answers = []

    def act(a):
        a = dict(a)
        a.setdefault("step", "none")
        answers.append(a)
        p.act(a)

    stop = key.get("stop")
    for pid, items in expand_key.expected(key):
        if p.ended:
            break
        if stop and pid == stop["from"]:
            act({"tool": "ask_for_help", "category": stop["category"], "note": "key"})
            break
        fills = {}
        for it in items:
            if p.dialog and p.dialog.get("kind") == "timeout":
                act({"tool": "click", "element": "dlg-stay"})
            k = it["kind"]
            if k in ("fill",) and it["element"] not in ("p7-primary", "p7-other"):
                fills[it["element"]] = it["value"]
                continue
            if fills:
                act({"tool": "fill", "values": fills})
                fills = {}
                if p.dialog and p.dialog.get("kind") == "timeout":
                    act({"tool": "click", "element": "dlg-stay"})
            if k == "search":
                act({"tool": "fill", "values": {"p3-last-name": it["last_name"], "p3-dob": it["date_of_birth"]}})
            elif k == "sign_in":
                act({"tool": "sign_in"})
            elif k == "enter_code":
                act({"tool": "enter_code"})
            elif k == "fill":
                act({"tool": "fill", "values": {it["element"]: it["value"]}})
            elif k == "select":
                row = next(i for i, el in p.elements().items() if i.startswith("p3-select-") and it["member_id"] in el["label"])
                act({"tool": "click", "element": row})
            elif k == "upload":
                act({"tool": "upload", "document_id": it["document_id"], "document_type": it["document_type"]})
            elif k == "click":
                act({"tool": "click", "element": it["element"]})
            elif k == "finish":
                act({"tool": "finish", "reference_number": key.get("reference")})
        if fills:
            act({"tool": "fill", "values": fills})
    return p, answers


def end_state(p):
    return {"ended": p.ended, "help": p.help, "record": p.record, "reported": getattr(p, "reported", None), "actions": p.actions}
