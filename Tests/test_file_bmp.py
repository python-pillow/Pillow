from __future__ import annotations

import io

import pytest

from PIL import BmpImagePlugin, Image, _binary
from PIL._binary import o16le as o16
from PIL._binary import o32le as o32

from .helper import (
    assert_image_equal,
    assert_image_equal_tofile,
    assert_image_similar_tofile,
    hopper,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("mode", ("1", "L", "P", "RGB", "RGBA"))
def test_sanity(mode: str, tmp_path: Path) -> None:
    outfile = tmp_path / "temp.bmp"

    im = hopper(mode)
    im.save(outfile)

    with Image.open(outfile) as reloaded:
        assert reloaded.format == "BMP"
        assert reloaded.get_format_mimetype() == "image/bmp"
        assert_image_equal(im, reloaded)


def test_invalid_file() -> None:
    with open("Tests/images/flower.jpg", "rb") as fp:
        with pytest.raises(SyntaxError):
            BmpImagePlugin.BmpImageFile(fp)


def test_fallback_if_mmap_errors() -> None:
    # This image has been truncated,
    # so that the buffer is not large enough when using mmap
    with Image.open("Tests/images/mmap_error.bmp") as im:
        assert_image_equal_tofile(im, "Tests/images/bmp/g/pal8.bmp")


def test_large_palette() -> None:
    with open("Tests/images/hopper_rle8.bmp", "rb") as fp:
        data = bytearray(fp.read())
    data[46:50] = o32(257)

    b = io.BytesIO(data)
    with pytest.raises(OSError, match=r"Unsupported BMP Palette size \(257\)"):
        Image.open(b)


def test_save_to_bytes() -> None:
    output = io.BytesIO()
    im = hopper()
    im.save(output, "BMP")

    output.seek(0)
    with Image.open(output) as reloaded:
        assert im.mode == reloaded.mode
        assert im.size == reloaded.size
        assert reloaded.format == "BMP"


def test_small_palette(tmp_path: Path) -> None:
    im = Image.new("P", (1, 1))
    colors = [0, 0, 0, 125, 125, 125, 255, 255, 255]
    im.putpalette(colors)

    out = tmp_path / "temp.bmp"
    im.save(out)

    with Image.open(out) as reloaded:
        assert reloaded.getpalette() == colors


def test_empty_palette(tmp_path: Path) -> None:
    im = Image.new("P", (8, 8))

    out = tmp_path / "temp.bmp"
    im.save(out)

    with Image.open(out) as reloaded:
        assert_image_equal(im.convert("1"), reloaded)


def test_save_too_large(tmp_path: Path) -> None:
    outfile = tmp_path / "temp.bmp"
    with Image.new("RGB", (1, 1)) as im:
        im._size = (37838, 37838)
        with pytest.raises(ValueError):
            im.save(outfile)


def test_dpi() -> None:
    dpi = (72, 72)

    output = io.BytesIO()
    with hopper() as im:
        im.save(output, "BMP", dpi=dpi)

    output.seek(0)
    with Image.open(output) as reloaded:
        assert reloaded.info["dpi"] == (72.008961115161, 72.008961115161)

    with Image.open("Tests/images/hopper_rle8_grayscale.bmp") as im:
        assert "dpi" not in im.info


def test_save_bmp_with_dpi(tmp_path: Path) -> None:
    # Test for #1301
    # Arrange
    outfile = tmp_path / "temp.jpg"
    with Image.open("Tests/images/hopper.bmp") as im:
        assert im.info["dpi"] == (95.98654816726399, 95.98654816726399)

        # Act
        im.save(outfile, "JPEG", dpi=im.info["dpi"])

        # Assert
        with Image.open(outfile) as reloaded:
            reloaded.load()
            assert reloaded.info["dpi"] == (96, 96)
            assert reloaded.size == im.size
            assert reloaded.format == "JPEG"


def test_save_float_dpi(tmp_path: Path) -> None:
    outfile = tmp_path / "temp.bmp"
    with Image.open("Tests/images/hopper.bmp") as im:
        im.save(outfile, dpi=(72.21216100543306, 72.21216100543306))
        with Image.open(outfile) as reloaded:
            assert reloaded.info["dpi"] == (72.21216100543306, 72.21216100543306)


def test_load_dib() -> None:
    # test for #1293, ImageGrab returning Unsupported Bitfields Format
    with Image.open("Tests/images/clipboard.dib") as im:
        assert im.format == "DIB"
        assert im.get_format_mimetype() == "image/bmp"

        assert_image_equal_tofile(im, "Tests/images/clipboard_target.png")


@pytest.mark.parametrize(
    "header_size, path",
    (
        (12, "g/pal8os2.bmp"),
        (40, "g/pal1.bmp"),
        (52, "q/rgb32h52.bmp"),
        (56, "q/rgba32h56.bmp"),
        (64, "q/pal8os2v2.bmp"),
        (108, "g/pal8v4.bmp"),
        (124, "g/pal8v5.bmp"),
    ),
)
def test_dib_header_size(header_size: int, path: str) -> None:
    image_path = "Tests/images/bmp/" + path
    with open(image_path, "rb") as fp:
        data = fp.read()[14:]
    assert _binary.i32le(data) == header_size

    dib = io.BytesIO(data)
    with Image.open(dib) as im:
        im.load()


def test_save_dib(tmp_path: Path) -> None:
    outfile = tmp_path / "temp.dib"

    with Image.open("Tests/images/clipboard.dib") as im:
        im.save(outfile)

        with Image.open(outfile) as reloaded:
            assert reloaded.format == "DIB"
            assert reloaded.get_format_mimetype() == "image/bmp"
            assert_image_equal(im, reloaded)


def test_rgba_bitfields() -> None:
    # This test image has been manually hexedited
    # to change the bitfield compression in the header from XBGR to RGBA
    with Image.open("Tests/images/rgb32bf-rgba.bmp") as im:
        # So before the comparing the image, swap the channels
        b, g, r = im.split()[1:]
        im_rgb = Image.merge("RGB", (r, g, b))

    assert_image_equal_tofile(im_rgb, "Tests/images/bmp/q/rgb32bf-xbgr.bmp")

    # This test image has been manually hexedited
    # to change the bitfield compression in the header from XBGR to ABGR
    with Image.open("Tests/images/rgb32bf-abgr.bmp") as im:
        assert_image_equal_tofile(
            im.convert("RGB"), "Tests/images/bmp/q/rgb32bf-xbgr.bmp"
        )


def test_rle8() -> None:
    with Image.open("Tests/images/hopper_rle8.bmp") as im:
        assert_image_similar_tofile(im.convert("RGB"), "Tests/images/hopper.bmp", 12)

    with Image.open("Tests/images/hopper_rle8_grayscale.bmp") as im:
        assert_image_equal_tofile(im, "Tests/images/bw_gradient.png")

    # This test image has been manually hexedited
    # to have rows with too much data
    with Image.open("Tests/images/hopper_rle8_row_overflow.bmp") as im:
        assert_image_similar_tofile(im.convert("RGB"), "Tests/images/hopper.bmp", 12)

    # Signal end of bitmap before the image is finished
    with open("Tests/images/bmp/g/pal8rle.bmp", "rb") as fp:
        data = fp.read(1063) + b"\x01"
    with Image.open(io.BytesIO(data)) as im:
        with pytest.raises(ValueError):
            im.load()


def test_rle4() -> None:
    with Image.open("Tests/images/bmp/g/pal4rle.bmp") as im:
        with Image.open("Tests/images/bmp/g/pal4.bmp") as im2:
            assert_image_equal(im.convert("RGB"), im2.convert("RGB"))


def encode_rle4(width: int, palette: bytes, rle: bytes, gap: int = 0) -> io.BytesIO:
    header = (
        o32(40)  # header size
        + o32(width)  # width
        + o32(1)  # height
        + o16(1)  # planes
        + o16(4)  # bits per pixel
        + o32(2)  # BI_RLE4 compression
        + o32(len(rle))  # image size
        + o32(0) * 2  # pixels per meter
        + o32(len(palette) // 4)  # used colors
        + o32(0)  # important colors
    )
    offset = 14 + len(header) + len(palette) + gap
    return io.BytesIO(
        b"BM"
        + o32(offset + len(rle))  # file size
        + o32(0)  # reserved
        + o32(offset)  # data offset
        + header
        + palette
        + bytes(gap)
        + rle
    )


def encode_rle8(width: int, palette: bytes, rle: bytes, gap: int = 0) -> io.BytesIO:
    header = (
        o32(40)  # header size
        + o32(width)  # width
        + o32(1)  # height
        + o16(1)  # planes
        + o16(8)  # bits per pixel
        + o32(1)  # BI_RLE8 compression
        + o32(len(rle))  # image size
        + o32(0) * 2  # pixels per meter
        + o32(len(palette) // 4)  # used colors
        + o32(0)  # important colors
    )
    offset = 14 + len(header) + len(palette) + gap
    return io.BytesIO(
        b"BM"
        + o32(offset + len(rle))  # file size
        + o32(0)  # reserved
        + o32(offset)  # data offset
        + header
        + palette
        + bytes(gap)
        + rle
    )


def test_rle4_black() -> None:
    rle = (
        b"\x00\x03"  # absolute mode, 3 pixels
        b"\x00"  # nibbles 0 and 0
        b"\x00\x01"  # end of bitmap
    )
    b = encode_rle4(2, b"\x00" * 4, rle)

    with Image.open(b) as im:
        assert im.mode == "1"
        assert [im.getpixel((x, 0)) for x in range(im.width)] == [0, 0]


def test_rle4_absolute_odd() -> None:
    # An RLE4 absolute run with an odd number of pixels is packed into
    # ceil(count / 2) bytes, the final nibble being padding. Build a 3x1
    # image whose single row is one absolute run of 3 pixels (indices 1, 2, 3).
    palette = b"\x01" * 4
    rle = (
        b"\x00\x03"  # absolute mode, 3 pixels
        b"\x12\x30"  # nibbles 1, 2, 3 and a padding nibble
        b"\x00\x01"  # end of bitmap
    )
    b = encode_rle4(3, palette, rle)

    with Image.open(b) as im:
        assert [im.getpixel((x, 0)) for x in range(im.width)] == [1, 2, 3]


@pytest.mark.parametrize("gap", (0, 1))
def test_rle4_absolute_word_align(gap: int) -> None:
    # Absolute-mode padding is based on the run's byte count, not the file
    # position. A 3-pixel RLE4 absolute run is 2 bytes (already word-aligned),
    # so an odd data offset must not consume the next command as a pad byte.
    palette = b"".join(bytes([i]) * 4 for i in range(4))
    rle = (
        b"\x00\x03"  # absolute mode, 3 pixels
        b"\x12\x30"  # nibbles 1, 2, 3 and a padding nibble
        b"\x02\x22"  # encoded 2 of color 2
        b"\x00\x01"  # end of bitmap
    )
    b = encode_rle4(5, palette, rle, gap)

    with Image.open(b) as im:
        assert [im.getpixel((x, 0)) for x in range(im.width)] == [1, 2, 3, 2, 2]


@pytest.mark.parametrize("gap", (0, 1))
def test_rle8_absolute_word_align(gap: int) -> None:
    # Absolute-mode runs are padded to a 16-bit word boundary based on the
    # number of bytes in the run, not the file position. A pixel-data offset
    # that is odd (the header may skip unused bytes) must not change whether
    # the pad byte is skipped.
    palette = b"".join(bytes([i]) * 4 for i in range(4))
    rle = (
        b"\x00\x03"  # absolute mode, 3 pixels
        b"\x01\x02\x03"  # indices 1, 2, 3
        b"\x00"  # pad to word boundary
        b"\x02\x02"  # encoded 2 of color 2
        b"\x00\x01"  # end of bitmap
    )
    b = encode_rle8(5, palette, rle, gap)

    with Image.open(b) as im:
        assert [im.getpixel((x, 0)) for x in range(im.width)] == [1, 2, 3, 2, 2]


@pytest.mark.parametrize(
    "file_name,length",
    (
        # EOF immediately after the header
        ("Tests/images/hopper_rle8.bmp", 1078),
        # EOF during delta
        ("Tests/images/bmp/q/pal8rletrns.bmp", 3670),
        # EOF when reading data in absolute mode
        ("Tests/images/bmp/g/pal8rle.bmp", 1064),
    ),
)
def test_rle8_eof(file_name: str, length: int) -> None:
    with open(file_name, "rb") as fp:
        data = fp.read(length)
    with Image.open(io.BytesIO(data)) as im:
        with pytest.raises(ValueError):
            im.load()


def test_rle_delta() -> None:
    with Image.open("Tests/images/bmp/q/pal8rletrns.bmp") as im:
        assert_image_equal_tofile(im, "Tests/images/pal8rletrns.png")


def test_unsupported_bmp_bitfields_layout() -> None:
    fp = io.BytesIO(
        o32(40)  # header size
        + b"\x00" * 10
        + o16(1)  # bits
        + o32(3)  # BITFIELDS compression
        + b"\x00" * 32
    )
    with pytest.raises(OSError, match="Unsupported BMP bitfields layout"):
        Image.open(fp)


@pytest.mark.parametrize(
    "offset, path",
    (
        (26, "pal8os2.bmp"),
        (54, "pal8.bmp"),
    ),
)
def test_offset(offset: int, path: str) -> None:
    image_path = "Tests/images/bmp/g/" + path
    # Exclude the palette size from the pixel data offset
    with open(image_path, "rb") as fp:
        data = fp.read()
        data = data[:10] + o32(offset) + data[14:]
        with Image.open(io.BytesIO(data)) as im:
            assert_image_equal_tofile(im, image_path)


def test_use_raw_alpha(monkeypatch: pytest.MonkeyPatch) -> None:
    with Image.open("Tests/images/bmp/g/rgb32.bmp") as im:
        assert im.info["compression"] == BmpImagePlugin.BmpImageFile.COMPRESSIONS["RAW"]
        assert im.mode == "RGB"

    monkeypatch.setattr(BmpImagePlugin, "USE_RAW_ALPHA", True)
    with Image.open("Tests/images/bmp/g/rgb32.bmp") as im:
        assert im.mode == "RGBA"
