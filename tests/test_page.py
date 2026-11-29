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
        self.assertTrue(self.data["setup"]["alike"].startswith("Steps 6 and 7, and steps 8 and 9,"))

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
        setup = json.loads((ROOT / "setups/setup-v3c.json").read_text())
        do = [d for n in playbook.build(setup, None, 0) if n["page"] == "P6" for d in n["do"]]
        self.assertIn("On Providers, click «Look up». (for the rendering provider)", do)


if __name__ == "__main__":
    unittest.main()
