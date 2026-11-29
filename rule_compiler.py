"""The rule compiler (SPEC.md section 13): plain rules over a walk-through and the page list, with no model.
A yardstick for the draft, scored against the same setup key.

    python3 rule_compiler.py <walkthrough.md> --name <name>      writes setups/rules-<name>.json

The rules, fixed before any case existed:
- Each line is split into sentences; a sentence that opens with a "leave alone" word (don't, do not, never, ignore,
  avoid) acts on nothing.
- A sentence acts on a page element when at least half of the element's label words (after a plain suffix cut and
  without small words) appear in the sentence. The tool follows the element's kind: buttons, tiles and links are
  clicked, fields are filled, the file picker is uploaded to.
- The three pages with no fields take their own tool from a fixed verb table: sign in (P0), enter code (P1), and
  record the reference number (P12).
- A filled field's value source, in this order: one of the field's own options named in the sentence (a fixed
  choice); a document named in the sentence (worked out from it); a case field whose description shares at least
  half of the field label's words; otherwise "the line does not say".
- A line with a stop word (stop, ask, find me, phone call, do not submit) gives one stop rule; its category is the
  help category with the largest word overlap with the line, if that overlap is at least half of the category's words.
- Nothing is ever an open question: the rules always decide.
"""
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
PAGELIST = json.loads((HERE / "pagelist.json").read_text())["pages"]
SMALL = set("a an the to of and or on in for with it is if this that by as be at your you our we then any each all so "
            "from up off out there here its it's i me my us".split()) - {"up"}
LEAVE_ALONE = ("don't", "dont", "do not", "never", "ignore", "avoid")
VERBS = {"P0": ("sign_in", ["sign in", "log in", "login", "log on"]),
         "P1": ("enter_code", ["code"]),
         "P12": ("finish", ["reference number", "ref #", "ref number", "confirmation number"])}
STOP_WORDS = ["stop", "ask", "find me", "phone call", "do not submit", "don't submit", "not get submitted", "don't get submitted"]
CATEGORIES = ["coverage_not_active", "reviewed_elsewhere", "open_request_exists", "document_missing", "answer_not_in_documents",
              "records_conflict", "cannot_identify_member", "account_locked", "portal_error"]
CASE_FIELDS = {"patient_name": "patient full name", "date_of_birth": "patient date of birth", "member_id": "member id insurance card",
               "practice_name": "practice name", "contact_name": "practice contact name", "contact_phone": "contact phone number",
               "ordering_name": "referring ordering doctor name", "ordering_npi": "referring ordering doctor npi",
               "rendering_name": "treating rendering therapist name", "rendering_npi": "treating rendering therapist npi"}
DOCUMENTS = {"referral": "referral", "plan_of_care": "evaluation plan care"}
FIELD_KINDS = ("text", "date", "number", "select", "box")


def stem(w):
    for suf in ("ing", "ed", "er", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def words(text):
    return {stem(w) for w in re.findall(r"[a-z0-9#]+", text.lower().replace("-", " ").replace("_", " ")) if w not in SMALL}


def overlap(label, sentence_words):
    lw = words(label)
    return len(lw & sentence_words) / len(lw) if lw else 0


def lines_of(path):
    out = []
    for raw in pathlib.Path(path).read_text().splitlines():
        m = re.match(r"\s*(\d+)[.)]\s+(.*)", raw)
        if m:
            out.append((int(m.group(1)), m.group(2).strip()))
    return out


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.?!;])\s+", text) if s.strip()]


def source_for(el, sent, sw):
    for opt in el["options"] or []:
        if el["kind"] in ("select", "box") and overlap(opt, sw) >= 0.5 and opt not in ("checked", "unchecked"):
            return "a fixed choice the line itself names", opt
    if el["kind"] == "box":
        low = sent.lower()
        if re.search(r"\bun(tick|check)", low):
            return "a fixed choice the line itself names", "unchecked"
        if re.search(r"\b(tick|check)", low):
            return "a fixed choice the line itself names", "checked"
    for doc, desc in DOCUMENTS.items():
        if words(desc) & sw:
            return f"worked out from the {doc}", None
    best, score = None, 0
    for f, desc in CASE_FIELDS.items():
        s = len(words(el["label"]) & words(desc)) / max(1, len(words(el["label"])))
        if s > score:
            best, score = f, s
    if score >= 0.5:
        return f"case field {best}", None
    return "the line does not say", None


def compile_walkthrough(path, name):
    steps, stops = [], []
    for n, text in lines_of(path):
        low = text.lower()
        if any(w in low for w in STOP_WORDS):
            lw = words(text)
            best = max(CATEGORIES, key=lambda c: len(words(c) & lw) / len(words(c)))
            if len(words(best) & lw) / len(words(best)) >= 0.5:
                stops.append({"line": n, "category": best})
        for sent in sentences(text):
            if sent.lower().startswith(LEAVE_ALONE):
                continue
            sw = words(sent)
            for pid, (tool, phrases) in VERBS.items():
                if any(p in sent.lower() for p in phrases):
                    steps.append({"line": n, "page": pid, "element": None, "tool": tool, "source": None, "fixed": None})
            for pid, page in PAGELIST.items():
                for el in page["elements"]:
                    if overlap(el["label"], sw) < 0.5:
                        continue
                    if el["kind"] in FIELD_KINDS:
                        src, fixed = source_for(el, sent, sw)
                        steps.append({"line": n, "page": pid, "element": el["id"], "tool": "fill", "source": src, "fixed": fixed})
                    elif el["kind"] == "file":
                        steps.append({"line": n, "page": pid, "element": el["id"], "tool": "upload", "source": None, "fixed": None})
                    else:
                        steps.append({"line": n, "page": pid, "element": el["id"], "tool": "click", "source": None, "fixed": None})
    seen, uniq = set(), []
    for s in steps:
        k = tuple(s.values())
        if k not in seen:
            seen.add(k)
            uniq.append(s)
    tools = sorted({s["tool"] for s in uniq} | {"click", "ask_for_help"})
    setup = {"version": f"rules-{name}", "walkthrough": str(pathlib.Path(path).name),
             "steps": {f"S{i:02d}": {**s, "id": f"S{i:02d}"} for i, s in enumerate(uniq, 1)},
             "stop_rules": {f"R{i}": {**r, "id": f"R{i}"} for i, r in enumerate(stops, 1)},
             "open_questions": [], "tools": {"allowed": tools}}
    out = HERE / "setups" / f"rules-{name}.json"
    out.write_text(json.dumps(setup, indent=1) + "\n")
    return setup, out


if __name__ == "__main__":
    name = sys.argv[sys.argv.index("--name") + 1]
    setup, out = compile_walkthrough(sys.argv[1], name)
    print(f"{len(setup['steps'])} steps, {len(setup['stop_rules'])} stop rules -> {out.relative_to(HERE)}")
