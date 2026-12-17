"""Локальне розпізнавання фіксованих українських голосових команд."""

from __future__ import annotations

import json
import queue
import shutil
import threading
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable


MODEL_NAME = "vosk-model-small-uk-v3-nano"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
PHRASES = {
    "пауза": "pause",
    "стоп": "pause",
    "продовжити": "resume",
    "режим керування": "control",
    "режим полотно": "canvas",
    "очистити полотно": "clear",
}


def command_from_text(text: str) -> str | None:
    normalized = " ".join(text.lower().strip().split())
    return PHRASES.get(normalized)


class VoiceController:
    def __init__(
        self,
        data_dir: Path,
        callback: Callable[[str, str], None],
    ) -> None:
        self.data_dir = Path(data_dir)
        self.callback = callback
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="AirDeskVoice",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _ensure_model(self) -> Path:
        model_path = self.data_dir / MODEL_NAME
        if model_path.is_dir():
            return model_path

        self.data_dir.mkdir(parents=True, exist_ok=True)
        archive_path = self.data_dir / f"{MODEL_NAME}.zip.part"
        ready_archive = self.data_dir / f"{MODEL_NAME}.zip"
        self.callback("status", "Завантажую локальну модель української мови (перший запуск)…")
        try:
            request = urllib.request.Request(
                MODEL_URL,
                headers={"User-Agent": "AirDesk/1.0"},
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                with archive_path.open("wb") as target:
                    shutil.copyfileobj(response, target)
            archive_path.replace(ready_archive)

            with zipfile.ZipFile(ready_archive) as archive:
                base = self.data_dir.resolve()
                for member in archive.infolist():
                    destination = (self.data_dir / member.filename).resolve()
                    if destination != base and base not in destination.parents:
                        raise RuntimeError("Архів мовної моделі містить небезпечний шлях.")
                archive.extractall(self.data_dir)
            ready_archive.unlink()
        except Exception:
            archive_path.unlink(missing_ok=True)
            ready_archive.unlink(missing_ok=True)
            raise

        if not model_path.is_dir():
            raise RuntimeError("Не вдалося знайти розпаковану модель української мови.")
        return model_path

    def _run(self) -> None:
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model

            model_path = self._ensure_model()
            if self._stop_event.is_set():
                return
            model = Model(str(model_path))
            audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=12)
            grammar = json.dumps([*PHRASES.keys(), "[unk]"], ensure_ascii=False)
            recognizer = KaldiRecognizer(model, 16000, grammar)

            def receive_audio(indata, _frames, _time_info, status) -> None:
                if status:
                    self.callback("status", f"Мікрофон: {status}")
                try:
                    audio_queue.put_nowait(bytes(indata))
                except queue.Full:
                    try:
                        audio_queue.get_nowait()
                    except queue.Empty:
                        pass
                    try:
                        audio_queue.put_nowait(bytes(indata))
                    except queue.Full:
                        pass

            with sd.RawInputStream(
                samplerate=16000,
                blocksize=8000,
                dtype="int16",
                channels=1,
                callback=receive_audio,
            ):
                self.callback("status", "Мікрофон увімкнено — слухаю фіксовані команди")
                while not self._stop_event.is_set():
                    try:
                        audio = audio_queue.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    if recognizer.AcceptWaveform(audio):
                        result = json.loads(recognizer.Result())
                        command = command_from_text(result.get("text", ""))
                        if command:
                            self.callback("command", command)
        except Exception as exc:
            self.callback("error", f"Голосове керування: {exc}")
        finally:
            self.callback("status", "Мікрофон вимкнено")
