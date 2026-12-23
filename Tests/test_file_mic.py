from __future__ import annotations

from io import BytesIO

import pytest

from PIL import Image, ImagePalette

from .helper import assert_image_similar, hopper, skip_unless_feature

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

MicImagePlugin = pytest.importorskip(
    "PIL.MicImagePlugin", reason="olefile not installed"
)
pytestmark = [
    skip_unless_feature("libtiff"),
    pytest.mark.filterwarnings("ignore:MIC image format:DeprecationWarning"),
]
TEST_FILE = "Tests/images/hopper.mic"


def test_sanity() -> None:
    with pytest.warns(DeprecationWarning, match="MIC image format"):
        im = Image.open(TEST_FILE)
    with im:
        im.load()
        assert im.mode == "RGBA"
        assert im.size == (128, 128)
        assert im.format == "MIC"

        # Adjust for the gamma of 2.2 encoded into the file
        lut = ImagePalette.make_gamma_lut(1 / 2.2)
        im1 = Image.merge("RGBA", [chan.point(lut) for chan in im.split()])

    im2 = hopper("RGBA")
    assert_image_similar(im1, im2, 10)


def test_n_frames() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, MicImagePlugin.MicImageFile)
        assert im.n_frames == 1

        # Once set, n_frames should not be changed
        im._n_frames = 2
        im.frame = -1
        im.seek(0)
        assert im.n_frames == 2


def test_is_animated() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, MicImagePlugin.MicImageFile)
        assert not im.is_animated

        # Once set, is_animated should not be changed
        im.is_animated = True
        im.frame = -1
        im.seek(0)
        assert im.is_animated


def test_tell() -> None:
    with Image.open(TEST_FILE) as im:
        assert im.tell() == 0


def test_seek() -> None:
    with Image.open(TEST_FILE) as im:
        im.seek(0)
        assert im.tell() == 0

        with pytest.raises(EOFError):
            im.seek(99)
        assert im.tell() == 0


def test_seek_mode_change() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, MicImagePlugin.MicImageFile)
        im.load()
        im.frame = -1
        im._im = Image.new("RGB", im.size).im

        # Assert that C image is cleared after mode change
        im.seek(0)
        assert im.mode == "RGBA"
        assert im._im is None


def test_seek_size_change() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, MicImagePlugin.MicImageFile)
        im.load()
        im.frame = -1
        im._im = Image.new("RGBA", (1, 1)).im

        # Assert that C image is cleared after size change
        im.seek(0)
        assert im.size == (128, 128)
        assert im._im is None


def test_seek_decompression_bomb(tmp_path: Path) -> None:
    import olefile

    with Image.open(TEST_FILE) as im:
        assert isinstance(im, MicImagePlugin.MicImageFile)
        im._n_frames = 2
        im.images = [im.images[0], im.images[0]]

        with im.ole.openstream(im.images[0]) as fp:
            tiff_data = fp.read()
        tiff_data = tiff_data[:35132] + b"\xff\xff\xff\xff" + tiff_data[35136:]
        tiff_data = tiff_data[:35144] + b"\xff\xff\xff\xff" + tiff_data[35148:]
        with open(TEST_FILE, "rb") as fp:
            b = BytesIO(fp.read())
        im.ole = olefile.OleFileIO(b, write_mode=True)
        im.ole.write_stream(im.images[0], tiff_data)

        with pytest.raises(Image.DecompressionBombError):
            im.seek(1)


def test_close() -> None:
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, MicImagePlugin.MicImageFile)
    assert im.ole.fp.closed

    im = Image.open(TEST_FILE)
    assert isinstance(im, MicImagePlugin.MicImageFile)
    im.close()
    assert im.ole.fp.closed


def test_invalid_file() -> None:
    # Test an invalid OLE file
    invalid_file = "Tests/images/flower.jpg"
    with pytest.raises(SyntaxError):
        MicImagePlugin.MicImageFile(invalid_file)

    # Test a valid OLE file, but not a MIC file
    ole_file = "Tests/images/test-ole-file.doc"
    with pytest.raises(SyntaxError):
        MicImagePlugin.MicImageFile(ole_file)
