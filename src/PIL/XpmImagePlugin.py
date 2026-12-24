#
# The Python Imaging Library.
# $Id$
#
# XPM File handling
#
# History:
# 1996-12-29 fl   Created
# 2001-02-17 fl   Use 're' instead of 'regex' (Python 2.1) (0.7)
#
# Copyright (c) Secret Labs AB 1997-2001.
# Copyright (c) Fredrik Lundh 1996-2001.
#
# See the README file for information on usage and redistribution.
#
from __future__ import annotations

__lazy_modules__ = {"PIL._binary"}

import re

from . import Image, ImageFile, ImagePalette
from ._binary import o8

# XPM header
xpm_head = re.compile(rb'"([0-9]+)\s+([0-9]+)\s+([0-9]+)\s+([0-9]+)')


def _accept(prefix: bytes) -> bool:
    return prefix.startswith(b"/* XPM */")


##
# Image plugin for X11 pixel maps.


class XpmImageFile(ImageFile.ImageFile):
    format = "XPM"
    format_description = "X11 Pixel Map"

    def _open(self) -> None:
        assert self.fp is not None
        if not _accept(self.fp.read(9)):
            msg = "not an XPM file"
            raise SyntaxError(msg)

        # skip forward to next string
        while True:
            line = self.fp.readline()
            if not line:
                msg = "broken XPM file"
                raise SyntaxError(msg)
            if m := xpm_head.match(line.lstrip()):
                break

        try:
            width, height, palette_length, bpp = (int(value) for value in m.groups())
        except ValueError:
            msg = "broken XPM file"
            raise SyntaxError(msg) from None
        if bpp == 0:
            msg = "broken XPM file"
            raise SyntaxError(msg)

        self._size = width, height

        #
        # load palette description

        palette = {}
        transparent_key = None

        for _ in range(palette_length):
            line = self.fp.readline()
            if not line.endswith(b"\n"):
                msg = "Truncated File Read"
                raise OSError(msg)
            line = line.strip()

            c = line[1 : bpp + 1]
            s = line[bpp + 1 : -2].split()

            for i in range(0, len(s), 2):
                if s[i] == b"c":
                    # process colour key
                    rgb = s[i + 1]
                    if rgb.lower() == b"none":
                        transparent_key = c
                        palette[c] = b"\0\0\0"
                    elif rgb.startswith(b"#") and len(rgb) in {4, 7, 10, 13}:
                        # #RGB, #RRGGBB, #RRRGGGBBB or #RRRRGGGGBBBB
                        # libXpm parses colours with XParseColor,
                        # which uses the digits as the most significant bits
                        # of each channel instead of scaling them
                        digits = len(rgb) // 3
                        palette[c] = bytes(
                            int(rgb[i : i + digits], 16) << (4 - digits) * 4 >> 8
                            for i in range(1, len(rgb), digits)
                        )
                    else:
                        # unknown colour
                        msg = "cannot read this XPM file"
                        raise ValueError(msg)
                    break

            else:
                # missing colour key
                msg = "cannot read this XPM file"
                raise ValueError(msg)

        args: tuple[int, dict[bytes, bytes] | dict[bytes, int]]
        if palette_length > 256:
            if transparent_key is not None:
                self._mode = "RGBA"
                palette = {
                    c: rgb + (b"\x00" if c == transparent_key else b"\xff")
                    for c, rgb in palette.items()
                }
            else:
                self._mode = "RGB"
            args = (bpp, palette)
        else:
            self._mode = "P"
            self.palette = ImagePalette.raw("RGB", b"".join(palette.values()))
            palette_keys = {key: i for i, key in enumerate(palette.keys())}
            args = (bpp, palette_keys)
            if transparent_key is not None:
                self.info["transparency"] = palette_keys[transparent_key]

        self.tile = [ImageFile._Tile("xpm", None, self.fp.tell(), args)]

    def load_read(self, read_bytes: int) -> bytes:
        #
        # load all image data in one chunk

        xsize, ysize = self.size

        assert self.fp is not None
        s = [self.fp.readline()[1 : xsize + 1].ljust(xsize) for i in range(ysize)]

        return b"".join(s)


class XpmDecoder(ImageFile.PyDecoder):
    _pulls_fd = True

    def decode(self, buffer: Image.DecoderInput) -> tuple[int, int]:
        assert self.fd is not None

        data = bytearray()
        bpp, palette = self.args
        dest_length = self.state.xsize * self.state.ysize
        if self.mode in {"RGB", "RGBA"}:
            dest_length *= len(self.mode)
        pixel_header = False
        while len(data) < dest_length:
            line = self.fd.readline()
            if not line:
                break
            if line.rstrip() == b"/* pixels */" and not pixel_header:
                pixel_header = True
                continue
            line = b'"'.join(line.split(b'"')[1:-1])
            for i in range(0, len(line), bpp):
                key = line[i : i + bpp]
                try:
                    value = palette[key]
                except KeyError:
                    msg = "unknown color"
                    raise ValueError(msg)
                data += value if self.mode in {"RGB", "RGBA"} else o8(value)
        self.set_as_raw(bytes(data))
        return -1, 0


#
# Registry


Image.register_open(XpmImageFile.format, XpmImageFile, _accept)
Image.register_decoder("xpm", XpmDecoder)

Image.register_extension(XpmImageFile.format, ".xpm")

Image.register_mime(XpmImageFile.format, "image/xpm")
