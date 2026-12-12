# SPDX-License-Identifier: GPL-3.0-or-later
"""Current-page geometry cache. Completed paths survive repaints; appends extend them.

The owner invalidates after in-place geometry/style edits. Replaced/shortened
lists are detected independently. No pixel surfaces or cross-page copies live here.
"""
from bisect import bisect_left, bisect_right, insort
from dataclasses import dataclass, field
import math
from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QPainterPath


def _union(a, b):
    if a is None: return b
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def _rect(bounds, margin=0):
    left, top, right, bottom = bounds
    return QRectF(left - margin, top - margin, right - left + 2 * margin, bottom - top + 2 * margin)


@dataclass
class StrokeCommand:
    segment: dict
    path: object = None
    end: object = None
    bounds: object = None
    clip_bounds: object = None
    clip_margin: float = 0.0
    index: int = -1
    parts: list = field(default_factory=list)
    ink_key: object = None
    ink_order: int = -1


class StrokeGeometryCache:
    def __init__(self):
        self.parts_processed = 0
        self.invalidate()

    def invalidate(self):
        self.source = None
        self.count = 0
        self.tail = None
        self.commands = []
        self._next_part_order = 0
        self._source_orders = []
        self._object_commands = {}
        self._cell_rows = {}
        self._cell_ys = []
        self.groups = {}
        self.object_bounds = {}
        self._cells = {}
        self._command_cells = {}
        self._wide_commands = set()
        self.query_candidates = 0
        self._ink_commands = {}
        self._ink_orders = {}

    def sync(self, segments, grouped_styles, ink_radius):
        if (segments is not self.source or len(segments) < self.count or
                (self.count and segments[self.count - 1] is not self.tail)):
            self.invalidate()
            self.source = segments
        touched = {}
        for index in range(self.count, len(segments)):
            segment = segments[index]
            line = segment["line"]
            geometry = (min(line.x1(), line.x2()), min(line.y1(), line.y2()),
                        max(line.x1(), line.x2()), max(line.y1(), line.y2()))
            style = segment.get("style")
            marker = bool(segment.get("marker"))
            if marker or style in grouped_styles:
                key = (segment["id"], style, marker)
                command = self.groups.get(key)
                if command is None:
                    command = StrokeCommand(segment, QPainterPath(QPointF(line.p1())), line.p1(),
                                            clip_margin=ink_radius(segment) + 1.0)
                    self.groups[key] = command
                    command.index = len(self.commands)
                    self.commands.append(command)
                if command.end != line.p1():
                    command.path.moveTo(QPointF(line.p1()))
                command.path.lineTo(QPointF(line.p2()))
                command.end = line.p2()
                command.bounds = _union(command.bounds, geometry)
                touched[key] = command
            else:
                command = StrokeCommand(segment, bounds=geometry,
                                        clip_bounds=_rect(geometry, ink_radius(segment) + 1.0),
                                        index=len(self.commands))
                self.commands.append(command)
                if "ink" in segment:
                    command.ink_key = (segment["id"], segment["pen"].color().rgba())
                    command.ink_order = self._ink_orders.setdefault(segment["id"], self._next_part_order)
                    self._ink_commands[id(segment)] = command.index
                self._index_command(command)
            self._object_commands.setdefault(segment["id"], set()).add(command.index)
            self._source_orders.append(self._next_part_order)
            command.parts.append((self._next_part_order, segment))
            self._next_part_order += 1
            # Preserve the original selection margin semantics, including normal
            # and marker strokes whose bounds intentionally omit their pen width.
            margin = ink_radius(segment) if style or "ink" in segment else 0.0
            selection = (geometry[0] - margin, geometry[1] - margin,
                         geometry[2] + margin, geometry[3] + margin)
            object_id = segment["id"]
            self.object_bounds[object_id] = _union(self.object_bounds.get(object_id), selection)
            self.parts_processed += 1
        for command in touched.values():
            command.clip_bounds = _rect(command.bounds, command.clip_margin)
            self._index_command(command)
        self.count = len(segments)
        self.tail = segments[-1] if segments else None
        return self.commands

    def refresh_ink(self, segments, changed, grouped_styles, ink_radius):
        """Only the short live tip is mutable; never rebuild the whole stroke."""
        cached = [segment for segment in changed if id(segment) in self._ink_commands]
        same_source = self.source is segments
        self.sync(segments, grouped_styles, ink_radius)
        if not same_source:
            return
        for segment in cached:
            index = self._ink_commands.get(id(segment))
            if index is None or index >= len(self.commands):
                continue
            command = self.commands[index]
            if command is None:
                continue
            margin = ink_radius(segment)
            command.clip_bounds = _rect(command.bounds, margin + 1.0)
            cells = self._command_cells.get(index)
            rect = command.clip_bounds
            # Live widths only grow towards their fixed body width. Most tip
            # updates stay inside the same grid cells; avoid re-enumerating them.
            if not (cells and rect.left() >= cells[0][0] * self.CELL_SIZE
                    and rect.top() >= cells[0][1] * self.CELL_SIZE
                    and rect.right() <= (cells[-1][0]+1) * self.CELL_SIZE
                    and rect.bottom() <= (cells[-1][1]+1) * self.CELL_SIZE):
                self._index_command(command)
            a, b, c, d = command.bounds
            object_id = segment["id"]
            self.object_bounds[object_id] = _union(self.object_bounds.get(object_id),
                                                   (a-margin, b-margin, c+margin, d+margin))

    def bounds_for(self, object_id):
        bounds = self.object_bounds.get(object_id)
        return _rect(bounds, 8.0) if bounds is not None else QRectF()

    def paint_commands(self, clip):
        """Composite each visible ink stroke once, even when contacts interleave."""
        batches, ink = [], {}
        for command in self.visible_commands(clip):
            if command.ink_key is None:
                batches.append((command.parts[0][0], command, None))
                continue
            segment = command.segment
            key = command.ink_key
            if key not in ink:
                ink[key] = []
                batches.append((command.ink_order, command, ink[key]))
            ink[key].append(segment)
        for _, command, segments in sorted(batches, key=lambda item: item[0]):
            yield command, segments


    CELL_SIZE = 128
    MAX_COMMAND_CELLS = 256

    @property
    def index_entries(self):
        return sum(len(indices) for indices in self._cells.values()) + len(self._wide_commands)

    @classmethod
    def _covered_cells(cls, rect):
        left, right = math.floor(rect.left()/cls.CELL_SIZE), math.floor(rect.right()/cls.CELL_SIZE)
        top, bottom = math.floor(rect.top()/cls.CELL_SIZE), math.floor(rect.bottom()/cls.CELL_SIZE)
        if (right-left+1)*(bottom-top+1) > cls.MAX_COMMAND_CELLS:
            return None
        return tuple((x,y) for x in range(left,right+1) for y in range(top,bottom+1))

    def _remove_cell_entry(self, cell, index):
        bucket = self._cells[cell]
        bucket.discard(index)
        if bucket:
            return
        del self._cells[cell]
        x, y = cell
        row = self._cell_rows[y]
        row.pop(bisect_left(row, x))
        if not row:
            del self._cell_rows[y]
            self._cell_ys.pop(bisect_left(self._cell_ys, y))

    def _index_command(self, command):
        index = command.index
        cells = self._covered_cells(command.clip_bounds)
        previous = self._command_cells.get(index, ())
        if cells == previous:
            return
        if previous is None:
            self._wide_commands.discard(index)
        else:
            for cell in previous:
                self._remove_cell_entry(cell, index)
        self._command_cells[index] = cells
        if cells is None:
            self._wide_commands.add(index)
        else:
            for cell in cells:
                if cell not in self._cells:
                    self._cells[cell] = set()
                    x, y = cell
                    if y not in self._cell_rows:
                        self._cell_rows[y] = []
                        insort(self._cell_ys, y)
                    insort(self._cell_rows[y], x)
                self._cells[cell].add(index)

    def _query_cells(self, rect):
        cells = self._covered_cells(rect)
        if cells is not None:
            yield from cells
            return
        # A zoomed-out viewport may cover millions of empty cells. Seek occupied
        # rows/columns instead of confusing a large query with a wide command.
        left, right = math.floor(rect.left() / self.CELL_SIZE), math.floor(rect.right() / self.CELL_SIZE)
        top, bottom = math.floor(rect.top() / self.CELL_SIZE), math.floor(rect.bottom() / self.CELL_SIZE)
        for y in self._cell_ys[bisect_left(self._cell_ys, top):bisect_right(self._cell_ys, bottom)]:
            row = self._cell_rows[y]
            for x in row[bisect_left(row, left):bisect_right(row, right)]:
                yield x, y

    def segments_in_rect(self, rect):
        """Return local stroke parts in source order, including interleaved strokes."""
        parts = [part for command in self.visible_commands(rect) for part in command.parts]
        return [segment for _, segment in sorted(parts, key=lambda part: part[0])]

    def segments_for_object(self, object_id):
        parts = (part for index in self._object_commands.get(object_id, ())
                 for part in self.commands[index].parts)
        return [segment for _, segment in sorted(parts, key=lambda part: part[0])]

    def indexed_segments(self, segments):
        """Positions of local parts for undo, without scanning distant source ink."""
        wanted = {id(segment) for segment in segments}
        indices = {index for object_id in {segment["id"] for segment in segments}
                   for index in self._object_commands.get(object_id, ())}
        return sorted((bisect_left(self._source_orders, order), segment)
                      for index in indices for order, segment in self.commands[index].parts
                      if id(segment) in wanted)

    def remove_segments(self, segments, removed, grouped_styles, ink_radius):
        """Delete only hit parts, retaining unrelated paths and source identity."""
        removed_parts = {id(segment) for segment in removed}
        affected_ids = {segment['id'] for segment in removed}
        indices = sorted({index for object_id in affected_ids
                          for index in self._object_commands.get(object_id, ())})
        affected = [self.commands[index] for index in indices]
        remaining, positions = [], []
        for command in affected:
            for order, segment in command.parts:
                if id(segment) in removed_parts:
                    positions.append(bisect_left(self._source_orders, order))
                else:
                    remaining.append((order, segment))
        remaining.sort(key=lambda part: part[0])
        # Slice deletion moves references in C; it neither visits nor clones
        # every distant segment in Python on each eraser sample.
        ranges = []
        for position in sorted(positions):
            if ranges and position == ranges[-1][1]:
                ranges[-1] = (ranges[-1][0], position + 1)
            else:
                ranges.append((position, position + 1))
        for start, end in reversed(ranges):
            del segments[start:end]
            del self._source_orders[start:end]
        dirty = self._rebuild_objects(affected_ids, affected, remaining, grouped_styles, ink_radius)
        self.source = segments
        self.count = len(segments)
        self.tail = segments[-1] if segments else None
        return dirty

    def refresh_objects(self, segments, object_ids, grouped_styles, ink_radius):
        """Refresh finished pen widths without invalidating distant geometry."""
        self.sync(segments, grouped_styles, ink_radius)
        indices = sorted({index for object_id in object_ids
                          for index in self._object_commands.get(object_id, ())})
        affected = [self.commands[index] for index in indices]
        remaining = sorted((part for command in affected for part in command.parts),
                           key=lambda part: part[0])
        return self._rebuild_objects(object_ids, affected, remaining, grouped_styles, ink_radius)

    def _rebuild_objects(self, affected_ids, affected, remaining, grouped_styles, ink_radius):
        dirty = QRectF()
        for command in affected:
            for _, segment in command.parts:
                self._ink_commands.pop(id(segment), None)
            dirty = dirty.united(command.clip_bounds)
            self.commands[command.index] = None
            cells = self._command_cells.pop(command.index)
            if cells is None:
                self._wide_commands.discard(command.index)
            else:
                for cell in cells:
                    self._remove_cell_entry(cell, command.index)
            if command.path is not None:
                segment = command.segment
                del self.groups[(segment['id'], segment.get('style'), bool(segment.get('marker')))]
        for object_id in affected_ids:
            self._object_commands.pop(object_id, None)
            self._ink_orders.pop(object_id, None)
        for order, segment in remaining:
            if "ink" in segment:
                self._ink_orders.setdefault(segment["id"], order)
        rebuilt = StrokeGeometryCache()
        rebuilt.sync([segment for _, segment in remaining], grouped_styles, ink_radius)
        for previous, command in zip(affected, rebuilt.commands):
            command.index = previous.index
            command.parts = [(remaining[order][0], segment) for order, segment in command.parts]
            self.commands[command.index] = command
            if command.ink_key is not None:
                command.ink_order = self._ink_orders[command.segment['id']]
                self._ink_commands[id(command.segment)] = command.index
            self._object_commands.setdefault(command.segment['id'], set()).add(command.index)
            self._index_command(command)
            dirty = dirty.united(command.clip_bounds)
        self.groups.update(rebuilt.groups)
        for object_id in affected_ids:
            if object_id in rebuilt.object_bounds:
                self.object_bounds[object_id] = rebuilt.object_bounds[object_id]
            else:
                self.object_bounds.pop(object_id, None)
        self.parts_processed += rebuilt.parts_processed
        return dirty

    def visible_commands(self, clip):
        """Cull before painting; surviving first parts determine alpha/z order."""
        if clip is None:
            candidates = range(len(self.commands))
        else:
            candidates = set(self._wide_commands)
            for cell in self._query_cells(clip):
                candidates.update(self._cells.get(cell, ()))
        self.query_candidates = len(candidates)
        commands = (self.commands[index] for index in candidates)
        visible = (command for command in commands if command is not None
                   and (clip is None or clip.intersects(command.clip_bounds)))
        yield from sorted(visible, key=lambda command: command.parts[0][0])
