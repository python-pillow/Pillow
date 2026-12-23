from __future__ import annotations

import pytest

from PIL import Image

from .helper import hopper


def test_histogram() -> None:
    def histogram(mode: str) -> tuple[int, int, int]:
        h = hopper(mode).histogram()
        return len(h), min(h), max(h)

    assert histogram("1") == (256, 0, 10994)
    assert histogram("L") == (256, 0, 662)
    assert histogram("LA") == (512, 0, 16384)
    assert histogram("La") == (512, 0, 16384)
    for mode in ("I", "I;16", "I;16L", "I;16B", "I;16N", "F"):
        assert histogram(mode) == (256, 0, 662)
    assert histogram("P") == (256, 0, 1551)
    assert histogram("PA") == (512, 0, 16384)
    assert histogram("RGB") == (768, 4, 675)
    assert histogram("RGBA") == (1024, 0, 16384)
    assert histogram("CMYK") == (1024, 0, 16384)
    assert histogram("YCbCr") == (768, 0, 1908)


def test_histogram_zero_size() -> None:
    assert Image.new("I", (0, 0)).histogram() == [0] * 256


@pytest.mark.parametrize("mode", ("I;16", "I", "F"))
def test_histogram_equal_extrema(mode: str) -> None:
    assert Image.new(mode, (1, 1), 10).histogram() == [0] * 256


@pytest.mark.parametrize("mode", ("I;16", "I", "F"))
def test_histogram_extrema(mode: str) -> None:
    im = Image.new(mode, (4, 1))
    im.putdata([0, 10, 20, 30])
    assert im.histogram(extrema=(10, 20)) == [1] + [0] * 254 + [1]


@pytest.mark.parametrize("mode", ("I;16", "I", "F"))
def test_histogram_missing_extrema(mode: str) -> None:
    with pytest.raises(ValueError, match="min/max not given"):
        Image.new(mode, (1, 1)).im.histogram()


def test_histogram_masked() -> None:
    mask = Image.new("1", (128, 128), 0)
    crop_box = (0, 0, 128, 64)
    mask.paste(1, crop_box)

    def histogram(mode: str) -> tuple[int, int, int]:
        im = hopper(mode)
        h = im.histogram(mask)
        assert h == im.crop(crop_box).histogram()
        return len(h), min(h), max(h)

    assert histogram("1") == (256, 0, 5024)
    assert histogram("L") == (256, 0, 178)
    assert histogram("LA") == (512, 0, 8192)
    assert histogram("La") == (512, 0, 8192)
    assert histogram("P") == (256, 0, 797)
    assert histogram("PA") == (512, 0, 8192)
    assert histogram("RGB") == (768, 1, 174)
    assert histogram("RGBA") == (1024, 0, 8192)
    assert histogram("CMYK") == (1024, 0, 8192)
    assert histogram("YCbCr") == (768, 0, 1009)


@pytest.mark.parametrize("mode", ("I", "I;16", "F"))
def test_histogram_masked_unsupported_mode(mode: str) -> None:
    mask = Image.new("1", (128, 128))
    with pytest.raises(
        ValueError,
        match=(
            "only modes 1, L, LA, La, P, PA, RGB, RGBX, RGBA, CMYK, YCbCr, LAB or "
            "HSV supported"
        ),
    ):
        hopper(mode).histogram(mask)


def test_histogram_mask_size_mismatch() -> None:
    mask = Image.new("1", (1, 1))
    with pytest.raises(ValueError, match="mask must have the same size as the image"):
        hopper("L").histogram(mask)


@pytest.mark.parametrize(
    "mode", ("LA", "La", "I", "F", "P", "PA", "RGB", "RGBA", "CMYK", "YCbCr")
)
def test_histogram_bad_mask_mode(mode: str) -> None:
    mask = Image.new(mode, (128, 128))
    with pytest.raises(ValueError, match="bad transparency mask"):
        hopper("L").histogram(mask)
