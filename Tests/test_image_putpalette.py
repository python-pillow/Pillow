from __future__ import annotations

import pytest

from PIL import Image, ImagePalette

from .helper import assert_image_equal, assert_image_equal_tofile, hopper


def test_putpalette() -> None:
    def palette(mode: str) -> str | tuple[str, list[int]]:
        im = hopper(mode).copy()
        im.putpalette(list(range(256)) * 3)
        assert im.palette is not None
        assert im.palette.dirty == (0 if mode[0] == "L" else 1)

        p = im.getpalette()
        if p:
            return im.mode, p[:10]
        return im.mode

    with pytest.raises(ValueError):
        palette("1")
    for mode in ["L", "LA", "P", "PA"]:
        assert palette(mode) == (
            "PA" if "A" in mode else "P",
            [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
        )
    with pytest.raises(ValueError):
        palette("I")
    with pytest.raises(ValueError):
        palette("F")
    with pytest.raises(ValueError):
        palette("RGB")
    with pytest.raises(ValueError):
        palette("RGBA")
    with pytest.raises(ValueError):
        palette("YCbCr")

    with Image.open("Tests/images/hopper_gray.jpg") as im:
        assert im.mode == "L"
        im.putpalette(list(range(256)) * 3)

    with Image.open("Tests/images/la.tga") as im:
        assert im.mode == "LA"
        im.putpalette(list(range(256)) * 3)


def test_putpalette_copies_data() -> None:
    palette = [10, 20, 30]
    im = Image.new("P", (1, 1))
    im.putpalette(palette)

    palette[0] = 40
    assert im.getpalette() == [10, 20, 30]
    assert im.convert("RGB").getpixel((0, 0)) == (10, 20, 30)


def test_imagepalette() -> None:
    im = hopper("P")
    im.putpalette(ImagePalette.negative())
    assert_image_equal_tofile(im.convert("RGB"), "Tests/images/palette_negative.png")

    im.putpalette(ImagePalette.random())

    im.putpalette(ImagePalette.sepia())
    assert_image_equal_tofile(im.convert("RGB"), "Tests/images/palette_sepia.png")

    im.putpalette(ImagePalette.wedge())
    assert_image_equal_tofile(im.convert("RGB"), "Tests/images/palette_wedge.png")

    # Check that rawmode is ignored
    im.putpalette(ImagePalette.wedge(), "RGBA")
    assert im.palette is not None
    assert im.palette.mode == "RGB"


def test_putpalette_with_alpha_values() -> None:
    with Image.open("Tests/images/transparent.gif") as im:
        expected = im.convert("RGBA")

        palette = im.getpalette()
        assert palette is not None
        transparency = im.info.pop("transparency")

        palette_with_alpha_values = []
        for i in range(256):
            color = palette[i * 3 : i * 3 + 3]
            alpha = 0 if i == transparency else 255
            palette_with_alpha_values += color + [alpha]
        im.putpalette(palette_with_alpha_values, "RGBA")

        assert_image_equal(im.convert("RGBA"), expected)


@pytest.mark.parametrize(
    "mode, palette",
    (
        ("RGBA", (1, 2, 3, 4)),
        ("RGBAX", (1, 2, 3, 4, 0)),
        ("ARGB", (4, 1, 2, 3)),
    ),
)
def test_rgba_palette(mode: str, palette: tuple[int, ...]) -> None:
    im = Image.new("P", (1, 1))
    im.putpalette(palette, mode)
    assert im.palette is not None
    assert im.palette.dirty == (1 if mode == "RGBA" else 0)
    assert im.getpalette() == [1, 2, 3]
    assert im.palette is not None
    assert im.palette.colors == {(1, 2, 3, 4): 0}


@pytest.mark.parametrize(
    "mode, palette",
    (
        ("CMYK", (1, 2, 3, 4)),
        ("CMYKX", (1, 2, 3, 4, 0)),
    ),
)
def test_cmyk_palette(mode: str, palette: tuple[int, ...]) -> None:
    im = Image.new("P", (1, 1))
    im.putpalette(palette, mode)
    assert im.palette is not None
    assert im.palette.dirty == (1 if mode == "CMYK" else 0)
    assert im.getpalette() == [250, 249, 248]
    assert im.palette is not None
    assert im.palette.colors == {(1, 2, 3, 4): 0}


def test_empty_palette() -> None:
    im = Image.new("P", (1, 1))
    assert im.getpalette() == []


def test_undefined_palette_index() -> None:
    im = Image.new("P", (1, 1), 3)
    im.putpalette((1, 2, 3))
    assert im.convert("RGB").getpixel((0, 0)) == (0, 0, 0)


@pytest.mark.parametrize("rawmode", ("P;2L", "P;4L"))
def test_planar_rawmode_rejected(rawmode: str) -> None:
    im = Image.new("P", (1, 1))
    with pytest.raises(ValueError, match="unrecognized raw mode"):
        im.putpalette(b"\x00", rawmode)
