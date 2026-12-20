# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from PyInstaller.utils.hooks import collect_submodules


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


# SPEC is provided by PyInstaller. Unit tests execute this file with runpy, where
# __file__ is the reliable checkout path and SPEC is not injected.
_spec_path = globals().get("SPEC") or __file__
source_root = os.path.dirname(os.path.abspath(_spec_path))
sys.path.insert(0, source_root)
from teaching.packaging import collect_teaching_datas
from packaging_policy import finalize_analysis, collect_locale_datas
from classisland_plugin_install import ASSET_DIR, PACKAGE_NAME, load_bundle

teaching_datas = collect_teaching_datas(source_root)
load_bundle(source_root)  # Reject missing, stale or damaged companion packages.
companion_datas = [(os.path.join(source_root, ASSET_DIR, name), ASSET_DIR)
                   for name in (PACKAGE_NAME, 'bundle.json')]
software_guard_datas = []
if os.path.isfile(os.path.join(source_root, "software_guard_icons.py")):
    icon_root = os.path.join(source_root, "assets/software_guard")
    if not os.path.isdir(icon_root):
        raise ValueError("Process controls require their bundled software icons")
    software_guard_datas = [(icon_root, "assets/software_guard")]
hiddenimports = collect_submodules("pynput") + ["pythoncom", "win32com.client"]

analysis = analyze_with_system_dlls(
    ["main.py"],
    pathex=["."],
    binaries=[],
    # GPL 合规：发行包必须随附许可证与第三方组件声明（见 docs/provenance-audit.md）
    datas=[("LICENSE", "."), ("THIRD_PARTY_LICENSES.txt", ".")] + teaching_datas + software_guard_datas + companion_datas + collect_locale_datas(),
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # OCR executes in the user-installed component, never the main frozen runtime.
    # zhconv has its own local dictionary loader; avoid the optional package scanner.
    excludes=["rapidocr", "onnxruntime", "numpy", "cv2", "omegaconf", "pkg_resources"],
    noarchive=False,
)
analysis = finalize_analysis(analysis)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="MyScreenDraw",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # upx=False：UPX 压缩壳是杀软误报 PyInstaller 程序的头号原因
    # （引擎匹配 UPX 特征而非业务代码）；关闭后体积略增但大幅降低误报率
    upx=False,
    console=False,
    version="version_info.txt",
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="MyScreenDraw",
)
