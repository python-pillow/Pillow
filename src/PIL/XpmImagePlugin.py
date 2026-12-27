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

__lazy_modules__ = {"PIL.ImageColor", "PIL._binary"}

import re

from . import Image, ImageColor, ImageFile, ImagePalette
from ._binary import o8

# XPM header
xpm_head = re.compile(rb'"([0-9]+)\s+([0-9]+)\s+([0-9]+)\s+([0-9]+)')

# Keys in a colour definition: colour, grayscale, 4-level grayscale, mono, symbolic
xpm_keys = {b"c", b"g", b"g4", b"m", b"s"}

# X11 colour names that are missing from ImageColor, or have a different value there
x11_colors = {
    "gray": (190, 190, 190),
    "green": (0, 255, 0),
    "grey": (190, 190, 190),
    "lightgoldenrod": (238, 221, 130),
    "lightslateblue": (132, 112, 255),
    "maroon": (176, 48, 96),
    "navyblue": (0, 0, 128),
    "purple": (160, 32, 240),
    "violetred": (208, 32, 144),
}


def _get_color(definition: bytes) -> bytes:
    values: dict[bytes, bytes] = {}
    key = None
    for word in definition.split():
        if word in xpm_keys and (key is None or values[key]):
            key = word
            values[key] = b""
        elif key is not None:
            # colour names may contain spaces, which are ignored
            values[key] += word
    return values.get(b"c", b"")


def _get_named_color(name: str) -> tuple[int, ...] | None:
    name = name.lower()
    if m := re.fullmatch("gr[ae]y([0-9]{1,3})", name):
        # gray0 is black and gray100 is white
        percent = int(m.group(1))
        return (int(percent * 2.55 + 0.5),) * 3 if percent <= 100 else None
    if name in x11_colors:
        return x11_colors[name]
    return ImageColor.getrgb(name) if name in ImageColor.colormap else None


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

        self._size = int(m.group(1)), int(m.group(2))

        palette_length = int(m.group(3))
        bpp = int(m.group(4))

        #
        # load palette description

        palette = {}
        transparent_key = None

        for _ in range(palette_length):
            while True:
                line = self.fp.readline()
                if not line.endswith(b"\n"):
                    msg = "Truncated File Read"
                    raise OSError(msg)
                line = line.strip()
                if not line.startswith(b"/*"):
                    break

            c = line[1 : bpp + 1]
            rgb = _get_color(line[bpp + 1 : line.rfind(b'"')])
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
            elif color := _get_named_color(rgb.decode("latin-1")):
                palette[c] = bytes(color)
            else:
                # missing colour key or unknown colour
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
