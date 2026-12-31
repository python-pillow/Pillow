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


@pytest.mark.parametrize("mode", ("RGB", "RGBA"))
def test_octree_quantize_fewer_colors_than_buckets(mode: str) -> None:
    # Three colors, each in a different bucket of the coarse color cube
    im = Image.new("RGB", (6, 1))
    colors = [(0, 0, 0)] * 3 + [(255, 255, 255)] * 2 + [(255, 255, 160)]
    for x, color in enumerate(colors):
        im.putpixel((x, 0), color)

    converted = im.convert(mode).quantize(2, Image.Quantize.FASTOCTREE)
    converted = converted.convert("RGB")

    # The least common color is given the nearest palette color,
    # not the most common color
    assert converted.getpixel((0, 0)) == (0, 0, 0)
    assert converted.getpixel((3, 0)) == (255, 255, 255)
    assert converted.getpixel((5, 0)) == (255, 255, 255)


def test_octree_quantize_fewer_alpha_values_than_buckets() -> None:
    alpha = [16] * 4 + [192] * 3 + [96, 120]
    im = Image.new("RGBA", (9, 1))
    im.putalpha(Image.frombytes("L", im.size, bytes(alpha)))

    converted = im.quantize(2, Image.Quantize.FASTOCTREE).convert("RGBA")

    # The average of 96 and 120 is nearer to 192 than to 16
    assert converted.getchannel("A").tobytes() == bytes([16] * 4 + [192] * 5)


def test_octree_quantize_single_color() -> None:
    # The sum of these pixel values is not exact as a 32-bit float
    im = Image.new("RGB", (755, 755), (255, 255, 255))
    converted = im.quantize(4, Image.Quantize.FASTOCTREE)
    assert converted.convert("RGB").getpixel((0, 0)) == (255, 255, 255)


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
