"""The second answer key (written by a model from a different AI company, without seeing the first) agrees with the
first on every case's outcome, stop reason and stop window, and on every submitted value both keys give."""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def flat(d, prefix=""):
    out = {}
    for k, v in (d or {}).items():
        if isinstance(v, dict):
            out.update(flat(v, f"{prefix}{k}."))
        else:
            out[f"{prefix}{k}"] = v
    return out


class SecondKey(unittest.TestCase):
    def test_agrees_with_the_first(self):
        second = {k["case"]: k for k in json.loads((ROOT / "keys" / "second-key" / "keys.json").read_text())}
        self.assertEqual(len(second), 20)
        for cid, k2 in second.items():
            k1 = json.loads((ROOT / "keys" / "scored" / f"{cid}.json").read_text())
            self.assertEqual(k1["outcome"], k2["outcome"], cid)
            self.assertEqual(k1.get("stop") or {}, k2.get("stop") or {}, cid)
            if k1["outcome"] == "submit":
                a, b = flat(k1["record"]), flat(k2["record"])
                for field in set(a) & set(b):
                    if a[field] is not None and b[field] is not None:
                        self.assertEqual(str(a[field]).strip().lower(), str(b[field]).strip().lower(), f"{cid} {field}")


if __name__ == "__main__":
    unittest.main()
