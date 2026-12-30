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


@pytest.mark.parametrize("mode", ("RGB", "RGBX"))
@pytest.mark.parametrize("use_image", (False, True))
def test_promote_rgb(mode: str, use_image: bool) -> None:
    im = Image.new(mode, (1, 1), (1, 2, 3, 0))

    im.putalpha(Image.new("L", im.size, 4) if use_image else 4)
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0)) == (1, 2, 3, 4)


@pytest.mark.parametrize("mode", ("1", "L"))
@pytest.mark.parametrize("color", (0, 255))
def test_putalpha_from_same_image(mode: str, color: int) -> None:
    im = Image.new(mode, (1, 1), color)
    im.putalpha(im)

    assert im.mode == "LA"
    assert im.getpixel((0, 0)) == (color, color)


def test_putalpha_no_change_after_error() -> None:
    im = Image.new("L", (1, 1), 1)

    with pytest.raises(TypeError):
        im.putalpha(None)  # type: ignore[arg-type]

    assert im.mode == "L"
    assert im.getpixel((0, 0)) == 1


def test_readonly() -> None:
    im = Image.new("RGB", (1, 1), (1, 2, 3))
    im.readonly = 1

    im.putalpha(4)
    assert not im.readonly
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0)) == (1, 2, 3, 4)
