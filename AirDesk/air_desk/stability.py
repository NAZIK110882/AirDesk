"""Тимчасова стабілізація жестів і згладжування координат."""

from __future__ import annotations

from collections import Counter, deque

from .domain import Gesture, Point2, StableGesture


class GestureStabilizer:
    """Приймає жест лише після кількох узгоджених спостережень."""

    def __init__(self, window: int = 5, min_hits: int = 3, missing_grace: int = 4):
        if window < 1 or not 1 <= min_hits <= window:
            raise ValueError("Потрібно: window >= min_hits >= 1")
        self.window = window
        self.min_hits = min_hits
        self.missing_grace = missing_grace
        self._samples: deque[Gesture] = deque(maxlen=window)
        self._stable = Gesture.NONE
        self._missing = 0

    @property
    def stable(self) -> Gesture:
        return self._stable

    def reset(self) -> None:
        self._samples.clear()
        self._stable = Gesture.NONE
        self._missing = 0

    def update(self, raw: Gesture, confidence: float = 0.0) -> StableGesture:
        previous = self._stable

        if raw in (Gesture.NONE, Gesture.UNKNOWN):
            self._missing += 1
            if self._stable is not Gesture.NONE and self._missing > self.missing_grace:
                self._stable = Gesture.NONE
                self._samples.clear()
                return StableGesture(
                    self._stable, previous, raw, confidence, ended=True
                )
            return StableGesture(self._stable, previous, raw, confidence)

        self._missing = 0
        self._samples.append(raw)
        candidate, hits = Counter(self._samples).most_common(1)[0]

        if hits >= self.min_hits and candidate is not self._stable:
            self._stable = candidate
            return StableGesture(
                candidate,
                previous,
                raw,
                confidence,
                started=True,
                ended=previous not in (Gesture.NONE, Gesture.UNKNOWN),
            )

        return StableGesture(self._stable, previous, raw, confidence)


class CursorSmoother:
    """Експоненційне згладжування: alpha — вага нового вимірювання."""

    def __init__(self, alpha: float = 0.38):
        self.alpha = min(1.0, max(0.01, alpha))
        self._point: Point2 | None = None

    def reset(self) -> None:
        self._point = None

    def update(self, point: Point2) -> Point2:
        point = (
            min(1.0, max(0.0, point[0])),
            min(1.0, max(0.0, point[1])),
        )
        if self._point is None:
            self._point = point
        else:
            self._point = (
                self._point[0] + self.alpha * (point[0] - self._point[0]),
                self._point[1] + self.alpha * (point[1] - self._point[1]),
            )
        return self._point


class ScreenMapper:
    """Перетворює координати камери на безпечну робочу зону екрана."""

    def __init__(self, width: int, height: int, margin_x: float = 0.03, margin_y: float = 0.05):
        if width <= 0 or height <= 0:
            raise ValueError("Розміри екрана мають бути додатними")
        self.width = width
        self.height = height
        self.margin_x = margin_x
        self.margin_y = margin_y

    def map(self, point: Point2) -> tuple[int, int]:
        left = self.width * self.margin_x
        top = self.height * self.margin_y
        usable_width = self.width * (1 - 2 * self.margin_x)
        usable_height = self.height * (1 - 2 * self.margin_y)
        x = left + min(1.0, max(0.0, point[0])) * usable_width
        y = top + min(1.0, max(0.0, point[1])) * usable_height
        return round(x), round(y)