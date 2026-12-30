from __future__ import annotations

import io
import os
import warnings

import pytest

from PIL import IcnsImagePlugin, Image, _binary

from .helper import assert_image_equal, assert_image_similar_tofile, skip_unless_feature

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

# sample icon file
TEST_FILE = "Tests/images/pillow.icns"


def test_sanity() -> None:
    # Loading this icon by default should result in the largest size
    # (512x512@2x) being loaded
    with Image.open(TEST_FILE) as im:
        # Assert that there is no unclosed file warning
        with warnings.catch_warnings(action="error"):
            im.load()

        assert im.mode == "RGBA"
        assert im.size == (1024, 1024)
        assert im.format == "ICNS"


def test_load() -> None:
    with Image.open(TEST_FILE) as im:
        px = im.load()
        assert px is not None
        assert px[0, 0] == (0, 0, 0, 0)

        # Test again now that it has already been loaded once
        px = im.load()
        assert px is not None
        assert px[0, 0] == (0, 0, 0, 0)


def test_save(tmp_path: Path) -> None:
    temp_file = tmp_path / "temp.icns"

    with Image.open(TEST_FILE) as im:
        im.save(temp_file)

    with Image.open(temp_file) as reread:
        assert reread.mode == "RGBA"
        assert reread.size == (1024, 1024)
        assert reread.format == "ICNS"

    file_length = os.path.getsize(temp_file)
    with open(temp_file, "rb") as fp:
        fp.seek(4)
        assert _binary.i32be(fp.read(4)) == file_length


def test_save_append_images(tmp_path: Path) -> None:
    temp_file = tmp_path / "temp.icns"
    provided_im = Image.new("RGBA", (32, 32), (255, 0, 0, 128))

    with Image.open(TEST_FILE) as im:
        im.save(temp_file, append_images=[provided_im])

        assert_image_similar_tofile(im, temp_file, 1)

        with Image.open(temp_file) as reread:
            assert isinstance(reread, IcnsImagePlugin.IcnsImageFile)
            reread.size = (16, 16)
            reread.load(2)
            assert_image_equal(reread, provided_im)


def test_save_fp() -> None:
    fp = io.BytesIO()

    with Image.open(TEST_FILE) as im:
        im.save(fp, format="ICNS")

    with Image.open(fp) as reread:
        assert reread.mode == "RGBA"
        assert reread.size == (1024, 1024)
        assert reread.format == "ICNS"


def test_sizes() -> None:
    # Check that we can load all of the sizes, and that the final pixel
    # dimensions are as expected
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, IcnsImagePlugin.IcnsImageFile)
        for w, h, r in im.info["sizes"]:
            # Test using load() with scale
            im.size = (w, h)
            assert im._im is None
            im.load(scale=r)
            assert im.mode == "RGBA"
            assert im.size == (w * r, h * r)


@pytest.mark.parametrize(
    "size, expected_size",
    (
        ((16, 16), (16, 16, 1)),
        # Only available as 32x32@2x
        ((64, 64), (32, 32, 2)),
        # Available as both 256x256 and 128x128@2x
        ((256, 256), (256, 256, 1)),
    ),
)
def test_load_size_without_scale(
    size: tuple[int, int], expected_size: tuple[int, int, int]
) -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, IcnsImagePlugin.IcnsImageFile)
        expected = im.icns.getimage(expected_size)

        im.size = size
        im.load()
        assert im.size == size
        assert_image_equal(im, expected)

        # Change the size again, now that an image has been loaded
        im.size = (1024, 1024)
        im.load()
        assert im.size == (1024, 1024)
        assert_image_equal(im, im.icns.getimage())


def test_load_unavailable_size_without_scale() -> None:
    # There is no 8x8 icon, so the largest icon is used
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, IcnsImagePlugin.IcnsImageFile)
        im.size = (8, 8)
        copy = im.copy()
        assert copy.size == (1024, 1024)
        assert_image_equal(copy, im.icns.getimage())


def test_older_icon() -> None:
    # This icon was made with Icon Composer rather than iconutil; it still
    # uses PNG rather than JP2, however (since it was made on 10.9).
    with Image.open("Tests/images/pillow2.icns") as im:
        for w, h, r in im.info["sizes"]:
            wr = w * r
            hr = h * r
            with Image.open("Tests/images/pillow2.icns") as im2:
                assert isinstance(im2, IcnsImagePlugin.IcnsImageFile)
                im2.size = (w, h)
                im2.load(r)
                assert im2.mode == "RGBA"
                assert im2.size == (wr, hr)


@skip_unless_feature("jpg_2000")
def test_jp2_icon() -> None:
    # This icon uses JPEG 2000 images instead of the PNG images.
    # The advantage of doing this is that OS X 10.5 supports JPEG 2000
    # but not PNG; some commercial software therefore does just this.

    with Image.open("Tests/images/pillow3.icns") as im:
        for w, h, r in im.info["sizes"]:
            wr = w * r
            hr = h * r
            with Image.open("Tests/images/pillow3.icns") as im2:
                assert isinstance(im2, IcnsImagePlugin.IcnsImageFile)
                im2.size = (w, h)
                im2.load(r)
                assert im2.mode == "RGBA"
                assert im2.size == (wr, hr)


def test_getimage() -> None:
    with open(TEST_FILE, "rb") as fp:
        icns_file = IcnsImagePlugin.IcnsFile(fp)

        im = icns_file.getimage()
        assert im.mode == "RGBA"
        assert im.size == (1024, 1024)

        im = icns_file.getimage((512, 512))
        assert im.mode == "RGBA"
        assert im.size == (512, 512)


def test_not_an_icns_file() -> None:
    with io.BytesIO(b"invalid\n") as fp:
        with pytest.raises(SyntaxError):
            IcnsImagePlugin.IcnsFile(fp)


def test_invalid_block_header_size() -> None:
    data = b"icns" + _binary.o32be(16) + b"is32" + _binary.o32be(7)
    with io.BytesIO(data) as fp:
        with pytest.raises(SyntaxError, match="invalid block header"):
            IcnsImagePlugin.IcnsFile(fp)


@pytest.mark.parametrize("invalid_size", ((0, 0), (0, 16), (16, 0), (1023, 1024)))
def test_invalid_sizes(invalid_size: tuple[int, int]) -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, IcnsImagePlugin.IcnsImageFile)
        with pytest.raises(
            ValueError, match="This is not one of the allowed sizes of this image"
        ):
            im.size = invalid_size


@skip_unless_feature("jpg_2000")
def test_icns_decompression_bomb() -> None:
    with Image.open(
        "Tests/images/oom-8ed3316a4109213ca96fb8a256a0bfefdece1461.icns"
    ) as im:
        with pytest.raises(Image.DecompressionBombError):
            im.load()
