from __future__ import annotations

import io

import pytest

from PIL import Image, ImtImagePlugin

from .helper import assert_image_equal_tofile


def test_sanity() -> None:
    with pytest.warns(DeprecationWarning, match="IMT image format"):
        im = Image.open("Tests/images/bw_gradient.imt")
    with im:
        assert_image_equal_tofile(im, "Tests/images/bw_gradient.png")


@pytest.mark.filterwarnings("error:IMT image format:DeprecationWarning")
@pytest.mark.parametrize(
    "data", (b"\n", b"\n-", b"width 1\n", b"width 1\npixel n8\n\x0c")
)
def test_invalid_file(data: bytes) -> None:
    with io.BytesIO(data) as fp:
        with pytest.raises(SyntaxError):
            ImtImagePlugin.ImtImageFile(fp)
