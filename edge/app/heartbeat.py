"""Heartbeat: liveness, processing FPS and hourly counts (POST /ingest/heartbeat, PROJE.md 9.3).

Sent every runtime.heartbeat_seconds; the backend marks the camera OFFLINE when it stops
(CAMERA_OFFLINE_AFTER_SECONDS). Counts are absolute per hour, so a lost heartbeat is simply
repeated by the next one.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import requests

from .counts import HourlyCounts

log = logging.getLogger(__name__)

MAX_BUCKETS = 48  # backend HeartbeatDto: counts ArrayMaxSize(48)


class Heartbeat:
    def __init__(self, url: str, api_key: str, interval: float, timeout: float, counts: HourlyCounts,
                 fps: Callable[[], float | None], session: requests.Session | None = None) -> None:
        self.url = url
        self.api_key = api_key
        self.interval = interval
        self.timeout = timeout
        self.counts = counts
        self.fps = fps
        self.session = session or requests.Session()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.sent = 0
        self.failures = 0

    def payload(self) -> dict:
        body: dict = {"counts": self.counts.snapshot()[-MAX_BUCKETS:]}
        fps = self.fps()
        if fps is not None:
            body["fps"] = round(fps, 2)
        return body

    def send(self) -> bool:
        try:
            r = self.session.post(self.url, json=self.payload(), headers={"X-Camera-Key": self.api_key},
                                  timeout=self.timeout)
        except requests.RequestException as e:
            self.failures += 1
            log.warning("heartbeat failed: %s", type(e).__name__)
            return False
        if r.status_code != 200:
            self.failures += 1
            log.warning("heartbeat refused: HTTP %d %s", r.status_code, r.text[:200])
            return False
        self.sent += 1
        return True

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="heartbeat", daemon=True)
        self._thread.start()

    def stop(self, timeout: float | None = None) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.send()
            self._stop.wait(self.interval)
