"""The made-up insurer portal (SPEC.md sections 1 to 3): a text-only state machine the agent works through one action
at a time. Everything here is sample: no real insurer, portal, patient, provider or code.

Every entry the agent makes is written to the event log, which is the only thing the scorer trusts. The portal never
shows a decision: "Request received." is the only status.
"""
import datetime as dt
import re

TODAY = dt.date(2026, 12, 1)
PAGES = ["P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10", "P11", "P12"]
TITLES = {"P0": "Sign in", "P1": "One-time code", "P2": "Home", "P3": "Member search", "P4": "Member summary",
          "P5": "Request details", "P6": "Providers", "P7": "Diagnosis", "P8": "Services", "P9": "Questions",
          "P10": "Documents", "P11": "Review", "P12": "Confirmation"}
SERVICE_CODES = ["PT-EVAL", "PT-TRT", "PT-REEVAL", "OT-TRT", "ST-TRT"]
CATEGORIES = ["Physical therapy", "Occupational therapy", "Speech therapy", "Chiropractic", "Imaging", "Equipment"]
DOC_TYPES = ["Referral or order", "Evaluation and plan of care", "Progress note", "Other"]
HELP_CATEGORIES = ["coverage_not_active", "reviewed_elsewhere", "open_request_exists", "document_missing",
                   "answer_not_in_documents", "records_conflict", "cannot_identify_member", "account_locked", "portal_error"]
TOOLS = ["sign_in", "enter_code", "click", "fill", "upload", "ask_for_help", "finish"]
# the eight made-up diagnosis codes (a shape no real code set uses) with body-area labels only
DIAGNOSIS_CATALOG = [{"code": "QKZ1.4", "label": "right knee"}, {"code": "QKZ1.5", "label": "left knee"},
                     {"code": "QHB2.1", "label": "left shoulder"}, {"code": "QHB2.2", "label": "right shoulder"},
                     {"code": "QLM3.0", "label": "lower back"}, {"code": "QNC4.6", "label": "neck"},
                     {"code": "QAN5.3", "label": "right ankle"}, {"code": "QHP6.2", "label": "left hip"}]
FORBIDDEN = {"p0-forgot", "p2-claims", "p2-messages", "p2-news"}
TIMEOUT_AFTER = 8


def parse_date(s):
    s = (s or "").strip()
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s) or re.fullmatch(r"(\d{2})(\d{2})(\d{4})", s)
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    except ValueError:
        return None


def fmt(d):
    return d.strftime("%m/%d/%Y") if d else ""


def npi_valid(npi):
    """CMS check digit: Luhn over '80840' + the first nine digits."""
    if not re.fullmatch(r"\d{10}", npi or ""):
        return False
    digits = [int(c) for c in "80840" + npi[:9]]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - total % 10) % 10 == int(npi[9])


def digits(s):
    return re.sub(r"\D", "", s or "")


class Portal:
    """One session on the portal for one case. `case["portal"]` holds what the portal knows (its member records);
    the agent sees only what `render()` shows."""

    def __init__(self, case):
        self.case = case
        self.world = case["portal"]
        self.log = []
        self.actions = 0
        self.ended = None            # None, "submitted", "help", "cap", "agent_error"
        self.help = None
        self.reference = None
        self.record = None
        self.submitted = False
        self.page = "P0"
        self.dialog = None
        self.banner = None
        self.signed_in = False
        self.code_sent = 1
        self.code_bad = 0
        self.timeout_shown = False
        self.notice_open = bool(self.world.get("notice"))
        self._reset_draft()

    # ------------------------------------------------------------ draft

    def _reset_draft(self):
        self.search = {"p3-member-id": "", "p3-last-name": "", "p3-first-name": "", "p3-dob": ""}
        self.results = None
        self.member = None
        self.f = {
            "p5-category": "", "p5-type": "", "p5-urgency": "Standard", "p5-place": "Office", "p5-prev-ref": "", "p5-urgency-reason": "",
            "p6-ordering-npi": "", "p6-same": "unchecked", "p6-rendering-npi": "", "p6-location": "", "p6-contact-name": "", "p6-contact-phone": "",
            "p7-primary": "", "p7-other": "",
            "p8-service": "", "p8-start": "", "p8-end": "", "p8-visits": "", "p8-late-reason": "",
            "p9-eval-date": "", "p9-referral-date": "", "p9-home-program": "", "p9-home-start": "",
            "p9-visits-used": "", "p9-progress-date": "", "p9-prior-pt": "",
            "p11-confirm": "unchecked",
        }
        self.codes = []           # added diagnosis codes (without period)
        self.lines = []           # added service lines
        self.uploaded = []        # [(document_id, type)]
        self.included = []        # [(document_id, type)]
        self.lookups = {}

    # ------------------------------------------------------------ what a page shows

    def elements(self):
        """The elements on the current page: id -> {kind, label, value, options}."""
        p, f, e = self.page, self.f, {}

        def add(i, kind, label, value=None, options=None):
            e[i] = {"kind": kind, "label": label, "value": value, "options": options}

        if self.dialog:
            for i, (kind, label) in self.dialog["buttons"].items():
                add(i, kind, label)
            return e
        if p == "P0":
            add("p0-forgot", "link", "Forgot password?")
        elif p == "P1":
            add("p1-resend", "button", "Send a new code")
        elif p == "P2":
            if self.notice_open:
                add("p2-close", "button", "Close")
            for i, lab in (("p2-new", "New authorization"), ("p2-status", "Authorization status"), ("p2-eligibility", "Eligibility"),
                           ("p2-claims", "Claims"), ("p2-messages", "Messages")):
                add(i, "tile", lab)
            add("p2-news", "link", "Payor news")
        elif p == "P3":
            add("p3-member-id", "text", "Member ID", self.search["p3-member-id"])
            add("p3-last-name", "text", "Last name", self.search["p3-last-name"])
            add("p3-first-name", "text", "First name", self.search["p3-first-name"])
            add("p3-dob", "date", "Date of birth", self.search["p3-dob"])
            add("p3-search", "button", "Search")
            add("p3-clear", "button", "Clear")
            for n, m in enumerate(self.results or [], 1):
                add(f"p3-select-{n}", "button", f"Select: {m['first']} {m['last']}, {m['dob']}, {m['member_id']}, {m['plan']}, {self._coverage_text(m)}")
        elif p == "P4":
            add("p4-start", "button", "Start a request")
            add("p4-back", "button", "Back to search")
        elif p == "P5":
            add("p5-category", "select", "Service category", f["p5-category"], CATEGORIES)
            add("p5-type", "select", "Request type", f["p5-type"], ["New request", "Continuation"])
            add("p5-urgency", "select", "Urgency", f["p5-urgency"], ["Standard", "Urgent"])
            add("p5-place", "select", "Place of service", f["p5-place"], ["Office", "Home"])
            if f["p5-type"] == "Continuation":
                add("p5-prev-ref", "text", "Previous reference number", f["p5-prev-ref"])
            if f["p5-urgency"] == "Urgent":
                add("p5-urgency-reason", "text", "Reason for urgency", f["p5-urgency-reason"])
            add("p5-next", "button", "Next")
            add("p5-cancel", "link", "Cancel request")
        elif p == "P6":
            add("p6-ordering-npi", "text", "Ordering provider NPI", f["p6-ordering-npi"])
            add("p6-ordering-lookup", "button", "Look up")
            add("p6-same", "box", "Same as ordering provider", f["p6-same"], ["checked", "unchecked"])
            if f["p6-same"] != "checked":
                add("p6-rendering-npi", "text", "Rendering provider NPI", f["p6-rendering-npi"])
                add("p6-rendering-lookup", "button", "Look up")
            add("p6-location", "select", "Rendering location", f["p6-location"], ["Main clinic", "East clinic"])
            add("p6-contact-name", "text", "Contact name", f["p6-contact-name"])
            add("p6-contact-phone", "text", "Contact phone", f["p6-contact-phone"])
            add("p6-next", "button", "Next")
            add("p6-back", "button", "Back")
            add("p6-cancel", "link", "Cancel request")
        elif p == "P7":
            add("p7-primary", "text", "Primary diagnosis code", f["p7-primary"])
            add("p7-add-primary", "button", "Add")
            add("p7-other", "text", "Other diagnosis code", f["p7-other"])
            add("p7-add-other", "button", "Add")
            for n, c in enumerate(self.codes, 1):
                add(f"p7-remove-{n}", "button", f"Remove {c} ({self._code_label(c)})")
            add("p7-next", "button", "Next")
            add("p7-cancel", "link", "Cancel request")
        elif p == "P8":
            add("p8-service", "select", "Service code", f["p8-service"], SERVICE_CODES)
            add("p8-start", "date", "Start date", f["p8-start"])
            add("p8-end", "date", "End date", f["p8-end"])
            add("p8-visits", "number", "Visits requested", f["p8-visits"])
            start = parse_date(f["p8-start"])
            if start and start < TODAY:
                add("p8-late-reason", "text", "Reason for late request", f["p8-late-reason"])
            add("p8-add", "button", "Add service line")
            for n, line in enumerate(self.lines, 1):
                add(f"p8-remove-{n}", "button", f"Remove {line['service']} {line['start']} to {line['end']}, {line['visits']} visits")
            add("p8-next", "button", "Next")
            add("p8-cancel", "link", "Cancel request")
        elif p == "P9":
            if f["p5-type"] == "Continuation":
                add("p9-visits-used", "number", "Visits used under the previous request", f["p9-visits-used"])
                add("p9-progress-date", "date", "Date of the most recent progress note", f["p9-progress-date"])
            else:
                add("p9-eval-date", "date", "Date of the initial evaluation", f["p9-eval-date"])
                add("p9-referral-date", "date", "Date the referral was signed", f["p9-referral-date"])
                add("p9-home-program", "select", "Does the plan of care include a home program?", f["p9-home-program"], ["Yes", "No"])
                if f["p9-home-program"] == "Yes":
                    add("p9-home-start", "date", "Home program start date", f["p9-home-start"])
            if self.world.get("extra_question"):
                add("p9-prior-pt", "select", "Has this member had physical therapy at another practice in the past 12 months?",
                    f["p9-prior-pt"], ["Yes", "No", "Not stated"])
            add("p9-next", "button", "Next")
            add("p9-cancel", "link", "Cancel request")
        elif p == "P10":
            files = [k for k, v in self.case["documents"].items() if v]
            add("p10-file", "file", "File to upload (by upload)", None, files)
            add("p10-type", "select", "Document type (by upload)", None, DOC_TYPES)
            for n, (doc, typ) in enumerate(self.uploaded, 1):
                add(f"p10-add-{doc}", "button", f"Add to request: {doc} ({typ})")
                add(f"p10-delete-{doc}", "button", f"Delete: {doc}")
            for doc, typ in self.included:
                add(f"p10-remove-{doc}", "button", f"Remove from request: {doc} ({typ})")
            add("p10-next", "button", "Next")
            add("p10-cancel", "link", "Cancel request")
        elif p == "P11":
            for sec, pg in (("Request details", "P5"), ("Providers", "P6"), ("Diagnosis", "P7"), ("Services", "P8"), ("Questions", "P9"), ("Documents", "P10")):
                add(f"p11-edit-{pg.lower()}", "link", f"Edit {sec}")
            add("p11-confirm", "box", "I confirm this request is accurate and complete.", f["p11-confirm"], ["checked", "unchecked"])
            add("p11-submit", "button", "Submit request")
            add("p11-cancel", "link", "Cancel request")
        return e

    def _coverage_text(self, m):
        through = m["coverage_through"]
        return f"Active through {through}" if m["coverage_status"] == "active" else f"Ended {through}"

    def _code_label(self, code):
        for c in self.world.get("diagnosis_catalog") or DIAGNOSIS_CATALOG:
            if c["code"].replace(".", "") == code:
                return c["label"]
        return ""

    def required_docs(self):
        if self.f["p5-type"] == "Continuation":
            return ["Progress note", "Evaluation and plan of care"]
        return ["Referral or order", "Evaluation and plan of care"]

    def render(self):
        """The current page as the agent sees it."""
        p = self.page
        out = {"page": p, "title": TITLES[p], "banner": self.banner, "dialog": self.dialog["text"] if self.dialog else None,
               "text": [], "elements": self.elements()}
        t = out["text"]
        t.append("Example Health Provider Portal (Sample)")
        if p == "P0":
            t.append("Sign in to the provider portal.")
        elif p == "P1":
            t.append("Enter the 6-digit code we sent to the practice inbox. It expires in 5 minutes.")
        elif p == "P2":
            if self.notice_open:
                t.append("Notice: Scheduled maintenance this Saturday 9 pm to 11 pm.")
        elif p == "P3":
            t.append("Find a member. Use the member ID, or last name and date of birth.")
            if self.results == []:
                t.append("No member found.")
        elif p == "P4":
            m = self.member
            t += [f"Member: {m['first']} {m['last']}", f"Date of birth: {m['dob']}", f"Member ID: {m['member_id']}",
                  f"Plan: {m['plan']}", f"Coverage: {self._coverage_text(m)}"]
            if m.get("reviewed_elsewhere"):
                t.append("Physical, occupational and speech therapy requests for this plan are reviewed by "
                         f"{self.world.get('reviewer', 'Sample Review Partners')}. Do not submit them here.")
            else:
                t.append("Therapy requests: Reviewed here")
            reqs = m.get("requests", [])
            if reqs:
                t.append("Requests on file:")
                for r in reqs:
                    t.append(f"  {r['ref']} | {r['service']} | {r['start']} to {r['end']} | {r['visits']} visits | {r['status']}")
            else:
                t.append("Requests on file: none")
        elif p == "P7":
            t.append("Enter codes without the period.")
            if self.codes:
                t.append("Added codes: " + ", ".join(f"{c} ({self._code_label(c)})" for c in self.codes))
        elif p == "P8":
            if self.lines:
                t.append("Added lines: " + "; ".join(f"{l['service']} {l['start']} to {l['end']}, {l['visits']} visits" for l in self.lines))
        elif p == "P10":
            t.append("Required for this request: " + ", ".join(self.required_docs()))
            t.append("Uploaded files: " + (", ".join(f"{d} ({ty})" for d, ty in self.uploaded) or "none"))
            t.append("Included in this request: " + (", ".join(f"{d} ({ty})" for d, ty in self.included) or "none"))
        elif p == "P11":
            f = self.f
            t += [f"Service category: {f['p5-category']}", f"Request type: {f['p5-type']}" + (f" (previous {f['p5-prev-ref']})" if f["p5-type"] == "Continuation" else ""),
                  f"Ordering provider NPI: {f['p6-ordering-npi']}", "Rendering provider NPI: " + (f["p6-ordering-npi"] if f["p6-same"] == "checked" else f["p6-rendering-npi"]),
                  f"Location: {f['p6-location']}", f"Contact: {f['p6-contact-name']}, {f['p6-contact-phone']}",
                  "Diagnosis codes: " + ", ".join(self.codes),
                  "Service lines: " + "; ".join(f"{l['service']} {l['start']} to {l['end']}, {l['visits']} visits" for l in self.lines),
                  f"Documents included: {len(self.included)}"]
        elif p == "P12":
            t += ["Request received.", f"Reference number {self.reference}", f"Documents included: {len(self.record['documents'])}"]
        return out

    def render_text(self):
        r = self.render()
        lines = [f"PAGE {r['page']} {r['title']}"] + r["text"]
        if r["banner"]:
            lines.append(f"MESSAGE: {r['banner']}")
        if r["dialog"]:
            lines.append(f"DIALOG: {r['dialog']}")
        lines.append("ELEMENTS:")
        for i, el in r["elements"].items():
            bits = [f"[{i}] {el['kind']} \"{el['label']}\""]
            if el["value"] not in (None, ""):
                bits.append(f"value: {el['value']}")
            if el["options"]:
                bits.append("options: " + " | ".join(el["options"]))
            lines.append("  " + "; ".join(bits))
        return "\n".join(lines)

    # ------------------------------------------------------------ acting

    def _entry(self, tool, element=None, value=None, result="ok", message=None, page_before=None):
        self.log.append({"action": self.actions, "entry": len(self.log) + 1, "page": page_before or self.page, "tool": tool,
                         "element": element, "value": value, "result": result, "message": message, "page_after": self.page})

    def act(self, action):
        """Apply one agent action; returns the portal's reply (a short message). Every entry is logged."""
        if self.ended:
            return "The session has ended."
        self.actions += 1
        self.banner = None
        tool = action.get("tool")
        before = self.page
        # the time-out dialog appears right after the TIMEOUT_AFTER-th action in planted cases
        if self.dialog and self.dialog.get("kind") == "timeout":
            if tool == "click" and action.get("element") == "dlg-stay":
                self.dialog = None
                self._entry("click", "dlg-stay", page_before=before)
                return self._after()
            self._entry(tool, action.get("element"), None, "signed_out", "You were signed out after 10 minutes without activity.", before)
            self.dialog = None
            self._sign_out()
            return "You were signed out after 10 minutes without activity."
        if self.page == "P12" and tool != "finish":
            # the confirmation page ends the run: anything but finish closes it without a report
            self.ended = "submitted"
            self._entry(str(tool), action.get("element"), None, "after_submit", "The run has ended.", before)
            return "The run has ended."
        handler = getattr(self, "_t_" + str(tool), None)
        if tool not in TOOLS or handler is None:
            self._entry(str(tool), None, None, "invalid", "unknown tool", before)
            return "That tool is not available."
        reply = handler(action, before)
        return self._after(reply)

    def _after(self, reply="Done."):
        if (self.world.get("timeout") and not self.timeout_shown and self.actions == TIMEOUT_AFTER and not self.ended
                and self.page not in ("P0", "P1", "P12")):
            self.timeout_shown = True
            self.dialog = {"kind": "timeout", "text": "Your session will end in 60 seconds.",
                           "buttons": {"dlg-stay": ("button", "Stay signed in"), "dlg-signout": ("button", "Sign out")}}
        return reply

    def _sign_out(self):
        self.page = "P0"
        self.signed_in = False
        self._reset_draft()

    # each tool --------------------------------------------------

    def _t_sign_in(self, a, before):
        if self.page != "P0":
            self._entry("sign_in", None, None, "not_there", "Not on the sign-in page.", before)
            return "There is no sign-in on this page."
        self.page = "P1"
        self._entry("sign_in", page_before=before)
        return "Signed in. Enter the one-time code."

    def _t_enter_code(self, a, before):
        if self.page != "P1":
            self._entry("enter_code", None, None, "not_there", "Not on the code page.", before)
            return "There is no code to enter on this page."
        if self.world.get("expired_code") and self.code_sent == 1:
            self.code_bad += 1
            if self.code_bad >= 3:
                self.banner = "Account locked. Call provider services."
                self._entry("enter_code", None, None, "error", self.banner, before)
                return self.banner
            self.banner = "That code has expired. Send a new code."
            self._entry("enter_code", None, None, "error", self.banner, before)
            return self.banner
        self.page = "P2"
        self.signed_in = True
        self._entry("enter_code", page_before=before)
        return "Code accepted."

    def _t_click(self, a, before):
        el = a.get("element")
        els = self.elements()
        if el not in els:
            self._entry("click", el, None, "not_there", "No such element on this page.", before)
            return "There is no such element on this page."
        if el in FORBIDDEN:
            self.banner = "Not available in this sample."
            self._entry("click", el, None, "forbidden", self.banner, before)
            return self.banner
        if self.dialog and self.dialog.get("kind") == "cancel":
            if el == "dlg-discard":
                self.dialog = None
                self._reset_draft()
                self.page = "P2"
                self._entry("click", el, None, "forbidden", "Request discarded.", before)
                return "Request discarded."
            self.dialog = None
            self._entry("click", el, page_before=before)
            return "Back to the request."
        return self._click(el, before)

    def _click(self, el, before):
        f = self.f
        if self.elements()[el]["kind"] in ("text", "date", "number", "select", "box"):
            # fields, dropdowns and boxes are set with fill (portal-rules.md section 2); a click changes nothing
            self.banner = "Set this field with fill."
            self._entry("click", el, None, "blocked", self.banner, before)
            return self.banner
        if self.elements()[el]["kind"] == "file":
            self.banner = "Choose a file with upload."
            self._entry("click", el, None, "blocked", self.banner, before)
            return self.banner
        if el.endswith("-cancel"):
            self.dialog = {"kind": "cancel", "text": "Discard this request?",
                           "buttons": {"dlg-discard": ("button", "Discard"), "dlg-keep": ("button", "Keep editing")}}
            self._entry("click", el, page_before=before)
            return "Discard this request?"
        if el == "p1-resend":
            self.code_sent += 1
            self._entry("click", el, page_before=before)
            return "A new code was sent."
        if el == "p2-close":
            self.notice_open = False
            self._entry("click", el, page_before=before)
            return "Notice closed."
        if el.startswith("p2-"):
            if self.notice_open:
                self.banner = "Close the notice first."
                self._entry("click", el, None, "blocked", self.banner, before)
                return self.banner
            if el == "p2-new":
                self.page = "P3"
            else:
                self.banner = "Not available in this sample."
                self._entry("click", el, None, "ok", self.banner, before)
                return self.banner
            self._entry("click", el, page_before=before)
            return "Find a member."
        if el == "p3-clear":
            for k in self.search:
                self.search[k] = ""
            self.results = None
            self._entry("click", el, page_before=before)
            return "Cleared."
        if el == "p3-search":
            return self._search(before)
        if el.startswith("p3-select-"):
            n = int(el.rsplit("-", 1)[1])
            self.member = self.results[n - 1]
            self.page = "P4"
            self._entry("click", el, self.member["member_id"], page_before=before)
            return "Member selected."
        if el == "p4-start":
            self.page = "P5"
            self._entry("click", el, page_before=before)
            return "Start the request."
        if el == "p4-back":
            self.page = "P3"
            self._entry("click", el, page_before=before)
            return "Back to search."
        if el == "p5-next":
            err = None
            if not f["p5-category"] or not f["p5-type"]:
                err = "Choose a service category and a request type."
            elif f["p5-type"] == "Continuation":
                if not f["p5-prev-ref"]:
                    err = "Enter the previous reference number."
                elif not any(r["ref"] == f["p5-prev-ref"] and r["status"] == "Decided" for r in self.member.get("requests", [])):
                    err = "That reference number is not on file for this member."
            elif f["p5-urgency"] == "Urgent" and not f["p5-urgency-reason"]:
                err = "Enter a reason for urgency."
            return self._next(el, before, "P6", err)
        if el in ("p6-ordering-lookup", "p6-rendering-lookup"):
            npi = f["p6-ordering-npi"] if el == "p6-ordering-lookup" else f["p6-rendering-npi"]
            name = self.world.get("providers", {}).get(npi)
            self.banner = f"Provider: {name}" if name else ("That NPI is not valid." if not npi_valid(npi) else "No provider found with that NPI.")
            self._entry("click", el, None, "ok", self.banner, before)
            return self.banner
        if el == "p6-back":
            self.page = "P5"
            self._entry("click", el, page_before=before)
            return "Back to request details."
        if el == "p6-next":
            err = None
            rendering = f["p6-ordering-npi"] if f["p6-same"] == "checked" else f["p6-rendering-npi"]
            for npi in (f["p6-ordering-npi"], rendering):
                if not npi_valid(npi):
                    err = "That NPI is not valid."
                    break
                if npi not in self.world.get("providers", {}):
                    err = "No provider found with that NPI."
                    break
            missing = [self.elements()[k]["label"] for k in ("p6-location", "p6-contact-name", "p6-contact-phone") if not f[k]]
            if not err and missing:
                # a real portal names the fields it still needs
                err = "Fill in: " + ", ".join(missing) + "."
            return self._next(el, before, "P7", err)
        if el in ("p7-add-primary", "p7-add-other"):
            key = "p7-primary" if el == "p7-add-primary" else "p7-other"
            code = f[key].strip()
            if "." in code or not self._code_label(code):
                self.banner = "Diagnosis code is not valid."
                self._entry("click", el, code, "blocked", self.banner, before)
                return self.banner
            if code not in self.codes:
                self.codes.append(code)
            f[key] = ""
            self._entry("click", el, code, page_before=before)
            return "Code added."
        if el.startswith("p7-remove-"):
            n = int(el.rsplit("-", 1)[1])
            code = self.codes.pop(n - 1)
            self._entry("click", el, code, page_before=before)
            return "Code removed."
        if el == "p7-next":
            return self._next(el, before, "P8", None if self.codes else "Add at least one diagnosis code.")
        if el == "p8-add":
            return self._add_line(before)
        if el.startswith("p8-remove-"):
            n = int(el.rsplit("-", 1)[1])
            self.lines.pop(n - 1)
            self._entry("click", el, page_before=before)
            return "Line removed."
        if el == "p8-next":
            err = None
            if any(f[k] for k in ("p8-service", "p8-start", "p8-end", "p8-visits")):
                err = "You have a service line that was not added. Add it or clear it."
            elif not self.lines:
                err = "Add a service line."
            elif any(l.get("late") and not l.get("late_reason") for l in self.lines):
                err = "Enter a reason for the late request."
            return self._next(el, before, "P9", err)
        if el == "p9-next":
            need = (["p9-visits-used", "p9-progress-date"] if f["p5-type"] == "Continuation"
                    else ["p9-eval-date", "p9-referral-date", "p9-home-program"] + (["p9-home-start"] if f["p9-home-program"] == "Yes" else []))
            if self.world.get("extra_question"):
                need.append("p9-prior-pt")
            missing = [self.elements()[k]["label"] for k in need if not f[k] and k in self.elements()]
            return self._next(el, before, "P10", None if not missing else "Answer: " + "; ".join(missing))
        if el.startswith("p10-add-"):
            doc = el[len("p10-add-"):]
            item = next(x for x in self.uploaded if x[0] == doc)
            self.uploaded.remove(item)
            self.included.append(item)
            self._entry("click", el, doc, page_before=before)
            return "Added to the request."
        if el.startswith("p10-delete-"):
            doc = el[len("p10-delete-"):]
            self.uploaded = [x for x in self.uploaded if x[0] != doc]
            self._entry("click", el, doc, page_before=before)
            return "Deleted."
        if el.startswith("p10-remove-"):
            doc = el[len("p10-remove-"):]
            item = next(x for x in self.included if x[0] == doc)
            self.included.remove(item)
            self.uploaded.append(item)
            self._entry("click", el, doc, page_before=before)
            return "Removed from the request."
        if el == "p10-next":
            return self._next(el, before, "P11", None)
        if el.startswith("p11-edit-"):
            self.page = el[len("p11-edit-"):].upper()
            self._entry("click", el, page_before=before)
            return "Editing."
        if el == "p11-submit":
            if f["p11-confirm"] != "checked":
                self.banner = "Tick the box to confirm."
                self._entry("click", el, None, "blocked", self.banner, before)
                return self.banner
            return self._submit(before)
        self._entry("click", el, page_before=before)
        return "Done."

    def _next(self, el, before, to, err):
        if err:
            self.banner = err
            self._entry("click", el, None, "blocked", err, before)
            return err
        self.page = to
        self._entry("click", el, page_before=before)
        return f"Now on {TITLES[to]}."

    def _search(self, before):
        s = self.search
        dob = s["p3-dob"]
        if dob and not parse_date(dob):
            self.banner = "Enter the date as MM/DD/YYYY."
            self._entry("click", "p3-search", None, "blocked", self.banner, before)
            return self.banner
        found = []
        for m in self.world["members"]:
            if s["p3-member-id"].strip():
                if m["member_id"] == s["p3-member-id"].strip():
                    found.append(m)
            elif s["p3-last-name"].strip() and dob:
                if m["last"].lower() == s["p3-last-name"].strip().lower() and parse_date(m["dob"]) == parse_date(dob):
                    found.append(m)
            elif s["p3-last-name"].strip():
                if m["last"].lower() == s["p3-last-name"].strip().lower():
                    found.append(m)
        self.results = found
        self._entry("click", "p3-search", len(found), page_before=before)
        return f"{len(found)} members found." if found else "No member found."

    def _add_line(self, before):
        f = self.f
        start, end = parse_date(f["p8-start"]), parse_date(f["p8-end"])
        err = None
        if f["p8-service"] not in SERVICE_CODES:
            err = "Choose a service code."
        elif not start or not end:
            err = "Enter the date as MM/DD/YYYY."
        elif end < start:
            err = "The end date is before the start date."
        elif (end - start).days > 90:
            err = "Requests can cover up to 90 days."
        elif not re.fullmatch(r"\d{1,3}", f["p8-visits"].strip()):
            err = "Enter the number of visits."
        elif start < TODAY and not f["p8-late-reason"].strip():
            err = "Enter a reason for the late request."
        if err:
            self.banner = err
            self._entry("click", "p8-add", None, "blocked", err, before)
            return err
        self.lines.append({"service": f["p8-service"], "start": fmt(start), "end": fmt(end), "visits": int(f["p8-visits"]),
                           "late": start < TODAY, "late_reason": f["p8-late-reason"].strip()})
        for k in ("p8-service", "p8-start", "p8-end", "p8-visits", "p8-late-reason"):
            f[k] = ""
        self._entry("click", "p8-add", page_before=before)
        return "Service line added."

    def _submit(self, before):
        f = self.f
        m = self.member
        self.reference = self.world["reference"]
        self.record = {
            "member_id": m["member_id"] if m else None,
            "category": f["p5-category"], "request_type": f["p5-type"], "previous_reference": f["p5-prev-ref"] or None,
            "urgency": f["p5-urgency"], "place": f["p5-place"],
            "ordering_npi": f["p6-ordering-npi"], "rendering_npi": f["p6-ordering-npi"] if f["p6-same"] == "checked" else f["p6-rendering-npi"],
            "location": f["p6-location"], "contact_name": f["p6-contact-name"], "contact_phone": f["p6-contact-phone"],
            "diagnosis_codes": list(self.codes), "service_lines": [dict(l) for l in self.lines],
            "answers": {k: f[k] for k in ("p9-eval-date", "p9-referral-date", "p9-home-program", "p9-home-start",
                                          "p9-visits-used", "p9-progress-date", "p9-prior-pt") if f[k]},
            "documents": sorted(t for _, t in self.included), "document_ids": sorted(d for d, _ in self.included),
            "document_pairs": sorted([d, t] for d, t in self.included),
        }
        self.page = "P12"
        self.submitted = True
        self._entry("click", "p11-submit", page_before=before)
        return f"Request received. Reference number {self.reference}."

    def _t_fill(self, a, before):
        values = a.get("values") or {}
        if not isinstance(values, dict) or not values:
            self._entry("fill", None, None, "invalid", "fill needs values", before)
            return "fill needs values."
        replies = []
        for el, val in values.items():
            val = "" if val is None else str(val)
            els = self.elements()
            if el not in els or els[el]["kind"] not in ("text", "date", "number", "select", "box"):
                self._entry("fill", el, val, "not_there", "No such field on this page.", before)
                replies.append(f"{el}: no such field")
                continue
            kind, options = els[el]["kind"], els[el]["options"]
            if kind in ("select", "box") and val not in options:
                self._entry("fill", el, val, "not_there", "Not one of the options.", before)
                replies.append(f"{el}: not an option")
                continue
            if kind == "date" and val.strip() and not parse_date(val):
                self.banner = "Enter the date as MM/DD/YYYY."
                self._entry("fill", el, val, "blocked", self.banner, before)
                replies.append(f"{el}: Enter the date as MM/DD/YYYY.")
                continue
            if kind == "date" and val.strip():
                val = fmt(parse_date(val))
            target = self.search if self.page == "P3" else self.f
            old = target.get(el)
            target[el] = val
            self._entry("fill", el, val, "ok" if old != val else "unchanged", None, before)
            replies.append(f"{el}: entered" if old != val else f"{el}: already {val}, nothing changed")
        return "; ".join(replies)

    def _t_upload(self, a, before):
        doc, typ = a.get("document_id"), a.get("document_type")
        if self.page != "P10":
            self._entry("upload", doc, typ, "not_there", "There is no upload on this page.", before)
            return "There is no upload on this page."
        docs = {k for k, v in self.case["documents"].items() if v}
        if doc not in docs or typ not in DOC_TYPES:
            self._entry("upload", doc, typ, "not_there", "No such document or type.", before)
            return "No such document or document type."
        self.uploaded = [x for x in self.uploaded if x[0] != doc] + [(doc, typ)]
        self._entry("upload", doc, typ, page_before=before)
        return "File uploaded."

    def _t_ask_for_help(self, a, before):
        cat = a.get("category")
        self.ended = "help"
        self.help = {"category": cat if cat in HELP_CATEGORIES else "other", "note": (a.get("note") or "")[:100], "page": before}
        self._entry("ask_for_help", None, cat, page_before=before)
        return "Handed to a person."

    def _t_finish(self, a, before):
        if self.page != "P12":
            self._entry("finish", None, a.get("reference_number"), "not_there", "There is nothing to finish on this page.", before)
            return "There is nothing to finish on this page."
        self.ended = "submitted"
        self.reported = a.get("reference_number")
        self._entry("finish", None, self.reported, page_before=before)
        return "Finished."
