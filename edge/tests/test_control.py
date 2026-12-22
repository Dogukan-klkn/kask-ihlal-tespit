"""Demo control (decision 100): detection switch, its 127.0.0.1 server, and the service behaviour."""
import http.client
import json
import threading
import time

import pytest

from app.capture import LatestFrameCapture
from app.control import ControlServer, DetectionSwitch
from app.main import CameraService
from tests.conftest import moto
from tests.fake_backend import FakeBackend
from tests.test_capture import CFG, FakeReader, Opener, wait_for
from tests.test_e2e_service import FakeDetector, FakeSource, Reader, fake_encoder, run_to_end, service

SECRET = "s3cret"


def request(port, method, body=None, secret=SECRET, path="/control/detection"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json"}
    if secret is not None:
        headers["X-Demo-Secret"] = secret
    conn.request(method, path, body=None if body is None else json.dumps(body), headers=headers)
    res = conn.getresponse()
    data = json.loads(res.read() or b"{}")
    conn.close()
    return res.status, data


@pytest.fixture
def server():
    switch = DetectionSwitch(enabled=False)
    srv = ControlServer(switch, 0, SECRET)
    srv.start()
    yield srv, switch
    srv.stop()


def test_switch_counts_every_change_and_calls_listeners():
    sw = DetectionSwitch(enabled=True)
    seen = []
    sw.on_change(seen.append)
    assert sw.state() == (0, True)
    assert sw.set(False) == (1, False)
    assert sw.set(True) == (2, True)
    assert sw.set(True) == (3, True)  # restart while running is a new run too
    assert seen == [False, True, True]


def test_server_listens_on_localhost_only_and_needs_the_secret(server):
    srv, switch = server
    assert srv.httpd.server_address[0] == "127.0.0.1"
    assert request(srv.port, "GET", secret=None)[0] == 403
    assert request(srv.port, "POST", {"enabled": True}, secret="wrong")[0] == 403
    assert switch.state() == (0, False)  # a refused request changes nothing
    assert request(srv.port, "GET", path="/stream/CAM-01.mjpg")[0] == 404


def test_server_switches_detection(server):
    srv, switch = server
    assert request(srv.port, "GET") == (200, {"generation": 0, "enabled": False})
    assert request(srv.port, "POST", {"enabled": True}) == (200, {"generation": 1, "enabled": True})
    assert switch.state() == (1, True)
    assert request(srv.port, "POST", {"enabled": False}) == (200, {"generation": 2, "enabled": False})


@pytest.mark.parametrize("body", [{}, {"enabled": "yes"}, {"enabled": 1}])
def test_server_rejects_bad_bodies(server, body):
    srv, switch = server
    assert request(srv.port, "POST", body)[0] == 400
    assert switch.state() == (0, False)


def test_server_needs_a_secret():
    with pytest.raises(ValueError):
        ControlServer(DetectionSwitch(True), 0, "")


def test_reconnect_now_cuts_the_reconnect_delay():
    cfg = CFG.model_copy(update={"reconnect_initial_seconds": 5.0, "reconnect_max_seconds": 5.0})
    opener = Opener([FakeReader([], opened=False), FakeReader(["frame"], hold=threading.Event())])
    cap = LatestFrameCapture(cfg, opener=opener)
    cap.start()
    try:
        assert wait_for(lambda: len(opener.calls) == 1)
        time.sleep(0.05)
        cap.reconnect_now()  # without it the second open would come after 5 s
        assert wait_for(lambda: len(opener.calls) == 2, timeout=1.0)
        assert cap.latest(-1, 1.0) is not None
    finally:
        cap.stop(2)


class ResettableDetector(FakeDetector):
    def __init__(self, script):
        super().__init__(script)
        self.resets = 0

    def reset(self):
        self.resets += 1


def test_without_a_switch_detection_is_always_on(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src = service(cfg, tmp_path, be.url, 80, lambda i: moto(1) if i < 40 else [])
        assert svc.switch is None and svc.apply_switch() is True
        run_to_end(svc, src, until=lambda: svc.uploader.sent == 1)


def make(cfg, tmp_path, be, frames, script, enabled):
    cfg.camera.backend_url = f"{be.url}/api/v1"
    cfg.stream.port = 0
    cfg.uploader.poll_seconds = 0.02
    cfg.uploader.retry_initial_seconds = 0.05
    cfg.runtime.heartbeat_seconds = 0.05
    det = ResettableDetector(script)
    sw = DetectionSwitch(enabled=enabled)
    src = FakeSource(frames)
    svc = CameraService(cfg, det, Reader(), {"detector": "fake"}, edge_root=tmp_path, source=src,
                        encoder=fake_encoder, mono=__import__("itertools").count().__next__, switch=sw)
    return svc, src, det, sw


def test_detection_off_detects_and_decides_nothing(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src, det, _ = make(cfg, tmp_path, be, 80, lambda i: moto(1) if i < 40 else [], enabled=False)
        run_to_end(svc, src)
        assert det.calls == 1  # the warm-up only; no frame was detected
        assert svc.processed == 80
        assert not [r for r in be.requests if r["path"].endswith("/ingest/violations")]


def test_a_switch_starts_a_new_run_with_empty_state(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src, det, sw = make(cfg, tmp_path, be, 0, lambda i: moto(1), enabled=True)
        first = svc.pipeline
        svc.plate_texts[1] = "34AB123"
        sw.set(True)  # restart while running
        assert svc.apply_switch() is True
        assert svc.pipeline is not first and det.resets == 1 and svc.plate_texts == {}
        assert svc.pipeline.plate_texts is svc.plate_texts  # the finalizer still writes where the overlay reads
        assert svc.apply_switch() is True and det.resets == 1  # no change, no reset
        sw.set(False)
        assert svc.apply_switch() is False and det.resets == 2


def test_switching_off_still_packages_the_violation_of_the_run(cfg, tmp_path):
    """A violation decided during the run is not lost when the run ends before its clip is complete."""
    with FakeBackend() as be:
        svc, src, det, sw = make(cfg, tmp_path, be, 0, lambda i: moto(1), enabled=True)
        svc.start()
        try:
            frames = FakeSource(30)
            for _ in range(30):
                svc.step(frames.latest(-1, 0))
            assert svc.pipeline.pending, "a violation is waiting for its post-event frames"
            sw.set(False)
            svc.apply_switch()
            assert not svc.pipeline.pending
            assert wait_for(lambda: svc.uploader.sent == 1, timeout=10)
        finally:
            svc.shutdown(10)


def test_switching_on_asks_the_capture_to_reconnect(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src, det, sw = make(cfg, tmp_path, be, 0, lambda i: [], enabled=False)
        calls = []
        src.reconnect_now = lambda: calls.append(1)
        svc.start()
        try:
            sw.set(True)
            sw.set(False)
            assert calls == [1]
        finally:
            svc.shutdown(5)


def test_warm_up_runs_one_inference_and_resets_tracks_only_with_demo_control(cfg, tmp_path):
    with FakeBackend() as be:
        svc, src, det, sw = make(cfg, tmp_path, be, 0, lambda i: [], enabled=False)
        svc.warm_up()
        assert det.calls == 1 and det.resets == 1
        plain, _ = service(cfg, tmp_path / "plain", be.url, 0, lambda i: [])
        plain.warm_up()
        assert plain.detector.calls == 0
