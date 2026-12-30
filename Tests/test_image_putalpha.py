from __future__ import annotations

import pytest

from PIL import Image


def test_interface() -> None:
    im = Image.new("RGBA", (1, 1), (1, 2, 3, 0))
    assert im.getpixel((0, 0)) == (1, 2, 3, 0)

    im = Image.new("RGBA", (1, 1), (1, 2, 3))
    assert im.getpixel((0, 0)) == (1, 2, 3, 255)

    im.putalpha(Image.new("L", im.size, 4))
    assert im.getpixel((0, 0)) == (1, 2, 3, 4)

    im.putalpha(5)
    assert im.getpixel((0, 0)) == (1, 2, 3, 5)


def test_promote() -> None:
    im = Image.new("L", (1, 1), 1)
    assert im.getpixel((0, 0)) == 1

    im.putalpha(2)
    assert im.mode == "LA"
    assert im.getpixel((0, 0)) == (1, 2)

    im = Image.new("P", (1, 1), 1)
    assert im.getpixel((0, 0)) == 1

    im.putalpha(2)
    assert im.mode == "PA"
    assert im.getpixel((0, 0)) == (1, 2)

    im = Image.new("RGB", (1, 1), (1, 2, 3))
    assert im.getpixel((0, 0)) == (1, 2, 3)

    im.putalpha(4)
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0)) == (1, 2, 3, 4)

    with pytest.raises(ValueError, match="only modes RGB or RGBX supported"):
        im.im.setalpha()


@pytest.mark.parametrize("mode, pixels", [("1", (0, 255, 0)), ("L", (0, 96, 255))])
def test_putalpha_from_same_image(mode: str, pixels: tuple[int, ...]) -> None:
    im = Image.new(mode, (len(pixels), 1))
    im.putdata(pixels)

    im.putalpha(im)

    assert im.mode == "LA"
    assert im.get_flattened_data() == tuple((pixel, pixel) for pixel in pixels)


@pytest.mark.parametrize("mode", ["L", "RGB", "RGBA"])
@pytest.mark.parametrize("readonly", [0, 1])
@pytest.mark.parametrize(
    "alpha, error",
    [
        (Image.new("L", (2, 1)), ValueError),
        (Image.new("1", (2, 1)), ValueError),
        (Image.new("RGB", (1, 1)), ValueError),
        (0.5, TypeError),
        (2**40, OverflowError),
        (-(2**40), OverflowError),
    ],
)
def test_putalpha_invalid_no_mutation(
    mode: str, readonly: int, alpha: Image.Image | float, error: type[Exception]
) -> None:
    im = Image.new(mode, (1, 1), 2)
    im.readonly = readonly
    original = im.tobytes()

    with pytest.raises(error):
        im.putalpha(alpha)  # type: ignore[arg-type]

    assert im.mode == mode
    assert im.tobytes() == original
    assert im.readonly == readonly


@pytest.mark.parametrize(
    "alpha, expected", [(-1, 0), (256, 255), (False, 0), (True, 1)]
)
def test_putalpha_constant_clipping(alpha: int, expected: int) -> None:
    im = Image.new("L", (1, 1), 42)
    im.putalpha(alpha)
    assert im.getpixel((0, 0)) == (42, expected)


def test_readonly() -> None:
    im = Image.new("RGB", (1, 1), (1, 2, 3))
    im.readonly = 1

    im.putalpha(4)
    assert not im.readonly
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0)) == (1, 2, 3, 4)
