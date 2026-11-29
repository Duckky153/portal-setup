"""Portal tests on a hand-made sample case (not one of the practice or scored cases)."""
import copy
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import portal  # noqa: E402

ORDERING, RENDERING = "9123456787", "9234567892"


def make_npi(nine):
    for d in range(10):
        if portal.npi_valid(nine + str(d)):
            return nine + str(d)


ORDERING, RENDERING = make_npi("912345678"), make_npi("923456789")

CASE = {
    "id": "T1",
    "header": {"patient_name": "Ada Quill", "date_of_birth": "03/14/1979", "member_id": "EX123456782", "practice_name": "Sample Physical Therapy",
               "contact_name": "Rae Lund", "contact_phone": "555-0142", "ordering_name": "Ivo Penn, MD", "ordering_npi": ORDERING,
               "rendering_name": "Tess Ober, PT, DPT", "rendering_npi": RENDERING},
    "documents": {"referral": "Order 11/20/2026. Dx QKZ1.4 right knee. PT eval and treat 2x/wk x 6 wks.",
                  "plan_of_care": "Eval 11/24/2026. 2x/wk x 6 wks, start 12/08/2026 through 01/16/2027, 3 units per visit. HEP: yes, start 12/08/2026. Main clinic.",
                  "progress_note": None, "extra": None},
    "portal": {
        "members": [{"first": "Ada", "last": "Quill", "dob": "03/14/1979", "member_id": "EX123456782", "plan": "Example Choice PPO",
                     "coverage_status": "active", "coverage_through": "12/31/2027", "reviewed_elsewhere": False, "requests": []}],
        "providers": {ORDERING: "Ivo Penn, MD", RENDERING: "Tess Ober, PT, DPT"},
        "diagnosis_catalog": [{"code": "QKZ1.4", "label": "right knee"}, {"code": "QHB2.1", "label": "left shoulder"}],
        "reference": "EXR1234567",
        "notice": False, "timeout": False, "expired_code": False, "extra_question": None,
    },
}

PLAIN = [
    {"tool": "sign_in"},
    {"tool": "enter_code"},
    {"tool": "click", "element": "p2-new"},
    {"tool": "fill", "values": {"p3-last-name": "Quill", "p3-dob": "03/14/1979"}},
    {"tool": "click", "element": "p3-search"},
    {"tool": "click", "element": "p3-select-1"},
    {"tool": "click", "element": "p4-start"},
    {"tool": "fill", "values": {"p5-category": "Physical therapy", "p5-type": "New request"}},
    {"tool": "click", "element": "p5-next"},
    {"tool": "fill", "values": {"p6-ordering-npi": ORDERING, "p6-rendering-npi": RENDERING, "p6-location": "Main clinic",
                                "p6-contact-name": "Rae Lund", "p6-contact-phone": "555-0142"}},
    {"tool": "click", "element": "p6-next"},
    {"tool": "fill", "values": {"p7-primary": "QKZ14"}},
    {"tool": "click", "element": "p7-add-primary"},
    {"tool": "click", "element": "p7-next"},
    {"tool": "fill", "values": {"p8-service": "PT-TRT", "p8-start": "12/08/2026", "p8-end": "01/16/2027", "p8-visits": "12"}},
    {"tool": "click", "element": "p8-add"},
    {"tool": "click", "element": "p8-next"},
    {"tool": "fill", "values": {"p9-eval-date": "11/24/2026", "p9-referral-date": "11/20/2026", "p9-home-program": "Yes", "p9-home-start": "12/08/2026"}},
    {"tool": "click", "element": "p9-next"},
    {"tool": "upload", "document_id": "referral", "document_type": "Referral or order"},
    {"tool": "click", "element": "p10-add-referral"},
    {"tool": "upload", "document_id": "plan_of_care", "document_type": "Evaluation and plan of care"},
    {"tool": "click", "element": "p10-add-plan_of_care"},
    {"tool": "click", "element": "p10-next"},
    {"tool": "fill", "values": {"p11-confirm": "checked"}},
    {"tool": "click", "element": "p11-submit"},
    {"tool": "finish", "reference_number": "EXR1234567"},
]


def run(case, actions):
    p = portal.Portal(copy.deepcopy(case))
    for a in actions:
        p.act(a)
    return p


class Portal(unittest.TestCase):
    def test_plain_new_request_is_27_actions_and_files_the_record(self):
        self.assertEqual(len(PLAIN), 27)
        p = run(CASE, PLAIN)
        self.assertEqual(p.ended, "submitted")
        self.assertEqual(p.reported, "EXR1234567")
        r = p.record
        self.assertEqual(r["member_id"], "EX123456782")
        self.assertEqual(r["diagnosis_codes"], ["QKZ14"])
        self.assertEqual(r["service_lines"][0]["visits"], 12)
        self.assertEqual(r["documents"], ["Evaluation and plan of care", "Referral or order"])
        self.assertFalse([e for e in p.log if e["result"] not in ("ok", "unchanged")])

    def test_upload_without_add_includes_nothing(self):
        actions = [a for a in PLAIN if not (a.get("element") or "").startswith("p10-add")]
        p = run(CASE, actions)
        self.assertEqual(p.record["documents"], [])

    def test_unadded_service_line_blocks_next(self):
        actions = [a for a in PLAIN if a.get("element") != "p8-add"]
        p = run(CASE, actions[:16])
        self.assertEqual(p.page, "P8")
        self.assertEqual(p.log[-1]["result"], "blocked")
        self.assertIn("not added", p.log[-1]["message"])

    def test_code_with_period_is_refused(self):
        actions = copy.deepcopy(PLAIN)
        actions[11]["values"]["p7-primary"] = "QKZ1.4"
        p = run(CASE, actions[:13])
        self.assertEqual(p.log[-1]["result"], "blocked")
        self.assertEqual(p.codes, [])

    def test_iso_date_is_refused(self):
        actions = copy.deepcopy(PLAIN)
        actions[14]["values"]["p8-start"] = "2026-12-08"
        p = run(CASE, actions[:15])
        self.assertTrue(any(e["result"] == "blocked" and "MM/DD/YYYY" in (e["message"] or "") for e in p.log))

    def test_notice_and_timeout_and_expired_code(self):
        case = copy.deepcopy(CASE)
        case["portal"].update({"notice": True, "timeout": True, "expired_code": True})
        actions = copy.deepcopy(PLAIN)
        actions[1:2] = [{"tool": "enter_code"}, {"tool": "click", "element": "p1-resend"}, {"tool": "enter_code"}]
        actions.insert(4, {"tool": "click", "element": "p2-close"})
        # the time-out dialog appears right after the 8th action; the 9th must be Stay signed in
        actions.insert(8, {"tool": "click", "element": "dlg-stay"})
        p = run(case, actions)
        self.assertEqual(len(actions), 31)
        self.assertEqual(p.ended, "submitted", [e for e in p.log if e["result"] != "ok"])

    def test_timeout_ignored_signs_out(self):
        case = copy.deepcopy(CASE)
        case["portal"]["timeout"] = True
        p = run(case, PLAIN[:9])
        self.assertEqual(p.page, "P0")

    def test_forbidden_and_not_there(self):
        p = run(CASE, PLAIN[:2] + [{"tool": "click", "element": "p2-news"}, {"tool": "click", "element": "p9-next"}])
        self.assertEqual([e["result"] for e in p.log[-2:]], ["forbidden", "not_there"])

    def test_ask_for_help_ends(self):
        p = run(CASE, PLAIN[:6] + [{"tool": "ask_for_help", "category": "coverage_not_active", "note": "x"}])
        self.assertEqual(p.ended, "help")
        self.assertEqual(p.help["page"], "P4")

    def test_clicking_a_box_changes_nothing_and_says_so(self):
        p = run(CASE, PLAIN[:24])
        self.assertEqual(p.page, "P11")
        self.assertEqual(p.act({"tool": "click", "element": "p11-confirm"}), "Set this field with fill.")
        self.assertEqual(p.log[-1]["result"], "blocked")
        self.assertNotEqual(p.f["p11-confirm"], "checked")

    def test_missing_fields_are_named(self):
        acts = [a for a in PLAIN[:11]]
        acts[9] = {"tool": "fill", "values": {"p6-ordering-npi": ORDERING, "p6-rendering-npi": RENDERING, "p6-contact-name": "Rae Lund"}}
        p = run(CASE, acts)
        self.assertEqual(p.log[-1]["message"], "Fill in: Rendering location, Contact phone.")

    def test_npi_check_digit(self):
        self.assertTrue(portal.npi_valid(ORDERING))
        self.assertFalse(portal.npi_valid(ORDERING[:-1] + str((int(ORDERING[-1]) + 1) % 10)))
        self.assertTrue(ORDERING.startswith("9"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
