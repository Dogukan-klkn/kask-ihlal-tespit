import pytest

from angle_preview import pick_frames, read_angles
from common import PrepError


def test_pick_frames_spreads_over_the_whole_range():
    frames = list(range(0, 1500, 5))
    picked = pick_frames(frames, 4)
    assert picked[0] == 0 and picked[-1] == 1495
    assert len(picked) == 4 and picked == sorted(set(picked))


def test_pick_frames_returns_all_when_fewer_and_sorts():
    assert pick_frames([10, 0, 5], 12) == [0, 5, 10]


def test_pick_frames_single_and_invalid():
    assert pick_frames([0, 5, 10], 1) == [5]
    with pytest.raises(PrepError):
        pick_frames([0, 5], 0)


def test_read_angles_keeps_existing_values(tmp_path):
    p = tmp_path / "angles.csv"
    p.write_text("video,videoset,angle\na,videoset1,rear\nb,videoset1, \n", encoding="utf-8")
    assert read_angles(p) == {"a": "rear", "b": ""}
    assert read_angles(tmp_path / "missing.csv") == {}
