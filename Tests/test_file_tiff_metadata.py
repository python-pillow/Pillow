from __future__ import annotations

import io
import struct

import pytest

from PIL import ExifTags, Image, TiffImagePlugin, TiffTags
from PIL.TiffImagePlugin import IFDRational

from .helper import assert_deep_equal, hopper

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

TAG_IDS: dict[str, int] = {
    info.name: info.value
    for info in TiffTags.TAGS_V2.values()
    if info.value is not None
}


def test_rt_metadata(tmp_path: Path) -> None:
    """Test writing arbitrary metadata into the tiff image directory
    Use case is ImageJ private tags, one numeric, one arbitrary
    data.  https://github.com/python-pillow/Pillow/issues/291
    """

    img = hopper()

    # Behaviour change: re #1416
    # Pre ifd rewrite, ImageJMetaData was being written as a string(2),
    # Post ifd rewrite, it's defined as arbitrary bytes(7). It should
    # roundtrip with the actual bytes, rather than stripped text
    # of the premerge tests.
    #
    # For text items, we still have to decode('ascii','replace') because
    # the tiff file format can't take 8 bit bytes in that field.

    base_text_data = "This is some arbitrary metadata for a text field"
    bin_data = base_text_data.encode("ascii") + b" \xff"
    text_data = base_text_data + " " + chr(255)
    reloaded_text_data = base_text_data + " ?"
    float_data = 12.345
    double_data = 67.89
    info = TiffImagePlugin.ImageFileDirectory()

    ImageJMetaData = TAG_IDS["ImageJMetaData"]
    ImageJMetaDataByteCounts = TAG_IDS["ImageJMetaDataByteCounts"]
    ImageDescription = TAG_IDS["ImageDescription"]

    info[ImageJMetaDataByteCounts] = len(bin_data)
    info[ImageJMetaData] = bin_data
    info[TAG_IDS["RollAngle"]] = float_data
    info.tagtype[TAG_IDS["RollAngle"]] = 11
    info[TAG_IDS["YawAngle"]] = double_data
    info.tagtype[TAG_IDS["YawAngle"]] = 12

    info[ImageDescription] = text_data

    f = tmp_path / "temp.tif"

    img.save(f, tiffinfo=info)

    with Image.open(f) as loaded:
        assert isinstance(loaded, TiffImagePlugin.TiffImageFile)
        assert loaded.tag[ImageJMetaDataByteCounts] == (len(bin_data),)
        assert loaded.tag_v2[ImageJMetaDataByteCounts] == (len(bin_data),)

        assert loaded.tag[ImageJMetaData] == bin_data
        assert loaded.tag_v2[ImageJMetaData] == bin_data

        assert loaded.tag[ImageDescription] == (reloaded_text_data,)
        assert loaded.tag_v2[ImageDescription] == reloaded_text_data

        loaded_float = loaded.tag[TAG_IDS["RollAngle"]][0]
        assert loaded_float == pytest.approx(float_data)
        loaded_double = loaded.tag[TAG_IDS["YawAngle"]][0]
        assert loaded_double == pytest.approx(double_data)

    # check with 2 element ImageJMetaDataByteCounts, issue #2006

    info[ImageJMetaDataByteCounts] = (8, len(bin_data) - 8)
    img.save(f, tiffinfo=info)
    with Image.open(f) as loaded:
        assert isinstance(loaded, TiffImagePlugin.TiffImageFile)
        assert loaded.tag[ImageJMetaDataByteCounts] == (8, len(bin_data) - 8)
        assert loaded.tag_v2[ImageJMetaDataByteCounts] == (8, len(bin_data) - 8)


def test_read_metadata() -> None:
    with Image.open("Tests/images/hopper_g4.tif") as img:
        assert isinstance(img, TiffImagePlugin.TiffImageFile)

        tag_offsets = img.tag_v2._tag_offsets
        assert tag_offsets.keys() == {282, 283}
        for tag in tag_offsets:
            assert tag not in img.tag_v2._tagdata

        assert {
            "YResolution": IFDRational(4294967295, 113653537),
            "PlanarConfiguration": 1,
            "BitsPerSample": (1,),
            "ImageLength": 128,
            "Compression": 4,
            "FillOrder": 1,
            "RowsPerStrip": 128,
            "ResolutionUnit": 3,
            "PhotometricInterpretation": 0,
            "PageNumber": (0, 1),
            "XResolution": IFDRational(4294967295, 113653537),
            "ImageWidth": 128,
            "Orientation": 1,
            "StripByteCounts": (1968,),
            "SamplesPerPixel": 1,
            "StripOffsets": (8,),
        } == img.tag_v2.named()

        assert {
            "YResolution": ((4294967295, 113653537),),
            "PlanarConfiguration": (1,),
            "BitsPerSample": (1,),
            "ImageLength": (128,),
            "Compression": (4,),
            "FillOrder": (1,),
            "RowsPerStrip": (128,),
            "ResolutionUnit": (3,),
            "PhotometricInterpretation": (0,),
            "PageNumber": (0, 1),
            "XResolution": ((4294967295, 113653537),),
            "ImageWidth": (128,),
            "Orientation": (1,),
            "StripByteCounts": (1968,),
            "SamplesPerPixel": (1,),
            "StripOffsets": (8,),
        } == img.tag.named()


def test_named_unknown_tags() -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[256] = 640
    ifd[65000] = "a"
    ifd[65001] = "b"

    assert ifd.named() == {"ImageWidth": 640, 65000: "a", 65001: "b"}


def test_write_metadata(tmp_path: Path) -> None:
    """Test metadata writing through the python code"""
    with Image.open("Tests/images/hopper.tif") as img:
        assert isinstance(img, TiffImagePlugin.TiffImageFile)
        f = tmp_path / "temp.tiff"
        del img.tag[278]
        img.save(f, tiffinfo=img.tag)

        original = img.tag_v2.named()

    with Image.open(f) as loaded:
        assert isinstance(loaded, TiffImagePlugin.TiffImageFile)
        reloaded = loaded.tag_v2.named()

    ignored = ["StripByteCounts", "RowsPerStrip", "PageNumber", "StripOffsets"]

    for tag, value in reloaded.items():
        if tag in ignored:
            continue
        if isinstance(original[tag], tuple) and isinstance(
            original[tag][0], IFDRational
        ):
            # Need to compare element by element in the tuple,
            # not comparing tuples of object references
            assert_deep_equal(
                original[tag],
                value,
                f"{tag} didn't roundtrip, {original[tag]}, {value}",
            )
        else:
            assert (
                original[tag] == value
            ), f"{tag} didn't roundtrip, {original[tag]}, {value}"

    for tag, value in original.items():
        if tag not in ignored:
            assert value == reloaded[tag], f"{tag} didn't roundtrip"


def test_change_stripbytecounts_tag_type(tmp_path: Path) -> None:
    out = tmp_path / "temp.tiff"
    with Image.open("Tests/images/hopper.tif") as im:
        assert isinstance(im, TiffImagePlugin.TiffImageFile)
        info = im.tag_v2
        del info[278]

        # Resize the image so that STRIPBYTECOUNTS will be larger than a SHORT
        im_resized = im.resize((500, 500))
        info[TiffImagePlugin.IMAGEWIDTH] = im_resized.width

        # STRIPBYTECOUNTS can be a SHORT or a LONG
        info.tagtype[TiffImagePlugin.STRIPBYTECOUNTS] = TiffTags.SHORT

        im_resized.save(out, tiffinfo=info)

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert reloaded.tag_v2.tagtype[TiffImagePlugin.STRIPBYTECOUNTS] == TiffTags.LONG


def test_save_multiple_stripoffsets() -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[TiffImagePlugin.STRIPOFFSETS] = (123, 456)
    assert ifd.tagtype[TiffImagePlugin.STRIPOFFSETS] == TiffTags.LONG

    # all values are in little-endian
    assert ifd.tobytes() == (
        # number of tags == 1
        b"\x01\x00"
        # tag id (2 bytes), type (2 bytes), count (4 bytes), value (4 bytes)
        # TiffImagePlugin.STRIPOFFSETS, TiffTags.LONG, 2, 18
        # where STRIPOFFSETS is 273, LONG is 4
        # and 18 is the offset of the tag data
        b"\x11\x01\x04\x00\x02\x00\x00\x00\x12\x00\x00\x00"
        # end of entries
        b"\x00\x00\x00\x00"
        # 26 is the total number of bytes output,
        # the offset for any auxiliary strip data that will then be appended
        # (123 + 26, 456 + 26) == (149, 482)
        b"\x95\x00\x00\x00\xe2\x01\x00\x00"
    )


def test_no_duplicate_50741_tag() -> None:
    assert TAG_IDS["MakerNoteSafety"] == 50741
    assert TAG_IDS["BestQualityScale"] == 50780


def test_iptc(tmp_path: Path) -> None:
    out = tmp_path / "temp.tiff"
    with Image.open("Tests/images/hopper.Lab.tif") as im:
        im.save(out)


@pytest.mark.parametrize("value, expected", ((b"test", "test"), (1, "1")))
def test_writing_other_types_to_ascii(
    value: bytes | int, expected: str, tmp_path: Path
) -> None:
    info = TiffImagePlugin.ImageFileDirectory_v2()

    tag = TiffTags.TAGS_V2[271]
    assert tag.type == TiffTags.ASCII

    info[271] = value

    im = hopper()
    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info)

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert reloaded.tag_v2[271] == expected


@pytest.mark.parametrize("value", (1, IFDRational(1)))
def test_writing_other_types_to_bytes(value: int | IFDRational, tmp_path: Path) -> None:
    im = hopper()
    info = TiffImagePlugin.ImageFileDirectory_v2()

    tag = TiffTags.TAGS_V2[700]
    assert tag.type == TiffTags.BYTE

    info[700] = value

    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info)

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert reloaded.tag_v2[700] == b"\x01"


@pytest.mark.parametrize("value", (1, IFDRational(1)))
def test_writing_other_types_to_undefined(
    value: int | IFDRational, tmp_path: Path
) -> None:
    im = hopper()
    info = TiffImagePlugin.ImageFileDirectory_v2()

    tag = TiffTags.TAGS_V2[33723]
    assert tag.type == TiffTags.UNDEFINED

    info[33723] = value

    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info)

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert reloaded.tag_v2[33723] == b"1"


def test_undefined_zero(tmp_path: Path) -> None:
    # Check that the tag has not been changed since this test was created
    tag = TiffTags.TAGS_V2[45059]
    assert tag.type == TiffTags.UNDEFINED
    assert tag.length == 0

    info = TiffImagePlugin.ImageFileDirectory(b"II*\x00\x08\x00\x00\x00")
    info[45059] = b"test"

    # Assert that the tag value does not change by setting it to itself
    original = info[45059]
    info[45059] = info[45059]
    assert info[45059] == original


def test_empty_metadata() -> None:
    f = io.BytesIO(b"II*\x00\x08\x00\x00\x00")
    head = f.read(8)
    info = TiffImagePlugin.ImageFileDirectory(head)
    # Should not raise struct.error.
    with pytest.warns(UserWarning, match="Corrupt EXIF data"):
        info.load(f)


def test_iccprofile(tmp_path: Path) -> None:
    # https://github.com/python-pillow/Pillow/issues/1462
    out = tmp_path / "temp.tiff"
    with Image.open("Tests/images/hopper.iccprofile.tif") as im:
        im.save(out)

    with Image.open(out) as reloaded:
        assert not isinstance(im.info["icc_profile"], tuple)
        assert im.info["icc_profile"] == reloaded.info["icc_profile"]


def test_iccprofile_binary() -> None:
    # https://github.com/python-pillow/Pillow/issues/1526
    # We should be able to load this,
    # but probably won't be able to save it.

    with Image.open("Tests/images/hopper.iccprofile_binary.tif") as im:
        assert isinstance(im, TiffImagePlugin.TiffImageFile)
        assert im.tag_v2.tagtype[34675] == 1
        assert im.info["icc_profile"]


def test_iccprofile_save_png(tmp_path: Path) -> None:
    with Image.open("Tests/images/hopper.iccprofile.tif") as im:
        outfile = tmp_path / "temp.png"
        im.save(outfile)


def test_iccprofile_binary_save_png(tmp_path: Path) -> None:
    with Image.open("Tests/images/hopper.iccprofile_binary.tif") as im:
        outfile = tmp_path / "temp.png"
        im.save(outfile)


def test_exif_div_zero(tmp_path: Path) -> None:
    im = hopper()
    info = TiffImagePlugin.ImageFileDirectory_v2()
    info[41988] = TiffImagePlugin.IFDRational(0, 0)

    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info, compression="raw")

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert 0 == reloaded.tag_v2[41988].numerator
        assert 0 == reloaded.tag_v2[41988].denominator


def test_ifd_unsigned_rational(tmp_path: Path) -> None:
    im = hopper()
    info = TiffImagePlugin.ImageFileDirectory_v2()

    max_long = 2**32 - 1

    # 4 bytes unsigned long
    numerator = max_long

    info[41493] = TiffImagePlugin.IFDRational(numerator, 1)

    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info, compression="raw")

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert max_long == reloaded.tag_v2[41493].numerator
        assert 1 == reloaded.tag_v2[41493].denominator

    # out of bounds of 4 byte unsigned long
    numerator = max_long + 1

    info[41493] = TiffImagePlugin.IFDRational(numerator, 1)

    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info, compression="raw")

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert max_long == reloaded.tag_v2[41493].numerator
        assert 1 == reloaded.tag_v2[41493].denominator


@pytest.mark.parametrize(
    "numerator, denominator, expected",
    (
        (2**31 - 1, -(2**31), None),  # pair of 4 byte signed longs
        (-(2**31), 2**31 - 1, None),
        (-(2**31) - 1, 1, (2**31 - 1, -1)),  # out of bounds of 4 byte signed long
        (-1, 0, None),  # IFDRational nan
    ),
)
def test_ifd_signed_rational(
    numerator: int, denominator: int, expected: tuple[int, int] | None, tmp_path: Path
) -> None:
    im = hopper()
    info = TiffImagePlugin.ImageFileDirectory_v2()

    info[37380] = TiffImagePlugin.IFDRational(numerator, denominator)

    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info, compression="raw")

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        if expected is None:
            expected = (numerator, denominator)
        assert (
            reloaded.tag_v2[37380].numerator,
            reloaded.tag_v2[37380].denominator,
        ) == expected


def test_ifd_signed_long(tmp_path: Path) -> None:
    im = hopper()
    info = TiffImagePlugin.ImageFileDirectory_v2()

    info[37000] = -60000

    out = tmp_path / "temp.tiff"
    im.save(out, tiffinfo=info, compression="raw")

    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert reloaded.tag_v2[37000] == -60000


def test_empty_values() -> None:
    data = io.BytesIO(
        b"II*\x00\x08\x00\x00\x00\x03\x00\x1a\x01\x05\x00\x00\x00\x00\x00"
        b"\x00\x00\x00\x00\x1b\x01\x05\x00\x00\x00\x00\x00\x00\x00\x00\x00"
        b"\x98\x82\x02\x00\x07\x00\x00\x002\x00\x00\x00\x00\x00\x00\x00a "
        b"text\x00\x00"
    )
    head = data.read(8)
    info = TiffImagePlugin.ImageFileDirectory_v2(head)
    info.load(data)
    # Should not raise ValueError.
    info_dict = dict(info)
    assert 33432 in info_dict


def test_photoshop_info(tmp_path: Path) -> None:
    with Image.open("Tests/images/issue_2278.tif") as im:
        assert isinstance(im, TiffImagePlugin.TiffImageFile)
        assert len(im.tag_v2[34377]) == 70
        assert isinstance(im.tag_v2[34377], bytes)
        out = tmp_path / "temp.tiff"
        im.save(out)
    with Image.open(out) as reloaded:
        assert isinstance(reloaded, TiffImagePlugin.TiffImageFile)
        assert len(reloaded.tag_v2[34377]) == 70
        assert isinstance(reloaded.tag_v2[34377], bytes)


def test_too_many_entries() -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2()

    #    277: ("SamplesPerPixel", SHORT, 1),
    ifd._tagdata[277] = struct.pack("<hh", 4, 4)
    ifd.tagtype[277] = TiffTags.SHORT

    # Should not raise ValueError.
    with pytest.warns(UserWarning, match="Metadata Warning"):
        assert ifd[277] == 4


def test_too_many_entries_in_group() -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2(group=ExifTags.IFD.GPSInfo)

    #    6: ("GPSAltitude", RATIONAL, 1),
    with pytest.warns(UserWarning, match="Metadata Warning"):
        ifd[ExifTags.GPS.GPSAltitude] = (1, 2)
    assert ifd[ExifTags.GPS.GPSAltitude] == 1


def test_photometric_interpretation_multiple_values() -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2()

    # A PhotometricInterpretation tag with two values,
    # followed by a duplicate PhotometricInterpretation tag with one value
    tag_count = struct.pack("<H", 2)
    tags = struct.pack(
        "<HHL2H", TiffImagePlugin.PHOTOMETRIC_INTERPRETATION, TiffTags.SHORT, 2, 1, 2
    ) + struct.pack(
        "<HHL2H", TiffImagePlugin.PHOTOMETRIC_INTERPRETATION, TiffTags.SHORT, 1, 1, 0
    )
    next_offset = struct.pack("<L", 0)

    ifd.load(io.BytesIO(tag_count + tags + next_offset))
    assert TiffImagePlugin.PHOTOMETRIC_INTERPRETATION not in ifd

    # Test setting the tag on the IFD directly
    ifd[TiffImagePlugin.PHOTOMETRIC_INTERPRETATION] = (1, 2)
    assert TiffImagePlugin.PHOTOMETRIC_INTERPRETATION not in ifd


@pytest.mark.parametrize(
    "typ, count",
    (
        (0, 1),  # Unsupported type
        (TiffTags.SHORT, 0),  # No data
    ),
)
def test_duplicate_of_skipped_tag(typ: int, count: int) -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2()

    # An ImageWidth tag that is skipped,
    # followed by a duplicate ImageWidth tag that is valid
    tag_count = struct.pack("<H", 2)
    tags = struct.pack("<HHL2H", 256, typ, count, 1, 0) + struct.pack(
        "<HHL2H", 256, TiffTags.SHORT, 1, 1, 0
    )
    next_offset = struct.pack("<L", 0)

    ifd.load(io.BytesIO(tag_count + tags + next_offset))
    assert 256 not in ifd


def test_tag_offset() -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2(b"II\x2b\x00" + b"\x00" * 12)

    tag_count = struct.pack("<Q", 1)
    tag = struct.pack("<HHQQ", 0, 1, 9, 2**63)
    next_offset = struct.pack("Q", 0)

    f = io.BytesIO(tag_count + tag + next_offset)
    ifd.load(f)
    with pytest.warns(UserWarning, match="Tag offset too large"):
        ifd[0]


def test_overlapping_tag_offsets(tmp_path: Path) -> None:
    with Image.open("Tests/images/overlapping_tag_offsets.tiff") as reloaded:
        reloaded.seek(1)
        exif = reloaded.getexif()
        with pytest.warns(UserWarning, match="Overlapping tag data. Skipping tag 269"):
            exif.get(269)


def test_shared_resolution_offset() -> None:
    # XResolution and YResolution both use the same 8 bytes
    entries = (
        (256, 4, 1, 1),
        (257, 4, 1, 1),
        (258, 3, 1, 8),
        (259, 3, 1, 1),
        (262, 3, 1, 1),
        (273, 4, 1, 8),
        (278, 4, 1, 1),
        (279, 4, 1, 1),
        (282, 5, 1, 146),
        (283, 5, 1, 146),
        (296, 3, 1, 2),
    )
    data = (
        b"II*\x00"
        + struct.pack("<LH", 8, len(entries))
        + b"".join(struct.pack("<HHLL", *entry) for entry in entries)
    )
    data += struct.pack("<LLL", 0, 72, 1)
    with Image.open(io.BytesIO(data)) as im:
        assert isinstance(im, TiffImagePlugin.TiffImageFile)
        assert im.info["dpi"] == (72, 72)


def _overlapping_ifd(offset: int, *entries: tuple[int, int, int, int]) -> bytes:
    """An IFD, followed by data that tags 60000 and 60001 both use"""
    count = len(entries) + 2
    data_offset = offset + 2 + count * 12 + 4
    return (
        struct.pack("<H", count)
        + b"".join(
            struct.pack("<HHLL", *entry)
            for entry in (
                *entries,
                (60000, 7, 100, data_offset),
                (60001, 7, 100, data_offset),
            )
        )
        + struct.pack("<L", 0)
        + b"a" * 100
    )


def test_overlapping_tag_offsets_exif() -> None:
    exif = Image.Exif()
    exif.load(b"Exif\x00\x00II*\x00" + struct.pack("<L", 8) + _overlapping_ifd(8))
    for tag in (60000, 60001):
        with pytest.warns(UserWarning, match=f"Skipping tag {tag}"):
            assert not exif[tag]


def test_reload_tag_offsets() -> None:
    # An IFD does not overlap with itself
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[270] = "a" * 100
    fp = io.BytesIO(b"II*\x00" + struct.pack("<L", 8) + ifd.tobytes(8))

    info = TiffImagePlugin.ImageFileDirectory_v2(fp.read(8))
    for _ in range(2):
        fp.seek(8)
        info.load(fp)
        assert info[270] == "a" * 100


def test_overlapping_tag_offsets_nested_ifd() -> None:
    data = b"II*\x00" + struct.pack("<LHHHLLL", 8, 1, 0x8769, 4, 1, 26, 0)
    exif = Image.Exif()
    exif.load(data + _overlapping_ifd(26))
    with pytest.warns(UserWarning, match="Overlapping tag data"):
        ifd = exif.get_ifd(ExifTags.IFD.Exif)
    assert not ifd[60000]
    assert not ifd[60001]


def test_overlapping_tag_offsets_frames_exif() -> None:
    # Two frames, each with an Exif IFD pointing at the same data
    shared = 8
    first_exif = shared + 100
    exif_size = 2 + 12 + 4
    first_frame = first_exif + 2 * exif_size
    entries = (
        (256, 4, 1, 1),
        (257, 4, 1, 1),
        (258, 3, 1, 8),
        (259, 3, 1, 1),
        (262, 3, 1, 1),
        (273, 4, 1, shared),
        (278, 4, 1, 1),
        (279, 4, 1, 1),
    )
    frame_size = 2 + (len(entries) + 1) * 12 + 4

    data = b"II*\x00" + struct.pack("<L", first_frame) + b"a" * 100
    for _ in range(2):
        data += struct.pack("<HHHLLL", 1, 37500, 7, 100, shared, 0)
    for i in range(2):
        next_frame = first_frame + frame_size if i == 0 else 0
        frame_entries = entries + ((0x8769, 4, 1, first_exif + i * exif_size),)
        data += (
            struct.pack("<H", len(frame_entries))
            + b"".join(struct.pack("<HHLL", *entry) for entry in frame_entries)
            + struct.pack("<L", next_frame)
        )

    with Image.open(io.BytesIO(data)) as im:
        im.getexif().get_ifd(ExifTags.IFD.Exif).get(37500)
        im.seek(1)
        with pytest.warns(UserWarning, match="Overlapping tag data"):
            assert not im.getexif().get_ifd(ExifTags.IFD.Exif).get(37500)


def test_overlapping_tag_offsets_child_images() -> None:
    def ifd(*extra: tuple[int, int, int, int]) -> bytes:
        entries = (
            (256, 4, 1, 1),
            (257, 4, 1, 1),
            (258, 3, 1, 8),
            (259, 3, 1, 1),
            (262, 3, 1, 1),
            (273, 4, 1, 8),
            (278, 4, 1, 1),
            (279, 4, 1, 1),
            *extra,
        )
        return (
            struct.pack("<H", len(entries))
            + b"".join(struct.pack("<HHLL", *entry) for entry in entries)
            + struct.pack("<L", 0)
        )

    ifd_size = 2 + 9 * 12 + 4
    subifds = 8 + ifd_size
    children = (subifds + 8, subifds + 8 + ifd_size)
    shared_data = children[1] + ifd_size
    child = ifd((60000, 7, 100, shared_data))
    data = (
        b"II*\x00"
        + struct.pack("<L", 8)
        + ifd((330, 4, 2, subifds))
        + struct.pack("<LL", *children)
        + child * 2
        + b"a" * 100
    )
    with Image.open(io.BytesIO(data)) as im:
        assert isinstance(im, TiffImagePlugin.TiffImageFile)
        child_images = im.get_child_images()
    assert len(child_images) == 2
    for child_im in child_images:
        assert isinstance(child_im, TiffImagePlugin.TiffImageFile)
        with pytest.warns(UserWarning, match="Overlapping tag data"):
            assert not child_im.tag_v2[60000]


def test_overlapping_tag_offsets_legacy() -> None:
    fp = io.BytesIO(b"II*\x00" + struct.pack("<L", 8) + _overlapping_ifd(8))
    v2 = TiffImagePlugin.ImageFileDirectory_v2(fp.read(8))
    v2.load(fp)
    v1 = TiffImagePlugin.ImageFileDirectory_v1.from_v2(v2)
    copied_v2 = v1.to_v2()
    with pytest.warns(UserWarning, match="Overlapping tag data"):
        assert v1[60000] == (b"",)
    with pytest.warns(UserWarning, match="Overlapping tag data"):
        assert copied_v2[60000] == b""


def test_tag_group_data() -> None:
    base_ifd = TiffImagePlugin.ImageFileDirectory_v2()
    interop_ifd = TiffImagePlugin.ImageFileDirectory_v2(group=40965)
    for ifd in (base_ifd, interop_ifd):
        ifd[2] = "test"
        ifd[256] = 10

    assert base_ifd.tagtype[256] == 4
    assert interop_ifd.tagtype[256] != base_ifd.tagtype[256]

    assert interop_ifd.tagtype[2] == 7
    assert base_ifd.tagtype[2] != interop_ifd.tagtype[256]


# Exif 2.31 table 15: GPSDOP (11) and GPSHPositioningError (31) are both
# RATIONAL with a count of 1.
@pytest.mark.parametrize("tag", (11, 31))
@pytest.mark.parametrize("value", (4.5, 4))
def test_gps_rational_tag_type(tag: int, value: float, tmp_path: Path) -> None:
    gps_ifd = TiffImagePlugin.ImageFileDirectory_v2(group=34853)
    gps_ifd[tag] = value
    assert gps_ifd.tagtype[tag] == TiffTags.RATIONAL
    assert gps_ifd[tag] == value

    out = tmp_path / "temp.jpg"
    im = hopper()
    exif = im.getexif()
    exif.get_ifd(34853)[tag] = value
    im.save(out, exif=exif)

    with Image.open(out) as reloaded:
        exif = reloaded.getexif()
        gps = exif.get_ifd(34853)
        assert isinstance(gps[tag], IFDRational)
        assert gps[tag] == value


def test_empty_subifd(tmp_path: Path) -> None:
    out = tmp_path / "temp.jpg"

    im = hopper()
    exif = im.getexif()
    exif[TiffImagePlugin.EXIFIFD] = {}
    im.save(out, exif=exif)

    with Image.open(out) as reloaded:
        exif = reloaded.getexif()
        assert exif.get_ifd(TiffImagePlugin.EXIFIFD) == {}
