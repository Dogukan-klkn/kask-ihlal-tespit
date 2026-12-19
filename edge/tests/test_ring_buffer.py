import threading

import numpy as np
import pytest

from app.evidence.ring_buffer import BufferedFrame, EventClip, FrameRingBuffer, frames_for


def test_capacity_follows_fps_and_seconds():
    assert FrameRingBuffer(fps=15, buffer_seconds=4).capacity == 60
    assert frames_for(2, 15) == 30 and frames_for(0, 15) == 0 and frames_for(0.01, 15) == 1
    with pytest.raises(ValueError):
        FrameRingBuffer(fps=0, buffer_seconds=4)


def test_only_last_frames_are_kept_in_memory():
    buf = FrameRingBuffer(fps=2, buffer_seconds=2)  # 4 frames
    for i in range(10):
        buf.append(i, i / 2, f"img{i}")
    assert len(buf) == 4
    assert [f.frame_idx for f in buf.snapshot()] == [6, 7, 8, 9]
    assert buf.get(8).image == "img8" and buf.get(2) is None
    buf.clear()
    assert len(buf) == 0


def test_concurrent_appends_and_reads():
    buf = FrameRingBuffer(fps=10, buffer_seconds=1)

    def writer(start):
        for i in range(start, start + 500):
            buf.append(i, 0.0, None)

    threads = [threading.Thread(target=writer, args=(k * 1000,)) for k in range(4)]
    for t in threads:
        t.start()
    for _ in range(200):
        assert len(buf.snapshot()) <= 10
    for t in threads:
        t.join()
    assert len(buf) == 10


def test_event_clip_collects_pre_and_post_frames():
    buf = FrameRingBuffer(fps=5, buffer_seconds=1)
    for i in range(8):
        buf.append(i, i / 5, i)
    clip = EventClip(buf.snapshot(), fps=5, post_event_seconds=0.4)  # 2 post frames
    assert not clip.complete
    assert clip.add(BufferedFrame(7, 1.4, 7)) is False  # already in the pre-event part
    assert clip.add(BufferedFrame(8, 1.6, 8)) is False
    assert clip.add(BufferedFrame(9, 1.8, 9)) is True
    assert clip.add(BufferedFrame(10, 2.0, 10)) is True  # ignored once complete
    assert [f.frame_idx for f in clip.frames] == [3, 4, 5, 6, 7, 8, 9]


def test_event_clip_without_post_event_time_or_pre_frames():
    assert EventClip([], fps=5, post_event_seconds=0).complete
    clip = EventClip([], fps=5, post_event_seconds=0.2)
    assert clip.add(BufferedFrame(0, 0.0, None)) is True


def test_compressed_frame_keeps_size_and_content_and_is_shared():
    img = np.zeros((90, 160, 3), np.uint8)
    img[:, 80:] = 200
    buf = FrameRingBuffer(fps=5, buffer_seconds=1)
    frame = buf.append(1, 0.2, img)
    frame.compress(90)
    assert frame.compressed and frame.image.shape == img.shape
    assert np.abs(frame.image.astype(int) - img).mean() < 2
    assert buf.get(1) is frame and buf.snapshot()[0].compressed   # the buffer holds the same object
    opaque = BufferedFrame(2, 0.4, "not an array")
    opaque.compress(90)
    assert opaque.image == "not an array" and not opaque.compressed
