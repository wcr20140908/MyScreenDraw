# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded detection retries for oversized ink; no model or user samples required."""
import threading
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen

import handwriting_ocr as ocr
from test_handwriting_ocr import bundle


def ink(width=1200, height=600):
    image = QImage(width, height, QImage.Format.Format_RGB888)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setPen(QPen(QColor("black"), max(2, height // 50)))
    for x in (width // 6, width * 2 // 3):
        painter.drawLine(x, height // 4, x, height * 3 // 4)
        painter.drawLine(x, height * 3 // 4, x + width // 8, height * 3 // 4)
    painter.end()
    return image


def empty():
    return SimpleNamespace(txts=None, scores=None, boxes=None)


def found(image, text="SYNTHETIC", score=.95, left=0):
    w, h = image.width(), image.height()
    return SimpleNamespace(txts=(text,), scores=(score,),
                           boxes=(((left * w, 0), (w, 0), (w, h), (left * w, h)),))


def service(infer):
    return ocr.HandwritingOCRService(backend_factory=lambda *_: infer)


@pytest.mark.parametrize("first", ["empty", "partial", "uncertain"])
def test_large_ink_retries_detection_without_losing_original_image(bundle, first):
    calls = []
    image = ink()
    before = image.copy()
    def infer(candidate):
        calls.append(candidate.size())
        if candidate.width() <= 320:
            return found(candidate)
        if first == "partial":
            return found(candidate, "FRAGMENT", .99, left=.5)
        if first == "uncertain":
            return found(candidate, "UNCERTAIN", .2)
        return empty()
    result = service(infer).recognize(image, bundle[0])
    assert result.text == "SYNTHETIC" and result.confidence == .95
    assert [size.width() for size in calls] == [1200, 480, 320]
    assert all(size.width() == 2 * size.height() for size in calls)
    assert image == before


def test_complete_confident_multiline_result_avoids_extra_inference(bundle):
    calls = []
    def infer(image):
        calls.append(image.size())
        result = found(image)
        return SimpleNamespace(txts=("FIRST", "SECOND"), scores=(.95, .91),
                               boxes=(result.boxes[0], result.boxes[0]))
    result = service(infer).recognize(ink(), bundle[0])
    assert result.text == "FIRST\nSECOND" and len(calls) == 1


def test_retries_keep_better_original_and_do_not_merge_duplicate_results(bundle):
    calls = []
    def infer(image):
        calls.append(image.width())
        return found(image, "ORIGINAL" if image.width() > 480 else "WORSE",
                     .7 if image.width() > 480 else .3)
    result = service(infer).recognize(ink(), bundle[0])
    assert result.text == "ORIGINAL" and result.low_confidence
    assert calls == [1200, 480, 320, 192]


@pytest.mark.parametrize("width,expected", [(1200, [1200, 480, 320, 192]),
                                            (400, [400, 320, 192]), (160, [160])])
def test_no_text_retry_count_is_bounded_and_never_upscales(bundle, width, expected):
    calls = []
    def infer(image):
        calls.append(image.width())
        return empty()
    result = service(infer).recognize(ink(width, width // 2), bundle[0])
    assert result.code == ocr.OCRCode.NO_TEXT and not result.text
    assert calls == expected


def test_blank_image_is_not_forced_through_extra_recognition(bundle):
    image = ink()
    image.fill(QColor("white"))
    calls = []
    def infer(candidate):
        calls.append(candidate.size())
        return empty()
    result = service(infer).recognize(image, bundle[0])
    assert result.code == ocr.OCRCode.NO_TEXT and len(calls) == 1


@pytest.mark.parametrize("stop_on", [1, 2])
def test_cancellation_stops_retries_and_never_returns_late_text(bundle, stop_on):
    cancel = threading.Event()
    calls = []
    def infer(image):
        calls.append(image.width())
        if len(calls) == stop_on:
            cancel.set()
            return found(image, "LATE")
        return empty()
    result = service(infer).recognize(ink(), bundle[0], cancel)
    assert result.cancelled and not result.text and len(calls) == stop_on


def test_cached_backend_uses_current_requests_cancellation_event(bundle):
    first_cancel, second_cancel = threading.Event(), threading.Event()
    calls = []
    def infer(image):
        calls.append(image.width())
        if len(calls) == 1:
            return found(image)
        second_cancel.set()
        return empty()
    instance = service(infer)
    assert instance.recognize(ink(), bundle[0], first_cancel).ok
    assert instance.recognize(ink(), bundle[0], second_cancel).cancelled
    assert len(calls) == 2 and not first_cancel.is_set()


def test_malformed_result_is_not_hidden_by_scaling_retries(bundle):
    calls = []
    def infer(image):
        calls.append(image.width())
        return SimpleNamespace(txts=("BAD",), scores=(float("nan"),))
    result = service(infer).recognize(ink(), bundle[0])
    assert result.code == ocr.OCRCode.INFERENCE_FAILED and len(calls) == 1
