from __future__ import annotations

from io import BytesIO

import pytest

from PIL import GimpGradientFile, ImagePalette


def test_linear_pos_le_middle() -> None:
    # Arrange
    middle = 0.5
    pos = 0.25

    # Act
    ret = GimpGradientFile.linear(middle, pos)

    # Assert
    assert ret == 0.25


def test_linear_pos_le_small_middle() -> None:
    # Arrange
    middle = 1e-11
    pos = 1e-12

    # Act
    ret = GimpGradientFile.linear(middle, pos)

    # Assert
    assert ret == 0.0


def test_linear_pos_gt_middle() -> None:
    # Arrange
    middle = 0.5
    pos = 0.75

    # Act
    ret = GimpGradientFile.linear(middle, pos)

    # Assert
    assert ret == 0.75


def test_linear_pos_gt_small_middle() -> None:
    # Arrange
    middle = 1 - 1e-11
    pos = 1 - 1e-12

    # Act
    ret = GimpGradientFile.linear(middle, pos)

    # Assert
    assert ret == 1.0


def test_curved() -> None:
    # Arrange
    middle = 0.5
    pos = 0.75

    # Act
    ret = GimpGradientFile.curved(middle, pos)

    # Assert
    assert ret == 0.75


def test_sine() -> None:
    # Arrange
    middle = 0.5
    pos = 0.75

    # Act
    ret = GimpGradientFile.sine(middle, pos)

    # Assert
    assert ret == 0.8535533905932737


def test_sphere_increasing() -> None:
    # Arrange
    middle = 0.5
    pos = 0.75

    # Act
    ret = GimpGradientFile.sphere_increasing(middle, pos)

    # Assert
    assert ret == pytest.approx(0.9682458365518543)


def test_sphere_decreasing() -> None:
    # Arrange
    middle = 0.5
    pos = 0.75

    # Act
    ret = GimpGradientFile.sphere_decreasing(middle, pos)

    # Assert
    assert ret == 0.3385621722338523


def test_step() -> None:
    assert GimpGradientFile.step(0.5, 0.25) == 0.0
    assert GimpGradientFile.step(0.5, 0.5) == 1.0
    assert GimpGradientFile.step(0.5, 0.75) == 1.0


RED = b"1 0 0 1"
BLUE = b"0 0 1 1"


def gradient(left: bytes, right: bytes, segment_type: int, cspace: int) -> BytesIO:
    return BytesIO(
        b"GIMP Gradient\n1\n0 0.5 1 %s %s %d %d\n" % (left, right, segment_type, cspace)
    )


def get_colours(fp: BytesIO, entries: int) -> list[str]:
    palette, rawmode = GimpGradientFile.GimpGradientFile(fp).getpalette(entries)
    assert rawmode == "RGBA"
    colours = []
    for i in range(0, len(palette), 4):
        assert palette[i + 3] == 255  # alpha
        colours.append(palette[i : i + 3].hex())
    return colours


def test_step_segment() -> None:
    assert get_colours(gradient(RED, BLUE, 5, 0), 3) == ["ff0000", "0000ff", "0000ff"]


@pytest.mark.parametrize(
    "left, right, cspace, middle",
    (
        # Counter-clockwise from red to blue is through green
        (RED, BLUE, 1, "00ff00"),
        (BLUE, RED, 1, "ff00ff"),
        # Clockwise from red to blue is through magenta
        (RED, BLUE, 2, "ff00ff"),
        (BLUE, RED, 2, "00ff00"),
    ),
)
def test_hsv(left: bytes, right: bytes, cspace: int, middle: str) -> None:
    assert get_colours(gradient(left, right, 0, cspace), 3)[1] == middle


def test_hsv_wraps_hue_between_sextants() -> None:
    # Clockwise from red to blue wraps the hue below 0 and rendered the
    # wrong colours; counter-clockwise from blue to red wraps above 1,
    # which colorsys tolerates, and is included as a guard
    assert get_colours(gradient(RED, BLUE, 0, 2), 9) == [
        "ff0000",
        "ff0040",
        "ff0080",
        "ff00bf",
        "ff00ff",
        "bf00ff",
        "8000ff",
        "4000ff",
        "0000ff",
    ]
    assert get_colours(gradient(BLUE, RED, 0, 1), 9) == [
        "0000ff",
        "4000ff",
        "8000ff",
        "bf00ff",
        "ff00ff",
        "ff00bf",
        "ff0080",
        "ff0040",
        "ff0000",
    ]


@pytest.mark.parametrize(
    "cspace, expected",
    (
        (1, ["ff0000", "ffff00", "00ff00", "00ffff", "0000ff", "ff00ff", "ff0000"]),
        (2, ["ff0000", "ff00ff", "0000ff", "00ffff", "00ff00", "ffff00", "ff0000"]),
    ),
)
def test_hsv_same_hue(cspace: int, expected: tuple[str, ...]) -> None:
    # Like GIMP's "Full saturation spectrum" gradients,
    # going from a hue to itself goes all the way around
    assert get_colours(gradient(RED, RED, 0, cspace), 7) == expected


def test_unknown_colour_space() -> None:
    with pytest.raises(OSError, match="unknown colour space"):
        GimpGradientFile.GimpGradientFile(gradient(RED, BLUE, 0, 3))


def test_load_via_imagepalette() -> None:
    # Arrange
    test_file = "Tests/images/gimp_gradient.ggr"

    # Act
    palette = ImagePalette.load(test_file)

    # Assert
    # load returns raw palette information
    assert len(palette[0]) == 1024
    assert palette[1] == "RGBA"


def test_load_1_3_via_imagepalette() -> None:
    # Arrange
    # GIMP 1.3 gradient files contain a name field
    test_file = "Tests/images/gimp_gradient_with_name.ggr"

    # Act
    palette = ImagePalette.load(test_file)

    # Assert
    # load returns raw palette information
    assert len(palette[0]) == 1024
    assert palette[1] == "RGBA"
