"""Базові моделі предметної області без залежності від GUI та OpenCV."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class Gesture(str, Enum):
    NONE = "none"
    UNKNOWN = "unknown"
    OPEN_PALM = "open_palm"
    FIST = "fist"
    POINT = "point"
    PINCH = "pinch"
    VICTORY = "victory"
    MIDDLE = "middle"
    THREE_FINGERS = "three_fingers"
    THUMB_PINKY = "thumb_pinky"
    THUMB_RING = "thumb_ring"


class Mode(str, Enum):
    CONTROL = "control"
    CANVAS = "canvas"


GESTURE_LABELS = {
    Gesture.NONE: "Руку не знайдено",
    Gesture.UNKNOWN: "Жест не розпізнано",
    Gesture.OPEN_PALM: "Відкрита долоня",
    Gesture.FIST: "Кулак",
    Gesture.POINT: "Вказівний палець",
    Gesture.PINCH: "Щипок",
    Gesture.VICTORY: "Два пальці",
    Gesture.MIDDLE: "Середній палець",
    Gesture.THREE_FINGERS: "Три пальці",
    Gesture.THUMB_PINKY: "Великий + мізинець",
    Gesture.THUMB_RING: "Великий + безіменний",
}

GESTURE_HINTS = {
    Gesture.NONE: "Покажи руку вебкамері на відстані 40–80 см",
    Gesture.UNKNOWN: "Тримай долоню рівно або обери один із жестів",
    Gesture.OPEN_PALM: "Нейтральний жест — системні дії не виконуються",
    Gesture.FIST: "Одноразовий скріншот після утримання жесту",
    Gesture.POINT: "Рухай пальцем, щоб вести курсор або малювати",
    Gesture.PINCH: "Утримуй щипок і рухай руку — клік, малювання або перетягування",
    Gesture.VICTORY: "Рухай руку вгору або вниз для прокручування",
    Gesture.MIDDLE: "Один середній палець — правий клік",
    Gesture.THREE_FINGERS: "Середній, безіменний і мізинець — Play/Pause",
    Gesture.THUMB_PINKY: "Великий і мізинець — перемикання системних дій",
    Gesture.THUMB_RING: "Великий і безіменний — скриншот",
}


Point2 = tuple[float, float]
Landmark = tuple[float, float, float]


@dataclass(frozen=True)
class GestureReading:
    gesture: Gesture
    confidence: float
    cursor: Point2 | None
    fingers: tuple[bool, bool, bool, bool, bool]


@dataclass(frozen=True)
class StableGesture:
    gesture: Gesture
    previous: Gesture
    raw: Gesture
    confidence: float
    started: bool = False
    ended: bool = False


@dataclass(frozen=True)
class ActionEvent:
    gesture: Gesture
    action: str
    details: str
    simulated: bool = False


@dataclass
class FramePacket:
    frame: Any
    gesture: Gesture
    raw_gesture: Gesture
    confidence: float
    has_hand: bool
    fps: float
    frame_number: int
    source_name: str
    actions_enabled: bool
    mode: Mode
    simulated: bool