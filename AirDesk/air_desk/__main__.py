"""Точка входу: python -m air_desk"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import sys
from pathlib import Path

from . import __version__


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


PACKAGES = {
    "customtkinter": "customtkinter",
    "mediapipe": "mediapipe",
    "numpy": "numpy",
    "cv2": "opencv-contrib-python",
    "PIL": "Pillow",
    "pyautogui": "PyAutoGUI",
    "sounddevice": "sounddevice",
    "vosk": "vosk",
}


def _check(skip_camera: bool = False) -> int:
    print(f"AirDesk {__version__} — самодіагностика")
    print(f"Python: {sys.version.split()[0]}")
    missing = []
    for module, distribution in PACKAGES.items():
        if importlib.util.find_spec(module) is None:
            print(f"[НЕМАЄ] {distribution}")
            missing.append(distribution)
        else:
            try:
                version = importlib.metadata.version(distribution)
            except importlib.metadata.PackageNotFoundError:
                version = "версія невідома"
            print(f"[OK] {distribution} {version}")

    if missing:
        print("\nВстанови залежності: python -m pip install -r requirements.txt")
        return 1
    if sys.version_info < (3, 10) or sys.version_info >= (3, 13):
        print("[УВАГА] Рекомендовано 64-розрядний Python 3.11.")

    if not skip_camera:
        import cv2

        capture = cv2.VideoCapture(0, cv2.CAP_DSHOW) if sys.platform.startswith("win") else cv2.VideoCapture(0)
        if capture.isOpened():
            print("[OK] Камера 0 відкривається")
        else:
            print("[УВАГА] Камера 0 недоступна або зайнята іншою програмою")
        capture.release()
    print("Діагностику завершено.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AirDesk — керування комп'ютером жестами")
    parser.add_argument("--demo", type=Path, help="Запустити програму з обраним відеофайлом")
    parser.add_argument("--camera", type=int, help="Індекс вебкамери, типово 0")
    parser.add_argument("--check", action="store_true", help="Перевірити залежності та камеру без GUI")
    parser.add_argument("--skip-camera", action="store_true", help="Не відкривати камеру під час --check")
    parser.add_argument("--version", action="version", version=f"AirDesk {__version__}")
    args = parser.parse_args()

    if args.check:
        return _check(args.skip_camera)

    try:
        from .ui import AirDeskApp
    except ImportError as exc:
        print(f"Не вдалося завантажити компоненти: {exc}")
        print("Виконай: python -m pip install -r requirements.txt")
        return 1

    app = AirDeskApp(demo_path=args.demo, camera_index=args.camera)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
