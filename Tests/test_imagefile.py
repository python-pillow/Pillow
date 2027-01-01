from __future__ import annotations

import gzip
import tempfile
import zipfile
from io import BytesIO
from typing import Any

import pytest

from PIL import (
    BmpImagePlugin,
    EpsImagePlugin,
    Image,
    ImageFile,
    UnidentifiedImageError,
    _binary,
    features,
)

from .helper import (
    assert_image,
    assert_image_equal,
    assert_image_similar,
    fromstring,
    hopper,
    skip_unless_feature,
    tostring,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path


class MockPyDecoder(ImageFile.PyDecoder):
    last: MockPyDecoder

    def __init__(self, mode: str, *args: Any) -> None:
        MockPyDecoder.last = self

        super().__init__(mode, *args)

    def decode(self, buffer: Image.DecoderInput) -> tuple[int, int]:
        # eof
        return -1, 0

    def cleanup(self) -> None:
        self.cleanup_called = True


class MockPyEncoder(ImageFile.PyEncoder):
    last: MockPyEncoder | None

    def __init__(self, mode: str, *args: Any) -> None:
        MockPyEncoder.last = self

        super().__init__(mode, *args)

    def encode(self, bufsize: int) -> tuple[int, int, bytes]:
        return 1, 1, b"a"

    def cleanup(self) -> None:
        self.cleanup_called = True


xoff, yoff, xsize, ysize = 10, 20, 100, 100


class MockImageFile(ImageFile.ImageFile):
    def _open(self) -> None:
        self._mode = "RGBA"
        self._size = (200, 200)
        self.tile = [
            ImageFile._Tile("MOCK", (xoff, yoff, xoff + xsize, yoff + ysize), 32)
        ]


class TestImageFile:
    def test_parser(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def roundtrip(format: str) -> tuple[Image.Image, Image.Image]:
            im = hopper("L").resize((1000, 1000), Image.Resampling.NEAREST)
            if format in {"MSP", "XBM"}:
                im = im.convert("1")

            test_file = BytesIO()

            im.copy().save(test_file, format)

            data = test_file.getvalue()

            parser = ImageFile.Parser()
            parser.feed(data)
            im_out = parser.close()

            return im, im_out

        assert_image_equal(*roundtrip("BMP"))
        im1, im2 = roundtrip("GIF")
        assert_image_equal(im1.convert("RGB"), im2.convert("RGB"))
        with pytest.warns(DeprecationWarning, match="IM image format"):
            assert_image_equal(*roundtrip("IM"))
        assert_image_equal(*roundtrip("MSP"))
        if features.check("zlib"):
            # force multiple blocks in PNG driver
            monkeypatch.setattr(ImageFile, "MAXBLOCK", 8192)
            assert_image_equal(*roundtrip("PNG"))
        assert_image_equal(*roundtrip("PPM"))
        assert_image_equal(*roundtrip("TIFF"))
        assert_image_equal(*roundtrip("XBM"))
        assert_image_equal(*roundtrip("TGA"))
        assert_image_equal(*roundtrip("PCX"))

        if EpsImagePlugin.has_ghostscript():
            im1, im2 = roundtrip("EPS")
            # This test fails on Ubuntu 12.04, PPC (Bigendian) It
            # appears to be a ghostscript 9.05 bug, since the
            # ghostscript rendering is wonky and the file is identical
            # to that written on ubuntu 12.04 x64
            # md5sum: ba974835ff2d6f3f2fd0053a23521d4a

            # EPS comes back in RGB:
            assert_image_similar(im1, im2.convert("L"), 20)

        if features.check("jpg"):
            im1, im2 = roundtrip("JPEG")  # lossy compression
            assert_image(im1, im2.mode, im2.size)

        with pytest.raises(OSError):
            roundtrip("PDF")

    @pytest.mark.parametrize(
        "path",
        (
            # Test decoders with pulls_fd
            "Tests/images/hopper.qoi",
            "Tests/images/hopper.sgi",
            # Test format that has load()
            pytest.param(
                "Tests/images/g4_orientation_6.tif",
                marks=skip_unless_feature("libtiff"),
            ),
            # Test that format's load_end() is called
            "Tests/images/mask_1.cur",
            "Tests/images/rgb32rle_top_right.tga",
        ),
    )
    def test_parser_feed(self, path: str) -> None:
        with open(path, "rb") as f:
            data = f.read()

        with ImageFile.Parser() as p:
            p.feed(data)
        assert p.image is not None

        with Image.open(path) as expected:
            assert_image_equal(p.image, expected)

    def test_parser_cleanup(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(Image, "ID", ["MOCK"])
        monkeypatch.setattr(Image, "OPEN", {"MOCK": (MockImageFile, None)})
        Image.register_decoder("MOCK", MockPyDecoder)
        with ImageFile.Parser() as p:
            p.feed(b"a" * 33)
        last: MockPyDecoder | None = MockPyDecoder.last
        assert last
        assert last.cleanup_called

        with pytest.raises(OSError, match="image was incomplete"):
            with ImageFile.Parser() as p:
                p.feed(b"")
        last = MockPyDecoder.last
        assert last
        assert last.cleanup_called

    def test_ico(self) -> None:
        with open("Tests/images/python.ico", "rb") as f:
            data = f.read()
        with ImageFile.Parser() as p:
            p.feed(data)
            assert p.image is not None
            assert (48, 48) == p.image.size

    @pytest.mark.filterwarnings("ignore:Corrupt EXIF data")
    def test_incremental_tiff(self) -> None:
        with ImageFile.Parser() as p:
            with open("Tests/images/hopper.tif", "rb") as f:
                p.feed(f.read(1024))

                # Check that insufficient data was given in the first feed
                assert not p.image

                p.feed(f.read())
            assert p.image is not None
            assert (128, 128) == p.image.size

    @skip_unless_feature("webp")
    def test_incremental_webp(self) -> None:
        with ImageFile.Parser() as p:
            with open("Tests/images/hopper.webp", "rb") as f:
                p.feed(f.read(1024))

                # Check that insufficient data was given in the first feed
                assert not p.image

                p.feed(f.read())
            assert p.image is not None
            assert (128, 128) == p.image.size

    @skip_unless_feature("zlib")
    def test_safeblock(self, monkeypatch: pytest.MonkeyPatch) -> None:
        im1 = hopper()

        monkeypatch.setattr(ImageFile, "SAFEBLOCK", 1)
        im2 = fromstring(tostring(im1, "PNG"))

        assert_image_equal(im1, im2)

    def test_tile_size(self) -> None:
        with open("Tests/images/hopper.tif", "rb") as im_fp:
            data = im_fp.read()

        reads = []

        class FP(BytesIO):
            def read(self, size: int | None = None) -> bytes:
                reads.append(size)
                return super().read(size)

        fp = FP(data)
        with Image.open(fp) as im:
            assert len(im.tile) == 7
            last_offset = max(tile.offset for tile in im.tile)

            im.load()

        # Despite multiple tiles, no more than one should cause a read of maxblock size
        assert reads.count(im.decodermaxblock) <= 1
        # Assert the last tile only tried to read until the end of the file
        assert reads.count(len(data) - last_offset) == 1

    @pytest.mark.parametrize("ext", ("bmp", "jpg", "ppm", "tif"))
    def test_file_object_without_fileno(self, ext: str) -> None:
        b = BytesIO()
        with zipfile.ZipFile(b, "w") as zf:
            zf.write(f"Tests/images/hopper.{ext}", "hopper")
        with zipfile.ZipFile(b) as zf, zf.open("hopper") as fp:
            with Image.open(fp) as im, Image.open(f"Tests/images/hopper.{ext}") as im2:
                assert_image_equal(im, im2)

    def test_file_object_with_other_fileno(self, tmp_path: Path) -> None:
        # fileno() is the descriptor of the smaller, compressed file
        im = Image.new("RGB", (100, 100), "red")
        b = BytesIO()
        im.save(b, "BMP")
        with gzip.open(tmp_path / "temp.bmp.gz", "wb") as fp:
            fp.write(b.getvalue())
        with gzip.open(tmp_path / "temp.bmp.gz") as fp:
            with Image.open(fp) as reloaded:  # type: ignore[arg-type]
                assert_image_equal(reloaded, im)

    def test_raise_typeerror(self) -> None:
        with pytest.raises(TypeError):
            parser = ImageFile.Parser()
            parser.feed(1)  # type: ignore[arg-type]

    def test_negative_stride(self) -> None:
        with open("Tests/images/raw_negative_stride.bin", "rb") as f:
            input = f.read()
        p = ImageFile.Parser()
        p.feed(input)
        with pytest.raises(OSError):
            p.close()

    def test_negative_offset(self) -> None:
        with Image.open("Tests/images/raw_negative_stride.bin") as im:
            with pytest.raises(ValueError, match="Tile offset cannot be negative"):
                im.load()

    def test_seek_rewind(self) -> None:
        class RewindImageFile(ImageFile.SeekableImageFile):
            def _open(self) -> None:
                self._mode = "1"
                self._size = (1, 1)
                self._frame = 0
                self.n_frames = 4

            def _seek_to(self, frame: int) -> None:
                self._frame = frame

                if frame == 3:
                    self._mode = "L"

                    msg = "Seek error"
                    raise ValueError(msg)

            def tell(self) -> int:
                return self._frame

            def load(self) -> Image.core.PixelAccess | None:
                self.frombytes(b"\x00")
                return super().load()

        fp = BytesIO()
        im = RewindImageFile(fp)
        im.seek(1)
        im.load()

        with pytest.raises(ValueError, match="Seek error"):
            im.seek(3)
        assert im.tell() == 1
        assert im._im is None

    @pytest.mark.parametrize("size", ((1, 0), (0, 1), (0, 0)))
    def test_zero_dimension_seek(self, size: tuple[int, int]) -> None:
        class ZeroImageFile(ImageFile.SeekableImageFile):
            def _open(self) -> None:
                self._mode = "1"
                self._size = (1, 1)
                self._frame = 0
                self.n_frames = 2
                self._im = Image.core.fill(self.mode, self.size)

            def _seek_to(self, frame: int) -> None:
                self._size = (0, 0)
                self.tile = [ImageFile._Tile("raw")]

                self._frame = frame

            def tell(self) -> int:
                return self._frame

        im = ZeroImageFile(BytesIO(b""))
        im.seek(1)
        im.load()

    @pytest.mark.parametrize("xy", ((-1, 0), (0, -1)))
    def test_negative_tile_extents(self, xy: tuple[int, int]) -> None:
        im = Image.new("1", (1, 1))
        fp = BytesIO()
        with pytest.raises(SystemError, match="tile cannot extend outside image"):
            ImageFile._save(im, fp, [ImageFile._Tile("raw", xy + (1, 1), 0, "1")])

    def test_extents_none(self) -> None:
        with Image.open("Tests/images/hopper.jpg") as im:
            im.tile = [im.tile[0]._replace(extents=None)]
            im.load()

        for extents in ("invalid", (0,), ("0", "0", "0", "0")):
            with Image.open("Tests/images/hopper.jpg") as im:
                im.tile = [im.tile[0]._replace(extents=extents)]  # type: ignore[arg-type]
                with pytest.raises(ValueError, match="invalid extents"):
                    im.load()

        im2 = Image.new("L", (1, 1))
        fp = BytesIO()
        tile = ImageFile._Tile("jpeg", None, 0, "L")
        ImageFile._save(im2, fp, [tile])

        for extents in ("invalid", (0,), ("0", "0", "0", "0")):
            tile = tile._replace(extents=extents)  # type: ignore[arg-type]
            with pytest.raises(ValueError, match="invalid extents"):
                ImageFile._save(im2, fp, [tile])

    def test_no_format(self) -> None:
        buf = BytesIO(b"\x00" * 255)

        class DummyImageFile(ImageFile.ImageFile):
            def _open(self) -> None:
                self._mode = "RGB"
                self._size = (1, 1)

        im = DummyImageFile(buf)
        assert im.format is None
        assert im.get_format_mimetype() is None

    def test_oserror(self) -> None:
        im = Image.new("RGB", (1, 1))
        with pytest.raises(OSError):
            im.save(BytesIO(), "JPEG2000", num_resolutions=2)

    def test_truncated(self) -> None:
        b = BytesIO(
            b"BM000000000000"  # head_data
            + _binary.o32le(
                ImageFile.SAFEBLOCK + 1 + 4
            )  # header_size, so BmpImagePlugin will try to read SAFEBLOCK + 1 bytes
            + (
                b"0" * ImageFile.SAFEBLOCK
            )  # only SAFEBLOCK bytes, so that the header is truncated
        )
        with pytest.raises(OSError, match="Truncated File Read"):
            BmpImagePlugin.BmpImageFile(b)

    @skip_unless_feature("zlib")
    def test_truncated_with_errors(self) -> None:
        with Image.open("Tests/images/truncated_image.png") as im:
            with pytest.raises(OSError):
                im.load()

            # Test that the error is raised if loaded a second time
            with pytest.raises(OSError):
                im.load()

    @skip_unless_feature("zlib")
    def test_truncated_without_errors(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with Image.open("Tests/images/truncated_image.png") as im:
            monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)
            im.load()

    @skip_unless_feature("zlib")
    def test_broken_datastream_with_errors(self) -> None:
        with Image.open("Tests/images/broken_data_stream.png") as im:
            with pytest.raises(OSError):
                im.load()

            # Test the error is raised if loaded a second time
            with pytest.raises(OSError):
                im.load()

    @skip_unless_feature("zlib")
    def test_broken_datastream_without_errors(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        with Image.open("Tests/images/broken_data_stream.png") as im:
            monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)
            im.load()

    def test_mmap_partial_tile(self) -> None:
        extents = (0, 0, 128, 64)

        # This image is normally loaded through mmap
        with Image.open("Tests/images/hopper_8bit.pgm") as im:
            im.load()

            assert im.map is not None

        # But a partial tile is not
        with Image.open("Tests/images/hopper_8bit.pgm") as im:
            im.tile = [im.tile[0]._replace(extents=extents)]
            im.load()

            assert im.map is None
            assert im.getbbox() == extents

    def test_unconsumed_data(self) -> None:
        # A decoder that does not consume any data until it has all of it
        size = 1024 * 1024

        class WaitingDecoder(ImageFile.PyDecoder):
            total = 0

            def decode(self, buffer: Image.DecoderInput) -> tuple[int, int]:
                assert isinstance(buffer, bytes)
                WaitingDecoder.total += len(buffer)
                if len(buffer) < size:
                    return 0, 0
                return -1, 0

        class WaitingImageFile(ImageFile.ImageFile):
            def _open(self) -> None:
                self._mode = "L"
                self._size = (1, 1)
                self.tile = [ImageFile._Tile("WAITING")]

        Image.register_decoder("WAITING", WaitingDecoder)
        with WaitingImageFile(BytesIO(b"\x00" * size)) as im:
            im.load()

        # Each byte should be passed to the decoder a bounded number of times
        assert WaitingDecoder.total < size * 4


class CodecsTest:
    @classmethod
    def setup_class(cls) -> None:
        Image.register_decoder("MOCK", MockPyDecoder)
        Image.register_encoder("MOCK", MockPyEncoder)


class TestPyDecoder(CodecsTest):
    def test_setimage(self) -> None:
        buf = BytesIO(b"\x00" * 255)

        im = MockImageFile(buf)

        im.load()

        assert MockPyDecoder.last.state.xoff == xoff
        assert MockPyDecoder.last.state.yoff == yoff
        assert MockPyDecoder.last.state.xsize == xsize
        assert MockPyDecoder.last.state.ysize == ysize

        with pytest.raises(ValueError):
            MockPyDecoder.last.set_as_raw(b"\x00")

    @pytest.mark.parametrize(
        "extents",
        (
            (-10, yoff, xoff + xsize, yoff + ysize),
            (xoff, -10, xoff + xsize, yoff + ysize),
            (xoff, yoff, -10, yoff + ysize),
            (xoff, yoff, xoff + xsize, -10),
            (xoff, yoff, xoff + xsize + 100, yoff + ysize),
            (xoff, yoff, xoff + xsize, yoff + ysize + 100),
        ),
    )
    def test_extents(self, extents: tuple[int, int, int, int]) -> None:
        buf = BytesIO(b"\x00" * 255)

        im = MockImageFile(buf)
        im.tile = [ImageFile._Tile("MOCK", extents, 32)]

        with pytest.raises(ValueError):
            im.load()

    def test_extents_none(self) -> None:
        buf = BytesIO(b"\x00" * 255)

        im = MockImageFile(buf)
        im.tile = [ImageFile._Tile("MOCK", None, 32)]

        im.load()

        assert MockPyDecoder.last.state.xoff == 0
        assert MockPyDecoder.last.state.yoff == 0
        assert MockPyDecoder.last.state.xsize == 200
        assert MockPyDecoder.last.state.ysize == 200

    def test_decode(self) -> None:
        decoder = ImageFile.PyDecoder("")
        with pytest.raises(NotImplementedError):
            decoder.decode(b"")


class TestPyEncoder(CodecsTest):
    def test_setimage(self) -> None:
        buf = BytesIO(b"\x00" * 255)

        im = MockImageFile(buf)

        fp = BytesIO()
        ImageFile._save(
            im,
            fp,
            [
                ImageFile._Tile(
                    "MOCK", (xoff, yoff, xoff + xsize, yoff + ysize), 0, "RGB"
                )
            ],
        )

        assert MockPyEncoder.last
        assert MockPyEncoder.last.state.xoff == xoff
        assert MockPyEncoder.last.state.yoff == yoff
        assert MockPyEncoder.last.state.xsize == xsize
        assert MockPyEncoder.last.state.ysize == ysize

    @pytest.mark.parametrize(
        "extents",
        (
            (-10, yoff, xoff + xsize, yoff + ysize),
            (xoff, -10, xoff + xsize, yoff + ysize),
            (xoff, yoff, -10, yoff + ysize),
            (xoff, yoff, xoff + xsize, -10),
            (xoff, yoff, xoff + xsize + 100, yoff + ysize),
            (xoff, yoff, xoff + xsize, yoff + ysize + 100),
        ),
    )
    def test_extents(self, extents: tuple[int, int, int, int]) -> None:
        buf = BytesIO(b"\x00" * 255)

        im = MockImageFile(buf)

        fp = BytesIO()
        MockPyEncoder.last = None
        with pytest.raises(ValueError):
            ImageFile._save(im, fp, [ImageFile._Tile("MOCK", extents, 0, "RGB")])
        last: MockPyEncoder | None = MockPyEncoder.last
        assert last
        assert last.cleanup_called

        with pytest.raises(ValueError):
            ImageFile._save(im, fp, [ImageFile._Tile("MOCK", extents, 0, "RGB")])

    def test_extents_none(self) -> None:
        buf = BytesIO(b"\x00" * 255)

        im = MockImageFile(buf)
        im.tile = [ImageFile._Tile("MOCK", None, 32)]

        fp = BytesIO()
        ImageFile._save(im, fp, [ImageFile._Tile("MOCK", None, 0, "RGB")])

        assert MockPyEncoder.last
        assert MockPyEncoder.last.state.xoff == 0
        assert MockPyEncoder.last.state.yoff == 0
        assert MockPyEncoder.last.state.xsize == 200
        assert MockPyEncoder.last.state.ysize == 200

    def test_encode(self) -> None:
        encoder = ImageFile.PyEncoder("")
        with pytest.raises(NotImplementedError):
            encoder.encode(0)

        bytes_consumed, errcode = encoder.encode_to_pyfd()
        assert bytes_consumed == 0
        assert ImageFile.ERRORS[errcode] == "bad configuration"

        encoder._pushes_fd = True
        with pytest.raises(NotImplementedError):
            encoder.encode_to_pyfd()

        with pytest.raises(NotImplementedError):
            encoder.encode_to_file(0, 0)

        mock_encoder = MockPyEncoder("")
        with tempfile.TemporaryFile() as fp:
            mock_encoder.encode_to_file(fp.fileno(), 1)

            fp.seek(0)
            assert fp.read() == b"a"

    def test_zero_height(self) -> None:
        with pytest.raises(UnidentifiedImageError):
            Image.open("Tests/images/zero_height.j2k")

    def test_load_prepare(self) -> None:
        class TestImageFile(ImageFile.SeekableImageFile):
            def _open(self) -> None:
                self._mode = "1"
                self._size = (1, 1)
                self._frame = 0
                self.n_frames = 2

            def _seek_to(self, frame: int) -> None:
                self._mode = "L"
                self._size = (2, 2)
                self._frame = frame

            def tell(self) -> int:
                return self._frame

        fp = BytesIO()
        im = TestImageFile(fp)
        im.load_prepare()
        before_seek = im._im
        assert before_seek is not None

        im.seek(1)
        after_seek = im._im
        assert after_seek is None

        im.load_prepare()
        assert im._im is not None
        assert im._im.mode == im.mode
        assert im._im.size == im.size

    def test_deprecation(self) -> None:
        class TestImageFile(ImageFile.ImageFile):
            def _open(self) -> None:
                self._mode = "1"
                self._size = (1, 1)
                self.n_frames = 1

        fp = BytesIO()
        im = TestImageFile(fp)
        with pytest.warns(DeprecationWarning, match="ImageFile.ImageFile._seek_check"):
            with pytest.raises(EOFError, match="attempt to seek outside sequence"):
                im._seek_check(-1)
