"""Per-camera pipeline (6.7, 7.2, 8.1): events, post-event clip, crops, counts, FPS report;
plus the finalizer that turns a job into an evidence package."""
import json
import threading
import time
import logging
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.capture import Frame
from app.counts import HourlyCounts, hour_start
from app.finalize import EventFinalizer
from app.ocr.consensus import NO_PLATE, READ, UNREADABLE, LineText, read_lines
from app.ocr.crops import CropKeeper, crop_score, cut, sharpness
from app.pipeline import CameraPipeline, RateMeter
from app.rules.helmet_rule import HelmetRule
from tests.conftest import moto

T0 = datetime(2026, 12, 17, 14, 59, 59, tzinfo=timezone(timedelta(hours=3)))
FPS = 15.0


def image(seed=0):
    rng = np.random.default_rng(seed)
    img = np.zeros((480, 640, 3), np.uint8)
    img[420:440, 30:70] = rng.integers(0, 255, (20, 40, 3))  # textured plate area of moto(x=0)
    return img


def frame(i, fps=FPS):
    return Frame(i, i / fps, T0 + timedelta(seconds=i / fps), image(i))


class Ids:
    def __init__(self):
        self.n = 0

    def __call__(self):
        self.n += 1
        return f"00000000-0000-4000-8000-{self.n:012d}"


def make(cfg, counts=None):
    return CameraPipeline(cfg, [HelmetRule(cfg.decision)], counts, new_event_id=Ids())


def run(p, seq, start=0):
    jobs = []
    for k, dets in enumerate(seq):
        jobs += p.process(frame(start + k), dets)
    return jobs


# ---------------------------------------------------------------- events and clips

def test_violation_waits_for_post_event_frames_then_yields_one_job(cfg):
    p = make(cfg)
    assert run(p, [moto(1)] * 3) == []             # decision on frame 2
    assert len(p.pending) == 1 and p.events_opened == 1
    post = round(cfg.evidence.post_event_seconds * FPS)   # 30 frames
    assert run(p, [moto(1)] * (post - 1), start=3) == []
    jobs = run(p, [moto(1)], start=2 + post)
    assert len(jobs) == 1 and p.pending == []
    job = jobs[0]
    assert job.event.event_id == "00000000-0000-4000-8000-000000000001"
    assert [f.frame_idx for f in job.clip_frames] == list(range(0, 3 + post))
    assert job.event.occurred_at == T0 + timedelta(seconds=2 / FPS)
    assert job.plate_seen and 1 <= len(job.crops) <= cfg.ocr.best_n_crops
    assert job.event.annotated.shape == job.event.original.shape
    assert not np.array_equal(job.event.annotated, job.event.original)  # boxes were drawn


def test_post_event_frames_count_even_when_the_track_is_gone(cfg):
    p = make(cfg)
    run(p, [moto(1)] * 5)
    post = round(cfg.evidence.post_event_seconds * FPS)
    jobs = run(p, [[]] * post, start=5)                    # motorcycle left the view
    assert len(jobs) == 1 and len(jobs[0].crops) >= 1      # crops kept for the pending event


def test_no_plate_box_means_plate_not_seen(cfg):
    p = make(cfg)
    run(p, [moto(1, plate=False)] * 5)
    jobs = p.flush()
    assert len(jobs) == 1 and not jobs[0].plate_seen and jobs[0].crops == []
    assert p.pending == [] and p.flush() == []


def test_no_violation_no_event(cfg):
    p = make(cfg)
    assert run(p, [moto(1, heads=(("helmet", 0.9),))] * 60) == [] and p.events_opened == 0


# ---------------------------------------------------------------- tracks, counts

def test_lost_tracks_are_closed_and_counted_once(cfg, tmp_path):
    counts = HourlyCounts(tmp_path / "counts.json", keep_hours=48)
    p = make(cfg, counts)
    run(p, [moto(1, heads=(("helmet", 0.9),)) + moto(2, x=200, cls="bicycle", plate=False, heads=())] * 6)
    run(p, [moto(3, x=400, heads=())] * 2, start=6)        # seen twice only: not counted
    lost = round(cfg.runtime.track_lost_seconds * FPS)
    run(p, [[]] * lost, start=8)
    assert p.registry.tracks == {} and p.crops == {}
    snap = counts.snapshot()
    assert snap == [{"bucket_start": hour_start(T0).isoformat(), "motorcycle_count": 1, "bicycle_count": 1}]
    # Persisted: a restart continues from the stored numbers.
    assert HourlyCounts(tmp_path / "counts.json", keep_hours=48).snapshot() == snap


def test_counts_buckets_are_utc_hours_and_pruned(tmp_path):
    c = HourlyCounts(tmp_path / "c.json", keep_hours=2)
    c.add("motorcycle", T0)                          # 11:59 UTC
    c.add("motorcycle", T0 + timedelta(seconds=2))   # 12:00 UTC
    c.add("car", T0)                                 # not a counted class
    assert [b["bucket_start"] for b in c.snapshot()] == ["2026-12-17T11:00:00+00:00", "2026-12-17T12:00:00+00:00"]
    c.add("bicycle", T0 + timedelta(hours=2))        # 13:59 UTC: the last 2 hours (12:00, 13:00) stay
    assert [b["bucket_start"][11:13] for b in c.snapshot()] == ["12", "13"]


def test_unreadable_counts_file_is_ignored(tmp_path, caplog):
    path = tmp_path / "c.json"
    path.write_text("{not json", encoding="utf-8")
    with caplog.at_level(logging.ERROR):
        assert HourlyCounts(path, 48).snapshot() == []
    assert "unreadable" in caplog.text
    assert HourlyCounts(None, 48).snapshot() == []


# ---------------------------------------------------------------- FPS report (decisions 58, 64)

def test_rate_meter_periods():
    m = RateMeter(1.0)
    assert [m.tick(t / 10) for t in range(10)] == [None] * 10
    assert m.tick(1.0) == pytest.approx(10.0) and m.fps == pytest.approx(10.0)
    single = RateMeter(1.0)
    single.tick(0.0)
    assert single.tick(5.0) == pytest.approx(0.2)   # one frame interval in 5 s


def test_low_fps_warns_that_the_rule_cannot_trigger(cfg, caplog):
    cfg.runtime.fps_log_seconds = 1.0
    p = make(cfg)
    with caplog.at_level(logging.INFO):
        for i in range(12):                              # 4 FPS for 2.75 s
            p.process(frame(i, fps=4.0), [])
    assert "cannot trigger" in caplog.text and "2 frames fit" in caplog.text
    caplog.clear()
    p2 = make(cfg)
    with caplog.at_level(logging.INFO):
        for i in range(20):
            p2.process(frame(i), [])
    assert "7 frames fit" in caplog.text and "cannot trigger" not in caplog.text


def test_overlay_shows_tracks_and_known_plate_text(cfg):
    p = make(cfg)
    p.process(frame(0), moto(1))
    plain = p.overlay(image(0))
    p.plate_texts[1] = "34ABC12"
    with_text = p.overlay(image(0))
    assert not np.array_equal(plain, with_text)


# ---------------------------------------------------------------- crops (7.2)

def test_crop_keeper_keeps_the_best_n():
    k = CropKeeper(2)
    img = image(0)
    k.add(0, img, (30, 420, 70, 440), 0.5)
    k.add(1, img, (30, 420, 70, 440), 0.9)
    k.add(2, img, (30, 420, 70, 440), 0.7)
    assert [c.frame_idx for c in k.best()] == [1, 2] and k.seen == 3
    assert k.add(3, img, (700, 0, 800, 10), 0.9) is None      # outside the image


def test_crop_helpers():
    img = image(0)
    assert cut(img, (-5, 470, 10, 490)).shape == (10, 10, 3)
    assert cut(img, (0, 0, 1, 50)) is None
    flat = np.zeros((20, 40, 3), np.uint8)
    assert sharpness(flat) == 0.0 and sharpness(img[420:440, 30:70]) > 0
    assert sharpness(flat[..., 0]) == 0.0
    assert crop_score(100, 0.9, 0.0) == 0.0 and crop_score(100, 0.9, 99) > crop_score(50, 0.9, 99)


# ---------------------------------------------------------------- finalizer

class ScriptedReader:
    def __init__(self, upper="34AB", lower="123", conf=0.95):
        self.args = (upper, lower, conf)
        self.calls = 0

    def read(self, crop):
        self.calls += 1
        u, low, c = self.args
        return read_lines(LineText(u, c), LineText(low, c))


def fake_encoder(frames, path, fps, cfg):
    path.write_bytes(b"\x00\x00\x00\x18ftypisom")


def finalizer(cfg, tmp_path, reader, plates=None):
    return EventFinalizer(cfg, reader, {"detector": "fake"}, tmp_path / "work", tmp_path / "outbox",
                          on_plate=(lambda t, x: plates.append((t, x))) if plates is not None else None,
                          encoder=fake_encoder)


def test_finalizer_reads_crops_and_packages(cfg, tmp_path):
    p = make(cfg)
    run(p, [moto(1)] * 5)
    job = p.flush()[0]
    plates = []
    reader = ScriptedReader()
    out = finalizer(cfg, tmp_path, reader, plates).finalize(job)
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert reader.calls == len(job.crops) >= 2
    assert m["plate"]["status"] == READ and m["plate"]["text"] == "34AB123"
    assert [r["frame_index"] for r in m["plate"]["reads"]] == [c.frame_idx for c in job.crops]
    assert (out / "plate.jpg").exists() and plates == [(1, "34AB123")]
    assert m["camera_id"] == "CAM-01" and m["model"] == {"detector": "fake"}


def test_finalizer_single_read_is_unreadable_and_no_plate_without_box(cfg, tmp_path):
    p = make(cfg)
    run(p, [moto(1)] * 5)
    job = p.flush()[0]
    job.crops = job.crops[:1]          # decision 73: one read is never READ
    res, _ = finalizer(cfg, tmp_path, ScriptedReader()).plate_result(job)
    assert res.status == UNREADABLE and res.text is None
    p2 = make(cfg)
    run(p2, [moto(1, plate=False)] * 5)
    res, frames_ = finalizer(cfg, tmp_path, ScriptedReader()).plate_result(p2.flush()[0])
    assert res.status == NO_PLATE and frames_ == []


def test_finalizer_worker_drains_queue_and_survives_failures(cfg, tmp_path):
    p = make(cfg)
    run(p, [moto(1)] * 5 + [moto(1) + moto(2, x=200)] * 5)
    jobs = p.flush()
    f = finalizer(cfg, tmp_path, ScriptedReader())
    calls = []

    def flaky(frames, path, fps, c):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("disk full")
        fake_encoder(frames, path, fps, c)
    f.encoder = flaky
    f.start()
    for j in jobs:
        f.submit(j)
    f.stop(5)
    assert f.failed == 1 and f.packaged == len(jobs) - 1


def test_events_waiting_for_packaging_hold_compressed_frames_and_none_is_lost(cfg, tmp_path):
    """A burst must not pile up raw frames (the first two-camera run ran out of memory)."""
    p = make(cfg)
    run(p, [moto(1)] * 5 + [moto(1) + moto(2, x=200)] * 5)
    jobs = p.flush()
    f = finalizer(cfg, tmp_path, ScriptedReader())
    release, shapes = threading.Event(), []

    def slow(frames, path, fps, c):
        assert release.wait(5)
        shapes.append({fr.image.shape for fr in frames})
        fake_encoder(frames, path, fps, c)
    f.encoder = slow
    f.start()
    for j in jobs:
        f.submit(j)
    end = time.monotonic() + 5
    while not all(fr.compressed for fr in jobs[-1].clip_frames) and time.monotonic() < end:
        time.sleep(0.01)
    assert len(jobs) == 2 and all(fr.compressed for fr in jobs[-1].clip_frames)
    release.set()
    f.stop()
    assert f.packaged == 2 and f.failed == 0 and all(len(s) == 1 for s in shapes)


def test_counts_survive_a_file_that_cannot_be_written(tmp_path, monkeypatch, caplog):
    from pathlib import Path
    t = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
    c = HourlyCounts(tmp_path / "counts.json", 48)
    real = Path.replace
    monkeypatch.setattr(Path, "replace", lambda self, target: (_ for _ in ()).throw(PermissionError("locked")))
    c.add("motorcycle", t)                      # must not raise: the frame loop calls this
    assert "not saved" in caplog.text and c.snapshot()[0]["motorcycle_count"] == 1
    monkeypatch.setattr(Path, "replace", real)
    c.add("motorcycle", t)                      # the next save writes both
    assert HourlyCounts(tmp_path / "counts.json", 48).snapshot()[0]["motorcycle_count"] == 2
