from __future__ import annotations

import os
import platform
import sys

import pytest

import selftest
from PIL import features

pytestmark = pytest.mark.skipif(
    all(
        var not in os.environ
        for var in ("CIBUILDWHEEL", "ANDROID_ROOT", "IOS_SIMULATOR_SYSLOG_SOCKET")
    ),
    reason="Only for testing wheels",
)


def test_selftest() -> None:
    assert selftest.run() == 0


def test_wheel_modules() -> None:
    expected_modules = {"pil", "tkinter", "freetype2", "littlecms2", "webp", "avif"}

    if sys.platform == "win32":
        # tkinter is not available in cibuildwheel installed CPython on Windows
        try:
            import tkinter

            assert tkinter
        except ImportError:
            expected_modules.remove("tkinter")

        # libavif is not available on Windows for ARM64 architectures
        if platform.machine() == "ARM64":
            expected_modules.remove("avif")

    elif sys.platform in {"android", "ios"}:
        # tkinter is not available on mobile devices
        expected_modules.remove("tkinter")

    assert set(features.get_supported_modules()) == expected_modules


def test_wheel_codecs() -> None:
    expected_codecs = {"jpg", "jpg_2000", "zlib", "libtiff"}

    assert set(features.get_supported_codecs()) == expected_codecs


@pytest.mark.skipif(sys.platform != "linux", reason="Linux-only check")
def test_wheel_zlib_ng_linked_statically() -> None:
    # The Linux wheels link zlib-ng statically, so the version at runtime
    # should be from zlib-ng, whichever zlib the system has
    version = features.version_codec("zlib")
    assert version is not None
    assert version.endswith(".zlib-ng")


def test_wheel_features() -> None:
    expected_features = {
        "raqm",
        "fribidi",
        "harfbuzz",
        "libjpeg_turbo",
        "zlib_ng",
        "xcb",
    }

    if sys.platform == "win32":
        expected_features.remove("xcb")

    elif sys.platform in {"android", "ios"}:
        # There's no X server on mobile devices.
        expected_features.remove("xcb")

        # Can't distribute raqm due to licensing, and there's no system version;
        # fribidi and harfbuzz won't be available if raqm isn't available.
        expected_features -= {"raqm", "fribidi", "harfbuzz"}

    assert set(features.get_supported_features()) == expected_features
