# SPDX-License-Identifier: GPL-3.0-or-later
"""Stable centered placement in Qt logical screen coordinates."""
from PyQt6.QtCore import QRect, QSize


def clear_slots(area, obstacles, minimum):
    slots = [QRect(area)]
    for obstacle in obstacles:
        remaining = []
        for slot in slots:
            cut = slot.intersected(obstacle)
            if cut.isEmpty():
                remaining.append(slot)
                continue
            remaining.extend((
                QRect(slot.left(), slot.top(), cut.left() - slot.left(), slot.height()),
                QRect(cut.right() + 1, slot.top(), slot.right() - cut.right(), slot.height()),
                QRect(slot.left(), slot.top(), slot.width(), cut.top() - slot.top()),
                QRect(slot.left(), cut.bottom() + 1, slot.width(), slot.bottom() - cut.bottom()),
            ))
        slots = []
        for slot in remaining:
            if (slot.width() < minimum.width() or slot.height() < minimum.height()
                    or any(other.contains(slot) for other in slots)):
                continue
            slots = [other for other in slots if not slot.contains(other)]
            slots.append(slot)
    return slots


def centered_geometry(size, available, obstacles=(), *, previous=None, minimum=None, gap=12):
    if size.isEmpty() or available.isEmpty():
        raise ValueError('positive size and work area required')
    blockers = tuple(QRect(rect) for rect in obstacles if not rect.isEmpty())
    size = size.boundedTo(available.size())
    minimum = (minimum or size).boundedTo(size)
    padded = tuple(rect.adjusted(-gap, -gap, gap, gap) for rect in blockers)
    if (previous is not None and previous.size() == size and available.contains(previous)
            and not any(previous.intersects(rect) for rect in padded)):
        return QRect(previous)
    center = available.center()

    def in_slot(slot):
        fitted = size.boundedTo(slot.size())
        x = max(slot.left(), min(center.x() - fitted.width() // 2,
                                slot.right() + 1 - fitted.width()))
        y = max(slot.top(), min(center.y() - fitted.height() // 2,
                               slot.bottom() + 1 - fitted.height()))
        return QRect(x, y, fitted.width(), fitted.height())

    for avoid in (padded, blockers):
        slots = clear_slots(available, avoid, minimum)
        if slots:
            return min((in_slot(slot) for slot in slots), key=lambda rect: (
                -rect.width() * rect.height(),
                (rect.center().x() - center.x()) ** 2 + (rect.center().y() - center.y()) ** 2,
                rect.y(), rect.x()))
    # Physically insufficient room: keep the action controls within the screen.
    candidates = [in_slot(available)]
    for rect in blockers:
        for point in ((rect.left() - size.width(), available.top()),
                      (rect.right() + 1, available.top()),
                      (available.left(), rect.top() - size.height()),
                      (available.left(), rect.bottom() + 1)):
            x = max(available.left(), min(point[0], available.right() + 1 - size.width()))
            y = max(available.top(), min(point[1], available.bottom() + 1 - size.height()))
            candidates.append(QRect(x, y, size.width(), size.height()))
    return min(candidates, key=lambda candidate: sum(
        max(0, candidate.intersected(rect).width()) * max(0, candidate.intersected(rect).height())
        for rect in blockers))
