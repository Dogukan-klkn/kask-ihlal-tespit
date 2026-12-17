"""Small in-process HTTP server standing in for the backend's ingest API in tests."""
from __future__ import annotations

import json
import threading
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def parse_multipart(content_type: str, body: bytes) -> dict[str, tuple[str | None, bytes]]:
    msg = BytesParser(policy=default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body)
    parts = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        parts[name] = (part.get_filename(), part.get_payload(decode=True))
    return parts


class FakeBackend:
    """Records requests; `responses` is a list of status codes served in order (then `default`)."""

    def __init__(self, responses=None, default=201):
        self.responses = list(responses or [])
        self.default = default
        self.requests: list[dict] = []
        self.seen_events: set[str] = set()
        backend = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # keep test output quiet
                pass

            def do_POST(self):  # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                req = {"path": self.path, "key": self.headers.get("X-Camera-Key"),
                       "content_type": self.headers.get("Content-Type", "")}
                if req["content_type"].startswith("multipart/"):
                    req["parts"] = parse_multipart(req["content_type"], body)
                else:
                    req["json"] = json.loads(body or b"{}")
                backend.requests.append(req)
                code = backend.responses.pop(0) if backend.responses else backend.default
                if code == 201 and "json" in req:
                    code = 200  # heartbeat answers 200 OK
                if code == 201 and "parts" in req:
                    event = json.loads(req["parts"]["manifest"][1])["event_id"]
                    if event in backend.seen_events:
                        code = 200  # idempotent duplicate, as the real backend answers
                    backend.seen_events.add(event)
                payload = json.dumps({"status": "created" if code == 201 else "ok"}).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
