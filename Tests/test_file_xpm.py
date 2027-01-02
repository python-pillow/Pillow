from __future__ import annotations

from io import BytesIO

import pytest

from PIL import Image, ImageFile, XpmImagePlugin

from .helper import assert_image_equal, assert_image_similar, hopper

TEST_FILE = "Tests/images/hopper.xpm"


def test_sanity() -> None:
    with Image.open(TEST_FILE) as im:
        im.load()
        assert im.mode == "P"
        assert im.size == (128, 128)
        assert im.format == "XPM"

        # large error due to quantization->44 colors.
        assert_image_similar(im.convert("RGB"), hopper(), 23)


def test_bpp2() -> None:
    with Image.open("Tests/images/hopper_bpp2.xpm") as im:
        assert_image_similar(im.convert("RGB"), hopper(), 11)


def test_rgb() -> None:
    with Image.open("Tests/images/hopper_rgb.xpm") as im:
        assert im.mode == "RGB"
        assert_image_similar(im, hopper(), 16)


@pytest.mark.parametrize("none", (b"None", b"none"))
def test_transparency(none: bytes) -> None:
    data = b"""/* XPM */
static char *test[] = {
"3 1 3 1",
" \tc %s",
"r\tc #FF0000",
"b\tc #0000FF",
" rb"};
""" % none
    with Image.open(BytesIO(data)) as im:
        assert im.mode == "P"
        assert im.info["transparency"] == 0

        converted = im.convert("RGBA")
    assert converted.getpixel((0, 0)) == (0, 0, 0, 0)
    assert converted.getpixel((1, 0)) == (255, 0, 0, 255)
    assert converted.getpixel((2, 0)) == (0, 0, 255, 255)


@pytest.mark.parametrize(
    "colour, expected",
    (
        (b"#F00", (240, 0, 0)),
        (b"#FF8000", (255, 128, 0)),
        (b"#123456789", (18, 69, 120)),
        (b"#C71BC30BC71B", (199, 195, 199)),
    ),
)
def test_hex_colour_lengths(colour: bytes, expected: tuple[int, int, int]) -> None:
    data = b"""/* XPM */
static char *test[] = {
"1 1 1 1",
"a\tc %s",
"a"};
""" % colour
    with Image.open(BytesIO(data)) as im:
        assert im.convert("RGB").getpixel((0, 0)) == expected


@pytest.mark.parametrize(
    "colour, expected",
    (
        (b"c red", (255, 0, 0)),
        (b"c DimGray", (105, 105, 105)),
        (b"c light sky blue", (135, 206, 250)),
        (b"m light gray c Light Sky Blue s c", (135, 206, 250)),
        # Not in ImageColor
        (b"c VioletRed", (208, 32, 144)),
        # Different values to ImageColor
        (b"c gray", (190, 190, 190)),
        (b"c green", (0, 255, 0)),
        # Percentages
        (b"c gray0", (0, 0, 0)),
        (b"c gray50", (127, 127, 127)),
        (b"c Grey51", (130, 130, 130)),
        (b"c gray100", (255, 255, 255)),
    ),
)
def test_named_colours(colour: bytes, expected: tuple[int, int, int]) -> None:
    data = b"""/* XPM */
static char *test[] = {
"1 1 1 1",
"a\t%s",
"a"};
""" % colour
    with Image.open(BytesIO(data)) as im:
        assert im.convert("RGB").getpixel((0, 0)) == expected


@pytest.mark.parametrize("end", (b"", b" ,", b", /* background */"))
def test_colour_definition_end(end: bytes) -> None:
    # The comma may be missing, as in an icon of fvwm-icons.
    # "gray58" must not be read as "gray5"
    data = b"""/* XPM */
static char *test[] = {
"1 1 1 1",
"a c gray58"%s
"a"};
""" % end
    with Image.open(BytesIO(data)) as im:
        assert im.convert("RGB").getpixel((0, 0)) == (148, 148, 148)


def test_comment_before_colours() -> None:
    # As written in the icons of Ghostscript
    data = b"""/* XPM */
static char * test[] = {
/* width height ncolors cpp [x_hot y_hot] */
"2 1 2 1 0 0",
/* colors */
" \ts none\tm none\tc none",
"X\ts iconColor2\tm white\tc white",
/* pixels */
" X"};
"""
    with Image.open(BytesIO(data)) as im:
        assert im.convert("RGBA").get_flattened_data() == (
            (0, 0, 0, 0),
            (255, 255, 255, 255),
        )


def test_transparency_rgba() -> None:
    # With more than 256 colours and a transparent colour,
    # the image is opened as RGBA
    colours = [b'"%03d\tc #%06x",' % (i, i + 1) for i in range(300)]
    colours.append(b'"   \tc None",')
    data = (
        b'/* XPM */\nstatic char *test[] = {\n"2 1 301 3",\n'
        + b"\n".join(colours)
        + b'\n"000   "};\n'
    )
    with Image.open(BytesIO(data)) as im:
        assert im.mode == "RGBA"
        assert "transparency" not in im.info

        assert im.getpixel((0, 0)) == (0, 0, 1, 255)
        assert im.getpixel((1, 0)) == (0, 0, 0, 0)


def test_multiple_spaces_in_values_line() -> None:
    # The header values may be separated by whitespace, as written by GROMACS
    data = b"""/* XPM */
static char *gromacs_xpm[] = {
"4 4   2 1",
"A  c #FFFFFF ",
"B  c #000000 ",
"ABAB",
"BABA",
"ABAB",
"BABA"
};
"""
    with Image.open(BytesIO(data)) as im:
        assert im.mode == "P"
        assert im.size == (4, 4)


def test_indented_strings() -> None:
    data = b"""/* XPM */
static char *test[] = {
    "1 1 1 1",
    "a\tc #f00",
    "a"
};
"""
    with Image.open(BytesIO(data)) as im:
        assert im.convert("RGB").get_flattened_data() == ((240, 0, 0),)


def test_truncated_header() -> None:
    data = b"/* XPM */"
    with pytest.raises(SyntaxError, match="broken XPM file"):
        with XpmImagePlugin.XpmImageFile(BytesIO(data)):
            pass


@pytest.mark.parametrize("colour", (b"invalid", b"gray101"))
def test_cannot_read_color(colour: bytes) -> None:
    with open(TEST_FILE, "rb") as fp:
        data = fp.read().split(b"#")[0]
    with pytest.raises(ValueError, match="cannot read this XPM file"):
        with Image.open(BytesIO(data + b"\n")):
            pass

    with pytest.raises(ValueError, match="cannot read this XPM file"):
        with Image.open(BytesIO(data + colour + b'",\n')):
            pass


def test_parser_feed() -> None:
    data = b"""/* XPM */
static char *x[] = {"
"1 1 1 1"
"a\tc #000000",
"a"};
"""
    b = BytesIO(data)
    with ImageFile.Parser() as p:
        for _ in range(len(data)):
            p.feed(b.read(1))

    assert p.image is not None
    with Image.open(b) as expected:
        assert_image_equal(p.image, expected)


def test_not_enough_image_data() -> None:
    with open(TEST_FILE, "rb") as fp:
        data = fp.read().split(b"/* pixels */")[0]
    with Image.open(BytesIO(data)) as im:
        with pytest.raises(ValueError, match="not enough image data"):
            im.load()


def test_undefined_color_key() -> None:
    # Pixel data references a color key that is not defined in the palette
    data = b"""/* XPM */
static char *x[] = {"
"1 1 1 1"
"a\tc #000000",
"b"};
"""
    with Image.open(BytesIO(data)) as im:
        with pytest.raises(ValueError, match="unknown color"):
            im.load()

    # Same in RGB mode (more than 256 palette entries)
    colours = [b'"%03d\tc #%06x",' % (i, i + 1) for i in range(257)]
    data = (
        b'/* XPM */\nstatic char *test[] = {\n"1 1 257 3",\n'
        + b"\n".join(colours)
        + b'\n"zzz"};\n'
    )
    with Image.open(BytesIO(data)) as im:
        with pytest.raises(ValueError, match="unknown color"):
            im.load()


def test_invalid_file() -> None:
    invalid_file = "Tests/images/flower.jpg"

    with pytest.raises(SyntaxError):
        XpmImagePlugin.XpmImageFile(invalid_file)


def test_load_read() -> None:
    # Arrange
    with Image.open(TEST_FILE) as im:
        assert isinstance(im, XpmImagePlugin.XpmImageFile)
        dummy_bytes = 1

        # Act
        data = im.load_read(dummy_bytes)

    # Assert
    assert len(data) == 16384
