from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time

import pytest

from PIL import Image, ImageGrab

from .helper import assert_image_equal_tofile, is_win32, on_ci, skip_unless_feature

if is_win32():
    import ctypes
    import ctypes.wintypes

    # Windows-only attributes are invisible to mypy on other platforms, so
    # they are reached through getattr, as in test_imagewin_pointers.py
    windll = getattr(ctypes, "windll")
    WINFUNCTYPE = getattr(ctypes, "WINFUNCTYPE")

    WNDPROC = WINFUNCTYPE(
        ctypes.c_longlong,
        ctypes.wintypes.HWND,
        ctypes.c_uint,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    )

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", ctypes.wintypes.BYTE),
            ("BlendFlags", ctypes.wintypes.BYTE),
            ("SourceConstantAlpha", ctypes.wintypes.BYTE),
            ("AlphaFormat", ctypes.wintypes.BYTE),
        ]

    class SIZE(ctypes.Structure):
        _fields_ = [
            ("cx", ctypes.wintypes.LONG),
            ("cy", ctypes.wintypes.LONG),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.wintypes.DWORD),
            ("biWidth", ctypes.wintypes.LONG),
            ("biHeight", ctypes.wintypes.LONG),
            ("biPlanes", ctypes.wintypes.WORD),
            ("biBitCount", ctypes.wintypes.WORD),
            ("biCompression", ctypes.wintypes.DWORD),
            ("biSizeImage", ctypes.wintypes.DWORD),
            ("biXPelsPerMeter", ctypes.wintypes.LONG),
            ("biYPelsPerMeter", ctypes.wintypes.LONG),
            ("biClrUsed", ctypes.wintypes.DWORD),
            ("biClrImportant", ctypes.wintypes.DWORD),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [
            ("bmiHeader", BITMAPINFOHEADER),
            ("bmiColors", ctypes.wintypes.DWORD * 3),
        ]

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", ctypes.c_uint),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", ctypes.wintypes.HINSTANCE),
            ("hIcon", ctypes.wintypes.HICON),
            ("hCursor", ctypes.c_void_p),
            ("hbrBackground", ctypes.wintypes.HBRUSH),
            ("lpszMenuName", ctypes.wintypes.LPCWSTR),
            ("lpszClassName", ctypes.wintypes.LPCWSTR),
        ]

    AC_SRC_OVER = 0
    AC_SRC_ALPHA = 1
    ULW_ALPHA = 0x2
    GRAB_WINDOW_SIZE = 200

    DefWindowProcW = windll.user32.DefWindowProcW
    DefWindowProcW.restype = ctypes.c_ssize_t
    DefWindowProcW.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.c_uint,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    ]

    # the window only needs default message handling; keeping the procedure
    # native avoids running Python inside window message dispatch
    wndproc = WNDPROC(DefWindowProcW)

    CreateWindowExW = windll.user32.CreateWindowExW
    CreateWindowExW.restype = ctypes.wintypes.HWND
    CreateWindowExW.argtypes = [
        ctypes.wintypes.DWORD,
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.wintypes.HWND,
        ctypes.c_void_p,
        ctypes.wintypes.HINSTANCE,
        ctypes.c_void_p,
    ]
    RegisterClassW = windll.user32.RegisterClassW
    RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    RegisterClassW.restype = ctypes.wintypes.ATOM
    UnregisterClassW = windll.user32.UnregisterClassW
    UnregisterClassW.argtypes = [ctypes.wintypes.LPCWSTR, ctypes.wintypes.HINSTANCE]
    UpdateLayeredWindow = windll.user32.UpdateLayeredWindow
    UpdateLayeredWindow.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.wintypes.HDC,
        ctypes.POINTER(ctypes.wintypes.POINT),
        ctypes.POINTER(SIZE),
        ctypes.wintypes.HDC,
        ctypes.POINTER(ctypes.wintypes.POINT),
        ctypes.wintypes.DWORD,
        ctypes.POINTER(BLENDFUNCTION),
        ctypes.wintypes.DWORD,
    ]
    DestroyWindow = windll.user32.DestroyWindow
    DestroyWindow.argtypes = [ctypes.wintypes.HWND]
    GetModuleHandleW = windll.kernel32.GetModuleHandleW
    GetModuleHandleW.restype = ctypes.wintypes.HMODULE
    GetModuleHandleW.argtypes = [ctypes.wintypes.LPCWSTR]
    CreateDIBSection = windll.gdi32.CreateDIBSection
    CreateDIBSection.argtypes = [
        ctypes.wintypes.HDC,
        ctypes.POINTER(BITMAPINFO),
        ctypes.wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.wintypes.HANDLE,
        ctypes.wintypes.DWORD,
    ]
    CreateDIBSection.restype = ctypes.wintypes.HBITMAP
    CreateCompatibleDC = windll.gdi32.CreateCompatibleDC
    CreateCompatibleDC.argtypes = [ctypes.wintypes.HDC]
    CreateCompatibleDC.restype = ctypes.wintypes.HDC
    SelectObject = windll.gdi32.SelectObject
    SelectObject.argtypes = [ctypes.wintypes.HDC, ctypes.wintypes.HGDIOBJ]
    SelectObject.restype = ctypes.wintypes.HGDIOBJ
    DeleteObject = windll.gdi32.DeleteObject
    DeleteObject.argtypes = [ctypes.wintypes.HGDIOBJ]
    DeleteDC = windll.gdi32.DeleteDC
    DeleteDC.argtypes = [ctypes.wintypes.HDC]
    ReleaseDC = windll.user32.ReleaseDC
    ReleaseDC.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.HDC]
    GetDC = windll.user32.GetDC
    GetDC.argtypes = [ctypes.wintypes.HWND]
    GetDC.restype = ctypes.wintypes.HDC

    def create_layered_window() -> ctypes.wintypes.HWND | None:
        """Create a layered window showing an opaque solid color.

        The surface is applied with UpdateLayeredWindow, so like a
        hardware-accelerated window, its content is composited by DWM and
        invisible to a BitBlt from the window DC.
        """
        wndclass = "pilImageGrabTest"
        hinstance = GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = wndproc
        wc.lpszClassName = wndclass
        wc.hInstance = hinstance
        UnregisterClassW(wndclass, hinstance)  # in case a previous run left it
        if not RegisterClassW(ctypes.byref(wc)):
            return None
        hwnd = CreateWindowExW(
            0x00080000 | 0x00000008 | 0x00000080,  # WS_EX_LAYERED|TOPMOST|TOOLWINDOW
            wndclass,
            "",
            0x00CF0000 | 0x10000000,  # WS_OVERLAPPEDWINDOW | WS_VISIBLE
            100,
            100,
            GRAB_WINDOW_SIZE,
            GRAB_WINDOW_SIZE,
            None,
            None,
            hinstance,
            None,
        )
        if not hwnd:
            return None

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(bmi.bmiHeader)
        bmi.bmiHeader.biWidth = GRAB_WINDOW_SIZE
        bmi.bmiHeader.biHeight = -GRAB_WINDOW_SIZE
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB

        screen_dc = GetDC(None)
        mem_dc = CreateCompatibleDC(screen_dc)
        bits = ctypes.c_void_p()
        bitmap = CreateDIBSection(
            screen_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
        )
        assert bits.value
        red = b"\x00\x00\xff\xff" * (GRAB_WINDOW_SIZE * GRAB_WINDOW_SIZE)
        ctypes.memmove(bits.value, red, len(red))
        previous = SelectObject(mem_dc, bitmap)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        position = ctypes.wintypes.POINT(0, 0)
        size = SIZE(GRAB_WINDOW_SIZE, GRAB_WINDOW_SIZE)
        source_position = ctypes.wintypes.POINT(0, 0)
        ok = UpdateLayeredWindow(
            hwnd,
            screen_dc,
            ctypes.byref(position),
            ctypes.byref(size),
            mem_dc,
            ctypes.byref(source_position),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )
        SelectObject(mem_dc, previous)
        DeleteObject(bitmap)
        DeleteDC(mem_dc)
        ReleaseDC(None, screen_dc)
        if not ok:
            DestroyWindow(hwnd)
            return None
        time.sleep(0.5)
        return hwnd

    def destroy_layered_window(hwnd: ctypes.wintypes.HWND) -> None:
        DestroyWindow(hwnd)
        UnregisterClassW("pilImageGrabTest", GetModuleHandleW(None))


class TestImageGrab:
    @pytest.mark.skipif(
        os.environ.get("USERNAME") == "ContainerAdministrator",
        reason="can't grab screen when running in Docker",
    )
    @pytest.mark.skipif(
        sys.platform not in ("win32", "darwin"), reason="requires Windows or macOS"
    )
    def test_grab(self) -> None:
        ImageGrab.grab()
        ImageGrab.grab(include_layered_windows=True)
        ImageGrab.grab(all_screens=True)

        if sys.platform == "darwin":
            im = ImageGrab.grab(bbox=(10, 20, 50, 80))
            assert im.size in ((40, 60), (80, 120))

            im = ImageGrab.grab(bbox=(10, 20, 50, 80), scale_down=True)
            assert im.size == (40, 60)
        else:
            im = ImageGrab.grab(bbox=(10, 20, 50, 80))
            assert im.size == (40, 60)

    @skip_unless_feature("xcb")
    def test_grab_x11(self) -> None:
        try:
            if sys.platform not in ("win32", "darwin"):
                ImageGrab.grab()

            ImageGrab.grab(xdisplay="")
        except (OSError, subprocess.CalledProcessError) as e:
            pytest.skip(str(e))

    @pytest.mark.skipif(Image.core.HAVE_XCB, reason="tests missing XCB")
    def test_grab_no_xcb(self) -> None:
        if (
            sys.platform not in ("win32", "darwin")
            and not shutil.which("gnome-screenshot")
            and not shutil.which("grim")
            and not shutil.which("spectacle")
        ):
            with pytest.raises(OSError) as e:
                ImageGrab.grab()
            assert str(e.value).startswith("Pillow was built without XCB support")

        with pytest.raises(OSError) as e:
            ImageGrab.grab(xdisplay="")
        assert str(e.value).startswith("Pillow was built without XCB support")

    @skip_unless_feature("xcb")
    def test_grab_invalid_xdisplay(self) -> None:
        with pytest.raises(OSError) as e:
            ImageGrab.grab(xdisplay="error.test:0.0")
        assert str(e.value).startswith("X connection failed")

    @pytest.mark.skipif(
        sys.platform != "darwin" or not on_ci(), reason="Only runs on macOS CI"
    )
    def test_grab_handle(self) -> None:
        p = subprocess.Popen(
            [
                "osascript",
                "-e",
                (
                    'tell application "Finder"\n'
                    'open ("/" as POSIX file)\n'
                    "get id of front window\n"
                    "end tell"
                ),
            ],
            stdout=subprocess.PIPE,
        )
        stdout = p.stdout
        assert stdout is not None
        window = int(stdout.read())

        ImageGrab.grab(window=window)

        im = ImageGrab.grab((0, 0, 10, 10), window=window, scale_down=True)
        assert im.size == (10, 10)

    @pytest.mark.skipif(
        sys.platform not in ("darwin", "win32"), reason="macOS and Windows only"
    )
    def test_grab_invalid_handle(self) -> None:
        if sys.platform == "darwin":
            with pytest.raises(subprocess.CalledProcessError):
                ImageGrab.grab(window=-1)
        else:
            with pytest.raises(
                OSError, match="unable to get device context for handle"
            ):
                ImageGrab.grab(window=-1)
            with pytest.raises(OSError, match="screen grab failed"):
                ImageGrab.grab(window=0)

    @pytest.mark.skipif(
        os.environ.get("USERNAME") == "ContainerAdministrator",
        reason="can't create windows when running in Docker",
    )
    @pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
    def test_grab_window(self) -> None:
        hwnd = create_layered_window()
        if not hwnd:
            pytest.skip("could not create a layered window")
        try:
            im = ImageGrab.grab(window=int(hwnd))
        finally:
            destroy_layered_window(hwnd)
        # The window content is composited by DWM, so a BitBlt from the
        # window DC returns a solid color (#10828); the grab should instead
        # show the opaque red surface.
        assert im.getpixel((im.width // 2, im.height // 2)) == (255, 0, 0)

    def test_grabclipboard(self) -> None:
        if sys.platform == "darwin":
            subprocess.call(["screencapture", "-cx"])

            ImageGrab.grabclipboard()
        elif sys.platform == "win32":
            p = subprocess.Popen(["powershell", "-command", "-"], stdin=subprocess.PIPE)
            p.stdin.write(
                b"""[Reflection.Assembly]::LoadWithPartialName("System.Drawing")
[Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms")
$bmp = New-Object Drawing.Bitmap 200, 200
[Windows.Forms.Clipboard]::SetImage($bmp)"""
            )
            p.communicate()

            ImageGrab.grabclipboard()
        else:
            if not shutil.which("wl-paste") and not shutil.which("xclip"):
                with pytest.raises(
                    NotImplementedError,
                    match="wl-paste or xclip is required for"
                    r" ImageGrab.grabclipboard\(\) on Linux",
                ):
                    ImageGrab.grabclipboard()

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
    def test_grabclipboard_file(self) -> None:
        p = subprocess.Popen(["powershell", "-command", "-"], stdin=subprocess.PIPE)
        assert p.stdin is not None
        p.stdin.write(rb'Set-Clipboard -Path "Tests\images\hopper.gif"')
        p.communicate()

        im = ImageGrab.grabclipboard()
        assert isinstance(im, list)
        assert len(im) == 1
        assert os.path.samefile(im[0], "Tests/images/hopper.gif")

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
    def test_grabclipboard_png(self) -> None:
        p = subprocess.Popen(["powershell", "-command", "-"], stdin=subprocess.PIPE)
        assert p.stdin is not None
        p.stdin.write(
            rb"""$bytes = [System.IO.File]::ReadAllBytes("Tests\images\hopper.png")
$ms = new-object System.IO.MemoryStream(, $bytes)
[Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms")
[Windows.Forms.Clipboard]::SetData("PNG", $ms)"""
        )
        p.communicate()

        im = ImageGrab.grabclipboard()
        assert isinstance(im, Image.Image)
        assert_image_equal_tofile(im, "Tests/images/hopper.png")

    @pytest.mark.skipif(
        (
            sys.platform != "linux"
            or not all(shutil.which(cmd) for cmd in ("wl-paste", "wl-copy"))
        ),
        reason="Linux with wl-clipboard only",
    )
    @pytest.mark.parametrize("ext", ("gif", "png", "ico"))
    def test_grabclipboard_wl_clipboard(self, ext: str) -> None:
        image_path = "Tests/images/hopper." + ext
        with open(image_path, "rb") as fp:
            subprocess.call(["wl-copy"], stdin=fp)
        im = ImageGrab.grabclipboard()
        assert isinstance(im, Image.Image)
        assert_image_equal_tofile(im, image_path)

    @pytest.mark.skipif(
        (
            sys.platform != "linux"
            or not all(shutil.which(cmd) for cmd in ("wl-paste", "wl-copy"))
        ),
        reason="Linux with wl-clipboard only",
    )
    @pytest.mark.parametrize("arg", ("text", "--clear"))
    def test_grabclipboard_wl_clipboard_errors(self, arg: str) -> None:
        subprocess.call(["wl-copy", arg])
        assert ImageGrab.grabclipboard() is None
