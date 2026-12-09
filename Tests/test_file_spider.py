from __future__ import annotations

import struct
import tempfile
import warnings
from io import BytesIO

import pytest

from PIL import Image, SpiderImagePlugin

from .helper import assert_image_equal, hopper, is_pypy

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

TEST_FILE = "Tests/images/hopper.spider"


def test_sanity() -> None:
    with Image.open(TEST_FILE) as im:
        im.load()
        assert im.mode == "F"
        assert im.size == (128, 128)
        assert im.format == "SPIDER"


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


def test_save(tmp_path: Path) -> None:
    # Arrange
    temp = tmp_path / "temp.spider"
    im = hopper()

    # Act
    im.save(temp, "SPIDER")

    # Assert
    with Image.open(temp) as im2:
        assert im2.mode == "F"
        assert im2.size == (128, 128)
        assert im2.format == "SPIDER"

    del Image.EXTENSION[".spider"]


@pytest.mark.parametrize("size", ((0, 1), (1, 0), (0, 0)))
def test_save_zero(size: tuple[int, int]) -> None:
    b = BytesIO()
    im = Image.new("1", size)
    with pytest.raises(ValueError, match="cannot write empty image"):
        im.save(b, "SPIDER")


def test_tempfile() -> None:
    # Arrange
    im = hopper()

    # Act
    with tempfile.TemporaryFile() as fp:
        im.save(fp, "SPIDER")

        # Assert
        fp.seek(0)
        with Image.open(fp) as reloaded:
            assert reloaded.mode == "F"
            assert reloaded.size == (128, 128)
            assert reloaded.format == "SPIDER"


def test_is_spider_image() -> None:
    assert SpiderImagePlugin.isSpiderImage(TEST_FILE)


def test_tell() -> None:
    # Arrange
    with Image.open(TEST_FILE) as im:
        # Act
        index = im.tell()

        # Assert
        assert index == 0


def test_n_frames() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, SpiderImagePlugin.SpiderImageFile)
        assert im.n_frames == 1
        assert not im.is_animated


def test_load_image_series() -> None:
    # Arrange
    not_spider_file = "Tests/images/hopper.ppm"
    file_list = [TEST_FILE, not_spider_file, "path/not_found.ext"]

    # Act
    img_list = SpiderImagePlugin.loadImageSeries(file_list)

    # Assert
    assert img_list is not None
    assert len(img_list) == 1
    assert isinstance(img_list[0], Image.Image)
    assert img_list[0].size == (128, 128)


def test_load_image_series_no_input() -> None:
    # Arrange
    file_list = None

    # Act
    img_list = SpiderImagePlugin.loadImageSeries(file_list)

    # Assert
    assert img_list is None


def test_is_int_not_a_number() -> None:
    # Arrange
    not_a_number = "a"

    # Act
    ret = SpiderImagePlugin.isInt(not_a_number)

    # Assert
    assert ret == 0


def test_invalid_file() -> None:
    invalid_file = "Tests/images/invalid.spider"

    with pytest.raises(OSError):
        with Image.open(invalid_file):
            pass


def test_image_within_stack_without_stack_header() -> None:
    with open(TEST_FILE, "rb") as fp:
        data = bytearray(fp.read())

    # Set imgnumber to 1, so that the first frame in this stack
    # is marked as the second image
    data[26 * 4 : 27 * 4] = struct.pack("<f", 1)

    b = BytesIO(data)
    with pytest.raises(SyntaxError, match="inconsistent stack header values"):
        SpiderImagePlugin.SpiderImageFile(b)


# for issue #4093
def test_odd_size() -> None:
    data = BytesIO()
    width = 100
    im = Image.new("F", (width, 64))
    im.save(data, format="SPIDER")

    data.seek(0)
    with Image.open(data) as im2:
        assert_image_equal(im, im2)


def generate_two_frames(size: int) -> BytesIO:
    with open(TEST_FILE, "rb") as fp:
        data = fp.read()
    # istack
    first_frame = data[: 23 * 4] + struct.pack("<f", 1) + data[24 * 4 :]
    # frame count
    first_frame = first_frame[: 25 * 4] + struct.pack("<f", 2) + first_frame[26 * 4 :]

    # width
    second_frame = data[: 11 * 4] + struct.pack("<f", size) + data[12 * 4 :]
    # height
    second_frame = (
        second_frame[: 1 * 4] + struct.pack("<f", size) + second_frame[2 * 4 :]
    )
    return BytesIO(first_frame + b"\x00" * 1024 + second_frame)


def test_seek() -> None:
    with Image.open(generate_two_frames(128)) as im:
        assert isinstance(im, SpiderImagePlugin.SpiderImageFile)

        im.seek(1)
        assert im.tell() == 1
        assert im.imgnumber == 0

        im.seek(0)


def test_seek_stack() -> None:
    data = b""
    for i in range(3):
        b = BytesIO()
        Image.new("F", (4, 4), i).save(b, "SPIDER")
        frame = bytearray(b.getvalue())
        if i == 0:
            stack_header = frame[:1024]
            # istack
            stack_header[23 * 4 : 24 * 4] = struct.pack("f", 1)
            # frame count
            stack_header[25 * 4 : 26 * 4] = struct.pack("f", 3)
            data += stack_header
        # imgnumber
        frame[26 * 4 : 27 * 4] = struct.pack("f", i + 1)
        data += frame

    with Image.open(BytesIO(data)) as im:
        assert isinstance(im, SpiderImagePlugin.SpiderImageFile)
        for i in range(3):
            im.seek(i)
            assert im.tell() == i
            assert im.n_frames == 3
            assert im.is_animated
            assert im.getpixel((0, 0)) == i


def test_seek_decompression_bomb() -> None:
    with Image.open(generate_two_frames(65535)) as im:
        size = im.size
        with pytest.raises(ValueError, match="size changed during seek"):
            im.seek(1)
        assert im.size == size
