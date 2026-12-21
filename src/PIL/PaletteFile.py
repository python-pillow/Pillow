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
        mode_length = 3

        while True:
            s = fp.readline()

            if not s:
                break
            if s.startswith(b"#"):
                if mode_length == 3:
                    for mode in ("RGBA", "CMYK"):
                        if s.rstrip() == b"# Mode: " + mode.encode():
                            self.rawmode = mode
                            palette = [o8(i) * 4 for i in range(256)]
                            mode_length = 4
                            break
                continue
            if len(s) > 100:
                msg = "bad palette file"
                raise SyntaxError(msg)

            n, *channels = s.split(maxsplit=mode_length)
            if self.rawmode == "RGB" and len(channels) == 1:
                channels *= 3
            if len(channels) != mode_length:
                msg = "bad palette entry"
                raise ValueError(msg)

            i = int(n)
            if 0 <= i <= 255:
                palette[i] = bytes(int(channels[x]) for x in range(mode_length))

        self.palette = b"".join(palette)

    def getpalette(self) -> tuple[bytes, str]:
        return self.palette, self.rawmode
