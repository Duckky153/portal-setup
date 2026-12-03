"""The page's data says what each number means: the review flag's catch with how many runs it flagged, and which button
each of the two pairs of alike-worded steps clicks."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import export  # noqa: E402
import playbook  # noqa: E402


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = pathlib.Path(cls.tmp.name) / "data.json"
        with contextlib.redirect_stdout(io.StringIO()):
            export.main(["export.py", "--cases", "cases/scored", "--before", "runs/scored/C-v1", "--after", "runs/scored/C-v3c",
                         "--script-before", "runs/scored/script-v1", "--script-after", "runs/scored/script-v2",
                         "--setup-v1", "setups/setup-v1.json", "--setup-v2", "setups/setup-v3c.json", "--config", "C",
                         "--repeat", "runs/scored/C-v3c-repeat", "--out", str(out)])
        cls.data = json.loads(out.read_text())
        cls.cases = {f.stem: json.loads(f.read_text()) for f in (out.parent / "cases").glob("*.json")}

    def test_continuation_stops_say_where_the_reference_was(self):
        """S03 and S06 stopped saying the previous reference number was not in the documents; their notes say where it was."""
        by = {c["id"]: c for c in self.data["cases"]}
        for cid, ref in (("S03", "EXR4890788"), ("S06", "EXR2302705")):
            self.assertIn(ref, by[cid]["note"])
            self.assertIn("progress note", by[cid]["note"])
        noted = [c["id"] for c in self.data["cases"] if c["note"] and "previous reference number" in c["note"]]
        self.assertEqual(sorted(noted), ["S03", "S06"])

    def test_lost_requests_are_listed_for_the_first_screen(self):
        right = next(n for n in self.data["band"]["numbers"] if n["id"] == "right")
        self.assertEqual(right["lost"], ["S07", "S11"])
        self.assertTrue(set(right["lost"]) <= set(right["cases"]))
        app = (ROOT / "site" / "app.js").read_text()
        self.assertIn("rest on a portal fault", app)
        self.assertIn("before its own changes", app)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_review_flag_says_how_many_it_flagged(self):
        flag = [p for p in self.data["panels"]["numbers"] if p["id"] == "review_flag"][0]
        runs = [json.loads(f.read_text()) for f in sorted((ROOT / "runs/scored/C-v3c").glob("S*.json"))]
        flagged = sum(r["judge"]["review_flag"] for r in runs)
        self.assertEqual(flag["value"], f"yes, but it flagged {flagged} of {len(runs)} runs")

    def test_alike_steps_name_their_button(self):
        steps = {s["id"]: s for s in self.data["setup"]["steps"]}
        self.assertEqual(steps["S06"]["target"], "for the ordering provider")
        self.assertEqual(steps["S07"]["target"], "for the rendering provider")
        self.assertEqual(steps["S08"]["target"], "for the primary code")
        self.assertEqual(steps["S09"]["target"], "for the other codes")
        self.assertIn("grey words say which button", self.data["setup"]["alike"])

    def test_run_clicks_name_the_button_clicked(self):
        seen = 0
        for runs in self.cases.values():
            for nodes in runs.values():
                for node in nodes:
                    for a in node["actions"]:
                        el = a["act"].get("element")
                        if el in playbook.TARGET:
                            self.assertEqual(a["act"]["target"], playbook.TARGET[el])
                            seen += 1
        self.assertGreater(seen, 0)

    def test_notes_name_the_button_on_their_own(self):
        # the drafted setup (no change from practice yet) still shows its own steps on Providers
        setup = json.loads((ROOT / "setups/setup-v1.json").read_text())
        do = [d for n in playbook.build(setup, None, 0) if n["page"] == "P6" for d in n["do"]]
        self.assertIn("On Providers, click «Look up». (for the rendering provider)", do)

    def test_notes_show_the_change_in_place_of_drafted_steps(self):
        p6 = [n for n in self.data["notes"] if n["page"] == "P6"][0]
        self.assertTrue(all(d.endswith("(from practice)") for d in p6["do"]))

    def test_missed_stops_and_lost_requests_are_marked(self):
        def acts(cid):
            return [a for n in self.cases[cid]["after"] for a in n["actions"]]
        for cid in ("S12", "S17"):
            self.assertTrue(any(a.get("missed_stop") for a in acts(cid)), cid)
            self.assertTrue(any(n.get("stop_here") for n in self.cases[cid]["after"]), cid)
            self.assertIn("wrong", [d["state"] for d in [c for c in self.data["cases"] if c["id"] == cid][0]["dots"]])
        for cid in ("S07", "S11"):
            self.assertTrue(any(a.get("lost_help") for a in acts(cid)), cid)
        right = [n for n in self.data["band"]["numbers"] if n["id"] == "right"][0]
        self.assertIn("10 of 20 ended right", right["note"])
        self.assertTrue(any(a.get("expected_category") for a in acts("S08")))


if __name__ == "__main__":
    unittest.main()
