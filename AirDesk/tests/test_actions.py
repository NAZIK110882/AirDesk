from air_desk.actions import ActionEngine
from air_desk.config import AppPaths, Settings
from air_desk.domain import Gesture, StableGesture
from helpers import FakeBackend


def make_paths(tmp_path):
    return AppPaths(
        root=tmp_path,
        database=tmp_path / "test.db",
        screenshots=tmp_path / "screenshots",
        drawings=tmp_path / "drawings",
        settings_file=tmp_path / "settings.json",
    )


def stable(gesture, started=False):
    return StableGesture(gesture, Gesture.NONE, gesture, 0.9, started=started)


def test_point_moves_cursor_but_logs_only_start(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(), make_paths(tmp_path))
    events = engine.process(stable(Gesture.POINT, True), (0.5, 0.5))
    assert backend.calls[0] == ("move", 500, 250)
    assert len(events) == 1
    assert engine.process(stable(Gesture.POINT), (0.5, 0.5)) == []


def test_pinch_holds_left_button_until_gesture_ends(tmp_path):
    backend = FakeBackend()
    now = [10.0]
    settings = Settings(click_cooldown=1.0)
    engine = ActionEngine(backend, settings, make_paths(tmp_path), clock=lambda: now[0])
    engine.process(stable(Gesture.PINCH, True), (0.5, 0.5))
    engine.process(stable(Gesture.PINCH), (0.6, 0.5))
    assert backend.calls.count(("mouse_down",)) == 1
    assert ("move", 594, 250) in backend.calls
    assert engine.is_dragging

    engine.process(stable(Gesture.POINT), (0.7, 0.5))
    assert backend.calls.count(("mouse_up",)) == 1
    assert not engine.is_dragging


def test_victory_scrolls_from_vertical_movement(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(scroll_speed=1000), make_paths(tmp_path))
    engine.process(stable(Gesture.VICTORY, True), (0.5, 0.7))
    engine.process(stable(Gesture.VICTORY), (0.5, 0.5))
    assert ("scroll", 200) in backend.calls


def test_middle_finger_right_clicks(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(), make_paths(tmp_path))
    events = engine.process(stable(Gesture.MIDDLE, True), (0.5, 0.5))
    assert ("right_click",) in backend.calls
    assert events[0].action == "right_click"


def test_three_fingers_toggle_media(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(), make_paths(tmp_path))
    events = engine.process(stable(Gesture.THREE_FINGERS, True), (0.5, 0.5))
    assert ("media_play_pause",) in backend.calls
    assert events[0].action == "media_play_pause"


def test_thumb_ring_takes_screenshot(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(), make_paths(tmp_path))
    events = engine.process(stable(Gesture.THUMB_RING, True), (0.5, 0.5))
    assert any(call[0] == "screenshot" for call in backend.calls)
    assert events[0].action == "screenshot"


def test_fist_saves_screenshot(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(), make_paths(tmp_path))
    events = engine.process(stable(Gesture.FIST, True), None)
    assert events[0].action == "screenshot"
    screenshot_call = next(call for call in backend.calls if call[0] == "screenshot")
    assert screenshot_call[1].exists()


def test_low_confidence_fist_does_not_screenshot(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(), make_paths(tmp_path))
    uncertain = StableGesture(
        Gesture.FIST,
        Gesture.NONE,
        Gesture.FIST,
        0.40,
        started=True,
    )
    assert engine.process(uncertain, None) == []
    assert not any(call[0] == "screenshot" for call in backend.calls)


def test_safe_demo_never_calls_real_backend(tmp_path):
    backend = FakeBackend()
    engine = ActionEngine(backend, Settings(), make_paths(tmp_path))
    events = engine.process(stable(Gesture.PINCH, True), (0.5, 0.5), simulated=True)
    assert backend.calls == []
    assert events[0].simulated
