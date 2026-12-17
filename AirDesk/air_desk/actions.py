"""Системні дії, ізольовані за інтерфейсом backend для безпечних тестів."""

from __future__ import annotations

import math
import time
from datetime import datetime
from pathlib import Path
from typing import Protocol

from .config import AppPaths, Settings
from .domain import ActionEvent, Gesture, Point2, StableGesture
from .stability import ScreenMapper


class ActionBackend(Protocol):
    def screen_size(self) -> tuple[int, int]: ...

    def move_to(self, x: int, y: int) -> None: ...

    def click(self) -> None: ...

    def mouse_down(self) -> None: ...

    def mouse_up(self) -> None: ...

    def scroll(self, amount: int) -> None: ...

    def screenshot(self, path: Path) -> None: ...
    def right_click(self) -> None: ...
    def media_play_pause(self) -> None: ...


class SystemBackend:
    """Реальні дії Windows через PyAutoGUI."""

    def __init__(self) -> None:
        try:
            import pyautogui
        except Exception as exc:
            raise RuntimeError(
                "Не вдалося запустити керування мишею. Перевір встановлення PyAutoGUI."
            ) from exc
        self._gui = pyautogui
        self._gui.PAUSE = 0.01
        # Аварійна зупинка PyAutoGUI: різко перемісти реальну мишу в кут екрана.
        self._gui.FAILSAFE = True

    def screen_size(self) -> tuple[int, int]:
        size = self._gui.size()
        return int(size.width), int(size.height)

    def move_to(self, x: int, y: int) -> None:
        self._gui.moveTo(x, y, duration=0)

    def click(self) -> None:
        self._gui.click(button="left")

    def mouse_down(self) -> None:
        self._gui.mouseDown(button="left")

    def mouse_up(self) -> None:
        self._gui.mouseUp(button="left")

    def scroll(self, amount: int) -> None:
        self._gui.scroll(amount)

    def screenshot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._gui.screenshot().save(path)

    def right_click(self) -> None:
        self._gui.click(button="right")

    def toggle_actions_hotkey(self) -> None:
        pass

    def media_play_pause(self) -> None:
        self._gui.press("playpause")


class ActionEngine:
    def __init__(
        self,
        backend: ActionBackend,
        settings: Settings,
        paths: AppPaths,
        clock=time.monotonic,
    ) -> None:
        self.backend = backend
        self.settings = settings
        self.paths = paths
        self.clock = clock
        width, height = backend.screen_size()
        self.mapper = ScreenMapper(width, height)
        self._last_click = -math.inf
        self._last_screenshot = -math.inf
        self._last_right_click = -math.inf
        self._last_media_toggle = -math.inf
        self._previous_scroll_point: Point2 | None = None
        self._dragging = False

    @property
    def is_dragging(self) -> bool:
        return self._dragging

    def reset(self) -> None:
        self._previous_scroll_point = None

    def release(self, simulated: bool = False) -> ActionEvent | None:
        """Безпечно відпускає ліву кнопку незалежно від поточного жесту."""
        if not self._dragging:
            return None
        self._dragging = False
        try:
            if not simulated:
                self.backend.mouse_up()
        except Exception as exc:
            raise RuntimeError(f"Не вдалося відпустити кнопку миші: {exc}") from exc
        return ActionEvent(
            Gesture.PINCH,
            "drag_end",
            "Ліву кнопку відпущено — клік або перетягування завершено",
            simulated,
        )

    def process(
        self, stable: StableGesture, cursor: Point2 | None, simulated: bool = False
    ) -> list[ActionEvent]:
        gesture = stable.gesture
        events: list[ActionEvent] = []

        try:
            # Перехід до будь-якого іншого жесту завершує перетягування.
            if self._dragging and gesture is not Gesture.PINCH:
                released = self.release(simulated)
                if released:
                    events.append(released)

            if gesture is Gesture.POINT and cursor is not None:
                if not simulated:
                    x, y = self.mapper.map(cursor)
                    self.backend.move_to(x, y)
                if stable.started:
                    events.append(
                        ActionEvent(
                            gesture,
                            "mouse_move",
                            "Курсор слідує за вказівним пальцем",
                            simulated,
                        )
                    )

            elif gesture is Gesture.PINCH:
                self._previous_scroll_point = None
                # Щипок затискає ліву кнопку на весь час утримання жесту.
                # Кожне нове положення курсора рухає мишу з натиснутою кнопкою.
                if cursor is not None:
                    if not simulated:
                        x, y = self.mapper.map(cursor)
                        self.backend.move_to(x, y)

                now = self.clock()
                if stable.started and not self._dragging:
                    self._dragging = True
                    if not simulated:
                        self.backend.mouse_down()
                    events.append(
                        ActionEvent(
                            gesture,
                            "drag_start",
                            "Ліву кнопку затиснуто — рухай руку для перетягування",
                            simulated,
                        )
                    )

            elif gesture is Gesture.VICTORY:
                if cursor is not None:
                    if self._previous_scroll_point is not None and not simulated:
                        delta = self._previous_scroll_point[1] - cursor[1]
                        amount = round(delta * self.settings.scroll_speed)
                        if amount:
                            self.backend.scroll(amount)
                    self._previous_scroll_point = cursor
                if stable.started:
                    events.append(
                        ActionEvent(
                            gesture,
                            "scroll",
                            "Прокручування рухом двох пальців",
                            simulated,
                        )
                    )

            elif gesture is Gesture.FIST:
                self._previous_scroll_point = None
                now = self.clock()
                if (
                    stable.started
                    and stable.confidence >= 0.90
                    and now - self._last_screenshot >= self.settings.screenshot_cooldown
                ):
                    filename = datetime.now().strftime("screenshot_%Y%m%d_%H%M%S_%f.png")
                    path = self.paths.screenshots / filename
                    if not simulated:
                        self.backend.screenshot(path)
                    self._last_screenshot = now
                    details = (
                        "Імітація скриншота — файл не створюється"
                        if simulated
                        else f"Скриншот збережено: {path.name}"
                    )
                    events.append(ActionEvent(gesture, "screenshot", details, simulated))

            elif gesture is Gesture.MIDDLE:
                self._previous_scroll_point = None
                now = self.clock()
                if (
                    stable.started
                    and stable.confidence >= 0.88
                    and now - self._last_right_click >= self.settings.click_cooldown
                ):
                    if not simulated:
                        getattr(self.backend, "right_click")()
                    self._last_right_click = now
                    events.append(
                        ActionEvent(
                            gesture,
                            "right_click",
                            "Виконано правий клік",
                            simulated,
                        )
                    )

            elif gesture is Gesture.THUMB_RING:
                self._previous_scroll_point = None
                now = self.clock()
                if (
                    stable.started
                    and stable.confidence >= 0.88
                    and now - self._last_screenshot >= self.settings.screenshot_cooldown
                ):
                    filename = datetime.now().strftime("screenshot_%Y%m%d_%H%M%S_%f.png")
                    path = self.paths.screenshots / filename
                    if not simulated:
                        self.backend.screenshot(path)
                    self._last_screenshot = now
                    details = (
                        "Імітація скриншота — файл не створюється"
                        if simulated
                        else f"Скриншот збережено: {path.name}"
                    )
                    events.append(
                        ActionEvent(gesture, "screenshot", details, simulated)
                    )

            elif gesture is Gesture.THREE_FINGERS:
                self._previous_scroll_point = None
                now = self.clock()
                if (
                    stable.started
                    and stable.confidence >= 0.88
                    and now - self._last_media_toggle >= 1.0
                ):
                    if not simulated:
                        getattr(self.backend, "media_play_pause")()
                    self._last_media_toggle = now
                    events.append(
                        ActionEvent(
                            gesture,
                            "media_play_pause",
                            "Перемкнуто відтворення",
                            simulated,
                        )
                    )

            elif gesture is Gesture.THUMB_PINKY:
                self._previous_scroll_point = None
                if stable.started:
                    events.append(
                        ActionEvent(
                            gesture,
                            "toggle_actions",
                            "Перемкнути керування системними діями",
                            simulated,
                        )
                    )

            else:
                self._previous_scroll_point = None

        except RuntimeError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Системну дію перервано: {exc}") from exc

        return events