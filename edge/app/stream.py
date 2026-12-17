"""MJPEG live view: GET /stream/{camera_id}.mjpg (PROJE.md 6.8, FR-28).

The processing loop offers annotated frames; they are encoded only while someone watches,
at most stream.fps times per second and scaled to stream.width. Only processed (annotated)
frames are served; nothing is stored.
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

from .config import StreamConfig

log = logging.getLogger(__name__)

BOUNDARY = "frame"


class FrameHub:
    """Latest JPEG for the viewers; producers call offer() for every processed frame."""

    def __init__(self, cfg: StreamConfig, mono: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self._mono = mono
        self._cond = threading.Condition()
        self._jpeg: bytes | None = None
        self._seq = 0
        self._last_encode = float("-inf")
        self.viewers = 0

    def wants_frame(self) -> bool:
        return self.viewers > 0 and self._mono() - self._last_encode >= 1.0 / self.cfg.fps

    def offer(self, render: Callable[[], np.ndarray]) -> bool:
        """Encode render() if a viewer is waiting and the stream FPS allows; True if encoded."""
        if not self.wants_frame():
            return False
        image = render()
        h, w = image.shape[:2]
        if w > self.cfg.width:
            image = cv2.resize(image, (self.cfg.width, max(1, round(h * self.cfg.width / w))),
                               interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, self.cfg.jpeg_quality])
        if not ok:
            return False
        with self._cond:
            self._jpeg = buf.tobytes()
            self._seq += 1
            self._last_encode = self._mono()
            self._cond.notify_all()
        return True

    def next_jpeg(self, after: int, timeout: float) -> tuple[int, bytes] | None:
        with self._cond:
            if not self._cond.wait_for(lambda: self._seq > after and self._jpeg is not None, timeout):
                return None
            return self._seq, self._jpeg  # type: ignore[return-value]


class MjpegServer:
    def __init__(self, cfg: StreamConfig, camera_id: str, hub: FrameHub, frame_timeout: float = 5.0) -> None:
        self.cfg = cfg
        self.path = f"/stream/{camera_id}.mjpg"
        self.hub = hub
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                log.debug("stream: " + fmt, *args)

            def do_GET(self):  # noqa: N802
                if self.path.split("?", 1)[0] != server.path:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                server.hub.viewers += 1
                seq = 0
                try:
                    while not server._stopping.is_set():
                        got = server.hub.next_jpeg(seq, frame_timeout)
                        if got is None:
                            continue
                        seq, jpeg = got
                        self.wfile.write(f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                                         f"Content-Length: {len(jpeg)}\r\n\r\n".encode() + jpeg + b"\r\n")
                except (ConnectionError, OSError):
                    pass  # viewer went away
                finally:
                    server.hub.viewers -= 1

        self._stopping = threading.Event()
        self.httpd = ThreadingHTTPServer((cfg.host, cfg.port), Handler)
        self.httpd.daemon_threads = True
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return self.httpd.server_address[1]

    def start(self) -> None:
        self._thread = threading.Thread(target=self.httpd.serve_forever, name="mjpeg", daemon=True)
        self._thread.start()
        log.info("MJPEG stream on http://%s:%d%s", self.cfg.host, self.port, self.path)

    def stop(self) -> None:
        self._stopping.set()
        self.httpd.shutdown()
        self.httpd.server_close()
