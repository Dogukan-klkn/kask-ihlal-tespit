"""Demo control (decision 100): switch violation detection on and off from the demo control service.

Only used when the edge is started with --control-port (DEMO_MODE). The server listens on
127.0.0.1 only and every request must carry the shared secret (header X-Demo-Secret). It does
not touch the decision logic: with detection off frames are not detected or decided at all;
every switch starts the next run with empty track state (CameraService).

    GET  /control/detection                 -> {"enabled": bool, "generation": int}
    POST /control/detection {"enabled": b}  -> same, after the change
"""
from __future__ import annotations

import hmac
import json
import logging
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger(__name__)

PATH = "/control/detection"
SECRET_HEADER = "X-Demo-Secret"
MAX_BODY = 1024


class DetectionSwitch:
    """Thread-safe on/off flag; generation grows with every change (the main loop resets on it)."""

    def __init__(self, enabled: bool) -> None:
        self._lock = threading.Lock()
        self._enabled = enabled
        self._generation = 0
        self._listeners: list[Callable[[bool], None]] = []

    def state(self) -> tuple[int, bool]:
        with self._lock:
            return self._generation, self._enabled

    def on_change(self, listener: Callable[[bool], None]) -> None:
        self._listeners.append(listener)

    def set(self, enabled: bool) -> tuple[int, bool]:
        """Every call is a new run, also on -> on (a restart while running)."""
        with self._lock:
            self._enabled = enabled
            self._generation += 1
            state = (self._generation, self._enabled)
        for listener in self._listeners:
            listener(enabled)
        log.info("detection %s (generation %d)", "on" if enabled else "off", state[0])
        return state


class ControlServer:
    def __init__(self, switch: DetectionSwitch, port: int, secret: str, host: str = "127.0.0.1") -> None:
        if not secret:
            raise ValueError("the control server needs a secret (EDGE_CONTROL_SECRET)")
        self.switch = switch
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                log.debug("control: " + fmt, *args)

            def _reply(self, code: int, body: dict) -> None:
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _allowed(self) -> bool:
                if self.path != PATH:
                    self._reply(404, {"error": "not found"})
                    return False
                given = self.headers.get(SECRET_HEADER, "")
                if not hmac.compare_digest(given.encode(), secret.encode()):
                    self._reply(403, {"error": "forbidden"})
                    return False
                return True

            def _state(self, gen_on: tuple[int, bool]) -> dict:
                return {"generation": gen_on[0], "enabled": gen_on[1]}

            def do_GET(self):  # noqa: N802
                if self._allowed():
                    self._reply(200, self._state(server.switch.state()))

            def do_POST(self):  # noqa: N802
                if not self._allowed():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length > MAX_BODY:
                        raise ValueError("body too large")
                    body = json.loads(self.rfile.read(length) or b"{}")
                    enabled = body["enabled"]
                    if not isinstance(enabled, bool):
                        raise ValueError("enabled must be true or false")
                except (ValueError, KeyError, TypeError) as e:
                    self._reply(400, {"error": str(e) or "bad request"})
                    return
                self._reply(200, self._state(server.switch.set(enabled)))

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.httpd.daemon_threads = True
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return self.httpd.server_address[1]

    def start(self) -> None:
        self._thread = threading.Thread(target=self.httpd.serve_forever, name="control", daemon=True)
        self._thread.start()
        log.info("demo control on http://127.0.0.1:%d%s", self.port, PATH)

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
