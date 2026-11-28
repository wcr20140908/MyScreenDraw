# SPDX-License-Identifier: GPL-3.0-or-later
"""Private, bounded file IPC with the authenticated offline OCR executable."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time

from handwriting_components import ComponentError, HOST_API, _cancel, _local, _pairs
from handwriting_ocr import MAX_RESULT_LINES, MAX_TEXT_CHARS, OCRCode, OCRLine, OCRResult, _prepare_image, valid_insertion_text


def _windows_short_path(directory):
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    function = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
    function.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    function.restype = wintypes.DWORD
    required = function(str(directory), None, 0)
    if not 0 < required <= 32768:
        return None
    buffer = ctypes.create_unicode_buffer(required)
    written = function(str(directory), buffer, required)
    return buffer.value if 0 < written < required else None


def _launch_directory(directory):
    # Some native OCR imports fail on long frozen paths despite longPathAware.
    # An existing Windows alias changes only spelling, never the authenticated files.
    if os.name == "nt":
        try:
            alias = _windows_short_path(directory)
            if alias:
                candidate = _local(alias)
                if candidate.is_dir() and os.path.samefile(candidate, directory):
                    return candidate
        except (OSError, ValueError):
            pass
    return directory


def _environment():
    allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE", "APPDATA",
               "PROGRAMDATA", "SYSTEMDRIVE", "COMSPEC", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"}
    environment = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    environment.update(QT_QPA_PLATFORM="offscreen", PYNPUT_BACKEND="dummy", MYSCREENDRAW_NO_KEYBOARD="1")
    environment["PATH"] = str(Path(environment.get("SystemRoot", environment.get("SYSTEMROOT", "C:/Windows"))) / "System32")
    return environment


def invoke_component(directory, arguments, *, cancel_event=None, timeout=120):
    directory = _local(directory)
    executable = _local(_launch_directory(directory) / "MyScreenDrawOCR.exe")
    _cancel(cancel_event)
    with tempfile.TemporaryDirectory(prefix="myscreendraw-handwriting-") as temporary:
        temporary = _local(temporary)
        output = temporary / "result.json"
        command = [str(executable), *arguments, "--output", str(output)]
        process = subprocess.Popen(command, cwd=temporary, env=_environment(), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                _cancel(cancel_event)
                if time.monotonic() >= deadline:
                    raise ComponentError("recognition_timeout")
                if cancel_event is not None:
                    cancel_event.wait(.04)
                else:
                    time.sleep(.04)
            _cancel(cancel_event)
            if process.returncode not in (0, 1) or not output.is_file() or output.stat().st_size > 256 * 1024:
                raise ComponentError("worker_failed")
            value = json.loads(output.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
            if (not isinstance(value, dict) or type(value.get("protocol")) is not int or value["protocol"] != HOST_API
                    or type(value.get("network_attempts")) is not int or value["network_attempts"] != 0):
                raise ComponentError("invalid_result")
            return value
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=.5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)


def self_test_component(directory, cancel_event=None):
    try:
        value = invoke_component(directory, ["--self-test", "--bundle", str(Path(directory) / "models/ppocrv5")],
                                 cancel_event=cancel_event)
        return value.get("passed") is True and value.get("text") == "123"
    except (OSError, ValueError):
        _cancel(cancel_event)
        return False


def parse_component_result(value):
    try:
        code = OCRCode(value["code"])
        text = value.get("text", "")
        confidence = value.get("confidence")
        coverage = value.get("ink_coverage")
        rows = value.get("lines", [])
        if not isinstance(text, str) or len(text) > MAX_TEXT_CHARS or not isinstance(rows, list) or len(rows) > MAX_RESULT_LINES:
            raise ValueError()
        def score(number):
            if type(number) not in (float, int) or not math.isfinite(number) or not 0 <= number <= 1:
                raise ValueError()
            return float(number)
        if confidence is not None:
            confidence = score(confidence)
        if coverage is not None:
            coverage = score(coverage)
        lines = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"text", "confidence"} or not valid_insertion_text(row["text"]):
                raise ValueError()
            lines.append(OCRLine(row["text"], score(row["confidence"])))
        if code == OCRCode.OK and not valid_insertion_text(text):
            raise ValueError()
        if code != OCRCode.OK and text:
            raise ValueError()
        return OCRResult(code, text, confidence, tuple(lines), coverage)
    except (ValueError, KeyError, TypeError):
        return OCRResult(OCRCode.INFERENCE_FAILED)


def recognize_with_component(store, image, cancel_event=None):
    try:
        installed = store.current(validate_files=True, cancel_event=cancel_event)
        if installed is None:
            return OCRResult(OCRCode.DEPENDENCY_MISSING)
        prepared = _prepare_image(image)
        with tempfile.TemporaryDirectory(prefix="myscreendraw-ink-") as temporary:
            path = _local(Path(temporary) / "selected-ink.png")
            if not prepared.save(str(path), "PNG"):
                raise ValueError()
            value = invoke_component(installed.directory,
                ["--recognize", str(path), "--bundle", str(installed.models)], cancel_event=cancel_event)
        return parse_component_result(value)
    except ComponentError as error:
        return OCRResult(OCRCode.CANCELLED if error.code == "cancelled" else OCRCode.INFERENCE_FAILED)
    except (OSError, ValueError):
        return OCRResult(OCRCode.INFERENCE_FAILED)
