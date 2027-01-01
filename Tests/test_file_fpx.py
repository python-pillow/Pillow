from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest

from PIL import Image

from .helper import assert_image_equal_tofile

FpxImagePlugin = pytest.importorskip(
    "PIL.FpxImagePlugin", reason="olefile not installed"
)
pytestmark = pytest.mark.filterwarnings("ignore:FPX image format:DeprecationWarning")


def test_sanity() -> None:
    with pytest.warns(DeprecationWarning, match="FPX image format"):
        im = Image.open("Tests/images/input_bw_one_band.fpx")
    with im:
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


def test_jpeg_colorspace_rgb() -> None:
    with BytesIO() as out:
        Image.new("YCbCr", (64, 64), (200, 40, 40)).save(out, "JPEG")
        rgb = Image.frombytes("RGB", (64, 64), out.getvalue(), "jpeg", "RGB", "RGB")
    assert rgb.getpixel((0, 0)) == (200, 40, 40)


def test_jpeg_colorspace_ycck() -> None:
    with BytesIO() as out:
        Image.new("CMYK", (64, 64), (255, 127, 127, 0)).save(out, "JPEG")
        cmyk = Image.frombytes(
            "CMYK", (64, 64), out.getvalue(), "jpeg", "CMYK", "YCbCrK"
        )
    assert cmyk.getpixel((0, 0)) == (255, 255, 255, 255)


def test_invalid_file() -> None:
    # Test an invalid OLE file
    invalid_file = "Tests/images/flower.jpg"
    with pytest.raises(SyntaxError):
        FpxImagePlugin.FpxImageFile(invalid_file)

    # Test a valid OLE file, but not an FPX file
    ole_file = "Tests/images/test-ole-file.doc"
    with pytest.raises(SyntaxError):
        FpxImagePlugin.FpxImageFile(ole_file)


@pytest.mark.parametrize("offset", (3216, 3224))
def test_invalid_size_type(offset: int) -> None:
    with open("Tests/images/input_bw_one_band.fpx", "rb") as f:
        data = bytearray(f.read())
    data[offset : offset + 4] = b"\x04\x00\x00\x00"
    b = BytesIO(data)
    with pytest.raises(ValueError, match="Invalid dimensions"):
        Image.open(b)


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


def test_jpeg_tables(monkeypatch: pytest.MonkeyPatch) -> None:
    def _patch_jpeg_tables(tables: bytes) -> None:
        import olefile

        getproperties = olefile.OleFileIO.getproperties

        def patched_getproperties(*args: Any, **kwargs: Any) -> dict[int, Any]:
            prop = getproperties(*args, **kwargs)
            prop[0x3010001] = tables
            return prop

        monkeypatch.setattr(olefile.OleFileIO, "getproperties", patched_getproperties)

    for tables in (
        b"non-0xFF junk",
        b"\xff",  # Truncated
        b"\xff\xd8",  # SOI
    ):
        _patch_jpeg_tables(tables)
        with Image.open("Tests/images/input_bw_one_band.fpx"):
            pass

    _patch_jpeg_tables(b"\xff\x00")  # Not allowed marker
    with pytest.raises(ValueError, match="Only SOI, DQT, DHT and EOI markers allowed"):
        Image.open("Tests/images/input_bw_one_band.fpx")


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
