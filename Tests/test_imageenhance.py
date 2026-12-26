from __future__ import annotations

import pytest

from PIL import Image, ImageEnhance, ImageFilter

from .helper import (
    assert_image_equal,
    assert_image_similar,
    hopper,
    skip_unless_feature,
)


def test_sanity() -> None:
    original = hopper("RGB")

    # A factor of 1.0 gives the original image, for every enhancer
    for enhancer in (
        ImageEnhance.Color,
        ImageEnhance.Contrast,
        ImageEnhance.Brightness,
        ImageEnhance.Sharpness,
    ):
        assert_image_equal(enhancer(original).enhance(1.0), original, enhancer.__name__)

    # A brightness of 0.0 gives a black image
    black = ImageEnhance.Brightness(original).enhance(0)
    assert_image_equal(black, Image.new("RGB", original.size, 0))

    # A color of 0.0 gives the grayscale image
    assert_image_equal(
        ImageEnhance.Color(original).enhance(0),
        original.convert("L").convert("RGB"),
    )

    # A contrast of 0.0 gives a single flat gray
    flat = ImageEnhance.Contrast(original).enhance(0)
    colors = flat.getcolors()
    assert colors is not None, "contrast 0 should be one color, not many"
    assert len(colors) == 1, f"contrast 0 gave {len(colors)} colors, expected 1"
    red, green, blue = colors[0][1]
    assert red == green == blue, f"contrast 0 gave {colors[0][1]}, expected a gray"


def test_crash() -> None:
    # crashes on small images
    im = Image.new("RGB", (1, 1))
    ImageEnhance.Sharpness(im).enhance(0.5)


def _half_transparent_image() -> Image.Image:
    # returns an image, half transparent, half solid
    im = hopper("RGB")

    transparent = Image.new("L", im.size, 0)
    solid = Image.new("L", (im.size[0] // 2, im.size[1]), 255)
    transparent.paste(solid, (0, 0))
    im.putalpha(transparent)

    return im


def _check_alpha(original: Image.Image, op: str, amount: float) -> None:
    im = getattr(ImageEnhance, op)(original).enhance(amount)
    assert im.getbands() == original.getbands()

    channel = im.mode[-1]
    assert_image_equal(
        im.getchannel(channel),
        original.getchannel(channel),
        f"Diff on {op}: {amount}",
    )


@pytest.mark.parametrize("op", ("Color", "Brightness", "Contrast", "Sharpness"))
def test_alpha(op: str) -> None:
    # Issue https://github.com/python-pillow/Pillow/issues/899
    # Is alpha preserved through image enhancement?

    original = _half_transparent_image()

    for amount in [0, 0.5, 1.0]:
        _check_alpha(original, op, amount)


@pytest.mark.parametrize(
    "mode",
    ("CMYK", "YCbCr", pytest.param("LAB", marks=skip_unless_feature("littlecms2"))),
)
def test_brightness(mode: str) -> None:
    im = hopper(mode)
    enhancer = ImageEnhance.Brightness(im)

    black = Image.new("RGB", im.size)
    assert_image_similar(enhancer.enhance(0).convert("RGB"), black, 2)

    im_rgb = hopper()
    expected = ImageEnhance.Brightness(im_rgb).enhance(0.5)
    assert_image_similar(enhancer.enhance(0.5).convert("RGB"), expected, 7.9)


@pytest.mark.parametrize("mode", ("La", "RGBa"))
def test_brightness_premultiplied_alpha(mode: str) -> None:
    original = _half_transparent_image().convert(mode)

    for amount in [0, 0.5, 1.0]:
        _check_alpha(original, "Brightness", amount)


def test_sharpness_lab() -> None:
    im = hopper("LAB")
    enhancer = ImageEnhance.Sharpness(im)

    assert_image_equal(enhancer.enhance(0), im.filter(ImageFilter.SMOOTH))
    assert_image_equal(enhancer.enhance(1), im)


@pytest.mark.parametrize("mode", ("I;16", "I;16B", "I;16L", "I;16N"))
def test_i16(mode: str) -> None:
    im = Image.new(mode, (1, 1), 1000)
    assert_image_equal(ImageEnhance.Color(im).enhance(0.5), im)

    for size in ((0, 0), (1, 1)):
        im = Image.new(mode, size, 1000)
        assert_image_equal(ImageEnhance.Contrast(im).enhance(0.5), im)
