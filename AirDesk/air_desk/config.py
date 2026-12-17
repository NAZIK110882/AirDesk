"""Налаштування та розташування користувацьких даних."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path


@dataclass
class Settings:
    camera_index: int = 0
    camera_width: int = 640
    camera_height: int = 360
    detection_confidence: float = 0.65
    tracking_confidence: float = 0.60
    smoothing: float = 0.38
    gesture_window: int = 5
    gesture_min_hits: int = 3
    missing_grace_frames: int = 8
    click_cooldown: float = 0.70
    screenshot_cooldown: float = 1.50
    scroll_speed: int = 1100
    safe_demo: bool = True

    @classmethod
    def load(cls, path: Path) -> "Settings":
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            allowed = {field.name for field in fields(cls)}
            values = {key: value for key, value in raw.items() if key in allowed}
            settings = cls(**values)
            settings.camera_index = min(20, max(0, int(settings.camera_index)))
            settings.camera_width = min(3840, max(320, int(settings.camera_width)))
            settings.camera_height = min(2160, max(240, int(settings.camera_height)))
            if settings.camera_width == 960 and settings.camera_height == 540:
                settings.camera_width = 640
                settings.camera_height = 360
            settings.detection_confidence = min(
                1.0, max(0.05, float(settings.detection_confidence))
            )
            settings.tracking_confidence = min(
                1.0, max(0.05, float(settings.tracking_confidence))
            )
            settings.smoothing = min(0.95, max(0.05, float(settings.smoothing)))
            settings.gesture_window = min(30, max(1, int(settings.gesture_window)))
            settings.gesture_min_hits = min(
                settings.gesture_window,
                max(1, int(settings.gesture_min_hits)),
            )
            settings.missing_grace_frames = min(
                30, max(0, int(settings.missing_grace_frames))
            )
            settings.click_cooldown = min(
                10.0, max(0.05, float(settings.click_cooldown))
            )
            settings.screenshot_cooldown = min(
                30.0, max(0.10, float(settings.screenshot_cooldown))
            )
            settings.scroll_speed = min(5000, max(100, int(settings.scroll_speed)))
            settings.safe_demo = bool(settings.safe_demo)
            return settings
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)


@dataclass(frozen=True)
class AppPaths:
    root: Path
    database: Path
    screenshots: Path
    drawings: Path
    settings_file: Path

    @classmethod
    def default(cls) -> "AppPaths":
        base = Path(os.environ.get("AIRDESK_DATA_DIR", Path.home() / "AirDesk"))
        return cls(
            root=base,
            database=base / "airdesk.db",
            screenshots=base / "screenshots",
            drawings=base / "drawings",
            settings_file=base / "settings.json",
        )

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.screenshots.mkdir(parents=True, exist_ok=True)
        self.drawings.mkdir(parents=True, exist_ok=True)
