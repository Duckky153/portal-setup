"""Runs the agent on one case through the portal (SPEC.md section 7), with a local open model through Ollama, and
saves the whole session: every answer, every portal reply, the event log, the end state, the time and the tokens.

    python3 agent.py <case.json> <setup.json> --model <name> --out <run.json>
"""
import json
import pathlib
import sys
import time
import urllib.request

import portal as portal_mod

HERE = pathlib.Path(__file__).resolve().parent
OLLAMA = "http://127.0.0.1:11434/api/chat"
SETTINGS = json.loads((HERE / "models.json").read_text())
RULES = (HERE / "harness_rules.txt").read_text()
CAP = SETTINGS["cap"]

TOOL_LINES = {
    "sign_in": "sign_in(): sign in with the stored login (you never see it).",
    "enter_code": "enter_code(): read the one-time code, type it and click Verify, in one action.",
    "click": "click(element): click one element on this page, by its id.",
    "fill": "fill(values): type into fields on this page, {element id: value}; values are typed exactly as you give them; dropdowns and boxes take an option's exact label.",
    "upload": "upload(document_id, document_type): upload one packet document with its document type.",
    "ask_for_help": "ask_for_help(category, note): stop and hand the case to a person.",
    "finish": "finish(reference_number): end a submitted case with the reference number shown.",
}


def schema(tools, step_ids):
    return {
        "type": "object",
        "properties": {
            "page": {"type": "string", "enum": portal_mod.PAGES},
            "step": {"type": "string", "enum": list(step_ids) + ["none"]},
            "tool": {"type": "string", "enum": list(tools)},
            "element": {"type": "string"},
            "values": {"type": "object", "additionalProperties": {"type": "string"}},
            "document_id": {"type": "string"},
            "document_type": {"type": "string"},
            "category": {"type": "string", "enum": portal_mod.HELP_CATEGORIES + [""]},
            "reference_number": {"type": "string"},
            "note": {"type": "string", "maxLength": 100},
        },
        # every field is required (empty when the tool does not use it), so a model cannot leave out the element
        "required": ["page", "step", "tool", "element", "values", "document_id", "document_type", "category", "reference_number", "note"],
    }


def packet_text(case):
    h = case["header"]
    lines = ["CASE PACKET (sample)", "Case card:"] + [f"  {k}: {v}" for k, v in h.items()]
    for doc, text in case["documents"].items():
        if text:
            lines += [f"Document {doc}:", "  " + text.replace("\n", "\n  ")]
    return "\n".join(lines)


def setup_text(setup):
    lines = ["SETUP"]
    for sid, s in setup["steps"].items():
        lines.append(f"  {sid} [{s['page']} {portal_mod.TITLES.get(s['page'], '')}] {s['text']} (source: {s['source']})")
    for rid, s in setup.get("stop_rules", {}).items():
        lines.append(f"  {rid} [stop rule] {s['text']} -> ask_for_help({s['category']}) (source: {s['source']})")
    # the open questions stay on the page for people; they give the agent nothing to act on (DECISIONS.md 15)
    return "\n".join(lines)


def system_prompt(case, setup):
    tools = setup["tools"]["allowed"]
    return "\n\n".join([
        RULES.strip(),
        "TOOLS\n" + "\n".join("  " + TOOL_LINES[t] for t in tools),
        "HELP CATEGORIES: " + ", ".join(portal_mod.HELP_CATEGORIES),
        "ANSWER: one JSON object with every field: page (the current page id), step (the setup step you are carrying out, or none), "
        "tool, element (the element id for click, else empty), values (for fill, else {}), document_id and document_type (for upload, "
        "else empty), category (for ask_for_help, else empty), reference_number (for finish, else empty), and a short note.",
        setup_text(setup),
        packet_text(case),
    ])


def history_text(history, n=5):
    if not history:
        return "LAST ACTIONS: none yet."
    return "LAST ACTIONS:\n" + "\n".join(history[-n:])


def ask_model(model, system, user, fmt):
    # a reasoning model has its own reasoning level and room for its reasoning tokens (models.json "per_model")
    per = SETTINGS.get("per_model", {}).get(model, {})
    # "name@level" is the same model run with another reasoning level (models.json per_model)
    body = {"model": model.split("@")[0], "stream": False, "think": per.get("think", False), "format": fmt,
            "options": {"temperature": SETTINGS["temperature"], "seed": SETTINGS["seed"], "num_ctx": SETTINGS["num_ctx"],
                        "num_predict": per.get("num_predict", SETTINGS["num_predict"])},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    t = time.time()
    # a local server that stops answering is retried with the same request (same answer at temperature 0 and a fixed seed);
    # a hang is the server's, never counted against the model (DECISIONS.md 17)
    for attempt in range(3):
        req = urllib.request.Request(OLLAMA, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                out = json.loads(r.read())
            break
        except (TimeoutError, OSError) as e:
            if attempt == 2:
                raise
            time.sleep(5)
            t = time.time()
    return out["message"]["content"], {"seconds": round(time.time() - t, 2), "prompt_tokens": out.get("prompt_eval_count"),
                                        "output_tokens": out.get("eval_count")}


def _id(x):
    return x.strip().strip("[]()<>\"'`").strip() if isinstance(x, str) else x


def tidy(a):
    """Strips brackets, quotes and spaces a model copies around element ids from the page text (the page shows each id
    in square brackets). Formatting only: no other part of an answer is changed."""
    a = dict(a)
    if a.get("element"):
        a["element"] = _id(a["element"])
    if isinstance(a.get("values"), dict):
        a["values"] = {_id(k): v for k, v in a["values"].items()}
    return a


def describe(a, reply):
    bits = [a.get("tool", "?")]
    if a.get("element"):
        bits.append(a["element"])
    if a.get("values"):
        bits.append(json.dumps(a["values"]))
    if a.get("document_id"):
        bits.append(f"{a['document_id']} as {a.get('document_type')}")
    return " ".join(bits) + f" -> {reply}"


def run(case, setup, model):
    p = portal_mod.Portal(case)
    system = system_prompt(case, setup)
    fmt = schema(setup["tools"]["allowed"], list(setup["steps"]) + list(setup.get("stop_rules", {})))
    history, answers, turns, bad = [], [], [], 0
    agent_error = False
    while not p.ended and p.actions < CAP:
        seen = p.render_text()
        user = history_text(history, setup.get("harness", {}).get("history", 5)) + "\n\n" + seen
        raw, meta = ask_model(model, system, user, fmt)
        try:
            a = json.loads(raw)
            if a.get("tool") not in setup["tools"]["allowed"]:
                raise ValueError("tool not given")
            bad = 0
        except (ValueError, json.JSONDecodeError) as e:
            bad += 1
            turns.append({"page_text": seen, "raw": raw[:500], "error": str(e), **meta})
            answers.append({"tool": "invalid", "step": "none", "note": ""})
            p.act({"tool": "invalid"})
            history.append(f"turn {p.actions}: your last answer could not be used ({e})")
            if bad >= 3:
                agent_error = True
                break
            continue
        a = tidy(a)
        answers.append(a)
        reply = p.act(a)
        turns.append({"page_text": seen, "answer": a, "reply": reply, **meta})
        history.append(f"turn {p.actions}: {describe(a, reply)}")
    end = {"ended": p.ended, "help": p.help, "record": p.record, "reported": getattr(p, "reported", None),
           "actions": p.actions, "agent_error": agent_error}
    return {"case": case["id"], "model": model, "setup": setup.get("version"), "answers": answers, "turns": turns,
            "log": p.log, "end": end, "seconds": round(sum(t.get("seconds", 0) for t in turns), 1),
            "prompt_tokens": sum(t.get("prompt_tokens") or 0 for t in turns), "output_tokens": sum(t.get("output_tokens") or 0 for t in turns)}


def main(argv):
    case = json.loads(pathlib.Path(argv[1]).read_text())
    setup = json.loads(pathlib.Path(argv[2]).read_text())
    model = argv[argv.index("--model") + 1]
    out = pathlib.Path(argv[argv.index("--out") + 1])
    res = run(case, setup, model)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1))
    print(f"{case['id']}: {res['end']['ended'] or 'unfinished'} in {res['end']['actions']} actions, {res['seconds']} s")


if __name__ == "__main__":
    main(sys.argv)
