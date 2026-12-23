from __future__ import annotations

import sys

import pytest

from PIL import Image

from .helper import hopper

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

original = hopper().resize((32, 32)).convert("I")


def verify(im1: Image.Image) -> None:
    im2 = original.copy()
    assert im1.size == im2.size
    pix1 = im1.load()
    pix2 = im2.load()
    assert pix1 is not None
    assert pix2 is not None
    for y in range(im1.size[1]):
        for x in range(im1.size[0]):
            xy = x, y
            p1 = pix1[xy]
            p2 = pix2[xy]
            assert (
                p1 == p2
            ), f"got {repr(p1)} from mode {im1.mode} at {xy}, expected {repr(p2)}"


@pytest.mark.parametrize("mode", ("L", "I;16", "I;16B", "I;16L", "I"))
def test_basic(tmp_path: Path, mode: str) -> None:
    # PIL 1.1 has limited support for 16-bit image data.  Check that
    # create/copy/transform and save works as expected.

    im_in = original.convert(mode)
    verify(im_in)

    w, h = im_in.size

    im_out = im_in.copy()
    verify(im_out)  # copy

    im_out = im_in.transform((w, h), Image.Transform.EXTENT, (0, 0, w, h))
    verify(im_out)  # transform

    filename = tmp_path / "temp.tiff"
    im_in.save(filename)

    with Image.open(filename) as im_out:
        verify(im_in)
        verify(im_out)

    im_out = im_in.crop((0, 0, w, h))
    verify(im_out)

    im_out = Image.new(mode, (w, h), None)
    im_out.paste(im_in.crop((0, 0, w // 2, h)), (0, 0))
    im_out.paste(im_in.crop((w // 2, 0, w, h)), (w // 2, 0))

    verify(im_in)
    verify(im_out)

    im_in = Image.new(mode, (1, 1), 1)
    assert im_in.getpixel((0, 0)) == 1

    im_in.putpixel((0, 0), 2)
    assert im_in.getpixel((0, 0)) == 2

    if mode == "L":
        maximum = 255
    else:
        maximum = 32767

    im_in = Image.new(mode, (1, 1), 256)
    assert im_in.getpixel((0, 0)) == min(256, maximum)

    im_in.putpixel((0, 0), 512)
    assert im_in.getpixel((0, 0)) == min(512, maximum)


def test_tobytes() -> None:
    def tobytes(mode: str) -> bytes:
        return Image.new(mode, (1, 1), 1).tobytes()

    order = 1 if Image._ENDIAN == "<" else -1

    assert tobytes("L") == b"\x01"
    assert tobytes("I;16") == b"\x01\x00"
    assert tobytes("I;16B") == b"\x00\x01"
    assert tobytes("I") == b"\x01\x00\x00\x00"[::order]


@pytest.mark.parametrize("mode", ("I;16", "I;16L", "I;16B", "I;16N"))
def test_native_storage(mode: str) -> None:
    im = Image.new(mode, (1, 1), 0xABCD)
    native = Image.fromarrow(im, "I;16N", im.size)
    assert native.getpixel((0, 0)) == 0xABCD


@pytest.mark.parametrize("mode", ("I;16", "I;16L", "I;16B", "I;16N"))
@pytest.mark.parametrize(
    "rawmode, data",
    (
        ("I;16", b"\xcd\xab"),
        ("I;16L", b"\xcd\xab"),
        ("I;16B", b"\xab\xcd"),
        ("I;16N", (0xABCD).to_bytes(2, sys.byteorder)),
    ),
)
def test_rawmode(mode: str, rawmode: str, data: bytes) -> None:
    decoded = Image.frombytes(mode, (1, 1), data, "raw", rawmode)
    im = Image.frombuffer(mode, (1, 1), data, "raw", rawmode, 0, 1)
    assert decoded.mode == im.mode == mode
    assert decoded.getpixel((0, 0)) == im.getpixel((0, 0)) == 0xABCD
    assert decoded.tobytes("raw", rawmode) == data


def test_frombytes_in_place() -> None:
    mode, rawmode = (
        ("I;16", "I;16B") if sys.byteorder == "little" else ("I;16B", "I;16")
    )
    data = bytearray(b"\x01\x02\x03\x04")
    im = Image.frombuffer(mode, (2, 1), data)
    im.frombytes(data, "raw", rawmode)
    assert im.tobytes() == b"\x02\x01\x04\x03"


def test_convert() -> None:
    im = original.copy()

    for mode in ("I;16", "I;16B", "I;16N"):
        verify(im.convert(mode))
        verify(im.convert(mode).convert("L"))
        verify(im.convert(mode).convert("I"))


@pytest.mark.parametrize("mode", ("I;16", "I;16L", "I;16B", "I;16N"))
@pytest.mark.parametrize("target_mode", ("I;16", "I;16L", "I;16B", "I;16N"))
def test_convert_i16(mode: str, target_mode: str) -> None:
    im = Image.new(mode, (1, 1), 4660)
    converted = im.convert(target_mode)
    assert converted.mode == target_mode
    assert converted.getpixel((0, 0)) == 4660


@pytest.mark.parametrize("mode", ("I;16", "I;16L", "I;16B", "I;16N"))
def test_convert_i16_f(mode: str) -> None:
    im = Image.new(mode, (1, 1), 4660)
    assert im.convert("I").getpixel((0, 0)) == 4660
    assert im.convert("F").getpixel((0, 0)) == 4660.0

    im = Image.new("I", (1, 1), 4660)
    assert im.convert(mode).getpixel((0, 0)) == 4660


@pytest.mark.parametrize("mode", ("I;16", "I;16L", "I;16B", "I;16N"))
@pytest.mark.parametrize("value", (-1, 4660.4, 65535, 70000))
def test_convert_f_i16(mode: str, value: float) -> None:
    im = Image.new("F", (1, 1), value)
    assert im.convert(mode).getpixel((0, 0)) == min(max(0, int(value)), 65535)
