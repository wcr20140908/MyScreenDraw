# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit offline OCR probe for the actual application EXE; no user data/UI."""
import argparse
import json
import os
from pathlib import Path
import sys
import time


def synthetic_ink():
    """Fixed vector strokes: no fonts, files, screen capture or input devices."""
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QColor, QImage, QPainter, QPen
    image = QImage(420, 170, QImage.Format.Format_RGB888)
    image.fill(QColor("white"))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("black"), 6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for x, y, u, v in (
            (45, 45, 65, 25), (65, 25, 65, 130),
            (115, 40, 140, 25), (140, 25, 170, 45), (170, 45, 170, 70),
            (170, 70, 115, 128), (115, 128, 180, 128),
            (225, 30, 275, 30), (275, 30, 245, 72), (245, 72, 273, 80),
            (273, 80, 282, 110), (282, 110, 262, 135), (262, 135, 225, 120),
        ):
            painter.drawLine(QPointF(x, y), QPointF(u, v))
    finally:
        painter.end()
    return image


def block_network(event, args):
    if event in {"socket.connect", "socket.connect_ex", "socket.getaddrinfo",
                 "socket.sendto", "urllib.Request"}:
        raise RuntimeError("Network is disabled for the offline OCR probe")


def probe(bundle):
    from handwriting_ocr import HandwritingOCRService, probe_runtime
    runtime = probe_runtime()
    result = {
        "frozen": bool(getattr(sys, "frozen", False)),
        "qt_platform": os.environ["QT_QPA_PLATFORM"],
        "rapidocr_version": runtime.rapidocr_version,
        "onnxruntime_version": runtime.onnxruntime_version,
        "synthetic_input": "vector_digits_123",
    }
    start = time.perf_counter()
    recognized = HandwritingOCRService().recognize(synthetic_ink(), bundle)
    result.update(code=recognized.code.value, text=recognized.text,
                  confidence=recognized.confidence,
                  seconds=round(time.perf_counter() - start, 3))
    result["passed"] = recognized.ok and recognized.text.strip() == "123"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke-ocr", action="store_true", required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    # Set before importing Qt. Never fall back to ordinary application startup.
    os.environ.update(QT_QPA_PLATFORM="offscreen", MYSCREENDRAW_NO_KEYBOARD="1",
                      PYNPUT_BACKEND="dummy")
    attempts = []

    def audit(event, values):
        try:
            block_network(event, values)
        except RuntimeError:
            attempts.append(event)
            raise

    sys.addaudithook(audit)
    # Exclusive creation prevents accidentally overwriting user files/receipts.
    with args.output.open("x", encoding="utf-8") as stream:
        try:
            result = probe(args.bundle)
        except Exception as error:
            result = {"passed": False, "error_type": type(error).__name__}
        result["network_attempts"] = len(attempts)
        result["passed"] = bool(result["passed"] and not attempts)
        json.dump(result, stream, ensure_ascii=False, indent=2)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
