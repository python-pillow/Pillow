from __future__ import annotations

import pytest

from PIL import Image, ImageEnhance, ImageFilter

from .helper import assert_image_equal, assert_image_similar, hopper


def test_sanity() -> None:
    # FIXME: assert_image
    # Implicit asserts no exception:
    ImageEnhance.Color(hopper()).enhance(0.5)
    ImageEnhance.Contrast(hopper()).enhance(0.5)
    ImageEnhance.Brightness(hopper()).enhance(0.5)
    ImageEnhance.Sharpness(hopper()).enhance(0.5)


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


def _check_alpha(
    im: Image.Image, original: Image.Image, op: str, amount: float
) -> None:
    assert im.getbands() == original.getbands()
    assert_image_equal(
        im.getchannel("A"),
        original.getchannel("A"),
        f"Diff on {op}: {amount}",
    )


@pytest.mark.parametrize("op", ("Color", "Brightness", "Contrast", "Sharpness"))
def test_alpha(op: str) -> None:
    # Issue https://github.com/python-pillow/Pillow/issues/899
    # Is alpha preserved through image enhancement?

    original = _half_transparent_image()

    for amount in [0, 0.5, 1.0]:
        _check_alpha(
            getattr(ImageEnhance, op)(original).enhance(amount),
            original,
            op,
            amount,
        )


@pytest.mark.parametrize("mode", ("I;16", "I;16B", "I;16L", "I;16N"))
def test_i16(mode: str) -> None:
    im = Image.new(mode, (1, 1), 1000)
    assert_image_equal(ImageEnhance.Color(im).enhance(0.5), im)

    for size in ((0, 0), (1, 1)):
        im = Image.new(mode, size, 1000)
        assert_image_equal(ImageEnhance.Contrast(im).enhance(0.5), im)


@pytest.mark.parametrize("mode", ("CMYK", "YCbCr"))
def test_brightness(mode: str) -> None:
    im = hopper(mode)
    enhancer = ImageEnhance.Brightness(im)

    black = Image.new("RGB", im.size)
    assert_image_equal(enhancer.enhance(0).convert("RGB"), black)

    im_rgb = hopper()
    expected = ImageEnhance.Brightness(im_rgb).enhance(0.5)
    assert_image_similar(enhancer.enhance(0.5).convert("RGB"), expected, 2.1)


@pytest.mark.parametrize("mode", ("La", "RGBa"))
def test_brightness_premultiplied_alpha(mode: str) -> None:
    original = _half_transparent_image().convert("LA" if mode == "La" else "RGBA")
    original = original.convert(mode)
    alpha = original.getchannel(len(original.getbands()) - 1)

    for amount in [0, 0.5, 1.0]:
        im = ImageEnhance.Brightness(original).enhance(amount)
        assert im.mode == mode
        assert_image_equal(im.getchannel(len(im.getbands()) - 1), alpha)


def test_brightness_lab() -> None:
    im = hopper("LAB")
    enhancer = ImageEnhance.Brightness(im)

    assert_image_equal(enhancer.enhance(0), Image.new("LAB", im.size, (0, 128, 128)))
    assert_image_equal(enhancer.enhance(1), im)


def test_sharpness_lab() -> None:
    im = hopper("LAB")
    enhancer = ImageEnhance.Sharpness(im)

    assert_image_equal(enhancer.enhance(0), im.filter(ImageFilter.SMOOTH))
    assert_image_equal(enhancer.enhance(1), im)
