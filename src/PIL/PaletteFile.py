#
# Python Imaging Library
# $Id$
#
# stuff to read simple, teragon-style palette files
#
# History:
#       97-08-23 fl     Created
#
# Copyright (c) Secret Labs AB 1997.
# Copyright (c) Fredrik Lundh 1997.
#
# See the README file for information on usage and redistribution.
#
from __future__ import annotations

__lazy_modules__ = {"PIL._binary"}

from ._binary import o8

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import IO


class PaletteFile:
    """File handler for Teragon-style palette files."""

    rawmode = "RGB"

    def __init__(self, fp: IO[bytes]) -> None:
        palette = [o8(i) * 3 for i in range(256)]

        pillow_header = False
        for line_number, s in enumerate(iter(fp.readline, b"")):
            if s.startswith(b"#"):
                # ImagePalette.save() identifies four-channel palettes by mode.
                if line_number == 0:
                    pillow_header = s.rstrip() == b"# Palette"
                elif line_number == 1 and pillow_header:
                    if s.rstrip() in (b"# Mode: RGBA", b"# Mode: CMYK"):
                        self.rawmode = s.split()[-1].decode("ascii")
                        palette = [bytes(4)] * 256
                continue
            if len(s) > 100:
                msg = "bad palette file"
                raise SyntaxError(msg)

            i, *channels = (int(x) for x in s.split())
            if self.rawmode == "RGB" and len(channels) == 1:
                channels *= 3
            if len(channels) != len(self.rawmode):
                msg = "bad palette entry"
                raise ValueError(msg)

            if 0 <= i <= 255:
                palette[i] = bytes(channels)

        self.palette = b"".join(palette)

    def getpalette(self) -> tuple[bytes, str]:
        return self.palette, self.rawmode
