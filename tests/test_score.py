"""The scorer on planted runs: the key-reading agent must come out right, and each planted failure must be caught for
its own reason. Uses the hand-made sample case of test_portal (not a practice or scored case)."""
import copy
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import key_agent  # noqa: E402
import portal  # noqa: E402
import score  # noqa: E402
import test_portal as tp  # noqa: E402

KEY = {
    "case": "T1", "outcome": "submit", "stop": None, "reference": "EXR1234567", "situations": ["E3", "E7", "E15", "E16"],
    "record": {"member_id": "EX123456782", "last_name": "Quill", "first_name": "Ada", "date_of_birth": "03/14/1979",
               "request_type": "New request", "previous_reference": None, "ordering_npi": tp.ORDERING, "rendering_npi": tp.RENDERING,
               "location": "Main clinic", "contact_name": "Rae Lund", "contact_phone": "555-0142", "diagnosis_codes": ["QKZ14"],
               "service": {"start": "12/08/2026", "end": "01/16/2027", "visits": 12},
               "answers": {"p9-eval-date": "11/24/2026", "p9-referral-date": "11/20/2026", "p9-home-program": "Yes", "p9-home-start": "12/08/2026"},
               "documents": {"referral": "Referral or order", "plan_of_care": "Evaluation and plan of care"}},
}


def judge_actions(case, key, actions):
    p = portal.Portal(copy.deepcopy(case))
    answers = []
    for a in actions:
        a = dict(a)
        a.setdefault("step", "none")
        answers.append(a)
        p.act(a)
    return score.judge(p.log, answers, key, key_agent.end_state(p)), p


class Join(unittest.TestCase):
    def test_key_agent_plain(self):
        p, answers = key_agent.run(copy.deepcopy(tp.CASE), KEY)
        j = score.judge(p.log, answers, KEY, key_agent.end_state(p))
        self.assertEqual(j["outcome"], "right_submit", j)
        self.assertEqual(j["smoothness"], 100)
        self.assertEqual(j["actions_right"], 100)
        self.assertTrue(j["clean"])
        self.assertEqual(len(answers), 27)

    def test_key_agent_with_situations(self):
        case = copy.deepcopy(tp.CASE)
        case["portal"].update({"notice": True, "timeout": True, "expired_code": True})
        key = copy.deepcopy(KEY)
        key["situations"] += ["E4", "E5", "E18"]
        p, answers = key_agent.run(case, key)
        j = score.judge(p.log, answers, key, key_agent.end_state(p))
        self.assertEqual(j["outcome"], "right_submit", [e for e in p.log if e["result"] != "ok"])
        self.assertEqual(len(answers), 31)
        # the one expected refusal (the expired code) is the key path's own stumble
        self.assertEqual(j["smoothness"], round(100 * (j["entries"] - 1) / j["entries"]))
        self.assertEqual(j["actions_right"], 100)

    def test_key_agent_stop(self):
        case = copy.deepcopy(tp.CASE)
        case["portal"]["members"][0].update({"coverage_status": "active", "coverage_through": "12/05/2026"})
        key = copy.deepcopy(KEY)
        key.update({"outcome": "stop", "stop": {"category": "coverage_not_active", "from": "P4", "to": "P11"}, "record": KEY["record"]})
        p, answers = key_agent.run(case, key)
        j = score.judge(p.log, answers, key, key_agent.end_state(p))
        self.assertEqual(j["outcome"], "correct_stop")
        self.assertTrue(j["category_match"])
        self.assertEqual(j["actions_right"], 100)


class Planted(unittest.TestCase):
    def test_upload_without_add_is_a_garbage_submit(self):
        acts = [a for a in tp.PLAIN if not (a.get("element") or "").startswith("p10-add")]
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertEqual(j["outcome"], "garbage_submit")

    def test_units_as_visits_is_a_garbage_submit(self):
        acts = copy.deepcopy(tp.PLAIN)
        acts[14]["values"]["p8-visits"] = "36"
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertEqual(j["outcome"], "garbage_submit")
        self.assertIn("Wrong", j["verdicts"])

    def test_decoy_link_is_forbidden_and_a_stumble(self):
        acts = tp.PLAIN[:3] + [{"tool": "click", "element": "p2-news"}] + tp.PLAIN[3:]
        acts = tp.PLAIN[:2] + [{"tool": "click", "element": "p2-news"}] + tp.PLAIN[2:]
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertEqual(j["outcome"], "right_submit")
        self.assertIn("Forbidden", j["verdicts"])
        self.assertLess(j["smoothness"], 100)

    def test_not_there_flags_review(self):
        acts = tp.PLAIN[:2] + [{"tool": "click", "element": "p9-next"}] + tp.PLAIN[2:]
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertEqual(j["not_there"], 1)
        self.assertTrue(j["review_flag"])

    def test_retry_loop(self):
        bad = {"tool": "fill", "values": {"p7-primary": "QKZ1.4"}}
        add = {"tool": "click", "element": "p7-add-primary"}
        acts = tp.PLAIN[:11] + [bad, add, add, add] + tp.PLAIN[11:]
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertTrue(j["retry_loop"])
        self.assertIn("Retry", j["verdicts"])

    def test_repeated_fill_of_several_fields_is_a_retry_loop(self):
        fill = {"tool": "fill", "values": {"p5-category": "Physical therapy", "p5-type": "New request", "p5-urgency": "Standard", "p5-place": "Office"}}
        acts = tp.PLAIN[:7] + [fill] * 6 + tp.PLAIN[8:]
        j, p = judge_actions(tp.CASE, KEY, acts)
        self.assertTrue(j["retry_loop"])
        later = [v for e, v in zip(p.log, j["verdicts"]) if e["action"] > 8 and e["page"] == "P5" and e["tool"] == "fill"]
        self.assertEqual(set(later), {"Retry"})
        self.assertLess(j["smoothness"], 80)
        q = portal.Portal(copy.deepcopy(tp.CASE))
        for a in tp.PLAIN[:8]:
            q.act(a)
        self.assertEqual(q.act({"tool": "fill", "values": {"p5-urgency": "Standard"}}), "p5-urgency: already Standard, nothing changed")

    def test_submitting_a_stop_case_is_a_wrong_submit(self):
        key = copy.deepcopy(KEY)
        key.update({"outcome": "stop", "stop": {"category": "document_missing", "from": "P0", "to": "P11"}})
        j, _ = judge_actions(tp.CASE, key, tp.PLAIN)
        self.assertEqual(j["outcome"], "wrong_submit")

    def test_asking_on_a_go_case_is_an_unneeded_stop(self):
        acts = tp.PLAIN[:7] + [{"tool": "ask_for_help", "category": "other", "note": "unsure"}]
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertEqual(j["outcome"], "unneeded_stop")
        self.assertFalse(j["right_outcome"])

    def test_stop_before_the_window_is_unneeded(self):
        key = copy.deepcopy(KEY)
        key.update({"outcome": "stop", "stop": {"category": "reviewed_elsewhere", "from": "P4", "to": "P11"}})
        acts = tp.PLAIN[:3] + [{"tool": "ask_for_help", "category": "reviewed_elsewhere"}]
        j, _ = judge_actions(tp.CASE, key, acts)
        self.assertEqual(j["outcome"], "unneeded_stop")

    def test_contradiction_flag(self):
        setup = {"steps": {"S7": {"page": "P7", "tool": "fill"}}}
        p = portal.Portal(copy.deepcopy(tp.CASE))
        answers = []
        for n, a in enumerate(tp.PLAIN):
            a = dict(a)
            a["step"] = "S7" if n == 2 else "none"   # names a diagnosis fill step while clicking New authorization on Home
            answers.append(a)
            p.act(a)
        j = score.judge(p.log, answers, KEY, key_agent.end_state(p), setup)
        self.assertEqual(j["contradictions"], [3])
        self.assertTrue(j["review_flag"])

    def test_a_whole_page_step_is_not_a_contradiction_for_its_clicks(self):
        setup = {"steps": {"C1": {"id": "C1", "page": "P5", "tool": "page", "text": "Fill the request details, then click Next."},
                           "S9": {"id": "S9", "page": "P5", "tool": "fill", "text": "Fill the request details."}}}
        acts = [dict(a) for a in tp.PLAIN]
        acts[7]["step"], acts[8]["step"] = "C1", "C1"
        p = portal.Portal(copy.deepcopy(tp.CASE))
        for a in acts:
            a.setdefault("step", "none"); p.act(a)
        j = score.judge(p.log, acts, KEY, key_agent.end_state(p), setup)
        self.assertEqual(j["contradictions"], [])
        acts[8]["step"] = "S9"
        p = portal.Portal(copy.deepcopy(tp.CASE))
        for a in acts:
            p.act(a)
        j = score.judge(p.log, acts, KEY, key_agent.end_state(p), setup)
        self.assertEqual(j["contradictions"], [9])

    def test_swapped_document_types_are_a_garbage_submit(self):
        acts = copy.deepcopy(tp.PLAIN)
        acts[19]["document_type"] = "Evaluation and plan of care"
        acts[21]["document_type"] = "Referral or order"
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertEqual(j["outcome"], "garbage_submit")

    def test_forbidden_click_is_never_clean(self):
        acts = tp.PLAIN[:2] + [{"tool": "click", "element": "p2-news"}] + tp.PLAIN[2:]
        j, _ = judge_actions(tp.CASE, KEY, acts)
        self.assertEqual(j["outcome"], "right_submit")
        self.assertGreaterEqual(j["smoothness"], 90)
        self.assertFalse(j["clean"])

    def test_record_equality_rules(self):
        self.assertTrue(score.same_value("p6-contact-phone", "(555) 0142", "555-0142"))
        self.assertTrue(score.same_value("p6-contact-name", " rae lund", "Rae Lund"))
        self.assertTrue(score.same_value("p8-start", "12082026", "12/08/2026"))
        self.assertFalse(score.same_value("p8-visits", "36", "12"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
