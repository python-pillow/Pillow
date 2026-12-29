from __future__ import annotations

import os
from io import BytesIO

import pytest

from PIL import Image, UnidentifiedImageError, _binary

from .helper import assert_image_equal, assert_image_equal_tofile, hopper

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

_TGA_DIR = os.path.join("Tests", "images", "tga")
_TGA_DIR_COMMON = os.path.join(_TGA_DIR, "common")


_ORIGIN_TO_ORIENTATION = {"tl": 1, "bl": -1}


@pytest.mark.parametrize(
    "size_mode",
    (
        ("1x1", "L"),
        ("200x32", "L"),
        ("200x32", "LA"),
        ("200x32", "P"),
        ("200x32", "RGB"),
        ("200x32", "RGBA"),
    ),
)
@pytest.mark.parametrize("origin", _ORIGIN_TO_ORIENTATION)
@pytest.mark.parametrize("rle", (True, False))
def test_sanity(
    size_mode: tuple[str, str], origin: str, rle: str, tmp_path: Path
) -> None:
    def roundtrip(original_im: Image.Image) -> None:
        out = tmp_path / "temp.tga"

        original_im.save(out, rle=rle)
        with Image.open(out) as saved_im:
            if rle:
                assert saved_im.info["compression"] == original_im.info["compression"]
            assert saved_im.info["orientation"] == original_im.info["orientation"]
            if mode == "P":
                assert saved_im.getpalette() == original_im.getpalette()

            assert_image_equal(saved_im, original_im)

    size, mode = size_mode
    png_path = os.path.join(_TGA_DIR_COMMON, size + "_" + mode.lower() + ".png")
    with Image.open(png_path) as reference_im:
        assert reference_im.mode == mode

        path_no_ext = os.path.splitext(png_path)[0]
        tga_path = "{}_{}_{}.tga".format(path_no_ext, origin, "rle" if rle else "raw")

        with Image.open(tga_path) as original_im:
            assert original_im.format == "TGA"
            assert original_im.get_format_mimetype() == "image/x-tga"
            if rle:
                assert original_im.info["compression"] == "tga_rle"
            assert original_im.info["orientation"] == _ORIGIN_TO_ORIENTATION[origin]
            if mode == "P":
                assert original_im.getpalette() == reference_im.getpalette()

            assert_image_equal(original_im, reference_im)

            roundtrip(original_im)


def test_palette_depth_8() -> None:
    with pytest.raises(UnidentifiedImageError):
        Image.open("Tests/images/p_8.tga")


def test_palette_depth_15() -> None:
    data = (
        b"\x00\x01\x01"  # uncompressed, color-mapped
        b"\x00\x00\x02\x00\x0f"  # two 15-bit entries
        b"\x00\x00\x00\x00\x02\x00\x01\x00\x08\x00"  # 2x1, 8-bit indices
        b"\x00\x7c\x1f\x80"  # red and blue, with the unused high bit set on blue
        b"\x00\x01"
    )
    with Image.open(BytesIO(data)) as im:
        assert im.convert("RGBA").get_flattened_data() == (
            (255, 0, 0, 255),
            (0, 0, 255, 255),
        )


def test_palette_depth_16(tmp_path: Path) -> None:
    with Image.open("Tests/images/p_16.tga") as im:
        assert im.palette is not None
        assert im.palette.mode == "RGBA"
        assert_image_equal_tofile(im.convert("RGBA"), "Tests/images/p_16.png")

        out = tmp_path / "temp.png"
        im.save(out)
        with Image.open(out) as reloaded:
            assert_image_equal_tofile(reloaded.convert("RGBA"), "Tests/images/p_16.png")


def test_truncated_colormap() -> None:
    # End header after id_len, before colormap
    with open("Tests/images/p_16.tga", "rb") as f:
        data = f.read(18 + 30)
    b = BytesIO(data)
    with pytest.raises(OSError, match="Truncated File Read"):
        Image.open(b)


def test_palette_depth_32(tmp_path: Path) -> None:
    im = Image.frombytes("L", (1, 2), bytes((0, 1)))
    data = [255, 0, 0, 255, 0, 0, 255, 0]
    im.putpalette(data, "RGBA")

    out = tmp_path / "temp.tga"
    im.save(out)

    with Image.open(out) as reloaded:
        assert reloaded.palette is not None
        assert reloaded.palette.mode == "RGBA"
        assert reloaded.getpalette(None) == data

        reloaded_rgba = reloaded.convert("RGBA")
    assert reloaded_rgba.getpixel((0, 0)) == (255, 0, 0, 255)
    assert reloaded_rgba.getpixel((0, 1)) == (0, 0, 255, 0)


@pytest.mark.parametrize("depth, entry_size", ((15, 2), (24, 3)))
def test_unused_colormap(depth: int, entry_size: int) -> None:
    im = hopper()
    with BytesIO() as b:
        im.save(b, "TGA")
        data = b.getvalue()

    data = (
        data[:1]
        + b"\x01"  # colormaptype
        + data[2:5]
        + _binary.o16le(2)  # size
        + bytes((depth,))
        + data[8:18]
        + b"\x00" * entry_size * 2
        + data[18:]
    )
    with Image.open(BytesIO(data)) as reloaded:
        assert_image_equal(im, reloaded)


def test_rgba_16() -> None:
    with Image.open("Tests/images/rgba16.tga") as im:
        assert im.mode == "RGBA"

        assert im.getpixel((0, 0)) == (172, 0, 255, 255)
        assert im.getpixel((1, 0)) == (0, 255, 82, 0)


def test_v2_no_alpha() -> None:
    test_file = "Tests/images/tga/common/200x32_rgba_tl_rle.tga"
    with open(test_file, "rb") as fp:
        data = fp.read()
        data += (
            b"\x00" * 495
            + _binary.o32le(len(data))
            + _binary.o32le(0)
            + b"TRUEVISION-XFILE.\x00"
        )
    with Image.open(BytesIO(data)) as im:
        with Image.open(test_file) as im2:
            r, g, b = im2.split()[:3]
        a = Image.new("L", im2.size, 255)
        expected = Image.merge("RGBA", (r, g, b, a))

        assert_image_equal(im, expected)


def test_rgba_smaller_than_footer(tmp_path: Path) -> None:
    im = Image.new("RGBA", (1, 1))
    b = BytesIO()
    im.save(b, "TGA")

    # Remove footer, leaving a file shorter than 26 bytes
    data = b.getvalue().split(b"\000" * 8 + b"TRUEVISION-XFILE." + b"\000")[0]
    assert len(data) < 26

    out = tmp_path / "temp.tga"
    with open(out, "wb") as fp:
        fp.write(data)

    with Image.open(out) as reloaded:
        assert_image_equal(im, reloaded)


def test_id_field() -> None:
    # tga file with id field
    test_file = "Tests/images/tga_id_field.tga"

    # Act
    with Image.open(test_file) as im:
        # Assert
        assert im.size == (100, 100)


def test_id_field_rle() -> None:
    # tga file with id field
    test_file = "Tests/images/rgb32rle.tga"

    # Act
    with Image.open(test_file) as im:
        # Assert
        assert im.size == (199, 199)


def test_cross_scan_line() -> None:
    with Image.open("Tests/images/cross_scan_line.tga") as im:
        assert_image_equal_tofile(im, "Tests/images/cross_scan_line.png")

    with Image.open("Tests/images/cross_scan_line_truncated.tga") as im:
        with pytest.raises(OSError):
            im.load()


def test_save(tmp_path: Path) -> None:
    test_file = "Tests/images/tga_id_field.tga"
    with Image.open(test_file) as im:
        out = tmp_path / "temp.tga"

        # Save
        im.save(out)
        with Image.open(out) as test_im:
            assert test_im.size == (100, 100)
            assert test_im.info["id_section"] == im.info["id_section"]

        # RGBA save
        im.convert("RGBA").save(out)
    with Image.open(out) as test_im:
        assert test_im.size == (100, 100)


def test_small_palette(tmp_path: Path) -> None:
    im = Image.new("P", (1, 1))
    colors = [0, 0, 0]
    im.putpalette(colors)

    out = tmp_path / "temp.tga"
    im.save(out)

    with Image.open(out) as reloaded:
        assert reloaded.getpalette() == colors


def test_missing_palette() -> None:
    with Image.open("Tests/images/dilation4.lut") as im:
        assert im.mode == "L"


def test_save_wrong_mode(tmp_path: Path) -> None:
    im = hopper("PA")
    out = tmp_path / "temp.tga"

    with pytest.raises(OSError, match="cannot write mode PA as TGA"):
        im.save(out)


def test_save_1_mode_rle(tmp_path: Path) -> None:
    im = Image.new("1", (1, 1))
    out = tmp_path / "temp.tga"

    with pytest.raises(
        OSError, match="cannot write mode 1 as TGA with run-length encoding"
    ):
        im.save(out, compression="tga_rle")

    with pytest.raises(
        OSError, match="cannot write mode 1 as TGA with run-length encoding"
    ):
        im.tobytes("tga_rle", "1")


def test_save_mapdepth() -> None:
    # This image has been manually hexedited from 200x32_p_bl_raw.tga
    # to include an origin
    test_file = "Tests/images/200x32_p_bl_raw_origin.tga"
    with Image.open(test_file) as im:
        assert_image_equal_tofile(im, "Tests/images/tga/common/200x32_p.png")


def test_save_id_section(tmp_path: Path) -> None:
    test_file = "Tests/images/rgb32rle.tga"
    with Image.open(test_file) as im:
        out = tmp_path / "temp.tga"

        # Check there is no id section
        im.save(out)
    with Image.open(out) as test_im:
        assert "id_section" not in test_im.info

    # Save with custom id section
    im.save(out, id_section=b"Test content")
    with Image.open(out) as test_im:
        assert test_im.info["id_section"] == b"Test content"

    # Save with custom id section greater than 255 characters
    id_section = b"Test content" * 25
    with pytest.warns(
        UserWarning, match="id_section has been trimmed to 255 characters"
    ):
        im.save(out, id_section=id_section)

    with Image.open(out) as test_im:
        assert test_im.info["id_section"] == id_section[:255]

    test_file = "Tests/images/tga_id_field.tga"
    with Image.open(test_file) as im:
        # Save with no id section
        im.save(out, id_section="")
    with Image.open(out) as test_im:
        assert "id_section" not in test_im.info


def test_save_orientation(tmp_path: Path) -> None:
    test_file = "Tests/images/rgb32rle.tga"
    out = tmp_path / "temp.tga"
    with Image.open(test_file) as im:
        assert im.info["orientation"] == -1

        im.save(out, orientation=1)
    with Image.open(out) as test_im:
        assert test_im.info["orientation"] == 1


def test_horizontal_orientations() -> None:
    # These images have been manually hexedited to have the relevant orientations
    with Image.open("Tests/images/rgb32rle_top_right.tga") as im:
        px = im.load()
        assert px is not None
        value = px[90, 90]
        assert isinstance(value, tuple)
        assert value[:3] == (0, 0, 0)

    with Image.open("Tests/images/rgb32rle_bottom_right.tga") as im:
        px = im.load()
        assert px is not None
        value = px[90, 90]
        assert isinstance(value, tuple)
        assert value[:3] == (0, 255, 0)


def test_save_rle(tmp_path: Path) -> None:
    test_file = "Tests/images/rgb32rle.tga"
    with Image.open(test_file) as im:
        assert im.info["compression"] == "tga_rle"

        out = tmp_path / "temp.tga"

        # Save
        im.save(out)
    with Image.open(out) as test_im:
        assert test_im.size == (199, 199)
        assert test_im.info["compression"] == "tga_rle"

    # Save without compression
    im.save(out, compression=None)
    with Image.open(out) as test_im:
        assert "compression" not in test_im.info

    # RGBA save
    im.convert("RGBA").save(out)
    with Image.open(out) as test_im:
        assert test_im.size == (199, 199)

    test_file = "Tests/images/tga_id_field.tga"
    with Image.open(test_file) as im:
        assert "compression" not in im.info

        # Save with compression
        im.save(out, compression="tga_rle")
    with Image.open(out) as test_im:
        assert test_im.info["compression"] == "tga_rle"


def test_save_l_transparency(tmp_path: Path) -> None:
    # There are 559 transparent pixels in la.tga.
    num_transparent = 559

    in_file = "Tests/images/la.tga"
    with Image.open(in_file) as im:
        assert im.mode == "LA"
        colors = im.getchannel("A").getcolors()
        assert colors is not None
        assert colors[0][0] == num_transparent

        out = tmp_path / "temp.tga"
        im.save(out)

    with Image.open(out) as test_im:
        assert test_im.mode == "LA"
        colors = test_im.getchannel("A").getcolors()
        assert colors is not None
        assert colors[0][0] == num_transparent

        assert_image_equal(im, test_im)
