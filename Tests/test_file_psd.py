from __future__ import annotations

import io
import struct
import warnings

import pytest

from PIL import Image, PsdImagePlugin

from .helper import (
    assert_image_equal,
    assert_image_equal_tofile,
    assert_image_similar,
    hopper,
    is_pypy,
)

test_file = "Tests/images/hopper.psd"


def test_sanity() -> None:
    with Image.open(test_file) as im:
        im.load()
        assert im.mode == "RGB"
        assert im.size == (128, 128)
        assert im.format == "PSD"
        assert im.get_format_mimetype() == "image/vnd.adobe.photoshop"

        im2 = hopper()
        assert_image_similar(im, im2, 4.8)


@pytest.mark.skipif(is_pypy(), reason="Requires CPython")
def test_unclosed_file() -> None:
    def open_test_image() -> None:
        im = Image.open(test_file)
        im.load()

    with pytest.warns(ResourceWarning):
        open_test_image()


def test_closed_file() -> None:
    with warnings.catch_warnings(action="error"):
        im = Image.open(test_file)
        im.load()
        im.close()


def test_context_manager() -> None:
    with warnings.catch_warnings(action="error"):
        with Image.open(test_file) as im:
            im.load()


def test_invalid_file() -> None:
    invalid_file = "Tests/images/flower.jpg"

    with pytest.raises(SyntaxError):
        PsdImagePlugin.PsdImageFile(invalid_file)


def test_n_frames() -> None:
    with Image.open("Tests/images/negative_layer_count.psd") as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        assert im.n_frames == 3
        assert im.is_animated

    with Image.open(test_file) as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        assert im.n_frames == 3
        assert im.is_animated


def test_eoferror() -> None:
    with Image.open(test_file) as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        n_frames = im.n_frames

        # Test seeking past the last frame
        with pytest.raises(EOFError):
            im.seek(n_frames)
        assert im.tell() < n_frames

        # Test that seeking to the last frame does not raise an error
        im.seek(n_frames - 1)

    # Test seeking past the last frame without calling n_frames first
    with Image.open(test_file) as im:
        with pytest.raises(EOFError):
            im.seek(3)


def test_seek_tell() -> None:
    with Image.open(test_file) as im:
        layer_number = im.tell()
        assert layer_number == 0

        im.seek(0)
        layer_number = im.tell()
        assert layer_number == 0

        im.seek(1)
        layer_number = im.tell()
    assert layer_number == 1


def test_seek_back_to_initial_frame() -> None:
    # Seeking away from the initial frame and then back should produce the same image
    with Image.open(test_file) as im:
        initial_frame = im.copy()

        im.seek(1)
        im.seek(0)

        assert_image_equal(im, initial_frame)


def test_composite() -> None:
    with Image.open("Tests/images/composite.psd") as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        assert im.get_flattened_data() == ((0, 255, 0), (255, 0, 0))
        assert len(im.layers) == 2
        assert im.n_frames == 3

        # The initial image is different from any single layer
        im_composite = im.copy()
        for i in range(im.n_frames):
            im.seek(i)
            assert im != im_composite


def test_layers_drawn_over_previous() -> None:
    with Image.open("Tests/images/composite.psd") as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        composite = im.copy()

        # The first layer is not drawn over the composite image
        im.seek(1)
        assert im.mode == "RGBA"
        first_layer = im.copy()

        # The second layer only covers the first pixel. The rest is the first layer
        assert im.layers[1][1:3] == ("RGB", (0, 0, 1, 1))
        im.seek(2)
        assert_image_equal(im, composite)

        # Seeking backwards does not keep the second layer
        im.seek(1)
        assert_image_equal(im, first_layer)

    # Seeking directly to the second layer
    with Image.open("Tests/images/composite.psd") as im:
        im.seek(2)
        assert_image_equal(im, composite)


def test_seek_past_layer_outside_image() -> None:
    with open("Tests/images/composite.psd", "rb") as fp:
        data = fp.read()

    # Move the first layer one pixel to the right, so that it can't be loaded
    bbox = struct.pack(">4i", 0, 0, 1, 2)
    assert data.count(bbox) == 1
    data = data.replace(bbox, struct.pack(">4i", 0, 1, 1, 3))

    with Image.open(io.BytesIO(data)) as im:
        im.seek(1)
        with pytest.raises(ValueError):
            im.load()

        im.seek(2)
        assert im.get_flattened_data() == ((0, 255, 0), (0, 0, 0))


def test_seek_mode_change() -> None:
    with Image.open(test_file) as im:
        im.load()
        assert im.mode == "RGB"
        expected = im.convert("RGBA")

        # Assert that C image is converted after mode change
        im.seek(2)
        assert im.mode == "RGBA"
        assert im.im.mode == "RGBA"
        assert_image_equal(im, expected)


def test_seek_eoferror() -> None:
    with Image.open(test_file) as im:
        with pytest.raises(EOFError):
            im.seek(-1)


def test_open_after_exclusive_load() -> None:
    with Image.open(test_file) as im:
        im.load()
        im.seek(im.tell() + 1)
        im.load()


def test_rgba() -> None:
    with Image.open("Tests/images/rgba.psd") as im:
        assert_image_equal_tofile(im, "Tests/images/imagedraw_square.png")


def test_negative_top_left_layer() -> None:
    with Image.open("Tests/images/negative_top_left_layer.psd") as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        assert im.layers[0][2] == (-50, -50, 50, 50)


def test_layer_skip() -> None:
    with Image.open("Tests/images/five_channels.psd") as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        assert im.n_frames == 2


def test_icc_profile() -> None:
    with Image.open(test_file) as im:
        assert "icc_profile" in im.info

        icc_profile = im.info["icc_profile"]
    assert len(icc_profile) == 3144


def test_no_icc_profile() -> None:
    with Image.open("Tests/images/hopper_merged.psd") as im:
        assert "icc_profile" not in im.info


def test_unknown_channel_id() -> None:
    with open("Tests/images/rgba.psd", "rb") as fp:
        data = fp.read()

    # Set channel id to 4
    data = data[:90] + b"\x00\x04" + data[92:]

    b = io.BytesIO(data)
    with Image.open(b) as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)

        # unknown mode
        assert im.layers[0][1] == ""


@pytest.mark.parametrize("bbox", ((1, 0, 0, 1), (0, 1, 1, 0)))
def test_negative_tile_size(bbox: tuple[int, int, int, int]) -> None:
    with open(test_file, "rb") as fp:
        data = bytearray(fp.read())
    data[28500:28516] = struct.pack(">4i", *bbox)
    with Image.open(io.BytesIO(data)) as im:
        with pytest.raises(ValueError, match="negative tile size"):
            im.seek(1)


def test_large_bytecounts() -> None:
    # The declared height requires a packbits bytecounts table of ~26 GB.
    # Reading it must fail cleanly instead of attempting a huge allocation.
    with pytest.raises(OSError, match="Truncated File Read"):
        Image.open("Tests/images/psd-large-bytecounts.psd")


def test_combined_larger_than_size() -> None:
    # The combined size of the individual parts is larger than the
    # declared 'size' of the extra data field, resulting in a backwards seek.

    # If we instead take the 'size' of the extra data field as the source of truth,
    # then the seek can't be negative
    with pytest.raises(OSError):
        with Image.open("Tests/images/combined_larger_than_size.psd"):
            pass


@pytest.mark.parametrize(
    "test_file",
    [
        "Tests/images/timeout-c8efc3fded6426986ba867a399791bae544f59bc.psd",
        "Tests/images/timeout-dedc7a4ebd856d79b4359bbcc79e8ef231ce38f6.psd",
    ],
)
def test_crashes(test_file: str) -> None:
    with pytest.raises(OSError):
        with Image.open(test_file):
            pass


@pytest.mark.parametrize(
    "test_file",
    [
        "Tests/images/timeout-1ee28a249896e05b83840ae8140622de8e648ba9.psd",
        "Tests/images/timeout-598843abc37fc080ec36a2699ebbd44f795d3a6f.psd",
    ],
)
def test_layer_crashes(test_file: str) -> None:
    with Image.open(test_file) as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        with pytest.raises(SyntaxError):
            im.layers


@pytest.mark.parametrize(
    "test_file",
    [
        "Tests/images/psd-oob-write.psd",
        "Tests/images/psd-oob-write-x.psd",
        "Tests/images/psd-oob-write-y.psd",
    ],
)
def test_bounds_crash(test_file: str) -> None:
    with Image.open(test_file) as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        im.seek(im.n_frames - 1)

        with pytest.raises(ValueError):
            im.load()


def test_bounds_crash_overflow() -> None:
    with Image.open("Tests/images/psd-oob-write-overflow.psd") as im:
        assert isinstance(im, PsdImagePlugin.PsdImageFile)
        im.load()
        with pytest.raises(ValueError, match="negative tile size"):
            im.seek(im.n_frames - 1)
