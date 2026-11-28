# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate optional OCR in the real frozen EXE without desktop interaction."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ocr_packaging import _locked_distributions


def validate_notices(internal, root=ROOT):
    internal = Path(internal).resolve()
    manifest = internal / "ocr-licenses/ocr-license-manifest.json"
    value = json.loads(manifest.read_text(encoding="utf-8"))
    rows = value["distributions"]
    expected = dict(_locked_distributions(root))
    actual = {row["distribution"]: row["version"] for row in rows}
    if value["schema"] != 1 or actual != expected or len(rows) != len(expected):
        raise ValueError("Frozen OCR notice inventory does not match the dependency lock")
    count = 0
    for row in rows:
        if not row["files"]:
            raise ValueError("Missing OCR distribution notice")
        for item in row["files"]:
            path = (internal / item["path"]).resolve()
            if not path.is_relative_to(internal / "ocr-licenses"):
                raise ValueError("Invalid OCR notice path")
            content = path.read_bytes()
            if len(content) != item["bytes"] or hashlib.sha256(content).hexdigest() != item["sha256"]:
                raise ValueError("Frozen OCR notice differs from the installed original")
            count += 1
    return {"distributions": len(rows), "notice_files": count}


def validate(executable, bundle, output):
    executable, bundle, output = (Path(p).resolve() for p in (executable, bundle, output))
    notices = validate_notices(executable.parent / "_internal")
    output.mkdir(parents=True, exist_ok=False)
    environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", MYSCREENDRAW_NO_KEYBOARD="1",
                       PYNPUT_BACKEND="dummy")
    for name in ("PYTHONHOME", "PYTHONPATH"):
        environment.pop(name, None)
    options = {}
    if os.name == "nt":
        environment["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        options.update(startupinfo=startup, creationflags=subprocess.CREATE_NO_WINDOW)
    receipts = []
    for name, model_dir, expected_code in (
        ("valid", bundle, "ok"), ("missing-models", output / "absent-models", "invalid_bundle"),
    ):
        receipt = output / (name + ".json")
        completed = subprocess.run([str(executable), "--smoke-ocr", "--bundle", str(model_dir),
                                    "--output", str(receipt)], cwd=output, env=environment,
                                   timeout=120, **options)
        result = json.loads(receipt.read_text(encoding="utf-8"))
        expected_return = 0 if expected_code == "ok" else 1
        if (completed.returncode != expected_return or not result.get("frozen")
                or result.get("qt_platform") != "offscreen" or result.get("network_attempts") != 0
                or result.get("code") != expected_code
                or result.get("passed") != (expected_code == "ok")):
            raise ValueError("Frozen OCR probe failed: " + name)
        receipts.append(result)
    summary = {"validation_only": True, "notices": notices, "probes": receipts}
    (output / "validation.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", required=True)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    print(json.dumps(validate(args.executable, args.bundle, args.output), indent=2))


if __name__ == "__main__":
    main()
