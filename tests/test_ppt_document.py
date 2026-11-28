# SPDX-License-Identifier: GPL-3.0-or-later
"""PPT identities and ink use explicit temporary storage, never user documents."""
import copy
import hashlib
import importlib
import importlib.util
import json

import pytest


def ppt():
    assert importlib.util.find_spec("ppt_document"), "PPT document isolation is not implemented"
    return importlib.import_module("ppt_document")


def source(name="D:/synthetic/a/lesson.pptx", digest="a"):
    return ppt().SourceIdentity(name, digest * 64)


def page(label):
    return {"segments": [{"id": label}], "texts": [], "shapes": [], "images": []}


def test_same_name_different_path_and_replaced_source_are_separate(tmp_path):
    registry = ppt().DocumentRegistry(tmp_path)
    a = registry.opened("app:one", source())
    b = registry.opened("app:two", source("D:/synthetic/b/lesson.pptx"))
    c = registry.opened("app:three", source(digest="b"))
    assert len({a.document_id, b.document_id, c.document_id}) == 3


def test_saved_document_reopens_with_its_identity(tmp_path):
    first = ppt().DocumentRegistry(tmp_path).opened("one", source())
    reopened = ppt().DocumentRegistry(tmp_path).opened("two", source())
    assert first.document_id == reopened.document_id
    assert reopened.persistent


def test_unsaved_documents_and_later_reopens_do_not_alias(tmp_path):
    registry = ppt().DocumentRegistry(tmp_path)
    first = registry.opened("one")
    second = registry.opened("two")
    registry.closed("one")
    third = registry.opened("one")
    assert len({first.document_id, second.document_id, third.document_id}) == 3
    assert not first.persistent


def test_first_save_promotes_unsaved_identity(tmp_path):
    registry = ppt().DocumentRegistry(tmp_path)
    old = registry.opened("one")
    saved = registry.update_source("one", source())
    assert saved.document_id == old.document_id
    assert saved.persistent
    assert ppt().DocumentRegistry(tmp_path).opened("reopen", source()).document_id == old.document_id


def test_save_updates_keep_identity_but_save_as_forks(tmp_path):
    registry = ppt().DocumentRegistry(tmp_path)
    old = registry.opened("one", source())
    updated = registry.update_source("one", source(digest="c"))
    fork = registry.update_source("one", source("D:/synthetic/copy/lesson.pptx", "c"))
    assert old.document_id == updated.document_id
    assert fork.document_id != old.document_id


def test_save_cannot_steal_another_documents_binding(tmp_path):
    registry = ppt().DocumentRegistry(tmp_path)
    first = registry.opened("one", source())
    unsaved = registry.opened("two")
    with pytest.raises(ppt().DocumentIdentityConflict):
        registry.update_source("two", source())
    assert registry.get("two") == unsaved
    assert registry.get("one") == first


def test_failed_identity_write_preserves_live_binding(tmp_path, monkeypatch):
    registry = ppt().DocumentRegistry(tmp_path)
    old = registry.opened("one")
    def fail(*args, **kwargs):
        raise PermissionError("synthetic failure")
    monkeypatch.setattr(ppt(), "atomic_write_json", fail)
    with pytest.raises(PermissionError):
        registry.update_source("one", source())
    assert registry.get("one") == old


def test_corrupt_identity_index_is_not_overwritten(tmp_path):
    target = tmp_path / "identities.json"
    target.write_text('{"version": 999}', encoding="utf-8")
    with pytest.raises(ppt().DocumentDataError):
        ppt().DocumentRegistry(tmp_path)
    assert json.loads(target.read_text(encoding="utf-8")) == {"version": 999}


def test_source_fingerprint_uses_explicit_file_content(tmp_path):
    target = tmp_path / "synthetic.pptx"
    target.write_bytes(b"synthetic package, not a real lesson")
    identity = ppt().SourceIdentity.from_file(target)
    assert identity.sha256 == hashlib.sha256(target.read_bytes()).hexdigest()


@pytest.mark.parametrize("name,digest", [("relative.pptx", "a" * 64), ("D:/synthetic/a.pptx", "x" * 64)])
def test_source_identity_requires_absolute_path_and_sha256(name, digest):
    with pytest.raises(ValueError):
        ppt().SourceIdentity(name, digest)


def test_slide_id_not_ordinal_and_documents_isolate_ink(tmp_path):
    store = ppt().InkStore(tmp_path)
    a, b = "a" * 32, "b" * 32
    store.save(a, 301, page("a301"), (960, 540))
    store.save(a, 901, page("a901"), (960, 540))
    store.save(b, 301, page("b301"), (1024, 768))
    assert store.load(a, 901).page == page("a901")
    assert store.load(a, 301).page == page("a301")
    assert store.load(b, 301).page == page("b301")
    assert store.load(b, 301).viewport == (1024, 768)


def test_ink_load_is_a_detached_snapshot(tmp_path):
    store = ppt().InkStore(tmp_path)
    data = page("first")
    store.save("a" * 32, 301, data, (960, 540))
    data["segments"].clear()
    loaded = store.load("a" * 32, 301)
    loaded.page["segments"].clear()
    assert store.load("a" * 32, 301).page == page("first")


@pytest.mark.parametrize("clone", [False, True])
def test_ink_near_size_limit_is_readable_after_save(tmp_path, monkeypatch, clone):
    store = ppt().InkStore(tmp_path)
    data = page("near limit")
    data["segments"] *= 40
    record = {"version": 1, "document_id": "a" * 32, "slide_id": 301,
              "viewport": [960, 540], "page": data}
    maximum = len(json.dumps(record, ensure_ascii=False).encode("utf-8")) + 10
    monkeypatch.setattr(ppt(), "MAX_PAGE_BYTES", maximum)
    store.save("a" * 32, 301, data, (960, 540))
    document = "a" * 32
    if clone:
        document = "b" * 32
        store.clone_document("a" * 32, document)
    assert store.load(document, 301).page == data
    assert (tmp_path / document / "301.json").stat().st_size <= maximum


def test_missing_slide_returns_blank_without_creating_file(tmp_path):
    store = ppt().InkStore(tmp_path)
    record = store.load("a" * 32, 301)
    assert all(record.page[key] == [] for key in ("segments", "texts", "shapes", "images"))
    assert not list(tmp_path.rglob("*.json"))


def test_atomic_write_failure_keeps_last_good_ink(tmp_path, monkeypatch):
    store = ppt().InkStore(tmp_path)
    store.save("a" * 32, 301, page("old"), (960, 540))
    def fail(*args, **kwargs):
        raise OSError("synthetic failure")
    monkeypatch.setattr(ppt(), "atomic_write_json", fail)
    with pytest.raises(OSError):
        store.save("a" * 32, 301, page("new"), (960, 540))
    assert store.load("a" * 32, 301).page == page("old")


def test_corrupt_or_foreign_page_is_not_reused(tmp_path):
    store = ppt().InkStore(tmp_path)
    store.save("a" * 32, 301, page("ink"), (960, 540))
    target = tmp_path / ("a" * 32) / "301.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    data["document_id"] = "b" * 32
    target.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ppt().DocumentDataError):
        store.load("a" * 32, 301)


@pytest.mark.parametrize("document,slide", [("../../outside", 1), ("a" * 32, True), ("a" * 32, 0), ("a" * 32, -1)])
def test_ink_keys_cannot_escape_storage_or_use_page_zero(tmp_path, document, slide):
    with pytest.raises(ValueError):
        ppt().InkStore(tmp_path).save(document, slide, page("ink"), (960, 540))


def test_non_json_and_invalid_viewports_are_rejected(tmp_path):
    store = ppt().InkStore(tmp_path)
    with pytest.raises((TypeError, ValueError)):
        store.save("a" * 32, 301, {"segments": [object()]}, (960, 540))
    with pytest.raises(ValueError):
        store.save("a" * 32, 301, page("ink"), (0, 540))


def test_clone_creates_independent_document_pages(tmp_path):
    store = ppt().InkStore(tmp_path)
    store.save("a" * 32, 301, page("first"), (960, 540))
    store.save("a" * 32, 901, page("second"), (960, 540))
    store.clone_document("a" * 32, "b" * 32)
    store.save("b" * 32, 301, page("changed"), (960, 540))
    assert store.load("a" * 32, 301).page == page("first")
    assert store.load("b" * 32, 901).page == page("second")


def test_clone_never_overwrites_destination(tmp_path):
    store = ppt().InkStore(tmp_path)
    store.save("a" * 32, 301, page("first"), (960, 540))
    store.save("b" * 32, 301, page("existing"), (960, 540))
    with pytest.raises(FileExistsError):
        store.clone_document("a" * 32, "b" * 32)
    assert store.load("b" * 32, 301).page == page("existing")


def test_failed_clone_does_not_publish_partial_pages_and_can_be_retried(tmp_path, monkeypatch):
    store = ppt().InkStore(tmp_path)
    source_id, destination = "a" * 32, "b" * 32
    for slide in (301, 901):
        store.save(source_id, slide, page(str(slide)), (960, 540))
    write = ppt().atomic_write_json
    def fail_second(target, record, *args, **kwargs):
        if record.get("document_id") == destination and record.get("slide_id") == 901:
            raise OSError("synthetic disk full")
        return write(target, record, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(ppt(), "atomic_write_json", fail_second)
        with pytest.raises(OSError):
            store.clone_document(source_id, destination)
    assert not (tmp_path / destination).exists(), "Failed clones must stay unpublished"
    assert {path.name for path in tmp_path.iterdir()} == {source_id}
    store.clone_document(source_id, destination)
    for slide in (301, 901):
        assert store.load(source_id, slide).page == page(str(slide))
        assert store.load(destination, slide).page == page(str(slide))
