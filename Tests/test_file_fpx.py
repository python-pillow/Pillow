from __future__ import annotations

from io import BytesIO

import pytest

from PIL import Image

from .helper import assert_image_equal_tofile

FpxImagePlugin = pytest.importorskip(
    "PIL.FpxImagePlugin", reason="olefile not installed"
)


def test_sanity() -> None:
    with Image.open("Tests/images/input_bw_one_band.fpx") as im:
        assert im.mode == "L"
        assert im.size == (70, 46)
        assert im.format == "FPX"

        assert_image_equal_tofile(im, "Tests/images/input_bw_one_band.png")


def test_close() -> None:
    with Image.open("Tests/images/input_bw_one_band.fpx") as im:
        assert isinstance(im, FpxImagePlugin.FpxImageFile)
    assert im.ole.fp.closed

    im = Image.open("Tests/images/input_bw_one_band.fpx")
    assert isinstance(im, FpxImagePlugin.FpxImageFile)
    im.close()
    assert im.ole.fp.closed


def test_invalid_file() -> None:
    # Test an invalid OLE file
    invalid_file = "Tests/images/flower.jpg"
    with pytest.raises(SyntaxError):
        FpxImagePlugin.FpxImageFile(invalid_file)

    # Test a valid OLE file, but not an FPX file
    ole_file = "Tests/images/test-ole-file.doc"
    with pytest.raises(SyntaxError):
        FpxImagePlugin.FpxImageFile(ole_file)


def test_invalid_tile_size() -> None:
    with open("Tests/images/input_bw_one_band.fpx", "rb") as f:
        data = bytearray(f.read())
    data[4204:4212] = b"\x00" * 8
    b = BytesIO(data)
    with pytest.raises(ValueError, match="Tile must be 64 pixels by 64 pixels"):
        Image.open(b)


def test_invalid_tile_header_entry_length() -> None:
    with open("Tests/images/input_bw_one_band.fpx", "rb") as f:
        data = bytearray(f.read())
    data[4220:4224] = b"\x01\x00\x00\x00"
    b = BytesIO(data)
    with pytest.raises(
        ValueError, match="Tile header entry length must be at least 16"
    ):
        Image.open(b)


@pytest.mark.parametrize("offset", (3216, 3224))
def test_invalid_size_type(offset: int) -> None:
    with open("Tests/images/input_bw_one_band.fpx", "rb") as f:
        data = bytearray(f.read())
    # Change the width or height property from VT_UI4 to VT_R4
    data[offset : offset + 4] = b"\x04\x00\x00\x00"
    b = BytesIO(data)
    with pytest.raises(OSError, match="Invalid image size"):
        Image.open(b)


def test_decompression_bomb() -> None:
    with open("Tests/images/input_bw_one_band.fpx", "rb") as f:
        data = bytearray(f.read())
    data[3220:3224] = b"\x00\x00\x00\x40"
    b = BytesIO(data)
    with pytest.raises(Image.DecompressionBombError):
        Image.open(b)


def test_invalid_number_of_bands() -> None:
    with pytest.raises(OSError, match="Invalid number of bands"):
        with Image.open("Tests/images/input_bw_five_bands.fpx"):
            pass


def test_oob_write() -> None:
    with pytest.raises(ValueError, match="Tile must be 64 pixels by 64 pixels"):
        Image.open("Tests/images/GHSA-5x8w-8jj5-q52h_oob_fpx_write.fpx")

    for img_path in (
        "Tests/images/GHSA-5x8w-8jj5-q52h_oob64.fpx",
        "Tests/images/GHSA-5x8w-8jj5-q52h_wide.fpx",
    ):
        with Image.open(img_path) as im:
            with pytest.raises(OSError, match="broken data stream"):
                im.load()
