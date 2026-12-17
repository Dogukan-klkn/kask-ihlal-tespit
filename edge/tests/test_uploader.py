"""Outbox uploader against a fake ingest server (8.4, NFR-06)."""
import json
import uuid

from app.config import UploaderConfig
from app.evidence.uploader import Uploader, package_dirs
from tests.fake_backend import FakeBackend

CFG = UploaderConfig(timeout_seconds=5, poll_seconds=0.01, retry_initial_seconds=2, retry_max_seconds=8)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def make_package(outbox, files=("original.jpg", "annotated.jpg", "clip.mp4"), event_id=None):
    event_id = event_id or str(uuid.uuid4())
    d = outbox / event_id
    d.mkdir(parents=True)
    for name in files:
        (d / name).write_bytes(name.encode())
    (d / "manifest.json").write_text(json.dumps({"event_id": event_id, "files": [{"name": n, "sha256": "0" * 64}
                                                                                  for n in files]}), encoding="utf-8")
    return d


def uploader(tmp_path, url, clock=None, **kw):
    return Uploader(CFG, f"{url}/api/v1/ingest/violations", "key-1", tmp_path / "outbox", tmp_path / "rejected",
                    mono=clock or Clock(), **kw)


def test_package_is_posted_as_multipart_and_deleted(tmp_path):
    pkg = make_package(tmp_path / "outbox", files=("original.jpg", "annotated.jpg", "plate.jpg", "clip.mp4"))
    sent = []
    with FakeBackend() as be:
        out = uploader(tmp_path, be.url, on_sent=lambda e, age: sent.append(e)).run_once()
    assert [o.status for o in out] == ["sent"] and out[0].http_status == 201
    req = be.requests[0]
    assert req["path"] == "/api/v1/ingest/violations" and req["key"] == "key-1"
    assert set(req["parts"]) == {"manifest", "original", "annotated", "plate", "clip"}
    assert req["parts"]["clip"] == ("clip.mp4", b"clip.mp4")
    assert json.loads(req["parts"]["manifest"][1])["event_id"] == pkg.name
    assert not pkg.exists() and sent == [pkg.name]


def test_backend_down_keeps_packages_and_backs_off(tmp_path):
    make_package(tmp_path / "outbox")
    clock = Clock()
    up = uploader(tmp_path, "http://127.0.0.1:9", clock)  # nothing listens on port 9
    out = up.run_once()
    assert out[0].status == "retry" and out[0].http_status is None
    assert up.run_once() == []          # still inside the 2 s back-off
    clock.t = 2.0
    assert up.run_once()[0].status == "retry"
    clock.t = 5.9                       # next delay is 4 s (2 -> 4)
    assert up.run_once() == []
    clock.t = 6.0
    assert len(up.run_once()) == 1
    assert len(package_dirs(tmp_path / "outbox")) == 1


def test_server_errors_retry_then_succeed_without_duplicates(tmp_path):
    make_package(tmp_path / "outbox")
    clock = Clock()
    with FakeBackend(responses=[503, 429]) as be:
        up = uploader(tmp_path, be.url, clock)
        assert up.run_once()[0].http_status == 503
        clock.t = 10
        assert up.run_once()[0].http_status == 429
        clock.t = 100
        assert up.run_once()[0].status == "sent"
    assert len(be.seen_events) == 1 and package_dirs(tmp_path / "outbox") == []


def test_duplicate_answer_counts_as_sent(tmp_path):
    pkg = make_package(tmp_path / "outbox")
    with FakeBackend() as be:
        be.seen_events.add(pkg.name)
        out = uploader(tmp_path, be.url).run_once()
    assert out[0].status == "sent" and out[0].http_status == 200 and not pkg.exists()


def test_refused_package_moves_to_rejected_and_others_continue(tmp_path):
    bad = make_package(tmp_path / "outbox")
    good = make_package(tmp_path / "outbox")
    with FakeBackend(responses=[422]) as be:
        up = uploader(tmp_path, be.url)
        out = up.run_once()
    assert sorted(o.status for o in out) == ["rejected", "sent"]
    rejected = next(o for o in out if o.status == "rejected").event_id
    assert (tmp_path / "rejected" / rejected / "manifest.json").exists()
    assert not bad.exists() and not good.exists() and up.rejected_count == 1


def test_broken_package_is_rejected_without_a_request(tmp_path):
    pkg = make_package(tmp_path / "outbox", files=("original.jpg", "notes.txt"))
    missing = make_package(tmp_path / "outbox")
    (missing / "clip.mp4").unlink()
    with FakeBackend() as be:
        out = uploader(tmp_path, be.url).run_once()
    assert [o.status for o in out] == ["rejected", "rejected"] and be.requests == []
    assert (tmp_path / "rejected" / pkg.name).exists()


def test_incomplete_directories_are_ignored(tmp_path):
    (tmp_path / "outbox" / "half-written").mkdir(parents=True)
    assert package_dirs(tmp_path / "outbox") == [] and package_dirs(tmp_path / "nope") == []


def test_thread_uploads_in_the_background(tmp_path):
    import time
    make_package(tmp_path / "outbox")
    with FakeBackend() as be:
        up = Uploader(CFG, f"{be.url}/api/v1/ingest/violations", "k", tmp_path / "outbox", tmp_path / "rejected")
        up.start()
        end = time.monotonic() + 3
        while up.sent == 0 and time.monotonic() < end:
            time.sleep(0.01)
        up.stop(2)
    assert up.sent == 1
