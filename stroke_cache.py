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
        self._ink_profiles = {}
        self._stale_ink_bounds = set()
        self._outlines = {}
        self._whole_view = None

    def sync(self, segments, grouped_styles, ink_radius):
        if (segments is not self.source or len(segments) < self.count or
                (self.count and segments[self.count - 1] is not self.tail)):
            self.invalidate()
            self.source = segments
        if len(segments) != self.count:
            self._whole_view = None
        touched = {}
        for index in range(self.count, len(segments)):
            segment = segments[index]
            line = segment["line"]
            x1, y1, x2, y2 = line.x1(), line.y1(), line.x2(), line.y2()
            geometry = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
            object_id = segment["id"]
            style = segment.get("style")
            marker = bool(segment.get("marker"))
            has_ink = "ink" in segment
            radius = None
            if marker or style in grouped_styles:
                key = (segment["id"], style, marker)
                command = self.groups.get(key)
                if command is None:
                    radius = ink_radius(segment)
                    command = StrokeCommand(segment, QPainterPath(QPointF(line.p1())), line.p1(),
                                            clip_margin=radius + 1.0)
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
                radius = ink_radius(segment)
                command = StrokeCommand(segment, bounds=geometry,
                                        clip_bounds=_rect(geometry, radius + 1.0),
                                        index=len(self.commands))
                self.commands.append(command)
                if has_ink:
                    colour = segment["pen"].color().rgba()
                    command.ink_key = (object_id, colour)
                    self._ink_orders.setdefault(object_id, self._next_part_order)
                    self._ink_commands[id(segment)] = command.index
                    profile = (colour, style, segment.get("options", {}).get("ink_version"))
                    if self._ink_profiles.setdefault(object_id, profile) != profile:
                        self._ink_profiles[object_id] = None
                self._index_command(command)
            if command.ink_key is None:
                self._ink_profiles[object_id] = None
            self._object_commands.setdefault(object_id, set()).add(command.index)
            self._source_orders.append(self._next_part_order)
            command.parts.append((self._next_part_order, segment))
            self._next_part_order += 1
            # Preserve the original selection margin semantics, including normal
            # and marker strokes whose bounds intentionally omit their pen width.
            margin = 0.0
            if style or has_ink:
                margin = ink_radius(segment) if radius is None else radius
            selection = (geometry[0] - margin, geometry[1] - margin,
                         geometry[2] + margin, geometry[3] + margin)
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
            self._whole_view = None
            self._outlines.pop(command.ink_key, None)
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
        if object_id in self._stale_ink_bounds:
            bounds = None
            for index in self._object_commands[object_id]:
                rect = self.commands[index].clip_bounds
                bounds = _union(bounds, (rect.left() + 1, rect.top() + 1,
                                        rect.right() - 1, rect.bottom() - 1))
            self.object_bounds[object_id] = bounds
            self._stale_ink_bounds.remove(object_id)
        bounds = self.object_bounds.get(object_id)
        return _rect(bounds, 8.0) if bounds is not None else QRectF()

    def outline(self, key, segments, build):
        # A pan often changes the viewport but not which parts of a stroke
        # are visible. Retain only the last silhouette per colour/stroke.
        # Live width edits and removals explicitly invalidate this entry.
        membership = tuple(map(id, segments))
        cached = self._outlines.get(key)
        if cached is None or cached[0] != membership:
            cached = self._outlines[key] = (membership, build(segments))
        return cached[1]

    def paint_commands(self, clip):
        """Composite each visible ink stroke once, even when contacts interleave."""
        if self._whole_view is not None:
            bounds, batches = self._whole_view
            if clip is None or clip.contains(bounds):
                self.query_candidates = 0
                yield from batches
                return
        batches, ink = [], {}
        visible_count = 0
        for command in self.visible_commands(clip):
            visible_count += len(command.parts)
            if command.ink_key is None:
                batches.append((command.parts[0][0], command, None))
                continue
            segment = command.segment
            key = command.ink_key
            if key not in ink:
                ink[key] = []
                batches.append((self._ink_orders[key[0]], command, ink[key]))
            ink[key].append(segment)
        if clip is not None:
            for key, parts in ink.items():
                commands = sorted((self.commands[index] for index in self._object_commands[key[0]]
                                   if self.commands[index].ink_key == key),
                                  key=lambda command: command.parts[0][0])
                if len(parts) != len(commands):
                    # Culling a soft rail at the repaint edge changes its local
                    # controls. Keep the same node support as the full outline;
                    # the painter still clips all pixels to the requested area.
                    halo = self._ink_part_halo(commands, {id(part) for part in parts})
                    parts[:] = [commands[index].segment for index in sorted(halo)]
        batches.sort(key=lambda item: item[0])
        # Reuse the exact drawing order only while the viewport contains all
        # command bounds. A clipped view still uses the spatial index.
        if self._whole_view is None and self.count >= 256 and visible_count == self.count:
            bounds = QRectF()
            for command in self.commands:
                if command is not None:
                    bounds = bounds.united(command.clip_bounds)
            self._whole_view = bounds, [(cmd, parts) for _, cmd, parts in batches]
        for _, command, segments in batches:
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
        commands = self.visible_commands(rect)
        if not self.groups:
            return [command.segment for command in commands]
        parts = [part for command in commands for part in command.parts]
        return [segment for _, segment in sorted(parts, key=lambda part: part[0])]

    def segments_for_object(self, object_id):
        parts = (part for index in self._object_commands.get(object_id, ())
                 for part in self.commands[index].parts)
        return [segment for _, segment in sorted(parts, key=lambda part: part[0])]

    def indexed_segments(self, segments):
        """Positions of local parts for undo, without scanning distant source ink."""
        if all(self._ink_profiles.get(segment["id"]) is not None for segment in segments):
            return sorted((bisect_left(self._source_orders, self.commands[index].parts[0][0]), segment)
                          for segment in segments
                          if (index := self._ink_commands.get(id(segment))) is not None)
        wanted = {id(segment) for segment in segments}
        indices = {index for object_id in {segment["id"] for segment in segments}
                   for index in self._object_commands.get(object_id, ())}
        return sorted((bisect_left(self._source_orders, order), segment)
                      for index in indices for order, segment in self.commands[index].parts
                      if id(segment) in wanted)

    def remove_segments(self, segments, removed, grouped_styles, ink_radius):
        """Delete only hit parts, retaining unrelated paths and source identity."""
        self._whole_view = None
        affected_ids = {segment["id"] for segment in removed}
        if all(self._ink_profiles.get(object_id) is not None for object_id in affected_ids):
            dirty, positions = self._remove_uniform_ink(removed)
        else:
            dirty, positions = self._remove_mixed_parts(removed, affected_ids, grouped_styles, ink_radius)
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
        self.source = segments
        self.count = len(segments)
        self.tail = segments[-1] if segments else None
        return dirty

    def _remove_mixed_parts(self, removed, affected_ids, grouped_styles, ink_radius):
        removed_parts = {id(segment) for segment in removed}
        indices = sorted({index for object_id in affected_ids
                          for index in self._object_commands.get(object_id, ())})
        affected = [self.commands[index] for index in indices]
        variable_only = all(command.ink_key is not None for command in affected)
        remaining, positions = [], []
        for command in affected:
            for order, segment in command.parts:
                if id(segment) in removed_parts:
                    positions.append(bisect_left(self._source_orders, order))
                elif not variable_only:
                    remaining.append((order, segment))
        remaining.sort(key=lambda part: part[0])
        if variable_only:
            dirty = self._remove_ink_parts(affected_ids, affected, removed_parts)
        else:
            dirty = self._rebuild_objects(affected_ids, affected, remaining, grouped_styles, ink_radius)
        return dirty, positions

    def _remove_uniform_ink(self, removed):
        removed_by_stroke = {}
        positions = []
        for segment in removed:
            index = self._ink_commands.get(id(segment))
            if index is not None:
                removed_by_stroke.setdefault(segment["id"], set()).add(index)
        dirty = QRectF()
        for object_id, removed_indices in removed_by_stroke.items():
            live_indices = self._object_commands[object_id]
            # For an ink-only object, command indices follow its source order.
            # Rebuilds reuse indices in that order and appends add larger ones.
            ordered = sorted(live_indices)
            commands = [self.commands[index] for index in ordered]
            self._outlines.pop(commands[0].ink_key, None)
            first_removed = ordered[0] in removed_indices
            if first_removed:
                # Removing the first part can change the compositing order.
                changed = range(len(commands))
            else:
                changed = self._ink_halo_positions(
                    commands, (bisect_left(ordered, index) for index in removed_indices))
            for position in changed:
                command = commands[position]
                margin = max(command.segment["ink"]) * 1.5 + 1.0
                dirty = dirty.united(_rect(command.bounds, margin))
            for index in removed_indices:
                command = self.commands[index]
                order, segment = command.parts[0]
                positions.append(bisect_left(self._source_orders, order))
                del self._ink_commands[id(segment)]
                self._discard_command(index)
            live_indices.difference_update(removed_indices)
            if live_indices:
                self._stale_ink_bounds.add(object_id)
                if first_removed:
                    self._ink_orders[object_id] = self.commands[min(live_indices)].parts[0][0]
            else:
                del self._object_commands[object_id]
                del self.object_bounds[object_id]
                del self._ink_orders[object_id]
                del self._ink_profiles[object_id]
                self._stale_ink_bounds.discard(object_id)
        return dirty, positions

    @staticmethod
    def _ink_part_halo(commands, selected_parts):
        positions = (index for index, command in enumerate(commands)
                     if id(command.segment) in selected_parts)
        return StrokeGeometryCache._ink_halo_positions(commands, positions)

    @staticmethod
    def _ink_halo_positions(commands, positions):
        parts = set(positions)
        selected = parts.copy()
        for index in parts:
            # Joins use adjacent nodes; rail controls extend another edge.
            # Include three nonzero edges at either end of a selected run.
            # Zero-length parts share a node and do not count as edges.
            for step in (-1, 1):
                neighbour, edges = index + step, 0
                if neighbour in parts:
                    continue
                while 0 <= neighbour < len(commands) and edges < 3:
                    selected.add(neighbour)
                    if not commands[neighbour].segment["line"].isNull():
                        edges += 1
                    neighbour += step
        return selected

    @classmethod
    def _ink_removal_dirty(cls, affected, removed_parts):
        groups, profiles, conservative = {}, {}, set()
        for command in affected:
            segment = command.segment
            object_id = segment["id"]
            groups.setdefault(command.ink_key, []).append(command)
            profile = (command.ink_key, segment.get("style"),
                       segment.get("options", {}).get("ink_version"))
            if profiles.setdefault(object_id, profile) != profile:
                conservative.add(object_id)
        for commands in groups.values():
            commands.sort(key=lambda command: command.parts[0][0])
            # Removing a first part may change alpha/z order or the nib chosen
            # for the entire silhouette. Mixed colours/profiles also need the
            # original first part when a clipped paint builds that silhouette.
            if id(commands[0].segment) in removed_parts:
                conservative.add(commands[0].segment["id"])
        dirty = QRectF()
        for commands in groups.values():
            if commands[0].segment["id"] in conservative:
                changed = range(len(commands))
            else:
                changed = cls._ink_part_halo(commands, removed_parts)
            for index in changed:
                command = commands[index]
                # The current ink outlines' control points stay within three
                # node radii, including the oblique entry; retain an AA margin.
                margin = max(command.segment["ink"]) * 1.5 + 1.0
                dirty = dirty.united(_rect(command.bounds, margin))
        return dirty

    def _remove_ink_parts(self, affected_ids, affected, removed_parts):
        # Variable-width ink has one independent spatial entry per part. The
        # surviving parts keep their geometry and grid membership. Recompute
        # only the aggregate selection bounds and first surviving z-order.
        for object_id in affected_ids:
            self.object_bounds.pop(object_id, None)
            self._ink_orders.pop(object_id, None)
            self._stale_ink_bounds.discard(object_id)
        dirty = self._ink_removal_dirty(affected, removed_parts)
        for command in affected:
            segment = command.segment
            object_id = segment['id']
            self._outlines.pop(command.ink_key, None)
            if id(segment) in removed_parts:
                index = command.index
                self._ink_commands.pop(id(segment))
                self._object_commands[object_id].remove(index)
                self._discard_command(index)
                continue
            order = command.parts[0][0]
            self._ink_orders[object_id] = min(order, self._ink_orders.get(object_id, order))
            rect = command.clip_bounds
            bounds = (rect.left()+1, rect.top()+1, rect.right()-1, rect.bottom()-1)
            self.object_bounds[object_id] = _union(self.object_bounds.get(object_id), bounds)
        for object_id in affected_ids:
            if not self._object_commands[object_id]:
                del self._object_commands[object_id]
                self._ink_profiles.pop(object_id, None)
        return dirty

    def _discard_command(self, index):
        self.commands[index] = None
        cells = self._command_cells.pop(index)
        if cells is None:
            self._wide_commands.discard(index)
        else:
            for cell in cells:
                self._remove_cell_entry(cell, index)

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
        self._whole_view = None
        dirty = QRectF()
        for command in affected:
            self._outlines.pop(command.ink_key, None)
            for _, segment in command.parts:
                self._ink_commands.pop(id(segment), None)
            dirty = dirty.united(command.clip_bounds)
            self._discard_command(command.index)
            if command.path is not None:
                segment = command.segment
                del self.groups[(segment['id'], segment.get('style'), bool(segment.get('marker')))]
        for object_id in affected_ids:
            self._object_commands.pop(object_id, None)
            self._ink_orders.pop(object_id, None)
            self._ink_profiles.pop(object_id, None)
            self._stale_ink_bounds.discard(object_id)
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
                self._ink_commands[id(command.segment)] = command.index
            self._object_commands.setdefault(command.segment['id'], set()).add(command.index)
            self._index_command(command)
            dirty = dirty.united(command.clip_bounds)
        self.groups.update(rebuilt.groups)
        self._ink_profiles.update(rebuilt._ink_profiles)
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
