"""Every saved scored run re-scores to the verdicts and outcome it carries, and the README's results table says what the
page's data says."""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import score  # noqa: E402

MODELS = json.loads((ROOT / "models.json").read_text())
SETUPS = {"C-v1": "setups/setup-v1.json", "C-v3c": "setups/setup-v3c.json", "C-v3c-repeat": "setups/setup-v3c.json",
          "script-v1": None, "script-v2": None}


class Results(unittest.TestCase):
    def test_saved_runs_rescore_the_same(self):
        for folder, path in SETUPS.items():
            setup = json.loads((ROOT / path).read_text()) if path else None
            files = sorted((ROOT / "runs/scored" / folder).glob("S*.json"))
            self.assertEqual(len(files), 20, folder)
            for f in files:
                run = json.loads(f.read_text())
                key = json.loads((ROOT / "keys/scored" / f.name).read_text())
                j = score.judge(run["log"], run["answers"], key, run["end"], setup, cap=MODELS["cap"])
                verdicts = j.pop("verdicts")
                self.assertEqual(verdicts, run["verdicts"], f"{folder}/{f.stem}")
                self.assertEqual(j, run["judge"], f"{folder}/{f.stem}")

    def test_readme_table_matches_the_page_data(self):
        data = json.loads((ROOT / "site/data.json").read_text())
        nums = {n["id"]: n for n in data["band"]["numbers"]}
        sb, sa = data["script"]["before"], data["script"]["after"]
        readme = (ROOT / "README.md").read_text()

        def row(label):
            line = next(x for x in readme.splitlines() if x.startswith("| " + label) or x.startswith("| **" + label))
            return [int(re.match(r"\D*(\d+)", c).group(1)) for c in line.strip("|").split("|")[1:]]

        self.assertEqual(row("Agent, before the changes"),
                         [nums["right"]["before"], nums["bad"]["before"], nums["asked"]["before"], nums["clean"]["before"]])
        self.assertEqual(row("Agent, after six changes"),
                         [nums["right"]["value"], nums["bad"]["value"], nums["asked"]["value"], nums["clean"]["value"]])
        self.assertEqual(row("Plain script, no AI, before"), [sb["right"], sb["bad"], sb["asked"], sb["clean"]])
        self.assertEqual(row("Plain script, after"), [sa["right"], sa["bad"], sa["asked"], sa["clean"]])


if __name__ == "__main__":
    unittest.main()
