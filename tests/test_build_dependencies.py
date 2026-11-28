# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the spec's DLL lookup isolation without running PyInstaller or an EXE."""
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.name != "nt", reason="Windows system DLL search policy")
@pytest.mark.parametrize("inherited", [None, r"C:\foreign-tools\bin;C:\Python"])
@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("loader", ["runpy", "pyinstaller"])
def test_analysis_prefers_system_dlls_and_restores_path(monkeypatch, inherited, fails, loader):
    system_dir = os.path.join(os.environ["SystemRoot"], "System32")
    if inherited is None:
        monkeypatch.delenv("PATH", raising=False)
    else:
        monkeypatch.setenv("PATH", inherited)
    calls = []

    def analyze(*args, **kwargs):
        search_path = os.environ["PATH"].split(os.pathsep)
        assert [entry.casefold() for entry in search_path] == [system_dir.casefold()]
        calls.append(True)
        if fails:
            raise RuntimeError("analysis failed")
        return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

    globals_ = {"Analysis": analyze, "PYZ": lambda *a, **k: object(),
                "EXE": lambda *a, **k: object(), "COLLECT": lambda *a, **k: object()}
    def run_spec():
        path = ROOT / "MyScreenDraw.spec"
        if loader == "runpy":
            return runpy.run_path(str(path), init_globals=globals_)
        namespace = dict(globals_, SPEC=str(path))
        exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)

    with patch("PyInstaller.utils.hooks.collect_submodules", return_value=[]), \
            patch("ocr_packaging.collect_optional_ocr_payload", return_value=([], [])):
        if fails:
            with pytest.raises(RuntimeError, match="analysis failed"):
                run_spec()
        else:
            run_spec()
    assert calls == [True]
    assert os.environ.get("PATH") == inherited


def test_component_collects_runtime_metadata_and_local_configuration(tmp_path):
    analyzed = []
    def analyze(*args, **kwargs):
        analyzed.append(kwargs)
        return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])
    globals_ = {"Analysis": analyze, "PYZ": lambda *a, **k: object(),
                "EXE": lambda *a, **k: object(), "COLLECT": lambda *a, **k: object(),
                "workpath": str(tmp_path / "isolated-build")}
    payload = ([("synthetic-config.yaml", "rapidocr"), ("notice.json", "ocr-licenses")],
               ["rapidocr.main", "onnxruntime"])
    with patch("PyInstaller.utils.hooks.collect_submodules", return_value=[]), \
            patch("ocr_packaging.collect_optional_ocr_payload", return_value=payload) as collector:
        runpy.run_path(str(ROOT / "MyScreenDrawOCR.spec"), init_globals=globals_)
    assert Path(collector.call_args.args[0]) == ROOT
    assert Path(collector.call_args.args[1]) == tmp_path / "isolated-build"
    assert "onnxruntime" in analyzed[0]["hiddenimports"]
    assert "rapidocr.main" in analyzed[0]["hiddenimports"]
    assert ("synthetic-config.yaml", "rapidocr") in analyzed[0]["datas"]
    assert ("notice.json", "ocr-licenses") in analyzed[0]["datas"]


def test_main_release_excludes_optional_recognition_runtime():
    analyzed = []
    def analyze(*args, **kwargs):
        analyzed.append(kwargs)
        return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])
    globals_ = {"Analysis": analyze, "PYZ": lambda *a, **k: object(),
                "EXE": lambda *a, **k: object(), "COLLECT": lambda *a, **k: object()}
    with patch("PyInstaller.utils.hooks.collect_submodules", return_value=[]), \
            patch("ocr_packaging.collect_optional_ocr_payload") as collector:
        runpy.run_path(str(ROOT / "MyScreenDraw.spec"), init_globals=globals_)
    collector.assert_not_called()
    assert {"rapidocr", "onnxruntime", "numpy", "cv2", "omegaconf"} <= set(analyzed[0]["excludes"])


def test_main_spec_collects_lazily_loaded_powerpoint_com_dependencies():
    analyzed = []
    def analyze(*args, **kwargs):
        analyzed.append(kwargs)
        return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])
    globals_ = {"Analysis": analyze, "PYZ": lambda *a, **k: object(),
                "EXE": lambda *a, **k: object(), "COLLECT": lambda *a, **k: object()}
    with patch("PyInstaller.utils.hooks.collect_submodules", return_value=[]):
        runpy.run_path(str(ROOT / "MyScreenDraw.spec"), init_globals=globals_)
    assert {"pythoncom", "win32com.client"} <= set(analyzed[0]["hiddenimports"])
