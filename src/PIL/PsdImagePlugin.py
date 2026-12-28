#
# The Python Imaging Library
# $Id$
#
# Adobe PSD 2.5/3.0 file handling
#
# History:
# 1995-09-01 fl   Created
# 1997-01-03 fl   Read most PSD images
# 1997-01-18 fl   Fixed P and CMYK support
# 2001-10-21 fl   Added seek/tell support (for layers)
#
# Copyright (c) 1997-2001 by Secret Labs AB.
# Copyright (c) 1995-2001 by Fredrik Lundh
#
# See the README file for information on usage and redistribution.
#
from __future__ import annotations

__lazy_modules__ = {"PIL._binary", "PIL._util", "io"}

import io
from functools import cached_property
from typing import NamedTuple

from . import Image, ImageFile, ImagePalette
from ._binary import i8
from ._binary import i16be as i16
from ._binary import i32be as i32
from ._binary import si16be as si16
from ._binary import si32be as si32
from ._util import DeferredError

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import IO

MODES = {
    # (photoshop mode, bits) -> (pil mode, required channels)
    (0, 1): ("1", 1),
    (0, 8): ("L", 1),
    (1, 8): ("L", 1),
    (2, 8): ("P", 1),
    (3, 8): ("RGB", 3),
    (4, 8): ("CMYK", 4),
    (7, 8): ("L", 1),  # FIXME: multilayer
    (8, 8): ("L", 1),  # duotone
    (9, 8): ("LAB", 3),
}


class _Layer(NamedTuple):
    name: str
    mode: str
    box: tuple[int, int, int, int]
    tile: list[ImageFile._Tile]


# --------------------------------------------------------------------.
# read PSD images


def _accept(prefix: bytes) -> bool:
    return prefix.startswith(b"8BPS")


##
# Image plugin for Photoshop images.


class PsdImageFile(ImageFile.SeekableImageFile):
    format = "PSD"
    format_description = "Adobe Photoshop"
    _close_exclusive_fp_after_loading = False

    def _open(self) -> None:
        assert self.fp is not None
        read = self.fp.read

        #
        # header

        s = read(26)
        if not _accept(s) or i16(s, 4) != 1:
            msg = "not a PSD file"
            raise SyntaxError(msg)

        psd_bits = i16(s, 22)
        psd_channels = i16(s, 12)
        psd_mode = i16(s, 24)

        mode, channels = MODES[(psd_mode, psd_bits)]

        if channels > psd_channels:
            msg = "not enough channels"
            raise OSError(msg)
        if mode == "RGB" and psd_channels == 4:
            mode = "RGBA"
            channels = 4

        self._mode = mode
        self._size = i32(s, 18), i32(s, 14)

        #
        # color mode data

        if size := i32(read(4)):
            if mode == "P" and size == 768:
                self.palette = ImagePalette.raw("RGB;L", read(768))
            else:
                self.fp.seek(size, io.SEEK_CUR)

        #
        # image resources

        self.resources = []

        if size := i32(read(4)):
            # load resources
            end = self.fp.tell() + size
            while self.fp.tell() < end:
                read(4)  # signature
                id = i16(read(2))
                name = read(i8(read(1)))
                if not (len(name) & 1):
                    read(1)  # padding
                data = ImageFile._safe_read(self.fp, i32(read(4)))
                if len(data) & 1:
                    read(1)  # padding
                self.resources.append((id, name, data))
                if id == 1039:  # ICC profile
                    self.info["icc_profile"] = data

        #
        # layer and mask information

        self._layers_position = None

        if size := i32(read(4)):
            end = self.fp.tell() + size
            size = i32(read(4))
            if size:
                self._layers_position = self.fp.tell()
                self._layers_size = size
            self.fp.seek(end)
        self._n_frames: int | None = None

        #
        # image descriptor

        self.tile = _maketile(self.fp, mode, (0, 0, *self.size), channels)
        self._initial_data = self.mode, self.tile

        # keep the file open
        self._fp = self.fp
        self.frame = 0

    @cached_property
    def layers(self) -> list[_Layer]:
        layers = []
        if self._layers_position is not None:
            if isinstance(self._fp, DeferredError):
                raise self._fp.ex
            self._fp.seek(self._layers_position)
            layers = _layerinfo(self._fp, self._layers_size)
        self._n_frames = len(layers) + 1
        return layers

    @property
    def n_frames(self) -> int:
        if self._n_frames is None:
            self._n_frames = len(self.layers) + 1
        return self._n_frames

    @property
    def is_animated(self) -> bool:
        return len(self.layers) != 0

    def _seek_to(self, layer: int) -> None:
        if isinstance(self._fp, DeferredError):
            raise self._fp.ex

        if layer == 0:
            self._mode, self.tile = self._initial_data
            self.frame = 0
        # seek to given layer (1..max)
        elif layer > len(self.layers):
            msg = "no more images in PSD file"
            raise EOFError(msg)
        else:
            if self.frame == 0 or layer < self.frame or self._im is None:
                # The first layer is drawn on an empty image,
                # not on the composite image
                self._im = None
                self.tile = []
                self.frame = 0
            while self.frame < layer:
                self._seek_to_next_layer()
        self.fp = self._fp

    def _seek_to_next_layer(self) -> None:
        # Layers are drawn over the previous ones,
        # so ensure that the current layer was loaded
        if self.tile:
            assert not isinstance(self._fp, DeferredError)
            self.fp = self._fp
            try:
                self.load()
            except ValueError:
                # Skip layers that cannot be loaded,
                # such as empty ones or those that extend outside of the image
                pass

        _, mode, _, self.tile = self.layers[self.frame]
        if mode and self._im is not None and self.im.mode != mode:
            self.im = self.im.convert(mode, Image.Dither.FLOYDSTEINBERG)
            self.readonly = 0
        self._mode = mode
        self.frame += 1

    def tell(self) -> int:
        # return layer number (0=image, 1..max=layers)
        return self.frame


def _layerinfo(fp: IO[bytes], ct_bytes: int) -> list[_Layer]:
    # read layerinfo block
    layers = []

    def read(size: int) -> bytes:
        return ImageFile._safe_read(fp, size)

    ct = si16(read(2))

    # sanity check
    if ct_bytes < (abs(ct) * 20):
        msg = "Layer block too short for number of layers requested"
        raise SyntaxError(msg)

    for _ in range(abs(ct)):
        # bounding box
        y0 = si32(read(4))
        x0 = si32(read(4))
        y1 = si32(read(4))
        x1 = si32(read(4))

        # image info
        ct_types = i16(read(2))
        if ct_types > 4:
            fp.seek(ct_types * 6 + 12, io.SEEK_CUR)
            size = i32(read(4))
            fp.seek(size, io.SEEK_CUR)
            continue

        channels = []
        for _ in range(ct_types):
            channel_id = si16(read(2))

            if channel_id == -1:
                b = "A"
            elif 0 <= channel_id < 4:
                b = "RGBA"[channel_id]
            else:
                b = ""

            channels.append(b)
            read(4)  # size

        # figure out the image mode
        bands = set(channels)
        if bands == {"R"}:
            mode = "L"
        elif bands == {"R", "G", "B"}:
            mode = "RGB"
        elif bands == {"R", "G", "B", "A"}:
            mode = "RGBA"
        else:
            mode = ""  # unknown

        # skip over blend flags and extra information
        read(12)  # filler
        name = ""
        size = i32(read(4))  # length of the extra data field
        if size:
            data_end = fp.tell() + size

            length = i32(read(4))
            if length:
                fp.seek(length - 16, io.SEEK_CUR)

            length = i32(read(4))
            if length:
                fp.seek(length, io.SEEK_CUR)

            length = i8(read(1))
            if length:
                # Don't know the proper encoding,
                # Latin-1 should be a good guess
                name = read(length).decode("latin-1", "replace")

            fp.seek(data_end)
        layers.append((name, mode, channels, (x0, y0, x1, y1)))

    # get tiles
    layerinfo = []
    for name, mode, channels, bbox in layers:
        layer_tiles = []
        if mode:
            xsize = bbox[2] - bbox[0]
            ysize = bbox[3] - bbox[1]
            if xsize < 0 or ysize < 0:
                msg = "negative tile size"
                raise ValueError(msg)
            for b in channels:
                if tiles := _maketile(fp, b, bbox, 1):
                    layer_tiles.extend(tiles)
        layerinfo.append(_Layer(name, mode, bbox, layer_tiles))

    return layerinfo


def _maketile(
    file: IO[bytes], mode: str, bbox: tuple[int, int, int, int], channels: int
) -> list[ImageFile._Tile]:
    ysize = bbox[3] - bbox[1]
    tiles = []
    compression = i16(file.read(2))
    offset = file.tell()
    if compression == 0:
        #
        # raw compression
        xsize = bbox[2] - bbox[0]
        for channel in range(channels):
            layer = mode[channel]
            if mode == "CMYK":
                layer += ";I"
            tiles.append(ImageFile._Tile("raw", bbox, offset, layer))
            offset += xsize * ysize

    elif compression == 1:
        #
        # packbits compression
        i = 0
        bytecount = ImageFile._safe_read(file, channels * ysize * 2)
        offset = file.tell()
        for channel in range(channels):
            layer = mode[channel]
            if mode == "CMYK":
                layer += ";I"
            tiles.append(ImageFile._Tile("packbits", bbox, offset, layer))
            for y in range(ysize):
                offset += i16(bytecount, i)
                i += 2

    file.seek(offset)

    if offset & 1:
        file.read(1)  # padding

    return tiles


# --------------------------------------------------------------------
# registry


Image.register_open(PsdImageFile.format, PsdImageFile, _accept)

Image.register_extension(PsdImageFile.format, ".psd")

Image.register_mime(PsdImageFile.format, "image/vnd.adobe.photoshop")
