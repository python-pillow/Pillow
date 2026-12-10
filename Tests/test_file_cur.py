from __future__ import annotations

from io import BytesIO

import pytest

from PIL import CurImagePlugin, Image
from PIL._binary import o8
from PIL._binary import o16le as o16
from PIL._binary import o32le as o32

TEST_FILE = "Tests/images/deerstalker.cur"


def test_sanity() -> None:
    with Image.open(TEST_FILE) as im:
        assert im.size == (32, 32)
        assert isinstance(im, CurImagePlugin.CurImageFile)
        # Check some pixel colors to ensure image is loaded properly
        assert im.getpixel((10, 1)) == (0, 0, 0, 0)
        assert im.getpixel((11, 1)) == (253, 254, 254, 1)
        assert im.getpixel((16, 16)) == (84, 87, 86, 255)


@pytest.mark.parametrize(
    "sizes, expected",
    (
        ([(1, 1), (8, 8), (4, 4)], (8, 8)),
        ([(1, 1), (0, 0), (4, 4)], (256, 256)),
    ),
)
def test_largest_cursor(
    sizes: list[tuple[int, int]], expected: tuple[int, int]
) -> None:
    magic = b"\x00\x00\x02\x00"
    data = magic + o16(len(sizes))
    for i, (w, h) in enumerate(sizes):
        image_offset = 6 + len(sizes) * 16 + i * 12
        data += o8(w) + o8(h) + o8(0) * 10 + o32(image_offset)
    for size in sizes:
        if size == (0, 0):
            size = (256, 256)
        data += (
            o32(12)  # header size
            + o16(size[0])  # width
            + o16(size[1] * 2)  # height
            + o16(0)  # planes
            + o16(1)  # bits
        )
    with Image.open(BytesIO(data)) as im:
        assert im.size == expected


@pytest.mark.parametrize("mode", ("1", "L"))
def test_mask(mode: str) -> None:
    with Image.open("Tests/images/mask_" + mode + ".cur") as im:
        assert im.mode == "LA"

        for i, value in enumerate(
            [
                (0, 255),  # AND 0 XOR 0 is black
                (255, 255),  # AND 0 XOR 1 is white
                (0, 0),  # AND 1 XOR 0 is transparent
                (0, 0),  # AND 1 XOR 1 is transparent
            ]
        ):
            assert im.getpixel((0, i)) == value


def test_invalid_file() -> None:
    invalid_file = "Tests/images/flower.jpg"

    with pytest.raises(SyntaxError):
        CurImagePlugin.CurImageFile(invalid_file)

    no_cursors_file = "Tests/images/no_cursors.cur"

    cur = CurImagePlugin.CurImageFile(TEST_FILE)
    assert cur.fp is not None
    cur.fp.close()
    with open(no_cursors_file, "rb") as cur.fp:
        with pytest.raises(TypeError):
            cur._open()


def test_multi_entry_32bit_rgba() -> None:
    magic = b"\x00\x00\x02\x00"
    entries = [(1, 1), (2, 2)]
    # 40-byte BITMAPINFOHEADER + BGRA pixels + AND mask (4-byte aligned rows)
    bmp_blocks: list[bytes] = []
    for w, h in entries:
        header = (
            o32(40)  # header size
            + o32(w)  # width
            + o32(h * 2)  # height (XOR + AND)
            + o16(1)  # planes
            + o16(32)  # bits per pixel
            + o32(0)  # BI_RGB (RAW)
            + o32(0)  # image size
            + o32(0)  # x ppm
            + o32(0)  # y ppm
            + o32(0)  # colors used
            + o32(0)  # important colors
        )
        # Bottom-up BGRA pixels with distinct alpha values
        pixels = b"".join(bytes([10, 20, 30, 128]) for _ in range(w * h))
        and_mask = b"\x00" * (4 * h)
        bmp_blocks.append(header + pixels + and_mask)

    data = magic + o16(len(entries))
    offset = 6 + len(entries) * 16
    for (w, h), block in zip(entries, bmp_blocks):
        data += (
            o8(w) + o8(h) + o8(0) * 2 + o16(0) + o16(0) + o32(len(block)) + o32(offset)
        )
        offset += len(block)
    data += b"".join(bmp_blocks)

    with Image.open(BytesIO(data)) as im:
        assert im.size == (2, 2)
        assert im.mode == "RGBA"
        assert im.getpixel((0, 0)) == (30, 20, 10, 128)
