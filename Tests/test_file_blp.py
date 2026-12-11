from __future__ import annotations

import struct
from io import BytesIO

import pytest

from PIL import BlpImagePlugin, Image

from .helper import (
    assert_image_equal_tofile,
    assert_image_similar_tofile,
    hopper,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path


def test_load_blp1() -> None:
    with Image.open("Tests/images/blp/blp1_jpeg.blp") as im:
        assert_image_equal_tofile(im, "Tests/images/blp/blp1_jpeg.png")

    with Image.open("Tests/images/blp/blp1_jpeg2.blp") as im:
        assert im.mode == "RGBA"
        im.load()


def test_load_blp2_raw() -> None:
    with Image.open("Tests/images/blp/blp2_raw.blp") as im:
        assert_image_equal_tofile(im, "Tests/images/blp/blp2_raw.png")


def test_load_blp2_dxt1() -> None:
    with Image.open("Tests/images/blp/blp2_dxt1.blp") as im:
        assert_image_equal_tofile(im, "Tests/images/blp/blp2_dxt1.png")


def test_load_blp2_dxt1a() -> None:
    with Image.open("Tests/images/blp/blp2_dxt1a.blp") as im:
        assert_image_equal_tofile(im, "Tests/images/blp/blp2_dxt1a.png")


def test_load_blp2_narrow() -> None:
    data = b"".join(struct.pack("<HHI", color, 0, 0) for color in (0xF800, 0x001F))
    b = BytesIO(
        b"BLP2"
        + struct.pack("<i", 1)
        + bytes((BlpImagePlugin.Encoding.DXT, 1, BlpImagePlugin.AlphaEncoding.DXT1, 0))
        + struct.pack("<II", 1, 8)  # image size
        + struct.pack("<16I", 20 + 16 * 4 * 2 + 256 * 4, *[0] * 15)
        + struct.pack("<16I", len(data), *[0] * 15)
        + bytes(256 * 4)
        + data
    )
    with Image.open(b) as im:
        assert (
            im.get_flattened_data() == ((248, 0, 0, 255),) * 4 + ((0, 0, 248, 255),) * 4
        )


def test_invalid_file() -> None:
    invalid_file = "Tests/images/flower.jpg"

    with pytest.raises(BlpImagePlugin.BLPFormatError):
        BlpImagePlugin.BlpImageFile(invalid_file)


def test_save(tmp_path: Path) -> None:
    f = tmp_path / "temp.blp"

    for version in ("BLP1", "BLP2"):
        im = hopper("P")
        im.save(f, blp_version=version)

        assert_image_equal_tofile(im.convert("RGB"), f)

        with Image.open("Tests/images/transparent.png") as im:
            f = tmp_path / "temp.blp"
            im.convert("P").save(f, blp_version=version)

            assert_image_similar_tofile(im, f, 8)

    im = hopper()
    with pytest.raises(ValueError, match="Unsupported BLP image mode"):
        im.save(f)


@pytest.mark.parametrize("version, header_size", (("BLP1", 28), ("BLP2", 20)))
def test_save_mipmap_offset(tmp_path: Path, version: str, header_size: int) -> None:
    f = tmp_path / "temp.blp"
    im = hopper("P")
    im.save(f, blp_version=version)

    with open(f, "rb") as fp:
        data = fp.read()
    (offset,) = struct.unpack_from("<I", data, header_size)
    assert data[offset:] == im.tobytes()


@pytest.mark.parametrize(
    "test_file",
    [
        "Tests/images/timeout-060745d3f534ad6e4128c51d336ea5489182c69d.blp",
        "Tests/images/timeout-31c8f86233ea728339c6e586be7af661a09b5b98.blp",
        "Tests/images/timeout-60d8b7c8469d59fc9ffff6b3a3dc0faeae6ea8ee.blp",
        "Tests/images/timeout-8073b430977660cdd48d96f6406ddfd4114e69c7.blp",
        "Tests/images/timeout-bba4f2e026b5786529370e5dfe9a11b1bf991f07.blp",
        "Tests/images/timeout-d6ec061c4afdef39d3edf6da8927240bb07fe9b7.blp",
        "Tests/images/timeout-ef9112a065e7183fa7faa2e18929b03e44ee16bf.blp",
    ],
)
def test_crashes(test_file: str) -> None:
    with open(test_file, "rb") as f:
        with Image.open(f) as im:
            with pytest.raises(OSError):
                im.load()
