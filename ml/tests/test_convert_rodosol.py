import pytest

from convert_rodosol import corner_box, parse_annotation, plate_lines

ANN = "type: motorcycle\nplate: ODR2292\nlayout: Brazilian\ncorners: 518,204 601,188 616,249 534,263\n"


def test_parse_annotation():
    a = parse_annotation(ANN)
    assert a["plate"] == "ODR2292" and a["type"] == "motorcycle" and a["layout"] == "Brazilian"
    assert a["corners"] == [(518, 204), (601, 188), (616, 249), (534, 263)]


def test_parse_annotation_rejects_bad_input():
    with pytest.raises(ValueError):
        parse_annotation("type: car\nplate: X\n")
    with pytest.raises(ValueError):
        parse_annotation(ANN.replace(" 534,263", ""))


def test_corner_box_is_clipped():
    assert corner_box([(518, 204), (601, 188), (616, 249), (534, 263)], 1280, 720) == (518, 188, 616, 263)
    assert corner_box([(-5, 10), (50, 5), (60, 30), (0, 40)], 55, 35) == (0, 5, 55, 35)
    with pytest.raises(ValueError):
        corner_box([(70, 10), (80, 10), (80, 20), (70, 20)], 50, 50)


def test_plate_lines():
    assert plate_lines("motorcycle") == 2 and plate_lines("car") == 1
