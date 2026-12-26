from __future__ import annotations

import pytest

from PIL import Image, ImageDraw, ImageFont, ImageText, features

from .helper import (
    assert_image_equal,
    assert_image_equal_tofile,
    assert_image_similar_tofile,
    skip_unless_feature,
)

FONT_PATH = "Tests/fonts/FreeMono.ttf"


@pytest.fixture(
    scope="module",
    params=[
        pytest.param(ImageFont.Layout.BASIC),
        pytest.param(ImageFont.Layout.RAQM, marks=skip_unless_feature("raqm")),
    ],
)
def layout_engine(request: pytest.FixtureRequest) -> ImageFont.Layout:
    return request.param


@pytest.fixture(
    scope="module",
    params=[
        None,
        pytest.param(ImageFont.Layout.BASIC, marks=skip_unless_feature("freetype2")),
        pytest.param(ImageFont.Layout.RAQM, marks=skip_unless_feature("raqm")),
    ],
)
def font(
    request: pytest.FixtureRequest,
) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    layout_engine = request.param
    if layout_engine is None:
        return ImageFont.load_default_imagefont()
    else:
        return ImageFont.truetype(FONT_PATH, 20, layout_engine=layout_engine)


def test_get_length(font: ImageFont.ImageFont | ImageFont.FreeTypeFont) -> None:
    factor = 1 if isinstance(font, ImageFont.ImageFont) else 2
    assert ImageText.Text("A", font).get_length() == 6 * factor
    assert ImageText.Text("AB", font).get_length() == 12 * factor
    assert ImageText.Text("M", font).get_length() == 6 * factor
    assert ImageText.Text("y", font).get_length() == 6 * factor
    assert ImageText.Text("a", font).get_length() == 6 * factor

    for separator in ImageFont._separators:
        text = ImageText.Text(separator, font)
        with pytest.raises(ValueError, match="can't measure length of multiline text"):
            text.get_length()


@pytest.mark.parametrize(
    "text, expected",
    (
        ("A", (0, 4, 12, 16)),
        ("AB", (0, 4, 24, 16)),
        ("M", (0, 4, 12, 16)),
        ("y", (0, 7, 12, 20)),
        ("a", (0, 7, 12, 16)),
    ),
)
def test_get_bbox(
    font: ImageFont.ImageFont | ImageFont.FreeTypeFont,
    text: str,
    expected: tuple[int, int, int, int],
) -> None:
    if isinstance(font, ImageFont.ImageFont):
        expected = (0, 0, expected[2] // 2, 11)
    assert ImageText.Text(text, font).get_bbox() == expected


def test_standard_embedded_color(layout_engine: ImageFont.Layout) -> None:
    if features.check_module("freetype2"):
        font = ImageFont.truetype(FONT_PATH, 40, layout_engine=layout_engine)
        text = ImageText.Text("Hello World!", font)
        text.embed_color()
        assert text.get_length() == 288

        im = Image.new("RGB", (300, 64), "white")
        draw = ImageDraw.Draw(im)
        draw.text((10, 10), text, "#fa6")

        assert_image_similar_tofile(im, "Tests/images/standard_embedded.png", 3.1)

    text = ImageText.Text("", mode="1")
    with pytest.raises(
        ValueError, match="Embedded color supported only in RGB and RGBA modes"
    ):
        text.embed_color()


@skip_unless_feature("freetype2")
def test_cbdt(layout_engine: ImageFont.Layout) -> None:
    try:
        font = ImageFont.truetype(
            "Tests/fonts/CBDTTestFont.ttf", size=64, layout_engine=layout_engine
        )
        text = ImageText.Text("AB", font)
        text.embed_color()

        im = Image.new("RGB", (128, 96), "white")
        d = ImageDraw.Draw(im)

        d.text((16, 16), text)

        assert_image_equal_tofile(im, "Tests/images/cbdt.png")
    except OSError as e:  # pragma: no cover
        assert str(e) in ("unimplemented feature", "unknown file format")
        pytest.skip("freetype compiled without libpng or CBDT support")


@skip_unless_feature("freetype2")
def test_stroke() -> None:
    for suffix, stroke_fill in {"same": None, "different": "#0f0"}.items():
        # Arrange
        im = Image.new("RGB", (120, 130))
        draw = ImageDraw.Draw(im)
        font = ImageFont.truetype(FONT_PATH, 120)
        text = ImageText.Text("A", font)
        text.stroke(2, stroke_fill)

        # Act
        draw.text((12, 12), text, "#f00")

        # Assert
        assert_image_similar_tofile(
            im, "Tests/images/imagedraw_stroke_" + suffix + ".png", 3.1
        )


@skip_unless_feature("raqm")
@pytest.mark.parametrize(
    "text, direction, features, language",
    [
        ("Test", "ttb", None, None),
        ("Test", None, ["-kern"], None),
        ("б", None, None, "sr"),
    ],
)
def test_draw_features(
    text: str, direction: str | None, features: list[str] | None, language: str | None
) -> None:
    xy = (0, 0)
    font = ImageFont.truetype("Tests/fonts/NotoSans-Regular.ttf", 32)
    image_text = ImageText.Text(
        text, font, direction=direction, features=features, language=language
    )

    im = Image.new("L", (80, 180))
    draw = ImageDraw.Draw(im)
    draw.text(xy, image_text, 255)

    expected = Image.new("L", im.size)
    draw = ImageDraw.Draw(expected)
    draw.text(
        xy,
        image_text,
        255,
        font,
        direction=direction,
        features=features,
        language=language,
    )

    assert_image_equal(im, expected)


@pytest.mark.parametrize(
    "data, width, expected",
    (
        ("Hello World!", 100, "Hello World!"),  # No wrap required
        ("Hello World!", 50, "Hello\nWorld!"),  # Wrap word to a new line
        # Keep multiple spaces within a line
        ("Keep  multiple spaces", 90, "Keep  multiple\nspaces"),
        (" Keep\n leading space", 100, " Keep\n leading space"),
        # Remove trailing space at the end of a line
        ("Hello \nWorld!", 100, "Hello\nWorld!"),
    ),
)
@pytest.mark.parametrize("string", (True, False))
def test_wrap(data: str, width: int, expected: str, string: bool) -> None:
    if string:
        text = ImageText.Text(data)
        assert text.wrap(width) is None
        assert text.text == expected
    else:
        text_bytes = ImageText.Text(data.encode())
        assert text_bytes.wrap(width) is None
        assert text_bytes.text == expected.encode()


@pytest.mark.parametrize("data", ("Hello World!\n", "Hello World! \n\n", " "))
@pytest.mark.parametrize("string", (True, False))
def test_wrap_trailing_whitespace(data: str, string: bool) -> None:
    # Trailing whitespace is not returned as text that did not fit
    if string:
        text = ImageText.Text(data)
        assert text.wrap(100) is None
        assert text.text == data.rstrip()
    else:
        text_bytes = ImageText.Text(data.encode())
        assert text_bytes.wrap(100) is None
        assert text_bytes.text == data.rstrip().encode()


def test_wrap_long_word() -> None:
    text = ImageText.Text("Hello World!")
    with pytest.raises(ValueError, match="Word does not fit within line"):
        text.wrap(25)


def test_wrap_unsupported(font: ImageFont.FreeTypeFont) -> None:
    transposed_font = ImageFont.TransposedFont(font)
    text = ImageText.Text("Hello World!", transposed_font)
    with pytest.raises(ValueError, match="TransposedFont not supported"):
        text.wrap(50)

    text = ImageText.Text("Hello World!", direction="ttb")
    with pytest.raises(ValueError, match="Only ltr direction supported"):
        text.wrap(50)


def test_wrap_height() -> None:
    width = 50 if features.check_module("freetype2") else 60
    text = ImageText.Text("Text does not fit within height")
    wrapped = text.wrap(width, 25 if features.check_module("freetype2") else 40)
    assert wrapped is not None
    assert wrapped.text == " within height"
    assert text.text == "Text does\nnot fit"

    text = ImageText.Text("Text does not fit\nwithin height")
    wrapped = text.wrap(width, 20)
    assert wrapped is not None
    assert wrapped.text == " not fit\nwithin height"
    assert text.text == "Text does"

    text = ImageText.Text("Text does not fit\n\nwithin height")
    wrapped = text.wrap(width, 25 if features.check_module("freetype2") else 40)
    assert wrapped is not None
    assert wrapped.text == "\nwithin height"
    assert text.text == "Text does\nnot fit"


def test_wrap_height_line_measurements(monkeypatch: pytest.MonkeyPatch) -> None:
    font = ImageFont.load_default_imagefont()
    getlength = font.getlength
    calls = 0

    def count_getlength(text: str | bytes, *args: object) -> int:
        nonlocal calls
        calls += 1
        return getlength(text, *args)

    monkeypatch.setattr(font, "getlength", count_getlength)
    lines = ["Hello"] * 8
    data = "\n".join(lines)
    text = ImageText.Text(data, font)
    assert text.wrap(100, 120) is None
    assert text.text == data

    # Checking the height should not remeasure every previous line.
    assert calls <= len(lines)


@skip_unless_feature("freetype2")
def test_wrap_height_blank_line(layout_engine: ImageFont.Layout) -> None:
    font = ImageFont.truetype(FONT_PATH, 10, layout_engine=layout_engine)
    text = ImageText.Text("A\n\nB", font)

    wrapped = text.wrap(100, 10)
    assert wrapped is not None
    assert wrapped.text == "\nB"
    assert text.text == "A"


@pytest.mark.parametrize("separator", ImageFont._separators)
def test_wrap_other_newlines(
    font: ImageFont.ImageFont | ImageFont.FreeTypeFont, separator: str
) -> None:
    factor = 1 if isinstance(font, ImageFont.ImageFont) else 2
    text = ImageText.Text("Other newlines" + separator + "test", font)

    text.wrap(50 * factor)
    if separator not in {"\r\n", "\r", "\n"}:
        separator = "\n"
    assert text.text == "Other" + separator + "newlines" + separator + "test"


def test_wrap_scaling_unsupported() -> None:
    font = ImageFont.load_default_imagefont()
    text = ImageText.Text("Hello World!", font)
    with pytest.raises(ValueError, match="'scaling' only supports FreeTypeFont"):
        text.wrap(50, scaling="shrink")

    if features.check_module("freetype2"):
        text = ImageText.Text("Hello World!")
        with pytest.raises(ValueError, match="'scaling' requires 'height'"):
            text.wrap(50, scaling="shrink")


@skip_unless_feature("freetype2")
def test_wrap_shrink() -> None:
    # No scaling required
    text = ImageText.Text("Hello World!")
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 10
    assert text.wrap(50, 50, "shrink") is None
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 10
    assert text.text == "Hello\nWorld!"

    text = ImageText.Text("Hello World!")
    with pytest.raises(ValueError, match="Text could not be scaled"):
        text.wrap(50, 15, ("shrink", 9))

    assert text.wrap(50, 15, "shrink") is None
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 8

    text = ImageText.Text("Hello World!")
    assert text.wrap(50, 15, ("shrink", 7)) is None
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 8


@skip_unless_feature("freetype2")
def test_wrap_grow() -> None:
    # No scaling required
    text = ImageText.Text("Hello World!")
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 10
    assert text.wrap(58, 10, "grow") is None
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 10

    with pytest.raises(ValueError, match="Text could not be scaled"):
        text.wrap(50, 50, ("grow", 12))

    assert text.wrap(50, 50, "grow") is None
    assert text.font.size == 16

    text = ImageText.Text("A\nB")
    with pytest.raises(ValueError, match="Text could not be scaled"):
        text.wrap(50, 10, "grow")

    text.wrap(50, 30, "grow")
    assert text.get_bbox()[3] <= 30

    text = ImageText.Text("Hello World!")
    assert text.wrap(50, 50, ("grow", 18)) is None
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 16


@skip_unless_feature("freetype2")
def test_wrap_grow_fractional_size(layout_engine: ImageFont.Layout) -> None:
    font = ImageFont.truetype(FONT_PATH, 20.25, layout_engine=layout_engine)
    text = ImageText.Text("Hello", font)

    # The original size fits, but the next whole size does not
    assert text.wrap(62, 100, "grow") is None
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == 20.25


@skip_unless_feature("freetype2")
@pytest.mark.parametrize("scaling", ("shrink", "grow"))
def test_wrap_empty(scaling: str) -> None:
    text = ImageText.Text("")
    with pytest.raises(ValueError, match="Empty text cannot be scaled"):
        text.wrap(1, 1, scaling)
    for data in (" ", "\n"):
        text = ImageText.Text(data)
        with pytest.raises(ValueError, match="Blank text cannot be scaled"):
            text.wrap(1, 1, scaling)


@skip_unless_feature("freetype2")
@pytest.mark.parametrize("scaling, size", (("shrink", 10), ("grow", 16)))
def test_wrap_scaling_trailing_whitespace(scaling: str, size: int) -> None:
    text = ImageText.Text("Hello World!\n")
    assert text.wrap(50, 50, scaling) is None
    assert isinstance(text.font, ImageFont.FreeTypeFont)
    assert text.font.size == size
    assert text.text == "Hello\nWorld!"
