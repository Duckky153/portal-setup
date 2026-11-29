"""Brings the twenty scored cases and their keys into the build, after the scored lock. Each file must match the
fingerprint sealed in cases-sealed.json before practice pass 1; any mismatch refuses and copies nothing.

    python3 bring_scored.py <private folder>
"""
import hashlib
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main(private):
    private = pathlib.Path(private)
    lock = json.loads((HERE / "lock.json").read_text())
    if "scored" not in lock["stages"]:
        raise SystemExit("Refusing: the scored lock is not in lock.json yet.")
    sealed = json.loads((HERE / "cases-sealed.json").read_text())["files"]
    pairs = []
    for name, h in sealed.items():
        kind, _, fname = name.split("/")
        src = private / kind / fname
        if hashlib.sha256(src.read_bytes()).hexdigest() != h:
            raise SystemExit(f"Refusing: {src.name} ({kind}) does not match its sealed fingerprint.")
        pairs.append((src, HERE / name))
    for src, dst in pairs:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    print(f"copied {len(pairs)} files; each matches its sealed fingerprint")


if __name__ == "__main__":
    main(sys.argv[1])
