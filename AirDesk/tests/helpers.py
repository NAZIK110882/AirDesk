from __future__ import annotations

from pathlib import Path


def make_hand(gesture: str):
    """Синтетична долоня з простими орієнтирів для unit-тестів."""
    points = [(0.5, 0.9, 0.0) for _ in range(21)]
    points[0] = (0.50, 0.90, 0.0)
    points[1:5] = [(0.40, 0.78, 0.0), (0.34, 0.70, 0.0), (0.29, 0.64, 0.0), (0.25, 0.58, 0.0)]
    points[5:9] = [(0.44, 0.62, 0.0), (0.41, 0.46, 0.0), (0.39, 0.36, 0.0), (0.37, 0.27, 0.0)]
    points[9:13] = [(0.50, 0.60, 0.0), (0.51, 0.43, 0.0), (0.53, 0.33, 0.0), (0.56, 0.25, 0.0)]
    points[13:17] = [(0.56, 0.62, 0.0), (0.58, 0.47, 0.0), (0.60, 0.39, 0.0), (0.63, 0.31, 0.0)]
    points[17:21] = [(0.62, 0.66, 0.0), (0.65, 0.54, 0.0), (0.67, 0.47, 0.0), (0.69, 0.40, 0.0)]

    if gesture == "open":
        return points

    folded = {
        6: (0.43, 0.50, 0.0), 7: (0.44, 0.56, 0.0), 8: (0.44, 0.61, 0.0),
        10: (0.50, 0.48, 0.0), 11: (0.50, 0.55, 0.0), 12: (0.50, 0.60, 0.0),
        14: (0.57, 0.50, 0.0), 15: (0.56, 0.57, 0.0), 16: (0.56, 0.62, 0.0),
        18: (0.65, 0.55, 0.0), 19: (0.63, 0.61, 0.0), 20: (0.62, 0.66, 0.0),
    }
    if gesture == "fist":
        for index, value in folded.items():
            points[index] = value
        points[4] = (0.43, 0.66, 0.0)
    elif gesture == "point":
        for index, value in folded.items():
            if not 6 <= index <= 8:
                points[index] = value
    elif gesture == "victory":
        for index, value in folded.items():
            if not (6 <= index <= 8 or 10 <= index <= 12):
                points[index] = value
    elif gesture == "pinch":
        # Вказівний і великий зведені, три інші пальці розігнуті.
        points[8] = points[4]
    elif gesture == "thumb_middle":
        for index, value in folded.items():
            if not 10 <= index <= 12:
                points[index] = value
        points[4] = points[12]
    elif gesture == "thumb_ring":
        for index, value in folded.items():
            if not 14 <= index <= 16:
                points[index] = value
        points[4] = points[16]
    elif gesture == "thumb_pinky":
        for index, value in folded.items():
            if not 18 <= index <= 20:
                points[index] = value
        points[4] = points[20]
    else:
        raise ValueError(gesture)
    return points


class FakeBackend:
    def __init__(self):
        self.calls = []

    def screen_size(self):
        return 1000, 500

    def move_to(self, x: int, y: int):
        self.calls.append(("move", x, y))

    def click(self):
        self.calls.append(("click",))

    def mouse_down(self):
        self.calls.append(("mouse_down",))

    def mouse_up(self):
        self.calls.append(("mouse_up",))

    def scroll(self, amount: int):
        self.calls.append(("scroll", amount))

    def screenshot(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test-image")
        self.calls.append(("screenshot", path))

    def right_click(self):
        self.calls.append(("right_click",))

    def media_play_pause(self):
        self.calls.append(("media_play_pause",))