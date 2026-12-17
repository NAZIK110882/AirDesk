"""MediaPipe hand tracking і авторська візуалізація опорних точок."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .domain import GestureReading, Landmark
from .gestures import classify_landmarks


HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)


@dataclass(frozen=True)
class TrackedHand:
    landmarks: tuple[Landmark, ...]
    reading: GestureReading
    handedness: str


class HandTracker:
    def __init__(self, detection_confidence: float, tracking_confidence: float):
        try:
            import mediapipe as mp
        except ImportError as exc:
            raise RuntimeError(
                "MediaPipe не встановлено. Виконай: python -m pip install -r requirements.txt"
            ) from exc

        if not hasattr(mp, "solutions"):
            raise RuntimeError(
                "Несумісна версія MediaPipe. Встанови залежності з requirements.txt."
            )

        self._mp = mp
        self._hands = mp.solutions.hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            model_complexity=0,
            min_detection_confidence=detection_confidence,
            min_tracking_confidence=tracking_confidence,
        )

    def process(self, frame: Any) -> TrackedHand | None:
        import cv2

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        results = self._hands.process(rgb)
        if not results.multi_hand_landmarks:
            return None

        hand = results.multi_hand_landmarks[0]
        landmarks = tuple(
            (float(point.x), float(point.y), float(point.z)) for point in hand.landmark
        )
        handedness = "Right"
        if results.multi_handedness:
            handedness = results.multi_handedness[0].classification[0].label
        return TrackedHand(landmarks, classify_landmarks(landmarks), handedness)

    def draw(self, frame: Any, landmarks: tuple[Landmark, ...]) -> None:
        import cv2

        height, width = frame.shape[:2]
        points = [
            (
                int(min(1.0, max(0.0, point[0])) * (width - 1)),
                int(min(1.0, max(0.0, point[1])) * (height - 1)),
            )
            for point in landmarks
        ]
        for start, end in HAND_CONNECTIONS:
            cv2.line(frame, points[start], points[end], (255, 124, 138), 2, cv2.LINE_AA)
        for index, point in enumerate(points):
            is_tip = index in (4, 8, 12, 16, 20)
            color = (91, 184, 243) if is_tip else (242, 234, 233)
            radius = 5 if is_tip else 3
            cv2.circle(frame, point, radius, color, -1, cv2.LINE_AA)

    def close(self) -> None:
        self._hands.close()
