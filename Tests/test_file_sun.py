from __future__ import annotations

import io
import os

import pytest

from PIL import Image, SunImagePlugin, _binary

from .helper import assert_image_equal_tofile, assert_image_similar, hopper

EXTRA_DIR = "Tests/images/sunraster"


def test_sanity() -> None:
    # Arrange
    # Created with ImageMagick: convert hopper.jpg hopper.ras
    test_file = "Tests/images/hopper.ras"

    # Act
    with Image.open(test_file) as im:
        # Assert
        assert im.size == (128, 128)

        assert_image_similar(im, hopper(), 5)  # visually verified

    invalid_file = "Tests/images/flower.jpg"
    with pytest.raises(SyntaxError):
        SunImagePlugin.SunImageFile(invalid_file)


def test_im1() -> None:
    with Image.open("Tests/images/sunraster.im1") as im:
        assert_image_equal_tofile(im, "Tests/images/sunraster.im1.png")


def _sun_header(
    depth: int = 8,
    file_type: int = 0,
    palette_type: int = 1,
    palette_length: int = 1024,
) -> io.BytesIO:
    return io.BytesIO(
        _binary.o32be(0x59A66A95)
        + b"\x00" * 8
        + _binary.o32be(depth)
        + b"\x00" * 4
        + _binary.o32be(file_type)
        + _binary.o32be(palette_type)
        + _binary.o32be(palette_length)
    )


def test_unsupported_mode_bit_depth() -> None:
    with pytest.raises(SyntaxError, match="Unsupported Mode/Bit Depth"):
        SunImagePlugin.SunImageFile(_sun_header(depth=0))


def test_unsupported_color_palette_length() -> None:
    with pytest.raises(SyntaxError, match="Unsupported Color Palette Length"):
        SunImagePlugin.SunImageFile(_sun_header(palette_length=1025))


def test_unsupported_palette_type() -> None:
    with pytest.raises(SyntaxError, match="Unsupported Palette Type"):
        SunImagePlugin.SunImageFile(_sun_header(palette_type=0))


def test_truncated_palette() -> None:
    with pytest.raises(OSError, match="Truncated File Read"):
        SunImagePlugin.SunImageFile(_sun_header())


def test_unsupported_file_type() -> None:
    with pytest.raises(SyntaxError, match="Unsupported Sun Raster file type"):
        SunImagePlugin.SunImageFile(_sun_header(file_type=6, palette_length=0))


def _sun_rle_image(width: int, height: int, data: bytes) -> io.BytesIO:
    return io.BytesIO(
        _binary.o32be(0x59A66A95)
        + _binary.o32be(width)
        + _binary.o32be(height)
        + _binary.o32be(8)  # depth
        + _binary.o32be(8)  # pitch
        + _binary.o32be(2)  # RLE
        + _binary.o32be(0)  # palette type
        + _binary.o32be(0)  # palette length
        + data
    )


def test_rle_padded_row() -> None:
    # 3x2, 8-bit: each stored row is 3 pixels plus 1 padding byte.
    data = bytes([0x10, 0x20, 0x30, 0x00, 0x40, 0x50, 0x60, 0x00])
    with Image.open(_sun_rle_image(3, 2, data)) as im:
        im.load()
        assert im.size == (3, 2)
        assert im.tobytes() == bytes([16, 32, 48, 64, 80, 96])


def test_rle_run_crosses_padded_rows() -> None:
    # One run of 8 pixels 0xAA covers two padded rows.
    data = bytes([0x80, 7, 0xAA])
    with Image.open(_sun_rle_image(3, 2, data)) as im:
        im.load()
        assert im.tobytes() == bytes([0xAA] * 6)


@pytest.mark.skipif(
    not os.path.exists(EXTRA_DIR), reason="Extra image files not installed"
)
def test_rgbx() -> None:
    with open(os.path.join(EXTRA_DIR, "32bpp.ras"), "rb") as fp:
        data = fp.read()

    # Set file type to 3
    data = data[:20] + _binary.o32be(3) + data[24:]

    with Image.open(io.BytesIO(data)) as im:
        r, g, b = im.split()
        im_rgb = Image.merge("RGB", (b, g, r))
        assert_image_equal_tofile(im_rgb, os.path.join(EXTRA_DIR, "32bpp.png"))


@pytest.mark.skipif(
    not os.path.exists(EXTRA_DIR), reason="Extra image files not installed"
)
def test_others() -> None:
    files = (
        os.path.join(EXTRA_DIR, f)
        for f in os.listdir(EXTRA_DIR)
        if os.path.splitext(f)[1] in (".sun", ".SUN", ".ras")
    )
    for path in files:
        with Image.open(path) as im:
            im.load()
            assert isinstance(im, SunImagePlugin.SunImageFile)
            assert_image_equal_tofile(im, f"{os.path.splitext(path)[0]}.png")
