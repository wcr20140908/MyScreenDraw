# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic bundles/fake backends test safety and flow, NOT real OCR accuracy."""
import hashlib
import json
import threading
from types import SimpleNamespace

import pytest
from PyQt6.QtGui import QColor, QImage

import handwriting_ocr as ocr


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Offline OCR attempted a network request")
    import urllib.request
    import importlib.util
    import socket
    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    if importlib.util.find_spec("requests") is not None:
        import requests
        monkeypatch.setattr(requests.sessions.Session, "request", forbidden)
        monkeypatch.setattr(requests, "get", forbidden)


@pytest.fixture
def bundle(tmp_path):
    entries = {}
    for role, data in {"det": b"synthetic-det-not-onnx", "rec": b"synthetic-rec-not-onnx", "dict": "测\n试\nA\n".encode()}.items():
        filename = role + (".txt" if role == "dict" else ".onnx")
        (tmp_path / filename).write_bytes(data)
        entries[role] = {"path": filename, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if role != "dict":
            entries[role]["model_type"] = "mobile"
    manifest = {"version": 1, "ocr_version": "PP-OCRv5", "engine": "onnxruntime", "rapidocr_version": "3.10.0", "models": entries}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path, manifest


def rewrite(bundle):
    path, manifest = bundle
    (path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def image():
    img = QImage(32, 24, QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    img.setPixelColor(10, 10, QColor("black"))
    return img


def fake_service(raw=None, callback=None):
    def factory(validated, cancel):
        assert validated.ocr_version == "PP-OCRv5"
        def infer(ink):
            if callback:
                callback(ink)
            return raw if raw is not None else SimpleNamespace(txts=("测试 A", "123"), scores=(0.95, 0.55))
        return infer
    return ocr.HandwritingOCRService(backend_factory=factory)


def test_validates_exact_ppocrv5_local_bundle(bundle):
    validated = ocr.validate_bundle(bundle[0])
    assert validated.ocr_version == "PP-OCRv5"
    assert validated.det.model_type == "mobile"
    assert validated.rec.sha256 == bundle[1]["models"]["rec"]["sha256"]
    assert validated.dictionary.content.decode() == "测\n试\nA\n"


@pytest.mark.parametrize("field,value", [("version", True), ("version", 2), ("ocr_version", "PP-OCRv4"), ("ocr_version", "PP-OCRv6"), ("engine", "paddle"), ("rapidocr_version", "3.9.0"), ("extra", "https://example.invalid")])
def test_manifest_strict_top_level_whitelist(bundle, field, value):
    bundle[1][field] = value
    rewrite(bundle)
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(bundle[0])


@pytest.mark.parametrize("bad", ["../outside.onnx", "/tmp/file.onnx", "C:/file.onnx", "\\\\server\\share\\rec.onnx", "https://example.invalid/model.onnx", "sub\\rec.onnx", "sub/../rec.onnx", "rec.onnx:stream", "./rec.onnx"])
def test_manifest_paths_cannot_escape_or_fetch(bundle, bad):
    bundle[1]["models"]["rec"]["path"] = bad
    rewrite(bundle)
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(bundle[0])


@pytest.mark.parametrize("mutate", [
    lambda m: m["models"].update(cls=m["models"]["det"]),
    lambda m: m["models"]["det"].update(model_type="small"),
    lambda m: m["models"]["det"].update(model_type="server", extra="bad"),
    lambda m: m["models"]["dict"].update(model_type="mobile"),
    lambda m: m["models"]["rec"].update(sha256="0" * 64),
    lambda m: m["models"]["rec"].update(size=True),
    lambda m: m["models"]["rec"].update(size=ocr.MAX_MODEL_BYTES + 1),
    lambda m: m["models"]["dict"].update(size=ocr.MAX_DICTIONARY_BYTES + 1),
])
def test_rejects_bad_entries_hash_and_limits(bundle, mutate):
    mutate(bundle[1])
    rewrite(bundle)
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(bundle[0])


def test_missing_corrupt_and_duplicate_manifest_are_fail_closed(bundle):
    path, manifest = bundle
    (path / "manifest.json").write_text('{"version":1,"version":1}', encoding="utf-8")
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(path)
    (path / "manifest.json").write_bytes(b"x" * (ocr.MAX_MANIFEST_BYTES + 1))
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(path)
    rewrite(bundle)
    (path / "det.onnx").unlink()
    result = fake_service().recognize(image(), path)
    assert result.code == ocr.OCRCode.INVALID_BUNDLE and not result.text


def test_symlink_outside_bundle_is_rejected(bundle, tmp_path):
    outside = tmp_path.parent / (tmp_path.name + "-outside.onnx")
    outside.write_bytes((tmp_path / "det.onnx").read_bytes())
    (tmp_path / "det.onnx").unlink()
    try:
        (tmp_path / "det.onnx").symlink_to(outside)
    except OSError:
        pytest.skip("Host does not permit symlinks")
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(tmp_path)


def test_fake_flow_multiline_confidence_and_private_content_not_logged(bundle, caplog, capsys):
    sentinel = "PRIVATE_SYNTHETIC_SENTINEL"
    result = fake_service(SimpleNamespace(txts=(sentinel, "下一行"), scores=(0.9, 0.5))).recognize(image(), bundle[0])
    assert result.ok and result.text == sentinel + "\n下一行"
    assert result.confidence == pytest.approx(0.7) and result.low_confidence
    assert result.lines[1].confidence == 0.5
    assert sentinel not in repr(result)
    assert sentinel not in caplog.text + capsys.readouterr().out


@pytest.mark.parametrize("raw", [SimpleNamespace(txts=None, scores=None), SimpleNamespace(txts=(), scores=()), SimpleNamespace(txts=("  ",), scores=(0.8,))])
def test_no_text_is_not_fake_success(bundle, raw):
    result = fake_service(raw).recognize(image(), bundle[0])
    assert result.code == ocr.OCRCode.NO_TEXT and not result.ok and not result.text


@pytest.mark.parametrize("raw", [
    SimpleNamespace(txts=("A",), scores=(float("nan"),)),
    SimpleNamespace(txts=("A",), scores=(1.5,)),
    SimpleNamespace(txts=("A",), scores=()),
    SimpleNamespace(txts=("A\x00",), scores=(0.9,)),
    SimpleNamespace(txts=("A" * (ocr.MAX_TEXT_CHARS + 1),), scores=(0.9,)),
    (["legacy-v4-output"], 0.1),
])
def test_malformed_backend_results_return_fixed_safe_error(bundle, raw):
    result = fake_service(raw).recognize(image(), bundle[0])
    assert result.code == ocr.OCRCode.INFERENCE_FAILED and not result.text
    assert result.message == ocr.SAFE_MESSAGES[ocr.OCRCode.INFERENCE_FAILED]


def test_cancel_before_validation_and_after_native_inference_never_returns_text(bundle):
    cancel = threading.Event()
    cancel.set()
    result = fake_service().recognize(image(), bundle[0], cancel)
    assert result.cancelled and not result.text
    cancel.clear()
    result = fake_service(callback=lambda ink: cancel.set()).recognize(image(), bundle[0], cancel)
    assert result.cancelled and not result.text


@pytest.mark.parametrize("bad", [None, "https://example.invalid/image.png", b"image", QImage()])
def test_accepts_only_bounded_selected_qimage_not_urls_or_screens(bundle, bad):
    result = fake_service().recognize(bad, bundle[0])
    assert result.code == ocr.OCRCode.INVALID_IMAGE


def test_oversize_image_and_backend_exception_are_safe(bundle):
    huge = QImage(ocr.MAX_IMAGE_SIDE + 1, 1, QImage.Format.Format_RGB888)
    assert fake_service().recognize(huge, bundle[0]).code == ocr.OCRCode.INVALID_IMAGE
    def broken(ink):
        raise RuntimeError("PRIVATE_IMAGE_OR_TEXT")
    result = fake_service(callback=broken).recognize(image(), bundle[0])
    assert result.code == ocr.OCRCode.INFERENCE_FAILED
    assert "PRIVATE" not in result.message


def test_service_snapshots_image_and_revalidates_models_even_when_cached(bundle):
    ink = image()
    original = ink.pixelColor(0, 0)
    def mutate(copy):
        copy.fill(QColor("red"))
    service = fake_service(callback=mutate)
    assert service.recognize(ink, bundle[0]).ok
    assert ink.pixelColor(0, 0) == original
    (bundle[0] / "det.onnx").write_bytes(b"tamper")
    assert service.recognize(ink, bundle[0]).code == ocr.OCRCode.INVALID_BUNDLE


def test_runtime_missing_wrong_version_are_real_not_ready(monkeypatch):
    def missing(name):
        raise ocr.metadata.PackageNotFoundError(name)
    monkeypatch.setattr(ocr.metadata, "version", missing)
    status = ocr.probe_runtime()
    assert not status.available and status.code == ocr.OCRCode.DEPENDENCY_MISSING
    monkeypatch.setattr(ocr.metadata, "version", lambda name: "3.11.0" if name == "rapidocr" else "1.23.0")
    assert ocr.probe_runtime().code == ocr.OCRCode.UNSUPPORTED_RUNTIME


def test_default_backend_dependency_failure_without_network(bundle, monkeypatch):
    monkeypatch.setattr(ocr, "probe_runtime", lambda: ocr.RuntimeStatus(False, ocr.OCRCode.DEPENDENCY_MISSING))
    result = ocr.HandwritingOCRService().recognize(image(), bundle[0])
    assert result.code == ocr.OCRCode.DEPENDENCY_MISSING and not result.text


def test_optional_adapter_uses_pinned_enums_cpu_sessions_and_local_dictionary(bundle, monkeypatch):
    """Fake runtime contract test, deliberately NOT real ONNX inference."""
    import contextlib
    from enum import Enum
    import sys
    from types import ModuleType

    class ModelType(Enum):
        MOBILE = "mobile"
        SERVER = "server"
    class OCRVersion(Enum):
        PPOCRV5 = "PP-OCRv5"
    class EngineType(Enum):
        ONNXRUNTIME = "onnxruntime"
    class Lang(Enum):
        CH = "ch"

    sessions, configs, dicts = [], [], []
    class SessionOptions:
        pass
    class Session:
        def __init__(self, model, *, sess_options, providers):
            assert isinstance(model, bytes)
            assert sess_options.intra_op_num_threads <= 2
            assert sess_options.inter_op_num_threads == 1
            assert providers == ["CPUExecutionProvider"]
            self.fallback_disabled = False
            sessions.append(self)
        def disable_fallback(self):
            self.fallback_disabled = True
        def get_providers(self):
            return ["CPUExecutionProvider"]

    @contextlib.contextmanager
    def flag_override(cfg, flag, value):
        assert flag == "allow_objects" and value is True
        yield

    class TextRecognizer:
        def __init__(self, cfg):
            # If the adapter doesn't override this, a fake download is forbidden.
            chars, path = self.get_character_dict(cfg)
            dicts.append((chars, path))
        def get_character_dict(self, cfg):
            raise AssertionError("Dictionary fallback would download")

    class FakeRapidOCR:
        def __init__(self, *, params):
            configs.append(params)
            assert "Det.session" not in params and "Rec.session" not in params, "OmegaConf update_batch cannot store arbitrary sessions"
            assert params["Det.ocr_version"] is OCRVersion.PPOCRV5
            assert params["Rec.ocr_version"] is OCRVersion.PPOCRV5
            assert params["Global.use_cls"] is False
            assert params["Det.model_type"] is ModelType.MOBILE
            assert params["Rec.model_type"] is ModelType.MOBILE
            assert params["Global.text_score"] == 0.0
            assert params["Global.log_level"] == "critical"
            assert params["Global.use_preprocess_img"] is False
            assert params["Det.limit_type"] == "max"
            assert params["Det.limit_side_len"] <= 2048
            assert params["Det.mean"] == [0.485, 0.456, 0.406]
            assert params["Det.std"] == [0.229, 0.224, 0.225]
            self.text_rec = None
            self._rec_model_lock = threading.Lock()
            rec = SimpleNamespace(engine_type=EngineType.ONNXRUNTIME)
            self.cfg = SimpleNamespace(Det=SimpleNamespace(), Rec=rec,
                Global=SimpleNamespace(font_path=None, model_root_dir=str(bundle[0])),
                EngineConfig={"onnxruntime": SimpleNamespace()})
        def __call__(self, img, **kwargs):
            assert kwargs["use_cls"] is False
            self._load_rec_model()
            assert self.cfg.Det.session is sessions[0]
            assert self.cfg.Rec.session is sessions[1]
            return SimpleNamespace(txts=("SYNTHETIC-ONLY",), scores=(0.9,))

    rapid = ModuleType("rapidocr")
    for key, value in {"EngineType": EngineType, "LangDet": Lang, "LangRec": Lang,
                       "ModelType": ModelType, "OCRVersion": OCRVersion, "RapidOCR": FakeRapidOCR}.items():
        setattr(rapid, key, value)
    rec = ModuleType("rapidocr.ch_ppocr_rec")
    rec.TextRecognizer = TextRecognizer
    ort = ModuleType("onnxruntime")
    ort.SessionOptions, ort.InferenceSession = SessionOptions, Session
    ort.get_available_providers = lambda: ["CPUExecutionProvider"]
    omega = ModuleType("omegaconf")
    omega.flag_override = flag_override
    np = ModuleType("numpy")
    class FakeArray:
        def reshape(self, *args):
            return self
        def __getitem__(self, key):
            return self
    np.uint8 = "uint8"
    np.frombuffer = lambda *args, **kwargs: FakeArray()
    np.ascontiguousarray = lambda array: array
    for name, module in {"rapidocr": rapid, "rapidocr.ch_ppocr_rec": rec, "onnxruntime": ort, "numpy": np, "omegaconf": omega}.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(ocr, "probe_runtime", lambda: ocr.RuntimeStatus(True, ocr.OCRCode.OK, "3.10.0", "synthetic"))
    validated = ocr.validate_bundle(bundle[0])
    backend = ocr._rapidocr_backend(validated, None)
    # Delete all local files after snapshot; never fall back to model/dict URLs.
    for entry in validated.det, validated.rec, validated.dictionary:
        entry.path.unlink()
    result = backend(image().convertToFormat(QImage.Format.Format_RGB888))
    assert result.txts == ("SYNTHETIC-ONLY",)
    assert len(sessions) == 2 and all(session.fallback_disabled for session in sessions)
    assert dicts == [(["测", "试", "A"], str(validated.dictionary.path))]


def test_alpha_is_flattened_on_white_and_image_dpr_does_not_shrink_pixels(bundle):
    img = QImage(8, 8, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    img.setPixelColor(6, 6, QColor("black"))
    img.setDevicePixelRatio(2.0)
    seen = []
    service = fake_service(callback=lambda prepared: seen.extend([prepared.pixelColor(0, 0), prepared.pixelColor(6, 6), prepared.devicePixelRatio()]))
    assert service.recognize(img, bundle[0]).ok
    assert seen == [QColor("white"), QColor("black"), 1.0]


def test_dictionary_newline_characters_follow_rapidocr_byte_line_semantics(bundle):
    # Unicode line separators can themselves be dictionary entries, not separators.
    data = "\u2028\nA\r\n".encode("utf-8")
    path, manifest = bundle
    (path / "dict.txt").write_bytes(data)
    manifest["models"]["dict"].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    rewrite(bundle)
    assert ocr.validate_bundle(path).dictionary.content == data


def test_dictionary_parser_uses_only_lf_like_upstream_readlines():
    assert ocr._dictionary_characters(b"A\rB\nC\r\n") == ["A\rB", "C"]

@pytest.mark.parametrize("relative", ["CON.onnx", "NUL.onnx", "com1.onnx", "lpt9.onnx", "folder./rec.onnx"])
def test_rejects_windows_device_names_and_normalized_dot_components(bundle, relative):
    bundle[1]["models"]["rec"]["path"] = relative
    rewrite(bundle)
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(bundle[0])


def test_opened_file_identity_cannot_be_swapped_outside_bundle(bundle, tmp_path, monkeypatch):
    # Simulate replacement after path checks but before open; identical bytes/hash
    # must not permit reading an outside path via a raced junction/open handle.
    outside = tmp_path.parent / (tmp_path.name + "-outside.onnx")
    outside.write_bytes((tmp_path / "rec.onnx").read_bytes())
    original_open = ocr.Path.open
    def swapped_open(path, *args, **kwargs):
        target = outside if path == tmp_path / "rec.onnx" else path
        return original_open(target, *args, **kwargs)
    monkeypatch.setattr(ocr.Path, "open", swapped_open)
    with pytest.raises(ocr.BundleValidationError):
        ocr.validate_bundle(tmp_path)


def test_runtime_probe_requires_numpy_distribution_too(monkeypatch):
    def installed(name):
        if name == "numpy":
            raise ocr.metadata.PackageNotFoundError(name)
        return "3.10.0" if name == "rapidocr" else "1.23.0"
    monkeypatch.setattr(ocr.metadata, "version", installed)
    assert ocr.probe_runtime().code == ocr.OCRCode.DEPENDENCY_MISSING
