import json

from air_desk.config import Settings
from air_desk.database import SessionRepository
from air_desk.domain import ActionEvent, Gesture


def test_repository_stores_sessions_events_and_stats(tmp_path):
    repository = SessionRepository(tmp_path / "data" / "airdesk.db")
    session = repository.start_session("Тестова камера")
    repository.log_event(session, ActionEvent(Gesture.PINCH, "click", "Тестовий клік"))
    repository.log_event(
        session, ActionEvent(Gesture.FIST, "screenshot", "Тестовий скриншот", simulated=True)
    )
    repository.finish_session(session, frames=42, actions=2)

    events = repository.recent_events()
    assert len(events) == 2
    assert events[0]["action"] == "screenshot"
    assert dict(repository.gesture_stats()) == {"fist": 1, "pinch": 1}
    summary = repository.summary()
    assert summary == {"sessions": 1, "events": 2, "screenshots": 0}

    repository.clear_history()
    assert repository.recent_events() == []
    assert repository.summary()["sessions"] == 0


def test_settings_round_trip_and_corrupt_file_recovery(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(camera_index=2, smoothing=0.55, scroll_speed=900)
    settings.save(path)
    loaded = Settings.load(path)
    assert loaded.camera_index == 2
    assert loaded.smoothing == 0.55
    assert loaded.scroll_speed == 900

    path.write_text("{ definitely not json", encoding="utf-8")
    assert Settings.load(path) == Settings()


def test_settings_ignore_unknown_fields(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"camera_index": 1, "unexpected": "value"}), encoding="utf-8")
    assert Settings.load(path).camera_index == 1


def test_old_camera_resolution_is_migrated_to_fast_preset(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"camera_width": 960, "camera_height": 540}),
        encoding="utf-8",
    )
    loaded = Settings.load(path)
    assert loaded.camera_width == 640
    assert loaded.camera_height == 360


def test_settings_clamp_invalid_ranges(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "camera_index": -5,
                "camera_width": 50,
                "camera_height": 9000,
                "smoothing": 4.0,
                "gesture_window": 1,
                "gesture_min_hits": 20,
                "scroll_speed": -100,
            }
        ),
        encoding="utf-8",
    )
    loaded = Settings.load(path)
    assert loaded.camera_index == 0
    assert loaded.camera_width == 320
    assert loaded.camera_height == 2160
    assert loaded.smoothing == 0.95
    assert loaded.gesture_min_hits == 1
    assert loaded.scroll_speed == 100
