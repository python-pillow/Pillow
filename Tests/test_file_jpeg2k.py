from __future__ import annotations

import os
import re
import struct
from io import BytesIO
from typing import Any

import pytest

from PIL import (
    Image,
    ImageFile,
    Jpeg2KImagePlugin,
    UnidentifiedImageError,
    _binary,
    features,
)

from .helper import (
    assert_image_equal,
    assert_image_equal_tofile,
    assert_image_similar,
    assert_image_similar_tofile,
    skip_unless_feature,
    skip_unless_feature_version,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

EXTRA_DIR = "Tests/images/jpeg2000"

pytestmark = skip_unless_feature("jpg_2000")


@pytest.fixture
def card() -> Generator[ImageFile.ImageFile]:
    with Image.open("Tests/images/test-card.png") as im:
        im.load()
    try:
        yield im
    finally:
        im.close()


# OpenJPEG 2.0.0 outputs this debugging message sometimes; we should
# ignore it---it doesn't represent a test failure.
# 'Not enough memory to handle tile data'


def roundtrip(im: Image.Image, **options: Any) -> Image.Image:
    out = BytesIO()
    im.save(out, "JPEG2000", **options)
    out.seek(0)
    with Image.open(out) as im:
        im.load()
    return im


def test_sanity() -> None:
    # Internal version number
    version = features.version_codec("jpg_2000")
    assert version is not None
    assert re.search(r"\d+\.\d+\.\d+$", version)

    with Image.open("Tests/images/test-card-lossless.jp2") as im:
        px = im.load()
        assert px is not None
        assert px[0, 0] == (0, 0, 0)
        assert im.mode == "RGB"
        assert im.size == (640, 480)
        assert im.format == "JPEG2000"
        assert im.get_format_mimetype() == "image/jp2"


def test_jpf() -> None:
    with Image.open("Tests/images/balloon.jpf") as im:
        assert im.format == "JPEG2000"
        assert im.get_format_mimetype() == "image/jpx"


def test_invalid_file() -> None:
    invalid_file = "Tests/images/flower.jpg"

    with pytest.raises(SyntaxError):
        Jpeg2KImagePlugin.Jpeg2KImageFile(invalid_file)


def test_bytesio(card: ImageFile.ImageFile) -> None:
    with open("Tests/images/test-card-lossless.jp2", "rb") as f:
        data = BytesIO(f.read())
    with Image.open(data) as im:
        im.load()
        assert_image_similar(im, card, 1.0e-3)


# These two test pre-written JPEG 2000 files that were not written with
# PIL (they were made using Adobe Photoshop)


def test_lossless(card: ImageFile.ImageFile, tmp_path: Path) -> None:
    with Image.open("Tests/images/test-card-lossless.jp2") as im:
        im.load()
        outfile = tmp_path / "temp_test-card.png"
        im.save(outfile)
    assert_image_similar(im, card, 1.0e-3)


def test_lossy_tiled(card: ImageFile.ImageFile) -> None:
    assert_image_similar_tofile(card, "Tests/images/test-card-lossy-tiled.jp2", 2.0)


def test_lossless_rt(card: ImageFile.ImageFile) -> None:
    im = roundtrip(card)
    assert_image_equal(im, card)


def test_lossy_rt(card: ImageFile.ImageFile) -> None:
    im = roundtrip(card, quality_layers=[20])
    assert_image_similar(im, card, 2.0)


def test_tiled_rt(card: ImageFile.ImageFile) -> None:
    im = roundtrip(card, tile_size=(128, 128))
    assert_image_equal(im, card)


def test_tiled_offset_rt(card: ImageFile.ImageFile) -> None:
    im = roundtrip(card, tile_size=(128, 128), tile_offset=(0, 0), offset=(32, 32))
    assert_image_equal(im, card)


def test_tiled_offset_too_small(card: ImageFile.ImageFile) -> None:
    with pytest.raises(ValueError):
        roundtrip(card, tile_size=(128, 128), tile_offset=(0, 0), offset=(128, 32))


@pytest.mark.parametrize("offset", ((2**100, 0), (0, 2**100)))
def test_offset_overflow(card: ImageFile.ImageFile, offset: tuple[int, int]) -> None:
    with pytest.raises(OverflowError):
        roundtrip(card, offset=offset)


@pytest.mark.parametrize("offset", ((32, 32), (0, 481), (641, 0), (641, 481)))
def test_offset_rt(card: ImageFile.ImageFile, offset: tuple[int, int]) -> None:
    im = roundtrip(card, offset=offset)
    assert_image_equal(im, card)


def test_irreversible_rt(card: ImageFile.ImageFile) -> None:
    im = roundtrip(card, irreversible=True, quality_layers=[20])
    assert_image_similar(im, card, 2.0)


def test_prog_qual_rt(card: ImageFile.ImageFile) -> None:
    im = roundtrip(card, quality_layers=[60, 40, 20], progression="LRCP")
    assert_image_similar(im, card, 2.0)


def test_prog_res_rt(card: ImageFile.ImageFile) -> None:
    im = roundtrip(card, num_resolutions=8, progression="RLCP")
    assert_image_equal(im, card)


def test_unknown_progression(tmp_path: Path) -> None:
    outfile = tmp_path / "temp.jp2"

    im = Image.new("L", (1, 1))
    with pytest.raises(ValueError, match="unknown progression"):
        im.save(outfile, progression="invalid")


def test_unknown_cinema_mode(tmp_path: Path) -> None:
    outfile = tmp_path / "temp.jp2"

    im = Image.new("L", (1, 1))
    with pytest.raises(ValueError, match="unknown cinema mode"):
        im.save(outfile, cinema_mode="invalid")


@pytest.mark.parametrize("mode", ("1", "P", "I", "F"))
def test_unsupported_mode(mode: str, tmp_path: Path) -> None:
    outfile = tmp_path / "temp.jp2"

    im = Image.new(mode, (1, 1))
    with pytest.raises(OSError, match=f"cannot write mode {mode} as JPEG2000"):
        im.save(outfile)


@pytest.mark.parametrize("num_resolutions", range(2, 6))
def test_default_num_resolutions(
    card: ImageFile.ImageFile, num_resolutions: int
) -> None:
    d = 1 << (num_resolutions - 1)
    im = card.resize((d - 1, d - 1))
    with pytest.raises(OSError):
        roundtrip(im, num_resolutions=num_resolutions)
    reloaded = roundtrip(im)
    assert_image_equal(im, reloaded)


def test_reduce() -> None:
    with Image.open("Tests/images/test-card-lossless.jp2") as im:
        assert isinstance(im, Jpeg2KImagePlugin.Jpeg2KImageFile)

        im.reduce = 2
        assert im.reduce == 2

        im.load()
        assert im.size == (160, 120)

        im.thumbnail((40, 40))
        assert im.size == (40, 30)


def test_load_dpi() -> None:
    with Image.open("Tests/images/test-card-lossless.jp2") as im:
        assert im.info["dpi"] == (71.9836, 71.9836)

    with Image.open("Tests/images/zero_dpi.jp2") as im:
        assert "dpi" not in im.info


def test_restricted_icc_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)
    # JPEG2000 image with a restricted ICC profile and a known colorspace
    with Image.open("Tests/images/balloon_eciRGBv2_aware.jp2") as im:
        assert im.mode == "RGB"


@pytest.mark.skipif(
    not os.path.exists(EXTRA_DIR), reason="Extra image files not installed"
)
def test_unknown_colorspace() -> None:
    with Image.open(f"{EXTRA_DIR}/file8.jp2") as im:
        im.load()
        assert im.mode == "L"


def test_header_errors() -> None:
    for path in (
        "Tests/images/invalid_header_length.jp2",
        "Tests/images/not_enough_data.jp2",
    ):
        with pytest.raises(UnidentifiedImageError):
            with Image.open(path):
                pass

    with pytest.raises(OSError):
        with Image.open("Tests/images/expected_to_read.jp2"):
            pass


@pytest.mark.parametrize("tbox", (b"", b"jp2h"))
def test_oversized_box_length(tbox: bytes) -> None:
    # Do not raise an OverflowError() when seeking to the end of a box,
    # or when reading the contents of a box
    data = (
        b"\x00\x00\x00\x0cjP  \x0d\x0a\x87\x0a"  # JP2 signature box
        + struct.pack(">I4s", 1, tbox)  # box with 64-bit length
        + struct.pack(">Q", 2**63 - 12)  # oversized length
    )
    with pytest.raises(SyntaxError, match="Box length too large"):
        Jpeg2KImagePlugin.Jpeg2KImageFile(BytesIO(data))


def test_large_skipped_box() -> None:
    xml = b" " * 2 * 1024 * 1024
    box = _binary.o32be(8 + len(xml)) + b"xml " + xml
    with open("Tests/images/test-card-lossless.jp2", "rb") as fp:
        data = fp.read()
    data = data[:326] + box + data[326:]

    with Image.open(BytesIO(data)) as im:
        assert_image_equal_tofile(im, "Tests/images/test-card-lossless.jp2")

    class FailingSeek(BytesIO):
        def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
            if whence == os.SEEK_CUR and offset > 512 * 1024:
                msg = "seek refused"
                raise OSError(msg)
            return super().seek(offset, whence)

    with Image.open(FailingSeek(data)) as im:
        with pytest.raises(OSError, match="seek refused"):
            im.load()


def test_layers_type(card: ImageFile.ImageFile, tmp_path: Path) -> None:
    outfile = tmp_path / "temp_layers.jp2"
    for quality_layers in [[100, 50, 10], (100, 50, 10), None]:
        card.save(outfile, quality_layers=quality_layers)

    for quality_layers_str in ["quality_layers", ("100", "50", "10")]:
        with pytest.raises(ValueError):
            card.save(outfile, quality_layers=quality_layers_str)


def test_layers(card: ImageFile.ImageFile) -> None:
    out = BytesIO()
    card.save(out, "JPEG2000", quality_layers=[100, 50, 10], progression="LRCP")
    out.seek(0)

    with Image.open(out) as im:
        assert isinstance(im, Jpeg2KImagePlugin.Jpeg2KImageFile)
        im.layers = 1
        im.load()
        assert_image_similar(im, card, 13)

    out.seek(0)
    with Image.open(out) as im:
        assert isinstance(im, Jpeg2KImagePlugin.Jpeg2KImageFile)
        im.layers = 3
        im.load()
        assert_image_similar(im, card, 0.4)


@pytest.mark.parametrize(
    "name, args, offset, data",
    (
        ("foo.j2k", {}, 0, b"\xff\x4f"),
        ("foo.jp2", {}, 4, b"jP"),
        (None, {"no_jp2": True}, 0, b"\xff\x4f"),
        ("foo.j2k", {"no_jp2": True}, 0, b"\xff\x4f"),
        ("foo.jp2", {"no_jp2": True}, 0, b"\xff\x4f"),
        ("foo.j2k", {"no_jp2": False}, 0, b"\xff\x4f"),
        ("foo.jp2", {"no_jp2": False}, 4, b"jP"),
        (None, {"no_jp2": False}, 4, b"jP"),
    ),
)
def test_no_jp2(
    card: ImageFile.ImageFile,
    name: str,
    args: dict[str, bool],
    offset: int,
    data: bytes,
) -> None:
    out = BytesIO()
    if name:
        out.name = name
    card.save(out, "JPEG2000", **args)
    out.seek(offset)
    assert out.read(2) == data


def test_mct(card: ImageFile.ImageFile) -> None:
    # Three component
    for val in (0, 1):
        out = BytesIO()
        card.save(out, "JPEG2000", mct=val, no_jp2=True)

        assert out.getvalue()[59] == val
        with Image.open(out) as im:
            assert_image_equal(im, card)

    # Single component should have MCT disabled
    for val in (0, 1):
        out = BytesIO()
        with Image.open("Tests/images/16bit.cropped.jp2") as jp2:
            jp2.save(out, "JPEG2000", mct=val, no_jp2=True)

        assert out.getvalue()[53] == 0
        with Image.open(out) as im:
            assert_image_equal(im, jp2)


def test_sgnd(tmp_path: Path) -> None:
    outfile = tmp_path / "temp.jp2"

    im = Image.new("L", (1, 1))
    im.save(outfile)
    with Image.open(outfile) as reloaded:
        assert reloaded.getpixel((0, 0)) == 0

    im = Image.new("L", (1, 1))
    im.save(outfile, signed=True)
    with Image.open(outfile) as reloaded_signed:
        assert reloaded_signed.getpixel((0, 0)) == 128


@pytest.mark.parametrize("ext", (".j2k", ".jp2"))
def test_rgba(ext: str) -> None:
    # Arrange
    with Image.open("Tests/images/rgb_trns_ycbc" + ext) as im:
        # Act
        im.load()

        # Assert
        assert im.mode == "RGBA"


def test_grayscale_four_channels() -> None:
    with open("Tests/images/rgb_trns_ycbc.jp2", "rb") as fp:
        data = fp.read()

    # Change color space to OPJ_CLRSPC_GRAY
    data = data[:76] + b"\x11" + data[77:]

    with Image.open(BytesIO(data)) as im:
        im.load()
        assert im.mode == "RGBA"


def test_five_channels() -> None:
    with open("Tests/images/rgb_trns_ycbc.jp2", "rb") as fp:
        data = fp.read()

    data = data[:126] + b"\x05" + data[127:]

    with pytest.raises(SyntaxError, match="unable to determine J2K image mode"):
        Jpeg2KImagePlugin.Jpeg2KImageFile(BytesIO(data))


@pytest.mark.skipif(
    not os.path.exists(EXTRA_DIR), reason="Extra image files not installed"
)
@skip_unless_feature_version("jpg_2000", "2.5.1")
def test_cmyk() -> None:
    with Image.open(f"{EXTRA_DIR}/issue205.jp2") as im:
        assert im.mode == "CMYK"
        assert im.getpixel((0, 0)) == (185, 134, 0, 0)


@pytest.mark.skipif(
    not os.path.exists(EXTRA_DIR), reason="Extra image files not installed"
)
@skip_unless_feature_version("jpg_2000", "2.5.3")
def test_cmyk_save() -> None:
    with Image.open(f"{EXTRA_DIR}/issue205.jp2") as jp2:
        assert jp2.mode == "CMYK"

        im = roundtrip(jp2)
        assert_image_equal(im, jp2)


@pytest.mark.parametrize("ext", (".j2k", ".jp2"))
def test_16bit_monochrome(ext: str) -> None:
    with Image.open("Tests/images/16bit.cropped" + ext) as im:
        assert im.mode == "I;16"

        assert_image_equal_tofile(im, "Tests/images/16bit.cropped.tif")


def test_16bit_j2k_roundtrips() -> None:
    with Image.open("Tests/images/16bit.cropped.j2k") as j2k:
        for im in (
            roundtrip(j2k),
            roundtrip(j2k, tile_size=(32, 32)),
            roundtrip(j2k.convert("I;16B")),
        ):
            assert_image_equal(im, j2k)


def test_16bit_jp2_roundtrips() -> None:
    with Image.open("Tests/images/16bit.cropped.jp2") as jp2:
        im = roundtrip(jp2)
        assert_image_equal(im, jp2)


def test_issue_6194() -> None:
    with Image.open("Tests/images/issue_6194.j2k") as im:
        assert im.getpixel((5, 5)) == 31


def test_precision_above_16_bits(tmp_path: Path) -> None:
    out = BytesIO()
    Image.new("RGBA", (16, 16)).save(out, "JPEG2000", no_jp2=True)
    data = bytearray(out.getvalue())

    # Set first component in the SIZ marker to 24-bit precision
    data[42] = 24 - 1

    with Image.open(BytesIO(data)) as im:
        with pytest.raises(OSError, match="broken data stream"):
            im.load()


@pytest.mark.parametrize("mode", ("LA", "RGB", "RGBA"))
def test_unaligned_component(mode: str) -> None:
    band = Image.frombytes("L", (3, 3), bytes(range(0, 252, 28)))
    im = Image.merge(mode, [band] * Image.getmodebands(mode))
    out = BytesIO()
    im.save(out, "JPEG2000", no_jp2=True, mct=0)
    data = bytearray(out.getvalue())

    # Set second component in the SIZ marker to 9-bit precision, so that
    # its 2-byte samples are stored after the 9 bytes of the first component
    data[45] = 9 - 1

    with Image.open(BytesIO(data)) as reloaded:
        assert reloaded.mode == mode
        bands = reloaded.split()
        # The 9-bit values are x + 128, and are rounded to 8 bits
        assert_image_equal(bands[1], band.point(lambda x: (x + 129) // 2))
        for other in bands[:1] + bands[2:]:
            assert_image_equal(other, band)


@pytest.mark.parametrize("mode", ("RGB", "RGBA"))
def test_unaligned_subsampled_component(mode: str) -> None:
    im = Image.new(mode, (3, 3), (128,) * Image.getmodebands(mode))
    out = BytesIO()
    im.save(out, "JPEG2000", no_jp2=True, mct=0)
    data = bytearray(out.getvalue())

    # Set second component in the SIZ marker to 9-bit precision and
    # horizontal subsampling, so that the image is decoded as YCbCr
    data[45:47] = (9 - 1, 3)

    with Image.open(BytesIO(data)) as reloaded:
        assert_image_equal(reloaded, im)


def test_unknown_j2k_mode() -> None:
    with pytest.raises(UnidentifiedImageError):
        with Image.open("Tests/images/unknown_mode.j2k"):
            pass


def test_unbound_local() -> None:
    # prepatch, a malformed jp2 file could cause an UnboundLocalError exception.
    with pytest.raises(UnidentifiedImageError):
        with Image.open("Tests/images/unbound_variable.jp2"):
            pass


def test_parser_feed() -> None:
    # Arrange
    with open("Tests/images/test-card-lossless.jp2", "rb") as f:
        data = f.read()

    # Act
    with ImageFile.Parser() as p:
        p.feed(data)

    # Assert
    assert p.image is not None
    assert p.image.size == (640, 480)


@pytest.mark.skipif(
    not os.path.exists(EXTRA_DIR), reason="Extra image files not installed"
)
@pytest.mark.parametrize("name", ("subsampling_1", "subsampling_2", "zoo1", "zoo2"))
def test_subsampling_decode(name: str) -> None:
    test = f"{EXTRA_DIR}/{name}.jp2"
    reference = f"{EXTRA_DIR}/{name}.ppm"

    with Image.open(test) as im:
        epsilon = 3.0  # for YCbCr images
        with Image.open(reference) as im2:
            width, height = im2.size
            if name[-1] == "2":
                # RGB reference images are downscaled
                epsilon = 3e-3
                width, height = width * 2, height * 2
            expected = im2.resize((width, height), Image.Resampling.NEAREST)
        assert_image_similar(im, expected, epsilon)


@pytest.mark.skipif(
    not os.path.exists(EXTRA_DIR), reason="Extra image files not installed"
)
def test_pclr() -> None:
    with Image.open(f"{EXTRA_DIR}/issue104_jpxstream.jp2") as im:
        assert im.mode == "P"
        assert im.palette is not None
        assert len(im.palette.colors) == 256
        assert im.palette.colors[(255, 255, 255)] == 0

    for enumcs in (0, 15, 17):
        with open(f"{EXTRA_DIR}/issue104_jpxstream.jp2", "rb") as fp:
            data = bytearray(fp.read())
        data[114:115] = bytes([enumcs])
        with Image.open(BytesIO(data)) as im:
            assert im.mode == "L"

    with Image.open(
        f"{EXTRA_DIR}/147af3f1083de4393666b7d99b01b58b_signal_sigsegv_130c531_6155_5136.jp2"
    ) as im:
        assert im.mode == "P"
        assert im.palette is not None
        assert im.palette.mode == "CMYK"
        assert len(im.palette.colors) == 139
        assert im.palette.colors[(0, 0, 0, 0)] == 0


def test_comment() -> None:
    for path in ("Tests/images/9bit.j2k", "Tests/images/comment.jp2"):
        with Image.open(path) as im:
            assert im.info["comment"] == b"Created by OpenJPEG version 2.5.0"

    # Test an image that is truncated partway through a codestream
    with open("Tests/images/comment.jp2", "rb") as fp:
        b = BytesIO(fp.read(130))
    with Image.open(b) as im:
        pass


def test_save_comment(card: ImageFile.ImageFile) -> None:
    for comment in ("Created by Pillow", b"Created by Pillow"):
        out = BytesIO()
        card.save(out, "JPEG2000", comment=comment)

        with Image.open(out) as im:
            assert im.info["comment"] == b"Created by Pillow"

    out = BytesIO()
    long_comment = b" " * 65531
    card.save(out, "JPEG2000", comment=long_comment)
    with Image.open(out) as im:
        assert im.info["comment"] == long_comment

    with pytest.raises(ValueError):
        card.save(out, "JPEG2000", comment=long_comment + b" ")


@pytest.mark.parametrize(
    "test_file",
    [
        "Tests/images/crash-4fb027452e6988530aa5dabee76eecacb3b79f8a.j2k",
        "Tests/images/crash-7d4c83eb92150fb8f1653a697703ae06ae7c4998.j2k",
        "Tests/images/crash-ccca68ff40171fdae983d924e127a721cab2bd50.j2k",
        "Tests/images/crash-d2c93af851d3ab9a19e34503626368b2ecde9c03.j2k",
    ],
)
def test_crashes(test_file: str) -> None:
    with open(test_file, "rb") as f:
        with Image.open(f) as im:
            # Valgrind should not complain here
            try:
                im.load()
            except OSError:
                pass


@skip_unless_feature_version("jpg_2000", "2.4.0")
def test_plt_marker(card: ImageFile.ImageFile) -> None:
    # Search the start of the codesteam for PLT
    out = BytesIO()
    card.save(out, "JPEG2000", no_jp2=True, plt=True)
    out.seek(0)
    while True:
        marker = out.read(2)
        assert marker, "End of stream without PLT"

        jp2_boxid = _binary.i16be(marker)
        if jp2_boxid == 0xFF4F:
            # SOC has no length
            continue
        elif jp2_boxid == 0xFF58:
            # PLT
            return
        elif jp2_boxid == 0xFF93:
            pytest.fail("SOD without finding PLT first")

        hdr = out.read(2)
        length = _binary.i16be(hdr)
        out.seek(length - 2, os.SEEK_CUR)


def test_marker_length() -> None:
    magic = b"\xff\x4f\xff\x51"
    b = BytesIO(magic + b"\x00\x00")
    with pytest.raises(ValueError, match="SIZ marker length must be at least 38"):
        Image.open(b)

    siz_marker = _binary.o16be(38) + b"\x00" * 34 + struct.pack(">H", 2)
    b = BytesIO(magic + siz_marker + b"\x00" * 4)
    with pytest.raises(ValueError, match="Marker length too small"):
        Image.open(b)


def test_9bit() -> None:
    with Image.open("Tests/images/9bit.j2k") as im:
        assert im.mode == "I;16"
        assert im.size == (128, 128)


def test_xml_metadata() -> None:
    im = Image.new("L", (1, 1))
    xml_boxes = ["xml metadata1", b"xml metadata2"]
    for xml in xml_boxes:
        out = BytesIO()
        im.save(out, "JPEG2000", xml=xml)

        with Image.open(out) as reloaded:
            expected = xml.encode() if isinstance(xml, str) else xml
            assert reloaded.info["xml"] == expected

    # Multiple XML boxes
    out = BytesIO()
    im.save(out, "JPEG2000", xml=xml_boxes, comment="comment")
    with Image.open(out) as im:
        if isinstance(xml_boxes[0], str):
            xml_boxes[0] = xml_boxes[0].encode()
        assert im.info["xml"] == xml_boxes
        assert im.info["comment"] == b"comment"


@pytest.mark.parametrize("xmp", ("xmp", b"xmp"))
def test_xmp_metadata(xmp: str | bytes) -> None:
    im = Image.new("L", (1, 1))

    out = BytesIO()
    im.save(out, "JPEG2000", xmp=xmp)

    with Image.open(out) as im:
        if isinstance(xmp, str):
            xmp = xmp.encode()
        assert im.info["xmp"] == xmp
