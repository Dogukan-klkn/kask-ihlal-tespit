import pytest
from common import PrepError
from convert_coco_subset import drop_reason, is_riding, largest_side, read_exclusions
from extract_frames import every_n_for
from make_split import check_guard, drive_chains, guarded_split, nearest_minutes


def clip(hhmm, day="20211125"):
    return f"{day}{hhmm}00_0060"


BASE = {clip("1000"): "train", clip("1005"): "test", clip("1100"): "test", clip("1200"): "val"}


def test_guarded_split_keeps_base_roles_and_distances():
    new = [clip("1001"), clip("1050"), clip("1055"), clip("1300"), clip("1301"), clip("1400")]
    out = guarded_split(BASE, new, 10, {})
    assert out[clip("1000")] == "train"
    assert out[clip("1005")] == "unused_base"          # 5 min from a train clip
    assert out[clip("1100")] == "test" and out[clip("1200")] == "val"
    assert out[clip("1050")] == out[clip("1055")] == "test"   # same drive as a base test clip
    assert out[clip("1300")] == out[clip("1301")]
    assert out[clip("1001")] == "train"
    check_guard(out, BASE, 10)


def test_new_clip_between_train_and_holdout_is_unused():
    base = {clip("1000"): "train", clip("1012"): "test"}
    assert guarded_split(base, [clip("1006")], 10, {})[clip("1006")] == "unused_new"


def test_check_guard_detects_violation():
    with pytest.raises(PrepError):
        check_guard({clip("1000"): "train", clip("1005"): "test"}, {}, 10)


def test_chains_and_distance_cross_midnight():
    a, b = clip("2359"), clip("0001", "20211126")
    assert nearest_minutes(a, [b]) == 2
    assert drive_chains([b, a], 10) == [[a, b]]


def test_every_n_override():
    fs = {"every_n_frames": 10, "every_n_frames_by_split": {"train": 15}}
    assert every_n_for(fs, "train") == 15 and every_n_for(fs, "test") == 10
    assert every_n_for({"every_n_frames": 10}, "train") == 10


def test_coco_drop_rules():
    bike, above, beside = (.4, .5, .6, .8), (.45, .3, .55, .7), (.7, .3, .8, .8)
    assert is_riding(above, bike, .2) and not is_riding(beside, bike, .2)
    conf = {"plate": .1}
    assert drop_reason([bike], [above], False, {}, .2, conf) == "person_on_bicycle"
    assert drop_reason([bike], [beside], False, {"plate": .12}, .2, conf) == "our_model_plate"
    assert drop_reason([bike], [], True, {}, .2, conf) == "motorcycle"
    assert drop_reason([bike], [beside], False, {"plate": .05}, .2, conf) is None


def test_largest_side_uses_pixels():
    assert largest_side([(1, .5, .5, .1, .1), (1, .5, .5, .05, .3)], 640, 320) == pytest.approx(.15)
    assert largest_side([], 640, 320) == 0


def test_read_exclusions(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("image,reason\n000001,ridden\n", encoding="utf-8")
    assert read_exclusions(f) == {"000001": "ridden"}
