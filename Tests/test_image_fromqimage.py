from __future__ import annotations

import warnings

import pytest

from PIL import Image

with warnings.catch_warnings(action="ignore", category=DeprecationWarning):
    from PIL import ImageQt

from .helper import assert_image_equal, hopper

pytestmark = pytest.mark.skipif(
    not ImageQt.qt_is_installed, reason="Qt bindings are not installed"
)

ims: list[Image.Image] = []


def setup_module() -> None:
    ims.append(hopper())
    ims.append(Image.open("Tests/images/transparent.png"))
    ims.append(Image.open("Tests/images/7x13.png"))


def teardown_module() -> None:
    for im in ims:
        im.close()


@pytest.mark.parametrize("mode", ("1", "L", "P", "RGB", "RGBA"))
def test_sanity(mode: str) -> None:
    for im in ims:
        expected = im.convert(mode)

        # PIL -> Qt
        intermediate = expected.toqimage()
        # Qt -> PIL
        result = ImageQt.fromqimage(intermediate)

        if intermediate.hasAlphaChannel():
            assert_image_equal(result.convert("RGBA"), expected.convert("RGBA"))
        else:
            assert_image_equal(result, expected.convert("RGB"))
