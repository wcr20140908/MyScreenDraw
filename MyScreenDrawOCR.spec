# -*- mode: python ; coding: utf-8 -*-
import os
import sys

def analyze_with_system_dlls(*args, **kwargs):
    # Qt uses Windows' ICU exports. A foreign tool's same-named icuuc.dll on
    # PATH can have a different ABI and make an otherwise valid EXE fail early.
    previous_path = os.environ.get("PATH")
    try:
        if os.name == "nt":
            system_dir = os.path.join(os.environ["SystemRoot"], "System32")
            os.environ["PATH"] = system_dir
        return Analysis(*args, **kwargs)
    finally:
        if previous_path is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = previous_path



_spec_path = globals().get("SPEC") or __file__
source_root = os.path.dirname(os.path.abspath(_spec_path))
sys.path.insert(0, source_root)
from packaging_policy import finalize_analysis
from ocr_packaging import collect_optional_ocr_payload

ocr_datas, ocr_imports = collect_optional_ocr_payload(
    source_root, globals().get("workpath", os.path.join(source_root, "build")))
if not ocr_imports:
    raise ValueError("The handwriting component requires the complete locked OCR environment")
analysis = analyze_with_system_dlls(
    ["handwriting_component_worker.py"], pathex=[source_root], binaries=[],
    datas=[("LICENSE", "."), ("THIRD_PARTY_LICENSES.txt", ".")] + ocr_datas,
    hiddenimports=ocr_imports, hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=["pynput", "main", "teaching"], noarchive=False)
analysis = finalize_analysis(analysis)
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name="MyScreenDrawOCR",
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False, console=False)
coll = COLLECT(exe, analysis.binaries, analysis.datas, strip=False, upx=False, name="MyScreenDrawOCR")
