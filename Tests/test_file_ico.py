from __future__ import annotations

import io
import os

import pytest

from PIL import IcoImagePlugin, Image, ImageDraw, ImageFile

from .helper import (
    assert_image_equal,
    assert_image_equal_tofile,
    assert_image_similar,
    hopper,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

TEST_ICO_FILE = "Tests/images/hopper.ico"


def test_sanity() -> None:
    with Image.open(TEST_ICO_FILE) as im:
        im.load()
    assert im.mode == "RGBA"
    assert im.size == (16, 16)
    assert im.format == "ICO"
    assert im.get_format_mimetype() == "image/x-icon"


def test_load() -> None:
    with Image.open(TEST_ICO_FILE) as im:
        px = im.load()
        assert px is not None
        assert px[0, 0] == (1, 1, 9, 255)


def test_mask() -> None:
    with Image.open("Tests/images/hopper_mask.ico") as im:
        assert_image_equal_tofile(im, "Tests/images/hopper_mask.png")


def test_incorrect_directory_bit_count() -> None:
    # 24-bit bitmap with a 32-bit directory entry, made on macOS
    # sips -s format ico hopper.png --out hopper_sips.ico
    with Image.open("Tests/images/hopper_sips.ico") as im:
        assert_image_similar(im, hopper("RGBA"), 5)


def test_black_and_white() -> None:
    with Image.open("Tests/images/black_and_white.ico") as im:
        assert im.mode == "RGBA"
        assert im.size == (16, 16)


def test_palette(tmp_path: Path) -> None:
    temp_file = tmp_path / "temp.ico"

    im = Image.new("P", (16, 16))
    im.save(temp_file)

    with Image.open(temp_file) as reloaded:
        assert reloaded.mode == "P"
        assert reloaded.palette is not None


def test_palette_transparency(tmp_path: Path) -> None:
    temp_file = tmp_path / "temp.ico"

    im = Image.new("P", (32, 32))
    im2 = Image.new("P", (16, 16))
    im2.info["transparency"] = 0
    im.save(temp_file, sizes=[(16, 16), (32, 32)], append_images=[im2])

    with Image.open(temp_file) as reloaded:
        assert isinstance(reloaded, IcoImagePlugin.IcoImageFile)
        assert reloaded.size == (32, 32)
        assert "transparency" not in reloaded.info

        reloaded.size = (16, 16)
        reloaded.load()
        assert reloaded.info["transparency"] == 0

        reloaded.size = (32, 32)
        assert reloaded._im is None
        reloaded.load()
        assert "transparency" not in reloaded.info


def test_invalid_file() -> None:
    with open("Tests/images/flower.jpg", "rb") as fp:
        with pytest.raises(SyntaxError):
            IcoImagePlugin.IcoImageFile(fp)


def test_save_to_bytes() -> None:
    output = io.BytesIO()
    im = hopper()
    im.save(output, "ico", sizes=[(32, 32), (64, 64)])

    # The default image
    output.seek(0)
    with Image.open(output) as reloaded:
        assert reloaded.info["sizes"] == {(32, 32), (64, 64)}

        assert im.mode == reloaded.mode
        assert (64, 64) == reloaded.size
        assert reloaded.format == "ICO"
        assert_image_equal(
            reloaded, hopper().resize((64, 64), Image.Resampling.LANCZOS)
        )

    # The other one
    output.seek(0)
    with Image.open(output) as reloaded:
        assert isinstance(reloaded, IcoImagePlugin.IcoImageFile)
        reloaded.size = (32, 32)

        assert im.mode == reloaded.mode
        assert (32, 32) == reloaded.size
        assert reloaded.format == "ICO"
        assert_image_equal(
            reloaded, hopper().resize((32, 32), Image.Resampling.LANCZOS)
        )


def test_getpixel(tmp_path: Path) -> None:
    temp_file = tmp_path / "temp.ico"

    im = hopper()
    im.save(temp_file, "ico", sizes=[(32, 32), (64, 64)])

    with Image.open(temp_file) as reloaded:
        assert isinstance(reloaded, IcoImagePlugin.IcoImageFile)
        reloaded.load()
        reloaded.size = (32, 32)

        assert reloaded.load() is not None
        assert reloaded.getpixel((0, 0)) == (18, 20, 62)


def test_no_duplicates(tmp_path: Path) -> None:
    temp_file = tmp_path / "temp.ico"
    temp_file2 = tmp_path / "temp2.ico"

    im = hopper()
    sizes = [(32, 32), (64, 64)]
    im.save(temp_file, "ico", sizes=sizes)

    sizes.append(sizes[-1])
    im.save(temp_file2, "ico", sizes=sizes)

    assert os.path.getsize(temp_file) == os.path.getsize(temp_file2)


def test_different_bit_depths(tmp_path: Path) -> None:
    temp_file = tmp_path / "temp.ico"
    temp_file2 = tmp_path / "temp2.ico"

    im = hopper()
    im.save(temp_file, "ico", bitmap_format="bmp", sizes=[(128, 128)])

    hopper("1").save(
        temp_file2,
        "ico",
        bitmap_format="bmp",
        sizes=[(128, 128)],
        append_images=[im],
    )

    assert os.path.getsize(temp_file) != os.path.getsize(temp_file2)

    # Test that only matching sizes of different bit depths are saved
    temp_file3 = tmp_path / "temp3.ico"
    temp_file4 = tmp_path / "temp4.ico"

    im.save(temp_file3, "ico", bitmap_format="bmp", sizes=[(128, 128)])
    im.save(
        temp_file4,
        "ico",
        bitmap_format="bmp",
        sizes=[(128, 128)],
        append_images=[Image.new("P", (64, 64))],
    )

    assert os.path.getsize(temp_file3) == os.path.getsize(temp_file4)


@pytest.mark.parametrize("mode", ("1", "L", "P", "RGB", "RGBA"))
def test_save_to_bytes_bmp(mode: str) -> None:
    output = io.BytesIO()
    im = hopper(mode)
    im.save(output, "ico", bitmap_format="bmp", sizes=[(32, 32), (64, 64)])

    # The default image
    output.seek(0)
    with Image.open(output) as reloaded:
        assert reloaded.info["sizes"] == {(32, 32), (64, 64)}

        assert "RGBA" == reloaded.mode
        assert (64, 64) == reloaded.size
        assert reloaded.format == "ICO"
        im = hopper(mode).resize((64, 64), Image.Resampling.LANCZOS).convert("RGBA")
        assert_image_equal(reloaded, im)

    # The other one
    output.seek(0)
    with Image.open(output) as reloaded:
        assert isinstance(reloaded, IcoImagePlugin.IcoImageFile)
        reloaded.size = (32, 32)

        assert "RGBA" == reloaded.mode
        assert (32, 32) == reloaded.size
        assert reloaded.format == "ICO"
        im = hopper(mode).resize((32, 32), Image.Resampling.LANCZOS).convert("RGBA")
        assert_image_equal(reloaded, im)


@pytest.mark.parametrize("mode", ("1", "L", "P", "RGB"))
def test_save_bmp_mask(mode: str) -> None:
    output = io.BytesIO()
    im = Image.new(mode, (16, 16), 1)
    im.save(output, "ico", bitmap_format="bmp", sizes=[(16, 16)])

    output.seek(0)
    with Image.open(output) as reloaded:
        assert reloaded.getchannel("A").getextrema() == (255, 255)


def test_incorrect_size() -> None:
    with Image.open(TEST_ICO_FILE) as im:
        assert isinstance(im, IcoImagePlugin.IcoImageFile)
        with pytest.raises(ValueError):
            im.size = (1, 1)


def test_save_1x2(tmp_path: Path) -> None:
    im = Image.new("1", (1, 2))
    outfile = tmp_path / "temp.ico"
    im.save(outfile)

    with Image.open(outfile) as reloaded:
        assert_image_equal(im, reloaded)


def test_save_256x256(tmp_path: Path) -> None:
    """Issue #2264 https://github.com/python-pillow/Pillow/issues/2264"""
    # Arrange
    with Image.open("Tests/images/hopper_256x256.ico") as im:
        outfile = tmp_path / "temp_saved_hopper_256x256.ico"

        # Act
        im.save(outfile)
    with Image.open(outfile) as reloaded:
        # Assert
        assert reloaded.size == (256, 256)


def test_only_save_relevant_sizes(tmp_path: Path) -> None:
    """Issue #2266 https://github.com/python-pillow/Pillow/issues/2266
    Should save in 16x16, 24x24, 32x32, 48x48 sizes
    and not in 16x16, 24x24, 32x32, 48x48, 48x48, 48x48, 48x48 sizes
    """
    # Arrange
    with Image.open("Tests/images/python.ico") as im:  # 16x16, 32x32, 48x48
        outfile = tmp_path / "temp_saved_python.ico"
        # Act
        im.save(outfile)

    with Image.open(outfile) as reloaded:
        # Assert
        assert reloaded.info["sizes"] == {(16, 16), (24, 24), (32, 32), (48, 48)}

    im2 = Image.new("1", (1, 1))
    outfile = tmp_path / "temp.ico"
    with pytest.raises(ValueError, match="All sizes too large for image"):
        im2.save(outfile, sizes=[(2, 2)])


def test_save_append_images(tmp_path: Path) -> None:
    # append_images should be used for scaled down versions of the image
    im = hopper("RGBA")
    provided_im = Image.new("RGBA", (32, 32), (255, 0, 0))
    outfile = tmp_path / "temp_saved_multi_icon.ico"
    im.save(outfile, sizes=[(32, 32), (128, 128)], append_images=[provided_im])

    with Image.open(outfile) as reread:
        assert isinstance(reread, IcoImagePlugin.IcoImageFile)
        assert_image_equal(reread, hopper("RGBA"))

        reread.size = (32, 32)
        assert_image_equal(reread, provided_im)


def test_save_append_images_source(tmp_path: Path) -> None:
    # If no image is exactly matches a size,
    # then scale down from the smallest provided image that still covers it
    im = hopper()
    larger = Image.new("RGB", (32, 32), (255, 0, 0))
    largest = Image.new("RGB", (64, 64))

    outfile = tmp_path / "temp.ico"
    im.save(outfile, sizes=[(16, 16)], append_images=[larger, largest])

    with Image.open(outfile) as reloaded:
        assert isinstance(reloaded, IcoImagePlugin.IcoImageFile)
        reloaded.size = (16, 16)
        assert_image_equal(reloaded, larger.resize((16, 16)))

    # If no appended image covers the size, then use the original image
    im.save(outfile, sizes=[(16, 16)], append_images=[Image.new("L", (8, 8))])

    with Image.open(outfile) as reloaded:
        assert isinstance(reloaded, IcoImagePlugin.IcoImageFile)
        reloaded.size = (16, 16)
        assert_image_similar(reloaded, im.resize((16, 16)), 9)


def test_save_append_images_larger_than_image(tmp_path: Path) -> None:
    im = Image.new("RGBA", (16, 16), (255, 0, 0, 255))
    larger = Image.new("RGBA", (32, 32), (0, 255, 0, 255))

    outfile = tmp_path / "temp.ico"
    im.save(outfile, sizes=[(16, 16), (32, 32)], append_images=[larger])

    with Image.open(outfile) as reloaded:
        assert isinstance(reloaded, IcoImagePlugin.IcoImageFile)
        assert reloaded.info["sizes"] == {(16, 16), (32, 32)}

        reloaded.size = (32, 32)
        assert_image_equal(reloaded, larger)


def test_save_append_images_default_sizes(tmp_path: Path) -> None:
    im = Image.new("RGBA", (16, 16), (255, 0, 0, 255))
    larger = Image.new("RGBA", (32, 32), (0, 255, 0, 255))

    outfile = tmp_path / "temp.ico"
    im.save(outfile, append_images=[larger])

    with Image.open(outfile) as reloaded:
        assert reloaded.info["sizes"] == {(16, 16), (24, 24), (32, 32)}


def test_save_append_images_default_sizes_small(tmp_path: Path) -> None:
    im = Image.new("RGBA", (8, 8), (255, 0, 0, 255))
    larger = Image.new("RGBA", (12, 12), (0, 255, 0, 255))

    outfile = tmp_path / "temp.ico"
    im.save(outfile, append_images=[larger])

    with Image.open(outfile) as reloaded:
        assert reloaded.info["sizes"] == {(8, 8), (12, 12)}


def test_save_append_images_non_square_coverage(tmp_path: Path) -> None:
    # Neither image covers (32, 32) on its own, even though together
    # they cover its width and height separately
    im = Image.new("RGBA", (64, 16), (255, 0, 0, 255))
    appended = Image.new("RGBA", (16, 64), (0, 255, 0, 255))

    outfile = tmp_path / "temp.ico"
    with pytest.raises(ValueError, match="All sizes too large for image"):
        im.save(outfile, sizes=[(32, 32)], append_images=[appended])


def test_unexpected_size() -> None:
    with open("Tests/images/python.ico", "rb") as fp:
        data = bytearray(fp.read())
    # Change the width of the image within
    data[58:60] = b"\xff\xff"
    with Image.open(io.BytesIO(data)) as im:
        assert isinstance(im, IcoImagePlugin.IcoImageFile)
        assert im.info["sizes"] == {(32, 32), (48, 48), (16, 16)}
        with pytest.warns(UserWarning, match="Image was not the expected size"):
            im.size = (16, 16)
        assert im.info["sizes"] == {(32, 32), (48, 48), (65535, 16)}


def test_draw_reloaded(tmp_path: Path) -> None:
    with Image.open(TEST_ICO_FILE) as im:
        outfile = tmp_path / "temp_saved_hopper_draw.ico"

        draw = ImageDraw.Draw(im)
        draw.line((0, 0, *im.size), "#f00")
        im.save(outfile)

    with Image.open(outfile) as im:
        assert_image_equal_tofile(im, "Tests/images/hopper_draw.ico")


def test_truncated_mask(monkeypatch: pytest.MonkeyPatch) -> None:
    # 1 bpp
    with open("Tests/images/hopper_mask.ico", "rb") as fp:
        data = fp.read()

    monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)
    data = data[:-3]

    with Image.open(io.BytesIO(data)) as im:
        assert im.mode == "1"

    # 32 bpp
    output = io.BytesIO()
    expected = hopper("RGBA")
    expected.save(output, "ico", bitmap_format="bmp")

    data = output.getvalue()[:-1]

    with Image.open(io.BytesIO(data)) as im:
        assert im.mode == "RGB"

    # Mask that isn't truncated
    expected = Image.new("RGBA", (16, 16), (255, 0, 0, 128))
    output = io.BytesIO()
    expected.save(output, "ico", bitmap_format="bmp")

    monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)
    with Image.open(output) as im:
        assert_image_equal(im, expected)
