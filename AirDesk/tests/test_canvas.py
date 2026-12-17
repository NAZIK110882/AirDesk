import numpy as np
import pytest

from air_desk.canvas import AirCanvas
from air_desk.domain import Gesture


def test_canvas_draws_renders_saves_and_clears(tmp_path):
    canvas = AirCanvas()
    shape = (120, 160, 3)
    canvas.update(Gesture.POINT, (0.2, 0.2), shape, new_stroke=True)
    canvas.update(Gesture.POINT, (0.8, 0.8), shape)
    assert canvas.has_strokes

    frame = np.zeros(shape, dtype=np.uint8)
    rendered = canvas.render(frame)
    assert np.any(rendered != frame)

    path = tmp_path / "unicode_малюнок.png"
    canvas.save(path)
    assert path.exists()
    assert path.read_bytes().startswith(b"\x89PNG")

    canvas.clear()
    assert not canvas.has_strokes


def test_non_point_gesture_lifts_pen():
    canvas = AirCanvas()
    shape = (100, 100, 3)
    canvas.update(Gesture.POINT, (0.2, 0.2), shape)
    canvas.update(Gesture.OPEN_PALM, (0.2, 0.2), shape)
    assert canvas.has_strokes


def test_empty_canvas_cannot_be_saved(tmp_path):
    with pytest.raises(ValueError):
        AirCanvas().save(tmp_path / "empty.png")
