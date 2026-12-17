"""Outbox uploader (PROJE.md 8.4, NFR-06).

Every package directory in the outbox is posted to POST /ingest/violations as multipart
(manifest JSON + files) with the camera's X-Camera-Key. Outcomes:
  * 201 created / 200 duplicate -> the package is deleted (event_id makes retries idempotent);
  * network error, timeout, 5xx, 408, 429 -> kept; retried with a doubling delay;
  * any other 4xx -> the backend refused the package: moved to rejected_dir and logged.
Nothing is lost while the backend is down: packages stay on disk until accepted.
"""
from __future__ import annotations

import json
import logging
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import requests

from ..config import UploaderConfig
from .packager import FIELDS, MANIFEST

log = logging.getLogger(__name__)

RETRY_STATUS = {408, 429}


@dataclass(frozen=True)
class UploadOutcome:
    event_id: str
    status: str            # "sent" | "retry" | "rejected"
    http_status: int | None
    detail: str = ""


def package_dirs(outbox: Path) -> list[Path]:
    """Complete packages, oldest first (a package is complete once its manifest exists)."""
    if not outbox.is_dir():
        return []
    dirs = [d for d in outbox.iterdir() if d.is_dir() and (d / MANIFEST).is_file()]
    return sorted(dirs, key=lambda d: ((d / MANIFEST).stat().st_mtime, d.name))


class Uploader:
    def __init__(self, cfg: UploaderConfig, ingest_url: str, api_key: str, outbox: Path, rejected: Path,
                 session: requests.Session | None = None,
                 on_sent: Callable[[str, float], None] | None = None,
                 mono: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self.url = ingest_url
        self.api_key = api_key
        self.outbox = outbox
        self.rejected = rejected
        self.session = session or requests.Session()
        self.on_sent = on_sent  # (event_id, seconds from packaging to acceptance) for latency logs
        self._mono = mono
        self._delay = cfg.retry_initial_seconds
        self._next_try = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.sent = 0
        self.rejected_count = 0

    # ------------------------------------------------------------------ one package
    def upload(self, pkg: Path) -> UploadOutcome:
        event_id = pkg.name
        try:
            manifest = (pkg / MANIFEST).read_text(encoding="utf-8")
            names = [f["name"] for f in json.loads(manifest)["files"]]
            unknown = [n for n in names if n not in FIELDS]
            if unknown:
                return self._reject(pkg, None, f"unknown files in manifest: {unknown}")
            handles = {FIELDS[n]: (n, (pkg / n).open("rb"), "application/octet-stream") for n in names}
        except (OSError, ValueError, KeyError, TypeError) as e:
            return self._reject(pkg, None, f"unreadable package: {e}")
        try:
            resp = self.session.post(self.url, data={"manifest": manifest}, files=handles,
                                     headers={"X-Camera-Key": self.api_key}, timeout=self.cfg.timeout_seconds)
        except requests.RequestException as e:
            return UploadOutcome(event_id, "retry", None, type(e).__name__)
        finally:
            for _, fh, _ in handles.values():
                fh.close()
        code = resp.status_code
        if code in (200, 201):
            age = time.time() - (pkg / MANIFEST).stat().st_mtime
            shutil.rmtree(pkg, ignore_errors=True)
            self.sent += 1
            log.info("event %s accepted by the backend (HTTP %d, %.1f s after packaging)", event_id, code, age)
            if self.on_sent:
                self.on_sent(event_id, age)
            return UploadOutcome(event_id, "sent", code)
        if code >= 500 or code in RETRY_STATUS:
            return UploadOutcome(event_id, "retry", code, resp.text[:200])
        return self._reject(pkg, code, resp.text[:500])

    def _reject(self, pkg: Path, code: int | None, detail: str) -> UploadOutcome:
        self.rejected.mkdir(parents=True, exist_ok=True)
        target = self.rejected / pkg.name
        shutil.rmtree(target, ignore_errors=True)
        shutil.move(str(pkg), str(target))
        self.rejected_count += 1
        log.error("event %s rejected (HTTP %s): %s; moved to %s", pkg.name, code, detail, target)
        return UploadOutcome(pkg.name, "rejected", code, detail)

    # ------------------------------------------------------------------ outbox pass
    def run_once(self) -> list[UploadOutcome]:
        """Try the outbox in order; stop at the first retryable failure and back off."""
        if self._mono() < self._next_try:
            return []
        outcomes = []
        for pkg in package_dirs(self.outbox):
            out = self.upload(pkg)
            outcomes.append(out)
            if out.status == "retry":
                log.warning("backend unavailable for %s (%s %s); retry in %.0f s",
                            out.event_id, out.http_status, out.detail, self._delay)
                self._next_try = self._mono() + self._delay
                self._delay = min(self._delay * 2, self.cfg.retry_max_seconds)
                return outcomes
        self._delay = self.cfg.retry_initial_seconds
        self._next_try = 0.0
        return outcomes

    # ------------------------------------------------------------------ thread
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="uploader", daemon=True)
        self._thread.start()

    def stop(self, timeout: float | None = None) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception:  # never let the uploader thread die; the outbox keeps the data
                log.exception("uploader pass failed")
            self._stop.wait(self.cfg.poll_seconds)
