#
# Python Imaging Library
# $Id$
#
# stuff to read (and render) GIMP gradient files
#
# History:
#       97-08-23 fl     Created
#
# Copyright (c) Secret Labs AB 1997.
# Copyright (c) Fredrik Lundh 1997.
#
# See the README file for information on usage and redistribution.
#

"""
Stuff to translate curve segments to palette values (derived from
the corresponding code in GIMP, written by Federico Mena Quintero.
See the GIMP distribution for more information.)
"""

from __future__ import annotations

__lazy_modules__ = {"PIL._binary", "colorsys", "math"}

from colorsys import hsv_to_rgb, rgb_to_hsv
from math import log, pi, sin, sqrt

from ._binary import o8

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import IO

EPSILON = 1e-10
""""""  # Enable auto-doc for data member


def linear(middle: float, pos: float) -> float:
    if pos <= middle:
        if middle < EPSILON:
            return 0.0
        else:
            return 0.5 * pos / middle
    else:
        pos = pos - middle
        middle = 1.0 - middle
        if middle < EPSILON:
            return 1.0
        else:
            return 0.5 + 0.5 * pos / middle


def curved(middle: float, pos: float) -> float:
    return pos ** (log(0.5) / log(min(max(middle, EPSILON), 1.0 - EPSILON)))


def sine(middle: float, pos: float) -> float:
    return (sin((-pi / 2.0) + pi * linear(middle, pos)) + 1.0) / 2.0


def sphere_increasing(middle: float, pos: float) -> float:
    return sqrt(1.0 - (linear(middle, pos) - 1.0) ** 2)


def sphere_decreasing(middle: float, pos: float) -> float:
    return 1.0 - sqrt(1.0 - linear(middle, pos) ** 2)


def step(middle: float, pos: float) -> float:
    return 1.0 if pos >= middle else 0.0


SEGMENTS = [linear, curved, sine, sphere_increasing, sphere_decreasing, step]
""""""  # Enable auto-doc for data member


class GradientFile:
    gradient: (
        list[
            tuple[
                float,
                float,
                float,
                list[float],
                list[float],
                Callable[[float, float], float],
                int,
            ]
        ]
        | None
    ) = None

    def getpalette(self, entries: int = 256) -> tuple[bytes, str]:
        assert self.gradient is not None
        palette = bytearray()

        if entries <= 0:
            return bytes(palette), "RGBA"

        ix = 0
        x0, x1, xm, rgb0, rgb1, segment, cspace = self.gradient[ix]

        for i in range(entries):
            x = i / (entries - 1) if entries > 1 else 0.0

            while x1 < x and ix + 1 < len(self.gradient):
                ix += 1
                x0, x1, xm, rgb0, rgb1, segment, cspace = self.gradient[ix]

            w = x1 - x0

            if w < EPSILON:
                scale = segment(0.5, 0.5)
            else:
                pos = min(max((x - x0) / w, 0.0), 1.0)
                scale = segment((xm - x0) / w, pos)

            if cspace == 0:
                rgb = tuple((rgb1[j] - rgb0[j]) * scale + rgb0[j] for j in range(3))
            else:
                # HSV, with the hue going counter-clockwise (1) or clockwise (2).
                h0, s0, v0 = rgb_to_hsv(*rgb0[:3])
                h1, s1, v1 = rgb_to_hsv(*rgb1[:3])
                if cspace == 1:
                    h = h0 + (h1 - h0 if h0 < h1 else 1 - (h0 - h1)) * scale
                else:
                    h = h0 - (h0 - h1 if h1 < h0 else 1 - (h1 - h0)) * scale
                # A clockwise segment may take the hue below 0; % 1 keeps it in range
                rgb = hsv_to_rgb(h % 1, (s1 - s0) * scale + s0, (v1 - v0) * scale + v0)

            # expand to RGBA
            r = o8(int(255 * rgb[0] + 0.5))
            g = o8(int(255 * rgb[1] + 0.5))
            b = o8(int(255 * rgb[2] + 0.5))
            a = o8(int(255 * ((rgb1[3] - rgb0[3]) * scale + rgb0[3]) + 0.5))

            # add to palette
            palette += r + g + b + a

        return bytes(palette), "RGBA"


class GimpGradientFile(GradientFile):
    """File handler for GIMP's gradient format."""

    def __init__(self, fp: IO[bytes]) -> None:
        if not fp.readline().startswith(b"GIMP Gradient"):
            msg = "not a GIMP gradient file"
            raise SyntaxError(msg)

        line = fp.readline()

        # GIMP 1.2 gradient files don't contain a name, but GIMP 1.3 files do
        if line.startswith(b"Name: "):
            line = fp.readline().strip()

        count = int(line)

        self.gradient = []

        for i in range(count):
            s = fp.readline().split()
            w = [float(x) for x in s[:11]]

            x0, x1 = w[0], w[2]
            xm = w[1]
            rgb0 = w[3:7]
            rgb1 = w[7:11]

            segment = SEGMENTS[int(s[11])]
            cspace = int(s[12])

            if cspace not in {0, 1, 2}:
                msg = "unknown colour space"
                raise OSError(msg)

            self.gradient.append((x0, x1, xm, rgb0, rgb1, segment, cspace))
