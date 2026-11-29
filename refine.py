"""The refinement round's code (SPEC.md section 12): groups the winner's practice failures, checks each proposed change
against the practice run it comes from, and writes setup-v2.json from setup-v1.json and the changes that pass.

    python3 refine.py groups runs/practice1/<config>                  ranked failure groups
    python3 refine.py check runs/practice1/<config> <changes.json>     evidence check on each change
    python3 refine.py apply setups/setup-v1.json <changes.json> --out setups/setup-v2.json

Rules fixed before any practice run:
- A failure is an entry judged Wrong, Retry, Blocked, Backtrack, Forbidden, Not there or Invalid; an action flagged
  Contradiction; or a run whose outcome is a wrong submit, garbage submit, unneeded stop, cap or agent error (placed
  on the page the run ended on).
- Groups are (page, kind), with Not there and Contradiction one kind and Blocked and Backtrack one kind.
- A group's size is the number of practice cases it appears in (so one long loop counts once), then its number of
  entries. Ranked by size, then severity, then page order.
- A change names its group, the practice case and the action it comes from. Every label, message or value it uses is
  written in «guillemets», and each must appear in that case's own page texts or portal replies in the run.
- At most three changes, one per group, taken from the top; a change that fails the check is dropped and the next group
  is taken. Kinds: one step, one stop rule, one tool given or taken away, one harness setting. Never the model.
"""
import json
import pathlib
import re
import sys

PAGE_ORDER = ["P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10", "P11", "P12"]
SEVERITY = ["wrong_submit", "garbage_submit", "Forbidden", "Not there or Contradiction", "Wrong", "Retry",
            "Blocked or Backtrack", "unneeded_stop", "cap", "agent_error", "Invalid"]
KIND = {"Wrong": "Wrong", "Retry": "Retry", "Blocked": "Blocked or Backtrack", "Backtrack": "Blocked or Backtrack",
        "Forbidden": "Forbidden", "Not there": "Not there or Contradiction", "Invalid": "Invalid"}
BAD_OUTCOMES = ("wrong_submit", "garbage_submit", "unneeded_stop", "cap", "agent_error")
HARNESS_SETTINGS = {"history": int}


def load_runs(folder):
    return {f.stem: json.loads(f.read_text()) for f in sorted(pathlib.Path(folder).glob("[PS][0-9][0-9].json"))}


def groups(folder):
    g = {}

    def add(page, kind, case, action, entry=None):
        k = (page, kind)
        x = g.setdefault(k, {"page": page, "kind": kind, "cases": set(), "entries": 0, "examples": []})
        x["cases"].add(case)
        x["entries"] += 1
        if len(x["examples"]) < 6:
            x["examples"].append({"case": case, "action": action, "entry": entry})

    for case, r in load_runs(folder).items():
        log, verdicts, j = r["log"], r["verdicts"], r["judge"]
        for e, v in zip(log, verdicts):
            if v in KIND:
                add(e["page"], KIND[v], case, e["action"], e["entry"])
        first = {}
        for e in log:
            first.setdefault(e["action"], e)
        for n in j["contradictions"]:
            if n in first:
                add(first[n]["page"], "Not there or Contradiction", case, n)
        if j["outcome"] in BAD_OUTCOMES:
            last = log[-1]["page_after"] if log else "P0"
            add(last, j["outcome"], case, log[-1]["action"] if log else 0)
    out = sorted(g.values(), key=lambda x: (-len(x["cases"]), -x["entries"], SEVERITY.index(x["kind"]), PAGE_ORDER.index(x["page"])))
    for i, x in enumerate(out, 1):
        x["rank"] = i
        x["cases"] = sorted(x["cases"])
    return out


def run_text(r):
    """Everything the agent was shown in a run: each page text and each portal reply."""
    parts = []
    for t in r["turns"]:
        parts.append(t.get("page_text") or "")
        parts.append(t.get("reply") or "")
    return "\n".join(parts)


def quoted(text):
    return re.findall(r"«([^»]+)»", text)


def check(folder, changes):
    runs = load_runs(folder)
    ranked = groups(folder)
    results, used_groups = [], set()
    for c in changes:
        problems = []
        if c.get("kind") not in ("step", "stop_rule", "tool", "harness"):
            problems.append("unknown kind")
        if c.get("group") in used_groups:
            problems.append("a second change for the same group")
        grp = next((x for x in ranked if x["rank"] == c.get("group")), None)
        if not grp:
            problems.append("no such group")
        elif c.get("case") not in grp["cases"]:
            problems.append("the case named is not in that group")
        r = runs.get(c.get("case"))
        if not r:
            problems.append("no run for that case")
        else:
            if not any(e["action"] == c.get("action") for e in r["log"]):
                problems.append("no such action in that run")
            text = run_text(r)
            for w in quoted(c.get("text", "")) + [str(v) for v in c.get("values", [])]:
                if w not in text:
                    problems.append(f"«{w}» is not in that run's page texts or replies")
        if c.get("kind") == "harness" and c.get("setting") not in HARNESS_SETTINGS:
            problems.append("not a harness setting")
        if c.get("kind") == "tool" and not (c.get("give") or c.get("take")):
            problems.append("a tool change gives or takes one tool")
        ok = not problems
        if ok:
            used_groups.add(c.get("group"))
        results.append({"change": c.get("id"), "group": c.get("group"), "passes": ok, "problems": problems})
    passed = [x for x in results if x["passes"]][:3]
    return results, passed


def apply(setup, changes, version="v2"):
    """Applies one round of at most three changes. A later round starts from the earlier round's setup and keeps its
    changes; new ids continue the numbering."""
    s = json.loads(json.dumps(setup))
    s["version"] = version
    s.setdefault("changes", [])
    for c in changes[:3]:
        src = f"practice {c['case']} action {c['action']}"
        if c["kind"] == "step":
            sid = f"C{len(s['changes']) + 1}"
            s["steps"][sid] = {"id": sid, "line": None, "page": c["page"], "tool": c.get("tool", "page"), "element": c.get("element"),
                               "text": c["text"], "source": src, "from_practice": True}
        elif c["kind"] == "stop_rule":
            rid = f"RC{len(s['changes']) + 1}"
            s["stop_rules"][rid] = {"id": rid, "line": None, "category": c["category"], "text": c["text"], "source": src,
                                    "from_practice": True}
        elif c["kind"] == "tool":
            allowed = set(s["tools"]["allowed"])
            if c.get("give"):
                allowed.add(c["give"])
            if c.get("take"):
                allowed.discard(c["take"])
            s["tools"]["allowed"] = sorted(allowed)
        elif c["kind"] == "harness":
            s.setdefault("harness", {})[c["setting"]] = HARNESS_SETTINGS[c["setting"]](c["value"])
        s["changes"].append({k: c.get(k) for k in ("id", "group", "kind", "case", "action", "page", "text", "setting", "value", "give", "take", "category")})
    return s


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "groups":
        for x in groups(sys.argv[2])[:12]:
            print(json.dumps(x))
    elif cmd == "check":
        res, passed = check(sys.argv[2], json.loads(pathlib.Path(sys.argv[3]).read_text()))
        print(json.dumps(res, indent=1))
        print("passing, in order (at most three used):", [x["change"] for x in passed])
    elif cmd == "apply":
        setup = json.loads(pathlib.Path(sys.argv[2]).read_text())
        ch = json.loads(pathlib.Path(sys.argv[3]).read_text())
        out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])
        version = sys.argv[sys.argv.index("--version") + 1] if "--version" in sys.argv else "v2"
        out.write_text(json.dumps(apply(setup, ch, version), indent=1) + "\n")
        print(f"wrote {out}")
