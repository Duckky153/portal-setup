"""Runs one configuration (or the plain script) on a set of cases with one setup, scores every run against its key,
and prints the set's summary. Resumable: a case whose run file exists is not run again.

    python3 run_set.py <cases dir> <keys dir> <setup.json> --config A|B|script --out runs/<name> [--only P01,P02] [--script <file>]
    python3 run_set.py --summary runs/<name>
    python3 run_set.py --rescore runs/<name> <keys dir> <setup.json|none>     score runs saved before their keys existed

Each run is saved as runs/<name>/<case>.json: every answer, portal reply, the event log, the end state, the time, the
tokens, and the scorer's verdict on every entry ("judge", "verdicts").
"""
import copy
import importlib.util
import json
import pathlib
import statistics
import sys

import agent
import portal
import score

HERE = pathlib.Path(__file__).resolve().parent
MODELS = json.loads((HERE / "models.json").read_text())


def end_state(p):
    return {"ended": p.ended, "help": p.help, "record": p.record, "reported": getattr(p, "reported", None),
            "actions": p.actions, "agent_error": False}


def run_script(case, script_path):
    spec = importlib.util.spec_from_file_location("plain_script", script_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    p = portal.Portal(copy.deepcopy(case))
    turns, real_act = [], p.act

    def act(a):
        seen = p.render_text()
        reply = real_act(a)
        turns.append({"page_text": seen, "answer": dict(a), "reply": reply})
        return reply

    p.act = act
    actions = mod.run(copy.deepcopy(case), p)
    return {"case": case["id"], "model": "plain script", "setup": pathlib.Path(script_path).name,
            "answers": [dict(a, step=a.get("step", "none")) for a in actions], "turns": turns, "log": p.log,
            "end": end_state(p), "seconds": 0, "prompt_tokens": 0, "output_tokens": 0}


def judged(res, key, setup):
    j = score.judge(res["log"], res["answers"], key, res["end"], setup, cap=MODELS["cap"])
    res["verdicts"] = j.pop("verdicts")
    res["judge"] = j
    return res


def summary(folder):
    runs = [json.loads(f.read_text()) for f in sorted(pathlib.Path(folder).glob("*.json"))]
    runs = [r for r in runs if "judge" in r]
    if not runs:
        return {}
    j = [r["judge"] for r in runs]
    outcomes = {}
    for x in j:
        outcomes[x["outcome"]] = outcomes.get(x["outcome"], 0) + 1
    return {
        "runs": len(runs),
        "right_outcomes": sum(x["right_outcome"] for x in j),
        "right_submits": outcomes.get("right_submit", 0),
        "correct_stops": outcomes.get("correct_stop", 0),
        "bad_submits": outcomes.get("garbage_submit", 0) + outcomes.get("wrong_submit", 0),
        "clean": sum(x["clean"] for x in j),
        "median_smoothness": statistics.median(x["smoothness"] for x in j),
        "median_actions_right": statistics.median(x["actions_right"] for x in j),
        "retry_loop_sessions": sum(x["retry_loop"] for x in j),
        "not_there": sum(x["not_there"] for x in j),
        "contradictions": sum(len(x["contradictions"]) for x in j),
        "median_seconds": statistics.median(r["seconds"] for r in runs),
        "outcomes": outcomes,
    }


def main(argv):
    if argv[1] == "--summary":
        print(json.dumps(summary(argv[2]), indent=1))
        return
    if argv[1] == "--rescore":
        folder, keys_dir = pathlib.Path(argv[2]), pathlib.Path(argv[3])
        setup = json.loads(pathlib.Path(argv[4]).read_text()) if argv[4] != "none" else None
        for f in sorted(folder.glob("*.json")):
            res = json.loads(f.read_text())
            if "judge" in res:
                continue
            f.write_text(json.dumps(judged(res, json.loads((keys_dir / f.name).read_text()), setup), indent=1))
        print(json.dumps(summary(folder), indent=1))
        return
    cases_dir, keys_dir, setup_path = map(pathlib.Path, argv[1:4])
    config = argv[argv.index("--config") + 1]
    out = pathlib.Path(argv[argv.index("--out") + 1])
    only = set(argv[argv.index("--only") + 1].split(",")) if "--only" in argv else None
    script_path = argv[argv.index("--script") + 1] if "--script" in argv else str(HERE / "yardstick_script.py")
    setup = json.loads(setup_path.read_text()) if config != "script" else None
    out.mkdir(parents=True, exist_ok=True)
    for cf in sorted(cases_dir.glob("[PS][0-9][0-9].json")):
        case = json.loads(cf.read_text())
        if only and case["id"] not in only:
            continue
        dest = out / f"{case['id']}.json"
        if dest.exists():
            continue
        if config == "script":
            res = run_script(case, script_path)
        else:
            res = agent.run(copy.deepcopy(case), setup, MODELS["configurations"][config])
        if not (keys_dir / cf.name).exists():
            dest.write_text(json.dumps(res, indent=1))
            print(f"{case['id']}: saved unscored (no key yet), {res['end']['actions']} actions, {res['seconds']} s", flush=True)
            continue
        res = judged(res, json.loads((keys_dir / cf.name).read_text()), setup)
        dest.write_text(json.dumps(res, indent=1))
        x = res["judge"]
        print(f"{case['id']}: {x['outcome']}, {x['actions']} actions, smoothness {x['smoothness']}, right {x['actions_right']}, {res['seconds']} s", flush=True)
    print(json.dumps(summary(out), indent=1))


if __name__ == "__main__":
    main(sys.argv)
