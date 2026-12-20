# SPDX-License-Identifier: GPL-3.0-or-later
"""A full-screen image in the normal annotation canvas, not another board UI."""
import uuid

from PyQt6.QtCore import QObject, QEvent, QPointF, QRectF, QSizeF, QTimer
from PyQt6.QtGui import QPixmap

from ink_stroke import event_time


class ImageAnnotation:
    def __init__(self, panel):
        self.panel = panel
        self.canvas = panel.canvas
        self.page = None
        self.image_history = ([], [])
        self.board_history = ([], [])
        self.live = False
        self.frame = None
        self._live_original = None
        self._live_page_id = None

    def _release_ppt(self):
        ppt = getattr(self.panel, 'ppt', None)
        if ppt is not None and ppt.active:
            ppt.detach()
            return not ppt.active
        return True

    @property
    def owns_live_page(self):
        return self.page is not None and self.canvas.image_annotation_mode

    def stash(self):
        cv = self.canvas
        if self.owns_live_page:
            cv.finish_active_ink()
            if not self.live:
                self.page = cv.capture_page()
                self.image_history = (list(cv.undo_stack), list(cv.redo_stack))

    def adopt(self, pixmap):
        cv = self.canvas
        if pixmap is None or pixmap.isNull():
            return None
        from persistence import MAX_PAGES
        if (self.page is None or self.live and self._live_original[3]) and len(cv.pages) >= MAX_PAGES:
            from i18n import trf
            raise ValueError(trf('page_limit', count=MAX_PAGES))
        if not self._release_ppt():
            return None
        controls = self.panel.media_window
        if controls is not None and self.live:
            controls.stop_live()
        self.stop_live()
        cv.finish_active_ink()
        if cv.whiteboard_mode and self.page is None:
            cv.save_current_page()
            self.board_history = (list(cv.undo_stack), list(cv.redo_stack))
            cv.whiteboard_mode = False
            cv.load_page({'page_id': str(uuid.uuid4()), 'image_annotation': True,
                          'segments': [], 'texts': [], 'shapes': [], 'images': []})
            cv.reset_history()
        elif cv.whiteboard_mode:
            cv.exit_whiteboard()
        if self.page is None:
            # Keep the whiteboard exactly as it was before importing. Desktop
            # annotations belong to the normal page, never copied onto a board.
            cv._image_annotation_mode = True
            cv._page_id = str(uuid.uuid4())
            for history in (cv.undo_stack, cv.redo_stack):
                history[:] = [entry if cv._is_delta(entry) else
                              {**entry, 'page_id': cv._page_id, 'image_annotation': True}
                              for entry in history]
            self.page = cv.capture_page()
        cv._image_annotation_mode = True
        cv.push_undo()
        item = {'id': uuid.uuid4(), 'pos': QPointF(pixmap.width()/2, pixmap.height()/2),
                'size': QSizeF(pixmap.size()), 'rotation': 0., 'pixmap': pixmap}
        cv.image_items = [item]
        cv.selected_ids.clear()
        bounds = cv.image_bounds(item)
        zoom = min(cv.width()/bounds.width(), cv.height()/bounds.height())
        cv.board_view.place_anchor(bounds.center(), QRectF(cv.rect()).center(), zoom)
        cv.mark_content_changed()
        self.stash()
        self.panel.update_whiteboard_ui()
        self.panel.set_drawing_mode(True)
        return item

    def enter_board(self):
        cv = self.canvas
        controls = self.panel.media_window
        if controls is not None:
            controls.stop_live()
        self.stop_live()
        if self.page is None:
            cv.enter_whiteboard()
            return
        self.stash()
        cv.whiteboard_mode = True
        if not cv.pages:
            cv.pages = [{'page_id': str(uuid.uuid4()), 'segments': [], 'texts': [], 'shapes': [], 'images': []}]
            cv.current_page = 0
        cv.load_page(cv.pages[cv.current_page])
        cv.reset_history()
        cv.undo_stack[:], cv.redo_stack[:] = self.board_history
        self.panel.update_history_ui()

    def leave_board(self):
        cv = self.canvas
        cv.finish_active_ink()
        cv.save_current_page()
        self.board_history = (list(cv.undo_stack), list(cv.redo_stack))
        cv.whiteboard_mode = False
        cv.load_page(self.page)
        cv.reset_history()
        cv.undo_stack[:], cv.redo_stack[:] = self.image_history
        self.panel.update_history_ui()

    def document_pages(self):
        self.stash()
        cv = self.canvas
        if cv.whiteboard_mode:
            cv.save_current_page()
        ppt = getattr(cv, '_ppt_annotation', None)
        borrowed = getattr(ppt, '_normal', None)
        page = borrowed['page'] if borrowed and borrowed['page'].get('image_annotation') is True else self.page
        return [*cv.pages, page]

    def document_current_page(self):
        return self.canvas.current_page if self.canvas.whiteboard_mode else len(self.canvas.pages)

    def remove_background(self):
        cv = self.canvas
        if not self.owns_live_page or self.live or not cv.image_items:
            return False
        cv.finish_active_ink()
        cv.push_undo()
        cv.image_items = []
        cv.selected_ids.clear()
        cv.mark_content_changed()
        # Keep the view after removal: surviving ink must not jump on screen.
        self.stash()
        return True

    def restore(self, pages, current):
        """Reopen a self-contained project with a marked normal image page."""
        images = [p for p in pages if p.get('image_annotation') is True]
        if len(images) != 1:
            raise ValueError('Exactly one normal image page is required')
        self.page = images[0]
        self.image_history = ([], [])
        self.board_history = ([], [])
        cv = self.canvas
        cv.pages = [p for p in pages if p is not self.page]
        selected = pages[current]
        cv.whiteboard_mode = selected is not self.page
        cv.current_page = cv.pages.index(selected) if cv.whiteboard_mode else max(0, len(cv.pages)-1)
        cv.load_page(selected)
        cv.reset_history()

    def start_live(self):
        cv = self.canvas
        if self.live:
            return True
        if not self._release_ppt():
            return False
        cv.finish_active_ink()
        self._live_board = None
        if cv.whiteboard_mode and self.page is None:
            cv.finish_active_ink()
            cv.save_current_page()
            self._live_board = (cv.capture_page(), list(cv.undo_stack), list(cv.redo_stack))
            cv.whiteboard_mode = False
            cv.load_page({'page_id': str(uuid.uuid4()), 'segments': [], 'texts': [], 'shapes': [], 'images': []})
            cv.reset_history()
        elif cv.whiteboard_mode:
            cv.exit_whiteboard()
        self.stash()
        self._live_original = (cv.capture_page(), list(cv.undo_stack), list(cv.redo_stack), self.page is None)
        if self.page is None:
            self.page = self._live_original[0]
        self.live = True
        cv.load_page({'page_id': str(uuid.uuid4()), 'image_annotation': True,
                      'segments': [], 'texts': [], 'shapes': [], 'images': []})
        cv.reset_history()
        self._live_page_id = cv._page_id
        self.panel.sync_canvas_input_mode()
        return True

    def show_frame(self, image):
        cv = self.canvas
        if (not self.live or image.isNull() or cv._page_id != self._live_page_id
                or cv.whiteboard_mode or not cv.image_annotation_mode):
            return
        resized = self.frame is None or self.frame.size() != image.size() or not cv.image_items
        self.frame = image
        if resized:
            item = {'id': uuid.uuid4(), 'pos': QPointF(image.width()/2, image.height()/2),
                    'size': QSizeF(image.size()), 'rotation': 0., 'pixmap': QPixmap.fromImage(image)}
            cv.image_items = [item]
            bounds = cv.image_bounds(item)
            cv.board_view.place_anchor(bounds.center(), QRectF(cv.rect()).center(),
                                      min(cv.width()/bounds.width(), cv.height()/bounds.height()))
        else:
            cv.image_items[0]['pixmap'] = QPixmap.fromImage(image)
        cv.update()

    def stop_live(self):
        if not self.live:
            return
        cv = self.canvas
        page, undo, redo, temporary = self._live_original
        self.live = False
        self.frame = None
        self._live_original = None
        self._live_page_id = None
        cv.load_page(page)
        cv.reset_history()
        cv.undo_stack[:], cv.redo_stack[:] = undo, redo
        cv._image_annotation_mode = not temporary or page.get('image_annotation') is True
        if temporary:
            self.page = None
        if self._live_board is not None:
            page, undo, redo = self._live_board
            self._live_board = None
            cv.whiteboard_mode = True
            cv.load_page(page)
            cv.reset_history()
            cv.undo_stack[:], cv.redo_stack[:] = undo, redo
        self.panel.update_whiteboard_ui()
        self.panel.update_history_ui()


def handle_image_touch(cv, event):
    """Keep native single-finger ink and two-finger navigation in one Qt stream."""
    from time import perf_counter
    from PyQt6.QtGui import QEventPoint
    if not cv.is_drawing_mode:
        cv._image_touch_navigation = False
        cv._image_first_contact = None
        return False  # Normal mouse mode belongs to the application underneath.
    points = event.points()
    if event.type() == QEvent.Type.TouchBegin:
        cv._image_first_contact = None
        cv._touch_sequence_since = perf_counter()
    # Two fingers navigate the image. A compact cluster or an already owned
    # palm must reach its recognizer before navigation commits/changes the view.
    if (not cv.is_roaming and cv.draw_state in cv.TOUCH_TOOLS
            and (len(points) != 2 or cv.palm_eraser.owns_touch)
            and cv.palm_eraser.handle(event)):
        cv._image_first_contact = None
        return True
    if len(points) >= 2 and not cv._image_touch_navigation:
        cv._image_first_contact = None
        cv.palm_eraser.prepare_navigation(points)
        cv.finish_active_ink()
        cv._image_touch_navigation = True
    if cv.is_roaming or cv.draw_state not in ('PEN', 'MARKER'):
        handled = cv._dispatch_touch(event)
        if event.type() == QEvent.Type.TouchEnd:
            cv._image_touch_navigation = False
        return handled
    if not points:
        return True
    timestamp = event_time(event)
    point = points[0]
    key, pos = point.id(), cv.to_document(point.position())
    state = point.state()
    if state == QEventPoint.State.Pressed:
        cv._discard_mouse_path_stroke(points)
        cv._image_first_contact = (key, pos, point.pressure(), timestamp)
    elif state in (QEventPoint.State.Updated, QEventPoint.State.Released):
        if cv._image_first_contact is not None:
            cv._pointer_press(*cv._image_first_contact)
            cv._image_first_contact = None
        if key in cv._pointer_slots:
            if state == QEventPoint.State.Released:
                cv._pointer_release(key, pos, timestamp)
            else:
                cv._pointer_move(key, pos, point.pressure(), timestamp)
    cv._touch_owns_input = True
    return True


class ClearButtonGesture(QObject):
    """A hold removes the background; its release must not also clear ink."""
    HOLD_MS = 650

    def __init__(self, panel, button):
        super().__init__(button)
        self.panel, self.button = panel, button
        self.held = False
        self.page_id = None
        self.page_mode = None
        self.cancelled = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(self.HOLD_MS)
        self.timer.timeout.connect(self._hold)
        button.pressed.connect(self._press)
        button.released.connect(self.timer.stop)
        button.clicked.connect(self._click)
        button.installEventFilter(self)

    def _press(self):
        self.held = False
        self.cancelled = False
        cv = self.panel.canvas
        self.page_id = cv._page_id if cv is not None else None
        self.page_mode = (cv.whiteboard_mode, cv.image_annotation_mode) if cv is not None else None
        if cv is not None and cv.image_annotation_mode:
            self.timer.start()

    def _same_page(self):
        cv = self.panel.canvas
        return (cv is not None and cv._page_id == self.page_id
                and (cv.whiteboard_mode, cv.image_annotation_mode) == self.page_mode)

    def _hold(self):
        cv = self.panel.canvas
        if self.button.isDown() and self._same_page() and cv.image_annotation_mode:
            self.held = True
            self.panel.remove_image_background()

    def _click(self):
        self.timer.stop()
        if not self.held and not self.cancelled and self._same_page():
            self.panel.clear()
        self.held = False

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.EnabledChange, QEvent.Type.WindowDeactivate):
            self.timer.stop()
            self.cancelled = True
        return False
