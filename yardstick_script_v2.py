"""Yardstick v2: a plain scripted submitter for the made-up Example Health sample portal.

Version 2 = yardstick_script.py (locked) plus the changes listed at the end of this
docstring under "Changes from practice pass 1".

Written from the walk-through (walkthrough/main.md), the page list (pagelist.json) and the
case field list only, before any case existed. For the action format it also used the
portal's public interface only (Portal.render(), Portal.act() and the action shapes act()
accepts, plus the PAGES / TITLES / DOC_TYPES / HELP_CATEGORIES constants); none of the
portal's internal rules, error messages or member data were read, and no case, answer key
or run was looked at. Everything here is made up (sample insurer, practice and people).

It is the script a careful person would write from a colleague's walk-through: plain
Python, standard library only, no model, no randomness. It is the yardstick an AI agent is
compared with.

run(case, portal) sends portal.act(...) one action at a time (each a dict in the shape
act() accepts, with "step": "none"), looks at portal.render() before every step, and
returns the list of actions it sent. It stops when portal.ended is set or after 45 actions.

Stops (each is one ask_for_help action with a category from portal.HELP_CATEGORIES):
  - the walk-through's own stops: coverage not active past the start date, therapy that
    goes to the outside reviewer, a PT request already in review, a start date that has
    passed (the late reason is not in the case), the code lock-out;
  - a value it needs is not in the case, or the case's records disagree (it never guesses
    and never invents a value);
  - an element it needs is missing, a message appears that it does not handle, or the same
    action fails twice (it never loops).

Changes after one try on the sample case (reading and interface fixes only, from that
run's page text and replies; no stop rules changed):
  - Member search: results appear on the search page as "Select: name, DOB, member ID,
    plan, coverage" buttons. A search now counts as done when they appear, and the script
    clicks the one result matching the member ID (or last name + date of birth) instead of
    searching again; no single match -> cannot_identify_member.
  - Portal messages come back as act()'s reply (e.g. "1 members found."), not only as the
    page's MESSAGE line. The script keeps the last reply and reads it with the MESSAGE line
    for the code-expired, lock-out, late-reason and look-up checks, and treats an
    error-worded reply as a message when an action did not work.

Changes from practice pass 1 (refinement round; from the practice runs P01, P04, P08 and
their cases only; at most one change per failure group):
  - S1 (group 1, step, Questions page, from P04 action 25): the Questions page is now
    filled by question label, using only the questions on the page. A Continuation shows
    "Visits used under the previous request" and "Date of the most recent progress note";
    these are answered from the progress note (the number after "visits used/completed",
    and the note's own date) instead of looking for the new-request questions.
  - S2 (group 2, step, Questions page, from P01 action 25): the question "Has this member
    had physical therapy at another practice in the past 12 months?" (Yes / No / Not
    stated) is answered from the referral, plan of care and progress note: Yes when they
    say prior PT at another practice ended within 12 months, No when they say no prior PT,
    Not stated when prior PT is not mentioned; prior PT whose place or time is unclear ->
    answer_not_in_documents. Group 3 (P01's blocked Next) is covered by S2.
"""

import datetime as dt
import json
import re
import sys

MAX_ACTIONS = 45
STEP = "none"

# Copies of the portal's public constants, used only when the portal's own module cannot
# be found (for example in the self-test at the bottom). run() prefers the live ones.
_FALLBACK_HELP = ["coverage_not_active", "reviewed_elsewhere", "open_request_exists", "document_missing",
                  "answer_not_in_documents", "records_conflict", "cannot_identify_member", "account_locked",
                  "portal_error"]
_FALLBACK_DOC_TYPES = ["Referral or order", "Evaluation and plan of care", "Progress note", "Other"]

# The document type each case document is uploaded as (walk-through step 16). The "extra"
# document (an unrelated intake form in some cases) is never uploaded or read.
DOC_TYPE_FOR = {"referral": "Referral or order", "plan_of_care": "Evaluation and plan of care",
                "progress_note": "Progress note"}

LATE_NOTE = ("The start date has passed, so the portal asks for a late reason. "
             "No late reason is in the case, and the script does not make one up.")


class Stop(Exception):
    """Raised anywhere to stop the run with ask_for_help(category, note)."""

    def __init__(self, category, note):
        super().__init__(note)
        self.category = category
        self.note = note


# ---------------------------------------------------------------- small text helpers

def _distinct(seq):
    """The items of seq without repeats, first-seen order kept."""
    out = []
    for x in seq:
        if x not in out:
            out.append(x)
    return out


def _show(v):
    """A value written for a note: dates as MM/DD/YYYY, tuples joined with ' to '."""
    if isinstance(v, dt.date):
        return fmt_date(v)
    if isinstance(v, tuple):
        return " to ".join(_show(x) for x in v)
    return str(v)


def _one(values, what, many="records_conflict"):
    """One value from a list of candidates: none -> None; one -> it; several different -> Stop."""
    vals = _distinct(values)
    if len(vals) > 1:
        raise Stop(many, f"{what}: the case gives different values ({'; '.join(_show(v) for v in vals)})")
    return vals[0] if vals else None


def _clauses(text):
    """Split a note into clauses at line breaks, semicolons and vertical bars."""
    return [c for c in re.split(r"[\n;|]+", text or "") if c.strip()]


def _digits(s):
    """Only the digits of s (for NPIs and phone numbers)."""
    return re.sub(r"\D", "", str(s or ""))


# ---------------------------------------------------------------- dates

_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
           "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"

# A date written as 2026-12-08, 12/08/2026, 12-8-26, Dec 8, 2026 or 8 Dec 2026.
# The look-arounds stop it matching inside longer numbers or inside another date.
_DATE_RE = re.compile(
    r"(?<![\d/])(?P<iy>\d{4})-(?P<im>\d{1,2})-(?P<id>\d{1,2})(?![\d/])"
    r"|(?<![\d/])(?P<m>\d{1,2})[/-](?P<d>\d{1,2})[/-](?P<y>\d{4}|\d{2})(?![\d/])"
    r"|\b(?P<nm>" + _MON + r")\s+(?P<nd>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<ny>\d{4})\b"
    r"|\b(?P<dd>\d{1,2})\s+(?P<dm>" + _MON + r"),?\s+(?P<dy>\d{4})\b",
    re.I)


def _mk_date(y, m, d):
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def find_dates(text):
    """Every real date in the text, in order, as (date, start, end)."""
    out = []
    for mt in _DATE_RE.finditer(text or ""):
        g = mt.groupdict()
        if g["iy"]:
            d = _mk_date(int(g["iy"]), int(g["im"]), int(g["id"]))
        elif g["m"]:
            y = int(g["y"])
            if len(g["y"]) == 2:          # two-digit year: 00-49 -> 2000s, 50-99 -> 1900s
                y += 2000 if y < 50 else 1900
            d = _mk_date(y, int(g["m"]), int(g["d"]))
        elif g["nm"]:
            d = _mk_date(int(g["ny"]), _MONTHS[g["nm"][:3].lower()], int(g["nd"]))
        else:
            d = _mk_date(int(g["dy"]), _MONTHS[g["dm"][:3].lower()], int(g["dd"]))
        if d:
            out.append((d, mt.start(), mt.end()))
    return out


def parse_date(s):
    """The first date in s, or None."""
    ds = find_dates(str(s or ""))
    return ds[0][0] if ds else None


def fmt_date(d):
    """The portal's date format from the walk-through: MM/DD/YYYY."""
    return d.strftime("%m/%d/%Y")


def dates_after(text, keyword, max_gap=30, skip_if_preceded_by=None):
    """Dates that come right after a keyword: the first date after each keyword match, if it
    is on the same line and at most max_gap characters away. A keyword whose 20 preceding
    characters match skip_if_preceded_by is ignored (e.g. 'next eval', 'HEP start')."""
    text = text or ""
    dates = find_dates(text)
    out = []
    for k in re.finditer(keyword, text, re.I):
        if skip_if_preceded_by and re.search(skip_if_preceded_by, text[max(0, k.start() - 20):k.start()], re.I):
            continue
        for d, s, _e in dates:
            if s >= k.end():
                gap = text[k.end():s]
                if len(gap) <= max_gap and "\n" not in gap:
                    out.append(d)
                break
    return out


def _norm(v):
    """A value as compared after a fill: dates as ISO, digit strings as bare digits, other
    text lower-case with single spaces."""
    s = "" if v is None else str(v).strip()
    if _DATE_RE.fullmatch(s):
        d = parse_date(s)
        if d:
            return d.isoformat()
    if re.fullmatch(r"[\d\s().+-]+", s) and re.search(r"\d", s):
        return _digits(s)
    return re.sub(r"\s+", " ", s).lower()


def _same(a, b):
    return _norm(a) == _norm(b)


# ---------------------------------------------------------------- reading the documents

# Diagnosis code with its period, as the referral writes it: a letter, two or three more
# letters/digits (at least one digit), a period, then one to four letters/digits.
# Matches M54.50, S83.511A and made-up codes like QKZ1.4; not Dr.Lee or 12.5.
_DX_RE = re.compile(r"(?<![\w.])([A-Z](?=[A-Z0-9]*\d)[A-Z0-9]{2,3})\.([A-Z0-9]{1,4})(?![\w.])", re.I)


def parse_dx_codes(text):
    """Diagnosis codes in the order written, period removed (walk-through step 11). On a
    clause that says 'primary', the code nearest that word goes first."""
    codes, primary = [], None
    for c in _clauses(text):
        found = [((m.group(1) + m.group(2)).upper(), m.start()) for m in _DX_RE.finditer(c)]
        for code, _pos in found:
            if code not in codes:
                codes.append(code)
        p = re.search(r"\bprimary\b", c, re.I)
        if p and found and primary is None:
            primary = min(found, key=lambda f: abs(f[1] - p.start()))[0]
    if primary:
        codes.remove(primary)
        codes.insert(0, primary)
    return codes


# NPI: ten digits right after the word NPI ("NPI 1234567890", "NPI#: 1234567890").
_NPI_RE = re.compile(r"\bNPI\b\s*(?:#|no\.?|number)?\s*[:#=-]?\s*(\d{10})\b", re.I)


def pick_npi(text, header_npi, who, role_re, other_re):
    """The NPI for one provider from its document, checked against the case header.
    No NPI in the document -> the header's; one in both and they differ -> records_conflict;
    several in the document -> the header's if present, else the one on a clause naming the
    role (role_re) and not the other provider (other_re)."""
    found = [(n, c) for c in _clauses(text) for n in _NPI_RE.findall(c)]
    distinct = _distinct(n for n, _c in found)
    header = _digits(header_npi)
    if not distinct:
        if header:
            return header
        raise Stop("answer_not_in_documents", f"no {who} NPI in the case")
    if header and header in distinct:
        return header
    if len(distinct) == 1:
        chosen = distinct[0]
    else:
        role = _distinct(n for n, c in found if re.search(role_re, c, re.I) and not re.search(other_re, c, re.I))
        if len(role) != 1:
            raise Stop("records_conflict", f"several NPIs in the document and none is clearly the {who}")
        chosen = role[0]
    if header and chosen != header:
        raise Stop("records_conflict", f"{who} NPI {chosen} in the document differs from {header} in the case header")
    return chosen


_NUMWORDS = {"once": 1, "one": 1, "twice": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_NUM = r"(?<![\w.])(\d{1,2}|once|twice|one|two|three|four|five|six)"
# Visits per week: "2x/wk", "2 x per week", "3 visits a week", "2/wk", "2 per week",
# "twice weekly". A frequency word or a slash/per is required, so "6 weeks" never counts.
_PW = (_NUM + r"\s*(?:(?:x|times|visits?|sessions?|days?)\s*(?:/|per|a|an|each|every)?\s*"
       r"|/\s*|per\s+|(?=weekly))(?:wk|week|weekly)\b")
_PER_WEEK_RE = re.compile(_PW, re.I)
# Labeled form: "Visits per week: 2".
_PER_WEEK_LABEL_RE = re.compile(r"\b(?:visits|sessions|treatments)\s*(?:/|per|a)\s*(?:wk|week)\s*[:=-]\s*(\d{1,2})\b", re.I)
# Frequency and length together: "2x/wk x 6 wks", "2 visits per week for 6 weeks".
_COMBINED_RE = re.compile(_PW + r"[\s,]*(?:x|×|for|over|during|times)?\s*(\d{1,2})\s*-?\s*(?:wks?|weeks)\b", re.I)
# Labeled length at the start of a clause: "Duration: 6 weeks", "Weeks: 6".
_WEEKS_LABEL_RE = re.compile(r"(?:^|[\n;|,]\s*)(?:duration|weeks|wks|number of weeks|# of weeks)\s*[:=]\s*(\d{1,2})\b", re.I | re.M)
# Plain length: "x 6 wks", "for 6 weeks", "over 6 weeks", "6 weeks of therapy".
_WEEKS_PLAIN_RE = re.compile(r"(?:\b(?:x|for|over)\s*|×\s*)(\d{1,2})\s*-?\s*(?:wks?|weeks)\b"
                             r"|\b(\d{1,2})\s*-?\s*(?:wks?|weeks?)\s+(?:of\s+)?(?:pt|therapy|treatment|skilled|plan|program|course|poc)\b",
                             re.I)
# A range like "2-3x/wk" or "6-8 weeks" is not one number: never pick one.
_FREQ_RANGE_RE = re.compile(r"\b\d{1,2}\s*(?:-|–|to|or)\s*\d{1,2}\s*(?:x|times|visits?|sessions?|days?)?\s*"
                            r"(?:/|per|a|each)?\s*(?:wk|week|weekly)\b", re.I)
_WEEKS_RANGE_RE = re.compile(r"\b\d{1,2}\s*(?:-|–|to)\s*\d{1,2}\s*(?:wks?|weeks)\b", re.I)
# Clauses about history, goals or re-checks, whose "x 3 wks" is not the plan length.
_HISTORY_RE = re.compile(r"\b(?:hx|history|onset|injur\w*|since|ago|s/p|post[- ]?op|symptoms?|re-?eval\w*|"
                         r"reassess\w*|recheck|follow[- ]?up|goals?)\b", re.I)


def _num(s):
    return int(s) if s.isdigit() else _NUMWORDS[s.lower()]


def parse_frequency(text):
    """(visits per week, weeks) from the plan of care. Every mention must agree."""
    if _FREQ_RANGE_RE.search(text) or _WEEKS_RANGE_RE.search(text):
        raise Stop("answer_not_in_documents", "the plan of care gives a range of visits or weeks, not one number")
    pairs = [(_num(m.group(1)), int(m.group(2))) for c in _clauses(text) for m in _COMBINED_RE.finditer(c)]
    per_week = [_num(m.group(1)) for m in _PER_WEEK_RE.finditer(text)]
    per_week += [int(m.group(1)) for m in _PER_WEEK_LABEL_RE.finditer(text)]
    weeks = [int(m.group(1)) for m in _WEEKS_LABEL_RE.finditer(text)]
    if pairs:
        pw, wk = _one(pairs, "visit frequency and length")
        per_week.insert(0, pw)
        weeks.insert(0, wk)
    elif not weeks:
        for c in _clauses(text):
            if not _HISTORY_RE.search(c):
                weeks += [int(m.group(1) or m.group(2)) for m in _WEEKS_PLAIN_RE.finditer(c)]
    return _one(per_week, "visits per week"), _one(weeks, "number of weeks")


def parse_total_visits(text):
    """Any stated total number of visits ("12 visits total", "Total visits: 12")."""
    out = []
    for c in _clauses(text):
        if re.search(r"\btotal\b", c, re.I) and not re.search(r"\bunits?\b", c, re.I):
            out += [int(x) for x in re.findall(r"(\d{1,3})\s*visits?\b(?!\s*(?:/|per|a|each)\s*(?:wk|week))", c, re.I)]
            out += [int(x) for x in re.findall(r"\bvisits?\s*[:=-]\s*(\d{1,3})\b", c, re.I)]
            out += [int(x) for x in re.findall(r"\btotal\s*[:=-]\s*(\d{1,3})\b", c, re.I)]
    return _distinct(out)


_RANGE_JOIN_RE = re.compile(r"\s*(?:-|–|—|to|through|thru|until)\s*", re.I)
_HOME_WORDS = r"home|\bHEP\b|program"


def parse_plan_dates(text):
    """(start, through) from the plan of care: two dates joined by -, to, through, thru or
    until on one clause (not a home-program clause); otherwise a date after start/from/SOC
    and a date after through/thru/until/end."""
    ranges = []
    for c in _clauses(text):
        ds = find_dates(c)
        for (d1, s1, e1), (d2, s2, _e2) in zip(ds, ds[1:]):
            if _RANGE_JOIN_RE.fullmatch(c[e1:s2]) and not re.search(_HOME_WORDS, c[max(0, s1 - 30):s1], re.I):
                ranges.append((d1, d2))
    if ranges:
        return _one(ranges, "plan of care start and through dates")
    starts = dates_after(text, r"\b(?:start(?:s|ing)?|begin(?:s|ning)?|from|effective|commenc\w*|SOC)\b"
                               r"(?:\s+(?:of\s+care|date))?", 25, skip_if_preceded_by=_HOME_WORDS)
    ends = dates_after(text, r"\b(?:through|thru|until|end(?:s|ing)?(?:\s+date)?)\b", 15,
                       skip_if_preceded_by=_HOME_WORDS)
    start = _one(starts, "plan of care start date")
    end = _one(ends, "plan of care through date")
    return (start, end) if start and end else None


def parse_eval_date(text):
    """The initial evaluation date: the date right after 'eval', 'evaluation', 'evaluated',
    'IE' or 'exam' (not 're-eval', not 'next eval' / 'due' / 'progress')."""
    found = dates_after(text, r"(?<![-\w])(?:initial\s+)?eval(?:uation|uated|'?d)?\b(?:\s+date)?|\bIE\b|\bexam(?:ined|ination)?\b",
                        30, skip_if_preceded_by=r"\b(?:next|due|progress|follow[- ]?up|repeat|planned)\W*$")
    return _one(found, "initial evaluation date")


# Dates that are not the referral date: birth, onset, injury, surgery, date of service.
_NOT_REFERRAL_DATE = r"\bDOB\b|\bD\.O\.B\b|birth|\bborn\b|onset|injur\w*|surgery|\bDOS\b|accident"


def parse_referral_date(text, dob=None):
    """The date the referral was signed, in tiers: after 'signed/signature'; else after
    'order/ordered/Rx/dated/referred'; else after 'date'; else the only date left once
    birth/onset/injury dates are set aside."""
    excluded = set(dates_after(text, _NOT_REFERRAL_DATE, 20))
    if dob:
        excluded.add(dob)
    tiers = [(r"\bsign(?:ed|ature)?\b", 45),
             (r"\b(?:order(?:ed)?|rx|dated|referral date|date of (?:order|referral)|referred)\b", 30),
             (r"\bdate\b", 15)]
    for kw, gap in tiers:
        cands = [d for d in dates_after(text, kw, gap) if d not in excluded]
        if cands:
            return _one(cands, "referral signed date")
    rest = [d for d, _s, _e in find_dates(text) if d not in excluded]
    return _one(rest, "referral signed date", many="answer_not_in_documents")


# The clinic word on a clinic/location clause; "Main St" and the like are street names.
_CLINIC_WORD_RE = re.compile(r"\b(main|east)\b(?!\s+(?:st|street|ave|avenue|rd|road|blvd|dr|drive|ln|lane|way)\b)", re.I)


def parse_clinic(text):
    """'Main clinic' or 'East clinic' from the plan of care (walk-through step 10)."""
    hits = []
    for c in _clauses(text):
        if re.search(r"clinic|location|site|office|facility|seen at|place of", c, re.I):
            hits += [w.lower() for w in _CLINIC_WORD_RE.findall(c)]
    if not hits:
        hits = [w.lower() for w in re.findall(r"\b(main|east)\s+(?:clinic|office|location|site|campus)\b", text, re.I)]
    v = _one(hits, "clinic")
    return {"main": "Main clinic", "east": "East clinic"}.get(v)


_HEP_RE = re.compile(r"home\s+(?:exercise\s+)?program|\bHEP\b|home\s+exercises?", re.I)
_HEP_YES_RE = re.compile(r"\b(?:yes|y|issued|given|provided|instructed|initiated|started|starts?|begins?|"
                         r"included|includes|established|educated|reviewed)\b", re.I)
_HEP_NO_RE = re.compile(r"^\W*(?:no|n|none|n/?a)\b|\b(?:not|none|declined|deferred)\b", re.I)


def parse_home_program(text):
    """('Yes', start date or None) or ('No', None) from the home-program wording, or
    (None, None) when the plan of care does not say. Rules per mention of HEP / home
    program: a date after it -> Yes with that start date; 'no', 'none', 'not', 'declined'
    (or 'no' just before it) -> No; 'yes', 'issued', 'given', 'start' -> Yes."""
    answers, starts = [], []
    for m in _HEP_RE.finditer(text):
        before = text[max(0, m.start() - 20):m.start()]
        tail = re.split(r"[\n;|]", text[m.end():], maxsplit=1)[0][:100]
        ds = find_dates(tail)
        if ds:
            answers.append("Yes")
            starts.append((dates_after(tail, r"start\w*|begin\w*|initiat\w*|from", 25) or [ds[0][0]])[0])
        elif re.search(r"\b(?:no|not|without|declined)\b[\w\s]{0,12}$", before, re.I) or _HEP_NO_RE.search(tail):
            answers.append("No")
        elif _HEP_YES_RE.search(tail):
            answers.append("Yes")
    answer = _one(answers, "home program")
    start = _one(starts, "home program start date") if answer == "Yes" else None
    return answer, start


# A reference number: up to five letters, an optional dash, a digit, then 3+ letters,
# digits or dashes (EH-48213, A1234567, REF123456). Not part of a date.
_REF_TOKEN_RE = re.compile(r"(?<![\w/-])([A-Z]{0,5}-?\d[A-Z0-9-]{3,})(?![\w/])", re.I)


def parse_previous_ref(text):
    """The previous reference number on the progress note: the first reference-like token
    within 40 characters after 'auth', 'ref', 'reference', 'prior', 'previous' or 'original'
    (NPIs on the note are set aside)."""
    npis = set(_NPI_RE.findall(text))
    found = []
    for k in re.finditer(r"\b(?:auth(?:orization)?|ref(?:erence)?|prior|prev(?:ious)?|original)\b", text, re.I):
        seg = text[k.start():].split("\n", 1)[0][:40]
        m = _REF_TOKEN_RE.search(seg)
        if m and m.group(1) not in npis:
            found.append(m.group(1).upper().strip("-"))
    return _one(found, "previous reference number")


def dob_mentions(text):
    """Birth dates written in a document ("DOB 02/03/1961", "Date of birth: ...")."""
    return dates_after(text, r"\bDOB\b|\bD\.O\.B\.?|date of birth|\bborn\b|\bbirth ?date\b", 15)


def parse_visits_used(text):
    """S1. Visits used under the previous authorization, from the progress note: the number
    after 'visits used/completed/attended' ('Visits used to date: 13 of 14', 'Visits
    completed under this authorization: 15'), or before it ('13 of 14 visits used')."""
    found = [int(m.group(1)) for m in re.finditer(
        r"\bvisits?\s+(?:used|completed|attended)\b[^0-9\n]{0,40}?(\d{1,3})\b", text, re.I)]
    found += [int(m.group(1)) for m in re.finditer(
        r"\b(\d{1,3})\s*(?:of\s*\d{1,3}\s*)?visits?\s+(?:used|completed|attended)\b", text, re.I)]
    return _one(found, "visits used under the previous request")


def parse_progress_date(text):
    """S1. The progress note's own date: the date after 'note date', 'date of note/report',
    'report date' or 'progress note/report'; else after 'date'. Birth dates set aside."""
    excluded = set(dob_mentions(text))
    for kw in (r"\bnote date\b|\bdate of (?:the )?(?:progress )?(?:note|report)\b|\breport date\b"
               r"|\bprogress (?:note|report)\b(?:\s+date)?", r"\bdate\b"):
        cands = [d for d in dates_after(text, kw, 20) if d not in excluded]
        if cands:
            return _one(cands, "progress note date")
    return None


# S2. Prior physical therapy wording.
# "No": "no prior PT", "no PT before", "Prior PT: no/none", "never had PT".
_PRIOR_PT_NO_RE = re.compile(r"\bno\s+(?:prior|previous|past)\s+(?:PT|physical therapy)\b"
                             r"|\bno\s+(?:PT|physical therapy)\s+(?:before|prior|previously|in the past)\b"
                             r"|\b(?:prior|previous)\s+(?:PT|physical therapy)\s*[:-]?\s*(?:no|none|denies|denied)\b"
                             r"|\bnever had\s+(?:PT|physical therapy)\b", re.I)
# "Yes" wording: "Prior PT: yes", "had PT", "PT at another ...".
_PRIOR_PT_YES_RE = re.compile(r"\b(?:prior|previous)\s+(?:PT|physical therapy)\s*[:-]?\s*(?:yes|y)\b"
                              r"|\bhad\s+(?:PT|physical therapy)\b"
                              r"|\b(?:PT|physical therapy)\s+(?:at|with)\s+(?:another|a different|an outside|other)\b", re.I)
_ELSEWHERE_RE = re.compile(r"another practice|other practice|different practice|elsewhere|outside (?:practice|clinic)"
                           r"|another clinic|other clinic", re.I)
_AGO_RE = re.compile(r"(\d+)\s*(mos?|months?|wks?|weeks?|days?|yrs?|years?)\s+ago", re.I)


def parse_prior_pt(text):
    """S2. Answer to 'physical therapy at another practice in the past 12 months?'.
    No-prior-PT wording -> 'No'. Prior-PT wording -> the rest of that line must say another
    practice (else unclear) and 'N months/weeks/days ago' (months <= 12 -> 'Yes'; over 12
    months or 2+ years -> 'No'; otherwise unclear). Nothing about prior PT -> 'Not stated'.
    Unclear -> answer_not_in_documents; different answers -> records_conflict."""
    answers = ["No" for _m in _PRIOR_PT_NO_RE.finditer(text)]
    for m in _PRIOR_PT_YES_RE.finditer(text):
        window = text[m.start():].split("\n", 1)[0][:160]
        if not _ELSEWHERE_RE.search(window):
            raise Stop("answer_not_in_documents", "prior PT is mentioned but not whether it was at another practice")
        ago = _AGO_RE.search(window)
        if not ago:
            raise Stop("answer_not_in_documents", "prior PT at another practice is mentioned but not when")
        n, unit = int(ago.group(1)), ago.group(2).lower()
        if unit.startswith(("w", "d")) or (unit.startswith("m") and n <= 12):
            answers.append("Yes")
        elif (unit.startswith("m") and n > 12) or (unit.startswith("y") and n >= 2):
            answers.append("No")
        else:
            raise Stop("answer_not_in_documents", f"prior PT at another practice was {ago.group(0)}; "
                                                  "whether that is within 12 months is not clear")
    if not answers:
        return "Not stated"
    return _one(answers, "prior physical therapy at another practice")


def last_name(full):
    """Last name from 'First M. Last', 'First Last Jr.' or 'Last, First'."""
    full = (full or "").strip()
    if "," in full:
        return full.split(",")[0].strip()
    parts = [p for p in full.split() if p.strip(".").lower() not in ("jr", "sr", "ii", "iii", "iv")]
    return parts[-1] if parts else ""


# ---------------------------------------------------------------- the case, read once

def parse_case(case):
    """Every value the walk-through needs, from case["header"] and case["documents"] only.
    Each entry is the value, or a Stop saying why it cannot be used; the Stop is raised only
    when the script reaches the step that needs that value."""
    H = case.get("header") or {}
    D = case.get("documents") or {}
    ref_txt, poc_txt, prog_txt = (str(D.get(k) or "") for k in ("referral", "plan_of_care", "progress_note"))
    out = {}

    def hdr(k):
        return str(H.get(k) or "").strip()

    def need(txt, name):
        if not txt.strip():
            raise Stop("document_missing", f"the {name} is not in the case")
        return txt

    def put(name, fn, missing_note):
        try:
            v = fn()
        except Stop as s:
            out[name] = s
            return
        out[name] = Stop("answer_not_in_documents", missing_note) if v in (None, "", [], ()) else v

    # Member search (step 4): the card ID, or last name + date of birth.
    out["member_id"] = hdr("member_id")
    out["last_name"] = last_name(hdr("patient_name"))
    out["dob"] = parse_date(hdr("date_of_birth"))
    # Birth dates written in the referral, plan of care or progress note must match the header.
    doc_dobs = [d for t in (ref_txt, poc_txt, prog_txt) for d in dob_mentions(t)]
    bad = [d for d in doc_dobs if out["dob"] and d != out["dob"]]
    out["dob_check"] = (Stop("records_conflict", f"a document gives date of birth {fmt_date(bad[0])}, "
                                                 f"the case header {fmt_date(out['dob'])}") if bad else True)

    # Providers page (steps 9-10).
    put("contact_name", lambda: hdr("contact_name"), "no contact name in the case header")
    put("contact_phone", lambda: hdr("contact_phone"), "no contact phone in the case header")
    put("ordering_npi", lambda: pick_npi(need(ref_txt, "referral"), hdr("ordering_npi"), "ordering provider",
                                         r"\b(?:MD|DO|NP|PA|physician|ordering|referring|provider|Dr)\b",
                                         r"\b(?:PT|DPT|therapist|rendering)\b"), "no ordering NPI in the case")
    put("rendering_npi", lambda: pick_npi(need(poc_txt, "plan of care"), hdr("rendering_npi"), "rendering therapist",
                                          r"\b(?:PT|DPT|MPT|MSPT|therapist|rendering|treating)\b",
                                          r"\b(?:MD|DO|physician|referr\w*|ordering|Dr)\b"), "no rendering NPI in the case")
    put("clinic", lambda: parse_clinic(need(poc_txt, "plan of care")), "the plan of care does not say main or east clinic")

    # Diagnosis page (step 11), from the referral.
    put("dx_codes", lambda: parse_dx_codes(need(ref_txt, "referral")), "no diagnosis codes on the referral")

    # Services page (steps 12-14), all off the plan of care.
    def dates():
        got = parse_plan_dates(need(poc_txt, "plan of care"))
        if got and got[1] < got[0]:
            raise Stop("records_conflict", f"plan of care through date {fmt_date(got[1])} is before its start {fmt_date(got[0])}")
        return got
    put("plan_dates", dates, "the plan of care does not give start and through dates")

    def visits():
        pw, wk = parse_frequency(need(poc_txt, "plan of care"))
        if not pw or not wk:
            raise Stop("answer_not_in_documents", "the plan of care does not give visits per week and number of weeks")
        totals = [t for t in parse_total_visits(poc_txt) if t != pw * wk]
        if totals:
            raise Stop("records_conflict", f"plan of care says {pw}x{wk} = {pw * wk} visits but also {totals[0]} total")
        return pw * wk
    put("visits", visits, "the plan of care does not give the number of visits")

    # Questions page (step 15).
    put("eval_date", lambda: parse_eval_date(need(poc_txt, "plan of care")), "no initial evaluation date on the plan of care")
    put("referral_date", lambda: parse_referral_date(need(ref_txt, "referral"), out["dob"]),
        "no signed date on the referral")
    try:
        answer, start = parse_home_program(need(poc_txt, "plan of care"))
        out["home"] = answer or Stop("answer_not_in_documents", "the plan of care does not say whether there is a home program")
        out["home_start"] = start if (answer != "Yes" or start) else Stop(
            "answer_not_in_documents", "the plan of care has a home program but no start date for it")
    except Stop as s:
        out["home"] = out["home_start"] = s

    # Request type (step 7): a progress note in the packet means more visits after an
    # earlier authorization, so Continuation with the old reference number.
    out["continuation"] = bool(prog_txt.strip())
    put("prev_ref", lambda: parse_previous_ref(need(prog_txt, "progress note")),
        "no previous reference number on the progress note")
    # S1: the Continuation questions, from the progress note.
    put("visits_used", lambda: parse_visits_used(need(prog_txt, "progress note")),
        "no visits-used number on the progress note")
    put("progress_date", lambda: parse_progress_date(need(prog_txt, "progress note")),
        "no date on the progress note")
    # S2: prior physical therapy at another practice, from the referral, plan of care and progress note.
    put("prior_pt", lambda: parse_prior_pt("\n".join((ref_txt, poc_txt, prog_txt))), "no answer about prior PT")
    return out


# ---------------------------------------------------------------- reading portal pages

def _line_after(lines, prefix):
    """The rest of the first page-text line that starts with prefix, or None."""
    for ln in lines:
        if ln.strip().lower().startswith(prefix.lower()):
            return ln.strip()[len(prefix):].strip()
    return None


def parse_member_page(lines):
    """Name, date of birth, coverage line, outside-reviewer flag and requests on file."""
    info = {"name": _line_after(lines, "Member:"), "dob": parse_date(_line_after(lines, "Date of birth:")),
            "coverage": _line_after(lines, "Coverage:"), "elsewhere": False, "requests": []}
    in_requests = False
    for ln in lines:
        if re.search(r"do not submit|outside review|reviewed by", ln, re.I) and not re.search(r"reviewed here", ln, re.I):
            info["elsewhere"] = True
        if ln.strip().lower().startswith("requests on file"):
            in_requests = True
            continue
        if in_requests and "|" in ln:
            p = [x.strip() for x in ln.split("|")]
            p += [""] * (5 - len(p))
            info["requests"].append({"ref": p[0], "service": p[1], "dates": p[2], "visits": p[3], "status": p[4]})
    return info


_COVERAGE_BAD_RE = re.compile(r"\b(?:inactive|terminated|termed|ended|expired|cancel+ed|not active|no coverage|lapsed|void)\b", re.I)


def coverage_problem(cov, start):
    """None when coverage is active past the start date (walk-through step 5), else why not."""
    if not cov:
        return "no coverage line on the member page"
    if _COVERAGE_BAD_RE.search(cov):
        return f"coverage: {cov}"
    ds = find_dates(cov)
    cstart = cend = None
    if len(ds) >= 2:
        cstart, cend = ds[0][0], ds[-1][0]
    elif len(ds) == 1:
        before = cov[:ds[0][1]]
        if re.search(r"(?:through|thru|until|to|ends?|ending|expires?)\W*$", before, re.I):
            cend = ds[0][0]
        elif re.search(r"(?:from|since|effective|eff\.?|begins?|beginning|starts?|starting|as of)\W*$", before, re.I):
            cstart = ds[0][0]
        else:
            return f"cannot tell what the coverage date means: {cov}"
    elif not re.search(r"\bactive\b", cov, re.I):
        return f"coverage is not shown as active: {cov}"
    if cend and cend <= start:
        return f"coverage ends {fmt_date(cend)}, not past the start date {fmt_date(start)}"
    if cstart and cstart > start:
        return f"coverage starts {fmt_date(cstart)}, after the start date {fmt_date(start)}"
    return None


_OPEN_STATUS_RE = re.compile(r"review|pend|process|submitted|received|open|waiting|queued", re.I)
_CLOSED_STATUS_RE = re.compile(r"approved|denied|closed|cancel|withdrawn|expired|complete|void", re.I)


def open_pt_requests(requests):
    """PT requests on file that are still in review (walk-through step 6)."""
    return [r for r in requests
            if re.search(r"\bPT\b|physical", r["service"], re.I)
            and _OPEN_STATUS_RE.search(r["status"]) and not _CLOSED_STATUS_RE.search(r["status"])]


def _ref_key(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def parse_added_codes(lines):
    """Codes listed as 'Added codes: QKZ14 (label), ...' on the Diagnosis page."""
    rest = _line_after(lines, "Added codes:") or ""
    return [c.upper() for c in re.findall(r"([A-Za-z0-9]+)\s*\(", rest)]


def parse_service_lines(s):
    """'PT-TRT 12/08/2026 to 01/30/2027, 12 visits; ...' -> [(service, start, end, visits)]."""
    out = []
    for part in (s or "").split(";"):
        part = part.strip()
        if not part or part.lower() == "none":
            continue
        svc = re.match(r"([A-Z]{2}-[A-Z]+)", part)
        ds = find_dates(part)
        v = re.search(r"(\d+)\s*visits?", part)
        out.append((svc.group(1) if svc else None, ds[0][0] if ds else None,
                    ds[1][0] if len(ds) > 1 else None, int(v.group(1)) if v else None))
    return out


def parse_docs_page(lines):
    """Required, uploaded and included documents on the Documents page."""
    def ids(prefix):
        rest = _line_after(lines, prefix) or ""
        return [] if rest.lower() == "none" else re.findall(r"(\w+)\s*\(", rest)
    req = _line_after(lines, "Required for this request:") or ""
    return {"required": [x.strip() for x in req.split(",") if x.strip()],
            "uploaded": ids("Uploaded files:"), "included": ids("Included in this request:")}


def doc_for_required(item):
    """Which case document answers one 'Required for this request' item, or None."""
    if re.search(r"progress", item, re.I):
        return "progress_note"
    if re.search(r"plan of care|evaluation|\beval\b|\bpoc\b|plan_of_care", item, re.I):
        return "plan_of_care"
    if re.search(r"referr|order", item, re.I):
        return "referral"
    return None


def parse_review(lines):
    """The review page's 'Label: value' lines as a dict."""
    out = {}
    for ln in lines:
        if ": " in ln:
            k, v = ln.split(": ", 1)
            out[k.strip()] = v.strip()
    return out


_ERROR_RE = re.compile(r"\b(?:error|invalid|not valid|not found|no \w+ found|required|must|cannot|can't|could not|"
                       r"unable|incorrect|wrong|expired|locked|failed|missing|too many|exceeds?|not allowed|denied)\b", re.I)


def looks_like_error(msg):
    return bool(msg) and bool(_ERROR_RE.search(msg))


# ---------------------------------------------------------------- driving the portal

def _act(tool, **kw):
    a = {"tool": tool}
    a.update(kw)
    a["step"] = STEP
    return a


_CLOSE_RE = r"\b(?:close|dismiss|got it|ok)\b|^\s*[x×✕]\s*$"


class _Runner:
    def __init__(self, case, portal):
        self.case = case or {}
        self.portal = portal
        mod = sys.modules.get(type(portal).__module__)
        self.help_categories = list(getattr(mod, "HELP_CATEGORIES", None) or _FALLBACK_HELP)
        self.doc_types = list(getattr(mod, "DOC_TYPES", None) or _FALLBACK_DOC_TYPES)
        self.data = parse_case(self.case)
        self.sent = []
        self.sends = {}            # action key -> times sent
        self.fails = {}            # action key -> times it did not do what it should
        self.flags = set()         # one-time steps already done (look-ups, box fills)
        self.search_failed = []    # member-search methods that found nobody
        self.last_search = None
        self.edits_used = set()
        self.docs_wanted = None
        self.last_reply = ""       # the portal's reply to the last action (its messages come here)

    # -- basics
    def val(self, name):
        v = self.data[name]
        if isinstance(v, Stop):
            raise v
        return v

    def help(self, category, note):
        if category not in self.help_categories:
            category = "portal_error"
        return _act("ask_for_help", category=category, note=note)

    def send(self, action):
        self.sent.append(action)
        self.last_reply = str(self.portal.act(action) or "")
        return self.last_reply

    def message(self, r):
        """What the portal last said: the page's MESSAGE line, else its reply to the last action."""
        return r.get("banner") or self.last_reply or ""

    @staticmethod
    def key(r, action):
        return r.get("page", "") + " " + json.dumps(action, sort_keys=True)

    @staticmethod
    def value(r, eid):
        el = (r.get("elements") or {}).get(eid)
        return None if el is None else el.get("value")

    def el(self, r, eid):
        el = (r.get("elements") or {}).get(eid)
        if el is None:
            raise Stop("portal_error", f"the element {eid} is not on page {r.get('page')}")
        return el

    @staticmethod
    def find_el(r, label_re, id_re=None):
        for eid, el in (r.get("elements") or {}).items():
            if re.search(label_re, el.get("label") or "", re.I) or (id_re and re.search(id_re, eid, re.I)):
                return eid
        return None

    # -- plans: (action, check) where check(render_after) says whether it worked
    def click_plan(self, r, eid, check):
        self.el(r, eid)
        return _act("click", element=eid), check

    def next_plan(self, r, eid, to_page):
        return self.click_plan(r, eid, lambda r2: r2.get("page") == to_page)

    def fill_plan(self, r, values):
        for eid, v in values.items():
            el = self.el(r, eid)
            if el.get("kind") in ("select", "box") and el.get("options") and v not in el["options"]:
                raise Stop("portal_error", f"{eid} does not offer '{v}'")

        def check(r2):
            els2 = r2.get("elements") or {}
            return all(eid in els2 and _same(els2[eid].get("value"), v) for eid, v in values.items())
        return _act("fill", values=dict(values)), check

    def box_plan(self, r, eid, want):
        tried = ("boxfill", eid, want)
        if tried in self.flags:   # filling did not set it last time: click it instead
            return self.click_plan(r, eid, lambda r2: _same(self.value(r2, eid), want))
        self.flags.add(tried)
        return self.fill_plan(r, {eid: want})

    def lookup_plan(self, r, eid, flag):
        page = r.get("page")

        def check(r2):
            ok = r2.get("page") == page and not looks_like_error(self.message(r2))
            if ok:
                self.flags.add(flag)
            return ok
        return self.click_plan(r, eid, check)

    # -- main loop
    def run(self):
        while not getattr(self.portal, "ended", None) and len(self.sent) < MAX_ACTIONS:
            r = self.portal.render()
            try:
                action, check = self.decide(r)
                if len(self.sent) == MAX_ACTIONS - 1 and action["tool"] not in ("finish", "ask_for_help"):
                    raise Stop("portal_error", "reached the 45-action limit before the request was submitted")
                key = self.key(r, action)
                if self.sends.get(key, 0) >= 2:
                    raise Stop("portal_error", f"would send the same action a third time: {key}")
            except Stop as s:
                self.send(self.help(s.category, s.note))
                break
            self.sends[key] = self.sends.get(key, 0) + 1
            self.send(action)
            if action["tool"] in ("finish", "ask_for_help"):
                break
            if getattr(self.portal, "ended", None):
                break
            r2 = self.portal.render()
            if check is None or check(r2):
                continue
            if r2.get("dialog"):
                continue          # deal with the popup first; the step is decided again after it
            self.fails[key] = self.fails.get(key, 0) + 1
            stop = self.explain_failure(r2)
            if stop is None and self.fails[key] >= 2:
                stop = Stop("portal_error", f"the same action failed twice: {key}")
            if stop is not None:
                self.send(self.help(stop.category, stop.note))
                break
        return self.sent

    def explain_failure(self, r2):
        """After an action that did not work: a Stop, or None when the script handles it."""
        said = self.message(r2)
        banner = r2.get("banner") or (said if looks_like_error(said) else "")
        if re.search(r"\block", said, re.I):
            return Stop("account_locked", said)                       # step 1: locked out
        if r2.get("page") == "P1" and re.search(r"expir", said, re.I):
            return None                                               # step 1: send a new code
        if r2.get("page") == "P8" and (self.late_reason_el(r2) or re.search(r"reason|\blate\b|has passed|in the past|retro", said, re.I)):
            return Stop("answer_not_in_documents", LATE_NOTE)         # step 14
        if banner:
            return Stop("portal_error", f"message the script does not handle: {banner}")
        return None               # nothing said: try once more; a second failure stops

    def late_reason_el(self, r):
        return self.find_el(r, r"reason|\blate\b", r"reason|late")

    def decide(self, r):
        if r.get("dialog"):
            return self.dialog(r)
        page = r.get("page")
        if page != "P0":
            self.flags.add("past_sign_in")
        handler = getattr(self, "page_" + str(page), None)
        if handler is None:
            raise Stop("portal_error", f"unexpected page {page}")
        return handler(r)

    # -- step 22 (session popup) and step 2 (maintenance popup)
    def dialog(self, r):
        d = r.get("dialog") or ""
        if re.search(r"session|signed out|sign out|time ?out|timed out|inactiv|stay signed", d, re.I):
            # "Session will end" -> Stay signed in; dlg-stay is the id act() takes for it.
            eid = self.find_el(r, r"stay signed in") or "dlg-stay"
            return _act("click", element=eid), (lambda r2: not r2.get("dialog"))
        if re.search(r"maintenance|notice|scheduled", d, re.I):
            eid = self.find_el(r, _CLOSE_RE)
            if not eid:
                raise Stop("portal_error", "a maintenance popup is open and has no close button")
            return _act("click", element=eid), (lambda r2: not r2.get("dialog"))
        raise Stop("portal_error", f"a popup the walk-through does not cover: {d}")

    # -- step 1: sign in and one-time code
    def page_P0(self, r):
        if "past_sign_in" in self.flags:
            raise Stop("portal_error", "signed out partway through; the draft is gone")
        return _act("sign_in"), (lambda r2: r2.get("page") != "P0")

    def page_P1(self, r):
        said = self.message(r)
        if re.search(r"\block", said, re.I):
            raise Stop("account_locked", said)
        if re.search(r"expir", said, re.I):
            return self.click_plan(r, "p1-resend",
                                   lambda r2: r2.get("page") == "P1" and not looks_like_error(self.message(r2)))
        return _act("enter_code"), (lambda r2: r2.get("page") != "P1")

    # -- steps 2-3: home page
    def page_P2(self, r):
        if re.search(r"\bnotice\b|maintenance", "\n".join(r.get("text") or []), re.I):
            eid = self.find_el(r, _CLOSE_RE)
            if not eid:
                raise Stop("portal_error", "a maintenance notice is open and has no close button")
            return self.click_plan(r, eid, lambda r2: not re.search(r"\bnotice\b|maintenance",
                                                                    "\n".join(r2.get("text") or []), re.I))
        return self.next_plan(r, "p2-new", "P3")

    # -- step 4: member search
    def page_P3(self, r):
        none_found = "no member found" in "\n".join(r.get("text") or []).lower()
        if self.last_search and none_found and self.last_search not in self.search_failed:
            self.search_failed.append(self.last_search)
        dob = self.data["dob"]
        # Search results are listed as buttons labelled "Select: Name, DOB, member ID, plan,
        # coverage". Click the one result that matches what was searched: the member ID, or
        # the last name with the date of birth.
        results = self.search_results(r)
        if results and self.last_search and not none_found:
            if self.last_search == "id":
                match = [e for e, lab in results if _ref_key(self.data["member_id"]) in _ref_key(lab)]
            else:
                match = [e for e, lab in results if self.data["last_name"].lower() in lab.lower()
                         and dob in [d for d, _s, _e in find_dates(lab)]]
            if len(match) != 1:
                raise Stop("cannot_identify_member", f"{len(results)} search results, {len(match)} matching the case")
            return self.next_plan(r, match[0], "P4")
        targets = {}
        if self.data["member_id"]:
            targets["id"] = {"p3-member-id": self.data["member_id"]}
        if self.data["last_name"] and dob:
            targets["name"] = {"p3-last-name": self.data["last_name"], "p3-dob": fmt_date(dob)}
        if not targets:
            raise Stop("cannot_identify_member", "no member ID, and no last name with date of birth, in the case")
        remaining = [m for m in targets if m not in self.search_failed]
        if not remaining:
            raise Stop("cannot_identify_member", "no member found by " + " or by ".join(
                {"id": "member ID", "name": "last name and date of birth"}[m] for m in self.search_failed))
        want = targets[remaining[0]]
        stale = [e for e in ("p3-member-id", "p3-last-name", "p3-first-name", "p3-dob")
                 if e not in want and self.value(r, e) not in (None, "")]
        if stale:   # the other search's values are still filled in: Clear first
            return self.click_plan(r, "p3-clear", lambda r2: all(self.value(r2, e) in (None, "") for e in stale))
        diff = {k: v for k, v in want.items() if not _same(self.value(r, k), v)}
        if diff:
            return self.fill_plan(r, diff)
        self.last_search = remaining[0]
        return self.click_plan(r, "p3-search", lambda r2: r2.get("page") == "P4" or bool(self.search_results(r2)) or
                               "no member found" in "\n".join(r2.get("text") or []).lower())

    @staticmethod
    def search_results(r):
        """The member search's result buttons: [(element id, label)] for labels 'Select: ...'."""
        return [(e, el.get("label") or "") for e, el in (r.get("elements") or {}).items()
                if re.match(r"\s*select\s*:", el.get("label") or "", re.I)]

    # -- steps 5-6: member page checks
    def page_P4(self, r):
        lines = list(r.get("text") or []) + [r.get("banner") or ""]
        info = parse_member_page(lines)
        last, dob = self.data["last_name"], self.data["dob"]
        if last and info["name"] and last.lower() not in info["name"].lower():
            raise Stop("cannot_identify_member", f"member page shows {info['name']}, the case is for {last}")
        if dob and info["dob"] and info["dob"] != dob:
            raise Stop("cannot_identify_member", f"member page date of birth {fmt_date(info['dob'])} "
                                                 f"differs from the case {fmt_date(dob)}")
        self.val("dob_check")
        start = self.val("plan_dates")[0]
        why = coverage_problem(info["coverage"], start)
        if why:
            raise Stop("coverage_not_active", why)
        if info["elsewhere"]:
            raise Stop("reviewed_elsewhere", "the member page says therapy requests go to the outside reviewer")
        open_reqs = open_pt_requests(info["requests"])
        if open_reqs:
            raise Stop("open_request_exists", f"PT request {open_reqs[0]['ref']} is already {open_reqs[0]['status']}")
        if self.val("continuation"):
            prev = self.val("prev_ref")
            if _ref_key(prev) not in [_ref_key(q["ref"]) for q in info["requests"]]:
                raise Stop("records_conflict", f"previous reference {prev} from the progress note is not on file for this member")
        return self.next_plan(r, "p4-start", "P5")

    # -- steps 7-8: request details
    def page_P5(self, r):
        cont = self.val("continuation")
        want = {"p5-category": "Physical therapy", "p5-type": "Continuation" if cont else "New request"}
        for eid, v in (("p5-urgency", "Standard"), ("p5-place", "Office")):
            if eid in (r.get("elements") or {}) and self.value(r, eid) != v:
                want[eid] = v
        diff = {k: v for k, v in want.items() if not _same(self.value(r, k), v)}
        if diff:
            return self.fill_plan(r, diff)
        if cont:
            prev = self.val("prev_ref")
            eid = None
            for e, el in (r.get("elements") or {}).items():
                if e not in want and re.search(r"prev|prior|reference|\bref\b", (el.get("label") or "") + " " + e, re.I):
                    eid = e
                    break
            if eid is None:
                raise Stop("portal_error", "Continuation is chosen but there is no previous reference number box")
            if not _same(self.value(r, eid), prev):
                return self.fill_plan(r, {eid: prev})
        return self.next_plan(r, "p5-next", "P6")

    # -- steps 9-10: providers, location, contact
    def page_P6(self, r):
        o, rn = self.val("ordering_npi"), self.val("rendering_npi")
        if not _same(self.value(r, "p6-ordering-npi"), o):
            self.flags.discard("ordering_lookup")
            return self.fill_plan(r, {"p6-ordering-npi": o})
        if "ordering_lookup" not in self.flags:
            return self.lookup_plan(r, "p6-ordering-lookup", "ordering_lookup")
        if o == rn:   # the ordering provider is the one treating: tick the same-as box
            if self.value(r, "p6-same") != "checked":
                return self.box_plan(r, "p6-same", "checked")
        else:
            if self.value(r, "p6-same") == "checked":
                return self.box_plan(r, "p6-same", "unchecked")
            if not _same(self.value(r, "p6-rendering-npi"), rn):
                self.flags.discard("rendering_lookup")
                return self.fill_plan(r, {"p6-rendering-npi": rn})
            if "rendering_lookup" not in self.flags:
                return self.lookup_plan(r, "p6-rendering-lookup", "rendering_lookup")
        want = {"p6-location": self.val("clinic"), "p6-contact-name": self.val("contact_name"),
                "p6-contact-phone": self.val("contact_phone")}
        diff = {k: v for k, v in want.items() if not _same(self.value(r, k), v)}
        if diff:
            return self.fill_plan(r, diff)
        return self.next_plan(r, "p6-next", "P7")

    # -- step 11: diagnosis codes, primary first, Add after each
    def page_P7(self, r):
        codes = self.val("dx_codes")
        added = parse_added_codes(r.get("text") or [])
        for i, code in enumerate(codes):
            if code in added:
                continue
            box, add = ("p7-primary", "p7-add-primary") if i == 0 else ("p7-other", "p7-add-other")
            if not _same(self.value(r, box), code):
                return self.fill_plan(r, {box: code})
            return self.click_plan(r, add, lambda r2, c=code: c in parse_added_codes(r2.get("text") or []))
        return self.next_plan(r, "p7-next", "P8")

    # -- steps 12-14: one PT-TRT line off the plan of care, Add service line before Next
    def page_P8(self, r):
        if self.late_reason_el(r):
            raise Stop("answer_not_in_documents", LATE_NOTE)
        start, end = self.val("plan_dates")
        visits = self.val("visits")
        if (end - start).days + 1 > 90:
            raise Stop("answer_not_in_documents", f"the plan of care runs {(end - start).days + 1} days; the portal allows "
                                                  "90 per request and how to split it is not in the case")
        line = ("PT-TRT", start, end, visits)
        if line not in parse_service_lines(_line_after(r.get("text") or [], "Added lines:")):
            want = {"p8-service": "PT-TRT", "p8-start": fmt_date(start), "p8-end": fmt_date(end), "p8-visits": str(visits)}
            diff = {k: v for k, v in want.items() if not _same(self.value(r, k), v)}
            if diff:
                return self.fill_plan(r, diff)
            return self.click_plan(r, "p8-add", lambda r2: line in parse_service_lines(
                _line_after(r2.get("text") or [], "Added lines:")))
        return self.next_plan(r, "p8-next", "P9")

    # -- step 15: questions
    # Questions page labels -> (case value, typed as a date?). S1 fills by label and adds the
    # two Continuation questions; S2 adds the prior-PT question.
    _QUESTIONS = [(r"date of the initial evaluation", "eval_date", True),
                  (r"date the referral was signed", "referral_date", True),
                  (r"include a home program", "home", False),
                  (r"home program start date", "home_start", True),
                  (r"visits used under the previous request", "visits_used", False),          # S1
                  (r"date of the most recent progress note", "progress_date", True),          # S1
                  (r"physical therapy at another practice in the past 12 months", "prior_pt", False)]  # S2

    def page_P9(self, r):
        els = r.get("elements") or {}
        questions = {}
        for eid, el in els.items():
            for pat, name, is_date in self._QUESTIONS:
                if re.search(pat, el.get("label") or "", re.I):
                    questions[name] = (eid, is_date)
                    break
        if "home" in questions and self.val("home") == "Yes":
            self.val("home_start")          # stop before filling anything if the start date is missing
        want = {}
        for name, (eid, is_date) in questions.items():
            v = self.val(name)
            if v is not None:
                want[eid] = fmt_date(v) if is_date else str(v)
        diff = {k: v for k, v in want.items() if not _same(self.value(r, k), v)}
        if diff:
            return self.fill_plan(r, diff)
        if "home" in questions and self.val("home") == "Yes" and "home_start" not in questions:
            raise Stop("portal_error", "the home program start date box is not on page P9")
        return self.next_plan(r, "p9-next", "P10")

    # -- steps 16-17: upload each document, pick its type, then Add to request on each
    def page_P10(self, r):
        lines = r.get("text") or []
        info = parse_docs_page(lines)
        docs = self.case.get("documents") or {}
        # Always the referral and the eval/POC (step 16). On a Continuation the progress
        # note goes too when the upload box offers it; anything the page lists as required
        # is added below.
        wanted = ["referral", "plan_of_care"]
        offered = ((r.get("elements") or {}).get("p10-file") or {}).get("options") or []
        if self.val("continuation") and "progress_note" in offered:
            wanted.append("progress_note")
        for item in info["required"]:
            d = doc_for_required(item)
            if d is None:
                raise Stop("document_missing", f"the portal requires '{item}', which the case does not have")
            if d not in wanted:
                wanted.append(d)
        for d in wanted:
            if not str(docs.get(d) or "").strip():
                raise Stop("document_missing", f"the {d.replace('_', ' ')} is not in the case")
        self.docs_wanted = wanted
        for d in wanted:
            if d in info["included"]:
                continue
            if d not in info["uploaded"]:
                opts = self.el(r, "p10-file").get("options") or []
                if opts and d not in opts:
                    raise Stop("document_missing", f"the {d.replace('_', ' ')} is not offered for upload")
                if DOC_TYPE_FOR[d] not in self.doc_types:
                    raise Stop("portal_error", f"document type '{DOC_TYPE_FOR[d]}' is not offered")
                return (_act("upload", document_id=d, document_type=DOC_TYPE_FOR[d]),
                        lambda r2, d=d: d in parse_docs_page(r2.get("text") or [])["uploaded"])
            eid = self.add_to_request_el(r, d)
            return self.click_plan(r, eid, lambda r2, d=d: d in parse_docs_page(r2.get("text") or [])["included"])
        return self.next_plan(r, "p10-next", "P11")

    def add_to_request_el(self, r, d):
        cands = [(e, el.get("label") or "") for e, el in (r.get("elements") or {}).items()
                 if re.search(r"add to request", el.get("label") or "", re.I)]
        words = [d, d.replace("_", " "), DOC_TYPE_FOR[d].lower()]
        match = [e for e, lab in cands if any(w in e.lower() or w in lab.lower() for w in words)]
        if len(match) == 1:
            return match[0]
        if not match and len(cands) == 1:
            return cands[0][0]
        raise Stop("portal_error", f"cannot find the one Add to request button for the {d.replace('_', ' ')}")

    # -- steps 18-20: check the review page, Edit links to fix, confirm, Submit
    def page_P11(self, r):
        rev = parse_review(r.get("text") or [])
        for link, what in self.review_mismatches(rev):
            if link in self.edits_used:
                raise Stop("portal_error", f"the review page still shows the wrong {what} after fixing it")
            self.edits_used.add(link)
            return self.click_plan(r, link, lambda r2: r2.get("page") != "P11")
        if self.value(r, "p11-confirm") != "checked":
            return self.box_plan(r, "p11-confirm", "checked")
        return self.next_plan(r, "p11-submit", "P12")

    def review_mismatches(self, rev):
        bad = []
        cont = self.val("continuation")
        start, end = self.val("plan_dates")
        n_docs = len(self.docs_wanted or ["referral", "plan_of_care"])
        if not _same(rev.get("Service category"), "Physical therapy"):
            bad.append(("p11-edit-p5", "service category"))
        rtype = rev.get("Request type") or ""
        if not rtype.startswith("Continuation" if cont else "New request") or \
                (cont and _ref_key(self.val("prev_ref")) not in _ref_key(rtype)):
            bad.append(("p11-edit-p5", "request type"))
        o, rn = self.val("ordering_npi"), self.val("rendering_npi")
        contact = rev.get("Contact") or ""
        if (_digits(rev.get("Ordering provider NPI")) != o or _digits(rev.get("Rendering provider NPI")) != rn
                or not _same(rev.get("Location"), self.val("clinic"))
                or self.val("contact_name").lower() not in contact.lower()
                or _digits(self.val("contact_phone")) not in _digits(contact)):
            bad.append(("p11-edit-p6", "providers or contact"))
        codes = [c.strip().upper() for c in (rev.get("Diagnosis codes") or "").split(",") if c.strip()]
        if codes != self.val("dx_codes"):
            bad.append(("p11-edit-p7", "diagnosis codes"))
        if parse_service_lines(rev.get("Service lines")) != [("PT-TRT", start, end, self.val("visits"))]:
            bad.append(("p11-edit-p8", "service line"))
        m = re.search(r"\d+", rev.get("Documents included") or "")
        if not m or int(m.group()) != n_docs:
            bad.append(("p11-edit-p10", "documents included"))
        return bad

    # -- step 21: copy the reference number off the confirmation
    def page_P12(self, r):
        txt = "\n".join(r.get("text") or [])
        m = re.search(r"reference (?:number|#|no\.?)\s*[:#]?\s*([A-Z0-9][A-Z0-9-]*)", txt, re.I)
        if not m:
            raise Stop("portal_error", "no reference number on the confirmation page")
        return _act("finish", reference_number=m.group(1)), None


def run(case, portal):
    """Submit one prior authorization request by following the walk-through; returns the
    list of actions sent to portal.act()."""
    return _Runner(case, portal).run()


# ---------------------------------------------------------------- self-test (made-up text)

if __name__ == "__main__":
    D = dt.date
    REFERRAL = ("Referral / order\nPt: Pat Sample   DOB 02/03/1961\nOrder date: 11/18/2026\n"
                "Dx: M62.81 muscle weakness; QKZ1.4 lumbar strain (primary)\n"
                "Physical therapy evaluate and treat, 2x/wk x 6 wks\n"
                "Ordering: Dr. Lee Rowan MD  NPI 1234567893\nSigned electronically 11/19/2026")
    POC = ("Evaluation and Plan of Care - 11/20/2026\nHx: low back pain x 3 wks after lifting\n"
           "Freq 2x/week for 6 weeks; start 12/01/2026 through 01/09/2027\nUnits per visit: 3\n"
           "HEP issued, start 12/02/2026\nTherapist: Sam Doe, DPT NPI 1987654325 | Clinic: Example PT East")
    POC2 = ("Initial eval 11/21/26\nFrequency: 3 visits per week\nDuration: 4 weeks\n"
            "Plan dates: Dec 8, 2026 - Jan 4, 2027\nNo home program\nLocation: Main clinic, 12 Main St\n"
            "Rendering PT NPI: 1987654325")
    PROGRESS = "Progress note 01/05/2027\nVisits used: 11 of 12\nPrevious auth #: EH-48213"

    # dates in several spellings
    assert parse_date("12/8/2026") == D(2026, 12, 8)
    assert parse_date("2026-12-08") == D(2026, 12, 8)
    assert parse_date("Dec 8, 2026") == D(2026, 12, 8)
    assert parse_date("8 December 2026") == D(2026, 12, 8)
    assert parse_date("02/03/61") == D(1961, 2, 3)
    assert parse_date("13/45/2026") is None and parse_date("NPI 1234567893") is None
    assert [d for d, _s, _e in find_dates("12/01/2026-01/09/2027")] == [D(2026, 12, 1), D(2027, 1, 9)]
    assert fmt_date(D(2026, 1, 9)) == "01/09/2026"

    # referral: codes (primary first, no period), NPI, signed date
    assert parse_dx_codes(REFERRAL) == ["QKZ14", "M6281"]
    assert parse_dx_codes("Dx: S83.511A knee; Dr.Lee 12.5 mg") == ["S83511A"]
    assert pick_npi(REFERRAL, "1234567893", "ordering provider", r"MD", r"PT") == "1234567893"
    assert pick_npi(REFERRAL, "", "ordering provider", r"MD", r"PT") == "1234567893"
    try:
        pick_npi(REFERRAL, "1111111111", "ordering provider", r"MD", r"PT")
        raise AssertionError("NPI conflict not caught")
    except Stop as s:
        assert s.category == "records_conflict"
    assert parse_referral_date(REFERRAL, D(1961, 2, 3)) == D(2026, 11, 19)
    assert parse_referral_date("Rx for PT\nDOB 02/03/1961\n11/18/2026 Dr. Rowan") == D(2026, 11, 18)

    # plan of care: eval date, frequency, dates, home program, clinic
    assert parse_eval_date(POC) == D(2026, 11, 20)
    assert parse_eval_date(POC2) == D(2026, 11, 21)
    assert parse_eval_date("Re-eval 12/20/2026\nNext eval 01/10/2027") is None
    assert parse_frequency(POC) == (2, 6)
    assert parse_frequency(POC2) == (3, 4)
    assert parse_frequency("Plan: twice weekly x 8 wks") == (2, 8)
    assert parse_frequency("PT 2/wk for 10 weeks, total 20 visits") == (2, 10)
    assert parse_total_visits("PT 2/wk for 10 weeks, total 20 visits") == [20]
    for ranged in ("Freq 2-3x/wk x 6 wks", "2x/wk for 6-8 weeks"):
        try:
            parse_frequency(ranged)
            raise AssertionError("range not caught")
        except Stop as s:
            assert s.category == "answer_not_in_documents"
    try:
        parse_frequency("2x/wk x 6 wks\nFrequency 3x/week")
        raise AssertionError("frequency conflict not caught")
    except Stop as s:
        assert s.category == "records_conflict"
    assert parse_plan_dates(POC) == (D(2026, 12, 1), D(2027, 1, 9))
    assert parse_plan_dates(POC2) == (D(2026, 12, 8), D(2027, 1, 4))
    assert parse_plan_dates("Start of care 12/03/2026\nPOC thru 01/14/2027\nHEP start 12/05/2026") == \
        (D(2026, 12, 3), D(2027, 1, 14))
    assert parse_home_program(POC) == ("Yes", D(2026, 12, 2))
    assert parse_home_program(POC2) == ("No", None)
    assert parse_home_program("Home exercise program: none") == ("No", None)
    assert parse_home_program("HEP: yes") == ("Yes", None)
    assert parse_home_program("Pain 4/10") == (None, None)
    assert parse_clinic(POC) == "East clinic"
    assert parse_clinic(POC2) == "Main clinic"
    assert parse_clinic("Seen at 40 East Ave") is None
    assert pick_npi(POC2, "", "rendering therapist", r"\bPT\b", r"\bMD\b") == "1987654325"

    # progress note, birth dates, names
    assert parse_previous_ref(PROGRESS) == "EH-48213"
    assert parse_previous_ref("Prior REF-88123 approved 10/01/2026") == "REF-88123"
    assert parse_previous_ref("Visits used 6 of 12") is None
    assert dob_mentions(REFERRAL) == [D(1961, 2, 3)]
    assert last_name("Pat Q. Sample Jr.") == "Sample" and last_name("Sample, Pat") == "Sample"

    # the whole case read at once
    case = {"header": {"patient_name": "Pat Sample", "date_of_birth": "1961-02-03", "member_id": "EXH0001",
                       "contact_name": "Robin Clerk", "contact_phone": "555-010-0100",
                       "ordering_npi": "1234567893", "rendering_npi": "1987654325"},
            "documents": {"referral": REFERRAL, "plan_of_care": POC, "extra": "Intake form DOB 09/09/1999"}}
    data = parse_case(case)
    assert data["visits"] == 12 and data["clinic"] == "East clinic" and data["dob_check"] is True
    assert data["continuation"] is False and isinstance(data["prev_ref"], Stop)
    assert data["prev_ref"].category == "document_missing"
    case["documents"]["plan_of_care"] = ""
    assert parse_case(case)["visits"].category == "document_missing"

    # portal page text readers
    member = ["Member: Pat Sample", "Date of birth: 02/03/1961", "Member ID: EXH0001", "Plan: Sample Gold",
              "Coverage: Active 01/01/2026 to 12/31/2027", "Therapy requests: Reviewed here", "Requests on file:",
              "  EH-48213 | PT-TRT | 10/01/2026 to 11/30/2026 | 12 visits | Approved",
              "  EH-50001 | PT-TRT | 12/01/2026 to 01/30/2027 | 8 visits | In review"]
    info = parse_member_page(member)
    assert info["dob"] == D(1961, 2, 3) and not info["elsewhere"] and len(info["requests"]) == 2
    assert [q["ref"] for q in open_pt_requests(info["requests"])] == ["EH-50001"]
    assert parse_member_page(["Physical, occupational and speech therapy requests for this plan are reviewed by "
                              "Sample Review Partners. Do not submit them here."])["elsewhere"]
    assert coverage_problem("Active 01/01/2026 to 12/31/2027", D(2026, 12, 1)) is None
    assert coverage_problem("Active through 11/30/2026", D(2026, 12, 1))
    assert coverage_problem("Terminated 10/31/2026", D(2026, 12, 1))
    assert coverage_problem("Active", D(2026, 12, 1)) is None
    assert parse_added_codes(["Enter codes without the period.", "Added codes: QKZ14 (Lumbar strain), M6281 (Weakness)"]) \
        == ["QKZ14", "M6281"]
    assert parse_service_lines("PT-TRT 12/01/2026 to 01/09/2027, 12 visits") == \
        [("PT-TRT", D(2026, 12, 1), D(2027, 1, 9), 12)]
    docs = parse_docs_page(["Required for this request: Referral or order, Evaluation and plan of care",
                            "Uploaded files: referral (Referral or order)", "Included in this request: none"])
    assert docs["uploaded"] == ["referral"] and docs["included"] == []
    assert [doc_for_required(x) for x in docs["required"]] == ["referral", "plan_of_care"]
    assert parse_review(["Documents included: 2"])["Documents included"] == "2"
    assert looks_like_error("Invalid NPI.") and not looks_like_error("A new code was sent.")
    # v2 rules (S1, S2), on made-up text
    assert parse_visits_used(PROGRESS) == 11
    assert parse_visits_used("Visits completed under this authorization: 9") == 9
    assert parse_visits_used("7 of 10 visits used") == 7
    assert parse_progress_date(PROGRESS) == D(2027, 1, 5)
    assert parse_progress_date("Progress report\nDOB 02/03/1961\nDate of report: Jan 6, 2027") == D(2027, 1, 6)
    assert parse_prior_pt("Prior PT: yes, 6 visits at another practice, ended 3 months ago; no PT since.") == "Yes"
    assert parse_prior_pt("No prior PT.") == "No" and parse_prior_pt("No PT before this episode.") == "No"
    assert parse_prior_pt("Prior PT: yes, at another clinic 3 years ago") == "No"
    assert parse_prior_pt("Pain 4/10 with stairs") == "Not stated"
    for unclear in ("Prior PT: yes, 3 months ago", "Prior PT: yes, at another practice"):
        try:
            parse_prior_pt(unclear)
            raise AssertionError("unclear prior PT not caught")
        except Stop as s:
            assert s.category == "answer_not_in_documents"
    print("self-test passed")
