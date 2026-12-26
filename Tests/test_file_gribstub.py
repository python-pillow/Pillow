from __future__ import annotations

from typing import IO

import pytest

from PIL import GribStubImagePlugin, Image, ImageFile

from .helper import hopper

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

TEST_FILE = "Tests/images/WAlaska.wind.7days.grb"


def test_open() -> None:
    # Act
    with pytest.warns(DeprecationWarning, match="GRIB stub plugin"):
        im = Image.open(TEST_FILE)
    with im:
        # Assert
        assert im.format == "GRIB"

        # Dummy data from the stub
        assert im.mode == "F"
        assert im.size == (0, 0)


def test_invalid_file() -> None:
    # Arrange
    invalid_file = "Tests/images/flower.jpg"

    # Act / Assert
    with pytest.raises(SyntaxError):
        GribStubImagePlugin.GribStubImageFile(invalid_file)


def test_load() -> None:
    # Arrange
    with pytest.warns(DeprecationWarning, match="GRIB stub plugin"):
        im = Image.open(TEST_FILE)
    with im:
        # Act / Assert: stub cannot load without an implemented handler
        with pytest.raises(OSError):
            im.load()


def test_save(tmp_path: Path) -> None:
    # Arrange
    im = hopper()
    tmpfile = tmp_path / "temp.grib"

    # Act / Assert: stub cannot save without an implemented handler
    with pytest.raises(OSError):
        im.save(tmpfile)


def test_handler(tmp_path: Path) -> None:
    class TestHandler(ImageFile.StubHandler):
        opened = False
        loaded = False
        saved = False

        def open(self, im: Image.Image) -> None:
            self.opened = True
            im._size = (1, 1)

        def load(self, im: ImageFile.ImageFile) -> Image.Image:
            self.loaded = True
            return Image.new("RGB", (1, 1))

        def is_loaded(self) -> bool:
            return self.loaded

        def save(self, im: Image.Image, fp: IO[bytes], filename: str) -> None:
            self.saved = True

    handler = TestHandler()
    GribStubImagePlugin.register_handler(handler)
    with pytest.warns(DeprecationWarning, match="GRIB stub plugin"):
        im = Image.open(TEST_FILE)
    with im:
        assert handler.opened
        assert not handler.is_loaded()

        fp = im.fp
        im.load()
        assert handler.is_loaded()
        assert fp is not None
        assert fp.closed

        temp_file = tmp_path / "temp.grib"
        with pytest.warns(DeprecationWarning, match="GRIB stub plugin"):
            im.save(temp_file)
        assert handler.saved

    GribStubImagePlugin.register_handler(None)
