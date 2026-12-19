"""Evidence package (8.2-8.4): files, SHA-256, manifest accepted by the backend schema, atomic outbox."""
import json
import sys
import shutil
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.association import Detection
from app.config import EvidenceConfig
from app.evidence.annotate import Overlay, draw, format_plate, label_of
from app.evidence.packager import (FIELDS, EvidenceInput, PackageError, build_manifest, clip_fps,
                                   encode_clip, sha256_file, write_package)
from app.evidence.ring_buffer import BufferedFrame
from app.ocr.consensus import READ, PlateResult
from app.rules.base import RuleResult

CFG = EvidenceConfig(buffer_seconds=4, post_event_seconds=2, output_dir="evidence_tmp/", outbox_dir="outbox/",
                     rejected_dir="outbox_rejected/", jpeg_quality=90, ffmpeg="ffmpeg", clip_crf=23, clip_encoder="libx264", clip_threads=2)
HAS_FFMPEG = shutil.which("ffmpeg") is not None


def frames(n=6, fps=15.0, size=(120, 160)):
    return [BufferedFrame(i, i / fps, np.full((*size, 3), 20 * i % 255, np.uint8)) for i in range(n)]


def result():
    return RuleResult("HELMET", "CAM-01", 7, 12, 0.8, 10, {
        "vehicle_class": "motorcycle", "vehicle_class_ratio": 1.0, "rider_count": 2, "violator_count": 1,
        "heads": [{"label": "no_helmet", "conf": 0.9, "bbox": [1, 2, 3, 4], "position": None}],
        "decision": {"window": 6, "positive_frames": 5, "required": 5, "window_seconds": 0.45, "mean_conf": 0.88}})


def evidence(plate_crop=True, **kw):
    img = np.zeros((120, 160, 3), np.uint8)
    plate = PlateResult(READ, "34ABC12", 0.96, 0.93, [{"text": "34ABC12", "conf": 0.93}, {"text": "34ABC12", "conf": 0.95}])
    base = dict(event_id=str(uuid.uuid4()), camera_id="CAM-01",
                occurred_at=datetime(2026, 12, 17, 14, 32, 7, 412000, tzinfo=timezone(timedelta(hours=3))),
                result=result(), original=img, annotated=img, plate_crop=np.zeros((30, 60, 3), np.uint8) if plate_crop else None,
                clip_frames=frames(), plate=plate, read_frames=[9, 11],
                model={"detector": "yolo26s-helmet6-v2", "ocr": "PP-OCRv6_small_rec"})
    base.update(kw)
    return EvidenceInput(**base)


def fake_encoder(frames_, path, fps, cfg):
    path.write_bytes(b"\x00\x00\x00\x18ftypisom" + bytes(len(frames_)))


def test_package_files_hashes_and_manifest(tmp_path):
    inp = evidence()
    out = write_package(inp, CFG, tmp_path / "work", tmp_path / "outbox", 15.0, encoder=fake_encoder)
    assert out == tmp_path / "outbox" / inp.event_id
    assert sorted(p.name for p in out.iterdir()) == ["annotated.jpg", "clip.mp4", "manifest.json", "original.jpg", "plate.jpg"]
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert [f["name"] for f in m["files"]] == ["original.jpg", "annotated.jpg", "plate.jpg", "clip.mp4"]
    for f in m["files"]:
        assert f["sha256"] == sha256_file(out / f["name"])
    assert (out / "original.jpg").read_bytes()[:3] == b"\xff\xd8\xff"
    assert m["occurred_at"] == "2026-12-17T14:32:07.412+03:00"
    assert m["plate"] == {"status": "READ", "text": "34ABC12", "consensus_conf": 0.96,
                          "reads": [{"text": "34ABC12", "conf": 0.93, "frame_index": 9},
                                    {"text": "34ABC12", "conf": 0.95, "frame_index": 11}]}
    assert m["decision"]["window"] == 6 and m["rider_count"] == 2 and m["speed_kmh_estimate"] is None
    assert list((tmp_path / "work").iterdir()) == []  # nothing left in the work dir


def test_package_without_plate_crop_has_no_plate_file(tmp_path):
    out = write_package(evidence(plate_crop=False), CFG, tmp_path / "w", tmp_path / "o", 15.0, encoder=fake_encoder)
    assert not (out / "plate.jpg").exists()
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert "plate.jpg" not in [f["name"] for f in m["files"]]


def test_failed_package_leaves_nothing_behind(tmp_path):
    def broken(*_):
        raise PackageError("encoder broke")
    with pytest.raises(PackageError, match="encoder broke"):
        write_package(evidence(), CFG, tmp_path / "w", tmp_path / "o", 15.0, encoder=broken)
    assert list((tmp_path / "w").iterdir()) == [] and not (tmp_path / "o").exists()


def test_existing_outbox_package_is_never_overwritten(tmp_path):
    inp = evidence()
    write_package(inp, CFG, tmp_path / "w", tmp_path / "o", 15.0, encoder=fake_encoder)
    with pytest.raises(PackageError, match="already"):
        write_package(inp, CFG, tmp_path / "w", tmp_path / "o", 15.0, encoder=fake_encoder)


def test_manifest_without_reads_frames_keeps_reads():
    m = build_manifest(evidence(read_frames=[]), {"original.jpg": "a" * 64})
    assert m["plate"]["reads"][0] == {"text": "34ABC12", "conf": 0.93}
    assert set(FIELDS.values()) == {"original", "annotated", "plate", "clip"}


def test_clip_fps_from_timestamps():
    assert clip_fps(frames(16, fps=8.0), 15.0) == pytest.approx(8.0)
    assert clip_fps(frames(1), 15.0) == 15.0
    assert clip_fps([BufferedFrame(0, 1.0, None), BufferedFrame(1, 1.0, None)], 12.0) == 12.0


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not on PATH")
def test_real_clip_is_h264_mp4_and_odd_sizes_work(tmp_path):
    fr = frames(10, size=(121, 161))
    fr.append(BufferedFrame(10, 10 / 15, np.zeros((60, 80, 3), np.uint8)))  # other size: resized
    path = tmp_path / "clip.mp4"
    encode_clip(fr, path, 15.0, CFG)
    data = path.read_bytes()
    assert data[4:8] == b"ftyp" and b"avc1" in data


def test_missing_encoder_is_a_package_error(tmp_path):
    cfg = CFG.model_copy(update={"ffmpeg": str(tmp_path / "no-such-ffmpeg.exe")})
    with pytest.raises(PackageError, match="cannot start ffmpeg"):
        encode_clip(frames(2), tmp_path / "c.mp4", 15.0, cfg)
    with pytest.raises(PackageError, match="no frames"):
        encode_clip([], tmp_path / "c.mp4", 15.0, cfg)


def test_failing_encoder_reports_stderr(tmp_path):
    # Python rejects ffmpeg's options and exits with an error: stands in for a failing ffmpeg.
    cfg = CFG.model_copy(update={"ffmpeg": sys.executable})
    with pytest.raises(PackageError, match="ffmpeg failed"):
        encode_clip(frames(2), tmp_path / "c.mp4", 15.0, cfg)


def test_draw_marks_every_box_without_touching_the_input():
    img = np.zeros((200, 300, 3), np.uint8)
    out = draw(img, [Overlay(Detection("no_helmet", 0.94, (100, 100, 140, 140))),
                     Overlay(Detection("plate", 0.8, (10, 5, 60, 25)), text="34 ABC 12"),
                     Overlay(Detection("unknown", 0.5, (200, 150, 250, 190)))])
    assert img.sum() == 0 and out.sum() > 0
    assert tuple(out[120, 100]) == (0, 0, 230)  # left edge of the no_helmet box in red


def test_labels_and_plate_format():
    assert label_of(Detection("no_helmet", 0.94, (0, 0, 1, 1))) == "Rider - NO HELMET 94%"
    assert label_of(Detection("helmet", 0.905, (0, 0, 1, 1))) == "HELMET 90%"
    assert format_plate("34ABC12") == "34 ABC 12" and format_plate("06A12345") == "06 A 12345"
    assert format_plate("X") == "X"


def test_gpu_encoder_falls_back_to_libx264(tmp_path, monkeypatch, caplog):
    import app.evidence.packager as pk
    used = []

    def fake(frames_, path, fps, cfg, encoder):
        used.append(encoder)
        if encoder == "h264_nvenc":
            raise PackageError("no capable devices found")
        path.write_bytes(b"ok")
    monkeypatch.setattr(pk, "_run_ffmpeg", fake)
    encode_clip(frames(2), tmp_path / "c.mp4", 15.0, CFG.model_copy(update={"clip_encoder": "h264_nvenc"}))
    assert used == ["h264_nvenc", "libx264"] and (tmp_path / "c.mp4").exists() and "libx264" in caplog.text


def test_encoder_args_use_the_configured_quality_and_threads():
    nv, x = pk_args("h264_nvenc"), pk_args("libx264")
    assert nv[nv.index("-cq") + 1] == "23" and x[x.index("-crf") + 1] == "23" and x[x.index("-threads") + 1] == "2"


def pk_args(encoder):
    from app.evidence.packager import encoder_args
    return encoder_args(encoder, CFG)


def test_briefly_locked_package_is_moved_on_a_later_attempt(tmp_path, monkeypatch):
    import app.evidence.packager as pk
    real, calls = pk.os.replace, []

    def locked_twice(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError(5, "access denied")
        real(src, dst)
    monkeypatch.setattr(pk.os, "replace", locked_twice)
    monkeypatch.setattr(pk.time, "sleep", lambda s: None)
    out = write_package(evidence(), CFG, tmp_path / "w", tmp_path / "o", 15.0, encoder=fake_encoder)
    assert len(calls) == 3 and (out / "manifest.json").is_file()
    monkeypatch.setattr(pk.os, "replace", lambda s, d: (_ for _ in ()).throw(PermissionError(5, "access denied")))
    with pytest.raises(PermissionError):
        write_package(evidence(), CFG, tmp_path / "w2", tmp_path / "o2", 15.0, encoder=fake_encoder)
