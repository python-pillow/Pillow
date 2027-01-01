from __future__ import annotations

import pytest

from PIL import Image

from .helper import (
    assert_image_similar,
    has_feature_version,
    hopper,
    is_ppc64le,
    skip_unless_feature,
)


def test_sanity() -> None:
    image = hopper()
    converted = image.quantize()
    assert converted.mode == "P"
    assert_image_similar(converted.convert("RGB"), image, 11.3)

    image = hopper()
    converted = image.quantize(palette=hopper("P"))
    assert converted.mode == "P"
    assert_image_similar(converted.convert("RGB"), image, 60)


@skip_unless_feature("libimagequant")
def test_libimagequant_quantize() -> None:
    image = hopper()
    if is_ppc64le() and not has_feature_version("libimagequant", "4"):
        pytest.skip("Fails with libimagequant earlier than 4.0.0 on ppc64le")
    converted = image.quantize(100, Image.Quantize.LIBIMAGEQUANT)
    assert converted.mode == "P"
    assert_image_similar(converted.convert("RGB"), image, 15)
    colors = converted.getcolors()
    assert colors is not None
    assert len(colors) == 100


def test_octree_quantize() -> None:
    image = hopper()
    converted = image.quantize(100, Image.Quantize.FASTOCTREE)
    assert converted.mode == "P"
    assert_image_similar(converted.convert("RGB"), image, 20)
    colors = converted.getcolors()
    assert colors is not None
    assert len(colors) == 100


def test_rgba_quantize() -> None:
    image = hopper("RGBA")
    with pytest.raises(ValueError):
        image.quantize(method=0)

    assert image.quantize().convert().mode == "RGBA"


def test_quantize() -> None:
    with Image.open("Tests/images/caption_6_33_22.png") as image:
        converted = image.convert("RGB")
    converted = converted.quantize()
    assert converted.mode == "P"
    assert_image_similar(converted.convert("RGB"), image, 1.1)


def test_quantize_no_dither() -> None:
    image = hopper()
    with Image.open("Tests/images/caption_6_33_22.png") as palette:
        palette_p = palette.convert("P")

    converted = image.quantize(dither=Image.Dither.NONE, palette=palette_p)
    assert converted.mode == "P"
    assert converted.palette is not None
    assert palette_p.palette is not None
    assert converted.palette.palette == palette_p.palette.palette


def test_quantize_no_dither2() -> None:
    im = Image.new("RGB", (9, 1))
    im.putdata([(p,) * 3 for p in range(0, 36, 4)])

    palette = Image.new("P", (1, 1))
    data = (0, 0, 0, 32, 32, 32)
    palette.putpalette(data)
    quantized = im.quantize(dither=Image.Dither.NONE, palette=palette)

    assert quantized.palette is not None
    assert tuple(quantized.palette.palette) == data

    px = quantized.load()
    assert px is not None
    for x in range(9):
        assert px[x, 0] == (0 if x < 5 else 1)


@pytest.mark.parametrize("dither", (Image.Dither.NONE, Image.Dither.FLOYDSTEINBERG))
def test_quantize_exact_palette_matches(dither: Image.Dither) -> None:
    # These colors share a slot in the nearest-color cache.
    colors = ((252, 252, 252), (255, 255, 255))
    im = Image.new("RGB", (2, 1))
    im.putdata(colors)

    palette = Image.new("P", (1, 1))
    palette.putpalette(tuple(channel for color in colors for channel in color))
    quantized = im.quantize(palette=palette, dither=dither)

    assert quantized.tobytes() == b"\x00\x01"
    assert quantized.convert("RGB").tobytes() == im.tobytes()


def test_quantize_exact_palette_matches_maximum_colors() -> None:
    colors = tuple((r, 0, 0) for r in range(256))
    im = Image.new("RGB", (256, 1))
    im.putdata(colors)

    palette = Image.new("P", (1, 1))
    palette.putpalette(tuple(channel for color in colors for channel in color))
    quantized = im.quantize(palette=palette, dither=Image.Dither.NONE)

    assert quantized.tobytes() == bytes(range(256))
    assert quantized.convert("RGB").tobytes() == im.tobytes()


def test_quantize_duplicate_exact_palette_color_uses_first_index() -> None:
    color = (17, 34, 51)
    palette = Image.new("P", (1, 1))
    palette.putpalette(color * 2)

    im = Image.new("RGB", (1, 1), color)
    assert im.quantize(palette=palette, dither=Image.Dither.NONE).getpixel((0, 0)) == 0


def test_quantize_dither_diff() -> None:
    image = hopper()
    with Image.open("Tests/images/caption_6_33_22.png") as palette:
        palette_p = palette.convert("P")

    dither = image.quantize(dither=Image.Dither.FLOYDSTEINBERG, palette=palette_p)
    nodither = image.quantize(dither=Image.Dither.NONE, palette=palette_p)

    assert dither.tobytes() != nodither.tobytes()


@pytest.mark.parametrize(
    "method", (Image.Quantize.MEDIANCUT, Image.Quantize.MAXCOVERAGE)
)
def test_quantize_kmeans(method: Image.Quantize) -> None:
    im = hopper()
    no_kmeans = im.quantize(kmeans=0, method=method)
    kmeans = im.quantize(kmeans=1, method=method)
    assert kmeans.tobytes() != no_kmeans.tobytes()

    with pytest.raises(ValueError):
        im.quantize(kmeans=-1, method=method)


@skip_unless_feature("libimagequant")
def test_resize() -> None:
    im = hopper().resize((100, 100))
    converted = im.quantize(100, Image.Quantize.LIBIMAGEQUANT)
    colors = converted.getcolors()
    assert colors is not None
    assert len(colors) == 100


def test_colors() -> None:
    im = hopper()
    colors = 2
    converted = im.quantize(colors)
    assert converted.palette is not None
    assert len(converted.palette.palette) == colors * len("RGB")


def test_transparent_colors_equal() -> None:
    im = Image.new("RGBA", (1, 2), (0, 0, 0, 0))
    px = im.load()
    assert px is not None
    px[0, 1] = (255, 255, 255, 0)

    converted = im.quantize()
    converted_px = converted.load()
    assert converted_px is not None
    assert converted_px[0, 0] == converted_px[0, 1]


@pytest.mark.parametrize(
    "method, color",
    (
        (Image.Quantize.MEDIANCUT, (0, 0, 0)),
        (Image.Quantize.MAXCOVERAGE, (0, 0, 0)),
        (Image.Quantize.FASTOCTREE, (0, 0, 0)),
        (Image.Quantize.FASTOCTREE, (0, 0, 0, 0)),
    ),
)
def test_palette(method: Image.Quantize, color: tuple[int, ...]) -> None:
    im = Image.new("RGBA" if len(color) == 4 else "RGB", (1, 1), color)

    converted = im.quantize(method=method)
    assert converted.palette is not None
    assert converted.getpixel((0, 0)) == converted.palette.colors[color]


@pytest.mark.parametrize(
    "method", (Image.Quantize.MEDIANCUT, Image.Quantize.MAXCOVERAGE)
)
def test_large_cluster(method: Image.Quantize) -> None:
    # More than 2**32 // 255 pixels of a single colour,
    # so the channel sum no longer fits in 32 bits
    im = Image.new("RGB", (4200, 4100), (255, 255, 255))

    converted = im.quantize(2, method, kmeans=1)
    assert converted.convert("RGB").getpixel((0, 0)) == (255, 255, 255)


def test_small_palette() -> None:
    # Arrange
    im = hopper()

    colors = (255, 0, 0, 0, 0, 255)
    p = Image.new("P", (1, 1))
    p.putpalette(colors)

    # Act
    im = im.quantize(palette=p)

    # Assert
    quantized_colors = im.getcolors()
    assert quantized_colors is not None
    assert len(quantized_colors) == 2


def test_empty_palette() -> None:
    im = hopper()

    p = Image.new("P", (1, 1))
    assert p.palette is not None
    assert p.palette.palette == b""

    with pytest.raises(ValueError, match="empty palette"):
        im.quantize(palette=p)


@pytest.mark.parametrize(
    "mode, color",
    (
        ("L", 200),
        ("P", 1),
        ("RGB", (255, 0, 0)),
    ),
)
def test_transparency(mode: str, color: int | tuple[int, ...]) -> None:
    im = Image.new(mode, (2, 1))
    im.putpixel((0, 0), color)
    im.info["transparency"] = color

    converted = im.quantize()
    assert "transparency" not in converted.info
    assert converted.convert("RGBA").getchannel("A").getpixel((0, 0)) == 0


def test_transparency_palette() -> None:
    im = Image.new("RGB", (2, 1))
    im.putpixel((0, 0), (255, 0, 0))
    im.info["transparency"] = (255, 0, 0)

    p = Image.new("P", (1, 1))
    p.putpalette((0, 0, 0, 255, 0, 0))

    converted = im.quantize(palette=p)
    assert converted.info["transparency"] == (255, 0, 0)
