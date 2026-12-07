import csv

import pytest

from common import PrepError
from make_split import split_counts, split_videoset, update_split, write_angles_template

RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}


def names(prefix, n):
    return [f"{prefix}_{i:03d}" for i in range(n)]


def test_counts_100_videos():
    assert split_counts(100, RATIOS) == {"train": 70, "val": 15, "test": 15}


@pytest.mark.parametrize("n", [1, 7, 33, 99, 101])
def test_counts_always_sum(n):
    assert sum(split_counts(n, RATIOS).values()) == n


def test_split_is_reproducible_and_order_independent():
    a = split_videoset(names("v", 100), "videoset1", RATIOS, 0)
    b = split_videoset(list(reversed(names("v", 100))), "videoset1", RATIOS, 0)
    assert a == b
    assert split_videoset(names("v", 100), "videoset1", RATIOS, 1) != a


def test_each_video_in_exactly_one_split():
    data = update_split(None, {"videoset1": names("v", 100)}, RATIOS, 0)
    assert data["summary"] == {"train": 70, "val": 15, "test": 15}
    assert len(data["videos"]) == 100


def test_adding_a_videoset_keeps_existing_assignments():
    first = update_split(None, {"videoset1": names("a", 100)}, RATIOS, 0)
    before = {v: m["split"] for v, m in first["videos"].items()}
    second = update_split(first, {"videoset1": names("a", 100), "videoset2": names("b", 100)}, RATIOS, 0)
    assert {v: second["videos"][v]["split"] for v in before} == before
    assert second["summary"] == {"train": 140, "val": 30, "test": 30}


def test_changed_video_list_is_refused():
    first = update_split(None, {"videoset1": names("a", 10)}, RATIOS, 0)
    with pytest.raises(PrepError):
        update_split(first, {"videoset1": names("a", 11)}, RATIOS, 0)


def test_different_seed_is_refused():
    first = update_split(None, {"videoset1": names("a", 10)}, RATIOS, 0)
    with pytest.raises(PrepError):
        update_split(first, {"videoset1": names("a", 10)}, RATIOS, 1)


def test_angle_template_keeps_manual_entries(tmp_path):
    data = update_split(None, {"videoset1": names("a", 20)}, RATIOS, 0)
    path = tmp_path / "angles.csv"
    assert write_angles_template(path, data) == 3
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    rows[0]["angle"] = "rear"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["video", "videoset", "angle"])
        w.writeheader()
        w.writerows(rows)
    assert write_angles_template(path, data) == 0
    assert list(csv.DictReader(open(path, encoding="utf-8")))[0]["angle"] == "rear"
