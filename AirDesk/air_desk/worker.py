"""Фоновий цикл захоплення відео, розпізнавання та виконання дій."""

from __future__ import annotations

import queue
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .actions import ActionEngine, SystemBackend
from .canvas import AirCanvas
from .config import AppPaths, Settings
from .database import SessionRepository
from .domain import ActionEvent, FramePacket, Gesture, Mode
from .stability import CursorSmoother, GestureStabilizer
from .vision import HandTracker


@dataclass(frozen=True)
class WorkerNotice:
    kind: str
    message: str
    event: ActionEvent | None = None


class _PreviewBackend:
    """Екранний backend для безпечного демо; реальні методи не викликаються."""

    def screen_size(self) -> tuple[int, int]:
        return 1920, 1080

    def move_to(self, x: int, y: int) -> None:
        pass

    def mouse_down(self) -> None:
        pass

    def mouse_up(self) -> None:
        pass

    def scroll(self, amount: int) -> None:
        pass

    def screenshot(self, path: Path) -> None:
        pass

    def right_click(self) -> None:
        pass

    def media_play_pause(self) -> None:
        pass


class VisionWorker:
    def __init__(
        self,
        settings: Settings,
        paths: AppPaths,
        repository: SessionRepository,
        source: str = "camera",
        video_path: Path | None = None,
    ) -> None:
        self.settings = settings
        self.paths = paths
        self.repository = repository
        self.source = source
        self.video_path = video_path
        self.simulated = source == "video" and settings.safe_demo
        self.source_name = (
            f"Камера {settings.camera_index}"
            if source == "camera"
            else str(video_path.name if video_path else "Відео")
        )
        self.frames: queue.Queue[FramePacket] = queue.Queue(maxsize=1)
        self.notices: queue.Queue[WorkerNotice] = queue.Queue()
        self.canvas = AirCanvas()
        self._stop_event = threading.Event()
        self._actions_enabled = threading.Event()
        self._mode = Mode.CONTROL
        self._thread: threading.Thread | None = None

    @property
    def mode(self) -> Mode:
        return self._mode

    @property
    def actions_enabled(self) -> bool:
        return self._actions_enabled.is_set()

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="AirDeskVision", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def set_actions_enabled(self, enabled: bool) -> None:
        if enabled:
            self._actions_enabled.set()
        else:
            self._actions_enabled.clear()

    def set_mode(self, mode: Mode) -> None:
        if mode is not self._mode:
            self._mode = mode
            self.canvas.lift()

    def set_smoothing(self, value: float) -> None:
        self.settings.smoothing = value

    def clear_canvas(self) -> None:
        self.canvas.clear()

    def save_canvas(self, path: Path) -> None:
        self.canvas.save(path)

    def _notify(self, kind: str, message: str, event: ActionEvent | None = None) -> None:
        self.notices.put(WorkerNotice(kind, message, event))

    def _publish_frame(self, packet: FramePacket) -> None:
        try:
            self.frames.put_nowait(packet)
        except queue.Full:
            try:
                self.frames.get_nowait()
            except queue.Empty:
                pass
            try:
                self.frames.put_nowait(packet)
            except queue.Full:
                pass

    def _open_capture(self, cv2: Any) -> Any:
        if self.source == "video":
            if not self.video_path or not self.video_path.is_file():
                raise RuntimeError("Відеофайл не знайдено. Обери інший файл.")
            capture = cv2.VideoCapture(str(self.video_path))
        elif sys.platform.startswith("win"):
            capture = cv2.VideoCapture(self.settings.camera_index, cv2.CAP_DSHOW)
        else:
            capture = cv2.VideoCapture(self.settings.camera_index)

        if not capture.isOpened():
            capture.release()
            if self.source == "video":
                raise RuntimeError("Цей відеофайл не вдається відкрити через OpenCV.")
            raise RuntimeError(
                f"Камеру {self.settings.camera_index} не знайдено або вона зайнята іншою програмою."
            )
        return capture

    def _run(self) -> None:
        capture = None
        tracker = None
        engine = None
        frame_count = 0
        action_count = 0
        session_id = self.repository.start_session(self.source_name)

        try:
            import cv2

            self.paths.ensure()
            capture = self._open_capture(cv2)
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.settings.camera_width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.settings.camera_height)
            if self.source == "camera":
                capture.set(cv2.CAP_PROP_FPS, 30)
                if sys.platform.startswith("win"):
                    capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            tracker = HandTracker(
                self.settings.detection_confidence,
                self.settings.tracking_confidence,
            )
            backend = _PreviewBackend() if self.simulated else SystemBackend()
            engine = ActionEngine(backend, self.settings, self.paths)
            stabilizer = GestureStabilizer(
                self.settings.gesture_window,
                self.settings.gesture_min_hits,
                self.settings.missing_grace_frames,
            )
            smoother = CursorSmoother(self.settings.smoothing)
            source_fps = (
                capture.get(cv2.CAP_PROP_FPS) if self.source == "video" else 30.0
            )
            if not source_fps or source_fps <= 1 or source_fps > 120:
                source_fps = 30.0
            frame_interval = 1.0 / source_fps
            smoothed_fps = 0.0
            previous_time = time.monotonic()
            read_failures = 0
            demo_suffix = " · безпечне демо" if self.simulated else ""
            self._notify("started", f"Підключено: {self.source_name}{demo_suffix}")

            while not self._stop_event.is_set():
                iteration_started = time.monotonic()
                ok, frame = capture.read()
                if not ok:
                    if self.source == "video":
                        self._notify("finished", "Відео завершено. Можна запустити його ще раз.")
                        break
                    read_failures += 1
                    if read_failures >= 20:
                        raise RuntimeError("Камера перестала повертати кадри.")
                    time.sleep(0.05)
                    continue
                read_failures = 0

                if self.source == "camera":
                    frame = cv2.flip(frame, 1)

                hand = tracker.process(frame)
                raw = hand.reading.gesture if hand else Gesture.NONE
                confidence = hand.reading.confidence if hand else 0.0
                stable = stabilizer.update(raw, confidence)

                if stable.started:
                    smoother.reset()
                    engine.reset()
                if hand and hand.reading.cursor is not None:
                    cursor = smoother.update(hand.reading.cursor)
                else:
                    smoother.reset()
                    cursor = None
                smoother.alpha = self.settings.smoothing

                mode = self._mode
                if mode is Mode.CANVAS:
                    self.canvas.update(stable.gesture, cursor, frame.shape, stable.started)
                else:
                    self.canvas.lift()

                actions_enabled = self.actions_enabled
                action_events = []
                if mode is Mode.CONTROL and (actions_enabled or self.simulated):
                    action_events.extend(engine.process(stable, cursor, self.simulated))
                else:
                    # Пауза або перехід у Canvas не повинні залишити mouseDown.
                    released = engine.release(self.simulated)
                    if released:
                        action_events.append(released)
                for event in action_events:
                    if event.action == "toggle_actions" and not event.simulated:
                        enabled = not self.actions_enabled
                        self.set_actions_enabled(enabled)
                    self.repository.log_event(session_id, event)
                    self._notify("action", event.details, event)
                    action_count += 1

                if hand:
                    tracker.draw(frame, hand.landmarks)
                if mode is Mode.CANVAS:
                    frame = self.canvas.render(frame)
                if cursor is not None and stable.gesture is not Gesture.NONE:
                    height, width = frame.shape[:2]
                    tip = (int(cursor[0] * (width - 1)), int(cursor[1] * (height - 1)))
                    cv2.circle(frame, tip, 9, (91, 184, 243), 2, cv2.LINE_AA)

                if self.simulated:
                    cv2.rectangle(frame, (14, 14), (238, 48), (32, 32, 48), -1)
                    cv2.putText(
                        frame,
                        "SAFE DEMO - NO PC ACTIONS",
                        (26, 38),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.52,
                        (91, 184, 243),
                        1,
                        cv2.LINE_AA,
                    )

                frame_count += 1
                now = time.monotonic()
                elapsed = max(1e-6, now - previous_time)
                previous_time = now
                instant_fps = min(120.0, 1.0 / elapsed)
                smoothed_fps = (
                    instant_fps if smoothed_fps == 0 else smoothed_fps * 0.90 + instant_fps * 0.10
                )
                self._publish_frame(
                    FramePacket(
                        frame=frame,
                        gesture=stable.gesture,
                        raw_gesture=raw,
                        confidence=confidence,
                        has_hand=hand is not None,
                        fps=smoothed_fps,
                        frame_number=frame_count,
                        source_name=self.source_name,
                        actions_enabled=actions_enabled,
                        mode=mode,
                        simulated=self.simulated,
                    )
                )

                if self.source == "video":
                    delay = frame_interval - (time.monotonic() - iteration_started)
                    if delay > 0:
                        self._stop_event.wait(delay)

        except Exception as exc:
            self._notify("error", str(exc))
        finally:
            if engine is not None:
                try:
                    released = engine.release(self.simulated)
                    if released:
                        self.repository.log_event(session_id, released)
                        self._notify("action", released.details, released)
                        action_count += 1
                except Exception as exc:
                    self._notify("error", f"Помилка відпускання кнопки миші: {exc}")
            if capture is not None:
                capture.release()
            if tracker is not None:
                tracker.close()
            self.repository.finish_session(session_id, frame_count, action_count)
            self._notify("stopped", "Сесію зупинено")