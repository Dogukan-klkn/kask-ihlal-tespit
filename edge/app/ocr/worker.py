"""PaddleOCR plate reader (PROJE.md 7, decisions 70 and 72), CPU only (7.7).

read_mode "lines": enhance (7.3) -> two fixed bands -> recognition model only, both lines in
one call -> read_lines (zones from the line split). read_mode "joint": enhance -> detection +
recognition on the whole crop -> line merge (7.4) -> read_crop.

Windows notes from the F8 measurements: Paddle's C++ cannot open model files under a
non-ASCII path (this project's folder name), so the model cache is given through the 8.3
short path and set before paddleocr is imported; oneDNN is disabled (ocr.enable_mkldnn).

Paddle keeps the GIL during inference, so even in its own thread OCR froze the detection loop
for about 1.3 s per violation (F9 runs). The edge therefore reads through ProcessPlateReader.
"""
from __future__ import annotations

import logging
import multiprocessing
import os
import signal
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Any

import numpy as np

from ..config import OcrConfig
from .consensus import LineText, OcrBox, PlateRead, read_crop, read_lines
from .plate_formats import plate_format
from .preprocess import cut_left, enhance, line_crops

log = logging.getLogger(__name__)


def short_path(p: Path) -> str:
    """8.3 short form of an existing path on Windows (ASCII only); the path itself elsewhere."""
    if os.name != "nt":
        return str(p.resolve())
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(p.resolve()), buf, 1024)
    return buf.value if n else str(p.resolve())


def configure_cache(cache_dir: Path) -> str:
    """Point PaddleX/PaddleOCR downloads at cache_dir. Must run before paddleocr is imported."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    c = short_path(cache_dir)
    if not c.isascii():
        log.warning("OCR model cache path is not ASCII (%s); Paddle may fail to open the models", c)
    os.environ.update(PADDLE_PDX_CACHE_HOME=c, HF_HOME=os.path.join(c, "hf"),
                      MODELSCOPE_CACHE=os.path.join(c, "ms"), PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True")
    return c


def _paddle_models(cfg: OcrConfig, cache_dir: Path) -> tuple[Any, Any]:  # pragma: no cover - needs PaddleOCR
    configure_cache(cache_dir)
    common = {"device": cfg.device, "enable_mkldnn": cfg.enable_mkldnn, "cpu_threads": cfg.cpu_threads}
    if cfg.read_mode == "lines":
        from paddleocr import TextRecognition

        kw = {"model_dir": short_path(Path(cfg.rec_model_dir))} if cfg.rec_model_dir else {}
        return TextRecognition(model_name=cfg.rec_model, **common, **kw), None
    from paddleocr import PaddleOCR

    kw = {"text_recognition_model_dir": short_path(Path(cfg.rec_model_dir))} if cfg.rec_model_dir else {}
    engine = PaddleOCR(text_detection_model_name=cfg.det_model, text_recognition_model_name=cfg.rec_model,
                       use_doc_orientation_classify=False, use_doc_unwarping=False,
                       use_textline_orientation=False, **common, **kw)
    return None, engine


class PaddlePlateReader:
    """One plate crop (BGR) -> PlateRead. Models are created once, on construction."""

    def __init__(self, cfg: OcrConfig, cache_dir: Path,
                 factory: Callable[[OcrConfig, Path], tuple[Any, Any]] = _paddle_models) -> None:
        self.cfg = cfg
        self.fmt = plate_format(cfg.plate_format)
        self.strip = cfg.country_strip.get(cfg.plate_format, 0.0)  # share of the width; no strip by default
        self.rec, self.engine = factory(cfg, cache_dir)

    def read(self, crop: np.ndarray) -> PlateRead:
        img = enhance(crop, self.cfg.enhance)
        if self.cfg.read_mode == "lines":
            upper, lower = line_crops(img, self.cfg.line_bands)
            if self.strip > 0:
                # The country strip is read as an extra letter before the state code. Only the upper
                # line is cut: the lower line may start at the edge, and a lost first letter there
                # gave valid but wrong plates (decision 97).
                upper = line_crops(enhance(cut_left(crop, self.strip), self.cfg.enhance), self.cfg.line_bands)[0]
            out = list(self.rec.predict([upper, lower], batch_size=2))
            lines = [LineText(str(r["rec_text"]), float(r["rec_score"])) for r in out]
            return read_lines(lines[0], lines[1], self.fmt)
        res = self.engine.predict(img)[0]
        boxes = [OcrBox(str(t), float(s), tuple(float(v) for v in b))
                 for t, s, b in zip(res["rec_texts"], res["rec_scores"], res["rec_boxes"])]
        return read_crop(boxes, self.cfg.line_overlap_min, self.fmt)


_child_reader: Any = None  # the reader inside the OCR process


def _child_init(factory: Callable[..., Any], args: tuple[Any, ...]) -> None:
    global _child_reader
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C: the parent still packages the waiting events
    _child_reader = factory(*args)


def _child_ready() -> bool:
    return _child_reader is not None


def _child_read(crop: np.ndarray) -> PlateRead:
    return _child_reader.read(crop)


class ProcessPlateReader:
    """Runs a plate reader in its own process; the process is restarted once per read if it dies."""

    def __init__(self, *args: Any, factory: Callable[..., Any] = PaddlePlateReader) -> None:
        self._factory = factory
        self._args = args
        self._pool = self._start()

    def _start(self) -> ProcessPoolExecutor:
        pool = ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"),
                                   initializer=_child_init, initargs=(self._factory, self._args))
        pool.submit(_child_ready).result()  # load the models now, so that errors stop the start-up
        return pool

    def read(self, crop: np.ndarray) -> PlateRead:
        try:
            return self._pool.submit(_child_read, crop).result()
        except BrokenProcessPool:
            log.warning("the OCR process died; restarting it")
            self._pool.shutdown(wait=False)
            self._pool = self._start()
            return self._pool.submit(_child_read, crop).result()

    def close(self) -> None:
        self._pool.shutdown()
