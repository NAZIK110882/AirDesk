import pytest

from air_desk.domain import Gesture
from air_desk.stability import CursorSmoother, GestureStabilizer, ScreenMapper


def test_gesture_requires_minimum_number_of_hits():
    stabilizer = GestureStabilizer(window=5, min_hits=3)
    assert stabilizer.update(Gesture.POINT).gesture is Gesture.NONE
    assert stabilizer.update(Gesture.POINT).gesture is Gesture.NONE
    result = stabilizer.update(Gesture.POINT)
    assert result.gesture is Gesture.POINT
    assert result.started
    assert not stabilizer.update(Gesture.POINT).started


def test_short_tracking_loss_does_not_drop_active_gesture():
    stabilizer = GestureStabilizer(window=3, min_hits=2, missing_grace=2)
    stabilizer.update(Gesture.FIST)
    stabilizer.update(Gesture.FIST)
    assert stabilizer.update(Gesture.NONE).gesture is Gesture.FIST
    assert stabilizer.update(Gesture.UNKNOWN).gesture is Gesture.FIST
    result = stabilizer.update(Gesture.NONE)
    assert result.gesture is Gesture.NONE
    assert result.ended


def test_smoother_reduces_jump_and_clamps_coordinates():
    smoother = CursorSmoother(alpha=0.5)
    assert smoother.update((0.5, 0.5)) == (0.5, 0.5)
    assert smoother.update((1.5, -0.5)) == (0.75, 0.25)
    smoother.reset()
    assert smoother.update((0.2, 0.4)) == (0.2, 0.4)


def test_screen_mapper_uses_center_and_safe_margins():
    mapper = ScreenMapper(1000, 500, margin_x=0.1, margin_y=0.2)
    assert mapper.map((0.5, 0.5)) == (500, 250)
    assert mapper.map((0.0, 0.0)) == (100, 100)
    assert mapper.map((1.0, 1.0)) == (900, 400)


def test_stabilizer_validates_window():
    with pytest.raises(ValueError):
        GestureStabilizer(window=2, min_hits=3)
