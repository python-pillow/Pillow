from __future__ import annotations

import io
import warnings

import pytest

from PIL import FliImagePlugin, Image
from PIL._binary import i32le as i32
from PIL._binary import o16le as o16
from PIL._binary import o32le as o32

from .helper import (
    assert_image_equal,
    assert_image_equal_tofile,
    is_pypy,
    timeout_unless_slower_valgrind,
)

# created as an export of a palette image from Gimp2.6
# save as...-> hopper.fli, default options.
static_test_file = "Tests/images/hopper.fli"

# From https://samples.ffmpeg.org/fli-flc/
animated_test_file = "Tests/images/a.fli"

# From https://samples.ffmpeg.org/fli-flc/
animated_test_file_with_prefix_chunk = "Tests/images/2422.flc"


def test_sanity() -> None:
    with Image.open(static_test_file) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)

        im.load()
        assert im.mode == "P"
        assert im.size == (128, 128)
        assert im.format == "FLI"
        assert not im.is_animated

    with Image.open(animated_test_file) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)

        assert im.mode == "P"
        assert im.size == (320, 200)
        assert im.format == "FLI"
        assert im.info["duration"] == 71
        assert im.is_animated


def test_prefix_chunk() -> None:
    with Image.open(animated_test_file_with_prefix_chunk) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)
        assert im.mode == "P"
        assert im.size == (320, 200)
        assert im.format == "FLI"
        assert im.info["duration"] == 171
        assert im.is_animated

        palette = im.getpalette()
        assert palette is not None
        assert palette[3:6] == [255, 255, 255]
        assert palette[381:384] == [204, 204, 12]
        assert palette[765:] == [252, 0, 0]


def test_prefix_chunk_frames() -> None:
    with open(animated_test_file_with_prefix_chunk, "rb") as fp:
        data = fp.read()

    # Remove the prefix chunk
    prefix_chunk_size = i32(data, 128)
    data = data[:128] + data[128 + prefix_chunk_size :]

    with Image.open(animated_test_file_with_prefix_chunk) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)
        with Image.open(io.BytesIO(data)) as expected:
            for frame in range(im.n_frames):
                im.seek(frame)
                expected.seek(frame)
                assert_image_equal(im, expected)


@pytest.mark.skipif(is_pypy(), reason="Requires CPython")
def test_unclosed_file() -> None:
    def open_test_image() -> None:
        im = Image.open(static_test_file)
        im.load()

    with pytest.warns(ResourceWarning):
        open_test_image()


def test_closed_file() -> None:
    with warnings.catch_warnings(action="error"):
        im = Image.open(static_test_file)
        im.load()
        im.close()


def test_seek_after_close() -> None:
    im = Image.open(animated_test_file)
    im.seek(1)
    im.close()

    with pytest.raises(ValueError):
        im.seek(0)


def test_context_manager() -> None:
    with warnings.catch_warnings(action="error"):
        with Image.open(static_test_file) as im:
            im.load()


def test_tell() -> None:
    # Arrange
    with Image.open(static_test_file) as im:
        # Act
        frame = im.tell()

        # Assert
        assert frame == 0


def test_invalid_file() -> None:
    invalid_file = "Tests/images/flower.jpg"

    with pytest.raises(SyntaxError):
        FliImagePlugin.FliImageFile(invalid_file)


def test_palette_data_out_of_range() -> None:
    # The FLI_COLOR chunk in the first frame of a.fli
    # stores 6-bit palette values that are shifted left by 2
    # Patch the first color so the shifted value no longer fits in a byte
    with open(animated_test_file, "rb") as f:
        data = bytearray(f.read())
    data[154] = 255
    b = io.BytesIO(data)

    with pytest.raises(ValueError, match="palette data out of range"):
        FliImagePlugin.FliImageFile(b)


def test_too_much_palette_data() -> None:
    # The palette packet skip count in a.fli is 0, covering entries 0-255.
    # Patch it so the 256-entry packet would write past the end of the
    # 256-entry palette.
    with open(animated_test_file, "rb") as f:
        data = bytearray(f.read())
    data[152] = 1
    b = io.BytesIO(data)

    with pytest.raises(ValueError, match="too much palette data"):
        FliImagePlugin.FliImageFile(b)


def test_palette_chunk_second() -> None:
    with Image.open("Tests/images/hopper_palette_chunk_second.fli") as im:
        with Image.open(static_test_file) as expected:
            assert_image_equal(im.convert("RGB"), expected.convert("RGB"))


def test_n_frames() -> None:
    with Image.open(static_test_file) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)
        assert im.n_frames == 1
        assert not im.is_animated

    with Image.open(animated_test_file) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)
        assert im.n_frames == 384
        assert im.is_animated


def test_eoferror() -> None:
    with Image.open(animated_test_file) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)
        n_frames = im.n_frames

        # Test seeking past the last frame
        with pytest.raises(EOFError):
            im.seek(n_frames)
        assert im.tell() < n_frames

        # Test that seeking to the last frame does not raise an error
        im.seek(n_frames - 1)


def test_missing_frame_size() -> None:
    with open(animated_test_file, "rb") as fp:
        data = fp.read()
    data = data[:6188]
    with Image.open(io.BytesIO(data)) as im:
        with pytest.raises(EOFError, match="missing frame size"):
            im.seek(1)


def test_seek_tell() -> None:
    with Image.open(animated_test_file) as im:
        layer_number = im.tell()
        assert layer_number == 0

        im.seek(0)
        layer_number = im.tell()
        assert layer_number == 0

        im.seek(1)
        layer_number = im.tell()
        assert layer_number == 1

        im.seek(2)
        layer_number = im.tell()
        assert layer_number == 2

        im.seek(1)
        layer_number = im.tell()
        assert layer_number == 1


def test_seek() -> None:
    with Image.open(animated_test_file) as im:
        assert isinstance(im, FliImagePlugin.FliImageFile)
        im.seek(50)

        assert_image_equal_tofile(im, "Tests/images/a_fli.png")

        with pytest.raises(ValueError, match="cannot seek to frame 52"):
            im._seek(52)


@pytest.mark.parametrize(
    "test_file",
    [
        "Tests/images/timeout-9139147ce93e20eb14088fe238e541443ffd64b3.fli",
        "Tests/images/timeout-bff0a9dc7243a8e6ede2408d2ffa6a9964698b87.fli",
    ],
)
@timeout_unless_slower_valgrind(3)
def test_timeouts(test_file: str) -> None:
    with pytest.raises(ValueError, match="FLI cannot have a size greater than 320x200"):
        Image.open(test_file)


def test_many_chunks() -> None:
    header = (
        b"\x00" * 4 + b"\x12\xaf" + o16(1) + o16(1) * 2  # 1 frame, 1x1 size
    ).ljust(128, b"\x00")
    n_chunks = 65
    frame = (
        o32(16 + 16 * n_chunks)  #  frame length ("ChunkSize")
        + b"\xfa\xf1"  # frame ChunkType
        + o16(n_chunks)  # NumberOfChunks
        + b"\x00" * 8  # Reserved
    )
    with Image.open(io.BytesIO(header + frame + b"\x00" * 16 * n_chunks)) as im:
        with pytest.raises(OSError, match="broken data stream when reading image file"):
            im.load()


@pytest.mark.parametrize(
    "test_file",
    [
        "Tests/images/crash-5762152299364352.fli",
    ],
)
def test_crash(test_file: str) -> None:
    with open(test_file, "rb") as f:
        with Image.open(f) as im:
            with pytest.raises(OSError):
                im.load()
