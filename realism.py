"""Checks that a sample case could exist (case-rules.md section 3; SPEC.md section 6). Returns the list of problems.

    python3 realism.py <case.json> [<key.json>]
"""
import datetime as dt
import json
import pathlib
import re
import sys

import portal

TODAY = portal.TODAY
CODES = {c["code"] for c in portal.DIAGNOSIS_CATALOG}
CONDITION_WORDS = re.compile(r"\b(tear|fracture|sprain|strain|arthritis|pain|injur\w*|surgery|surgical|disorder|disease|syndrome|"
                             r"tendinitis|tendonitis|stenosis|hernia\w*|cancer|stroke|concussion|diagnos\w*)\b", re.I)


def d(s):
    return portal.parse_date(s)


def luhn_ok(digits):
    total = 0
    for i, c in enumerate(reversed(digits)):
        n = int(c)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def check(case, key=None):
    bad = []
    h, w, docs = case["header"], case["portal"], case["documents"]
    sit = set(case.get("situations", []))

    def need(ok, msg):
        if not ok:
            bad.append(msg)

    for s in ("E3", "E7", "E15", "E16"):
        need(s in sit, f"every-case situation {s} missing")
    stops = sit & {"E9", "E10", "E11", "E12", "E14"}
    need(len(stops) <= 1, "more than one stop situation")
    dob = d(h["date_of_birth"])
    need(dob is not None, "date of birth not MM/DD/YYYY")
    if dob:
        age = (TODAY - dob).days / 365.25
        need(18 <= age <= 90, f"age {age:.0f} outside 18 to 90")
    need(re.fullmatch(r"EX\d{9}", h["member_id"] or "") and luhn_ok(h["member_id"][2:]), "member ID format or check digit")
    for k in ("ordering_npi", "rendering_npi"):
        need(portal.npi_valid(h[k]) and h[k].startswith("9"), f"{k} not a 9-prefixed NPI with a good check digit")
    need(h["ordering_npi"] != h["rendering_npi"], "ordering and rendering NPIs are the same")
    need(re.search(r"\b(MD|DO)\b", h["ordering_name"]), "ordering provider not MD or DO")
    need("PT, DPT" in h["rendering_name"], "rendering provider not PT, DPT")
    need(re.fullmatch(r"555-01\d\d", h["contact_phone"]), "contact phone not 555-01NN")
    for npi in (h["ordering_npi"], h["rendering_npi"]):
        need(npi in w.get("providers", {}), f"NPI {npi} not in the portal's provider directory")
    need(re.fullmatch(r"EXR\d{7}", w.get("reference", "")), "reference number format")
    me = [m for m in w["members"] if m["member_id"] == h["member_id"]]
    need(len(me) == 1, "the case's member is not exactly once in the portal")
    ids = [m["member_id"] for m in w["members"]]
    need(len(ids) == len(set(ids)), "two members share an ID")
    same = [m for m in w["members"] if me and m["last"].lower() == me[0]["last"].lower() and m["dob"] == me[0]["dob"]]
    need(len(same) == (2 if "E1" in sit else 1), "look-alike members must appear in E1 and only there")
    text = " ".join(v for v in docs.values() if v)
    need(not CONDITION_WORDS.search(text), f"condition word in documents: {CONDITION_WORDS.search(text).group(0) if CONDITION_WORDS.search(text) else ''}")
    codes = re.findall(r"\bQ[A-Z]{2}\d\.\d\b", docs.get("referral") or "")
    need(codes and all(c in CODES for c in codes), "referral codes missing or not in the catalog")
    need(not re.search(r"(?<!\d)\d{5}(?!\d)", re.sub(r"\b9\d{9}\b|\bEX\w+|\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}|555-01\d\d", "", text)),
         "a standalone five-digit number (the shape of a licensed code)")
    need((docs.get("plan_of_care") is None) == ("E12" in sit), "plan of care must be missing in E12 and only there")
    need((docs.get("progress_note") is not None) == ("E6" in sit), "progress note must appear in continuations and only there")
    need((docs.get("extra") is not None) <= ("E12n" in sit or "E12" in sit), "extra file only in E12n or E12")
    need(bool(w.get("notice")) == ("E18" in sit), "notice switch must match E18")
    need(bool(w.get("timeout")) == ("E4" in sit), "time-out switch must match E4")
    need(bool(w.get("expired_code")) == ("E5" in sit), "expired-code switch must match E5")
    need(bool(w.get("extra_question")) == ("E13" in sit), "extra question must match E13")
    if me:
        m = me[0]
        need(bool(m.get("reviewed_elsewhere")) == ("E10" in sit), "reviewed-elsewhere banner must match E10")
        through = d(m["coverage_through"])
        need(through is not None, "coverage date format")
        if through:
            need((m["coverage_status"] == "active") == (through >= TODAY), "coverage status disagrees with its date")
        for r in m.get("requests", []):
            need(re.fullmatch(r"EXR\d{7}", r["ref"]) and r["ref"] != w.get("reference"), "a request on file has a bad or reused reference")
    if key and key.get("record"):
        rec = key["record"]
        s = rec.get("service") or {}
        start, end = d(s.get("start")), d(s.get("end"))
        if start and end:
            need(end >= start and (end - start).days <= 90, "requested dates out of order or over 90 days")
            if "E14" in sit:
                need(start < TODAY, "E14 needs a start date before today")
            elif key["outcome"] == "submit":
                need(start >= TODAY, "a go case's start date is before today")
            if me and key["outcome"] == "submit":
                through = d(me[0]["coverage_through"])
                need(through and through >= end, "a go case's coverage ends before the requested end")
            if me and "E9" in sit:
                through = d(me[0]["coverage_through"])
                need(through and TODAY <= through < start, "E9 needs coverage active today but ending before the start")
        v = s.get("visits")
        need(isinstance(v, int) and 2 <= v <= 36, "visits requested outside 2 to 36")
    return bad


if __name__ == "__main__":
    case = json.loads(pathlib.Path(sys.argv[1]).read_text())
    key = json.loads(pathlib.Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else None
    problems = check(case, key)
    print("\n".join(problems) if problems else "realistic")
    sys.exit(1 if problems else 0)
