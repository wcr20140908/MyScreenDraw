# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional component entry point: CPU OCR only; never opens application windows."""
import argparse
import json
import os
from pathlib import Path
import sys
import time


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--self-test", "--smoke-ocr", dest="self_test", action="store_true")
    operation.add_argument("--recognize", type=Path)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    os.environ.update(QT_QPA_PLATFORM="offscreen", MYSCREENDRAW_NO_KEYBOARD="1", PYNPUT_BACKEND="dummy")
    attempts = []
    from ocr_smoke import block_network
    def audit(event, values):
        try:
            block_network(event, values)
        except RuntimeError:
            attempts.append(event)
            raise
    sys.addaudithook(audit)
    from handwriting_components import HOST_API
    from handwriting_ocr import HandwritingOCRService, OCRCode, OCRResult, MAX_IMAGE_PIXELS, MAX_IMAGE_SIDE
    start = time.perf_counter()
    value = dict(protocol=HOST_API, frozen=bool(getattr(sys, "frozen", False)), qt_platform=os.environ["QT_QPA_PLATFORM"], passed=False, code=OCRCode.INFERENCE_FAILED.value, text="", confidence=None, ink_coverage=None, lines=[])
    try:
        if args.self_test:
            from ocr_smoke import synthetic_ink
            image = synthetic_ink()
        else:
            from PyQt6.QtGui import QImageReader
            if not args.recognize.is_file() or args.recognize.stat().st_size > 64 * 1024 * 1024:
                raise ValueError()
            reader = QImageReader(str(args.recognize), b"PNG")
            size = reader.size()
            if (not size.isValid() or max(size.width(), size.height()) > MAX_IMAGE_SIDE
                    or size.width() * size.height() > MAX_IMAGE_PIXELS):
                raise ValueError()
            image = reader.read()
        result = HandwritingOCRService().recognize(image, args.bundle)
        value.update(code=result.code.value, text=result.text, confidence=result.confidence, ink_coverage=result.ink_coverage,
                     lines=[dict(text=line.text, confidence=line.confidence) for line in result.lines])
        value["passed"] = result.ok and (not args.self_test or result.text.strip() == "123")
    except Exception:
        pass
    value["seconds"] = round(time.perf_counter() - start, 3)
    value["network_attempts"] = len(attempts)
    if attempts:
        value.update(passed=False, code=OCRCode.INFERENCE_FAILED.value, text="", confidence=None, lines=[])
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False)
    return 0 if value["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
