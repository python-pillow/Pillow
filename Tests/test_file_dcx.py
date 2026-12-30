from __future__ import annotations

import warnings
from io import BytesIO

import pytest

from PIL import DcxImagePlugin, Image, ImageFile
from PIL._binary import o16le as o16
from PIL._binary import o32le as o32

from .helper import assert_image_equal, hopper, is_pypy

# Created with ImageMagick: convert hopper.ppm hopper.dcx
TEST_FILE = "Tests/images/hopper.dcx"


def test_sanity() -> None:
    # Arrange

    # Act
    with Image.open(TEST_FILE) as im:
        # Assert
        assert im.size == (128, 128)
        assert isinstance(im, DcxImagePlugin.DcxImageFile)
        orig = hopper()
        assert_image_equal(im, orig)


@pytest.mark.skipif(is_pypy(), reason="Requires CPython")
def test_unclosed_file() -> None:
    def open_test_image() -> None:
        im = Image.open(TEST_FILE)
        im.load()

    with pytest.warns(ResourceWarning):
        open_test_image()


def test_closed_file() -> None:
    with warnings.catch_warnings(action="error"):
        im = Image.open(TEST_FILE)
        im.load()
        im.close()


def test_context_manager() -> None:
    with warnings.catch_warnings(action="error"):
        with Image.open(TEST_FILE) as im:
            im.load()


def test_invalid_file() -> None:
    with open("Tests/images/flower.jpg", "rb") as fp:
        with pytest.raises(SyntaxError):
            DcxImagePlugin.DcxImageFile(fp)


def test_tell() -> None:
    # Arrange
    with Image.open(TEST_FILE) as im:
        # Act
        frame = im.tell()

        # Assert
        assert frame == 0


def test_n_frames() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, DcxImagePlugin.DcxImageFile)
        assert im.n_frames == 1
        assert not im.is_animated


def test_seek_mode_change() -> None:
    with open("Tests/images/pil184.pcx", "rb") as fp:
        mode_1 = fp.read()
    with open("Tests/images/p_4_planes.pcx", "rb") as fp:
        mode_P = fp.read()
    b = BytesIO(
        o32(DcxImagePlugin.MAGIC) + o32(12) + o32(12 + len(mode_1)) + mode_1 + mode_P
    )
    with Image.open(b) as im:
        im.load()
        assert im.mode == "1"

        # Assert that C image is cleared after mode change
        im.seek(1)
        assert im.mode == "P"
        assert im._im is None


def test_seek_palette() -> None:
    colors = ((255, 0, 0), (0, 255, 0), (0, 0, 255))
    frames = []
    for color in colors:
        im = Image.new("P", (1, 1))
        im.putpalette(color)
        b = BytesIO()
        im.save(b, "PCX")
        frames.append(b.getvalue())

    data = o32(DcxImagePlugin.MAGIC)
    offset = 4 + 4 * (len(frames) + 1)
    for frame in frames:
        data += o32(offset)
        offset += len(frame)
    data += o32(0) + b"".join(frames)
    with Image.open(BytesIO(data)) as im:
        for i, color in enumerate(colors):
            im.seek(i)
            assert im.convert("RGB").getpixel((0, 0)) == color

    with ImageFile.Parser() as parser:
        parser.feed(data)
    assert parser.image is not None
    assert parser.image.convert("RGB").getpixel((0, 0)) == colors[0]

    data = o32(DcxImagePlugin.MAGIC)
    offset = 4 + 4 * (len(frames) + 1)
    # First frame
    data += o32(offset)
    offset += len(frame)
    # Second frame
    data += o32(offset)
    # Third frame,
    # with an offset too small for a palette to be after the header in the second frame
    data += o32(offset + 128 + 769 - 1)
    data += o32(0) + b"".join(frames)
    with Image.open(BytesIO(data)) as im:
        with pytest.raises(ValueError, match="Truncated frame"):
            im.seek(1)


def test_seek_size_change() -> None:
    b = BytesIO()
    Image.new("1", (1, 1)).save(b, "PCX")
    size_1 = b.getvalue()

    b.seek(0)
    Image.new("1", (1, 2)).save(b, "PCX")
    size_2 = b.getvalue()

    b = BytesIO(
        o32(DcxImagePlugin.MAGIC) + o32(12) + o32(12 + len(size_1)) + size_1 + size_2
    )
    with Image.open(b) as im:
        im.load()
        assert im.size == (1, 1)

        # Assert that C image is cleared after size change
        im.seek(1)
        assert im.size == (1, 2)
        assert im._im is None


def test_eoferror() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, DcxImagePlugin.DcxImageFile)
        n_frames = im.n_frames

        # Test seeking past the last frame
        with pytest.raises(EOFError):
            im.seek(n_frames)
        assert im.tell() < n_frames

        # Test that seeking to the last frame does not raise an error
        im.seek(n_frames - 1)


def test_seek_too_far() -> None:
    # Arrange
    with Image.open(TEST_FILE) as im:
        frame = 999  # too big on purpose

    # Act / Assert
    with pytest.raises(EOFError):
        im.seek(frame)


def test_seek_decompression_bomb() -> None:
    with open("Tests/images/pil184.pcx", "rb") as fp:
        first_frame = fp.read()
    second_frame = first_frame[:8] + o16(65535) + o16(65535) + first_frame[12:]
    b = BytesIO(
        o32(DcxImagePlugin.MAGIC)
        + o32(16)
        + o32(len(first_frame) + 16)
        + o32(0)
        + first_frame
        + second_frame
    )
    with Image.open(b) as im:
        size = im.size
        with pytest.raises(Image.DecompressionBombError):
            im.seek(1)
        assert im.size == size
