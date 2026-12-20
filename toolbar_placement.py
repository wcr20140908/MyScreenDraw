# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure geometry for the split logo/toolbar default docking positions."""

from PyQt6.QtCore import QPoint, QRect, QSize


def normalize_dock_edge(edge, orientation):
    """Return an edge valid for the current toolbar orientation."""
    if orientation == "landscape":
        return "bottom"
    if edge in ("left", "right"):
        return edge
    return "left"


def dock_positions(area, orientation, edge, logo_size, toolbar_size, gap, *, toolbar_visible=True):
    """Return ``(logo_pos, toolbar_pos)`` centered on the requested screen edge.

    ``area`` is deliberately supplied by the caller: normal mode passes the
    work area (above the taskbar), while whiteboard mode passes the full screen.
    The returned pair is clamped as one attached group, so neither window can
    overlap the other or cross the selected screen boundary.
    """
    area = QRect(area)
    logo_size = QSize(logo_size)
    toolbar_size = QSize(toolbar_size)
    gap = max(0, int(gap))
    horizontal_edge = edge if edge in ("left", "right") else "left"
    edge = normalize_dock_edge(edge, orientation)

    if not toolbar_visible:
        group_w, group_h = logo_size.width(), logo_size.height()
        if orientation == "landscape":
            x = (area.left() if horizontal_edge == "left"
                 else area.right() - group_w + 1)
            y = area.bottom() - group_h + 1
        elif edge == "right":
            x = area.right() - group_w + 1
            y = area.top() + max(0, (area.height() - group_h) // 2)
        else:
            x = area.left()
            y = area.top() + max(0, (area.height() - group_h) // 2)
        return QPoint(x, y), QPoint(x, y)

    if orientation == "landscape":
        group_w = logo_size.width() + gap + toolbar_size.width()
        group_h = max(logo_size.height(), toolbar_size.height())
        x = (area.left() if horizontal_edge == "left"
             else area.right() - group_w + 1)
        y = area.bottom() - group_h + 1
        logo = QPoint(x, y + max(0, (group_h - logo_size.height()) // 2))
        toolbar = QPoint(x + logo_size.width() + gap,
                        y + max(0, (group_h - toolbar_size.height()) // 2))
        return logo, toolbar

    group_w = max(logo_size.width(), toolbar_size.width())
    group_h = logo_size.height() + gap + toolbar_size.height()
    y = area.top() + max(0, (area.height() - group_h) // 2)
    x = area.right() - group_w + 1 if edge == "right" else area.left()
    logo = QPoint(x + max(0, (group_w - logo_size.width()) // 2), y)
    toolbar = QPoint(x + max(0, (group_w - toolbar_size.width()) // 2),
                     y + logo_size.height() + gap)
    return logo, toolbar
