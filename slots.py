"""Draws each case's one-off situations with a fixed seed (SPEC.md section 6).

    python3 slots.py practice <seed>          practice plan (12 cases, 7 go and 5 stop)
    python3 slots.py scored <seed>            the twenty's plan (15 go and 5 stop), run privately by the data helper

Every case holds E3, E7, E15, E16; a stop case holds exactly one stop; go cases get one or two one-off situations.
"""
import json
import random
import sys

EVERY = ["E3", "E7", "E15", "E16"]
STOPS = ["E9", "E10", "E11", "E12", "E14"]
ONE_OFF = ["E1", "E4", "E5", "E8", "E13", "E17", "E18"]   # plus E6 (continuation), E11n and E12n placed by count


def plan(kind, seed):
    rng = random.Random(seed)
    cases = []
    if kind == "practice":
        n_go, conts, nm = 7, 2, {"E11n": 1, "E12n": 1}
    else:
        n_go, conts, nm = 15, 4, {"E11n": 2, "E12n": 1, "E1": 1}
    for s in STOPS:
        cases.append({"outcome": "stop", "situations": EVERY + [s]})
    go = [{"outcome": "submit", "situations": list(EVERY)} for _ in range(n_go)]
    for i in range(conts):
        go[i]["situations"].append("E6")
    slots = [k for k, c in nm.items() for _ in range(c)]
    for i, k in enumerate(slots):
        go[conts + i]["situations"].append(k)
    pool = list(ONE_OFF)
    rng.shuffle(pool)
    if kind == "practice":
        # every one-off situation appears at least once in practice
        for i, s in enumerate(pool):
            go[i % n_go]["situations"].append(s)
    else:
        for c in go:
            while len([s for s in c["situations"] if s not in EVERY]) < rng.choice([1, 2]):
                s = rng.choice(ONE_OFF)
                # E1 is placed once by count in the twenty (SPEC.md section 6), never drawn again
                if s not in c["situations"] and s != "E1":
                    c["situations"].append(s)
    for c in go:
        extra = [s for s in c["situations"] if s not in EVERY]
        while len(extra) > 2:
            c["situations"].remove(extra.pop())
    cases += go
    rng.shuffle(cases)
    prefix = "P" if kind == "practice" else "S"
    for n, c in enumerate(cases, 1):
        c["id"] = f"{prefix}{n:02d}"
    return cases


if __name__ == "__main__":
    print(json.dumps(plan(sys.argv[1], int(sys.argv[2])), indent=1))
