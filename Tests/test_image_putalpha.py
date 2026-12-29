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


@pytest.mark.parametrize("mode, color", (("L", 100), ("RGB", (255, 0, 0)), ("P", 0)))
@pytest.mark.parametrize("use_mask", (False, True))
def test_replace_transparency(
    mode: str, color: int | tuple[int, int, int], use_mask: bool
) -> None:
    im = Image.new(mode, (1, 1), color)
    if mode == "P":
        im.putpalette((255, 0, 0))
    im.info["transparency"] = color

    im.putalpha(Image.new("L", im.size, 255) if use_mask else 255)

    # Dropping the alpha channel should not bring back the old transparent color.
    assert im.convert(mode).convert("RGBA").getchannel("A").getpixel((0, 0)) == 255
    assert "transparency" not in im.info


def test_readonly() -> None:
    im = Image.new("RGB", (1, 1), (1, 2, 3))
    im.readonly = 1

    im.putalpha(4)
    assert not im.readonly
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0)) == (1, 2, 3, 4)
