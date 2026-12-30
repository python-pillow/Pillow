from __future__ import annotations

import pytest

from PIL import Image

from .helper import (
    assert_image,
    assert_image_equal,
    assert_image_similar,
    hopper,
    skip_unless_feature,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path


def test_sanity() -> None:
    def convert(im: Image.Image, mode: str) -> None:
        out = im.convert(mode)
        assert out.mode == mode
        assert out.size == im.size

    modes = (
        "1",
        "L",
        "LA",
        "P",
        "PA",
        "I",
        "F",
        "RGB",
        "RGBA",
        "RGBX",
        "CMYK",
        "YCbCr",
        "HSV",
    )

    for input_mode in modes:
        im = hopper(input_mode)
        for output_mode in modes:
            convert(im, output_mode)

        # Check 0
        im = Image.new(input_mode, (0, 0))
        for output_mode in modes:
            convert(im, output_mode)


def test_unsupported_conversion() -> None:
    im = hopper()
    with pytest.raises(ValueError, match="unrecognized image mode"):
        im.convert("INVALID")


def test_default() -> None:
    im = hopper("P")
    assert im.mode == "P"
    converted_im = im.convert()
    assert_image(converted_im, "RGB", im.size)
    converted_im = im.convert()
    assert_image(converted_im, "RGB", im.size)

    im.info["transparency"] = 0
    original_palette = im.getpalette(None)
    converted_im = im.convert()
    assert_image(converted_im, "RGBA", im.size)

    # Assert that original image palette was not changed
    assert im.getpalette(None) == original_palette


# ref https://github.com/python-pillow/Pillow/issues/274


def _test_float_conversion(im: Image.Image) -> None:
    orig = im.getpixel((5, 5))
    converted = im.convert("F").getpixel((5, 5))
    assert orig == converted


def test_8bit() -> None:
    with Image.open("Tests/images/hopper.jpg") as im:
        _test_float_conversion(im.convert("L"))


def test_16bit() -> None:
    with Image.open("Tests/images/16bit.cropped.tif") as im:
        _test_float_conversion(im)

    for color in (65535, 65536):
        im_i = Image.new("I", (1, 1), color)
        im_i16 = im_i.convert("I;16")
        assert im_i16.getpixel((0, 0)) == 65535


def test_16bit_workaround() -> None:
    with Image.open("Tests/images/16bit.cropped.tif") as im:
        _test_float_conversion(im.convert("I"))


@pytest.mark.parametrize(
    "value, expected",
    (
        (2147483648, 2147483647),
        (2147483647, 2147483647),
        (1, 1),
        (-5.5, -5),
        (-2147483648, -2147483648),
        (-2147483649, -2147483648),
    ),
)
def test_f_to_i(value: float, expected: int) -> None:
    im = Image.new("F", (1, 1), value)
    assert im.convert("I").getpixel((0, 0)) == expected


def test_opaque() -> None:
    alpha = hopper("P").convert("PA").getchannel("A")

    solid = Image.new("L", (128, 128), 255)
    assert_image_equal(alpha, solid)


def test_rgba() -> None:
    with Image.open("Tests/images/transparent.png") as im:
        assert im.mode == "RGBA"

        assert_image_similar(im.convert("RGBa").convert("RGB"), im.convert("RGB"), 1.5)


def test_rgba_p() -> None:
    im = hopper("RGBA")
    im.putalpha(hopper("L"))

    converted = im.convert("P")
    comparable = converted.convert("RGBA")

    assert_image_similar(im, comparable, 20)


def test_rgba_pa() -> None:
    im = hopper("RGBA").convert("PA").convert("RGB")
    expected = hopper("RGB")

    assert_image_similar(im, expected, 11.3)


def test_la_pa() -> None:
    im = hopper("LA")
    im.putalpha(hopper("L").transpose(Image.Transpose.FLIP_LEFT_RIGHT))

    converted = im.convert("PA")
    assert_image_equal(converted.getchannel("A"), im.getchannel("A"))
    assert_image_equal(converted.convert("LA"), im)


def test_pa() -> None:
    im = hopper().convert("PA")

    palette = im.palette
    assert palette is not None
    assert palette.colors != {}


@pytest.mark.parametrize("mode, value", (("1", 255), ("I;16", 0x1234), ("I", 0x12345)))
@pytest.mark.parametrize("convert_mode", ("L", "RGB", "P"))
def test_trns(mode: str, value: int, convert_mode: str) -> None:
    im = Image.new(mode, (2, 1))
    im.putpixel((1, 0), value)
    im.info["transparency"] = value

    converted = im.convert(convert_mode)
    assert converted.info["transparency"] != converted.getpixel((0, 0))
    assert converted.info["transparency"] == converted.getpixel((1, 0))


def test_trns_p(tmp_path: Path) -> None:
    im = hopper("P")
    im.info["transparency"] = 0

    f = tmp_path / "temp.png"

    im_l = im.convert("L")
    assert im_l.info["transparency"] == 0
    im_l.save(f)

    im_rgb = im.convert("RGB")
    assert im_rgb.info["transparency"] == (0, 0, 0)
    im_rgb.save(f)


# ref https://github.com/python-pillow/Pillow/issues/664


@pytest.mark.parametrize("mode", ("LA", "PA", "RGBA"))
def test_trns_p_transparency(mode: str) -> None:
    # Arrange
    im = hopper("P")
    im.info["transparency"] = 128

    # Act
    converted_im = im.convert(mode)

    # Assert
    assert "transparency" not in converted_im.info
    if mode == "PA":
        assert converted_im.palette is not None
    else:
        # https://github.com/python-pillow/Pillow/issues/2702
        assert converted_im.palette is None


def test_trns_l(tmp_path: Path) -> None:
    im = hopper("L")
    im.info["transparency"] = 128

    f = tmp_path / "temp.png"

    im_la = im.convert("LA")
    assert "transparency" not in im_la.info
    im_la.save(f)

    im_rgb = im.convert("RGB")
    assert im_rgb.info["transparency"] == (128, 128, 128)  # undone
    im_rgb.save(f)

    im_p = im.convert("P")
    assert "transparency" in im_p.info
    im_p.save(f)

    im_p = im.convert("P", palette=Image.Palette.ADAPTIVE)
    assert "transparency" in im_p.info
    im_p.save(f)


@pytest.mark.parametrize("mode", ("I", "I;16"))
@pytest.mark.parametrize("convert_mode", ("LA", "RGBA"))
def test_trns_i(mode: str, convert_mode: str) -> None:
    im = Image.new(mode, (3, 1))
    im.putdata((0, 0x1234, 0xFFFF))
    im.info["transparency"] = 0x1234

    expected: tuple[tuple[int, ...], ...] = ((0, 255), (255, 0), (255, 255))
    while len(expected[0]) < len(convert_mode):
        expected = tuple((v[0], *v) for v in expected)

    assert im.convert(convert_mode).get_flattened_data() == expected


def test_trns_RGB(tmp_path: Path) -> None:
    im = hopper("RGB")
    im.info["transparency"] = im.getpixel((0, 0))

    f = tmp_path / "temp.png"

    im_l = im.convert("L")
    assert im_l.info["transparency"] == im_l.getpixel((0, 0))  # undone
    im_l.save(f)

    im_la = im.convert("LA")
    assert "transparency" not in im_la.info
    im_la.save(f)

    im_la = im.convert("La")
    assert "transparency" not in im_la.info
    assert im_la.getpixel((0, 0)) == (0, 0)

    im_p = im.convert("P")
    assert "transparency" in im_p.info
    im_p.save(f)

    im_rgba = im.convert("RGBA")
    assert "transparency" not in im_rgba.info
    im_rgba.save(f)

    im_rgba = im.convert("RGBa")
    assert "transparency" not in im_rgba.info
    assert im_rgba.getpixel((0, 0)) == (0, 0, 0, 0)

    with pytest.warns(
        UserWarning, match="Couldn't allocate palette entry for transparency"
    ):
        im_p = im.convert("P", palette=Image.Palette.ADAPTIVE)
    assert "transparency" not in im_p.info
    im_p.save(f)

    im.info["transparency"] = list(im.info["transparency"])
    im_rgba = im.convert("RGBA")
    assert "transparency" not in im_rgba.info

    im = Image.new("RGB", (1, 1))
    im.info["transparency"] = im.getpixel((0, 0))

    assert im.convert("LA").getpixel((0, 0)) == (0, 0)

    im_p = im.convert("P", palette=Image.Palette.ADAPTIVE)
    assert im_p.info["transparency"] == im_p.getpixel((0, 0))
    im_p.save(f)


@pytest.mark.parametrize("convert_mode", ("L", "LA", "I"))
def test_l_macro_rounding(convert_mode: str) -> None:
    for mode in ("P", "PA"):
        im = Image.new(mode, (1, 1))
        assert im.palette is not None
        im.palette.getcolor((0, 1, 2))

        converted_im = im.convert(convert_mode)
        converted_color = converted_im.getpixel((0, 0))
        if convert_mode == "LA":
            assert isinstance(converted_color, tuple)
            converted_color = converted_color[0]
        assert converted_color == 1


def test_gif_with_rgba_palette_to_p() -> None:
    # See https://github.com/python-pillow/Pillow/issues/2433
    with Image.open("Tests/images/hopper.gif") as im:
        im.info["transparency"] = 255
        im.load()
        assert im.palette is not None
        assert im.palette.mode == "RGB"
        im_p = im.convert("P")

    # Should not raise ValueError: unrecognized raw mode
    im_p.load()


def test_p_la() -> None:
    im = hopper("RGBA")
    alpha = hopper("L")
    im.putalpha(alpha)

    comparable = im.convert("P").convert("LA").getchannel("A")

    assert_image_similar(alpha, comparable, 5)


def test_p2pa_alpha() -> None:
    with Image.open("Tests/images/tiny.png") as im:
        assert im.mode == "P"

        im_pa = im.convert("PA")
    assert im_pa.mode == "PA"

    im_a = im_pa.getchannel("A")
    for x in range(4):
        alpha = 255 if x > 1 else 0
        for y in range(4):
            assert im_a.getpixel((x, y)) == alpha


def test_p2pa_palette() -> None:
    with Image.open("Tests/images/tiny.png") as im:
        im_pa = im.convert("PA")
    assert im_pa.getpalette(None) == im.getpalette()


@pytest.mark.parametrize(
    "mode, value",
    (("1", 255), ("L", 128), ("RGB", (1, 2, 3)), ("I;16", 0x1234), ("I", 0x12345)),
)
def test_trns_to_pa(mode: str, value: int | tuple[int, int, int]) -> None:
    im = Image.new(mode, (2, 1))
    im.putpixel((1, 0), value)
    im.info["transparency"] = value

    im_pa = im.convert("PA")
    assert "transparency" not in im_pa.info
    assert im_pa.getchannel("A").get_flattened_data() == (255, 0)


@pytest.mark.parametrize(
    "mode, convert_mode",
    (
        ("La", "RGBA"),
        ("RGBa", "LA"),
    ),
)
def test_premultiplied_alpha(mode: str, convert_mode: str) -> None:
    color = (100,) * (len(mode) - 1)
    alpha = (100,)
    im = Image.new(mode, (1, 1), color + alpha)

    converted_im = im.convert(convert_mode)
    assert converted_im.getpixel((0, 0)) == (255,) * (len(convert_mode) - 1) + alpha


rgb2xyz_matrix = (
    0.412453, 0.357580, 0.180423, 0,
    0.212671, 0.715160, 0.072169, 0,
    0.019334, 0.119193, 0.950227, 0,
)  # fmt: skip


def test_matrix_illegal_conversion() -> None:
    # Arrange
    im = hopper("CMYK")
    assert im.mode != "RGB"

    # Act / Assert
    with pytest.raises(ValueError, match="illegal conversion"):
        im.convert(mode="CMYK", matrix=rgb2xyz_matrix)


def test_matrix_wrong_mode() -> None:
    # Arrange
    im = hopper("L")

    # Act / Assert
    with pytest.raises(ValueError, match="only modes RGB, YCbCr, LAB or HSV supported"):
        im.convert(mode="L", matrix=rgb2xyz_matrix[:4])


@pytest.mark.parametrize(
    "mode, message",
    (
        ("RGB", "matrix must have length 12 for mode RGB"),
        ("L", "matrix must have length 4 for mode L"),
    ),
)
def test_matrix_truncated(mode: str, message: str) -> None:
    # Arrange
    im = hopper()

    # Act / Assert
    with pytest.raises(TypeError, match=message):
        im.convert(mode, matrix=(0,))


@pytest.mark.parametrize("mode", ("L", "RGB"))
def test_matrix_xyz(mode: str) -> None:
    # Arrange
    im = hopper("RGB")
    im.info["transparency"] = (255, 0, 0)

    # Act
    # Convert an RGB image to the CIE XYZ colour space
    converted_im = im.convert(mode=mode, matrix=rgb2xyz_matrix[: len(mode) * 4])

    # Assert
    assert converted_im.mode == mode
    assert converted_im.size == im.size
    with Image.open("Tests/images/hopper-XYZ.png") as target:
        if converted_im.mode == "RGB":
            assert_image_similar(converted_im, target, 3)
            assert converted_im.info["transparency"] == (105, 54, 5)
        else:
            assert_image_similar(converted_im, target.getchannel(0), 1)
            assert converted_im.info["transparency"] == 105


@pytest.mark.parametrize(
    "mode, matrix", (("L", (0.299, 0.587, 0.114, 0)), ("RGB", rgb2xyz_matrix))
)
def test_matrix_transparency(mode: str, matrix: tuple[float, ...]) -> None:
    im = Image.new("RGB", (1, 1), (7, 53, 64))
    im.info["transparency"] = (7, 53, 64)

    converted_im = im.convert(mode, matrix)
    assert converted_im.info["transparency"] == converted_im.getpixel((0, 0))


def test_matrix_identity() -> None:
    # Arrange
    im = hopper("RGB")
    identity_matrix = (
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 1, 0,
    )  # fmt: skip

    # Act
    # Convert with an identity matrix
    converted_im = im.convert("RGB", identity_matrix)

    # Assert
    # No change
    assert_image_equal(converted_im, im)

    # Test list
    converted_im = im.convert("RGB", list(identity_matrix))
    assert_image_equal(converted_im, im)


@pytest.mark.parametrize(
    "mode, convert_mode",
    (
        ("L", "RGB"),
        ("CMYK", "RGB"),
        ("RGB", "L"),
        ("RGB", "CMYK"),
        ("LA", "RGBA"),
        ("P", "L"),
        ("I", "RGB"),
    ),
)
def test_icc_profile_removed(mode: str, convert_mode: str) -> None:
    im = Image.new(mode, (1, 1))
    im.info["icc_profile"] = b"profile"

    converted_im = im.convert(convert_mode)
    assert "icc_profile" not in converted_im.info
    assert im.info["icc_profile"] == b"profile"


def test_icc_profile_removed_matrix() -> None:
    im = Image.new("RGB", (1, 1))
    im.info["icc_profile"] = b"profile"

    converted_im = im.convert("L", (0.5, 0.5, 0, 0))
    assert "icc_profile" not in converted_im.info


@pytest.mark.parametrize(
    "mode, convert_mode",
    (
        ("RGB", "RGB"),
        ("RGB", "RGBA"),
        ("RGBA", "RGB"),
        ("RGB", "P"),
        ("RGBA", "P"),
        ("P", "RGB"),
        ("RGB", "YCbCr"),
        ("L", "LA"),
        ("1", "L"),
    ),
)
def test_icc_profile_kept(mode: str, convert_mode: str) -> None:
    im = Image.new(mode, (1, 1))
    im.info["icc_profile"] = b"profile"

    converted_im = im.convert(convert_mode)
    assert converted_im.info["icc_profile"] == b"profile"


@skip_unless_feature("littlecms2")
def test_icc_profile_lab() -> None:
    im = Image.new("RGB", (1, 1))
    im.info["icc_profile"] = b"profile"

    # The LAB profile set by ImageCms is kept
    converted_im = im.convert("LAB")
    assert converted_im.info["icc_profile"] not in (None, b"profile")
