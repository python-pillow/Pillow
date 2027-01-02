from __future__ import annotations

from io import BytesIO

import pytest

from PIL import (
    ExifTags,
    Image,
    ImageDraw,
    ImageOps,
    ImageStat,
    PngImagePlugin,
    features,
)

from .helper import (
    assert_image_equal,
    assert_image_similar,
    assert_image_similar_tofile,
    hopper,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable


def test_sanity() -> None:
    ImageOps.autocontrast(hopper("L"))
    ImageOps.autocontrast(hopper("RGB"))

    ImageOps.autocontrast(hopper("L"), cutoff=10)
    ImageOps.autocontrast(hopper("L"), cutoff=(2, 10))
    ImageOps.autocontrast(hopper("L"), ignore=[0, 255])
    ImageOps.autocontrast(hopper("L"), mask=hopper("L"))
    ImageOps.autocontrast(hopper("L"), preserve_tone=True)

    ImageOps.colorize(hopper("L"), (0, 0, 0), (255, 255, 255))
    ImageOps.colorize(hopper("L"), "black", "white")

    ImageOps.pad(hopper("L"), (128, 128))
    ImageOps.pad(hopper("RGB"), (128, 128))

    ImageOps.contain(hopper("L"), (128, 128))
    ImageOps.contain(hopper("RGB"), (128, 128))

    ImageOps.cover(hopper("L"), (128, 128))
    ImageOps.cover(hopper("RGB"), (128, 128))

    ImageOps.crop(hopper("L"), 1)
    ImageOps.crop(hopper("RGB"), 1)

    ImageOps.equalize(hopper("L"))
    ImageOps.equalize(hopper("RGB"))

    ImageOps.expand(hopper("L"), 1)
    ImageOps.expand(hopper("RGB"), 1)
    ImageOps.expand(hopper("L"), 2, "blue")
    ImageOps.expand(hopper("RGB"), 2, "blue")

    ImageOps.fit(hopper("L"), (128, 128))
    ImageOps.fit(hopper("RGB"), (128, 128))

    ImageOps.flip(hopper("L"))
    ImageOps.flip(hopper("RGB"))

    ImageOps.grayscale(hopper("L"))
    ImageOps.grayscale(hopper("RGB"))

    ImageOps.invert(hopper("1"))
    ImageOps.invert(hopper("L"))
    ImageOps.invert(hopper("RGB"))

    ImageOps.mirror(hopper("L"))
    ImageOps.mirror(hopper("RGB"))

    ImageOps.posterize(hopper("L"), 4)
    ImageOps.posterize(hopper("RGB"), 4)

    for mode in ("L", "RGB"):
        im = hopper(mode)
        ImageOps.solarize(im)

        ImageOps.exif_transpose(im)

        ImageOps.sepia(im)

        ImageOps.neon(im)


def test_sobel() -> None:
    im = Image.new("L", (6, 4))
    im.paste(30, (3, 0, 6, 4))
    im.paste(200, (5, 0, 6, 4))

    edges = ImageOps._sobel(im)

    # Next to a step, the result is the step times 4, the sum of one side of Kx.
    # So 4 * 30 = 120 next to the step from 0 to 30, while next to the step from
    # 30 to 200, 4 * (200 - 30) = 680 is clipped to 255. The border stays 0.
    row = [0, 0, 120, 120, 255, 0]
    assert edges.tobytes() == bytes([0] * 6 + row * 2 + [0] * 6)

    # Mirrored and rotated edges go through the other three kernels
    for method in Image.Transpose:
        assert_image_equal(
            ImageOps._sobel(im.transpose(method)), edges.transpose(method)
        )


@pytest.mark.parametrize("mode", ("L", "RGB"))
def test_deform(mode: str) -> None:
    class Deformer(ImageOps.SupportsGetMesh):
        def getmesh(
            self, im: Image.Image
        ) -> list[
            tuple[
                tuple[int, int, int, int], tuple[int, int, int, int, int, int, int, int]
            ]
        ]:
            w, h = im.size
            return [((0, 0, w, h), (0, 0, 0, h, w, h, w, 0))]

    deformer = Deformer()

    im = hopper(mode)
    assert_image_equal(ImageOps.deform(im, deformer), im)


@pytest.mark.parametrize(
    "border, expected_box",
    (
        (1, (1, 1, 127, 127)),
        ((1, 2), (1, 2, 127, 126)),
        ((1, 2, 3, 4), (1, 2, 125, 124)),
    ),
)
def test_crop(
    border: int | tuple[int, ...], expected_box: tuple[int, int, int, int]
) -> None:
    im = hopper()
    assert_image_equal(ImageOps.crop(im, border), im.crop(expected_box))


def test_zero() -> None:
    def _check(
        size: tuple[int, int],
        operation: Callable[[Image.Image], Image.Image],
        expected_size: tuple[int, int],
    ) -> None:
        im = Image.new("P", size)
        im.putpalette(list(range(256)) * 3)
        im.info["transparency"] = 0
        new_im = operation(im)
        assert new_im.getpalette(None) == im.getpalette(None)
        assert new_im.info["transparency"] == 0
        assert new_im.size == expected_size

    _check((5, 5), lambda im: ImageOps.fit(im, (0, 5)), (0, 5))
    _check((5, 0), lambda im: ImageOps.fit(im, (5, 5)), (5, 5))
    _check((5, 5), lambda im: ImageOps.fit(im, (10, 0)), (10, 0))

    _check((1, 10), lambda im: ImageOps.contain(im, (5, 5)), (0, 5))
    _check((10, 1), lambda im: ImageOps.contain(im, (5, 5)), (5, 0))
    _check((10, 0), lambda im: ImageOps.contain(im, (5, 5)), (5, 0))
    _check((5, 5), lambda im: ImageOps.contain(im, (2, 0)), (0, 0))

    _check((0, 10), lambda im: ImageOps.cover(im, (5, 5)), (0, 5))
    _check((10, 0), lambda im: ImageOps.cover(im, (5, 5)), (5, 0))
    _check((5, 5), lambda im: ImageOps.cover(im, (2, 0)), (2, 2))

    _check((10, 1), lambda im: ImageOps.scale(im, 0.4), (4, 0))
    _check((1, 10), lambda im: ImageOps.scale(im, 0.4), (0, 4))


def test_1pxfit() -> None:
    # Division by zero in equalize if image is 1 pixel high
    newimg = ImageOps.fit(hopper("RGB").resize((1, 1)), (35, 35))
    assert newimg.size == (35, 35)

    newimg = ImageOps.fit(hopper("RGB").resize((1, 100)), (35, 35))
    assert newimg.size == (35, 35)

    newimg = ImageOps.fit(hopper("RGB").resize((100, 1)), (35, 35))
    assert newimg.size == (35, 35)


def test_fit_same_ratio() -> None:
    # The ratio for this image is 1000.0 / 755 = 1.3245033112582782
    # If the ratios are not acknowledged to be the same,
    # and Pillow attempts to adjust the width to
    # 1.3245033112582782 * 755 = 1000.0000000000001
    # then centering this greater width causes a negative x offset when cropping
    with Image.new("RGB", (1000, 755)) as im:
        new_im = ImageOps.fit(im, (1000, 755))
        assert new_im.size == (1000, 755)


@pytest.mark.parametrize("new_size", ((256, 256), (512, 256), (256, 512)))
def test_contain(new_size: tuple[int, int]) -> None:
    im = hopper()
    new_im = ImageOps.contain(im, new_size)
    assert new_im.size == (256, 256)


def test_contain_round() -> None:
    im = Image.new("1", (43, 63), 1)
    new_im = ImageOps.contain(im, (5, 7))
    assert new_im.width == 5

    im = Image.new("1", (63, 43), 1)
    new_im = ImageOps.contain(im, (7, 5))
    assert new_im.height == 5


@pytest.mark.parametrize(
    "image_name, expected_size",
    (
        ("colr_bungee.png", (1024, 256)),  # landscape
        ("imagedraw_stroke_multiline.png", (256, 640)),  # portrait
        ("hopper.png", (256, 256)),  # square
    ),
)
def test_cover(image_name: str, expected_size: tuple[int, int]) -> None:
    with Image.open("Tests/images/" + image_name) as im:
        new_im = ImageOps.cover(im, (256, 256))
        assert new_im.size == expected_size


def test_cover_decompression_bomb(monkeypatch: pytest.MonkeyPatch) -> None:
    # An extreme aspect ratio should not lead to a very large image
    for size in ((1, 100_000), (100_000, 1)):
        im = Image.new("L", size)
        with pytest.raises(Image.DecompressionBombError):
            ImageOps.cover(im, (256, 256))

    # But if the image has the same aspect ratio as the requested size,
    # then this will be the size the user asked for, so allow it
    im = hopper()
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    assert ImageOps.cover(im, (64, 64)).size == (64, 64)


@pytest.mark.parametrize("size", ((-1, 0), (0, -1), (-1, -1)))
def test_negative_size(size: tuple[int, int]) -> None:
    im = Image.new("L", (1, 1))
    with pytest.raises(ValueError, match="Width and height must be >= 0"):
        ImageOps.contain(im, size)
    with pytest.raises(ValueError, match="Width and height must be >= 0"):
        ImageOps.cover(im, size)


def test_pad() -> None:
    # Same ratio
    im = hopper()
    new_size = (im.width * 2, im.height * 2)
    new_im = ImageOps.pad(im, new_size)
    assert new_im.size == new_size

    for label, color, new_size in [
        ("h", None, (im.width * 4, im.height * 2)),
        ("v", "#f00", (im.width * 2, im.height * 4)),
    ]:
        for i, centering in enumerate([(0, 0), (0.5, 0.5), (1, 1)]):
            new_im = ImageOps.pad(im, new_size, color=color, centering=centering)
            assert new_im.size == new_size

            assert_image_similar_tofile(
                new_im, "Tests/images/imageops_pad_" + label + "_" + str(i) + ".jpg", 6
            )


def test_pad_round() -> None:
    im = Image.new("1", (1, 1), 1)
    new_im = ImageOps.pad(im, (4, 1))
    assert new_im.getpixel((2, 0)) == 1

    new_im = ImageOps.pad(im, (1, 4))
    assert new_im.getpixel((0, 2)) == 1


def test_pad_palette() -> None:
    with Image.open("Tests/images/p_16.tga") as im:
        im_padded = ImageOps.pad(im, (im.width * 2, im.height), color=(255, 0, 0))
        im_rgb = im_padded.convert("RGB")

        # Verify that the left and right sides are now red
        px = im_rgb.load()
        assert px is not None
        for y in range(im_rgb.height):
            for x in range(im.width // 2):
                assert px[x, y] == (255, 0, 0)
                assert px[im_rgb.width - 1 - x, y] == (255, 0, 0)

        im_cropped = im_rgb.crop((im.width * 0.5, 0, im.width * 1.5, im.height))
        assert_image_equal(im_cropped, im.convert("RGB"))


@pytest.mark.parametrize("mode", ("P", "PA"))
def test_palette(mode: str) -> None:
    im = hopper(mode)

    # Expand
    expanded_im = ImageOps.expand(im)
    assert_image_equal(im.convert("RGB"), expanded_im.convert("RGB"))

    # Pad
    padded_im = ImageOps.pad(im, (256, 128), centering=(0, 0))
    assert_image_equal(
        im.convert("RGB"), padded_im.convert("RGB").crop((0, 0, 128, 128))
    )


@pytest.mark.parametrize("color", ("red", (255, 0, 0), (255, 0, 0, 255)))
def test_pa_color(color: str | tuple[int, ...]) -> None:
    im = hopper("PA")

    # Expand
    expanded_im = ImageOps.expand(im, 1, color)
    assert expanded_im.convert("RGBA").getpixel((0, 0)) == (255, 0, 0, 255)

    # Pad
    padded_im = ImageOps.pad(im, (256, 128), color=color)
    assert padded_im.convert("RGBA").getpixel((0, 0)) == (255, 0, 0, 255)


def test_rgba_palette() -> None:
    im = Image.new("P", (1, 1))

    red = (255, 0, 0, 255)
    translucent_black = (0, 0, 0, 127)
    im.putpalette(red + translucent_black, "RGBA")

    expanded_im = ImageOps.expand(im, 1, 1)

    palette = expanded_im.palette
    assert palette is not None
    assert palette.mode == "RGBA"
    assert expanded_im.convert("RGBA").getpixel((0, 0)) == translucent_black


def test_info() -> None:
    im = Image.new("P", (1, 1))
    im.info["transparency"] = 0
    im.info["icc_profile"] = b"test"

    expanded_im = ImageOps.expand(im, 1, "blue")
    assert expanded_im.info["transparency"] == 0
    expanded_im_rgba = expanded_im.convert("RGBA")
    assert expanded_im_rgba.getpixel((0, 0)) == (0, 0, 255, 255)
    assert expanded_im_rgba.getpixel((1, 1)) == (0, 0, 0, 0)
    assert expanded_im.info["icc_profile"] == b"test"

    padded_im = ImageOps.pad(im, (3, 1), color="blue")
    assert padded_im.info["transparency"] == 0
    padded_im_rgba = padded_im.convert("RGBA")
    assert padded_im_rgba.getpixel((0, 0)) == (0, 0, 255, 255)
    assert padded_im_rgba.getpixel((1, 0)) == (0, 0, 0, 0)
    assert padded_im.info["icc_profile"] == b"test"


def test_pil163() -> None:
    # Division by zero in equalize if < 255 pixels in image (@PIL163)

    i = hopper("RGB").resize((15, 16))

    ImageOps.equalize(i.convert("L"))
    ImageOps.equalize(i.convert("P"))
    ImageOps.equalize(i.convert("RGB"))


def test_scale() -> None:
    # Test the scaling function
    i = hopper("L").resize((50, 50))

    with pytest.raises(ValueError):
        ImageOps.scale(i, -1)

    newimg = ImageOps.scale(i, 1)
    assert newimg.size == (50, 50)

    newimg = ImageOps.scale(i, 2)
    assert newimg.size == (100, 100)

    newimg = ImageOps.scale(i, 0.5)
    assert newimg.size == (25, 25)


@pytest.mark.parametrize("border", (10, (1, 2, 3, 4)))
def test_expand_palette(border: int | tuple[int, int, int, int]) -> None:
    with Image.open("Tests/images/p_16.tga") as im:
        im_expanded = ImageOps.expand(im, border, (255, 0, 0))

        if isinstance(border, int):
            left = top = right = bottom = border
        else:
            left, top, right, bottom = border
        px = im_expanded.convert("RGB").load()
        assert px is not None
        for x in range(im_expanded.width):
            for b in range(top):
                assert px[x, b] == (255, 0, 0)
            for b in range(bottom):
                assert px[x, im_expanded.height - 1 - b] == (255, 0, 0)
        for y in range(im_expanded.height):
            for b in range(left):
                assert px[b, y] == (255, 0, 0)
            for b in range(right):
                assert px[im_expanded.width - 1 - b, y] == (255, 0, 0)

        im_cropped = im_expanded.crop(
            (left, top, im_expanded.width - right, im_expanded.height - bottom)
        )
        assert_image_equal(im_cropped, im)


@pytest.mark.parametrize("border", ((1,), (1, 2, 3), (1, 2, 3, 4, 5)))
def test_expand_invalid_border(border: tuple[int, ...]) -> None:
    im = Image.new("1", (1, 1))
    with pytest.raises(ValueError):
        ImageOps.expand(im, border)


def test_colorize_2color() -> None:
    # Test the colorizing function with 2-color functionality

    # Open test image (256px by 10px, black to white)
    with Image.open("Tests/images/bw_gradient.png") as im:
        im_l = im.convert("L")

    # Create image with original 2-color functionality
    im_test = ImageOps.colorize(im_l, "red", "green")

    # Test output image (2-color)
    assert im_test.getpixel((0, 1)) == pytest.approx(
        (255, 0, 0), abs=1
    ), "black test pixel incorrect"
    assert im_test.getpixel((127, 1)) == pytest.approx(
        (127, 63, 0), abs=1
    ), "mid test pixel incorrect"
    assert im_test.getpixel((255, 1)) == pytest.approx(
        (0, 127, 0), abs=1
    ), "white test pixel incorrect"


def test_colorize_2color_offset() -> None:
    # Test the colorizing function with 2-color functionality and offset

    # Open test image (256px by 10px, black to white)
    with Image.open("Tests/images/bw_gradient.png") as im:
        im_l = im.convert("L")

    # Create image with original 2-color functionality with offsets
    im_test = ImageOps.colorize(
        im_l, black="red", white="green", blackpoint=50, whitepoint=100
    )

    # Test output image (2-color) with offsets
    assert im_test.getpixel((25, 1)) == pytest.approx(
        (255, 0, 0), abs=1
    ), "black test pixel incorrect"
    assert im_test.getpixel((75, 1)) == pytest.approx(
        (127, 63, 0), abs=1
    ), "mid test pixel incorrect"
    assert im_test.getpixel((125, 1)) == pytest.approx(
        (0, 127, 0), abs=1
    ), "white test pixel incorrect"


def test_colorize_3color_offset() -> None:
    # Test the colorizing function with 3-color functionality and offset

    # Open test image (256px by 10px, black to white)
    with Image.open("Tests/images/bw_gradient.png") as im:
        im_l = im.convert("L")

    # Create image with new three color functionality with offsets
    im_test = ImageOps.colorize(
        im_l,
        black="red",
        white="green",
        mid="blue",
        blackpoint=50,
        whitepoint=200,
        midpoint=100,
    )

    # Test output image (3-color) with offsets
    assert im_test.getpixel((25, 1)) == pytest.approx(
        (255, 0, 0), abs=1
    ), "black test pixel incorrect"
    assert im_test.getpixel((75, 1)) == pytest.approx(
        (127, 0, 127), abs=1
    ), "low-mid test pixel incorrect"
    assert im_test.getpixel((100, 1)) == pytest.approx(
        (0, 0, 255), abs=1
    ), "mid incorrect"
    assert im_test.getpixel((150, 1)) == pytest.approx(
        (0, 63, 127), abs=1
    ), "high-mid test pixel incorrect"
    assert im_test.getpixel((225, 1)) == pytest.approx(
        (0, 127, 0), abs=1
    ), "white test pixel incorrect"


def test_colorize_invalid_mode() -> None:
    with pytest.raises(ValueError, match="mode must be L, not RGB"):
        ImageOps.colorize(hopper("RGB"), "black", "white")


@pytest.mark.parametrize("bits", (0, 9))
def test_posterize_invalid_bits(bits: int) -> None:
    with pytest.raises(ValueError, match="bits must be between or equal to 1 and 8"):
        ImageOps.posterize(hopper("L"), bits)


@pytest.mark.parametrize("blackpoint, whitepoint", ((-1, 255), (0, 256), (200, 50)))
def test_colorize_invalid_points(blackpoint: int, whitepoint: int) -> None:
    with pytest.raises(ValueError, match="blackpoint and whitepoint must each be"):
        ImageOps.colorize(
            hopper("L"), "black", "white", blackpoint=blackpoint, whitepoint=whitepoint
        )


@pytest.mark.parametrize("midpoint", (100, 200))
def test_colorize_invalid_midpoint(midpoint: int) -> None:
    with pytest.raises(ValueError, match="midpoint must be between or equal to"):
        ImageOps.colorize(
            hopper("L"),
            "black",
            "white",
            mid="blue",
            blackpoint=125,
            midpoint=midpoint,
            whitepoint=175,
        )


def test_exif_transpose() -> None:
    exts = [".jpg"]
    if features.check("webp"):
        exts.append(".webp")
    for ext in exts:
        with Image.open("Tests/images/hopper" + ext) as base_im:

            def check(orientation_im: Image.Image) -> None:
                for im in [
                    orientation_im,
                    orientation_im.copy(),
                ]:  # ImageFile  # Image
                    if orientation_im is base_im:
                        assert "exif" not in im.info
                    else:
                        original_exif = im.info["exif"]
                    transposed_im = ImageOps.exif_transpose(im)
                    assert_image_similar(base_im, transposed_im, 17)
                    if orientation_im is base_im:
                        assert "exif" not in im.info
                    else:
                        assert transposed_im.info["exif"] != original_exif

                        assert 0x0112 in im.getexif()
                        assert 0x0112 not in transposed_im.getexif()

                    # Repeat the operation to test that it does not keep transposing
                    transposed_im2 = ImageOps.exif_transpose(transposed_im)
                    assert_image_equal(transposed_im2, transposed_im)

            check(base_im)
            for i in range(2, 9):
                with Image.open(
                    "Tests/images/hopper_orientation_" + str(i) + ext
                ) as orientation_im:
                    check(orientation_im)

    # Orientation from "XML:com.adobe.xmp" info key
    for suffix in ("", "_exiftool"):
        with Image.open("Tests/images/xmp_tags_orientation" + suffix + ".png") as im:
            assert im.getexif()[0x0112] == 3

            transposed_im = ImageOps.exif_transpose(im)
            assert 0x0112 not in transposed_im.getexif()

            transposed_im._reload_exif()
            assert 0x0112 not in transposed_im.getexif()

    # Orientation from "Raw profile type exif" info key
    # This test image has been manually hexedited from exif_imagemagick.png
    # to have a different orientation
    with Image.open("Tests/images/exif_imagemagick_orientation.png") as im:
        assert im.getexif()[0x0112] == 3

        transposed_im = ImageOps.exif_transpose(im)
        assert 0x0112 not in transposed_im.getexif()

    # Orientation set directly on Image.Exif
    im1 = hopper()
    im1.getexif()[0x0112] = 3
    transposed_im = ImageOps.exif_transpose(im1)
    assert 0x0112 not in transposed_im.getexif()


def test_exif_transpose_xml_without_xmp() -> None:
    with Image.open("Tests/images/xmp_tags_orientation.png") as im:
        assert im.getexif()[0x0112] == 3
        assert "XML:com.adobe.xmp" in im.info

        del im.info["xmp"]
        transposed_im = ImageOps.exif_transpose(im)
        assert 0x0112 not in transposed_im.getexif()


@pytest.mark.parametrize("format", ("JPEG", "PNG"))
@pytest.mark.parametrize("quote", ('"', "'"))
def test_exif_transpose_xmp_attribute(format: str, quote: str) -> None:
    xmp = (
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:tiff="http://ns.adobe.com/tiff/1.0/">'
        f'<rdf:Description tiff:Orientation={quote}6{quote} tiff:ImageWidth="3"/>'
        "</rdf:RDF>"
    )
    im = Image.new("RGB", (3, 2))
    buffer = BytesIO()
    if format == "PNG":
        metadata = PngImagePlugin.PngInfo()
        metadata.add_itxt("XML:com.adobe.xmp", xmp)
        im.save(buffer, format, pnginfo=metadata)
    else:
        im.save(buffer, format, xmp=xmp.encode())

    with Image.open(buffer) as reopened:
        transposed = ImageOps.exif_transpose(reopened)
        assert transposed.size == (2, 3)
        assert ExifTags.Base.Orientation not in transposed.getexif()
        assert reopened.getexif()[ExifTags.Base.Orientation] == 6

        key = "XML:com.adobe.xmp" if format == "PNG" else "xmp"
        expected = xmp.replace(f"tiff:Orientation={quote}6{quote}", "")
        assert transposed.info[key] == (
            expected if format == "PNG" else expected.encode()
        )


def test_exif_transpose_raw_profile() -> None:
    exif = Image.Exif()
    exif[0x0112] = 3
    exif[ExifTags.Base.UserComment] = "Pillow"
    data = exif.tobytes()

    im = Image.new("1", (1, 1))
    im.info["Raw profile type exif"] = f"\nexif\n{len(data):8}\n{data.hex()}\n"
    assert im.getexif()[0x0112] == 3

    # Assert that the updated info is still present after transposing and copying
    transposed_im = ImageOps.exif_transpose(im)
    transposed_exif = transposed_im.copy().getexif()
    assert 0x0112 not in transposed_exif
    assert transposed_exif[ExifTags.Base.UserComment] == "Pillow"


def test_exif_transpose_in_place() -> None:
    with Image.open("Tests/images/orientation_rectangle.jpg") as im:
        assert im.size == (2, 1)
        assert im.getexif()[0x0112] == 8
        expected = im.rotate(90, expand=True)

        ImageOps.exif_transpose(im, in_place=True)
        assert im.size == (1, 2)
        assert 0x0112 not in im.getexif()
        assert_image_equal(im, expected)


def test_autocontrast_unsupported_mode() -> None:
    im = Image.new("RGBA", (1, 1))
    with pytest.raises(OSError):
        ImageOps.autocontrast(im)


def test_autocontrast_cutoff() -> None:
    # Test the cutoff argument of autocontrast
    with Image.open("Tests/images/bw_gradient.png") as img:

        def autocontrast(cutoff: int | tuple[int, int]) -> list[int]:
            return ImageOps.autocontrast(img, cutoff).histogram()

        assert autocontrast(10) == autocontrast((10, 10))
        assert autocontrast(10) != autocontrast((1, 10))


@pytest.mark.parametrize("cutoff", ((), (10,), (10, 10, 10)))
def test_autocontrast_invalid_cutoff(cutoff: tuple[int, ...]) -> None:
    im = Image.new("L", (1, 1))
    with pytest.raises(ValueError, match="cutoff must be either a tuple"):
        ImageOps.autocontrast(im, cutoff=cutoff)  # type: ignore[arg-type]


@pytest.mark.parametrize("cutoff", (-1, 101, (-1, 10), (10, 101)))
def test_autocontrast_cutoff_out_of_range(cutoff: int | tuple[int, int]) -> None:
    im = Image.new("L", (1, 1))
    with pytest.raises(
        ValueError, match="cutoff must be between or equal to 0 and 100"
    ):
        ImageOps.autocontrast(im, cutoff=cutoff)


@pytest.mark.parametrize("ignore", (-1, 256, [0, -1], [0, 256]))
def test_autocontrast_invalid_ignore(ignore: int | list[int]) -> None:
    im = Image.new("L", (1, 1))
    with pytest.raises(
        ValueError, match="ignore must be between or equal to 0 and 255"
    ):
        ImageOps.autocontrast(im, ignore=ignore)


def test_autocontrast_lightest() -> None:
    im = Image.new("L", (2, 1))
    im.putpixel((1, 0), 25)

    assert ImageOps.autocontrast(im).getpixel((1, 0)) == 255


def test_autocontrast_mask_toy_input() -> None:
    # Test the mask argument of autocontrast
    with Image.open("Tests/images/bw_gradient.png") as img:
        rect_mask = Image.new("L", img.size, 0)
        draw = ImageDraw.Draw(rect_mask)
        x0 = img.size[0] // 4
        y0 = img.size[1] // 4
        x1 = 3 * img.size[0] // 4
        y1 = 3 * img.size[1] // 4
        draw.rectangle((x0, y0, x1, y1), fill=255)

        result = ImageOps.autocontrast(img, mask=rect_mask)
        result_nomask = ImageOps.autocontrast(img)

        assert result != result_nomask
        assert ImageStat.Stat(result, mask=rect_mask).median == [127]
        assert ImageStat.Stat(result_nomask).median == [128]


def test_autocontrast_mask_real_input() -> None:
    # Test the autocontrast with a rectangular mask
    with Image.open("Tests/images/iptc.jpg") as img:
        rect_mask = Image.new("L", img.size, 0)
        draw = ImageDraw.Draw(rect_mask)
        x0, y0 = img.size[0] // 2, img.size[1] // 2
        x1, y1 = img.size[0] - 40, img.size[1]
        draw.rectangle((x0, y0, x1, y1), fill=255)

        result = ImageOps.autocontrast(img, mask=rect_mask)
        result_nomask = ImageOps.autocontrast(img)

        assert result_nomask != result
        assert ImageStat.Stat(result, mask=rect_mask).median == pytest.approx(
            (195, 202, 184), abs=2
        ), "autocontrast with mask pixel incorrect"
        assert ImageStat.Stat(result_nomask).median == pytest.approx(
            (119, 106, 79), abs=2
        ), "autocontrast without mask pixel incorrect"


def test_autocontrast_preserve_tone() -> None:
    def autocontrast(mode: str, preserve_tone: bool) -> list[int]:
        im = hopper(mode)
        return ImageOps.autocontrast(im, preserve_tone=preserve_tone).histogram()

    assert autocontrast("RGB", True) != autocontrast("RGB", False)
    assert autocontrast("L", True) == autocontrast("L", False)


def test_autocontrast_preserve_gradient() -> None:
    gradient = Image.linear_gradient("L")

    # test with a grayscale gradient that extends to 0,255.
    # Should be a noop.
    out = ImageOps.autocontrast(gradient, cutoff=0, preserve_tone=True)

    assert_image_equal(gradient, out)

    # cutoff the top and bottom
    # autocontrast should make the first and last histogram entries equal
    # and, with rounding, should be 10% of the image pixels
    out = ImageOps.autocontrast(gradient, cutoff=10, preserve_tone=True)
    hist = out.histogram()
    assert hist[0] == hist[-1]
    assert hist[-1] == 256 * round(256 * 0.10)

    # in rgb
    img = gradient.convert("RGB")
    out = ImageOps.autocontrast(img, cutoff=0, preserve_tone=True)
    assert_image_equal(img, out)


@pytest.mark.parametrize(
    "color", ((255, 255, 255), (127, 255, 0), (127, 127, 127), (0, 0, 0))
)
def test_autocontrast_preserve_one_color(color: tuple[int, int, int]) -> None:
    img = Image.new("RGB", (10, 10), color)

    # single color images shouldn't change
    out = ImageOps.autocontrast(img, cutoff=0, preserve_tone=True)
    assert_image_equal(img, out)  # single color, no cutoff

    # even if there is a cutoff
    out = ImageOps.autocontrast(
        img, cutoff=10, preserve_tone=True
    )  # single color 10 cutoff
    assert_image_equal(img, out)


@pytest.mark.parametrize(
    "operation",
    (
        ImageOps.invert,
        lambda im: ImageOps.posterize(im, 3),
        ImageOps.solarize,
    ),
)
def test_palette_operation(operation: Callable[[Image.Image], Image.Image]) -> None:
    im = hopper("P")
    result = operation(im)

    assert result.mode == "P"
    assert_image_equal(result.convert("RGB"), operation(im.convert("RGB")))


def test_palette_operation_keeps_alpha() -> None:
    im = Image.new("P", (1, 2))
    im.putpalette((0, 0, 0, 0, 255, 0, 0, 128), "RGBA")
    im.putpixel((0, 1), 1)

    result = ImageOps.invert(im)

    palette = result.getpalette("RGBA")
    assert palette is not None
    assert palette == [255, 255, 255, 0, 0, 255, 255, 128]


@pytest.mark.parametrize(
    "mode, transparent, opaque",
    (
        ("1", 0, 255),
        ("L", 31, 224),
        ("RGB", (1, 12, 32), (254, 243, 223)),
    ),
)
def test_invert_keeps_transparent_pixels(
    mode: str, transparent: int | tuple[int, ...], opaque: int | tuple[int, ...]
) -> None:
    im = Image.new(mode, (2, 1), transparent)
    im.putpixel((1, 0), opaque)
    im.info["transparency"] = transparent

    result = ImageOps.invert(im)

    assert result.mode == mode
    assert result.get_flattened_data() == (opaque, transparent)
    assert result.info["transparency"] == opaque


def test_palette_histogram_operation_not_supported() -> None:
    im = hopper("P")
    with pytest.raises(NotImplementedError, match="mode P support coming soon"):
        ImageOps.autocontrast(im)
