import pytest

from common import PrepError
from extract_frames import select_frames


def frames_with_content(nonempty):
    return {str(f): [{"c": "rider"}] for f in nonempty}


def test_only_annotated_frames_on_the_sampling_grid():
    frames = frames_with_content(range(0, 100, 5))
    sel = select_frames(frames, 0, 95, 5, 10, 0.1, 0, "v")
    assert sel == list(range(0, 100, 10))


def test_every_n_must_be_multiple_of_step():
    with pytest.raises(PrepError):
        select_frames({}, 0, 95, 5, 12, 0.1, 0, "v")


def test_empty_ratio_is_capped():
    frames = frames_with_content(range(0, 500, 10))      # 50 non-empty frames
    sel = select_frames(frames, 0, 1495, 5, 10, 0.10, 0, "v")  # 150 candidates, 100 empty
    n_empty = sum(1 for f in sel if str(f) not in frames)
    assert n_empty == 5                                    # floor(0.1/0.9 * 50)
    assert n_empty / len(sel) <= 0.10


def test_selection_is_reproducible():
    frames = frames_with_content(range(0, 500, 10))
    a = select_frames(frames, 0, 1495, 5, 10, 0.1, 0, "v")
    assert a == select_frames(frames, 0, 1495, 5, 10, 0.1, 0, "v")
