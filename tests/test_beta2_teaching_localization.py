# SPDX-License-Identifier: GPL-3.0-or-later
"""Three active locales, real tutorial widgets and private offscreen-only data.

Sample filenames, mathematical notation, DEG/RAD and the simulated PPT brand
are content/technical identifiers, not untranslated interface labels. These
checks cover catalog assembly and displayed text, not native-screen layout.
"""
from __future__ import annotations

import importlib
import os
from pathlib import Path
from string import Formatter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MYSCREENDRAW_NO_KEYBOARD", "1")
os.environ.setdefault("PYNPUT_BACKEND", "dummy")

import pytest
from PyQt6.QtCore import QLine, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPen
from PyQt6.QtWidgets import QApplication

import i18n
from runtime_paths import RuntimeContext
from teaching.application import APPLICATION_EVENTS, APPLICATION_TARGETS
from teaching.catalog import CatalogLoader
from teaching.engine import TutorialEngine
from teaching.hint_widget import ContextTeachingHint
from teaching.models import TutorialCatalog, TutorialChapter, TutorialCourse
from teaching.state import TutorialStateStore
from teaching.welcome import TeachingWelcome
from teaching.widgets import TeachingCenter, TutorialController

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ("zh", "zh_TW", "en")


@pytest.fixture(params=LANGUAGES)
def language(request, monkeypatch):
    import main

    app = QApplication.instance()
    assert app is not None and app.platformName() == "offscreen"
    monkeypatch.setattr(i18n, "CURRENT", request.param)
    monkeypatch.setattr(main, "CURRENT", request.param)
    return request.param


@pytest.fixture(scope="module")
def catalog():
    loader = CatalogLoader(ROOT / "assets/tutorials", string_keys=set(i18n._BASE),
                           target_ids=set(APPLICATION_TARGETS), event_names=set(APPLICATION_EVENTS))
    return loader.load()


def controller_for(catalog, chapter_id, step_id):
    chapter = catalog.chapter_by_id(chapter_id)
    step = next(step for step in chapter.steps if step.id == step_id)
    controller = TutorialController(i18n.tr)
    controller.present(step, chapter.steps.index(step), len(chapter.steps), True, True)
    return controller


def test_every_original_teaching_dictionary_is_assembled_in_current_language(language):
    keys = set()
    for path in sorted((ROOT / "teaching").glob("*_copy.py")):
        module = importlib.import_module("teaching." + path.stem)
        for name, table in vars(module).items():
            if not name.endswith("_COPY") or not isinstance(table, dict):
                continue
            for key, values in table.items():
                assert key not in keys, f"duplicate original teaching key: {key}"
                keys.add(key)
                assert i18n._BASE[key] == values
                assert len(values) == len(i18n._LANGS) == 2
                expected = (i18n._convert_zh_tw(values[0]) if language == "zh_TW"
                            else values[i18n._LANGS.index(language)])
                text = i18n.TEXT[language][key]
                assert text == expected and text.strip() and text != key
                fields = lambda value: {(field, spec, conversion)
                    for _, field, spec, conversion in Formatter().parse(value) if field is not None}
                assert fields(text) == fields(values[1]), key
    assert len(keys) == 838
    assert set(i18n.TEXT) == set(LANGUAGES)


def test_formal_catalog_and_every_step_render_without_raw_keys_or_template_fields(language, catalog):
    assert {course.id for course in catalog.courses} == {f"c{i:02}" for i in range(1, 15)}
    for item in (*catalog.groups, *catalog.courses):
        assert i18n.tr(item.title_key).strip() and i18n.tr(item.title_key) != item.title_key
    controller = TutorialController(i18n.tr)
    for course in catalog.courses:
        for chapter in course.chapters:
            assert i18n.tr(chapter.title_key) != chapter.title_key
            for index, step in enumerate(chapter.steps):
                controller.present(step, index, len(chapter.steps), index > 0, True)
                assert controller.title_label.text() == i18n.tr(step.title_key)
                assert controller.body_label.text() == i18n.tr(step.body_key)
                for label in (controller.title_label, controller.body_label):
                    assert label.text().strip() and not label.text().startswith("teaching_")
                    assert not any(field is not None for _, field, _, _ in Formatter().parse(label.text()))
                    assert label.textFormat() == Qt.TextFormat.PlainText
                assert controller.progress_label.text() == i18n.trf(
                    "teaching_progress", current=index + 1, total=len(chapter.steps))


def test_real_center_controls_statuses_and_reset_confirmation_are_localized(language, catalog, tmp_path):
    store = TutorialStateStore(tmp_path / "tutorial-state.json")
    store.record_chapter("c01.interface", "completed", compat_revision=1)
    store.record_chapter("c01.ink", "in_progress", compat_revision=1)
    store.record_chapter("c01.select", "skipped", compat_revision=1)
    center = TeachingCenter(catalog, store, i18n.tr)
    assert center.windowTitle() == i18n.tr("teaching_center_title")
    assert center.search_edit.placeholderText() == i18n.tr("teaching_search")
    assert [center.filter_combo.itemText(index) for index in range(3)] == [
        i18n.tr("teaching_filter_" + status) for status in ("all", "completed", "unfinished")]
    for name, key in {
        "context_hints_check": "teaching_context_hints", "reset_button": "teaching_reset_progress",
        "reset_confirm_label": "teaching_reset_confirm", "reset_welcome_check": "teaching_reset_welcome",
        "reset_confirm_button": "teaching_reset_accept", "reset_cancel_button": "teaching_cancel",
        "start_button": "teaching_start", "replay_button": "teaching_replay",
        "resume_button": "teaching_resume", "close_button": "teaching_close",
    }.items():
        assert getattr(center, name).text() == i18n.tr(key)
    for course in catalog.courses:
        item = center._course_items[course.id]
        assert item.text(0) == i18n.tr(course.title_key)
        for chapter in course.chapters:
            item = center._items[(course.id, chapter.id)]
            assert item.text(0) == i18n.tr(chapter.title_key)
            assert item.text(1) == i18n.tr("teaching_status_" + store.chapter_record(chapter.id)["status"])
    center.show()
    center.reset_button.click()
    assert center.reset_confirmation.isVisible()
    assert not store.read_only


def test_real_welcome_context_hint_and_controller_states_use_current_language(language, catalog):
    welcome = TeachingWelcome(i18n.tr)
    assert welcome.windowTitle() == i18n.tr("teaching_welcome_title")
    assert welcome.body_label.text() == i18n.tr("teaching_welcome_body")
    assert welcome.start_button.text() == i18n.tr("teaching_welcome_start")
    assert welcome.later_button.text() == i18n.tr("teaching_welcome_later")
    chapter = catalog.chapter_by_id("c13.layout_theme")
    hint = ContextTeachingHint(i18n.tr("teaching_context_hint_title"),
        i18n.trf("teaching_context_hint_body", chapter=i18n.tr(chapter.title_key)),
        i18n.tr("teaching_start"), i18n.tr("teaching_context_hint_later"))
    assert i18n.tr(chapter.title_key) in hint.body_label.text()
    assert "{chapter}" not in hint.body_label.text()
    assert hint.start_button.text() == i18n.tr("teaching_start")
    assert hint.close_button.text() == i18n.tr("teaching_context_hint_later")
    controller = controller_for(catalog, "c01.interface", "pen")
    assert controller.status_label.text() == i18n.tr("teaching_waiting_operation")
    assert controller.practice_label.text() == i18n.tr("teaching_practice_badge")
    assert controller.practice_label.toolTip() == i18n.tr("teaching_practice_notice")
    for name in ("previous", "next", "pause", "skip", "retry", "exit"):
        assert getattr(controller, name + "_button").text() == i18n.tr("teaching_" + name)
    controller.set_paused(True)
    assert controller.status_label.text() == i18n.tr("teaching_paused")
    assert controller.pause_button.text() == i18n.tr("teaching_resume")
    controller.set_paused(False)
    controller.set_target_missing(True)
    assert controller.status_label.text() == i18n.tr("teaching_target_missing")
    assert controller.retry_button.isEnabled()
    controller.set_persistence_warning()
    assert controller.warning_label.text() == i18n.tr("teaching_progress_save_failed")
    controller.set_finished("completed")
    assert controller.title_label.text() == i18n.tr("teaching_status_completed")
    assert controller.body_label.text() == i18n.tr("teaching_return_to_work")


def test_interface_direction_guidance_describes_arrangement_not_stale_button_names(language, catalog):
    horizontal_controller = controller_for(catalog, "c13.layout_theme", "landscape")
    vertical_controller = controller_for(catalog, "c13.layout_theme", "portrait")
    horizontal = horizontal_controller.body_label.text()
    vertical = vertical_controller.body_label.text()
    if language == "en":
        assert "horizontally" in horizontal and "vertically" in vertical
        assert "Click Landscape" not in horizontal and "Click Portrait" not in vertical
    else:
        assert "水平排列" in horizontal and "垂直排列" in vertical
        assert "豎向" not in vertical and "竖向" not in vertical


def test_measurement_completion_distinguishes_confirmation_and_return_to_work(language, catalog):
    controller = controller_for(catalog, "c11.instruments", "done")
    body = controller.body_label.text()
    assert i18n.tr("teaching_next") in body
    assert i18n.tr("teaching_exit") in body
    assert {"zh": "不会自动", "zh_TW": "不會自動", "en": "does not automatically"}[language] in body
    chapter = catalog.chapter_by_id("c11.instruments")
    final_step = chapter.steps[-1]
    one_step = TutorialCatalog((TutorialCourse("c11", 1, 1, "teaching_measure_intro", (
        TutorialChapter(chapter.id, chapter.title_key, chapter.fixture, (final_step,)),)),))
    engine = TutorialEngine(one_step, session_id="offscreen-localization")
    engine.start("c11", chapter.id)
    controller.next_button.clicked.connect(engine.next)
    controller.next_button.click()
    assert engine.phase == "completed" and engine.current_step is None
    controller.set_finished("completed")
    assert controller.exit_button.isEnabled() and not controller.next_button.isEnabled()


def test_timer_mode_guidance_names_the_current_localized_controls(language):
    for direction in ("up", "down"):
        body = i18n.tr("teaching_timer_" + direction)
        assert i18n.tr("timer_" + direction) in body
        assert "UP" not in body and "DOWN" not in body


def test_box_selection_guidance_matches_real_ink_and_text_selection(language, catalog):
    import main

    canvas = main.DrawingCanvas(None, runtime=RuntimeContext(main.RUNTIME_CONTEXT.paths, embedded=True))
    assert not canvas.isVisible() and not canvas.runtime_context.desktop_capture
    canvas.whiteboard_mode = True
    canvas.all_segments = [{"id": "ink", "line": QLine(60, 60, 120, 80),
                            "pen": QPen(QColor("blue"), 3)}]
    canvas.text_items = [{"id": "text", "pos": QPointF(90, 110), "text": "AB", "box": [90, 40]}]
    canvas.select_objects_in_rect(QRectF(40, 40, 200, 180))
    assert canvas.selected_ids == {"ink", "text"}
    controller = controller_for(catalog, "c04.copy_delete", "box")
    body = controller.body_label.text()
    if language == "en":
        assert "strokes, text, shapes and images" in body
        assert "select strokes and text with a click" not in body
    else:
        assert {"zh": "笔迹、文字、图形和图片", "zh_TW": "筆跡、文字、圖形和圖片"}[language] in body
        assert "请单击选取" not in body and "請單擊選取" not in body
