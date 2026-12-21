from __future__ import annotations

import pytest

from PIL import Image, ImageStat

from .helper import hopper


def test_sanity() -> None:
    im = hopper()

    st = ImageStat.Stat(im)
    st = ImageStat.Stat(im.histogram())
    st = ImageStat.Stat(im, Image.new("1", im.size, 1))

    # Check these run. Exceptions will cause failures.
    st.extrema
    st.sum
    st.mean
    st.median
    st.rms
    st.sum2
    st.var
    st.stddev

    with pytest.raises(AttributeError):
        st.spam()  # type: ignore[attr-defined]

    with pytest.raises(TypeError):
        ImageStat.Stat(1)  # type: ignore[arg-type]


def test_hopper() -> None:
    im = hopper()

    st = ImageStat.Stat(im)

    # verify a few values
    assert st.extrema[0] == (0, 255)
    assert st.median[0] == 72
    assert st.sum[0] == 1470218
    assert st.sum[1] == 1311896
    assert st.sum[2] == 1563008


def test_constant() -> None:
    im = Image.new("L", (128, 128), 128)

    st = ImageStat.Stat(im)

    assert st.extrema[0] == (128, 128)
    assert st.sum[0] == 128**3
    assert st.sum2[0] == 128**4
    assert st.mean[0] == 128
    assert st.median[0] == 128
    assert st.rms[0] == 128
    assert st.var[0] == 0
    assert st.stddev[0] == 0


def test_zero_count() -> None:
    im = Image.new("L", (0, 0))

    st = ImageStat.Stat(im)

    assert st.mean == [0]
    assert st.median == [0]
    assert st.rms == [0]
    assert st.var == [0]


def test_variance_rounding() -> None:
    im = Image.new("L", (919, 405), 255)
    st = ImageStat.Stat(im)
    assert st.var == [0.0]


def test_dominant_colors() -> None:
    # The two most frequent colors are both blue.
    im = Image.new("RGB", (9, 1), (0, 0, 250))
    im.paste((0, 0, 254), (4, 0, 7, 1))
    im.paste((0, 255, 0), (7, 0, 9, 1))

    assert ImageStat.dominant_colors(im, 2) == [(0, 0, 252), (0, 255, 0)]
    assert ImageStat.dominant_colors(im, 1) == [(0, 57, 196)]


@pytest.mark.parametrize("mode", ("L", "P", "RGB", "RGBA"))
def test_dominant_colors_solid(mode: str) -> None:
    im = Image.new("L", (1, 1), 120).convert(mode)
    assert ImageStat.dominant_colors(im) == [(120, 120, 120)]


def test_dominant_colors_transparency() -> None:
    im = Image.new("P", (3, 1))
    im.putpalette([255, 0, 0, 0, 0, 255])
    im.putpixel((2, 0), 1)
    im.info["transparency"] = 0

    assert ImageStat.dominant_colors(im) == [(255, 0, 0), (0, 0, 255)]
    assert im.info["transparency"] == 0


def test_dominant_colors_empty() -> None:
    assert ImageStat.dominant_colors(Image.new("RGB", (0, 0))) == []


@pytest.mark.parametrize("colors", (0, 257))
def test_dominant_colors_invalid(colors: int) -> None:
    with pytest.raises(ValueError, match="bad number of colors"):
        ImageStat.dominant_colors(hopper(), colors)
