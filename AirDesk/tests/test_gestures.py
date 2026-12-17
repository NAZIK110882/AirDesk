import math

import pytest

from air_desk.domain import Gesture
from air_desk.gestures import classify_landmarks
from helpers import make_hand


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        ("open", Gesture.OPEN_PALM),
        ("fist", Gesture.FIST),
        ("point", Gesture.POINT),
        ("pinch", Gesture.PINCH),
        ("victory", Gesture.VICTORY),
    ],
)
def test_classifies_all_supported_gestures(fixture, expected):
    reading = classify_landmarks(make_hand(fixture))
    assert reading.gesture is expected
    assert reading.confidence > 0.7


def test_classification_is_scale_invariant():
    original = make_hand("point")
    scaled = [(x * 0.55 + 0.1, y * 0.55 + 0.15, z * 0.55) for x, y, z in original]
    assert classify_landmarks(scaled).gesture is Gesture.POINT


def test_classification_does_not_depend_on_vertical_hand_orientation():
    points = make_hand("point")
    wrist_x, wrist_y, _ = points[0]
    rotated = []
    for x, y, z in points:
        dx, dy = x - wrist_x, y - wrist_y
        rotated.append((wrist_x - dy, wrist_y + dx, z))
    assert classify_landmarks(rotated).gesture is Gesture.POINT


def test_point_and_victory_have_cursor_coordinates():
    assert classify_landmarks(make_hand("point")).cursor is not None
    assert classify_landmarks(make_hand("victory")).cursor is not None


def test_invalid_landmarks_return_unknown_instead_of_crashing():
    assert classify_landmarks([]).gesture is Gesture.UNKNOWN
    points = make_hand("open")
    points[8] = (math.nan, 0.2, 0.0)
    assert classify_landmarks(points).gesture is Gesture.UNKNOWN


def test_pinch_is_not_classified_as_fist():
    reading = classify_landmarks(make_hand("pinch"))
    assert reading.gesture is Gesture.PINCH
    assert reading.gesture is not Gesture.FIST


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        ("thumb_middle", Gesture.MIDDLE),
        ("thumb_ring", Gesture.THUMB_RING),
        ("thumb_pinky", Gesture.THUMB_PINKY),
    ],
)
def test_thumb_combination_gestures(fixture, expected):
    assert classify_landmarks(make_hand(fixture)).gesture is expected
