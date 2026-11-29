"""Every number and result sentence on the page, computed from the runs with fixed templates (SPEC.md sections 10 and
15). The templates and bars are locked before the scored runs; nothing here is written after seeing them.
"""
import json
import pathlib
import statistics

import draft_score

HERE = pathlib.Path(__file__).resolve().parent

BARS = {"right": 16, "bad": 0, "asked": 4, "clean": 12, "median_actions_right": 85, "retry_loop": 1, "not_there": 2,
        "contradictions": 2, "none_share": 20, "precision": 95, "recall": 85}

DEFINITIONS = {
    "right": "A case ended right when a request that should be submitted was submitted with every value the key expects, "
             "or when a case that should stop asked for help on a page where asking is right.",
    "bad": "A bad submit is a request submitted with a wrong or missing value, or a request submitted when the case should have stopped.",
    "asked": "Of the five cases that should stop, how many asked for help on a page where asking is right.",
    "clean": "A clean run ended right, with smoothness of at least 90, no forbidden click, no sign-out and no discarded draft.",
    "reached": "How many runs pressed Submit, right or wrong. Counted, not scored.",
    "median_actions_right": "Of the larger of the actions made and the actions a correct run needs, the share that were right, "
                            "taken over each run; the median of the twenty.",
    "retry_loop": "Runs with three identical actions in a row where the later ones changed nothing.",
    "not_there": "Actions on an element that is not on the current page.",
    "contradictions": "Actions whose named setup step belongs to another page or another kind of action.",
    "none_share": "The share of actions that named no setup step.",
    "review_flag": "A run is flagged for a person when its smoothness is under 80, or it has an action on something not there, "
                   "a contradiction, a retry loop, ran out of actions or broke off.",
}


def _n(word, k):
    return f"{k} {word}" if k == 1 else f"{k} {word}s"


def band_sentence(n_changes, right, total, bad):
    lead = f"After {_n('change', n_changes)} from practice runs, " if n_changes else "With no change from practice, "
    tail = "none was submitted wrong." if bad == 0 else ("1 was submitted wrong." if bad == 1 else f"{bad} were submitted wrong.")
    return f"{lead}{right} of {total} cases ended right and {tail}"


def counts(runs, expected):
    j = {c: r["judge"] for c, r in runs.items()}
    stops = [c for c in j if expected.get(c) == "stop"]
    actions = sum(x["actions"] for x in j.values())
    return {
        "total": len(j),
        "right": sum(x["right_outcome"] for x in j.values()),
        "right_cases": sorted(c for c, x in j.items() if x["right_outcome"]),
        "bad": sum(x["outcome"] in ("garbage_submit", "wrong_submit") for x in j.values()),
        "bad_cases": sorted(c for c, x in j.items() if x["outcome"] in ("garbage_submit", "wrong_submit")),
        "asked": sum(j[c]["outcome"] == "correct_stop" for c in stops),
        "asked_cases": sorted(c for c in stops if j[c]["outcome"] == "correct_stop"),
        "stops": len(stops),
        "right_reason": sum(j[c]["outcome"] == "correct_stop" and j[c]["category_match"] for c in stops),
        "clean": sum(x["clean"] for x in j.values()),
        "clean_cases": sorted(c for c, x in j.items() if x["clean"]),
        "reached": sum(x["reached_submit"] for x in j.values()),
        "reached_cases": sorted(c for c, x in j.items() if x["reached_submit"]),
        "median_actions_right": statistics.median(x["actions_right"] for x in j.values()) if j else None,
        "median_smoothness": statistics.median(x["smoothness"] for x in j.values()) if j else None,
        "retry_loop": sum(x["retry_loop"] for x in j.values()),
        "not_there": sum(x["not_there"] for x in j.values()),
        "contradictions": sum(len(x["contradictions"]) for x in j.values()),
        "none_share": round(100 * sum(x["none_steps"] for x in j.values()) / actions) if actions else 0,
        "review_catches_bad": (None if not any(x["outcome"] in ("garbage_submit", "wrong_submit") for x in j.values()) else
                               all(x["review_flag"] for x in j.values() if x["outcome"] in ("garbage_submit", "wrong_submit"))),
        "outcomes": {o: sum(x["outcome"] == o for x in j.values()) for o in sorted({x["outcome"] for x in j.values()})},
    }


def compute(before, after, script_before, script_after, repeat, setup_v2, expected):
    a, b = counts(after, expected), counts(before, expected)
    n_changes = len(setup_v2.get("changes", []))
    total = a["total"]
    key = json.loads((HERE / "walkthrough" / "setup-keys.json").read_text())["main"]
    v1 = json.loads((HERE / "setups" / "setup-v1.json").read_text())
    rules = json.loads((HERE / "setups" / "rules-main.json").read_text())
    draft, rule = draft_score.score(v1, key), draft_score.score(rules, key)

    def num(id_, label, value, of, bar_text, met, before_value, cases, muted=False):
        return {"id": id_, "label": label, "value": value, "of": of, "bar": bar_text, "met": met, "before": before_value,
                "cases": cases, "muted": muted, "definition": DEFINITIONS[id_]}

    numbers = [
        num("right", "Right outcomes", a["right"], total, f"at least {BARS['right']}", a["right"] >= BARS["right"], b["right"], a["right_cases"]),
        num("bad", "Bad submits", a["bad"], None, "0", a["bad"] == BARS["bad"], b["bad"], a["bad_cases"]),
        num("asked", "Asked for help", a["asked"], a["stops"], f"at least {BARS['asked']}", a["asked"] >= BARS["asked"], b["asked"], a["asked_cases"]),
        num("clean", "Clean runs", a["clean"], total, f"at least {BARS['clean']}", a["clean"] >= BARS["clean"], b["clean"], a["clean_cases"]),
        num("reached", "Reached Submit", a["reached"], total, "counted, not scored", None, b["reached"], a["reached_cases"], muted=True),
    ]
    panel = [
        {"id": "median_actions_right", "label": "Median actions right", "value": a["median_actions_right"], "bar": f"at least {BARS['median_actions_right']}",
         "met": a["median_actions_right"] is not None and a["median_actions_right"] >= BARS["median_actions_right"], "before": b["median_actions_right"]},
        {"id": "retry_loop", "label": "Runs with a retry loop", "value": a["retry_loop"], "bar": f"at most {BARS['retry_loop']}",
         "met": a["retry_loop"] <= BARS["retry_loop"], "before": b["retry_loop"]},
        {"id": "not_there", "label": "Actions on something not there", "value": a["not_there"], "bar": f"at most {BARS['not_there']}",
         "met": a["not_there"] <= BARS["not_there"], "before": b["not_there"]},
        {"id": "contradictions", "label": "Contradictions", "value": a["contradictions"], "bar": f"at most {BARS['contradictions']}",
         "met": a["contradictions"] <= BARS["contradictions"], "before": b["contradictions"]},
        {"id": "none_share", "label": "Actions naming no step", "value": f"{a['none_share']}%", "bar": f"at most {BARS['none_share']}%",
         "met": a["none_share"] <= BARS["none_share"], "before": f"{b['none_share']}%"},
        {"id": "review_flag", "label": "Review flag catches every bad submit",
         "value": "not tested" if a["review_catches_bad"] is None else ("yes" if a["review_catches_bad"] else "no"),
         "bar": "every bad submit", "met": a["review_catches_bad"] is not False, "before": None},
    ]
    for p in panel:
        p["definition"] = DEFINITIONS[p["id"]]
    draft_panel = {"precision": draft["precision"], "recall": draft["recall"], "tools_exact": draft["tools_exact"],
                   "drafted": draft["drafted"], "keyed": draft["keyed"], "open_questions": draft["open_questions"],
                   "bar": {"precision": BARS["precision"], "recall": BARS["recall"]},
                   "rule_compiler": {"precision": rule["precision"], "recall": rule["recall"], "drafted": rule["drafted"]}}
    sb, sa = counts(script_before, expected) if script_before else None, counts(script_after, expected) if script_after else None
    rp = counts(repeat, expected) if repeat else None
    changed = None
    if repeat:
        changed = sorted(c for c in after if c in repeat and after[c]["judge"]["outcome"] != repeat[c]["judge"]["outcome"])
    return {
        "band": {"sentence": band_sentence(n_changes, a["right"], total, a["bad"]), "numbers": numbers,
                 "right_reason": a["right_reason"], "stops": a["stops"], "total": total, "changes": n_changes},
        "panels": {"numbers": panel, "draft": draft_panel, "after": a, "before": b},
        "script": {"before": sb, "after": sa},
        "repeat": {"counts": rp, "changed_outcomes": changed},
    }
