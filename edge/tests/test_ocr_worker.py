"""PaddleOCR plate reader: line mode and joint mode with stand-in engines; a real PaddleOCR
smoke test runs when EDGE_PADDLE_TEST=1 (downloads the PP-OCRv6 models on first use)."""
import os

import cv2
import numpy as np
import pytest

from app.ocr.consensus import READ, PlateRead, consensus
from app.ocr.worker import PaddlePlateReader, ProcessPlateReader, configure_cache, short_path
from tests.conftest import CONFIG_DIR, ENV


@pytest.fixture
def ocr_cfg():
    from app.config import load_config
    return load_config(CONFIG_DIR / "cam01.yaml", env=ENV).ocr


class FakeRec:
    def __init__(self, lines):
        self.lines = lines
        self.inputs = None

    def predict(self, images, batch_size):
        self.inputs = images
        return [{"rec_text": t, "rec_score": s} for t, s in self.lines]


class FakeEngine:
    def __init__(self, res):
        self.res = res
        self.input = None

    def predict(self, image):
        self.input = image
        return [self.res]


def crop(w=120, h=75):
    return np.full((h, w, 3), 200, np.uint8)


def test_line_mode_enhances_splits_and_reads_both_lines_in_one_call(ocr_cfg):
    rec = FakeRec([("34A8", 0.96), ("12O4", 0.93)])
    r = PaddlePlateReader(ocr_cfg, None, factory=lambda c, d: (rec, None))
    read = r.read(crop())
    assert read.text == "34AB1204"
    upper, lower = rec.inputs
    # 120 px crop -> enhanced to 320 x 200 -> bands 0-112 and 88-192 (decision 72).
    assert upper.shape == (112, 320, 3) and lower.shape == (104, 320, 3)


def test_joint_mode_merges_boxes_by_overlap(ocr_cfg):
    cfg = ocr_cfg.model_copy(update={"read_mode": "joint"})
    eng = FakeEngine({"rec_texts": ["6235", "PYM"], "rec_scores": [0.9, 0.95],
                      "rec_boxes": [[0, 20, 70, 60], [10, 0, 60, 40]]})
    r = PaddlePlateReader(cfg, None, factory=lambda c, d: (None, eng))
    read = r.read(crop())
    assert read.raw == "PYM6235" and read.chars is None   # Brazilian text: not a Turkish plate
    assert eng.input.shape == (200, 320, 3)


def test_short_path_and_cache_env(tmp_path, monkeypatch):
    for k in ("PADDLE_PDX_CACHE_HOME", "HF_HOME", "MODELSCOPE_CACHE", "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"):
        monkeypatch.delenv(k, raising=False)
    c = configure_cache(tmp_path / "ocr_cache")
    assert (tmp_path / "ocr_cache").is_dir()
    assert os.environ["PADDLE_PDX_CACHE_HOME"] == c and os.environ["HF_HOME"].startswith(c)
    assert short_path(tmp_path).lower().replace("\\", "/").rstrip("/").split("/")[-1] != ""


class ChildReader:
    """Stand-in reader for the OCR process; a black crop kills the process once (marker file)."""

    def __init__(self, marker):
        self.marker = marker

    def read(self, crop):
        if not crop.any() and not self.marker.exists():
            self.marker.touch()
            os._exit(1)
        return PlateRead(raw=str(os.getpid()), chars=None)


def broken_reader():
    raise RuntimeError("no model")


def test_process_reader_reads_in_another_process_and_restarts_it(tmp_path):
    r = ProcessPlateReader(tmp_path / "died", factory=ChildReader)
    try:
        first = r.read(crop()).raw
        assert first != str(os.getpid()) and r.read(crop()).raw == first
        assert r.read(np.zeros((5, 5, 3), np.uint8)).raw not in (first, str(os.getpid()))
    finally:
        r.close()


def test_process_reader_reports_a_failing_start():
    with pytest.raises(Exception, match="terminated abruptly|no model"):
        ProcessPlateReader(factory=broken_reader)


def render_plate(upper: str, lower: str) -> np.ndarray:
    """Synthetic two-line plate, roughly the official proportions (240 x 150)."""
    img = np.full((150, 240, 3), 255, np.uint8)
    cv2.rectangle(img, (3, 3), (236, 146), (0, 0, 0), 3)
    for text, y in ((upper, 68), (lower, 132)):
        (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, 1.9, 4)
        cv2.putText(img, text, ((240 - tw) // 2, y), cv2.FONT_HERSHEY_DUPLEX, 1.9, (0, 0, 0), 4, cv2.LINE_AA)
    return img


@pytest.mark.skipif(os.environ.get("EDGE_PADDLE_TEST") != "1", reason="set EDGE_PADDLE_TEST=1 to run PaddleOCR")
def test_real_paddle_reads_a_rendered_plate(ocr_cfg):  # pragma: no cover - optional integration
    from app.main import EDGE_ROOT, resolve
    reader = ProcessPlateReader(ocr_cfg, resolve(ocr_cfg.model_cache_dir, EDGE_ROOT))
    reads = [reader.read(render_plate("34 AB", "1234")) for _ in range(2)]
    res = consensus(reads, True, ocr_cfg.consensus_conf_min, ocr_cfg.char_conf_min, ocr_cfg.min_agreeing_reads)
    assert reads[0].text == "34AB1234", reads[0].raw
    assert res.status == READ and res.text == "34AB1234"
