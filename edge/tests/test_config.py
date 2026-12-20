import copy

import pytest
import yaml

from app.config import ConfigError, expand_env, load_config, parse_config
from tests.conftest import CONFIG_DIR, ENV


def raw() -> dict:
    return yaml.safe_load((CONFIG_DIR / "cam01.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name,cam_id", [("cam01.yaml", "CAM-01"), ("cam02.yaml", "CAM-02")])
def test_shipped_configs_load(name, cam_id):
    cfg = load_config(CONFIG_DIR / name, env=ENV)
    assert cfg.camera.id == cam_id
    assert cfg.camera.api_key.startswith("test-key-")
    # 18.1 values, including the parameters added by decisions 38, 43 and 44; final rule: decisions 91-95.
    assert cfg.decision.window_seconds == 0.45 and cfg.decision.min_positive_ratio == 0.50
    assert cfg.decision.min_frames == 3
    assert cfg.decision.head_merge_iou == 0.5                                           # decision 93
    assert (cfg.decision.repeat_gap_seconds, cfg.decision.repeat_distance, cfg.decision.repeat_size_ratio,
            cfg.decision.repeat_same_iou) == (1.0, 1.0, 0.7, 0.5)                      # decision 92
    assert cfg.association.rider_motor_overlap_min == 0.30                              # decision 95
    assert cfg.model.detector.endswith("yolo26s-helmet6-v2.pt") and cfg.model.imgsz == 1280
    assert cfg.decision.head_count_conf == 0.25
    assert cfg.decision.no_helmet_mean_conf_min == 0.70
    assert cfg.association.head_rider_top_ratio == 0.50
    assert cfg.ocr.char_conf_min == 0.95 and cfg.ocr.consensus_conf_min == 0.70   # decisions 73, 94
    assert cfg.ocr.min_agreeing_reads == 2
    assert cfg.ocr.read_mode == "lines" and cfg.ocr.line_bands == [(0.0, 0.56), (0.44, 0.96)]  # decision 72
    assert cfg.ocr.line_overlap_min == 0.70                                             # decision 70
    assert cfg.ocr.enhance.min_width == 320 and cfg.ocr.enhance.clahe_tile == 4


def test_cameras_use_different_stream_ports():
    a = load_config(CONFIG_DIR / "cam01.yaml", env=ENV)
    b = load_config(CONFIG_DIR / "cam02.yaml", env=ENV)
    assert a.stream.port != b.stream.port


def test_head_count_conf_defaults_to_det_conf():
    data = raw()
    del data["decision"]["head_count_conf"]
    data["model"]["det_conf"] = 0.3
    assert parse_config(data, ENV).decision.head_count_conf == 0.3


def test_missing_env_variable_is_reported():
    with pytest.raises(ConfigError, match="CAM01_API_KEY"):
        parse_config(raw(), env={})


def test_expand_env_in_nested_values():
    tree = {"a": ["x-${A}", {"b": "${B}/y"}], "n": 3}
    assert expand_env(tree, {"A": "1", "B": "2"}) == {"a": ["x-1", {"b": "2/y"}], "n": 3}


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml", env=ENV)


def test_unparsable_yaml_is_reported(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("camera: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="cannot parse"):
        load_config(p, env=ENV)


def test_root_must_be_mapping():
    with pytest.raises(ConfigError, match="mapping"):
        parse_config([1, 2], ENV)


@pytest.mark.parametrize("section,key,value", [
    ("decision", "window_seconds", 0),
    ("decision", "min_positive_ratio", 0.0),
    ("decision", "min_positive_ratio", 1.2),
    ("decision", "min_frames", 0),
    ("decision", "window_frames", 7),               # old key (decision 57) is rejected
    ("decision", "vehicle_class_ratio", 0.5),       # both classes could win
    ("decision", "no_helmet_mean_conf_min", 1.5),
    ("association", "head_rider_top_ratio", 0.0),
    ("ocr", "char_conf_min", -0.1),
    ("ocr", "read_mode", "auto"),
    ("ocr", "line_bands", [[0.0, 0.56]]),                 # two bands needed
    ("ocr", "line_bands", [[0.5, 0.4], [0.44, 0.96]]),    # top >= bottom
    ("ocr", "line_bands", [[0.44, 0.96], [0.0, 0.56]]),   # lower band listed first
    ("ocr", "line_bands", [[0.0, 0.56], [0.44, 1.2]]),
    ("ocr", "line_overlap_min", 0.0),
    ("ocr", "min_agreeing_reads", 0),
    ("stream", "port", 70000),
    ("camera", "reconnect_initial_seconds", 60),     # above reconnect_max_seconds
    ("uploader", "retry_initial_seconds", 600),       # above retry_max_seconds
    ("evidence", "jpeg_quality", 0),
    ("runtime", "heartbeat_seconds", 0),
])
def test_invalid_values_are_rejected(section, key, value):
    data = copy.deepcopy(raw())
    data[section][key] = value
    with pytest.raises(ConfigError, match="invalid configuration"):
        parse_config(data, ENV)


def test_unknown_keys_are_rejected():
    data = raw()
    data["decision"]["typo_threshold"] = 1
    with pytest.raises(ConfigError, match="typo_threshold"):
        parse_config(data, ENV)


def test_speed_estimation_needs_four_points_when_enabled():
    data = raw()
    data["speed_estimation"] = {"enabled": True, "image_points": [[0, 0]] * 3, "world_points_m": [[0, 0]] * 4}
    with pytest.raises(ConfigError, match="image_points"):
        parse_config(data, ENV)
    data["speed_estimation"]["image_points"] = [[0, 0]] * 4
    assert parse_config(data, ENV).speed_estimation.enabled
