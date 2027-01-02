from __future__ import annotations

import zlib
from io import BytesIO

import pytest

from PIL import Image, ImageSequence, PngImagePlugin
from PIL.PngImagePlugin import o16, o32

from .helper import assert_image_equal

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path


# APNG browser support tests and fixtures via:
# https://philip.html5.org/tests/apng/tests.html
# (referenced from https://wiki.mozilla.org/APNG_Specification)
def test_apng_basic() -> None:
    with Image.open("Tests/images/apng/single_frame.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert not im.is_animated
        assert im.n_frames == 1
        assert im.get_format_mimetype() == "image/apng"
        assert im.info.get("default_image") is None
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/single_frame_default.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.is_animated
        assert im.n_frames == 2
        assert im.get_format_mimetype() == "image/apng"
        assert im.info.get("default_image")
        assert im.getpixel((0, 0)) == (255, 0, 0, 255)
        assert im.getpixel((64, 32)) == (255, 0, 0, 255)
        im.seek(1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

        # test out of bounds seek
        with pytest.raises(EOFError):
            im.seek(2)

        im.seek(0)
        with pytest.raises(ValueError, match="cannot seek to frame 2"):
            im._seek(2)

        # test rewind support
        assert im.getpixel((0, 0)) == (255, 0, 0, 255)
        assert im.getpixel((64, 32)) == (255, 0, 0, 255)
        im.seek(1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


@pytest.mark.parametrize(
    "filename",
    ("Tests/images/apng/split_fdat.png", "Tests/images/apng/split_fdat_zero_chunk.png"),
)
def test_apng_fdat(filename: str) -> None:
    with Image.open(filename) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_dispose() -> None:
    with Image.open("Tests/images/apng/dispose_op_none.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/dispose_op_background.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 0, 0, 0)
        assert im.getpixel((64, 32)) == (0, 0, 0, 0)

    with Image.open("Tests/images/apng/dispose_op_background_final.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/dispose_op_previous.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/dispose_op_previous_final.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/dispose_op_previous_first.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 0, 0, 0)
        assert im.getpixel((64, 32)) == (0, 0, 0, 0)


def test_apng_dispose_region() -> None:
    with Image.open("Tests/images/apng/dispose_op_none_region.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/dispose_op_background_before_region.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 0, 0, 0)
        assert im.getpixel((64, 32)) == (0, 0, 0, 0)

    with Image.open("Tests/images/apng/dispose_op_background_region.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 0, 255, 255)
        assert im.getpixel((64, 32)) == (0, 0, 0, 0)

    with Image.open("Tests/images/apng/dispose_op_previous_region.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_dispose_op_previous_frame() -> None:
    # Test that the dispose settings being used are from the previous frame
    #
    # Image created with:
    # red = Image.new("RGBA", (128, 64), (255, 0, 0, 255))
    # green = red.copy()
    # green.paste(Image.new("RGBA", (64, 32), (0, 255, 0, 255)))
    # blue = red.copy()
    # blue.paste(Image.new("RGBA", (64, 32), (0, 255, 0, 255)), (64, 32))
    #
    # red.save(
    #     "Tests/images/apng/dispose_op_previous_frame.png",
    #     save_all=True,
    #     append_images=[green, blue],
    #     disposal=[
    #         PngImagePlugin.Disposal.OP_NONE,
    #         PngImagePlugin.Disposal.OP_PREVIOUS,
    #         PngImagePlugin.Disposal.OP_PREVIOUS
    #     ],
    # )
    with Image.open("Tests/images/apng/dispose_op_previous_frame.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (255, 0, 0, 255)


@pytest.mark.parametrize(
    "filename", ("dispose_op_previous.png", "dispose_op_previous_region.png")
)
def test_apng_dispose_op_previous_load_each_frame(filename: str) -> None:
    # Loading each frame before seeking should not change the result
    with Image.open("Tests/images/apng/" + filename) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        for i in range(im.n_frames):
            im.seek(i)
            im.load()
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_dispose_op_background_p_mode() -> None:
    with Image.open("Tests/images/apng/dispose_op_background_p_mode.png") as im:
        im.seek(1)
        im.load()
        assert im.size == (128, 64)


def _create_apng(size: tuple[int, int]) -> BytesIO:
    b = BytesIO()
    b.write(PngImagePlugin._MAGIC)
    PngImagePlugin.putchunk(
        b, b"IHDR", o32(size[0]), o32(size[1]), b"\x08\x06\x00\x00\x00"
    )
    PngImagePlugin.putchunk(b, b"acTL", o32(2), o32(0))
    PngImagePlugin.putchunk(
        b,
        b"fcTL",
        o32(0),
        o32(1),
        o32(1),
        o32(0),
        o32(0),
        o16(1),
        o16(10),
        bytes([PngImagePlugin.Disposal.OP_BACKGROUND, PngImagePlugin.Blend.OP_SOURCE]),
    )
    return b


def test_apng_dispose_op_background_decompression_bomb() -> None:
    b = _create_apng((2**31 - 1, 1))
    PngImagePlugin.putchunk(b, b"IDAT")

    with pytest.raises(Image.DecompressionBombError):
        Image.open(b)


def test_apng_duplicate_ihdr() -> None:
    b = _create_apng((2, 2))
    PngImagePlugin.putchunk(b, b"IDAT", zlib.compress(b"\x00" * 5))

    # A later IHDR chunk should not change the image size
    PngImagePlugin.putchunk(b, b"IHDR", o32(4), o32(2), b"\x08\x06\x00\x00\x00")
    # Frame width larger than original image width, but smaller than second IHDR width
    PngImagePlugin.putchunk(b, b"fcTL", o32(1), o32(3), b"\x00" * 18)

    with Image.open(b) as im:
        assert im.size == (2, 2)
        with pytest.raises(SyntaxError, match="APNG contains invalid frames"):
            im.seek(1)


def test_apng_blend() -> None:
    with Image.open("Tests/images/apng/blend_op_source_solid.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/blend_op_source_transparent.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 0, 0, 0)
        assert im.getpixel((64, 32)) == (0, 0, 0, 0)

    with Image.open("Tests/images/apng/blend_op_source_near_transparent.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 2)
        assert im.getpixel((64, 32)) == (0, 255, 0, 2)

    with Image.open("Tests/images/apng/blend_op_over.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/blend_op_over_near_transparent.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_blend_transparency() -> None:
    with Image.open("Tests/images/blend_transparency.png") as im:
        im.seek(1)
        assert im.getpixel((0, 0)) == (255, 0, 0)


def test_apng_chunk_order() -> None:
    with Image.open("Tests/images/apng/fctl_actl.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_delay() -> None:
    with Image.open("Tests/images/apng/delay.png") as im:
        im.seek(1)
        assert im.info.get("duration") == 500.0
        im.seek(2)
        assert im.info.get("duration") == 1000.0
        im.seek(3)
        assert im.info.get("duration") == 500.0
        im.seek(4)
        assert im.info.get("duration") == 1000.0

    with Image.open("Tests/images/apng/delay_round.png") as im:
        im.seek(1)
        assert im.info.get("duration") == 500.0
        im.seek(2)
        assert im.info.get("duration") == 1000.0

    with Image.open("Tests/images/apng/delay_short_max.png") as im:
        im.seek(1)
        assert im.info.get("duration") == 500.0
        im.seek(2)
        assert im.info.get("duration") == 1000.0

    with Image.open("Tests/images/apng/delay_zero_denom.png") as im:
        im.seek(1)
        assert im.info.get("duration") == 500.0
        im.seek(2)
        assert im.info.get("duration") == 1000.0

    with Image.open("Tests/images/apng/delay_zero_numer.png") as im:
        im.seek(1)
        assert im.info.get("duration") == 0.0
        im.seek(2)
        assert im.info.get("duration") == 0.0
        im.seek(3)
        assert im.info.get("duration") == 500.0
        im.seek(4)
        assert im.info.get("duration") == 1000.0


def test_apng_num_plays() -> None:
    with Image.open("Tests/images/apng/num_plays.png") as im:
        assert im.info.get("loop") == 0

    with Image.open("Tests/images/apng/num_plays_1.png") as im:
        assert im.info.get("loop") == 1


def test_apng_mode() -> None:
    with Image.open("Tests/images/apng/mode_16bit.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.mode == "RGBA"
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (0, 0, 128, 255)
        assert im.getpixel((64, 32)) == (0, 0, 128, 255)

    with Image.open("Tests/images/apng/mode_grayscale.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.mode == "L"
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == 128
        assert im.getpixel((64, 32)) == 255

    with Image.open("Tests/images/apng/mode_grayscale_alpha.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.mode == "LA"
        im.seek(im.n_frames - 1)
        assert im.getpixel((0, 0)) == (128, 255)
        assert im.getpixel((64, 32)) == (128, 255)

    with Image.open("Tests/images/apng/mode_palette.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.mode == "P"
        im.seek(im.n_frames - 1)
        im_rgb = im.convert("RGB")
    assert im_rgb.getpixel((0, 0)) == (0, 255, 0)
    assert im_rgb.getpixel((64, 32)) == (0, 255, 0)

    with Image.open("Tests/images/apng/mode_palette_alpha.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.mode == "P"
        im.seek(im.n_frames - 1)
        im_rgba = im.convert("RGBA")
    assert im_rgba.getpixel((0, 0)) == (0, 255, 0, 255)
    assert im_rgba.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/mode_palette_1bit_alpha.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.mode == "P"
        im.seek(im.n_frames - 1)
        im_rgba = im.convert("RGBA")
    assert im_rgba.getpixel((0, 0)) == (0, 0, 255, 128)
    assert im_rgba.getpixel((64, 32)) == (0, 0, 255, 128)


def test_apng_save_different_palettes(tmp_path: Path) -> None:
    # APNG does not support multiple palettes
    test_file = tmp_path / "temp.png"
    red = Image.new("P", (1, 1), (255, 0, 0))
    green = Image.new("P", (1, 1), (0, 255, 0))
    red.save(test_file, save_all=True, append_images=[green])

    with Image.open(test_file) as reloaded:
        # So the frames must be converted to another mode
        assert reloaded.mode == "RGB"
        assert reloaded.getpixel((0, 0)) == (255, 0, 0)

        reloaded.seek(1)
        assert reloaded.mode == "RGB"
        assert reloaded.getpixel((0, 0)) == (0, 255, 0)

    # Test that RGBA palettes result in an RGBA image
    green = Image.new("L", (1, 1))
    green.putpalette([], "RGBA")
    red.save(test_file, save_all=True, append_images=[green])
    with Image.open(test_file) as reloaded:
        assert reloaded.mode == "RGBA"


@pytest.mark.parametrize("mode", ("I;16", "I;16B"))
def test_apng_save_i16(mode: str, tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    im = Image.new(mode, (1, 1), 1000)
    second = Image.new(mode, (1, 1), 2000)
    im.save(
        test_file,
        save_all=True,
        append_images=[second],
        duration=100,
    )

    with Image.open(test_file) as reloaded:
        assert isinstance(reloaded, PngImagePlugin.PngImageFile)
        assert reloaded.n_frames == 2
        assert reloaded.getpixel((0, 0)) == 1000

        reloaded.seek(1)
        assert reloaded.getpixel((0, 0)) == 2000


def test_apng_chunk_errors() -> None:
    with Image.open("Tests/images/apng/chunk_no_actl.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert not im.is_animated

    with pytest.warns(UserWarning, match="Invalid APNG"):
        im = Image.open("Tests/images/apng/chunk_multi_actl.png")
    assert isinstance(im, PngImagePlugin.PngImageFile)
    assert not im.is_animated
    im.close()

    with Image.open("Tests/images/apng/chunk_actl_after_idat.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert not im.is_animated

    with Image.open("Tests/images/apng/chunk_no_fctl.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        with pytest.raises(SyntaxError):
            im.seek(im.n_frames - 1)

    with Image.open("Tests/images/apng/chunk_repeat_fctl.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        with pytest.raises(SyntaxError):
            im.seek(im.n_frames - 1)

    with Image.open("Tests/images/apng/chunk_no_fdat.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        with pytest.raises(SyntaxError):
            im.seek(im.n_frames - 1)


def test_apng_syntax_errors() -> None:
    with pytest.warns(UserWarning, match="Invalid APNG"):
        im = Image.open("Tests/images/apng/syntax_num_frames_zero.png")
    assert isinstance(im, PngImagePlugin.PngImageFile)
    assert not im.is_animated
    with pytest.raises(OSError):
        im.load()
    with pytest.raises(OSError, match="cannot load this image"):
        im.verify()
    im.close()

    with pytest.warns(UserWarning, match="Invalid APNG"):
        im = Image.open("Tests/images/apng/syntax_num_frames_zero_default.png")
    assert isinstance(im, PngImagePlugin.PngImageFile)
    assert not im.is_animated
    im.load()
    im.close()

    # we can handle this case gracefully
    with Image.open("Tests/images/apng/syntax_num_frames_low.png") as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)

    with pytest.raises(OSError):
        with Image.open("Tests/images/apng/syntax_num_frames_high.png") as im:
            assert isinstance(im, PngImagePlugin.PngImageFile)
            im.seek(im.n_frames - 1)
            im.load()

    with pytest.warns(UserWarning, match="Invalid APNG"):
        im = Image.open("Tests/images/apng/syntax_num_frames_invalid.png")
    assert isinstance(im, PngImagePlugin.PngImageFile)
    assert not im.is_animated
    im.load()
    im.close()


@pytest.mark.parametrize(
    "test_file",
    (
        "sequence_start.png",
        "sequence_gap.png",
        "sequence_repeat.png",
        "sequence_repeat_chunk.png",
        "sequence_reorder.png",
        "sequence_reorder_chunk.png",
        "sequence_fdat_fctl.png",
    ),
)
def test_apng_sequence_errors(test_file: str) -> None:
    with pytest.raises(SyntaxError):
        with Image.open(f"Tests/images/apng/{test_file}") as im:
            assert isinstance(im, PngImagePlugin.PngImageFile)
            im.seek(im.n_frames - 1)
            im.load()


def test_apng_save(tmp_path: Path) -> None:
    with Image.open("Tests/images/apng/single_frame.png") as im:
        test_file = tmp_path / "temp.png"
        im.save(test_file, save_all=True)

    with Image.open(test_file) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.load()
        assert not im.is_animated
        assert im.n_frames == 1
        assert im.get_format_mimetype() == "image/png"
        assert im.info.get("default_image") is None
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    with Image.open("Tests/images/apng/single_frame_default.png") as im:
        frames = [frame_im.copy() for frame_im in ImageSequence.Iterator(im)]
        frames[0].save(
            test_file, save_all=True, default_image=True, append_images=frames[1:]
        )

    with Image.open(test_file) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.load()
        assert im.is_animated
        assert im.n_frames == 2
        assert im.get_format_mimetype() == "image/apng"
        assert im.info.get("default_image")
        im.seek(1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_save_alpha(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"

    im = Image.new("RGBA", (1, 1), (255, 0, 0, 255))
    im2 = Image.new("RGBA", (1, 1), (255, 0, 0, 127))
    im.save(test_file, save_all=True, append_images=[im2])

    with Image.open(test_file) as reloaded:
        assert reloaded.getpixel((0, 0)) == (255, 0, 0, 255)

        reloaded.seek(1)
        assert reloaded.getpixel((0, 0)) == (255, 0, 0, 127)


def test_apng_save_split_fdat(tmp_path: Path) -> None:
    # test to make sure we do not generate sequence errors when writing
    # frames with image data spanning multiple fdAT chunks (in this case
    # both the default image and first animation frame will span multiple
    # data chunks)
    test_file = tmp_path / "temp.png"
    with Image.open("Tests/images/old-style-jpeg-compression.png") as im:
        frames = [im.copy(), Image.new("RGBA", im.size, (255, 0, 0, 255))]
        im.save(
            test_file,
            save_all=True,
            default_image=True,
            append_images=frames,
        )
    with Image.open(test_file) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(im.n_frames - 1)
        im.load()


def test_apng_save_duration_loop(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    with Image.open("Tests/images/apng/delay.png") as im:
        frames = []
        durations = []
        loop = im.info.get("loop")
        default_image = im.info.get("default_image")
        for i, frame_im in enumerate(ImageSequence.Iterator(im)):
            frames.append(frame_im.copy())
            if i != 0 or not default_image:
                durations.append(frame_im.info.get("duration", 0))
        frames[0].save(
            test_file,
            save_all=True,
            default_image=default_image,
            append_images=frames[1:],
            duration=durations,
            loop=loop,
        )

    with Image.open(test_file) as im:
        im.load()
        assert im.info.get("loop") == loop
        im.seek(1)
        assert im.info.get("duration") == 500.0
        im.seek(2)
        assert im.info.get("duration") == 1000.0
        im.seek(3)
        assert im.info.get("duration") == 500.0
        im.seek(4)
        assert im.info.get("duration") == 1000.0

    # test removal of duplicated frames
    frame = Image.new("RGBA", (128, 64), (255, 0, 0, 255))
    frame.save(
        test_file, save_all=True, append_images=[frame, frame], duration=[500, 100, 150]
    )
    with Image.open(test_file) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.n_frames == 1
        assert "duration" not in im.info

    different_frame = Image.new("RGBA", (128, 64))
    frame.save(
        test_file,
        save_all=True,
        append_images=[frame, different_frame],
        duration=[500, 100, 150],
    )
    with Image.open(test_file) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.n_frames == 2
        assert im.info["duration"] == 600

        im.seek(1)
        assert im.info["duration"] == 150

    # test info duration
    frame.info["duration"] = 300
    frame.save(test_file, save_all=True, append_images=[frame, different_frame])
    with Image.open(test_file) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        assert im.n_frames == 2
        assert im.info["duration"] == 600

    # test missing info duration on an earlier identical frame
    first_frame = frame.copy()
    del first_frame.info["duration"]
    first_frame.save(test_file, save_all=True, append_images=[frame, different_frame])
    with Image.open(test_file) as im:
        assert im.info["duration"] == 300


def test_apng_save_duration_float(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    im = Image.new("1", (1, 1))
    im2 = Image.new("1", (1, 1), 1)
    im.save(test_file, save_all=True, append_images=[im2], duration=0.5)

    with Image.open(test_file) as reloaded:
        assert reloaded.info["duration"] == 0.5


def test_apng_save_large_duration(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    im = Image.new("1", (1, 1))
    im2 = Image.new("1", (1, 1), 1)
    with pytest.raises(ValueError, match="cannot write duration"):
        im.save(test_file, save_all=True, append_images=[im2], duration=65536000)

    # Do not merge identical frames if the combined duration cannot be written
    im.save(
        test_file,
        save_all=True,
        append_images=[im.copy()],
        duration=[32768000, 32768000],
    )

    with Image.open(test_file) as reloaded:
        assert isinstance(reloaded, PngImagePlugin.PngImageFile)
        assert reloaded.n_frames == 2
        assert reloaded.info["duration"] == 32768000

        reloaded.seek(1)
        assert reloaded.info["duration"] == 32768000


def test_apng_save_disposal(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    size = (128, 64)
    red = Image.new("RGBA", size, (255, 0, 0, 255))
    green = Image.new("RGBA", size, (0, 255, 0, 255))
    transparent = Image.new("RGBA", size, (0, 0, 0, 0))

    # test OP_NONE
    red.save(
        test_file,
        save_all=True,
        append_images=[green, transparent],
        disposal=PngImagePlugin.Disposal.OP_NONE,
        blend=PngImagePlugin.Blend.OP_OVER,
    )
    with Image.open(test_file) as im:
        im.seek(2)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    # test OP_BACKGROUND
    disposal = [
        PngImagePlugin.Disposal.OP_NONE,
        PngImagePlugin.Disposal.OP_BACKGROUND,
        PngImagePlugin.Disposal.OP_NONE,
    ]
    red.save(
        test_file,
        save_all=True,
        append_images=[red, transparent],
        disposal=disposal,
        blend=PngImagePlugin.Blend.OP_OVER,
    )
    with Image.open(test_file) as im:
        im.seek(2)
        assert im.getpixel((0, 0)) == (0, 0, 0, 0)
        assert im.getpixel((64, 32)) == (0, 0, 0, 0)

    disposal = [
        PngImagePlugin.Disposal.OP_NONE,
        PngImagePlugin.Disposal.OP_BACKGROUND,
    ]
    red.save(
        test_file,
        save_all=True,
        append_images=[green],
        disposal=disposal,
        blend=PngImagePlugin.Blend.OP_OVER,
    )
    with Image.open(test_file) as im:
        im.seek(1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    # test OP_PREVIOUS
    disposal = [
        PngImagePlugin.Disposal.OP_NONE,
        PngImagePlugin.Disposal.OP_PREVIOUS,
        PngImagePlugin.Disposal.OP_NONE,
    ]
    red.save(
        test_file,
        save_all=True,
        append_images=[green, red, transparent],
        default_image=True,
        disposal=disposal,
        blend=PngImagePlugin.Blend.OP_OVER,
    )
    with Image.open(test_file) as im:
        im.seek(3)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    disposal = [
        PngImagePlugin.Disposal.OP_NONE,
        PngImagePlugin.Disposal.OP_PREVIOUS,
    ]
    red.save(
        test_file,
        save_all=True,
        append_images=[green],
        disposal=disposal,
        blend=PngImagePlugin.Blend.OP_OVER,
    )
    with Image.open(test_file) as im:
        im.seek(1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_save_disposal_previous(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    size = (128, 64)
    blue = Image.new("RGBA", size, (0, 0, 255, 255))
    red = Image.new("RGBA", size, (255, 0, 0, 255))
    green = Image.new("RGBA", size, (0, 255, 0, 255))

    # test OP_NONE
    blue.save(
        test_file,
        save_all=True,
        append_images=[red, green],
        disposal=PngImagePlugin.Disposal.OP_PREVIOUS,
    )
    with Image.open(test_file) as im:
        assert im.getpixel((0, 0)) == (0, 0, 255, 255)

        im.seek(2)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


@pytest.mark.parametrize("mode", ("RGB", "RGBA", "L"))
@pytest.mark.parametrize(
    "disposal",
    (
        [
            PngImagePlugin.Disposal.OP_NONE,
            PngImagePlugin.Disposal.OP_PREVIOUS,
            PngImagePlugin.Disposal.OP_NONE,
        ],
        [
            PngImagePlugin.Disposal.OP_NONE,
            PngImagePlugin.Disposal.OP_BACKGROUND,
            PngImagePlugin.Disposal.OP_NONE,
        ],
    ),
)
def test_apng_save_delta_after_disposal(
    mode: str, disposal: list[PngImagePlugin.Disposal], tmp_path: Path
) -> None:
    # Frames are saved as deltas, so each delta has to be taken against the canvas
    # after the previous frame has been disposed of, not against the previous frame
    test_file = tmp_path / "temp.png"
    frame0 = Image.new("RGBA", (8, 8), (255, 0, 0, 255))
    frame1 = frame0.copy()
    frame1.paste((0, 255, 0, 255), (0, 0, 4, 4))
    frame2 = frame1.copy()
    frame2.paste((0, 0, 255, 255), (4, 4, 8, 8))
    frames = [frame.convert(mode) for frame in (frame0, frame1, frame2)]

    frames[0].save(
        test_file,
        save_all=True,
        append_images=frames[1:],
        disposal=disposal,
        duration=100,
    )
    with Image.open(test_file) as reread:
        assert isinstance(reread, PngImagePlugin.PngImageFile)
        assert reread.n_frames == 3
        for i, frame in enumerate(frames):
            reread.seek(i)
            assert_image_equal(reread.convert("RGBA"), frame.convert("RGBA"))


@pytest.mark.parametrize("mode", ("RGB", "RGBA", "L"))
def test_apng_save_delta_after_disposal_previous_chain(
    mode: str, tmp_path: Path
) -> None:
    # OP_PREVIOUS restores the canvas as it was before the frame, which is not
    # necessarily the previous frame itself when that frame was disposed of
    test_file = tmp_path / "temp.png"
    frame0 = Image.new("RGBA", (8, 8), (255, 0, 0, 255))
    frame1 = frame0.copy()
    frame1.paste((0, 255, 0, 255), (0, 0, 4, 4))
    frame2 = frame1.copy()
    frame2.paste((0, 0, 255, 255), (4, 4, 8, 8))
    frame3 = frame2.copy()
    frame3.paste((255, 255, 255, 255), (0, 4, 4, 8))
    frames = [frame.convert(mode) for frame in (frame0, frame1, frame2, frame3)]

    frames[0].save(
        test_file,
        save_all=True,
        append_images=frames[1:],
        disposal=PngImagePlugin.Disposal.OP_PREVIOUS,
        duration=100,
    )
    with Image.open(test_file) as reread:
        assert isinstance(reread, PngImagePlugin.PngImageFile)
        assert reread.n_frames == 4
        for i, frame in enumerate(frames):
            reread.seek(i)
            assert_image_equal(reread.convert("RGBA"), frame.convert("RGBA"))


def test_apng_save_disposal_background(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    im = Image.new("L", (32, 32), 128)

    im.save(
        test_file,
        save_all=True,
        append_images=[Image.new("L", (32, 32))],
        disposal=PngImagePlugin.Disposal.OP_BACKGROUND,
        duration=100,
    )
    with Image.open(test_file) as reloaded:
        assert isinstance(reloaded, PngImagePlugin.PngImageFile)
        assert reloaded.n_frames == 2


def test_apng_save_blend(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"
    size = (128, 64)
    red = Image.new("RGBA", size, (255, 0, 0, 255))
    green = Image.new("RGBA", size, (0, 255, 0, 255))
    transparent = Image.new("RGBA", size, (0, 0, 0, 0))

    # test OP_SOURCE on solid color
    blend = [
        PngImagePlugin.Blend.OP_OVER,
        PngImagePlugin.Blend.OP_SOURCE,
    ]
    red.save(
        test_file,
        save_all=True,
        append_images=[red, green],
        default_image=True,
        disposal=PngImagePlugin.Disposal.OP_NONE,
        blend=blend,
    )
    with Image.open(test_file) as im:
        im.seek(2)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)

    # test OP_SOURCE on transparent color
    blend = [
        PngImagePlugin.Blend.OP_OVER,
        PngImagePlugin.Blend.OP_SOURCE,
    ]
    red.save(
        test_file,
        save_all=True,
        append_images=[red, transparent],
        default_image=True,
        disposal=PngImagePlugin.Disposal.OP_NONE,
        blend=blend,
    )
    with Image.open(test_file) as im:
        im.seek(2)
        assert im.getpixel((0, 0)) == (0, 0, 0, 0)
        assert im.getpixel((64, 32)) == (0, 0, 0, 0)

    # test OP_OVER
    red.save(
        test_file,
        save_all=True,
        append_images=[green, transparent],
        default_image=True,
        disposal=PngImagePlugin.Disposal.OP_NONE,
        blend=PngImagePlugin.Blend.OP_OVER,
    )
    with Image.open(test_file) as im:
        im.seek(1)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)
        im.seek(2)
        assert im.getpixel((0, 0)) == (0, 255, 0, 255)
        assert im.getpixel((64, 32)) == (0, 255, 0, 255)


def test_apng_save_size(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"

    im = Image.new("L", (100, 100))
    im.save(test_file, save_all=True, append_images=[Image.new("L", (200, 200))])

    with Image.open(test_file) as reloaded:
        assert reloaded.size == (200, 200)


def test_compress_level() -> None:
    compress_level_sizes = {}
    for compress_level in (0, 9):
        out = BytesIO()

        im = Image.new("L", (100, 100))
        im.save(
            out,
            "PNG",
            save_all=True,
            append_images=[Image.new("L", (200, 200))],
            compress_level=compress_level,
        )

        compress_level_sizes[compress_level] = len(out.getvalue())

    assert compress_level_sizes[0] > compress_level_sizes[9]


def test_seek_after_close() -> None:
    im = Image.open("Tests/images/apng/delay.png")
    im.seek(1)
    im.close()

    with pytest.raises(ValueError):
        im.seek(0)


def test_text() -> None:
    b = BytesIO()
    Image.new("L", (1, 1)).save(
        b, "PNG", save_all=True, append_images=[Image.new("L", (1, 1), 255)]
    )

    # Insert a text chunk before IEND
    b.seek(b.getvalue().index(b"IEND") - 4)
    info = PngImagePlugin.PngInfo()
    info.add_text("TXT", "VALUE")
    for chunk in info.chunks:
        PngImagePlugin.putchunk(b, *chunk[:2])
    PngImagePlugin.putchunk(b, b"IEND")

    with Image.open(b) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.load()
        assert im.text == {"TXT": "VALUE"}
        assert im.tell() == 0


def test_rewind() -> None:
    with Image.open("Tests/images/apng/delay.png") as im:
        im.seek(1)
        expected = im.copy()

        im.seek(0)
        im.seek(1)
        assert_image_equal(im, expected)

    with Image.open("Tests/images/apng/mode_palette.png") as im:
        expected = im.convert("RGB")

        im.seek(1)
        im.seek(0)
        assert_image_equal(im.convert("RGB"), expected)


def test_rewind_private_chunks(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"

    info = PngImagePlugin.PngInfo()
    info.add(b"prIV", b"open")
    info.add(b"prIV", b"load_end", after_idat=True)
    Image.new("RGB", (1, 1)).save(
        test_file,
        save_all=True,
        append_images=[Image.new("RGB", (1, 1), "red")],
        pnginfo=info,
    )

    with Image.open(test_file) as im:
        assert isinstance(im, PngImagePlugin.PngImageFile)
        im.seek(1)
        assert im.private_chunks == [(b"prIV", b"open")]

        im.load()
        assert im.private_chunks == [
            (b"prIV", b"open"),
            (b"prIV", b"load_end", True),
        ]

        im.seek(0)
        assert im.private_chunks == [(b"prIV", b"open")]


@pytest.mark.parametrize("mode", ("RGBA", "RGB", "P", "LA", "L"))
@pytest.mark.parametrize("default_image", (True, False))
@pytest.mark.parametrize("duplicate", (True, False))
def test_different_modes_in_later_frames(
    mode: str, default_image: bool, duplicate: bool, tmp_path: Path
) -> None:
    test_file = tmp_path / "temp.png"

    im = Image.new("1", (1, 1))
    im1 = im.convert(mode) if duplicate else Image.new(mode, (1, 1), 1)
    if mode == "P" and not duplicate:
        im1.putpalette((1, 1, 1))
    im.save(test_file, save_all=True, default_image=default_image, append_images=[im1])
    with Image.open(test_file) as reloaded:
        if mode == "P":
            mode = "L" if duplicate else "RGB"
        assert reloaded.mode == mode


def test_different_durations(tmp_path: Path) -> None:
    test_file = tmp_path / "temp.png"

    with Image.open("Tests/images/apng/different_durations.png") as im:
        for _ in range(3):
            im.seek(0)
            assert im.info["duration"] == 4000

            im.seek(1)
            assert im.info["duration"] == 1000

        im.save(test_file, save_all=True)

    with Image.open(test_file) as reloaded:
        assert reloaded.info["duration"] == 4000

        reloaded.seek(1)
        assert reloaded.info["duration"] == 1000


@pytest.mark.parametrize("mode", ("RGB", "L"))
def test_apng_save_delta_after_background_disposal_without_alpha(
    mode: str, tmp_path: Path
) -> None:
    # OP_BACKGROUND clears to transparent black, so black pixels in the next frame
    # are not already present on the canvas, even though the frames have no alpha
    test_file = tmp_path / "temp.png"
    frame0 = Image.new(mode, (8, 8), 0)
    frame1 = frame0.copy()
    frame1.putpixel((7, 7), 255 if mode == "L" else (255, 255, 255))

    frame0.save(
        test_file,
        save_all=True,
        append_images=[frame1],
        disposal=PngImagePlugin.Disposal.OP_BACKGROUND,
        duration=100,
    )
    with Image.open(test_file) as reread:
        assert isinstance(reread, PngImagePlugin.PngImageFile)
        assert reread.n_frames == 2
        reread.seek(1)
        # The whole frame has to be written, not just the changed pixel
        assert reread.tile[0].extents == (0, 0, 8, 8)
        assert_image_equal(reread, frame1)
