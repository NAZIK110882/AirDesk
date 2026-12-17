"""Геометрична класифікація жестів за 21 нормалізованою точкою MediaPipe."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .domain import Gesture, GestureReading, Landmark, Point2


FINGERS = {
    "index": (5, 6, 8),
    "middle": (9, 10, 12),
    "ring": (13, 14, 16),
    "pinky": (17, 18, 20),
}


def _distance(a: Landmark, b: Landmark) -> float:
    return math.sqrt(sum((a[index] - b[index]) ** 2 for index in range(3)))


def _midpoint(a: Landmark, b: Landmark) -> Point2:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _hand_scale(points: Sequence[Landmark]) -> float:
    # Відстані між кісточками майже не змінюються під час згинання пальців.
    # Нормування на них зменшує залежність від відстані руки до камери.
    return max(
        _distance(points[0], points[9]),
        _distance(points[5], points[17]) * 0.75,
        1e-6,
    )


def _finger_extended(
    points: Sequence[Landmark], mcp: int, pip: int, tip: int
) -> bool:
    wrist = points[0]
    return (
        _distance(points[tip], wrist) > _distance(points[pip], wrist) * 1.08
        and _distance(points[tip], points[mcp])
        > _distance(points[pip], points[mcp]) * 1.08
        and _distance(points[tip], points[pip])
        > _distance(points[mcp], points[pip]) * 0.72
    )


def _unknown(fingers: tuple[bool, bool, bool, bool, bool] | None = None) -> GestureReading:
    return GestureReading(
        gesture=Gesture.UNKNOWN,
        confidence=0.0,
        cursor=None,
        fingers=fingers or (False, False, False, False, False),
    )


def classify_landmarks(points: Sequence[Landmark]) -> GestureReading:
    """Повертає жест, евристичну впевненість і точку для курсора.

    Функція не використовує координати екрана чи системні виклики, тому її
    можна окремо тестувати на записаних або синтетичних landmarks.
    """

    if len(points) != 21:
        return _unknown()
    if any(
        len(point) != 3 or not all(math.isfinite(value) for value in point)
        for point in points
    ):
        return _unknown()

    scale = _hand_scale(points)
    if scale <= 1e-5:
        return _unknown()

    thumb_extended = (
        _distance(points[4], points[17]) > _distance(points[3], points[17]) * 1.04
        and _distance(points[4], points[2]) / scale > 0.85
    )
    extended = {
        name: _finger_extended(points, *indices)
        for name, indices in FINGERS.items()
    }
    fingers = (
        thumb_extended,
        extended["index"],
        extended["middle"],
        extended["ring"],
        extended["pinky"],
    )
    non_thumb_count = sum(fingers[1:])
    pinch_ratio = _distance(points[4], points[8]) / scale

    # Комбінації великого пальця перевіряємо до звичайних жестів.
    middle_thumb_distance = _distance(points[4], points[12]) / scale
    ring_thumb_distance = _distance(points[4], points[16]) / scale
    pinky_thumb_distance = _distance(points[4], points[20]) / scale

    if (
        extended["middle"]
        and not any((extended["index"], extended["ring"], extended["pinky"]))
        and middle_thumb_distance < 0.68
    ):
        return GestureReading(
            Gesture.MIDDLE,
            0.90,
            (points[12][0], points[12][1]),
            fingers,
        )

    if (
        extended["ring"]
        and not any((extended["index"], extended["middle"], extended["pinky"]))
        and ring_thumb_distance < 0.68
    ):
        return GestureReading(
            Gesture.THUMB_RING,
            0.90,
            (points[16][0], points[16][1]),
            fingers,
        )

    if (
        extended["pinky"]
        and not any((extended["index"], extended["middle"], extended["ring"]))
        and pinky_thumb_distance < 0.75
    ):
        return GestureReading(
            Gesture.THUMB_PINKY,
            0.88,
            _midpoint(points[4], points[20]),
            fingers,
        )

    # Щипок перевіряємо до кулака: під час щипка великого й вказівного пальців
    # їхні кінчики можуть бути біля один одного навіть за зімкненими рештою.
    if pinch_ratio < 0.43 and (sum(fingers[2:]) >= 2 or extended["index"]):
        confidence = min(0.99, 0.76 + max(0.0, 0.43 - pinch_ratio))
        return GestureReading(
            Gesture.PINCH, confidence, _midpoint(points[4], points[8]), fingers
        )

    if non_thumb_count == 0:
        return GestureReading(Gesture.FIST, 0.94, None, fingers)

    if non_thumb_count == 4:
        openness = min(_distance(points[tip], points[0]) / scale for tip in (8, 12, 16, 20))
        confidence = min(0.99, 0.72 + openness * 0.08)
        palm = tuple(points[index] for index in (0, 5, 9, 13, 17))
        cursor = (
            sum(point[0] for point in palm) / len(palm),
            sum(point[1] for point in palm) / len(palm),
        )
        return GestureReading(Gesture.OPEN_PALM, confidence, cursor, fingers)

    if (
        extended["index"]
        and extended["middle"]
        and not extended["ring"]
        and not extended["pinky"]
        and _distance(points[8], points[12]) / scale > 0.42
    ):
        return GestureReading(
            Gesture.VICTORY, 0.91, _midpoint(points[8], points[12]), fingers
        )

    if (
        extended["middle"]
        and extended["ring"]
        and extended["pinky"]
        and not extended["index"]
    ):
        return GestureReading(
            Gesture.THREE_FINGERS,
            0.91,
            _midpoint(points[12], points[20]),
            fingers,
        )


    if extended["index"] and not any((extended["middle"], extended["ring"], extended["pinky"])):
        return GestureReading(
            Gesture.POINT, 0.90, (points[8][0], points[8][1]), fingers
        )

    return _unknown(fingers)
