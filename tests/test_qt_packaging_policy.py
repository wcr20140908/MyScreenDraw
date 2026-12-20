from types import SimpleNamespace
from pathlib import Path
import pytest
import packaging_policy as policy


def test_qt_translation_data_cannot_come_from_foreign_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(policy, "qt_payload_root", lambda: tmp_path / "PyQt6" / "Qt6")
    data = [("PyQt6/Qt6/translations/qtbase_ja.qm", str(tmp_path / "foreign" / "qtbase_ja.qm"), "DATA")]
    with pytest.raises(ValueError, match="Qt"):
        policy.audit_qt_sources([], data)


def test_qt_binary_source_must_match_installed_destination(tmp_path, monkeypatch):
    root = tmp_path / "PyQt6" / "Qt6"
    monkeypatch.setattr(policy, "qt_payload_root", lambda: root)
    good = ("PyQt6/Qt6/bin/Qt6Network.dll", str(root / "bin" / "Qt6Network.dll"), "BINARY")
    policy.audit_qt_sources([good], [])
    bad = (good[0], str(root / "bin" / "Qt6Pdf.dll"), "BINARY")
    with pytest.raises(ValueError, match="Qt"):
        policy.audit_qt_sources([bad], [])


import release_artifact as artifact


def test_release_requires_exact_supported_qtbase_catalogs():
    names = {name.rsplit("/",1)[1].lower() for name in artifact.REQUIRED_FILES if "/translations/" in name}
    assert names == policy.SUPPORTED_QTBASE_TRANSLATIONS


def test_package_and_zip_reject_nonwhitelisted_qt_catalog():
    with pytest.raises(ValueError, match="Qt"):
        artifact._check_private_member("_internal/PyQt6/Qt6/translations/qtbase_it.qm", {})


@pytest.mark.parametrize("name", ["class_profiles.json", "class-profiles.json"])
def test_profile_data_cannot_be_shipped_as_public_release(name):
    with pytest.raises(ValueError):
        artifact._check_private_member(name, {})
