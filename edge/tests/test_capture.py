"""Capture thread: latest-frame hand-off, reconnect with doubling delay (NFR-06)."""
import threading
import time

from app.capture import LatestFrameCapture, stream_position
from app.config import CameraConfig

CFG = CameraConfig(id="CAM-T", source="rtsp://test", backend_url="http://x", api_key="k", target_fps=15,
                   reconnect_initial_seconds=0.01, reconnect_max_seconds=0.04, stall_seconds=1)


class FakeReader:
    def __init__(self, frames, opened=True, hold: threading.Event | None = None):
        self.frames = list(frames)
        self.opened = opened
        self.hold = hold
        self.released = False

    def isOpened(self):  # noqa: N802
        return self.opened

    def read(self):
        if self.frames:
            return True, self.frames.pop(0)
        if self.hold is not None:  # simulate a live stream that keeps the connection open
            self.hold.wait(1)
        return False, None

    def release(self):
        self.released = True


class Opener:
    """Returns scripted readers in order; afterwards readers that fail to open."""

    def __init__(self, readers):
        self.readers = list(readers)
        self.calls = []

    def __call__(self, source, stall):
        self.calls.append((source, stall, time.perf_counter()))
        return self.readers.pop(0) if self.readers else FakeReader([], opened=False)


def wait_for(cond, timeout=2.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


class TimedReader(FakeReader):
    def get(self, prop):
        import cv2
        assert prop == cv2.CAP_PROP_POS_MSEC
        return 1234.56


def test_stream_position_from_the_reader():
    assert stream_position(TimedReader([])) == 1234.6
    assert stream_position(FakeReader([])) is None      # readers without get()
    hold = threading.Event()
    cap = LatestFrameCapture(CFG, opener=Opener([TimedReader(["a"], hold=hold)]))
    cap.start()
    try:
        assert wait_for(lambda: cap.latest(-1, 0.01) is not None)
        assert cap.latest(-1, 0.1).stream_ms == 1234.6
    finally:
        hold.set()
        cap.stop(1)


def test_frames_are_numbered_across_reconnects_and_latest_wins():
    hold = threading.Event()
    opener = Opener([FakeReader(["a", "b"]), FakeReader(["c", "d", "e"], hold=hold)])
    cap = LatestFrameCapture(CFG, opener=opener)
    cap.start()
    try:
        f = None
        assert wait_for(lambda: (f := cap.latest(-1, 0.01)) is not None and f.image == "e")
        frame = cap.latest(-1, 0.1)
        assert frame.idx == 4 and frame.image == "e"
        assert frame.wall.tzinfo is not None
        assert cap.latest(4, 0.02) is None  # nothing newer arrives
        assert cap.reconnects == 1 and opener.calls[0][:2] == ("rtsp://test", 1)
    finally:
        hold.set()
        cap.stop(1)


def test_failed_opens_back_off_with_doubling_delay_up_to_the_maximum():
    opener = Opener([])
    cap = LatestFrameCapture(CFG, opener=opener)
    cap.start()
    try:
        assert wait_for(lambda: len(opener.calls) >= 5)
    finally:
        cap.stop(1)
    times = [c[2] for c in opener.calls[:5]]
    gaps = [b - a for a, b in zip(times, times[1:])]
    # 0.01, 0.02, 0.04, 0.04 (capped): every gap at least its delay, later gaps not shorter.
    assert gaps[0] >= 0.009 and gaps[1] >= 0.019 and gaps[2] >= 0.039 and gaps[3] >= 0.039
    assert cap.failed_opens >= 5 and not cap.connected


def test_reader_is_released_and_stop_ends_waiting_consumers():
    reader = FakeReader(["a"], hold=threading.Event())
    cap = LatestFrameCapture(CFG, opener=Opener([reader]))
    cap.start()
    assert wait_for(lambda: cap.latest(-1, 0.01) is not None)
    done = []
    t = threading.Thread(target=lambda: done.append(cap.latest(0, 5)))
    t.start()
    cap.stop(1)
    reader.hold.set()
    t.join(1)
    assert done == [None]
    assert wait_for(lambda: reader.released)
