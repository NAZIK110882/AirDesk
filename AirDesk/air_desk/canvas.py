"""Цифрове полотно для малювання вказівним пальцем у повітрі."""

from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

from .domain import Gesture, Point2


class AirCanvas:
    LINE_COLOR = (255, 124, 138)  # #8A7CFF у BGR

    def __init__(self) -> None:
        self._canvas: np.ndarray | None = None
        self._previous: tuple[int, int] | None = None
        self._lock = threading.Lock()

    def _ensure_size(self, shape: tuple[int, ...]) -> None:
        expected = (shape[0], shape[1], 3)
        if self._canvas is None or self._canvas.shape != expected:
            self._canvas = np.zeros(expected, dtype=np.uint8)
            self._previous = None

    def lift(self) -> None:
        with self._lock:
            self._previous = None

    def clear(self) -> None:
        with self._lock:
            if self._canvas is not None:
                self._canvas.fill(0)
            self._previous = None

    @property
    def has_strokes(self) -> bool:
        with self._lock:
            return self._canvas is not None and bool(np.any(self._canvas))

    def update(
        self,
        gesture: Gesture,
        cursor: Point2 | None,
        frame_shape: tuple[int, ...],
        new_stroke: bool = False,
    ) -> None:
        with self._lock:
            self._ensure_size(frame_shape)
            if gesture is not Gesture.POINT or cursor is None:
                self._previous = None
                return

            height, width = frame_shape[:2]
            point = (
                int(np.clip(cursor[0], 0, 1) * (width - 1)),
                int(np.clip(cursor[1], 0, 1) * (height - 1)),
            )
            if new_stroke:
                self._previous = None
            if self._previous is not None:
                cv2.line(
                    self._canvas,
                    self._previous,
                    point,
                    self.LINE_COLOR,
                    thickness=6,
                    lineType=cv2.LINE_AA,
                )
            else:
                cv2.circle(self._canvas, point, 4, self.LINE_COLOR, -1, cv2.LINE_AA)
            self._previous = point

    def render(self, frame: np.ndarray) -> np.ndarray:
        with self._lock:
            self._ensure_size(frame.shape)
            if not np.any(self._canvas):
                return frame
            output = frame.copy()
            mask = np.any(self._canvas > 0, axis=2)
            blended = cv2.addWeighted(frame, 0.30, self._canvas, 0.85, 0)
            output[mask] = blended[mask]
            return output

    def save(self, path: Path) -> None:
        with self._lock:
            if self._canvas is None or not np.any(self._canvas):
                raise ValueError("Полотно порожнє. Спочатку намалюй щось у повітрі.")
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            image = np.full(self._canvas.shape, 255, dtype=np.uint8)
            mask = np.any(self._canvas > 0, axis=2)
            image[mask] = self._canvas[mask]
            success, encoded = cv2.imencode(".png", image)
            if not success:
                raise OSError("Не вдалося підготувати PNG-файл")
            path.write_bytes(encoded.tobytes())
