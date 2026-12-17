import importlib.util
import time

import cv2
import numpy as np
import pytest

from air_desk.config import AppPaths, Settings
from air_desk.database import SessionRepository
from air_desk.worker import VisionWorker


@pytest.mark.skipif(importlib.util.find_spec("mediapipe") is None, reason="MediaPipe не встановлено")
def test_safe_demo_processes_real_video_until_eof(tmp_path):
    video_path = tmp_path / "demo.avi"
    writer = cv2.VideoWriter(
        str(video_path), cv2.VideoWriter_fourcc(*"MJPG"), 12.0, (96, 72)
    )
    if not writer.isOpened():
        pytest.skip("Відеокодек MJPG недоступний у цьому середовищі")
    for index in range(6):
        frame = np.full((72, 96, 3), 25 + index * 5, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    paths = AppPaths(
        root=tmp_path,
        database=tmp_path / "airdesk.db",
        screenshots=tmp_path / "screenshots",
        drawings=tmp_path / "drawings",
        settings_file=tmp_path / "settings.json",
    )
    paths.ensure()
    repository = SessionRepository(paths.database)
    worker = VisionWorker(
        Settings(safe_demo=True), paths, repository, source="video", video_path=video_path
    )
    worker.start()
    deadline = time.monotonic() + 20
    while worker.is_running and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not worker.is_running, "Фоновий worker не завершився за 20 секунд"

    notices = []
    while not worker.notices.empty():
        notices.append(worker.notices.get_nowait())
    kinds = [notice.kind for notice in notices]
    assert "error" not in kinds, [n.message for n in notices if n.kind == "error"]
    assert "started" in kinds
    assert "finished" in kinds
    assert "stopped" in kinds
    assert worker.frames.qsize() == 1
    assert repository.summary()["sessions"] == 1
