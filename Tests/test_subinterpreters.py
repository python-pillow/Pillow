from __future__ import annotations

import gc
import importlib.util
import sys
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from threading import Barrier
from typing import TYPE_CHECKING, Any

import pytest

from PIL import Image, features

from .helper import is_freethreaded

if TYPE_CHECKING:
    from types import ModuleType

pytestmark = pytest.mark.skipif(
    sys.implementation.name != "cpython", reason="requires CPython"
)

# Leave objects alive in __main__ so that interpreter shutdown has to release them.
_EXERCISE = """
import sys
from io import BytesIO

import _interpreters
from PIL import Image, ImageDraw, ImageFont, ImageMath, ImageMorph, ImagePath

config = _interpreters.get_config(_interpreters.get_current()[0])
assert config.gil == "own"
assert config.check_multi_interp_extensions

assert Image.core.__file__ == core_path
im = Image.new("RGB", (32, 32), "white")
assert id(type(im.im)) != main_type
path = ImagePath.Path([(0, 0), (12, 0), (0, 12)])
draw = ImageDraw.Draw(im)
draw.polygon(path[:], fill="red")
assert im.load()[2, 2] == (255, 0, 0)
assert Image.effect_noise(im.size, 10).effect_spread(2).size == im.size

if sys.platform == "win32":
    from PIL import ImageWin

    dib = ImageWin.Dib(im)
    assert dib.size == im.size
    try:
        ImageWin.Window()
    except RuntimeError as error:
        assert "main interpreter" in str(error)
    else:
        raise AssertionError("created a window in a subinterpreter")

for i in range(32):
    Image.core.set_blocks_max(i % 5)
    resized = im.resize((32 + i, 32 + i))
    assert Image.merge("RGB", resized.split()) == resized
    assert Image.frombytes("RGB", resized.size, resized.tobytes()) == resized

mask = Image.new("L", (5, 5))
mask.putpixel((2, 2), 255)
assert ImageMorph.MorphOp(op_name="dilation4").apply(mask)[0] == 4
added = ImageMath.lambda_eval(lambda args: args["a"] + 1, a=mask)
assert added.getpixel((2, 2)) == 256

font = None
if "PNG" in formats:
    font = ImageFont.load("Tests/fonts/10x20.pil")
    assert font.getmask("Text").getbbox()
if freetype:
    font = ImageFont.truetype("Tests/fonts/FreeMono.ttf", 16)
    assert font.getmask("Text", stroke_width=1).getbbox()
if cms:
    from datetime import datetime
    from PIL import ImageCms

    profile = ImageCms.createProfile("sRGB")
    assert isinstance(profile.creation_date, datetime)
    transform = ImageCms.buildTransform(profile, profile, "RGB", "RGB")
    assert transform.apply(im).tobytes() == im.tobytes()

for format in formats.split():
    buffer = BytesIO()
    options = {}
    if format == "WEBP":
        options = {"save_all": True, "append_images": [Image.new("RGB", im.size)]}
    elif format == "AVIF":
        options = {"max_threads": 1, "speed": 10}
    elif format == "TIFF":
        options = {"compression": "tiff_lzw"}
    elif format == "JPEG2000":
        options = {"quality_layers": [1]}
    im.save(buffer, format, **options)
    with Image.open(buffer) as decoded:
        decoded.load()
        assert decoded.size == im.size
        if format == "WEBP":
            assert decoded.n_frames == 2
"""


def _new_module(module: ModuleType) -> ModuleType:
    spec = module.__spec__
    assert spec is not None
    assert spec.loader is not None
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    return core


def test_module_lifetime() -> None:
    # A second instance of the extension must own a distinct set of types.
    core = _new_module(Image.core)
    im = core.new("L", (1, 1))
    assert type(im) is not type(Image.new("L", (1, 1)).im)
    with pytest.raises(TypeError):
        type(im)()

    # Keep a cycle through the codecs, their image and the extension module.
    core.__dict__["codecs"] = (core.raw_encoder("L", "L"), core.raw_decoder("L", "L"))
    for codec in core.__dict__["codecs"]:
        codec.setimage(im)
        stream = BytesIO()
        codec.setfd(stream)
        old_stream = weakref.ref(stream)
        codec.setfd(BytesIO())
        del stream
        assert old_stream() is None
    del codec

    module = weakref.ref(core)
    del core
    gc.collect()
    assert module() is not None
    assert type(im.copy()) is type(im)
    del im
    gc.collect()
    assert module() is None


def test_freetype_lifetime() -> None:
    core = _new_module(pytest.importorskip("PIL._imagingft"))
    font = core.getfont("Tests/fonts/FreeMono.ttf", 16, 0, "", 0)
    # In a cycle the GC can clear the type's module reference first.
    # The library must outlive the face even in that case.
    core.__dict__["font"] = font
    module = weakref.ref(core)
    del core
    gc.collect()
    assert module() is not None
    assert font.height > 0
    del font
    gc.collect()
    assert module() is None


@pytest.mark.parametrize("mode", ("L", "RGBA"))
def test_mapped_buffer_lifetime(mode: str) -> None:
    class Buffer(bytearray):
        image: Any

    core = _new_module(Image.core)
    data = Buffer(64)
    data.image = core.map_buffer(data, (4, 4), "raw", 0, (mode, 0, 1))
    module = weakref.ref(core)
    exporter = weakref.ref(data)
    array = data.image.__arrow_c_array__()
    del core, data
    gc.collect()
    # The Arrow array still owns the storage outside the Python cycle.
    assert exporter() is not None
    del array
    gc.collect()
    assert exporter() is None
    assert module() is None


@pytest.mark.parametrize("name", ("raw_encoder", "raw_decoder"))
def test_codec_cycle(name: str) -> None:
    stream = BytesIO()
    before = sys.getrefcount(stream)
    codec = getattr(Image.core, name)("L", "L")
    codec.setimage(Image.new("L", (1, 1)).im)
    # A tuple cannot clear the cycle itself.
    codec.setfd((stream, codec))
    del codec
    gc.collect()
    assert sys.getrefcount(stream) == before


@pytest.mark.skipif(not is_freethreaded(), reason="requires free-threading")
@pytest.mark.parametrize("name", ("raw_encoder", "raw_decoder"))
def test_concurrent_setfd(name: str) -> None:
    codec = getattr(Image.core, name)("L", "L")
    streams = [BytesIO() for _ in range(4)]
    barrier = Barrier(len(streams))

    def replace(stream: BytesIO) -> None:
        barrier.wait(timeout=30)
        for _ in range(10000):
            codec.setfd(stream)

    before = [sys.getrefcount(stream) for stream in streams]
    with ThreadPoolExecutor(max_workers=len(streams)) as pool:
        list(pool.map(replace, streams))
    codec.setfd(BytesIO())
    gc.collect()
    assert [sys.getrefcount(stream) for stream in streams] == before


def test_per_interpreter_gil() -> None:
    interpreters = pytest.importorskip("concurrent.interpreters")

    # Decide what to exercise in the main interpreter. An extension that
    # fails to load in a subinterpreter must not be mistaken for a missing one.
    shared = {
        "core_path": Image.core.__file__,
        "main_type": id(type(Image.new("L", (1, 1)).im)),
        "freetype": features.check_module("freetype2"),
        "cms": features.check_module("littlecms2"),
        "formats": " ".join(
            fmt
            for feature, fmt in (
                ("zlib", "PNG"),
                ("jpg", "JPEG"),
                ("jpg_2000", "JPEG2000"),
                ("libtiff", "TIFF"),
                ("webp", "WEBP"),
                ("avif", "AVIF"),
            )
            if features.check(feature)
        ),
    }
    barrier = Barrier(2)

    def exercise(interpreter: Any) -> None:
        interpreter.prepare_main(**shared)
        barrier.wait(timeout=30)
        interpreter.exec(_EXERCISE)

    blocks_max = Image.core.get_blocks_max()
    try:
        with closing(interpreters.create()) as first:
            for _ in range(2):
                with closing(interpreters.create()) as second:
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        list(pool.map(exercise, (first, second)))
                # Objects left in the surviving interpreter must still work.
                first.exec("assert im.copy() == im")
                first.exec("assert font is None or font.getmask('Text').getbbox()")
    finally:
        Image.core.set_blocks_max(blocks_max)
