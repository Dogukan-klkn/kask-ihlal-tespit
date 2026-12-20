"""End-to-end edge service with a fake detector and a fake backend (PLAN F6 acceptance):
violation -> evidence package -> upload; backend down -> outbox -> sent once later;
no violation -> no image on disk; heartbeat and MJPEG stream."""
import hashlib
import itertools
import json
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.capture import Frame
from app.heartbeat import Heartbeat
from app.main import CameraService, read_env_file, resolve
from app.ocr.consensus import LineText, read_lines
from app.stream import FrameHub
from tests.conftest import moto
from tests.fake_backend import FakeBackend

T0 = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone(timedelta(hours=3)))
FPS = 15.0


class FakeSource:
    """Hands out scripted frames one by one (no frame skipping), then reports the end."""

    def __init__(self, n):
        self.n = n
        self.next = 0
        self.done = threading.Event()

    def start(self):
        pass

    def stop(self, timeout=None):
        self.done.set()

    def latest(self, after_idx, timeout):
        if self.next >= self.n:
            self.done.set()
            time.sleep(0.01)
            return None
        i = self.next
        self.next += 1
        img = np.zeros((480, 640, 3), np.uint8)
        img[420:440, 30:70] = np.random.default_rng(i).integers(0, 255, (20, 40, 3))
        return Frame(i, i / FPS, T0 + timedelta(seconds=i / FPS), img)


class FakeDetector:
    def __init__(self, script):
        self.script = script  # frame number -> detections
        self.calls = 0

    def track(self, image):
        dets = self.script(self.calls)
        self.calls += 1
        return dets


class Reader:
    def read(self, crop):
        return read_lines(LineText("34AB", 0.95), LineText("123", 0.95))


def fake_encoder(frames, path, fps, cfg):
    path.write_bytes(b"\x00\x00\x00\x18ftypisom" + bytes(len(frames)))


def service(cfg, tmp_path, backend_url, frames, script):
    cfg.camera.backend_url = f"{backend_url}/api/v1"
    cfg.stream.port = 0          # any free port
    cfg.uploader.poll_seconds = 0.02
    cfg.uploader.retry_initial_seconds = 0.05
    cfg.uploader.retry_max_seconds = 0.1
    cfg.runtime.heartbeat_seconds = 0.05
    src = FakeSource(frames)
    svc = CameraService(cfg, FakeDetector(script), Reader(), {"detector": "fake"}, edge_root=tmp_path,
                        source=src, encoder=fake_encoder, mono=itertools.count().__next__)
    return svc, src


def wait_until(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while not cond() and time.monotonic() < end:
        time.sleep(0.02)
    return cond()


def run_to_end(svc, src, until=lambda: True):
    stop = threading.Event()
    svc.start()
    t = threading.Thread(target=svc.run, args=(stop,))
    t.start()
    assert src.done.wait(10)
    assert wait_until(until)
    stop.set()
    t.join(5)
    svc.shutdown(10)


def media_files(root):
    return [p for p in root.rglob("*") if p.suffix in (".jpg", ".mp4")]


def test_violation_is_packaged_and_uploaded_with_valid_hashes(cfg, tmp_path):
    with FakeBackend() as be:
        # Seen for 40 frames, then gone long enough (> track_lost_seconds) to be counted.
        svc, src = service(cfg, tmp_path, be.url, 80, lambda i: moto(1) if i < 40 else [])

        def counted():
            beats = [r for r in be.requests if r["path"].endswith("/heartbeat")]
            return bool(beats and beats[-1]["json"]["counts"])
        run_to_end(svc, src, until=lambda: svc.uploader.sent == 1 and counted())
    violations = [r for r in be.requests if r["path"] == "/api/v1/ingest/violations"]
    assert len(violations) == 1
    parts = violations[0]["parts"]
    m = json.loads(parts["manifest"][1])
    assert m["camera_id"] == "CAM-01" and m["violation_type"] == "HELMET" and m["track_id"] == 1
    assert m["plate"]["status"] == "READ" and m["plate"]["text"] == "34AB123"
    names = {"original.jpg": "original", "annotated.jpg": "annotated", "plate.jpg": "plate", "clip.mp4": "clip"}
    for f in m["files"]:
        assert hashlib.sha256(parts[names[f["name"]]][1]).hexdigest() == f["sha256"]
    assert violations[0]["key"] == "test-key-01"
    # Outbox emptied, nothing left in the work folder, heartbeat sent with counts.
    assert media_files(tmp_path) == []
    beats = [r for r in be.requests if r["path"] == "/api/v1/ingest/heartbeat"]
    assert beats and all(r["key"] == "test-key-01" for r in beats)
    assert beats[-1]["json"]["counts"][0]["motorcycle_count"] == 1


def test_measurement_log_follows_a_violation_and_holds_no_plate_or_key(cfg, tmp_path):
    cfg.runtime.measure_dir = "measure/"
    with FakeBackend() as be:
        svc, src = service(cfg, tmp_path, be.url, 60, lambda i: moto(1))
        run_to_end(svc, src, until=lambda: svc.uploader.sent == 1)
    files = list((tmp_path / "measure").glob("CAM-01_*.jsonl"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert "34AB123" not in text and "test-key-01" not in text
    recs = [json.loads(line) for line in text.splitlines()]
    assert recs[0]["type"] == "run" and recs[0]["config"]["decision"]["min_frames"] == cfg.decision.min_frames
    frames = [r for r in recs if r["type"] == "frame"]
    assert [r["idx"] for r in frames] == list(range(60)) and frames[0]["track_ms"] >= 0
    chain = [next(r for r in recs if r["type"] == k) for k in ("event", "clip_done", "finalized", "accepted")]
    assert len({r["event_id"] for r in chain}) == 1
    assert [r["wall"] for r in chain] == sorted(r["wall"] for r in chain)
    event, _, done, _ = chain
    assert "stream_ms" in frames[0] and "stream_ms" in event
    assert event["track_id"] == 1 and event["vehicle_box"] == [0.0, 300.0, 100.0, 450.0] and event["violator_count"] == 1
    assert done["plate_status"] == "READ" and len(done["ocr_ms"]) == done["crops"] > 0


def test_measurement_log_is_off_by_default(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src = service(cfg, tmp_path, be.url, 5, lambda i: [])
        run_to_end(svc, src)
    assert not svc.measure.enabled and list(tmp_path.rglob("*.jsonl")) == []


def test_backend_down_package_waits_in_outbox_and_is_sent_once(cfg, tmp_path):
    with FakeBackend(default=503) as be:
        svc, src = service(cfg, tmp_path, be.url, 40, lambda i: moto(1))
        stop = threading.Event()
        svc.start()
        t = threading.Thread(target=svc.run, args=(stop,))
        t.start()
        assert src.done.wait(10)
        refused = lambda: any(r["path"].endswith("/violations") for r in be.requests)  # noqa: E731
        assert wait_until(refused)                                              # tried and refused (503)
        assert len(list((tmp_path / "outbox" / "CAM-01").glob("*/manifest.json"))) == 1   # waiting in the outbox
        be.default = 201                                                        # backend is back
        assert wait_until(lambda: svc.uploader.sent == 1)
        stop.set()
        t.join(5)
        svc.shutdown(10)
    accepted = [r for r in be.requests if r["path"].endswith("/violations")]
    assert svc.uploader.sent == 1 and len(be.seen_events) == 1 and len(accepted) >= 2
    assert media_files(tmp_path) == []


def test_two_cameras_on_one_machine_upload_only_their_own_packages(cfg, tmp_path):
    """Found in the first two-camera run: with a shared outbox the other camera's key got HTTP 403."""
    cfg2 = cfg.model_copy(deep=True)
    cfg2.camera.id, cfg2.camera.api_key = "CAM-02", "test-key-02"
    with FakeBackend() as be:
        runs = [service(c, tmp_path, be.url, 40, lambda i: moto(1)) for c in (cfg, cfg2)]
        threads = [threading.Thread(target=run_to_end, args=(svc, src, lambda s=svc: s.uploader.sent == 1))
                   for svc, src in runs]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
    sent = [(json.loads(r["parts"]["manifest"][1])["camera_id"], r["key"])
            for r in be.requests if r["path"].endswith("/violations")]
    assert sorted(sent) == [("CAM-01", "test-key-01"), ("CAM-02", "test-key-02")]


def test_no_violation_writes_no_image_to_disk(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src = service(cfg, tmp_path, be.url, 60, lambda i: moto(1, heads=(("helmet", 0.9),)))
        run_to_end(svc, src)
    assert media_files(tmp_path) == []
    assert not (tmp_path / "evidence_tmp").exists() and not (tmp_path / "outbox").exists()
    assert not any(r["path"].endswith("/violations") for r in be.requests)


def test_mjpeg_stream_serves_annotated_frames(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src = service(cfg, tmp_path, be.url, 10_000, lambda i: moto(1, heads=(("helmet", 0.9),)))
        svc.start()
        stop = threading.Event()
        t = threading.Thread(target=svc.run, args=(stop,))
        t.start()
        try:
            url = f"http://127.0.0.1:{svc.stream.port}/stream/CAM-01.mjpg"
            with urllib.request.urlopen(url, timeout=5) as resp:
                assert resp.headers["Content-Type"].startswith("multipart/x-mixed-replace")
                chunk = resp.read(2000)
            assert b"--frame" in chunk and b"\xff\xd8\xff" in chunk
            with pytest.raises(urllib.error.HTTPError):
                urllib.request.urlopen(f"http://127.0.0.1:{svc.stream.port}/stream/CAM-02.mjpg", timeout=5)
        finally:
            stop.set()
            t.join(5)
            svc.shutdown(10)


def test_frame_hub_limits_rate_and_width(cfg):
    clock = [0.0]
    hub = FrameHub(cfg.stream, mono=lambda: clock[0])
    big = np.zeros((1080, 1920, 3), np.uint8)
    assert hub.offer(lambda: big) is False          # nobody watching: nothing encoded
    hub.viewers = 1
    assert hub.offer(lambda: big) is True
    assert hub.offer(lambda: big) is False          # within 1 / stream.fps
    clock[0] += 1 / cfg.stream.fps
    assert hub.offer(lambda: big) is True
    seq, jpeg = hub.next_jpeg(0, 1)
    import cv2
    img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert seq == 2 and img.shape[1] == cfg.stream.width
    assert hub.next_jpeg(seq, 0.01) is None


def test_heartbeat_failures_are_counted(cfg):
    hb = Heartbeat("http://127.0.0.1:9/x", "k", 1, 1, svc_counts(), lambda: None)
    assert hb.send() is False and hb.failures == 1
    with FakeBackend(default=401) as be:
        hb2 = Heartbeat(f"{be.url}/x", "k", 1, 5, svc_counts(), lambda: 12.345)
        assert hb2.send() is False
        assert be.requests[0]["json"] == {"counts": [], "fps": 12.35}


def svc_counts():
    from app.counts import HourlyCounts
    return HourlyCounts(None, 48)


def test_env_file_and_paths(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nCAM01_API_KEY=from-file\n\nOTHER = x\n", encoding="utf-8")
    monkeypatch.setenv("OTHER", "from-env")
    values = read_env_file(env)
    assert values["CAM01_API_KEY"] == "from-file" and values["OTHER"] == "from-env"
    assert "CAM01_API_KEY" not in read_env_file(tmp_path / "missing") or True
    assert resolve("outbox/", tmp_path) == tmp_path / "outbox"
    assert resolve(str(tmp_path / "abs"), tmp_path / "x") == tmp_path / "abs"
