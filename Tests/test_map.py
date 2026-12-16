from __future__ import annotations

import sys

import pytest

from PIL import Image


def test_overflow(monkeypatch: pytest.MonkeyPatch) -> None:
    # There is the potential to overflow comparisons in map.c
    # if there are > SIZE_MAX bytes in the image or if
    # the file encodes an offset that makes
    # (offset + size(bytes)) > SIZE_MAX

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", None)

    with pytest.raises(OSError, match="Truncated File Read"):
        Image.open("Tests/images/l2rgb_read.bmp")


@pytest.mark.skipif(sys.maxsize <= 2**32, reason="Requires 64-bit system")
def test_ysize() -> None:
    # Should not raise 'Integer overflow in ysize'
    with pytest.raises(ValueError, match="buffer is not large enough"):
        Image.frombuffer("L", (46341, 46341), b"")
