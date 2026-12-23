from __future__ import annotations

import pytest

from PIL import Image

from .helper import hopper


def test_getcolors() -> None:
    def getcolors(mode: str, limit: int | None = None) -> int | None:
        im = hopper(mode)
        if limit:
            colors = im.getcolors(limit)
        else:
            colors = im.getcolors()
        if colors:
            return len(colors)
        return None

    assert getcolors("1") == 2
    assert getcolors("L") == 255
    assert getcolors("LA") == 255
    assert getcolors("La") == 255
    assert getcolors("I") == 255
    assert getcolors("F") == 255
    assert getcolors("P") == 96  # fixed palette
    assert getcolors("PA") == 96
    assert getcolors("RGB") is None
    assert getcolors("RGBA") is None
    assert getcolors("CMYK") is None
    assert getcolors("YCbCr") is None

    assert getcolors("L", 128) is None
    assert getcolors("L", 1024) == 255

    assert getcolors("RGB", 8192) is None
    assert getcolors("RGB", 16384) == 10100
    assert getcolors("RGB", 100000) == 10100

    assert getcolors("RGBA", 16384) == 10100
    assert getcolors("CMYK", 16384) == 10100
    assert getcolors("YCbCr", 16384) == 9329


@pytest.mark.parametrize("mode", ("LA", "La", "PA"))
def test_two_bands(mode: str) -> None:
    im = Image.new(mode, (2, 1), (1, 2))

    bands = [Image.new("L", (1, 1), color) for color in (1, 2)]
    im_merged = Image.merge(mode, bands)

    im.paste(im_merged)
    assert im.getcolors() == [(2, (1, 2))]


def test_16bit() -> None:
    with pytest.raises(ValueError, match="I;16"):
        Image.new("I;16", (1, 1)).getcolors()


def test_negative_maxcolors() -> None:
    with hopper() as im:
        assert im.getcolors(-1) is None


# --------------------------------------------------------------------


def test_pack() -> None:
    # Pack problems for small tables (@PIL209)

    im = hopper().quantize(3).convert("RGB")

    expected = [
        (4039, (172, 166, 181)),
        (4385, (124, 113, 134)),
        (7960, (31, 20, 33)),
    ]

    A = im.getcolors(maxcolors=2)
    assert A is None

    A = im.getcolors(maxcolors=3)
    assert A is not None
    A.sort()
    assert A == expected

    A = im.getcolors(maxcolors=4)
    assert A is not None
    A.sort()
    assert A == expected

    A = im.getcolors(maxcolors=8)
    assert A is not None
    A.sort()
    assert A == expected

    A = im.getcolors(maxcolors=16)
    assert A is not None
    A.sort()
    assert A == expected
