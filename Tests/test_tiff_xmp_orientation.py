from __future__ import annotations

from io import BytesIO

import pytest

from PIL import ExifTags, Image, TiffImagePlugin

from .helper import assert_image_equal, skip_unless_feature

XMP = TiffImagePlugin.XMP


@pytest.fixture(
    params=(
        "raw",
        pytest.param("tiff_adobe_deflate", marks=skip_unless_feature("libtiff")),
    )
)
def compression(request: pytest.FixtureRequest) -> str:
    return request.param


def xmp_packet(
    description: bytes, attribute: bytes = b"", element: bytes = b""
) -> bytes:
    return (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description xmlns:tiff="http://ns.adobe.com/tiff/1.0/" '
        b'xmlns:dc="http://purl.org/dc/elements/1.1/" dc:description="'
        + description
        + b'" '
        + attribute
        + b">"
        + element
        + b"</rdf:Description></rdf:RDF></x:xmpmeta>"
    )


def image() -> Image.Image:
    return Image.frombytes("L", (3, 2), bytes((4, 18, 30, 70, 150, 210)))


@pytest.mark.parametrize(
    "attribute, element, exif_orientation, expected",
    (
        (b'tiff:Orientation="6"', b"", None, Image.Transpose.ROTATE_270),
        (
            b"",
            b"<tiff:Orientation>6</tiff:Orientation>",
            None,
            Image.Transpose.ROTATE_270,
        ),
        (b'tiff:Orientation="6"', b"", 8, Image.Transpose.ROTATE_90),
        (b"", b"", 6, Image.Transpose.ROTATE_270),
        (b'tiff:Orientation="1"', b"", None, None),
        (b"", b"", None, None),
    ),
    ids=("attribute", "element", "exif-wins", "exif-only", "upright", "no-orientation"),
)
def test_resaving_tiff_only_applies_orientation_once(
    compression: str,
    attribute: bytes,
    element: bytes,
    exif_orientation: int | None,
    expected: Image.Transpose | None,
) -> None:
    marker = "Retain café metadata".encode()
    original_packet = xmp_packet(marker, attribute, element)
    expected_packet = xmp_packet(marker) if expected is not None else original_packet
    orientation = ExifTags.Base.Orientation
    tags: dict[int, bytes | int] = {XMP: original_packet}
    if exif_orientation is not None:
        tags[orientation] = exif_orientation

    original = image()
    expected_pixels = original.transpose(expected) if expected is not None else original
    source = BytesIO()
    original.save(source, "TIFF", tiffinfo=tags, compression=compression)

    saved = BytesIO()
    with Image.open(source) as opened:
        assert_image_equal(opened, expected_pixels)
        opened.save(saved, "TIFF", compression=compression)

    with Image.open(saved) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert_image_equal(reloaded, expected_pixels)
        assert orientation not in reloaded.tag_v2
        assert reloaded.tag_v2[XMP] == expected_packet
        assert reloaded.info["xmp"] == expected_packet


@pytest.mark.parametrize("option", ("tiffinfo", "exif"))
def test_explicit_tiff_xmp_overrides_normalized_source(
    compression: str, option: str
) -> None:
    source = BytesIO()
    image().save(
        source,
        "TIFF",
        tiffinfo={XMP: xmp_packet(b"source", b'tiff:Orientation="6"')},
        compression=compression,
    )
    override = xmp_packet(b"explicit replacement")
    tags = Image.Exif()
    tags[XMP] = override

    saved = BytesIO()
    with Image.open(source) as opened:
        opened.save(saved, "TIFF", compression=compression, **{option: tags})

    with Image.open(saved) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert_image_equal(reloaded, image().transpose(Image.Transpose.ROTATE_270))
        assert reloaded.tag_v2[XMP] == override


@pytest.mark.parametrize("as_bytes", (False, True), ids=("object", "bytes"))
@pytest.mark.parametrize("read_xmp", (False, True), ids=("unread", "already-read"))
def test_resaving_tiff_with_edited_exif_keeps_normalized_xmp(
    compression: str, as_bytes: bool, read_xmp: bool
) -> None:
    original = image()
    expected_pixels = original.transpose(Image.Transpose.ROTATE_180)
    packet = xmp_packet(b"Keep this XMP", b'tiff:Orientation="3"')
    normalized_packet = xmp_packet(b"Keep this XMP")
    artist = ExifTags.Base.Artist
    source = BytesIO()
    original.save(source, "TIFF", tiffinfo={XMP: packet}, compression=compression)

    saved = BytesIO()
    with Image.open(source) as opened:
        tags = opened.getexif()
        if read_xmp:
            assert tags[XMP] == packet
        tags[artist] = "New artist"
        assert_image_equal(opened, expected_pixels)
        opened.save(
            saved,
            "TIFF",
            compression=compression,
            exif=tags.tobytes() if as_bytes else tags,
        )
        assert tags is opened.getexif()
        assert tags[XMP] == normalized_packet
        assert tags[artist] == "New artist"

    with Image.open(saved) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert_image_equal(reloaded, expected_pixels)
        assert reloaded.tag_v2[XMP] == normalized_packet
        assert reloaded.getexif()[artist] == "New artist"


@pytest.mark.parametrize("remove", (False, True), ids=("replace", "delete"))
def test_loading_tiff_does_not_overwrite_explicit_exif_xmp_edits(
    compression: str, remove: bool
) -> None:
    original = image()
    packet = xmp_packet(b"Original", b'tiff:Orientation="3"')
    replacement = xmp_packet(b"Edited")
    source = BytesIO()
    original.save(source, "TIFF", tiffinfo={XMP: packet}, compression=compression)

    with Image.open(source) as opened:
        tags = opened.getexif()
        if remove:
            del tags[XMP]
        else:
            tags[XMP] = replacement
        assert_image_equal(opened, original.transpose(Image.Transpose.ROTATE_180))
        if remove:
            assert XMP not in tags
        else:
            assert tags[XMP] == replacement
            saved = BytesIO()
            opened.save(saved, "TIFF", compression=compression, exif=tags)
            with Image.open(saved) as reloaded:
                assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
                assert reloaded.tag_v2[XMP] == replacement
                assert_image_equal(
                    reloaded, original.transpose(Image.Transpose.ROTATE_180)
                )


def test_resaving_tiff_keeps_xmp_local_to_each_frame(compression: str) -> None:
    first = image()
    second = image().transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    third = Image.new("L", (3, 2), 99)
    second.encoderinfo = {
        "tiffinfo": {XMP: xmp_packet(b"second frame", b'tiff:Orientation="8"')}
    }
    third.encoderinfo = {"tiffinfo": {}}
    source = BytesIO()
    first.save(
        source,
        "TIFF",
        save_all=True,
        append_images=[second, third],
        compression=compression,
        tiffinfo={XMP: xmp_packet(b"first frame", b'tiff:Orientation="6"')},
    )
    expected_frames = (
        (first.transpose(Image.Transpose.ROTATE_270), xmp_packet(b"first frame")),
        (second.transpose(Image.Transpose.ROTATE_90), xmp_packet(b"second frame")),
        (third, None),
    )

    saved = BytesIO()
    with Image.open(source) as opened:
        tags = opened.getexif()
        for index in (1, 0, 2, 1):
            opened.seek(index)
            expected_pixels, expected_packet = expected_frames[index]
            assert_image_equal(opened, expected_pixels)
            assert tags is opened.getexif()
            assert tags.get(XMP) == expected_packet

        opened.save(saved, "TIFF", save_all=True, compression=compression)
        assert opened.tell() == 1

    with Image.open(saved) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert reloaded.n_frames == len(expected_frames)
        for index, (expected_pixels, expected_packet) in enumerate(expected_frames):
            reloaded.seek(index)
            assert_image_equal(reloaded, expected_pixels)
            assert reloaded.tag_v2.get(XMP) == expected_packet
            assert reloaded.info.get("xmp") == expected_packet
