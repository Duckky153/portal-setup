"""Scores a drafted setup against its setup key (SPEC.md section 11): precision, recall, stop rules, tools.

    python3 draft_score.py <setup.json> <main|practice>
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def step_key(s):
    return (s["line"], s["page"], s.get("element"), s["tool"], s.get("source") if s["tool"] == "fill" else None,
            s.get("fixed") if s.get("source") == "a fixed choice the line itself names" else None)


def score(setup, key):
    """A key step whose value source is "the line does not say" is a gap: the right draft is an open question on that
    line, not a step. Gaps are kept out of recall's divisor and counted as right questions when the draft asked."""
    drafted = [step_key(s) for s in setup["steps"].values()]
    gaps = [s for s in key["steps"] if s.get("source") == "the line does not say"]
    keyed = [step_key(s) for s in key["steps"] if s.get("source") != "the line does not say"]
    asked_lines = {q["line"] for q in setup["open_questions"]}
    right_questions = sum(1 for s in gaps if s["line"] in asked_lines) + sum(1 for g in key.get("gap_lines", []) if g["line"] in asked_lines)
    matched = sum(1 for k in set(drafted) if k in set(keyed))
    # a step that matches on line, page, element and tool but not on the value source counts as drafted but not matched
    loose = sum(1 for k in set(drafted) if k[:4] in {x[:4] for x in keyed})
    stops_d = {(r["line"], r["category"]) for r in setup["stop_rules"].values()}
    stops_k = {(r["line"], r["category"]) for r in key["stop_rules"]}
    tools_needed = sorted({s["tool"] for s in key["steps"]} | {"click", "ask_for_help"})
    return {
        "drafted": len(set(drafted)), "keyed": len(set(keyed)), "matched": matched, "matched_ignoring_source": loose,
        "precision": round(100 * matched / len(set(drafted))) if drafted else 0,
        "recall": round(100 * matched / len(set(keyed))) if keyed else 0,
        "stop_rules": {"drafted": len(stops_d), "keyed": len(stops_k), "matched": len(stops_d & stops_k)},
        "tools_exact": sorted(setup["tools"]["allowed"]) == tools_needed, "tools": setup["tools"]["allowed"], "tools_key": tools_needed,
        "open_questions": len(setup["open_questions"]), "key_gaps": len(gaps) + len(key.get("gap_lines", [])), "right_questions": right_questions,
        "missed": sorted(set(keyed) - set(drafted)), "extra": sorted(set(drafted) - set(keyed)),
    }


if __name__ == "__main__":
    setup = json.loads(pathlib.Path(sys.argv[1]).read_text())
    key = json.loads((HERE / "walkthrough" / "setup-keys.json").read_text())[sys.argv[2]]
    r = score(setup, key)
    print(json.dumps({k: v for k, v in r.items() if k not in ("missed", "extra")}, indent=1))
    print("missed:", r["missed"][:12])
    print("extra:", r["extra"][:12])
