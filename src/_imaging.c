/*
 * The Python Imaging Library.
 *
 * the imaging library bindings
 *
 * history:
 * 1995-09-24 fl   Created
 * 1996-03-24 fl   Ready for first public release (release 0.0)
 * 1996-03-25 fl   Added fromstring (for Jack's "img" library)
 * 1996-03-28 fl   Added channel operations
 * 1996-03-31 fl   Added point operation
 * 1996-04-08 fl   Added new/new_block/new_array factories
 * 1996-04-13 fl   Added decoders
 * 1996-05-04 fl   Added palette hack
 * 1996-05-12 fl   Compile cleanly as C++
 * 1996-05-19 fl   Added matrix conversions, gradient fills
 * 1996-05-27 fl   Added display_mode
 * 1996-07-22 fl   Added getbbox, offset
 * 1996-07-23 fl   Added sequence semantics
 * 1996-08-13 fl   Added logical operators, point mode
 * 1996-08-16 fl   Modified paste interface
 * 1996-09-06 fl   Added putdata methods, use abstract interface
 * 1996-11-01 fl   Added xbm encoder
 * 1996-11-04 fl   Added experimental path stuff, draw_lines, etc
 * 1996-12-10 fl   Added zip decoder, crc32 interface
 * 1996-12-14 fl   Added modulo arithmetics
 * 1996-12-29 fl   Added zip encoder
 * 1997-01-03 fl   Added fli and msp decoders
 * 1997-01-04 fl   Added experimental sun_rle and tga_rle decoders
 * 1997-01-05 fl   Added gif encoder, getpalette hack
 * 1997-02-23 fl   Added histogram mask
 * 1997-05-12 fl   Minor tweaks to match the IFUNC95 interface
 * 1997-05-21 fl   Added noise generator, spread effect
 * 1997-06-05 fl   Added mandelbrot generator
 * 1997-08-02 fl   Modified putpalette to coerce image mode if necessary
 * 1998-01-11 fl   Added INT32 support
 * 1998-01-22 fl   Fixed draw_points to draw the last point too
 * 1998-06-28 fl   Added getpixel, getink, draw_ink
 * 1998-07-12 fl   Added getextrema
 * 1998-07-17 fl   Added point conversion to arbitrary formats
 * 1998-09-21 fl   Added support for resampling filters
 * 1998-09-22 fl   Added support for quad transform
 * 1998-12-29 fl   Added support for arcs, chords, and pieslices
 * 1999-01-10 fl   Added some experimental arrow graphics stuff
 * 1999-02-06 fl   Added draw_bitmap, font acceleration stuff
 * 2001-04-17 fl   Fixed some egcs compiler nits
 * 2001-09-17 fl   Added screen grab primitives (win32)
 * 2002-03-09 fl   Added stretch primitive
 * 2002-03-10 fl   Fixed filter handling in rotate
 * 2002-06-06 fl   Added I, F, and RGB support to putdata
 * 2002-06-08 fl   Added rankfilter
 * 2002-06-09 fl   Added support for user-defined filter kernels
 * 2002-11-19 fl   Added clipboard grab primitives (win32)
 * 2002-12-11 fl   Added draw context
 * 2003-04-26 fl   Tweaks for Python 2.3 beta 1
 * 2003-05-21 fl   Added createwindow primitive (win32)
 * 2003-09-13 fl   Added thread section hooks
 * 2003-09-15 fl   Added expand helper
 * 2003-09-26 fl   Added experimental LA support
 * 2004-02-21 fl   Handle zero-size images in quantize
 * 2004-06-05 fl   Added ptr attribute (used to access Imaging objects)
 * 2004-06-05 fl   Don't crash when fetching pixels from zero-wide images
 * 2004-09-17 fl   Added getcolors
 * 2004-10-04 fl   Added modefilter
 * 2005-10-02 fl   Added access proxy
 * 2006-06-18 fl   Always draw last point in polyline
 *
 * Copyright (c) 1997-2006 by Secret Labs AB
 * Copyright (c) 1995-2006 by Fredrik Lundh
 *
 * See the README file for information on usage and redistribution.
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include "thirdparty/pythoncapi_compat.h"

#ifdef HAVE_LIBJPEG
#include <jconfig.h>
#ifdef LIBJPEG_TURBO_VERSION
#define JCONFIG_INCLUDED
#ifdef __CYGWIN__
#define _BASETSD_H
#endif
#include <jpeglib.h>
#endif
#endif

#ifdef HAVE_LIBZ
#include <zlib.h>
#endif

#ifdef HAVE_LIBTIFF
#ifndef _TIFFIO_
#include <tiffio.h>
#endif
#endif

#include "libImaging/Imaging.h"
#include "_imaging.h"

#define _USE_MATH_DEFINES
#include <math.h>
#include <stddef.h>

#define B16(p, i) ((((int)p[(i)]) << 8) + p[(i) + 1])
#define L16(p, i) ((((int)p[(i) + 1]) << 8) + p[(i)])
#define S16(v) ((v) < 32768 ? (v) : ((v) - 65536))

/* -------------------------------------------------------------------- */
/* OBJECT ADMINISTRATION                                                */
/* -------------------------------------------------------------------- */

typedef struct {
    PyObject_HEAD Imaging image;
    ImagingAccess access;
} ImagingObject;

typedef struct {
    /* to write a character, cut out sxy from glyph data, place
       at current position plus dxy, and advance by (dx, dy) */
    int dx, dy;
    int dx0, dy0, dx1, dy1;
    int sx0, sy0, sx1, sy1;
} Glyph;

typedef struct {
    PyObject_HEAD ImagingObject *ref;
    Imaging bitmap;
    int ysize;
    int baseline;
    Glyph glyphs[256];
} ImagingFontObject;

typedef struct {
    PyObject_HEAD ImagingObject *image;
    UINT8 ink[4];
    int blend;
} ImagingDrawObject;

typedef struct {
    PyObject_HEAD ImagingObject *image;
    int readonly;
} PixelAccessObject;

PyObject *
PyImagingNew(PyTypeObject *type, Imaging imOut) {
    ImagingObject *imagep;

    if (!imOut) {
        return NULL;
    }

    imagep = PIL_alloc(type);
    if (imagep == NULL) {
        ImagingDelete(imOut);
        return NULL;
    }

    imagep->image = imOut;
    imagep->access = ImagingAccessNew(imOut);

    return (PyObject *)imagep;
}

static void
_dealloc(ImagingObject *imagep) {
    PyObject_GC_UnTrack(imagep);
    if (imagep->access) {
        ImagingAccessDelete(imagep->image, imagep->access);
    }
    ImagingDelete(imagep->image);
    PIL_free(imagep);
}

Imaging
PyImaging_AsImaging(PyTypeObject *type, PyObject *op) {
    if (!Py_IS_TYPE(op, type)) {
        PyErr_BadInternalCall();
        return NULL;
    }

    return ((ImagingObject *)op)->image;
}

/* -------------------------------------------------------------------- */
/* THREAD HANDLING                                                      */
/* -------------------------------------------------------------------- */

void
ImagingSectionEnter(ImagingSectionCookie *cookie) {
    *cookie = (PyThreadState *)PyEval_SaveThread();
}

void
ImagingSectionLeave(ImagingSectionCookie *cookie) {
    PyEval_RestoreThread((PyThreadState *)*cookie);
}

/* -------------------------------------------------------------------- */
/* BUFFER HANDLING                                                      */
/* -------------------------------------------------------------------- */
/* Python compatibility API */

int
PyImaging_CheckBuffer(PyObject *buffer) {
    return PyObject_CheckBuffer(buffer);
}

int
PyImaging_GetBuffer(PyObject *buffer, Py_buffer *view) {
    /* must call check_buffer first! */
    return PyObject_GetBuffer(buffer, view, PyBUF_SIMPLE);
}

/* -------------------------------------------------------------------- */
/* Arrow HANDLING                                                       */
/* -------------------------------------------------------------------- */

PyObject *
ArrowError(int err) {
    if (err == IMAGING_CODEC_MEMORY) {
        return ImagingError_MemoryError();
    }
    if (err == IMAGING_ARROW_INCOMPATIBLE_MODE) {
        return ImagingError_ValueError("Incompatible Pillow mode for Arrow array");
    }
    if (err == IMAGING_ARROW_MEMORY_LAYOUT) {
        return ImagingError_ValueError("Image rows are not contiguous in memory.");
    }
    return ImagingError_ValueError("Unknown error");
}

void
ReleaseArrowSchemaPyCapsule(PyObject *capsule) {
    struct ArrowSchema *schema =
        (struct ArrowSchema *)PyCapsule_GetPointer(capsule, "arrow_schema");
    if (!schema) {
        return;
    }
    if (schema->release != NULL) {
        schema->release(schema);
    }
    free(schema);
}

PyObject *
ExportArrowSchemaPyCapsule(ImagingObject *self) {
    struct ArrowSchema *schema =
        (struct ArrowSchema *)calloc(1, sizeof(struct ArrowSchema));
    if (!schema) {
        return ArrowError(IMAGING_CODEC_MEMORY);
    }
    int err = export_imaging_schema(self->image, schema);
    if (err == 0) {
        PyObject *capsule =
            PyCapsule_New(schema, "arrow_schema", ReleaseArrowSchemaPyCapsule);
        if (capsule == NULL) {
            if (schema->release != NULL) {
                schema->release(schema);
            }
            free(schema);
        }
        return capsule;
    }
    free(schema);
    return ArrowError(err);
}

void
ReleaseArrowArrayPyCapsule(PyObject *capsule) {
    struct ArrowArray *array =
        (struct ArrowArray *)PyCapsule_GetPointer(capsule, "arrow_array");
    if (!array) {
        return;
    }
    if (array->release != NULL) {
        array->release(array);
    }
    free(array);
}

PyObject *
ExportArrowArrayPyCapsule(ImagingObject *self) {
    struct ArrowArray *array =
        (struct ArrowArray *)calloc(1, sizeof(struct ArrowArray));
    if (!array) {
        return ArrowError(IMAGING_CODEC_MEMORY);
    }
    int err = export_imaging_array(self->image, array);
    if (err == 0) {
        PyObject *capsule =
            PyCapsule_New(array, "arrow_array", ReleaseArrowArrayPyCapsule);
        if (capsule == NULL) {
            if (array->release != NULL) {
                array->release(array);
            }
            free(array);
        }
        return capsule;
    }
    free(array);
    return ArrowError(err);
}

static PyObject *
_new_arrow(PyObject *self, PyObject *args) {
    char *mode;
    ModeID mode_id;
    int xsize, ysize;
    PyObject *schema_capsule, *array_capsule;

    if (!PyArg_ParseTuple(
            args, "s(ii)OO", &mode, &xsize, &ysize, &schema_capsule, &array_capsule
        )) {
        return NULL;
    }

    mode_id = findModeID(mode);

    // ImagingBorrowArrow is responsible for retaining the array_capsule
    return PyImagingNew(
        get_imaging_state(self)->image_type,
        ImagingNewArrow(mode_id, xsize, ysize, schema_capsule, array_capsule)
    );
}

/* -------------------------------------------------------------------- */
/* EXCEPTION REROUTING                                                  */
/* -------------------------------------------------------------------- */

/* error messages */
static const char *must_be_sequence = "argument must be a sequence";
static const char *must_be_two_coordinates =
    "coordinate list must contain exactly 2 coordinates";
static const char *incorrectly_ordered_x_coordinate =
    "x1 must be greater than or equal to x0";
static const char *incorrectly_ordered_y_coordinate =
    "y1 must be greater than or equal to y0";
static const char *wrong_mode = "unrecognized image mode";
static const char *wrong_raw_mode = "unrecognized raw mode";
static const char *outside_image = "image index out of range";
static const char *outside_palette = "palette index out of range";
static const char *wrong_palette_size = "invalid palette size";
static const char *no_palette = "image has no palette";
static const char *readonly = "image is readonly";
/* static const char* no_content = "image has no content"; */

void *
ImagingError_MemoryError(void) {
    return PyErr_NoMemory();
}

void *
ImagingError_Mismatch(const char *message) {
    PyErr_SetString(PyExc_ValueError, message);
    return NULL;
}

void *
ImagingError_ModeError(const char *message) {
    PyErr_SetString(PyExc_ValueError, message);
    return NULL;
}

void *
ImagingError_ValueError(const char *message) {
    PyErr_SetString(
        PyExc_ValueError, (message) ? (char *)message : "unrecognized argument value"
    );
    return NULL;
}

/* -------------------------------------------------------------------- */
/* HELPERS                                                              */
/* -------------------------------------------------------------------- */

static int
getbands(const ModeID mode) {
    Imaging im;
    int bands;

    /* FIXME: add primitive to libImaging to avoid extra allocation */
    im = ImagingNew(mode, 0, 0);
    if (!im) {
        return -1;
    }

    bands = im->bands;

    ImagingDelete(im);

    return bands;
}

int
isImageI16BigEndian(Imaging im) {
    if (
        im->mode == IMAGING_MODE_I_16B
#ifdef WORDS_BIGENDIAN
        || im->mode == IMAGING_MODE_I_16N
#endif
    ) {
        return 1;
    }
    return 0;
}

#define TYPE_UINT8 (0x100 | sizeof(UINT8))
#define TYPE_INT32 (0x200 | sizeof(INT32))
#define TYPE_FLOAT16 (0x500 | sizeof(FLOAT16))
#define TYPE_FLOAT32 (0x300 | sizeof(FLOAT32))
#define TYPE_DOUBLE (0x400 | sizeof(double))

/**
 * Allocates and returns a C array of the items in the Python sequence arg.
 * The sequence's length is checked against the length parameter.
 *
 * @param arg The Python sequence to convert
 * @param length The required number of items.
 * @param wrong_length Error message to emit in exception if the sequence length does
 *                     not match.
 * @param type Type specifier (TYPE_UINT8, TYPE_INT32, TYPE_FLOAT32 or TYPE_DOUBLE)
 *
 * @return A pointer to the allocated C array, or NULL on error. The caller is
 *         responsible for freeing the memory.
 */
static void *
getlist_impl(PyObject *arg, Py_ssize_t length, const char *wrong_length, int type) {
    Py_ssize_t i, n;
    int itemp;
    double dtemp;
    FLOAT32 ftemp;
    UINT8 *list;
    PyObject *seq;
    PyObject *op;

    if (!PySequence_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, must_be_sequence);
        return NULL;
    }

    Py_ssize_t reported = PySequence_Size(arg);
    if (reported < 0) {
        return NULL;
    } else if (reported != length) {
        PyErr_SetString(PyExc_ValueError, wrong_length);
        return NULL;
    }

    seq = PySequence_Fast(arg, must_be_sequence);
    if (!seq) {
        return NULL;
    }

    n = PySequence_Fast_GET_SIZE(seq);
    if (n != length) {
        PyErr_SetString(PyExc_ValueError, wrong_length);
        Py_DECREF(seq);
        return NULL;
    }

    /* malloc check ok, type & ff is just a sizeof(something)
       calloc checks for overflow */
    list = calloc(n, type & 0xff);
    if (!list) {
        Py_DECREF(seq);
        return ImagingError_MemoryError();
    }

    for (i = 0; i < n; i++) {
        op = PySequence_Fast_GET_ITEM(seq, i);
        // DRY, branch prediction is going to work _really_ well
        // on this switch. And 3 fewer loops to copy/paste.
        switch (type) {
            case TYPE_UINT8:
                itemp = PyLong_AsLong(op);
                list[i] = CLIP8(itemp);
                break;
            case TYPE_INT32:
                itemp = PyLong_AsLong(op);
                memcpy(list + i * sizeof(INT32), &itemp, sizeof(itemp));
                break;
            case TYPE_FLOAT32:
                ftemp = (FLOAT32)PyFloat_AsDouble(op);
                memcpy(list + i * sizeof(ftemp), &ftemp, sizeof(ftemp));
                break;
            case TYPE_DOUBLE:
                dtemp = PyFloat_AsDouble(op);
                memcpy(list + i * sizeof(dtemp), &dtemp, sizeof(dtemp));
                break;
        }
    }

    Py_DECREF(seq);

    if (PyErr_Occurred()) {
        free(list);
        return NULL;
    }

    return list;
}

static void *
getlist(PyObject *arg, Py_ssize_t length, const char *wrong_length, int type) {
    void *result;
    Py_BEGIN_CRITICAL_SECTION(arg);
    result = getlist_impl(arg, length, wrong_length, type);
    Py_END_CRITICAL_SECTION();
    return result;
}

FLOAT32
float16tofloat32(const FLOAT16 in) {
    UINT32 t1;
    UINT32 t2;
    UINT32 t3;
    FLOAT32 out[1] = {0};

    t1 = in & 0x7fff;  // Non-sign bits
    t2 = in & 0x8000;  // Sign bit
    t3 = in & 0x7c00;  // Exponent

    t1 <<= 13;  // Align mantissa on MSB
    t2 <<= 16;  // Shift sign bit into position

    t1 += 0x38000000;  // Adjust bias

    t1 = (t3 == 0 ? 0 : t1);  // Denormals-as-zero

    t1 |= t2;  // Re-insert sign bit

    memcpy(out, &t1, 4);
    return out[0];
}

static inline PyObject *
make_pixel_tuple(const UINT8 *b, Py_ssize_t bands) {
    PyObject *tuple = PyTuple_New(bands);
    if (tuple == NULL) {
        return NULL;
    }
    for (Py_ssize_t i = 0; i < bands; i++) {
        PyObject *v = PyLong_FromLong(b[i]);
        if (v == NULL) {
            Py_DECREF(tuple);
            return NULL;
        }
        PyTuple_SET_ITEM(tuple, i, v);
    }
    // We know these tuples will only have small integers,
    // so we can tell the garbage collector to not look inside
    // for cycles.
    PyObject_GC_UnTrack(tuple);
    return tuple;
}

static inline PyObject *
getpixel(Imaging im, ImagingAccess access, int x, int y) {
    union {
        UINT8 b[4];
        UINT16 h;
        INT32 i;
        FLOAT32 f;
    } pixel;

    if (x < 0) {
        x = im->xsize + x;
    }
    if (y < 0) {
        y = im->ysize + y;
    }

    if (x < 0 || x >= im->xsize || y < 0 || y >= im->ysize) {
        PyErr_SetString(PyExc_IndexError, outside_image);
        return NULL;
    }

    access->get_pixel(im, x, y, &pixel);

    switch (im->type) {
        case IMAGING_TYPE_UINT8:
            if (im->bands == 1) {
                return PyLong_FromLong(pixel.b[0]);
            } else {
                return make_pixel_tuple(pixel.b, im->bands);
            }
        case IMAGING_TYPE_INT32:
            return PyLong_FromLong(pixel.i);
        case IMAGING_TYPE_FLOAT32:
            return PyFloat_FromDouble(pixel.f);
        case IMAGING_TYPE_I16:
            return PyLong_FromLong(pixel.h);
    }

    /* unknown type */
    Py_RETURN_NONE;
}

static char *
getink(PyObject *color, Imaging im, char *ink) {
    int g = 0, b = 0, a = 0;
    double f = 0;
    /* Windows 64 bit longs are 32 bits, and 0xFFFFFFFF (white) is a
       Python long (not int) that raises an overflow error when trying
       to return it into a 32 bit C long
    */
    long long r = 0;
    FLOAT32 ftmp;
    INT32 itmp;

    /* fill ink buffer (four bytes) with something that can
       be cast to either UINT8 or INT32 */

    int rIsInt = 0;
    int tupleSize = PyTuple_Check(color) ? PyTuple_GET_SIZE(color) : -1;
    if (tupleSize == 1) {
        color = PyTuple_GetItem(color, 0);
    }
    if (im->type == IMAGING_TYPE_UINT8 || im->type == IMAGING_TYPE_INT32 ||
        im->type == IMAGING_TYPE_I16) {
        if (PyLong_Check(color)) {
            r = PyLong_AsLongLong(color);
            if (r == -1 && PyErr_Occurred()) {
                return NULL;
            }
            rIsInt = 1;
        } else if (im->bands == 1) {
            PyErr_SetString(
                PyExc_TypeError, "color must be int or single-element tuple"
            );
            return NULL;
        } else if (tupleSize == -1) {
            PyErr_SetString(PyExc_TypeError, "color must be int or tuple");
            return NULL;
        }
    }

    switch (im->type) {
        case IMAGING_TYPE_UINT8:
            /* unsigned integer */
            if (im->bands == 1) {
                /* unsigned integer, single layer */
                if (rIsInt != 1) {
                    if (tupleSize != 1) {
                        PyErr_SetString(
                            PyExc_TypeError, "color must be int or single-element tuple"
                        );
                        return NULL;
                    } else if (!PyArg_ParseTuple(color, "L", &r)) {
                        return NULL;
                    }
                }
                ink[0] = (char)CLIP8(r);
                ink[1] = ink[2] = ink[3] = 0;
            } else {
                if (rIsInt) {
                    /* compatibility: ABGR */
                    a = (UINT8)(r >> 24);
                    b = (UINT8)(r >> 16);
                    g = (UINT8)(r >> 8);
                    r = (UINT8)r;
                } else {
                    a = 255;
                    if (im->bands == 2) {
                        if (tupleSize != 1 && tupleSize != 2) {
                            PyErr_SetString(
                                PyExc_TypeError,
                                "color must be int, or tuple of one or two elements"
                            );
                            return NULL;
                        } else if (!PyArg_ParseTuple(color, "L|i", &r, &a)) {
                            return NULL;
                        }
                    } else {
                        if (tupleSize != 3 && tupleSize != 4) {
                            PyErr_SetString(
                                PyExc_TypeError,
                                "color must be int, or tuple of one, three or four "
                                "elements"
                            );
                            return NULL;
                        } else if (!PyArg_ParseTuple(color, "Lii|i", &r, &g, &b, &a)) {
                            return NULL;
                        }
                    }
                }
                ink[0] = (char)CLIP8(r);
                ink[1] = (char)CLIP8(g);
                ink[2] = (char)CLIP8(b);
                ink[3] = (char)CLIP8(a);
            }
            return ink;
        case IMAGING_TYPE_INT32:
            /* signed integer */
            itmp = r;
            memcpy(ink, &itmp, sizeof(itmp));
            return ink;
        case IMAGING_TYPE_FLOAT32:
            /* floating point */
            if (!PyFloat_Check(color) && !PyLong_Check(color)) {
                PyErr_SetString(
                    PyExc_TypeError, "color must be int, float or single-element tuple"
                );
                return NULL;
            }
            f = PyFloat_AsDouble(color);
            if (f == -1.0 && PyErr_Occurred()) {
                return NULL;
            }
            ftmp = f;
            memcpy(ink, &ftmp, sizeof(ftmp));
            return ink;
        case IMAGING_TYPE_I16:
            ink[0] = (UINT8)r;
            ink[1] = (UINT8)(r >> 8);
            ink[2] = ink[3] = 0;
            return ink;
    }

    PyErr_SetString(PyExc_ValueError, wrong_mode);
    return NULL;
}

/* -------------------------------------------------------------------- */
/* FACTORIES                                                            */
/* -------------------------------------------------------------------- */

static PyObject *
_fill(PyObject *self, PyObject *args) {
    char *mode_name;
    int xsize, ysize;
    PyObject *color;
    char buffer[4];
    Imaging im;

    xsize = ysize = 256;
    color = NULL;

    if (!PyArg_ParseTuple(args, "s|(ii)O", &mode_name, &xsize, &ysize, &color)) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);

    im = ImagingNewDirty(mode, xsize, ysize);
    if (!im) {
        return NULL;
    }

    buffer[0] = buffer[1] = buffer[2] = buffer[3] = 0;
    if (color) {
        if (!getink(color, im, buffer)) {
            ImagingDelete(im);
            return NULL;
        }
    }

    (void)ImagingFill(im, buffer);

    return PyImagingNew(get_imaging_state(self)->image_type, im);
}

static PyObject *
_new(PyObject *self, PyObject *args) {
    char *mode_name;
    int xsize, ysize;

    if (!PyArg_ParseTuple(args, "s(ii)", &mode_name, &xsize, &ysize)) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);

    return PyImagingNew(
        get_imaging_state(self)->image_type, ImagingNew(mode, xsize, ysize)
    );
}

static PyObject *
_linear_gradient(PyObject *self, PyObject *args) {
    char *mode_name;

    if (!PyArg_ParseTuple(args, "s", &mode_name)) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);

    return PyImagingNew(
        get_imaging_state(self)->image_type, ImagingFillLinearGradient(mode)
    );
}

static PyObject *
_radial_gradient(PyObject *self, PyObject *args) {
    char *mode_name;

    if (!PyArg_ParseTuple(args, "s", &mode_name)) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);

    return PyImagingNew(
        get_imaging_state(self)->image_type, ImagingFillRadialGradient(mode)
    );
}

static PyObject *
_alpha_composite(PyObject *self, PyObject *args) {
    PyTypeObject *image_type = get_imaging_state(self)->image_type;
    ImagingObject *imagep1;
    ImagingObject *imagep2;

    if (!PyArg_ParseTuple(args, "O!O!", image_type, &imagep1, image_type, &imagep2)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(imagep1, imagep2);
    result =
        PyImagingNew(image_type, ImagingAlphaComposite(imagep1->image, imagep2->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_blend(PyObject *self, PyObject *args) {
    PyTypeObject *image_type = get_imaging_state(self)->image_type;
    ImagingObject *imagep1;
    ImagingObject *imagep2;
    double alpha;

    alpha = 0.5;
    if (!PyArg_ParseTuple(
            args, "O!O!|d", image_type, &imagep1, image_type, &imagep2, &alpha
        )) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(imagep1, imagep2);
    result = PyImagingNew(
        image_type, ImagingBlend(imagep1->image, imagep2->image, (float)alpha)
    );
    Py_END_CRITICAL_SECTION2();
    return result;
}

/* -------------------------------------------------------------------- */
/* METHODS                                                              */
/* -------------------------------------------------------------------- */

static INT16 *
_prepare_lut_table(PyObject *table, Py_ssize_t table_size) {
    int i;
    Py_buffer buffer_info;
    INT32 data_type = TYPE_FLOAT32;
    float item = 0;
    void *table_data = NULL;
    int free_table_data = 0;
    INT16 *prepared;

/* NOTE: This value should be the same as in ColorLUT.c */
#define PRECISION_BITS (16 - 8 - 2)

    const char *wrong_size =
        ("The table should have table_channels * "
         "size1D * size2D * size3D float items.");

    if (PyObject_CheckBuffer(table)) {
        if (!PyObject_GetBuffer(table, &buffer_info, PyBUF_CONTIG_RO | PyBUF_FORMAT)) {
            if (buffer_info.ndim == 1 && buffer_info.shape[0] == table_size) {
                if (strlen(buffer_info.format) == 1) {
                    switch (buffer_info.format[0]) {
                        case 'e':
                            data_type = TYPE_FLOAT16;
                            table_data = buffer_info.buf;
                            break;
                        case 'f':
                            data_type = TYPE_FLOAT32;
                            table_data = buffer_info.buf;
                            break;
                        case 'd':
                            data_type = TYPE_DOUBLE;
                            table_data = buffer_info.buf;
                            break;
                    }
                }
            }
            if (!table_data) {
                PyBuffer_Release(&buffer_info);
            }
        }
    }

    if (!table_data) {
        free_table_data = 1;
        table_data = getlist(table, table_size, wrong_size, TYPE_FLOAT32);
        if (!table_data) {
            return NULL;
        }
    }

    /* malloc check ok, max is 2 * 4 * 65**3 = 2197000 */
    prepared = (INT16 *)malloc(sizeof(INT16) * table_size);
    if (!prepared) {
        if (free_table_data) {
            free(table_data);
        } else {
            PyBuffer_Release(&buffer_info);
        }
        return (INT16 *)ImagingError_MemoryError();
    }

    for (i = 0; i < table_size; i++) {
        FLOAT16 htmp;
        double dtmp;
        switch (data_type) {
            case TYPE_FLOAT16:
                memcpy(&htmp, ((char *)table_data) + i * sizeof(htmp), sizeof(htmp));
                item = float16tofloat32(htmp);
                break;
            case TYPE_FLOAT32:
                memcpy(
                    &item, ((char *)table_data) + i * sizeof(FLOAT32), sizeof(FLOAT32)
                );
                break;
            case TYPE_DOUBLE:
                memcpy(&dtmp, ((char *)table_data) + i * sizeof(dtmp), sizeof(dtmp));
                item = (FLOAT32)dtmp;
                break;
        }
        /* Max value for INT16 */
        if (item >= (0x7fff - 0.5) / (255 << PRECISION_BITS)) {
            prepared[i] = 0x7fff;
            continue;
        }
        /* Min value for INT16 */
        if (item <= (-0x8000 + 0.5) / (255 << PRECISION_BITS)) {
            prepared[i] = -0x8000;
            continue;
        }
        if (item < 0) {
            prepared[i] = item * (255 << PRECISION_BITS) - 0.5;
        } else {
            prepared[i] = item * (255 << PRECISION_BITS) + 0.5;
        }
    }

#undef PRECISION_BITS
    if (free_table_data) {
        free(table_data);
    } else {
        PyBuffer_Release(&buffer_info);
    }
    return prepared;
}

static PyObject *
_color_lut_3d_impl(ImagingObject *self, PyObject *args) {
    char *mode_name;
    int filter;
    int table_channels;
    int size1D, size2D, size3D;
    PyObject *table;

    INT16 *prepared_table;
    Imaging imOut;

    if (!PyArg_ParseTuple(
            args,
            "sii(iii)O:color_lut_3d",
            &mode_name,
            &filter,
            &table_channels,
            &size1D,
            &size2D,
            &size3D,
            &table
        )) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);

    /* actually, it is trilinear */
    if (filter != IMAGING_TRANSFORM_BILINEAR) {
        PyErr_SetString(PyExc_ValueError, "Only LINEAR filter is supported.");
        return NULL;
    }

    if (1 > table_channels || table_channels > 4) {
        PyErr_SetString(PyExc_ValueError, "table_channels should be from 1 to 4");
        return NULL;
    }

    if (2 > size1D || size1D > 65 || 2 > size2D || size2D > 65 || 2 > size3D ||
        size3D > 65) {
        PyErr_SetString(
            PyExc_ValueError, "Table size in any dimension should be from 2 to 65"
        );
        return NULL;
    }

    prepared_table =
        _prepare_lut_table(table, table_channels * size1D * size2D * size3D);
    if (!prepared_table) {
        return NULL;
    }

    imOut = ImagingNewDirty(mode, self->image->xsize, self->image->ysize);
    if (!imOut) {
        free(prepared_table);
        return NULL;
    }

    if (!ImagingColorLUT3D_linear(
            imOut, self->image, table_channels, size1D, size2D, size3D, prepared_table
        )) {
        free(prepared_table);
        ImagingDelete(imOut);
        return NULL;
    }

    free(prepared_table);

    return PyImagingNew(Py_TYPE(self), imOut);
}

static PyObject *
_color_lut_3d(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _color_lut_3d_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_convert_impl(ImagingObject *self, PyObject *args) {
    char *mode_name;
    int dither = IMAGING_DITHER_NONE;
    ImagingObject *paletteimage = NULL;

    if (!PyArg_ParseTuple(args, "s|iO", &mode_name, &dither, &paletteimage)) {
        return NULL;
    }
    if (paletteimage != NULL) {
        if (!Py_IS_TYPE(paletteimage, Py_TYPE(self))) {
            PyObject_Print((PyObject *)paletteimage, stderr, 0);
            PyErr_SetString(
                PyExc_ValueError, "palette argument must be image with mode 'P'"
            );
            return NULL;
        }
        if (paletteimage->image->palette == NULL) {
            PyErr_SetString(PyExc_ValueError, "null palette");
            return NULL;
        }
    }

    const ModeID mode = findModeID(mode_name);
    if (mode == IMAGING_MODE_UNKNOWN) {
        return ImagingError_ValueError(wrong_mode);
    }

    return PyImagingNew(
        Py_TYPE(self),
        ImagingConvertUsingAllocator(
            self->image,
            mode,
            paletteimage ? paletteimage->image->palette : NULL,
            dither,
            ImagingNewDirty
        )
    );
}

static PyObject *
_convert(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _convert_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_convert_block(ImagingObject *self, PyObject *args) {
    char *mode_name;
    Imaging result;
    if (!PyArg_ParseTuple(args, "s", &mode_name)) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);
    if (mode == IMAGING_MODE_UNKNOWN) {
        return ImagingError_ValueError(wrong_mode);
    }

    Py_BEGIN_CRITICAL_SECTION(self);
    result = ImagingConvertUsingAllocator(
        self->image, mode, NULL, IMAGING_DITHER_NONE, ImagingNewBlock
    );
    Py_END_CRITICAL_SECTION();

    return PyImagingNew(Py_TYPE(self), result);
}

static PyObject *
_convert_matrix_impl(ImagingObject *self, PyObject *args) {
    char *mode_name;
    float m[12];
    PyObject *matrix;
    if (!PyArg_ParseTuple(args, "sO", &mode_name, &matrix)) {
        return NULL;
    }
    const ModeID mode = findModeID(mode_name);
    if (mode == IMAGING_MODE_L) {
        if (!PyArg_ParseTuple(
                args, "s(ffff)", &mode_name, m + 0, m + 1, m + 2, m + 3
            )) {
            return NULL;
        }
    } else if (mode == IMAGING_MODE_RGB) {
        if (!PyArg_ParseTuple(
                args,
                "s(ffffffffffff)",
                &mode_name,
                m + 0,
                m + 1,
                m + 2,
                m + 3,
                m + 4,
                m + 5,
                m + 6,
                m + 7,
                m + 8,
                m + 9,
                m + 10,
                m + 11
            )) {
            return NULL;
        }
    }

    return PyImagingNew(Py_TYPE(self), ImagingConvertMatrix(self->image, mode, m));
}

static PyObject *
_convert_matrix(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _convert_matrix_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_convert_transparent_impl(ImagingObject *self, PyObject *args) {
    char *mode_name;
    int r, g = 0, b = 0;
    PyObject *transparency;
    if (!PyArg_ParseTuple(args, "sO", &mode_name, &transparency)) {
        return NULL;
    }

    if (PySequence_Check(transparency)) {
        if (!PyArg_ParseTuple(args, "s(iii)", &mode_name, &r, &g, &b)) {
            return NULL;
        }
    } else if (!PyArg_ParseTuple(args, "si", &mode_name, &r)) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);
    return PyImagingNew(
        Py_TYPE(self), ImagingConvertTransparent(self->image, mode, r, g, b)
    );
}

static PyObject *
_convert_transparent(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _convert_transparent_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_copy_impl(ImagingObject *self, PyObject *args) {
    return PyImagingNew(Py_TYPE(self), ImagingCopy(self->image));
}
static PyObject *
_copy(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _copy_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_crop_impl(ImagingObject *self, PyObject *args) {
    int x0, y0, x1, y1;
    if (!PyArg_ParseTuple(args, "(iiii)", &x0, &y0, &x1, &y1)) {
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), ImagingCrop(self->image, x0, y0, x1, y1));
}
static PyObject *
_crop(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _crop_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_expand_image_impl(ImagingObject *self, PyObject *args) {
    int m;
    if (!PyArg_ParseTuple(args, "i", &m)) {
        return NULL;
    }

    if (m == 0) {
        return PyImagingNew(Py_TYPE(self), ImagingCopy(self->image));
    }
    return PyImagingNew(Py_TYPE(self), ImagingExpand(self->image, m));
}
static PyObject *
_expand_image(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _expand_image_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_filter_impl(ImagingObject *self, PyObject *args) {
    static const char *wrong_length = "bad kernel size";

    PyObject *imOut;
    FLOAT32 *kerneldata;

    int xsize, ysize, i;
    float divisor, offset;
    PyObject *kernel = NULL;
    if (!PyArg_ParseTuple(
            args, "(ii)ffO", &xsize, &ysize, &divisor, &offset, &kernel
        )) {
        return NULL;
    }

    /* get user-defined kernel */
    Py_ssize_t kernelsize = (Py_ssize_t)xsize * (Py_ssize_t)ysize;
    kerneldata = getlist(kernel, kernelsize, wrong_length, TYPE_FLOAT32);
    if (!kerneldata) {
        return NULL;
    }

    for (i = 0; i < kernelsize; ++i) {
        kerneldata[i] /= divisor;
    }

    imOut = PyImagingNew(
        Py_TYPE(self), ImagingFilter(self->image, xsize, ysize, kerneldata, offset)
    );

    free(kerneldata);

    return imOut;
}
static PyObject *
_filter(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _filter_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_gaussian_blur_impl(ImagingObject *self, PyObject *args) {
    Imaging imIn;
    Imaging imOut;

    float xradius, yradius;
    int passes = 3;
    if (!PyArg_ParseTuple(args, "(ff)|i", &xradius, &yradius, &passes)) {
        return NULL;
    }

    imIn = self->image;
    imOut = ImagingNewDirty(imIn->mode, imIn->xsize, imIn->ysize);
    if (!imOut) {
        return NULL;
    }

    if (!ImagingGaussianBlur(imOut, imIn, xradius, yradius, passes)) {
        ImagingDelete(imOut);
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), imOut);
}
static PyObject *
_gaussian_blur(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _gaussian_blur_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getpalette_impl(ImagingObject *self, PyObject *args) {
    int palettesize;
    int bits;
    ImagingShuffler pack;

    char *rawmode_name = NULL;
    if (!PyArg_ParseTuple(args, "|s", &rawmode_name)) {
        return NULL;
    }
    if (!self->image->palette) {
        PyErr_SetString(PyExc_ValueError, no_palette);
        return NULL;
    }

    const ModeID mode = self->image->palette->mode;
    const RawModeID rawmode =
        rawmode_name != NULL ? findRawModeID(rawmode_name) : (RawModeID)mode;

    pack = ImagingFindPacker(mode, rawmode, &bits);
    if (!pack) {
        PyErr_SetString(PyExc_ValueError, wrong_raw_mode);
        return NULL;
    }

    palettesize = self->image->palette->size;
    PyBytesWriter *writer = PyBytesWriter_Create(palettesize * bits / 8);
    if (writer == NULL) {
        return NULL;
    }

    pack(PyBytesWriter_GetData(writer), self->image->palette->palette, palettesize);

    return PyBytesWriter_Finish(writer);
}
static PyObject *
_getpalette(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getpalette_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getpalettemode_impl(ImagingObject *self, PyObject *args) {
    if (!self->image->palette) {
        PyErr_SetString(PyExc_ValueError, no_palette);
        return NULL;
    }

    return PyUnicode_FromString(getModeData(self->image->palette->mode)->name);
}

static PyObject *
_getpalettemode(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getpalettemode_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static inline int
_getxy(PyObject *xy, int *x, int *y) {
    PyObject *value;

    if (!PyTuple_Check(xy) || PyTuple_GET_SIZE(xy) != 2) {
        goto badarg;
    }

    value = PyTuple_GET_ITEM(xy, 0);
    if (PyLong_Check(value)) {
        *x = PyLong_AsLong(value);
    } else if (PyFloat_Check(value)) {
        *x = (int)PyFloat_AS_DOUBLE(value);
    } else {
        PyObject *int_value = PyObject_CallMethod(value, "__int__", NULL);
        if (int_value != NULL && PyLong_Check(int_value)) {
            *x = PyLong_AsLong(int_value);
            Py_DECREF(int_value);
        } else {
            Py_XDECREF(int_value);
            goto badval;
        }
    }

    value = PyTuple_GET_ITEM(xy, 1);
    if (PyLong_Check(value)) {
        *y = PyLong_AsLong(value);
    } else if (PyFloat_Check(value)) {
        *y = (int)PyFloat_AS_DOUBLE(value);
    } else {
        PyObject *int_value = PyObject_CallMethod(value, "__int__", NULL);
        if (int_value != NULL && PyLong_Check(int_value)) {
            *y = PyLong_AsLong(int_value);
            Py_DECREF(int_value);
        } else {
            Py_XDECREF(int_value);
            goto badval;
        }
    }

    return 0;

badarg:
    PyErr_SetString(PyExc_TypeError, "argument must be sequence of length 2");
    return -1;

badval:
    PyErr_SetString(PyExc_TypeError, "an integer is required");
    return -1;
}

static PyObject *
_getpixel_impl(ImagingObject *self, PyObject *args) {
    PyObject *xy;
    int x, y;

    if (PyTuple_GET_SIZE(args) != 1) {
        PyErr_SetString(PyExc_TypeError, "argument 1 must be sequence of length 2");
        return NULL;
    }

    xy = PyTuple_GET_ITEM(args, 0);

    if (_getxy(xy, &x, &y)) {
        return NULL;
    }

    if (self->access == NULL) {
        Py_RETURN_NONE;
    }

    return getpixel(self->image, self->access, x, y);
}

union hist_extrema {
    UINT8 u[2];
    UINT16 i16[2];
    INT32 i[2];
    FLOAT32 f[2];
};
static PyObject *
_getpixel(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getpixel_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static union hist_extrema *
parse_histogram_extremap(
    ImagingObject *self, PyObject *extremap, union hist_extrema *ep
) {
    int i0, i1;
    double f0, f1;

    if (extremap) {
        switch (self->image->type) {
            case IMAGING_TYPE_UINT8:
                if (!PyArg_ParseTuple(extremap, "ii", &i0, &i1)) {
                    return NULL;
                }
                ep->u[0] = CLIP8(i0);
                ep->u[1] = CLIP8(i1);
                break;
            case IMAGING_TYPE_I16:
                if (!PyArg_ParseTuple(extremap, "ii", &i0, &i1)) {
                    return NULL;
                }
                ep->i16[0] = i0;
                ep->i16[1] = i1;
                break;
            case IMAGING_TYPE_INT32:
                if (!PyArg_ParseTuple(extremap, "ii", &i0, &i1)) {
                    return NULL;
                }
                ep->i[0] = i0;
                ep->i[1] = i1;
                break;
            case IMAGING_TYPE_FLOAT32:
                if (!PyArg_ParseTuple(extremap, "dd", &f0, &f1)) {
                    return NULL;
                }
                ep->f[0] = (FLOAT32)f0;
                ep->f[1] = (FLOAT32)f1;
                break;
            default:
                return NULL;
        }
    } else {
        return NULL;
    }
    return ep;
}

static PyObject *
_histogram_impl(ImagingObject *self, PyObject *args) {
    ImagingHistogram h;
    PyObject *list;
    int i;
    union hist_extrema extrema;
    union hist_extrema *ep;

    PyObject *extremap = NULL;
    ImagingObject *maskp = NULL;
    if (!PyArg_ParseTuple(args, "|OO!", &extremap, Py_TYPE(self), &maskp)) {
        return NULL;
    }

    /* Using a var to avoid allocations. */
    if (maskp) {
        h = ImagingGetHistogram(self->image, maskp->image, NULL);
    } else {
        ep = parse_histogram_extremap(self, extremap, &extrema);
        h = ImagingGetHistogram(self->image, NULL, ep);
    }

    if (!h) {
        return NULL;
    }

    /* Build an integer list containing the histogram */
    list = PyList_New(h->bands * 256);
    if (list == NULL) {
        ImagingHistogramDelete(h);
        return NULL;
    }
    for (i = 0; i < h->bands * 256; i++) {
        PyObject *item;
        item = PyLong_FromLong(h->histogram[i]);
        if (item == NULL) {
            Py_DECREF(list);
            list = NULL;
            break;
        }
        PyList_SetItem(list, i, item);
    }

    /* Destroy the histogram structure */
    ImagingHistogramDelete(h);

    return list;
}
static PyObject *
_histogram(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _histogram_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_entropy_impl(ImagingObject *self, PyObject *args) {
    ImagingHistogram h;
    int idx, length;
    long sum;
    double entropy, fsum, p;
    union hist_extrema extrema;
    union hist_extrema *ep;

    PyObject *extremap = NULL;
    ImagingObject *maskp = NULL;
    if (!PyArg_ParseTuple(args, "|OO!", &extremap, Py_TYPE(self), &maskp)) {
        return NULL;
    }

    /* Using a local var to avoid allocations. */
    if (maskp) {
        h = ImagingGetHistogram(self->image, maskp->image, NULL);
    } else {
        ep = parse_histogram_extremap(self, extremap, &extrema);
        h = ImagingGetHistogram(self->image, NULL, ep);
    }

    if (!h) {
        return NULL;
    }

    /* Calculate the histogram entropy */
    /* First, sum the histogram data */
    length = h->bands * 256;
    sum = 0;
    for (idx = 0; idx < length; idx++) {
        sum += h->histogram[idx];
    }

    /* Next, normalize the histogram data, */
    /* using the histogram sum value */
    fsum = (double)sum;
    entropy = 0.0;
    for (idx = 0; idx < length; idx++) {
        if (h->histogram[idx] != 0) {
            p = (double)h->histogram[idx] / fsum;
            entropy += p * log(p) * M_LOG2E;
        }
    }

    /* Destroy the histogram structure */
    ImagingHistogramDelete(h);

    return PyFloat_FromDouble(-entropy);
}
static PyObject *
_entropy(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _entropy_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_modefilter_impl(ImagingObject *self, PyObject *args) {
    int size;
    if (!PyArg_ParseTuple(args, "i", &size)) {
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), ImagingModeFilter(self->image, size));
}
static PyObject *
_modefilter(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _modefilter_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_offset_impl(ImagingObject *self, PyObject *args) {
    int xoffset, yoffset;
    if (!PyArg_ParseTuple(args, "ii", &xoffset, &yoffset)) {
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), ImagingOffset(self->image, xoffset, yoffset));
}
static PyObject *
_offset(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _offset_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

// UNDONE -- need 3 segment lock for self, source, and maskp.
static PyObject *
_paste_impl(ImagingObject *self, PyObject *args) {
    int status;
    char ink[4];

    PyObject *source;
    int x0, y0, x1, y1;
    ImagingObject *maskp = NULL;
    if (!PyArg_ParseTuple(
            args, "O(iiii)|O!", &source, &x0, &y0, &x1, &y1, Py_TYPE(self), &maskp
        )) {
        return NULL;
    }

    if (Py_IS_TYPE(source, Py_TYPE(self))) {
        status = ImagingPaste(
            self->image,
            ((ImagingObject *)source)->image,
            (maskp) ? maskp->image : NULL,
            x0,
            y0,
            x1,
            y1
        );

    } else {
        if (!getink(source, self->image, ink)) {
            return NULL;
        }
        status = ImagingFill2(
            self->image, ink, (maskp) ? maskp->image : NULL, x0, y0, x1, y1, 0
        );
    }

    if (status < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}
static PyObject *
_paste(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _paste_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_point_impl(ImagingObject *self, PyObject *args) {
    static const char *wrong_length = "wrong number of lut entries";

    Py_ssize_t n;
    int i, bands;
    Imaging im;

    PyObject *list;
    char *mode_name;
    if (!PyArg_ParseTuple(args, "Oz", &list, &mode_name)) {
        return NULL;
    }

    ModeID mode = findModeID(mode_name);
    if (mode == IMAGING_MODE_UNKNOWN) {
        mode = self->image->mode;
    }

    if (mode == IMAGING_MODE_F) {
        FLOAT32 *data;

        /* map from 8-bit data to floating point */
        n = 256;
        data = getlist(list, n, wrong_length, TYPE_FLOAT32);
        if (!data) {
            return NULL;
        }
        im = ImagingPoint(self->image, mode, (void *)data);
        free(data);
    } else if (self->image->mode == IMAGING_MODE_I && mode == IMAGING_MODE_L) {
        UINT8 *data;

        /* map from 16-bit subset of 32-bit data to 8-bit */
        /* FIXME: support arbitrary number of entries (requires API change) */
        n = 65536;
        data = getlist(list, n, wrong_length, TYPE_UINT8);
        if (!data) {
            return NULL;
        }
        im = ImagingPoint(self->image, mode, (void *)data);
        free(data);
    } else {
        INT32 *data;
        UINT8 lut[1024];

        if (mode == self->image->mode) {
            bands = self->image->bands;
        } else {
            bands = getbands(mode);
            if (bands < 0) {
                return NULL;
            }
        }

        /* map to integer data */
        n = 256 * bands;
        data = getlist(list, n, wrong_length, TYPE_INT32);
        if (!data) {
            return NULL;
        }

        if (mode == IMAGING_MODE_I) {
            im = ImagingPoint(self->image, mode, (void *)data);
        } else if (mode != self->image->mode && bands > 1) {
            if (bands != 4) {
                memset(lut, 0, sizeof(lut));
            }
            for (i = 0; i < 256; i++) {
                lut[i * 4] = CLIP8(data[i]);
                if (bands == 2) {
                    lut[i * 4 + 3] = CLIP8(data[i + 256]);
                } else {
                    lut[i * 4 + 1] = CLIP8(data[i + 256]);
                    lut[i * 4 + 2] = CLIP8(data[i + 512]);
                    if (bands == 4) {
                        lut[i * 4 + 3] = CLIP8(data[i + 768]);
                    }
                }
            }
            im = ImagingPoint(self->image, mode, (void *)lut);
        } else {
            /* map individual bands */
            for (i = 0; i < n; i++) {
                lut[i] = CLIP8(data[i]);
            }
            im = ImagingPoint(self->image, mode, (void *)lut);
        }
        free(data);
    }

    return PyImagingNew(Py_TYPE(self), im);
}
static PyObject *
_point(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _point_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_point_transform_impl(ImagingObject *self, PyObject *args) {
    double scale = 1.0;
    double offset = 0.0;
    if (!PyArg_ParseTuple(args, "|dd", &scale, &offset)) {
        return NULL;
    }

    return PyImagingNew(
        Py_TYPE(self), ImagingPointTransform(self->image, scale, offset)
    );
}
static PyObject *
_point_transform(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _point_transform_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

// UNDONE -- do we need to have a critical section on data?
static PyObject *
_putdata_impl(ImagingObject *self, PyObject *args) {
    Imaging image;
    // i & n are # pixels, require py_ssize_t. x can be as large as n. y, just because.
    Py_ssize_t n, i, x, y;

    PyObject *data;
    PyObject *seq = NULL;
    PyObject *op;
    double scale = 1.0;
    double offset = 0.0;

    if (!PyArg_ParseTuple(args, "O|dd", &data, &scale, &offset)) {
        return NULL;
    }

    if (!PySequence_Check(data)) {
        PyErr_SetString(PyExc_TypeError, must_be_sequence);
        return NULL;
    }

    image = self->image;

    if (image->pixelsize == 1 && PyBytes_Check(data)) {
        n = PyBytes_GET_SIZE(data);
    } else {
        Py_ssize_t reported = PySequence_Size(data);
        if (reported < 0) {
            return NULL;
        } else if (reported > (Py_ssize_t)image->xsize * (Py_ssize_t)image->ysize) {
            PyErr_SetString(PyExc_TypeError, "too many data entries");
            return NULL;
        }

        seq = PySequence_Fast(data, must_be_sequence);
        if (!seq) {
            return NULL;
        }
        n = PySequence_Fast_GET_SIZE(seq);
    }
    if (n > (Py_ssize_t)image->xsize * (Py_ssize_t)image->ysize) {
        Py_XDECREF(seq);
        PyErr_SetString(PyExc_TypeError, "too many data entries");
        return NULL;
    }

#define set_value_to_item(seq, i)                                       \
    op = PySequence_Fast_GET_ITEM(seq, i);                              \
    if (PySequence_Check(op)) {                                         \
        Py_DECREF(seq);                                                 \
        PyErr_SetString(PyExc_TypeError, "sequence must be flattened"); \
        return NULL;                                                    \
    } else {                                                            \
        value = PyFloat_AsDouble(op);                                   \
        if (value == -1.0 && PyErr_Occurred()) {                        \
            Py_DECREF(seq);                                             \
            return NULL;                                                \
        }                                                               \
    }
    if (image->image8) {
        if (image->pixelsize == 1 && PyBytes_Check(data)) {
            unsigned char *p;
            p = (unsigned char *)PyBytes_AS_STRING(data);
            if (scale == 1.0 && offset == 0.0) {
                /* Plain string data */
                for (i = y = 0; i < n; i += image->xsize, y++) {
                    x = n - i;
                    if (x > (int)image->xsize) {
                        x = image->xsize;
                    }
                    memcpy(image->image8[y], p + i, x);
                }
            } else {
                /* Scaled and clipped string data */
                for (i = x = y = 0; i < n; i++) {
                    image->image8[y][x] = CLIP8((int)(p[i] * scale + offset));
                    if (++x >= (int)image->xsize) {
                        x = 0, y++;
                    }
                }
            }
        } else {
            double value;
            int bigendian = 0;
            if (image->type == IMAGING_TYPE_I16) {
                // I;16*
                bigendian = isImageI16BigEndian(image);
            }
            for (i = x = y = 0; i < n; i++) {
                set_value_to_item(seq, i);
                if (scale != 1.0 || offset != 0.0) {
                    value = value * scale + offset;
                }
                if (image->type == IMAGING_TYPE_I16) {
                    int value_int = CLIP16(round(value));
                    image->image8[y][x * 2 + (bigendian ? 1 : 0)] =
                        (UINT8)(value_int & 0xff);
                    image->image8[y][x * 2 + (bigendian ? 0 : 1)] =
                        (UINT8)(value_int >> 8);
                } else {
                    image->image8[y][x] = (UINT8)CLIP8(value);
                }
                if (++x >= (int)image->xsize) {
                    x = 0, y++;
                }
            }
        }
    } else {
        /* 32-bit images */
        switch (image->type) {
            case IMAGING_TYPE_INT32:
                for (i = x = y = 0; i < n; i++) {
                    double value;
                    set_value_to_item(seq, i);
                    image->image32[y][x] = (INT32)(value * scale + offset);
                    if (++x >= (int)image->xsize) {
                        x = 0, y++;
                    }
                }
                break;
            case IMAGING_TYPE_FLOAT32:
                for (i = x = y = 0; i < n; i++) {
                    double value;
                    set_value_to_item(seq, i);
                    ((FLOAT32 *)image->image32[y])[x] =
                        (FLOAT32)(value * scale + offset);
                    if (++x >= (int)image->xsize) {
                        x = 0, y++;
                    }
                }
                break;
            default:
                for (i = x = y = 0; i < n; i++) {
                    union {
                        char ink[4];
                        INT32 inkint;
                    } u;

                    u.inkint = 0;

                    op = PySequence_Fast_GET_ITEM(seq, i);
                    if (!op || !getink(op, image, u.ink)) {
                        Py_DECREF(seq);
                        return NULL;
                    }
                    /* FIXME: what about scale and offset? */
                    image->image32[y][x] = u.inkint;
                    if (++x >= (int)image->xsize) {
                        x = 0, y++;
                    }
                }
                break;
        }
    }

    Py_XDECREF(seq);

    Py_RETURN_NONE;
}

static PyObject *
_putdata(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _putdata_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_quantize_impl(ImagingObject *self, PyObject *args) {
    int colours = 256;
    int method = IMAGING_QUANTIZE_MEDIANCUT;
    int kmeans = 0;
    if (!PyArg_ParseTuple(args, "|iii", &colours, &method, &kmeans)) {
        return NULL;
    }

    if (!self->image->xsize || !self->image->ysize) {
        /* no content; return an empty image */
        return PyImagingNew(
            Py_TYPE(self),
            ImagingNew(IMAGING_MODE_P, self->image->xsize, self->image->ysize)
        );
    }

    return PyImagingNew(
        Py_TYPE(self), ImagingQuantize(self->image, colours, method, kmeans)
    );
}
static PyObject *
_quantize(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _quantize_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_putpalette_impl(ImagingObject *self, PyObject *args) {
    ImagingShuffler unpack;
    int bits;

    char *palette_mode_name, *rawmode_name;
    UINT8 *palette;
    Py_ssize_t palettesize;
    if (!PyArg_ParseTuple(
            args, "ssy#", &palette_mode_name, &rawmode_name, &palette, &palettesize
        )) {
        return NULL;
    }

    if (self->image->mode != IMAGING_MODE_L && self->image->mode != IMAGING_MODE_LA &&
        self->image->mode != IMAGING_MODE_P && self->image->mode != IMAGING_MODE_PA) {
        PyErr_SetString(PyExc_ValueError, "illegal image mode");
        return NULL;
    }

    const ModeID palette_mode = findModeID(palette_mode_name);
    if (palette_mode == IMAGING_MODE_UNKNOWN) {
        PyErr_SetString(PyExc_ValueError, wrong_mode);
        return NULL;
    }

    const RawModeID rawmode = findRawModeID(rawmode_name);
    if (rawmode == IMAGING_RAWMODE_UNKNOWN) {
        PyErr_SetString(PyExc_ValueError, wrong_raw_mode);
        return NULL;
    }

    // Planar palette rawmodes are not meaningful for palette data.
    if (rawmode == IMAGING_RAWMODE_P_2L || rawmode == IMAGING_RAWMODE_P_4L) {
        PyErr_SetString(PyExc_ValueError, wrong_raw_mode);
        return NULL;
    }

    unpack = ImagingFindUnpacker(palette_mode, rawmode, &bits);
    if (!unpack) {
        PyErr_SetString(PyExc_ValueError, wrong_raw_mode);
        return NULL;
    }

    if (palettesize * 8 / bits > 256) {
        PyErr_SetString(PyExc_ValueError, wrong_palette_size);
        return NULL;
    }

    ImagingPalette new_palette = ImagingPaletteNew(palette_mode);
    if (!new_palette) {
        return NULL;
    }

    ImagingPaletteDelete(self->image->palette);

    self->image->palette = new_palette;

    if (self->image->mode == IMAGING_MODE_LA) {
        self->image->mode = IMAGING_MODE_PA;
    } else if (self->image->mode == IMAGING_MODE_L) {
        self->image->mode = IMAGING_MODE_P;
    } else {
        // The image already has a palette mode so we don't need to change it.
    }

    self->image->palette->size = palettesize * 8 / bits;
    unpack(self->image->palette->palette, palette, self->image->palette->size);

    Py_RETURN_NONE;
}
static PyObject *
_putpalette(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _putpalette_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_putpalettealpha_impl(ImagingObject *self, PyObject *args) {
    int index;
    int alpha = 0;
    if (!PyArg_ParseTuple(args, "i|i", &index, &alpha)) {
        return NULL;
    }

    if (!self->image->palette) {
        PyErr_SetString(PyExc_ValueError, no_palette);
        return NULL;
    }

    if (index < 0 || index >= 256) {
        PyErr_SetString(PyExc_ValueError, outside_palette);
        return NULL;
    }

    self->image->palette->mode = IMAGING_MODE_RGBA;
    self->image->palette->palette[index * 4 + 3] = (UINT8)alpha;

    Py_RETURN_NONE;
}
static PyObject *
_putpalettealpha(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _putpalettealpha_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_putpalettealphas_impl(ImagingObject *self, PyObject *args) {
    int i;
    UINT8 *values;
    Py_ssize_t length;
    if (!PyArg_ParseTuple(args, "y#", &values, &length)) {
        return NULL;
    }

    if (!self->image->palette) {
        PyErr_SetString(PyExc_ValueError, no_palette);
        return NULL;
    }

    if (length > 256) {
        PyErr_SetString(PyExc_ValueError, outside_palette);
        return NULL;
    }

    self->image->palette->mode = IMAGING_MODE_RGBA;
    for (i = 0; i < length; i++) {
        self->image->palette->palette[i * 4 + 3] = (UINT8)values[i];
    }

    Py_RETURN_NONE;
}
static PyObject *
_putpalettealphas(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _putpalettealphas_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_putpixel_impl(ImagingObject *self, PyObject *args) {
    Imaging im;
    char ink[4];

    int x, y;
    PyObject *color;
    if (!PyArg_ParseTuple(args, "(ii)O", &x, &y, &color)) {
        return NULL;
    }

    im = self->image;

    if (x < 0) {
        x = im->xsize + x;
    }
    if (y < 0) {
        y = im->ysize + y;
    }

    if (x < 0 || x >= im->xsize || y < 0 || y >= im->ysize) {
        PyErr_SetString(PyExc_IndexError, outside_image);
        return NULL;
    }

    if (!getink(color, im, ink)) {
        return NULL;
    }

    if (self->access) {
        self->access->put_pixel(im, x, y, ink);
    }

    Py_RETURN_NONE;
}
static PyObject *
_putpixel(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _putpixel_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_rankfilter_impl(ImagingObject *self, PyObject *args) {
    int size, rank;
    if (!PyArg_ParseTuple(args, "ii", &size, &rank)) {
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), ImagingRankFilter(self->image, size, rank));
}
static PyObject *
_rankfilter(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _rankfilter_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_resize_impl(ImagingObject *self, PyObject *args) {
    Imaging imIn;
    Imaging imOut;

    int xsize, ysize;
    int filter = IMAGING_TRANSFORM_NEAREST;
    float box[4] = {0, 0, 0, 0};

    imIn = self->image;
    box[2] = imIn->xsize;
    box[3] = imIn->ysize;

    if (!PyArg_ParseTuple(
            args,
            "(ii)|i(ffff)",
            &xsize,
            &ysize,
            &filter,
            &box[0],
            &box[1],
            &box[2],
            &box[3]
        )) {
        return NULL;
    }

    if (xsize < 1 || ysize < 1) {
        return ImagingError_ValueError("height and width must be > 0");
    }

    if (box[0] < 0 || box[1] < 0) {
        return ImagingError_ValueError("box offset can't be negative");
    }

    if (box[2] > imIn->xsize || box[3] > imIn->ysize) {
        return ImagingError_ValueError("box can't exceed original image size");
    }

    if (box[2] - box[0] < 0 || box[3] - box[1] < 0) {
        return ImagingError_ValueError("box can't be empty");
    }

    // If box's coordinates are int and box size matches requested size
    if (box[0] - (int)box[0] == 0 && box[2] - box[0] == xsize &&
        box[1] - (int)box[1] == 0 && box[3] - box[1] == ysize) {
        imOut = ImagingCrop(imIn, box[0], box[1], box[2], box[3]);
    } else if (filter == IMAGING_TRANSFORM_NEAREST) {
        double a[8];

        memset(a, 0, sizeof a);
        a[0] = (double)(box[2] - box[0]) / xsize;
        a[4] = (double)(box[3] - box[1]) / ysize;
        a[2] = box[0];
        a[5] = box[1];

        imOut = ImagingNewDirty(imIn->mode, xsize, ysize);
        if (!imOut) {
            return NULL;
        }

        if (ImagingTransform(
                imOut, imIn, IMAGING_TRANSFORM_AFFINE, 0, 0, xsize, ysize, a, filter, 1
            )) {
            ImagingDelete(imOut);
            return NULL;
        }
    } else {
        imOut = ImagingResample(imIn, xsize, ysize, filter, box);
    }

    return PyImagingNew(Py_TYPE(self), imOut);
}
static PyObject *
_resize(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _resize_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_reduce_impl(ImagingObject *self, PyObject *args) {
    Imaging imIn;
    Imaging imOut;

    int xscale, yscale;
    int box[4] = {0, 0, 0, 0};

    imIn = self->image;
    box[2] = imIn->xsize;
    box[3] = imIn->ysize;

    if (!PyArg_ParseTuple(
            args, "(ii)|(iiii)", &xscale, &yscale, &box[0], &box[1], &box[2], &box[3]
        )) {
        return NULL;
    }

    if (xscale < 1 || yscale < 1) {
        return ImagingError_ValueError("scale must be > 0");
    }

    if (box[0] < 0 || box[1] < 0) {
        return ImagingError_ValueError("box offset can't be negative");
    }

    if (box[2] > imIn->xsize || box[3] > imIn->ysize) {
        return ImagingError_ValueError("box can't exceed original image size");
    }

    if (box[2] < box[0] || box[3] < box[1]) {
        return ImagingError_ValueError("box can't be empty");
    }

    if (xscale == 1 && yscale == 1) {
        imOut = ImagingCrop(imIn, box[0], box[1], box[2], box[3]);
    } else {
        // Change box format: (left, top, width, height)
        box[2] -= box[0];
        box[3] -= box[1];
        imOut = ImagingReduce(imIn, xscale, yscale, box);
    }

    return PyImagingNew(Py_TYPE(self), imOut);
}

static PyObject *
_reduce(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _reduce_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
im_setalpha_impl(ImagingObject *self, PyObject *args) {
    Imaging im = self->image;
    if (im->mode != IMAGING_MODE_RGB && im->mode != IMAGING_MODE_RGBX) {
        return ImagingError_ModeError("only modes RGB or RGBX supported");
    }
    im->mode = IMAGING_MODE_RGBA;
    im->bands = 4;
    (void)ImagingFillBand(im, 3, 255);

    if (self->access) {
        ImagingAccessDelete(im, self->access);
    }
    self->access = ImagingAccessNew(im);

    Py_RETURN_NONE;
}

/**
 * Convert the given RGB/RGBX image to RGBA in-place.
 *
 * @return None on success, or NULL on failure with Python exception set.
 */
static PyObject *
im_setalpha(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = im_setalpha_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_transform(ImagingObject *self, PyObject *args) {
    static const char *wrong_length = "wrong number of matrix entries";

    Py_ssize_t n;
    double *a;

    ImagingObject *imagep;
    int x0, y0, x1, y1;
    int method;
    PyObject *data;
    int filter = IMAGING_TRANSFORM_NEAREST;
    int fill = 1;
    if (!PyArg_ParseTuple(
            args,
            "(iiii)O!iO|ii",
            &x0,
            &y0,
            &x1,
            &y1,
            Py_TYPE(self),
            &imagep,
            &method,
            &data,
            &filter,
            &fill
        )) {
        return NULL;
    }

    switch (method) {
        case IMAGING_TRANSFORM_AFFINE:
            n = 6;
            break;
        case IMAGING_TRANSFORM_PERSPECTIVE:
            n = 8;
            break;
        case IMAGING_TRANSFORM_QUAD:
            n = 8;
            break;
        default:
            n = -1; /* force error */
    }

    a = getlist(data, n, wrong_length, TYPE_DOUBLE);
    if (!a) {
        return NULL;
    }

    int error;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    error = ImagingTransform(
        self->image, imagep->image, method, x0, y0, x1, y1, a, filter, fill
    );
    Py_END_CRITICAL_SECTION2();

    free(a);

    if (error) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static PyObject *
_transpose_impl(ImagingObject *self, PyObject *args) {
    Imaging imIn;
    Imaging imOut;

    int op;
    if (!PyArg_ParseTuple(args, "i", &op)) {
        return NULL;
    }

    imIn = self->image;

    switch (op) {
        case 0: /* flip left right */
        case 1: /* flip top bottom */
        case 3: /* rotate 180 */
            imOut = ImagingNewDirty(imIn->mode, imIn->xsize, imIn->ysize);
            break;
        case 2: /* rotate 90 */
        case 4: /* rotate 270 */
        case 5: /* transpose */
        case 6: /* transverse */
            imOut = ImagingNewDirty(imIn->mode, imIn->ysize, imIn->xsize);
            break;
        default:
            PyErr_SetString(PyExc_ValueError, "No such transpose operation");
            return NULL;
    }

    if (imOut) {
        switch (op) {
            case 0:
                ImagingFlipLeftRight(imOut, imIn);
                break;
            case 1:
                ImagingFlipTopBottom(imOut, imIn);
                break;
            case 2:
                ImagingRotate90(imOut, imIn);
                break;
            case 3:
                ImagingRotate180(imOut, imIn);
                break;
            case 4:
                ImagingRotate270(imOut, imIn);
                break;
            case 5:
                ImagingTranspose(imOut, imIn);
                break;
            case 6:
                ImagingTransverse(imOut, imIn);
                break;
        }
    }

    return PyImagingNew(Py_TYPE(self), imOut);
}
static PyObject *
_transpose(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _transpose_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_unsharp_mask_impl(ImagingObject *self, PyObject *args) {
    Imaging imIn;
    Imaging imOut;

    float radius;
    int percent, threshold;
    if (!PyArg_ParseTuple(args, "fii", &radius, &percent, &threshold)) {
        return NULL;
    }

    imIn = self->image;
    imOut = ImagingNewDirty(imIn->mode, imIn->xsize, imIn->ysize);
    if (!imOut) {
        return NULL;
    }

    if (!ImagingUnsharpMask(imOut, imIn, radius, percent, threshold)) {
        ImagingDelete(imOut);
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), imOut);
}
static PyObject *
_unsharp_mask(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _unsharp_mask_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_box_blur_impl(ImagingObject *self, PyObject *args) {
    Imaging imIn;
    Imaging imOut;

    float xradius, yradius;
    int n = 1;
    if (!PyArg_ParseTuple(args, "(ff)|i", &xradius, &yradius, &n)) {
        return NULL;
    }

    imIn = self->image;
    imOut = ImagingNewDirty(imIn->mode, imIn->xsize, imIn->ysize);
    if (!imOut) {
        return NULL;
    }

    if (!ImagingBoxBlur(imOut, imIn, xradius, yradius, n)) {
        ImagingDelete(imOut);
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), imOut);
}

static PyObject *
_box_blur(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _box_blur_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

/* -------------------------------------------------------------------- */

static PyObject *
_isblock_impl(ImagingObject *self) {
    return PyBool_FromLong(self->image->block != NULL);
}
static PyObject *
_isblock(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _isblock_impl(self);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getbbox_impl(ImagingObject *self, PyObject *args) {
    int bbox[4];

    int alpha_only = 1;
    if (!PyArg_ParseTuple(args, "|i", &alpha_only)) {
        return NULL;
    }

    if (!ImagingGetBBox(self->image, bbox, alpha_only)) {
        Py_RETURN_NONE;
    }

    return Py_BuildValue("iiii", bbox[0], bbox[1], bbox[2], bbox[3]);
}
static PyObject *
_getbbox(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getbbox_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getcolors_impl(ImagingObject *self, PyObject *args) {
    ImagingColorItem *items;
    int i, colors;
    PyObject *out;

    int maxcolors = 256;
    if (!PyArg_ParseTuple(args, "i:getcolors", &maxcolors)) {
        return NULL;
    }

    items = ImagingGetColors(self->image, maxcolors, &colors);
    if (!items) {
        return NULL;
    }

    if (colors > maxcolors) {
        out = Py_None;
        Py_INCREF(out);
    } else {
        out = PyList_New(colors);
        if (out == NULL) {
            free(items);
            return NULL;
        }
        for (i = 0; i < colors; i++) {
            ImagingColorItem *v = &items[i];
            PyObject *item = Py_BuildValue(
                "iN", v->count, getpixel(self->image, self->access, v->x, v->y)
            );
            if (item == NULL) {
                Py_DECREF(out);
                free(items);
                return NULL;
            }
            PyList_SetItem(out, i, item);
        }
    }

    free(items);

    return out;
}
static PyObject *
_getcolors(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getcolors_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getextrema_impl(ImagingObject *self, PyObject *args) {
    if (self->image->bands > 1) {
        UINT8 mb[2 * 4];
        int bands = self->image->bands;
        int status = ImagingGetExtremaMultiband(self->image, mb);
        PyObject *result = PyTuple_New(bands);
        if (!result) {
            return NULL;
        }
        for (int b = 0; b < bands; b++) {
            // status == 0 for an empty image: report None per band.
            PyObject *item = status ? Py_BuildValue("BB", mb[b * 2], mb[b * 2 + 1])
                                    : Py_NewRef(Py_None);
            if (!item) {
                Py_DECREF(result);
                return NULL;
            }
            PyTuple_SET_ITEM(result, b, item);
        }
        return result;
    }

    union {
        UINT8 u[2];
        INT32 i[2];
        FLOAT32 f[2];
        UINT16 s[2];
    } extrema;
    int status = ImagingGetExtrema(self->image, &extrema);
    if (status < 0) {
        return NULL;
    }

    if (status) {
        switch (self->image->type) {
            case IMAGING_TYPE_UINT8:
                return Py_BuildValue("BB", extrema.u[0], extrema.u[1]);
            case IMAGING_TYPE_INT32:
                return Py_BuildValue("ii", extrema.i[0], extrema.i[1]);
            case IMAGING_TYPE_FLOAT32:
                return Py_BuildValue("dd", extrema.f[0], extrema.f[1]);
            case IMAGING_TYPE_I16:
                return Py_BuildValue("HH", extrema.s[0], extrema.s[1]);
        }
    }

    Py_RETURN_NONE;
}
static PyObject *
_getextrema(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getextrema_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getprojection_impl(ImagingObject *self, PyObject *args) {
    unsigned char *xprofile;
    unsigned char *yprofile;
    PyObject *result;

    /* malloc check ok */
    xprofile = malloc(self->image->xsize);
    yprofile = malloc(self->image->ysize);

    if (xprofile == NULL || yprofile == NULL) {
        free(xprofile);
        free(yprofile);
        return ImagingError_MemoryError();
    }

    ImagingGetProjection(
        self->image, (unsigned char *)xprofile, (unsigned char *)yprofile
    );

    result = Py_BuildValue(
        "y#y#",
        xprofile,
        (Py_ssize_t)self->image->xsize,
        yprofile,
        (Py_ssize_t)self->image->ysize
    );

    free(xprofile);
    free(yprofile);

    return result;
}

/* -------------------------------------------------------------------- */
static PyObject *
_getprojection(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getprojection_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getband_impl(ImagingObject *self, PyObject *args) {
    int band;

    if (!PyArg_ParseTuple(args, "i", &band)) {
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), ImagingGetBand(self->image, band));
}
static PyObject *
_getband(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getband_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_fillband_impl(ImagingObject *self, PyObject *args) {
    int band;
    int color;

    if (!PyArg_ParseTuple(args, "ii", &band, &color)) {
        return NULL;
    }

    if (!ImagingFillBand(self->image, band, color)) {
        return NULL;
    }

    Py_RETURN_NONE;
}
static PyObject *
_fillband(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _fillband_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_putband(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;
    int band;
    if (!PyArg_ParseTuple(args, "O!i", Py_TYPE(self), &imagep, &band)) {
        return NULL;
    }

    Imaging result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = ImagingPutBand(self->image, imagep->image, band);
    Py_END_CRITICAL_SECTION2();

    if (!result) {
        return NULL;
    }

    Py_RETURN_NONE;
}

// UNDONE -- need 4 object lock here.
static PyObject *
_merge(PyObject *self, PyObject *args) {
    PyTypeObject *image_type = get_imaging_state(self)->image_type;
    char *mode_name;
    ImagingObject *band0 = NULL;
    ImagingObject *band1 = NULL;
    ImagingObject *band2 = NULL;
    ImagingObject *band3 = NULL;
    Imaging bands[4] = {NULL, NULL, NULL, NULL};

    if (!PyArg_ParseTuple(
            args,
            "sO!|O!O!O!",
            &mode_name,
            image_type,
            &band0,
            image_type,
            &band1,
            image_type,
            &band2,
            image_type,
            &band3
        )) {
        return NULL;
    }

    const ModeID mode = findModeID(mode_name);

    if (band0) {
        bands[0] = band0->image;
    }
    if (band1) {
        bands[1] = band1->image;
    }
    if (band2) {
        bands[2] = band2->image;
    }
    if (band3) {
        bands[3] = band3->image;
    }

    Imaging imOut = ImagingMerge(mode, bands);
    if (!imOut) {
        return NULL;
    }
    ImagingCopyPalette(imOut, bands[0]);
    return PyImagingNew(image_type, imOut);
}

static PyObject *
_split_impl(ImagingObject *self, PyObject *args) {
    Py_ssize_t i;
    PyObject *list;
    PyObject *imaging_object;
    Imaging bands[4] = {NULL, NULL, NULL, NULL};

    if (ImagingSplit(self->image, bands)) {
        return NULL;
    }

    list = PyTuple_New(self->image->bands);
    if (!list) {
        for (int j = 0; j < self->image->bands; j++) {
            ImagingDelete(bands[j]);
        }
        return NULL;
    }
    for (i = 0; i < self->image->bands; i++) {
        imaging_object = PyImagingNew(Py_TYPE(self), bands[i]);
        if (!imaging_object) {
            /* PyImagingNew consumes its band even on failure. The tuple
               owns all previously wrapped bands. */
            for (Py_ssize_t j = i + 1; j < self->image->bands; j++) {
                ImagingDelete(bands[j]);
            }
            Py_DECREF(list);
            list = NULL;
            break;
        }
        PyTuple_SET_ITEM(list, i, imaging_object);
    }
    return list;
}

/* Channel operations (ImageChops) ------------------------------------ */
static PyObject *
_split(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _split_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_chop_invert_impl(ImagingObject *self, PyObject *args) {
    return PyImagingNew(Py_TYPE(self), ImagingNegative(self->image));
}

static PyObject *
_chop_invert(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _chop_invert_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_chop_lighter(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result =
        PyImagingNew(Py_TYPE(self), ImagingChopLighter(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_darker(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(Py_TYPE(self), ImagingChopDarker(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_difference(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result =
        PyImagingNew(Py_TYPE(self), ImagingChopDifference(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_multiply(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result =
        PyImagingNew(Py_TYPE(self), ImagingChopMultiply(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_screen(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(Py_TYPE(self), ImagingChopScreen(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_add(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;
    float scale;
    int offset;

    scale = 1.0;
    offset = 0;

    if (!PyArg_ParseTuple(args, "O!|fi", Py_TYPE(self), &imagep, &scale, &offset)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(
        Py_TYPE(self), ImagingChopAdd(self->image, imagep->image, scale, offset)
    );
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_subtract(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;
    float scale;
    int offset;

    scale = 1.0;
    offset = 0;

    if (!PyArg_ParseTuple(args, "O!|fi", Py_TYPE(self), &imagep, &scale, &offset)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(
        Py_TYPE(self), ImagingChopSubtract(self->image, imagep->image, scale, offset)
    );
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_and(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(Py_TYPE(self), ImagingChopAnd(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_or(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(Py_TYPE(self), ImagingChopOr(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_xor(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(Py_TYPE(self), ImagingChopXor(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_add_modulo(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result =
        PyImagingNew(Py_TYPE(self), ImagingChopAddModulo(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_subtract_modulo(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(
        Py_TYPE(self), ImagingChopSubtractModulo(self->image, imagep->image)
    );
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_soft_light(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result =
        PyImagingNew(Py_TYPE(self), ImagingChopSoftLight(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_hard_light(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result =
        PyImagingNew(Py_TYPE(self), ImagingChopHardLight(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_chop_overlay(ImagingObject *self, PyObject *args) {
    ImagingObject *imagep;

    if (!PyArg_ParseTuple(args, "O!", Py_TYPE(self), &imagep)) {
        return NULL;
    }

    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, imagep);
    result = PyImagingNew(Py_TYPE(self), ImagingOverlay(self->image, imagep->image));
    Py_END_CRITICAL_SECTION2();
    return result;
}

/* Fonts (ImageDraw and ImageFont) ------------------------------------ */

// UNDONE -- TOCVTOU for the bitmap size? self->bitmap locks?
static PyObject *
_font_new(PyObject *self_, PyObject *args) {
    ImagingFontObject *self;
    int i, y0, y1;
    static const char *wrong_length = "descriptor table has wrong size";

    ImagingObject *imagep;
    unsigned char *glyphdata;
    Py_ssize_t glyphdata_length;
    if (!PyArg_ParseTuple(
            args,
            "O!y#",
            get_imaging_state(self_)->image_type,
            &imagep,
            &glyphdata,
            &glyphdata_length
        )) {
        return NULL;
    }

    if (glyphdata_length != 256 * 20) {
        PyErr_SetString(PyExc_ValueError, wrong_length);
        return NULL;
    }

    self = PIL_alloc(get_imaging_state(self_)->font_type);
    if (self == NULL) {
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION(imagep);

    /* glyph bitmap */
    self->bitmap = imagep->image;

    y0 = y1 = 0;

    /* glyph glyphs */
    for (i = 0; i < 256; i++) {
        self->glyphs[i].dx = S16(B16(glyphdata, 0));
        self->glyphs[i].dy = S16(B16(glyphdata, 2));
        self->glyphs[i].dx0 = S16(B16(glyphdata, 4));
        self->glyphs[i].dy0 = S16(B16(glyphdata, 6));
        self->glyphs[i].dx1 = S16(B16(glyphdata, 8));
        self->glyphs[i].dy1 = S16(B16(glyphdata, 10));
        self->glyphs[i].sx0 = S16(B16(glyphdata, 12));
        self->glyphs[i].sy0 = S16(B16(glyphdata, 14));
        self->glyphs[i].sx1 = S16(B16(glyphdata, 16));
        self->glyphs[i].sy1 = S16(B16(glyphdata, 18));

        // Do not allow glyphs to extend beyond bitmap image
        // Helps prevent DOS by stopping cropped images being larger than the original
        if (self->glyphs[i].sx0 < 0) {
            self->glyphs[i].dx0 -= self->glyphs[i].sx0;
            self->glyphs[i].sx0 = 0;
        }
        if (self->glyphs[i].sy0 < 0) {
            self->glyphs[i].dy0 -= self->glyphs[i].sy0;
            self->glyphs[i].sy0 = 0;
        }
        if (self->glyphs[i].sx1 > self->bitmap->xsize) {
            self->glyphs[i].dx1 -= self->glyphs[i].sx1 - self->bitmap->xsize;
            self->glyphs[i].sx1 = self->bitmap->xsize;
        }
        if (self->glyphs[i].sy1 > self->bitmap->ysize) {
            self->glyphs[i].dy1 -= self->glyphs[i].sy1 - self->bitmap->ysize;
            self->glyphs[i].sy1 = self->bitmap->ysize;
        }

        if (self->glyphs[i].dy0 < y0) {
            y0 = self->glyphs[i].dy0;
        }
        if (self->glyphs[i].dy1 > y1) {
            y1 = self->glyphs[i].dy1;
        }
        glyphdata += 20;
    }

    self->baseline = -y0;
    self->ysize = y1 - y0;

    /* keep a reference to the bitmap object */
    Py_INCREF(imagep);
    self->ref = imagep;

    Py_END_CRITICAL_SECTION();

    return (PyObject *)self;
}

static void
_font_dealloc(ImagingFontObject *self) {
    PyObject_GC_UnTrack(self);
    Py_XDECREF(self->ref);
    PIL_free(self);
}

static inline int
textwidth(ImagingFontObject *self, const unsigned char *text) {
    int xsize;

    for (xsize = 0; *text; text++) {
        int dx = self->glyphs[*text].dx;
        if (dx > 0 && xsize > INT_MAX - dx) {
            PyErr_SetString(PyExc_OverflowError, "Width too large");
            return -1;
        }
        if (dx < 0 && xsize < INT_MIN - dx) {
            PyErr_SetString(PyExc_OverflowError, "Width too small");
            return -1;
        }
        xsize += dx;
    }

    if (xsize < 0) {
        return 0;
    }
    return xsize;
}

/**
 * Convert the given Python string or bytes object to an unsigned char array.
 *
 * @param encoded_string The Python string to convert. Can be a Unicode or bytes object.
 * @param text Pointer to an unsigned char pointer that will be set to the allocated C
 *             string. The caller is responsible for freeing the memory with `free`.
 * @return Void, but a Python exception will be set if an error occurs (e.g., memory
 *         allocation failure). `text` will be NULL in this case.
 */
void
_font_text_asBytes(PyObject *encoded_string, unsigned char **text) {
    PyObject *bytes = NULL;
    Py_ssize_t len = 0;
    char *buffer;

    *text = NULL;

    if (PyUnicode_CheckExact(encoded_string)) {
        bytes = PyUnicode_AsLatin1String(encoded_string);
        if (!bytes) {
            return;
        }
        PyBytes_AsStringAndSize(bytes, &buffer, &len);
    } else if (PyBytes_Check(encoded_string)) {
        PyBytes_AsStringAndSize(encoded_string, &buffer, &len);
    }

    *text = calloc(len + 1, 1);
    if (*text) {
        memcpy(*text, buffer, len);
    } else {
        ImagingError_MemoryError();
    }
    if (bytes) {
        Py_DECREF(bytes);
    }
}

static PyObject *
_font_getmask_impl(ImagingFontObject *self, PyObject *args) {
    Imaging im;
    Imaging bitmap = NULL;
    int x, b;
    int i = 0;
    int status;
    Glyph *glyph;

    PyObject *encoded_string;

    unsigned char *text;
    char *mode;

    if (!PyArg_ParseTuple(args, "O|s:getmask", &encoded_string, &mode)) {
        return NULL;
    }

    _font_text_asBytes(encoded_string, &text);
    if (!text) {
        return NULL;
    }

    int xsize = textwidth(self, text);
    if (xsize == -1) {
        free(text);
        return NULL;
    }
    im = ImagingNew(self->bitmap->mode, xsize, self->ysize);
    if (!im) {
        free(text);
        return ImagingError_MemoryError();
    }

    b = self->baseline;
    for (x = 0; text[i]; i++) {
        glyph = &self->glyphs[text[i]];
        int w = glyph->dx1 - glyph->dx0;
        int h = glyph->dy1 - glyph->dy0;
        if (w != glyph->sx1 - glyph->sx0 || h != glyph->sy1 - glyph->sy0) {
            // Raising an error from ImagingPaste() early
            return ImagingError_Mismatch("box must match image size");
        }
        if (i == 0 || text[i] != text[i - 1]) {
            ImagingDelete(bitmap);
            if (glyph->dx0 + x + w > im->xsize) {
                w = im->xsize - (glyph->dx0 + x);
            }
            if (glyph->dy0 + b + h > im->ysize) {
                h = im->ysize - (glyph->dy0 + b);
            }
            bitmap = ImagingCrop(
                self->bitmap, glyph->sx0, glyph->sy0, glyph->sx0 + w, glyph->sy0 + h
            );
            if (!bitmap) {
                goto failed;
            }
        }
        status = ImagingPaste(
            im,
            bitmap,
            NULL,
            glyph->dx0 + x,
            glyph->dy0 + b,
            glyph->dx0 + x + w,
            glyph->dy0 + b + h
        );
        if (status < 0) {
            goto failed;
        }
        x = x + glyph->dx;
        b = b + glyph->dy;
    }
    ImagingDelete(bitmap);
    free(text);
    return PyImagingNew(Py_TYPE(self->ref), im);

failed:
    ImagingDelete(bitmap);
    free(text);
    ImagingDelete(im);
    Py_RETURN_NONE;
}
static PyObject *
_font_getmask(ImagingFontObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, self->ref);
    result = _font_getmask_impl(self, args);
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_font_getsize_impl(ImagingFontObject *self, PyObject *args) {
    unsigned char *text;
    PyObject *encoded_string;
    PyObject *val;

    if (!PyArg_ParseTuple(args, "O:getsize", &encoded_string)) {
        return NULL;
    }

    _font_text_asBytes(encoded_string, &text);
    if (!text) {
        return NULL;
    }

    int xsize = textwidth(self, text);
    free(text);
    if (xsize == -1) {
        return NULL;
    }
    val = Py_BuildValue("ii", xsize, self->ysize);
    return val;
}

static PyObject *
_font_getsize(ImagingFontObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _font_getsize_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static struct PyMethodDef _font_methods[] = {
    {"getmask", (PyCFunction)_font_getmask, METH_VARARGS},
    {"getsize", (PyCFunction)_font_getsize, METH_VARARGS},
    {NULL, NULL} /* sentinel */
};

/* Graphics (ImageDraw) ----------------------------------------------- */

static PyObject *
_draw_new(PyObject *self_, PyObject *args) {
    ImagingDrawObject *self;

    ImagingObject *imagep;
    int blend = 0;
    if (!PyArg_ParseTuple(
            args, "O!|i", get_imaging_state(self_)->image_type, &imagep, &blend
        )) {
        return NULL;
    }

    self = PIL_alloc(get_imaging_state(self_)->draw_type);
    if (self == NULL) {
        return NULL;
    }

    /* keep a reference to the image object */
    Py_INCREF(imagep);
    self->image = imagep;

    self->ink[0] = self->ink[1] = self->ink[2] = self->ink[3] = 0;

    self->blend = blend;

    return (PyObject *)self;
}

static void
_draw_dealloc(ImagingDrawObject *self) {
    PyObject_GC_UnTrack(self);
    Py_XDECREF(self->image);
    PIL_free(self);
}

static PyObject *
_draw_ink_impl(ImagingDrawObject *self, PyObject *args) {
    INT32 ink = 0;
    PyObject *color;
    if (!PyArg_ParseTuple(args, "O", &color)) {
        return NULL;
    }

    if (!getink(color, self->image->image, (char *)&ink)) {
        return NULL;
    }

    return PyLong_FromLong((int)ink);
}
static PyObject *
_draw_ink(ImagingDrawObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    result = _draw_ink_impl(self, args);
    Py_END_CRITICAL_SECTION2();
    return result;
}

static PyObject *
_draw_arc(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t n;

    PyObject *data;
    int ink;
    int width = 0;
    float start, end;
    if (!PyArg_ParseTuple(args, "Offi|i", &data, &start, &end, &ink, &width)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }
    if (n != 2) {
        PyErr_SetString(PyExc_TypeError, must_be_two_coordinates);
        free(xy);
        return NULL;
    }
    if (xy[2] < xy[0]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_x_coordinate);
        free(xy);
        return NULL;
    }
    if (xy[3] < xy[1]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_y_coordinate);
        free(xy);
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    n = ImagingDrawArc(
        self->image->image,
        (int)xy[0],
        (int)xy[1],
        (int)xy[2],
        (int)xy[3],
        start,
        end,
        &ink,
        width,
        self->blend
    );
    Py_END_CRITICAL_SECTION2();

    free(xy);

    if (n < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static PyObject *
_draw_bitmap_impl(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t n;

    PyObject *data;
    ImagingObject *bitmap;
    int ink;
    if (!PyArg_ParseTuple(args, "OO!i", &data, Py_TYPE(self->image), &bitmap, &ink)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }
    if (n != 1) {
        PyErr_SetString(
            PyExc_TypeError, "coordinate list must contain exactly 1 coordinate"
        );
        free(xy);
        return NULL;
    }

    // self is locked here, we need to lock self->image and bitmap
    ImagingObject *_image = self->image;
    int blend = self->blend;
    // this unlocks self, so we've copied the critical bits to local.
    Py_BEGIN_CRITICAL_SECTION2(_image, bitmap);
    n = ImagingDrawBitmap(
        _image->image, (int)xy[0], (int)xy[1], bitmap->image, &ink, blend
    );
    Py_END_CRITICAL_SECTION2();

    free(xy);

    if (n < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}
static PyObject *
_draw_bitmap(ImagingDrawObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _draw_bitmap_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_draw_chord(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t n;

    PyObject *data;
    int ink, fill;
    int width = 0;
    float start, end;
    if (!PyArg_ParseTuple(args, "Offii|i", &data, &start, &end, &ink, &fill, &width)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }
    if (n != 2) {
        PyErr_SetString(PyExc_TypeError, must_be_two_coordinates);
        free(xy);
        return NULL;
    }
    if (xy[2] < xy[0]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_x_coordinate);
        free(xy);
        return NULL;
    }
    if (xy[3] < xy[1]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_y_coordinate);
        free(xy);
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    n = ImagingDrawChord(
        self->image->image,
        (int)xy[0],
        (int)xy[1],
        (int)xy[2],
        (int)xy[3],
        start,
        end,
        &ink,
        fill,
        width,
        self->blend
    );
    Py_END_CRITICAL_SECTION2();

    free(xy);

    if (n < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static PyObject *
_draw_ellipse(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t n;

    PyObject *data;
    int ink;
    int fill = 0;
    int width = 0;
    if (!PyArg_ParseTuple(args, "Oi|ii", &data, &ink, &fill, &width)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }
    if (n != 2) {
        PyErr_SetString(PyExc_TypeError, must_be_two_coordinates);
        free(xy);
        return NULL;
    }
    if (xy[2] < xy[0]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_x_coordinate);
        free(xy);
        return NULL;
    }
    if (xy[3] < xy[1]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_y_coordinate);
        free(xy);
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    n = ImagingDrawEllipse(
        self->image->image,
        (int)xy[0],
        (int)xy[1],
        (int)xy[2],
        (int)xy[3],
        &ink,
        fill,
        width,
        self->blend
    );
    Py_END_CRITICAL_SECTION2();

    free(xy);

    if (n < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static PyObject *
_draw_lines(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t i, n;

    PyObject *data;
    int ink;
    int width;
    PyObject *dash = NULL;
    if (!PyArg_ParseTuple(args, "Oii|O", &data, &ink, &width, &dash)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    if (width == 1) {
        double *p = NULL;
        int dash_offset = 0;
        for (i = 0; i < n - 1; i++) {
            p = &xy[i + i];
            if (ImagingDrawLine(
                    self->image->image,
                    (int)p[0],
                    (int)p[1],
                    (int)p[2],
                    (int)p[3],
                    &ink,
                    self->blend,
                    dash,
                    &dash_offset
                ) < 0) {
                free(xy);
                return NULL;
            }
        }
        if (p) { /* draw last point */
            ImagingDrawPoint(
                self->image->image, (int)p[2], (int)p[3], &ink, self->blend
            );
        }
    } else {
        for (i = 0; i < n - 1; i++) {
            double *p = &xy[i + i];
            if (ImagingDrawWideLine(
                    self->image->image,
                    (int)p[0],
                    (int)p[1],
                    (int)p[2],
                    (int)p[3],
                    &ink,
                    width,
                    self->blend,
                    NULL
                ) < 0) {
                free(xy);
                return NULL;
            }
        }
    }
    Py_END_CRITICAL_SECTION2();

    free(xy);

    Py_RETURN_NONE;
}

static PyObject *
_draw_points(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t i, n;

    PyObject *data;
    int ink;
    if (!PyArg_ParseTuple(args, "Oi", &data, &ink)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    for (i = 0; i < n; i++) {
        double *p = &xy[i + i];
        if (ImagingDrawPoint(
                self->image->image, (int)p[0], (int)p[1], &ink, self->blend
            ) < 0) {
            free(xy);
            return NULL;
        }
    }
    Py_END_CRITICAL_SECTION2();

    free(xy);

    Py_RETURN_NONE;
}

static PyObject *
_draw_outline(ImagingDrawObject *self, PyObject *args) {
    ImagingOutline outline;

    PyObject *outline_;
    int ink;
    int fill = 0;
    if (!PyArg_ParseTuple(args, "Oi|i", &outline_, &ink, &fill)) {
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION(outline_);
    outline = PyOutline_AsOutline(
        get_imaging_type_state(Py_TYPE(self))->outline_type, outline_
    );
    Py_END_CRITICAL_SECTION();
    if (!outline) {
        PyErr_SetString(PyExc_TypeError, "expected outline object");
        return NULL;
    }

    int result;
    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    result = ImagingDrawOutline(self->image->image, outline, &ink, fill, self->blend);
    Py_END_CRITICAL_SECTION2();
    if (result < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static PyObject *
_draw_pieslice(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t n;

    PyObject *data;
    int ink, fill;
    int width = 0;
    float start, end;
    if (!PyArg_ParseTuple(args, "Offii|i", &data, &start, &end, &ink, &fill, &width)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }
    if (n != 2) {
        PyErr_SetString(PyExc_TypeError, must_be_two_coordinates);
        free(xy);
        return NULL;
    }
    if (xy[2] < xy[0]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_x_coordinate);
        free(xy);
        return NULL;
    }
    if (xy[3] < xy[1]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_y_coordinate);
        free(xy);
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    n = ImagingDrawPieslice(
        self->image->image,
        (int)xy[0],
        (int)xy[1],
        (int)xy[2],
        (int)xy[3],
        start,
        end,
        &ink,
        fill,
        width,
        self->blend
    );
    Py_END_CRITICAL_SECTION2();

    free(xy);

    if (n < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static PyObject *
_draw_polygon(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    int *ixy;
    Py_ssize_t n, i;

    PyObject *data;
    int ink;
    int fill = 0;
    int width = 0;
    ImagingObject *maskp = NULL;
    PyObject *dash = NULL;
    if (!PyArg_ParseTuple(
            args,
            "Oi|iiOO!",
            &data,
            &ink,
            &fill,
            &width,
            &dash,
            Py_TYPE(self->image),
            &maskp
        )) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }
    if (n < 2) {
        PyErr_SetString(
            PyExc_TypeError, "coordinate list must contain at least 2 coordinates"
        );
        free(xy);
        return NULL;
    }

    /* Copy list of vertices to array */
    ixy = (int *)calloc(n, 2 * sizeof(int));
    if (ixy == NULL) {
        free(xy);
        return ImagingError_MemoryError();
    }

    for (i = 0; i < n; i++) {
        ixy[i + i] = (int)xy[i + i];
        ixy[i + i + 1] = (int)xy[i + i + 1];
    }

    free(xy);

    int result;
    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    result = ImagingDrawPolygon(
        self->image->image,
        n,
        ixy,
        &ink,
        fill,
        width,
        self->blend,
        maskp ? maskp->image : NULL,
        dash != Py_None ? dash : NULL
    );
    Py_END_CRITICAL_SECTION2();

    if (result < 0) {
        free(ixy);
        return NULL;
    }

    free(ixy);

    Py_RETURN_NONE;
}

static PyObject *
_draw_rectangle(ImagingDrawObject *self, PyObject *args) {
    double *xy;
    Py_ssize_t n;

    PyObject *data;
    int ink;
    int fill = 0;
    int width = 0;
    PyObject *dash = NULL;
    if (!PyArg_ParseTuple(args, "Oi|iiO", &data, &ink, &fill, &width, &dash)) {
        return NULL;
    }

    n = PyPath_Flatten(get_imaging_type_state(Py_TYPE(self))->path_type, data, &xy);
    if (n < 0) {
        return NULL;
    }
    if (n != 2) {
        PyErr_SetString(PyExc_TypeError, must_be_two_coordinates);
        free(xy);
        return NULL;
    }
    if (xy[2] < xy[0]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_x_coordinate);
        free(xy);
        return NULL;
    }
    if (xy[3] < xy[1]) {
        PyErr_SetString(PyExc_ValueError, incorrectly_ordered_y_coordinate);
        free(xy);
        return NULL;
    }

    Py_BEGIN_CRITICAL_SECTION2(self, self->image);
    n = ImagingDrawRectangle(
        self->image->image,
        (int)xy[0],
        (int)xy[1],
        (int)xy[2],
        (int)xy[3],
        &ink,
        fill,
        width,
        self->blend
    );
    Py_END_CRITICAL_SECTION2();

    free(xy);

    if (n < 0) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static struct PyMethodDef _draw_methods[] = {
    /* Graphics (ImageDraw) */
    {"draw_lines", (PyCFunction)_draw_lines, METH_VARARGS},
    {"draw_outline", (PyCFunction)_draw_outline, METH_VARARGS},
    {"draw_polygon", (PyCFunction)_draw_polygon, METH_VARARGS},
    {"draw_rectangle", (PyCFunction)_draw_rectangle, METH_VARARGS},
    {"draw_points", (PyCFunction)_draw_points, METH_VARARGS},
    {"draw_arc", (PyCFunction)_draw_arc, METH_VARARGS},
    {"draw_bitmap", (PyCFunction)_draw_bitmap, METH_VARARGS},
    {"draw_chord", (PyCFunction)_draw_chord, METH_VARARGS},
    {"draw_ellipse", (PyCFunction)_draw_ellipse, METH_VARARGS},
    {"draw_pieslice", (PyCFunction)_draw_pieslice, METH_VARARGS},
    {"draw_ink", (PyCFunction)_draw_ink, METH_VARARGS},
    {NULL, NULL} /* sentinel */
};

static PyObject *
pixel_access_new_impl(ImagingObject *imagep, PyObject *args) {
    PixelAccessObject *self;

    int readonly = 0;
    if (!PyArg_ParseTuple(args, "|i", &readonly)) {
        return NULL;
    }

    self = PIL_alloc(get_imaging_type_state(Py_TYPE(imagep))->pixel_access_type);
    if (self == NULL) {
        return NULL;
    }

    /* keep a reference to the image object */
    Py_INCREF(imagep);
    self->image = imagep;

    self->readonly = readonly;

    return (PyObject *)self;
}

static PyObject *
pixel_access_new(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = pixel_access_new_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

static void
pixel_access_dealloc(PixelAccessObject *self) {
    PyObject_GC_UnTrack(self);
    Py_XDECREF(self->image);
    PIL_free(self);
}

static PyObject *
pixel_access_getitem_impl(PixelAccessObject *self, PyObject *xy) {
    int x, y;
    if (_getxy(xy, &x, &y)) {
        return NULL;
    }

    return getpixel(self->image->image, self->image->access, x, y);
}

static PyObject *
pixel_access_getitem(PixelAccessObject *self, PyObject *xy) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = pixel_access_getitem_impl(self, xy);
    Py_END_CRITICAL_SECTION();
    return result;
}

static int
pixel_access_setitem(PixelAccessObject *self, PyObject *xy, PyObject *color) {
    Imaging im = self->image->image;
    char ink[4];
    int x, y;

    if (self->readonly) {
        (void)ImagingError_ValueError(readonly);
        return -1;
    }

    if (_getxy(xy, &x, &y)) {
        return -1;
    }

    if (x < 0) {
        x = im->xsize + x;
    }
    if (y < 0) {
        y = im->ysize + y;
    }

    if (x < 0 || x >= im->xsize || y < 0 || y >= im->ysize) {
        PyErr_SetString(PyExc_IndexError, outside_image);
        return -1;
    }

    if (!color) { /* FIXME: raise exception? */
        return 0;
    }

    if (!getink(color, im, ink)) {
        return -1;
    }

    self->image->access->put_pixel(im, x, y, ink);

    return 0;
}

/* -------------------------------------------------------------------- */
/* EFFECTS (experimental)                                               */
/* -------------------------------------------------------------------- */

static PyObject *
_effect_mandelbrot(PyObject *self, PyObject *args) {
    int xsize = 512;
    int ysize = 512;
    double extent[4];
    int quality = 100;

    extent[0] = -3;
    extent[1] = -2.5;
    extent[2] = 2;
    extent[3] = 2.5;

    if (!PyArg_ParseTuple(
            args,
            "|(ii)(dddd)i",
            &xsize,
            &ysize,
            &extent[0],
            &extent[1],
            &extent[2],
            &extent[3],
            &quality
        )) {
        return NULL;
    }

    return PyImagingNew(
        get_imaging_state(self)->image_type,
        ImagingEffectMandelbrot(xsize, ysize, extent, quality)
    );
}
static PyObject *
_effect_noise(PyObject *self, PyObject *args) {
    int xsize, ysize;
    float sigma = 128;
    if (!PyArg_ParseTuple(args, "(ii)|f", &xsize, &ysize, &sigma)) {
        return NULL;
    }

    return PyImagingNew(
        get_imaging_state(self)->image_type, ImagingEffectNoise(xsize, ysize, sigma)
    );
}

static PyObject *
_effect_spread_impl(ImagingObject *self, PyObject *args) {
    int dist;

    if (!PyArg_ParseTuple(args, "i", &dist)) {
        return NULL;
    }

    return PyImagingNew(Py_TYPE(self), ImagingEffectSpread(self->image, dist));
}

static PyObject *
_effect_spread(ImagingObject *self, PyObject *args) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _effect_spread_impl(self, args);
    Py_END_CRITICAL_SECTION();
    return result;
}

/* -------------------------------------------------------------------- */
/* UTILITIES                                                            */
/* -------------------------------------------------------------------- */

static PyObject *
_getcodecstatus(PyObject *self, PyObject *args) {
    int status;
    char *msg;

    if (!PyArg_ParseTuple(args, "i", &status)) {
        return NULL;
    }

    switch (status) {
        case IMAGING_CODEC_OVERRUN:
            msg = "buffer overrun";
            break;
        case IMAGING_CODEC_BROKEN:
            msg = "broken data stream";
            break;
        case IMAGING_CODEC_UNKNOWN:
            msg = "unrecognized data stream contents";
            break;
        case IMAGING_CODEC_CONFIG:
            msg = "codec configuration error";
            break;
        case IMAGING_CODEC_MEMORY:
            msg = "out of memory";
            break;
        default:
            Py_RETURN_NONE;
    }

    return PyUnicode_FromString(msg);
}

/* -------------------------------------------------------------------- */

/* methods */

static struct PyMethodDef methods[] = {

    /* Put commonly used methods first */
    {"getpixel", (PyCFunction)_getpixel, METH_VARARGS},
    {"putpixel", (PyCFunction)_putpixel, METH_VARARGS},

    {"pixel_access", (PyCFunction)pixel_access_new, METH_VARARGS},

    /* Standard processing methods (Image) */
    {"color_lut_3d", (PyCFunction)_color_lut_3d, METH_VARARGS},
    {"convert", (PyCFunction)_convert, METH_VARARGS},
    {"convert_block", (PyCFunction)_convert_block, METH_VARARGS},
    {"convert_matrix", (PyCFunction)_convert_matrix, METH_VARARGS},
    {"convert_transparent", (PyCFunction)_convert_transparent, METH_VARARGS},
    {"copy", (PyCFunction)_copy, METH_VARARGS},
    {"crop", (PyCFunction)_crop, METH_VARARGS},
    {"expand", (PyCFunction)_expand_image, METH_VARARGS},
    {"filter", (PyCFunction)_filter, METH_VARARGS},
    {"histogram", (PyCFunction)_histogram, METH_VARARGS},
    {"entropy", (PyCFunction)_entropy, METH_VARARGS},
    {"modefilter", (PyCFunction)_modefilter, METH_VARARGS},
    {"offset", (PyCFunction)_offset, METH_VARARGS},
    {"paste", (PyCFunction)_paste, METH_VARARGS},
    {"point", (PyCFunction)_point, METH_VARARGS},
    {"point_transform", (PyCFunction)_point_transform, METH_VARARGS},
    {"putdata", (PyCFunction)_putdata, METH_VARARGS},
    {"quantize", (PyCFunction)_quantize, METH_VARARGS},
    {"rankfilter", (PyCFunction)_rankfilter, METH_VARARGS},
    {"resize", (PyCFunction)_resize, METH_VARARGS},
    {"reduce", (PyCFunction)_reduce, METH_VARARGS},
    {"transpose", (PyCFunction)_transpose, METH_VARARGS},
    {"transform", (PyCFunction)_transform, METH_VARARGS},

    {"isblock", (PyCFunction)_isblock, METH_NOARGS},

    {"getbbox", (PyCFunction)_getbbox, METH_VARARGS},
    {"getcolors", (PyCFunction)_getcolors, METH_VARARGS},
    {"getextrema", (PyCFunction)_getextrema, METH_NOARGS},
    {"getprojection", (PyCFunction)_getprojection, METH_NOARGS},

    {"getband", (PyCFunction)_getband, METH_VARARGS},
    {"putband", (PyCFunction)_putband, METH_VARARGS},
    {"split", (PyCFunction)_split, METH_NOARGS},
    {"fillband", (PyCFunction)_fillband, METH_VARARGS},

    {"setalpha", (PyCFunction)im_setalpha, METH_NOARGS},

    {"getpalette", (PyCFunction)_getpalette, METH_VARARGS},
    {"getpalettemode", (PyCFunction)_getpalettemode, METH_NOARGS},
    {"putpalette", (PyCFunction)_putpalette, METH_VARARGS},
    {"putpalettealpha", (PyCFunction)_putpalettealpha, METH_VARARGS},
    {"putpalettealphas", (PyCFunction)_putpalettealphas, METH_VARARGS},

    /* Channel operations (ImageChops) */
    {"chop_invert", (PyCFunction)_chop_invert, METH_NOARGS},
    {"chop_lighter", (PyCFunction)_chop_lighter, METH_VARARGS},
    {"chop_darker", (PyCFunction)_chop_darker, METH_VARARGS},
    {"chop_difference", (PyCFunction)_chop_difference, METH_VARARGS},
    {"chop_multiply", (PyCFunction)_chop_multiply, METH_VARARGS},
    {"chop_screen", (PyCFunction)_chop_screen, METH_VARARGS},
    {"chop_add", (PyCFunction)_chop_add, METH_VARARGS},
    {"chop_subtract", (PyCFunction)_chop_subtract, METH_VARARGS},
    {"chop_add_modulo", (PyCFunction)_chop_add_modulo, METH_VARARGS},
    {"chop_subtract_modulo", (PyCFunction)_chop_subtract_modulo, METH_VARARGS},
    {"chop_and", (PyCFunction)_chop_and, METH_VARARGS},
    {"chop_or", (PyCFunction)_chop_or, METH_VARARGS},
    {"chop_xor", (PyCFunction)_chop_xor, METH_VARARGS},
    {"chop_soft_light", (PyCFunction)_chop_soft_light, METH_VARARGS},
    {"chop_hard_light", (PyCFunction)_chop_hard_light, METH_VARARGS},
    {"chop_overlay", (PyCFunction)_chop_overlay, METH_VARARGS},

    /* Unsharpmask extension */
    {"gaussian_blur", (PyCFunction)_gaussian_blur, METH_VARARGS},
    {"unsharp_mask", (PyCFunction)_unsharp_mask, METH_VARARGS},
    {"box_blur", (PyCFunction)_box_blur, METH_VARARGS},

    /* Special effects */
    {"effect_spread", (PyCFunction)_effect_spread, METH_VARARGS},

    /* arrow */
    {"__arrow_c_schema__", (PyCFunction)ExportArrowSchemaPyCapsule, METH_VARARGS},
    {"__arrow_c_array__", (PyCFunction)ExportArrowArrayPyCapsule, METH_VARARGS},

    {NULL, NULL} /* sentinel */
};

/* attributes */

static PyObject *
_getattr_mode_impl(ImagingObject *self, void *closure) {
    return PyUnicode_FromString(getModeData(self->image->mode)->name);
}
static PyObject *
_getattr_mode(ImagingObject *self, void *closure) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getattr_mode_impl(self, closure);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getattr_size_impl(ImagingObject *self, void *closure) {
    return Py_BuildValue("ii", self->image->xsize, self->image->ysize);
}
static PyObject *
_getattr_size(ImagingObject *self, void *closure) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getattr_size_impl(self, closure);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getattr_bands_impl(ImagingObject *self, void *closure) {
    return PyLong_FromLong(self->image->bands);
}

static PyObject *
_getattr_bands(ImagingObject *self, void *closure) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getattr_bands_impl(self, closure);
    Py_END_CRITICAL_SECTION();
    return result;
}

static void
_ptr_destructor(PyObject *capsule) {
    PyObject *self = (PyObject *)PyCapsule_GetContext(capsule);
    Py_DECREF(self);
}

static PyObject *
_getattr_ptr_impl(ImagingObject *self, void *closure) {
    PyObject *capsule = PyCapsule_New(self->image, IMAGING_MAGIC, _ptr_destructor);
    if (!capsule) {
        return NULL;
    }
    Py_INCREF(self);
    PyCapsule_SetContext(capsule, self);
    return capsule;
}
static PyObject *
_getattr_ptr(ImagingObject *self, void *closure) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getattr_ptr_impl(self, closure);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
_getattr_readonly_impl(ImagingObject *self, void *closure) {
    return PyLong_FromLong(self->image->read_only);
}
static PyObject *
_getattr_readonly(ImagingObject *self, void *closure) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = _getattr_readonly_impl(self, closure);
    Py_END_CRITICAL_SECTION();
    return result;
}

static struct PyGetSetDef getsetters[] = {
    {"mode", (getter)_getattr_mode},
    {"size", (getter)_getattr_size},
    {"bands", (getter)_getattr_bands},
    {"ptr", (getter)_getattr_ptr},
    {"readonly", (getter)_getattr_readonly},
    {NULL}
};

/* basic sequence semantics */

static Py_ssize_t
image_length_impl(ImagingObject *self) {
    Imaging im = self->image;

    return (Py_ssize_t)im->xsize * im->ysize;
}

static Py_ssize_t
image_length(ImagingObject *self) {
    Py_ssize_t result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = image_length_impl(self);
    Py_END_CRITICAL_SECTION();
    return result;
}

static PyObject *
image_item_impl(ImagingObject *self, Py_ssize_t i) {
    int x, y;
    Imaging im = self->image;

    if (im->xsize > 0) {
        x = i % im->xsize;
        y = i / im->xsize;
    } else {
        x = y = 0; /* leave it to getpixel to raise an exception */
    }

    return getpixel(im, self->access, x, y);
}

static PyObject *
image_item(ImagingObject *self, Py_ssize_t i) {
    PyObject *result;
    Py_BEGIN_CRITICAL_SECTION(self);
    result = image_item_impl(self, i);
    Py_END_CRITICAL_SECTION();
    return result;
}

/**
 * Compare two pixel arrays in the given mode for equality.
 *
 * @param mode The mode of the pixel arrays.
 * @param ysize The number of rows in the pixel arrays.
 * @param linesize The number of bytes in each row of the pixel arrays.
 * @param pixels_a Pointer to the first array of pixel row arrays.
 * @param pixels_b Pointer to the second array of pixel row arrays.
 * @return 0 if the pixel arrays are equal, 1 if they are not equal.
 */
static int
_compare_pixels(
    const ModeID mode,
    const int ysize,
    const int linesize,
    const char *const *pixels_a,
    const char *const *pixels_b,
    const UINT32 mask
) {
    if (ysize == 0 || linesize == 0) {
        // Pixel arrays without size are always equal
        return 0;
    }

    if (mode == IMAGING_MODE_1) {
        // 1 mode pixels are either empty (0) or not (1-255),
        // so compare the truthiness of each value
        for (int y = 0; y < ysize; y++) {
            const UINT8 *line_a = (const UINT8 *)pixels_a[y];
            const UINT8 *line_b = (const UINT8 *)pixels_b[y];
            // Check the first pixel separately; if it's different,
            // we don't need to enter the loop at all.
            if ((line_a[0] == 0) != (line_b[0] == 0)) {
                return 1;
            }
            // Autovectorizable (see the masked loop below)
            UINT8 diff = 0;
            for (int x = 0; x < linesize; x++) {
                diff |= (line_a[x] == 0) ^ (line_b[x] == 0);
            }
            if (diff) {
                return 1;
            }
        }
        return 0;
    }

    if (mask == 0xffffffff) {
        // We aren't masking anything
        for (int y = 0; y < ysize; y++) {
            if (memcmp(pixels_a[y], pixels_b[y], linesize)) {
                return 1;
            }
        }
    } else {
        // All modes where we use a mask store four bytes per pixel.
        const int xsize = linesize / 4;
        for (int y = 0; y < ysize; y++) {
            const UINT32 *line_a = (const UINT32 *)pixels_a[y];
            const UINT32 *line_b = (const UINT32 *)pixels_b[y];
            // Check the first pixel separately; if it's different,
            // we don't need to enter the loop at all.
            if ((line_a[0] ^ line_b[0]) & mask) {
                return 1;
            }
            // Autovectorizable form: compute one row at a time,
            // and OR together all the differences in that row,
            // then see if we saw any differences at all.
            // This loop will not bail out in the middle of a row (the common case of
            // "entirely different images, same size and mode"
            // will have been taken care of above in the first-pixel check),
            // but regardless, it measures to be faster on modern CPUs.
            UINT32 diff = 0;
            for (int x = 0; x < xsize; x++) {
                diff |= (line_a[x] ^ line_b[x]) & mask;
            }
            if (diff) {
                return 1;
            }
        }
    }
    return 0;
}

/**
 * Compare two palettes for equality.
 *
 * @param a Pointer to the first palette. May be NULL.
 * @param b Pointer to the second palette. May be NULL.
 * @return 0 if the palettes are equal, 1 if they are not equal.
 */
static int
_compare_palette(const ImagingPalette a, const ImagingPalette b) {
    if (a == NULL && b == NULL) {
        return 0;
    }
    if (a == NULL || b == NULL || a->size != b->size || a->mode != b->mode) {
        return 1;
    }

    const char *a_data = (const char *)a->palette;
    const char *b_data = (const char *)b->palette;
    return _compare_pixels(a->mode, 1, a->size * 4, &a_data, &b_data, 0xffffffff);
}

static PyObject *
image_richcompare(PyObject *self, PyObject *other, int op) {
    if (op != Py_EQ && op != Py_NE) {
        Py_RETURN_NOTIMPLEMENTED;
    }

    if (!Py_IS_TYPE(other, Py_TYPE(self))) {
        Py_RETURN_NOTIMPLEMENTED;
    }

    const Imaging a = ((ImagingObject *)self)->image;
    const Imaging b = ((ImagingObject *)other)->image;

    if (a == NULL || b == NULL) {
        Py_RETURN_NOTIMPLEMENTED;
    }

    if (a->mode != b->mode || a->xsize != b->xsize || a->ysize != b->ysize ||
        _compare_palette(a->palette, b->palette) != 0) {
        return op == Py_EQ ? Py_False : Py_True;
    }

    // All of the modes with padding bytes use four bytes for their pixels
    UINT32 mask = 0xffffffff;
    if (a->bands == 3) {
        // Three channels in four bytes, so ignore the last byte
#ifdef WORDS_BIGENDIAN
        mask = 0xffffff00;
#else
        mask = 0x00ffffff;
#endif
    } else if (a->bands == 2) {
        // Two channels in four bytes, so ignore the middle two bytes
        mask = 0xff0000ff;
    }

    const int equal = _compare_pixels(
                          a->mode,
                          a->ysize,
                          a->linesize,
                          (const char *const *)a->image,
                          (const char *const *)b->image,
                          mask
                      ) == 0;
    return PyBool_FromLong(op == Py_EQ ? equal : !equal);
}

/* type description */

static int
ImagingCore_traverse(ImagingObject *self, visitproc visit, void *arg) {
    Py_VISIT(Py_TYPE(self));
    return PyImaging_VisitBuffer(self->image, visit, arg);
}

static PyType_Slot ImagingCore_slots[] = {
    {Py_tp_dealloc, _dealloc},
    {Py_tp_traverse, ImagingCore_traverse},
    {Py_tp_richcompare, image_richcompare},
    {Py_tp_methods, methods},
    {Py_tp_getset, getsetters},
    {Py_sq_length, image_length},
    {Py_sq_item, image_item},
    {0, NULL}
};

static PyType_Spec ImagingCore_spec = {
    .name = "PIL._imaging.ImagingCore",
    .basicsize = sizeof(ImagingObject),
    .flags = PIL_TYPE_FLAGS,
    .slots = ImagingCore_slots,
};

static int
ImagingFont_traverse(ImagingFontObject *self, visitproc visit, void *arg) {
    Py_VISIT(Py_TYPE(self));
    Py_VISIT(self->ref);
    return 0;
}

static PyType_Slot ImagingFont_slots[] = {
    {Py_tp_dealloc, _font_dealloc},
    {Py_tp_traverse, ImagingFont_traverse},
    {Py_tp_methods, _font_methods},
    {0, NULL}
};

static PyType_Spec ImagingFont_spec = {
    .name = "PIL._imaging.ImagingFont",
    .basicsize = sizeof(ImagingFontObject),
    .flags = PIL_TYPE_FLAGS,
    .slots = ImagingFont_slots,
};

static int
ImagingDraw_traverse(ImagingDrawObject *self, visitproc visit, void *arg) {
    Py_VISIT(Py_TYPE(self));
    Py_VISIT(self->image);
    return 0;
}

static PyType_Slot ImagingDraw_slots[] = {
    {Py_tp_dealloc, _draw_dealloc},
    {Py_tp_traverse, ImagingDraw_traverse},
    {Py_tp_methods, _draw_methods},
    {0, NULL}
};

static PyType_Spec ImagingDraw_spec = {
    .name = "PIL._imaging.ImagingDraw",
    .basicsize = sizeof(ImagingDrawObject),
    .flags = PIL_TYPE_FLAGS,
    .slots = ImagingDraw_slots,
};

static int
PixelAccess_traverse(PixelAccessObject *self, visitproc visit, void *arg) {
    Py_VISIT(Py_TYPE(self));
    Py_VISIT(self->image);
    return 0;
}

static PyType_Slot PixelAccess_slots[] = {
    {Py_tp_dealloc, pixel_access_dealloc},
    {Py_tp_traverse, PixelAccess_traverse},
    {Py_mp_subscript, pixel_access_getitem},
    {Py_mp_ass_subscript, pixel_access_setitem},
    {0, NULL}
};

static PyType_Spec PixelAccess_spec = {
    .name = "PIL._imaging.PixelAccess",
    .basicsize = sizeof(PixelAccessObject),
    .flags = PIL_TYPE_FLAGS,
    .slots = PixelAccess_slots,
};

/* -------------------------------------------------------------------- */

static PyObject *
_get_stats(PyObject *self, PyObject *args) {
    if (!PyArg_ParseTuple(args, ":get_stats")) {
        return NULL;
    }

    /* Take a snapshot before allocating Python objects, which can run GC. */
    ImagingMemoryArena arena = &ImagingDefaultArena;
    SHARED_MUTEX_LOCK(&arena->mutex);
    int new_count = arena->stats_new_count;
    int allocated = arena->stats_allocated_blocks;
    int reused = arena->stats_reused_blocks;
    int reallocated = arena->stats_reallocated_blocks;
    int freed = arena->stats_freed_blocks;
    int cached = arena->blocks_cached;
    SHARED_MUTEX_UNLOCK(&arena->mutex);
    return Py_BuildValue(
        "{si,si,si,si,si,si}",
        "new_count",
        new_count,
        "allocated_blocks",
        allocated,
        "reused_blocks",
        reused,
        "reallocated_blocks",
        reallocated,
        "freed_blocks",
        freed,
        "blocks_cached",
        cached
    );
}

static PyObject *
_reset_stats(PyObject *self, PyObject *args) {
    if (!PyArg_ParseTuple(args, ":reset_stats")) {
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    ImagingMemoryArena arena = &ImagingDefaultArena;
    arena->stats_new_count = 0;
    arena->stats_allocated_blocks = 0;
    arena->stats_reused_blocks = 0;
    arena->stats_reallocated_blocks = 0;
    arena->stats_freed_blocks = 0;
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);

    Py_RETURN_NONE;
}

static PyObject *
_get_alignment(PyObject *self, PyObject *args) {
    if (!PyArg_ParseTuple(args, ":get_alignment")) {
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    int alignment = ImagingDefaultArena.alignment;
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);
    return PyLong_FromLong(alignment);
}

static PyObject *
_get_block_size(PyObject *self, PyObject *args) {
    if (!PyArg_ParseTuple(args, ":get_block_size")) {
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    int block_size = ImagingDefaultArena.block_size;
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);
    return PyLong_FromLong(block_size);
}

static PyObject *
_get_blocks_max(PyObject *self, PyObject *args) {
    if (!PyArg_ParseTuple(args, ":get_blocks_max")) {
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    int blocks_max = ImagingDefaultArena.blocks_max;
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);
    return PyLong_FromLong(blocks_max);
}

static PyObject *
_set_alignment(PyObject *self, PyObject *args) {
    int alignment;
    if (!PyArg_ParseTuple(args, "i:set_alignment", &alignment)) {
        return NULL;
    }

    if (alignment < 1 || alignment > 128) {
        PyErr_SetString(PyExc_ValueError, "alignment should be from 1 to 128");
        return NULL;
    }
    /* Is power of two */
    if (alignment & (alignment - 1)) {
        PyErr_SetString(PyExc_ValueError, "alignment should be power of two");
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    ImagingDefaultArena.alignment = alignment;
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);

    Py_RETURN_NONE;
}

static PyObject *
_set_block_size(PyObject *self, PyObject *args) {
    int block_size;
    if (!PyArg_ParseTuple(args, "i:set_block_size", &block_size)) {
        return NULL;
    }

    if (block_size <= 0) {
        PyErr_SetString(PyExc_ValueError, "block_size should be greater than 0");
        return NULL;
    }

    if (block_size & 0xfff) {
        PyErr_SetString(PyExc_ValueError, "block_size should be multiple of 4096");
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    ImagingDefaultArena.block_size = block_size;
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);

    Py_RETURN_NONE;
}

static PyObject *
_set_blocks_max(PyObject *self, PyObject *args) {
    int blocks_max;
    if (!PyArg_ParseTuple(args, "i:set_blocks_max", &blocks_max)) {
        return NULL;
    }

    if (blocks_max < 0) {
        PyErr_SetString(PyExc_ValueError, "blocks_max should be greater than 0");
        return NULL;
    }

    if ((unsigned long)blocks_max >
        SIZE_MAX / sizeof(ImagingDefaultArena.blocks_pool[0])) {
        PyErr_SetString(PyExc_ValueError, "blocks_max is too large");
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    int status = ImagingMemorySetBlocksMax(&ImagingDefaultArena, blocks_max);
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);
    if (!status) {
        return ImagingError_MemoryError();
    }

    Py_RETURN_NONE;
}

static PyObject *
_set_use_block_allocator(PyObject *self, PyObject *args) {
    int use_block_allocator;
    if (!PyArg_ParseTuple(args, "i:set_use_block_allocator", &use_block_allocator)) {
        return NULL;
    }
    ImagingMemorySetBlockAllocator(&ImagingDefaultArena, use_block_allocator);
    Py_RETURN_NONE;
}

static PyObject *
_get_use_block_allocator(PyObject *self, PyObject *args) {
    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    int use_block_allocator = ImagingDefaultArena.use_block_allocator;
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);
    return PyLong_FromLong(use_block_allocator);
}

static PyObject *
_clear_cache(PyObject *self, PyObject *args) {
    int i = 0;

    if (!PyArg_ParseTuple(args, "|i:clear_cache", &i)) {
        return NULL;
    }

    SHARED_MUTEX_LOCK(&ImagingDefaultArena.mutex);
    ImagingMemoryClearCache(&ImagingDefaultArena, i);
    SHARED_MUTEX_UNLOCK(&ImagingDefaultArena.mutex);

    Py_RETURN_NONE;
}

/* -------------------------------------------------------------------- */

/* FIXME: this is something of a mess.  Should replace this with
   pluggable codecs, but not before PIL 1.2 */

/* Decoders (in decode.c) */
extern PyObject *
PyImaging_BcnDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_BitDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_FliDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_GifDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_HexDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_JpegDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_Jpeg2KDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_LibTiffDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_PackbitsDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_PcdDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_PcxDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_RawDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_SgiRleDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_SunRleDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_TgaRleDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_XbmDecoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_ZipDecoderNew(PyObject *self, PyObject *args);

/* Encoders (in encode.c) */
extern PyObject *
PyImaging_BcnEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_EpsEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_GifEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_JpegEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_Jpeg2KEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_PcxEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_RawEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_TgaRleEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_XbmEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_ZipEncoderNew(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_LibTiffEncoderNew(PyObject *self, PyObject *args);

/* Display support etc (in display.c) */
#ifdef _WIN32
extern PyObject *
PyImaging_CreateWindowWin32(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_DisplayWin32(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_DisplayModeWin32(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_GrabScreenWin32(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_GrabClipboardWin32(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_EventLoopWin32(PyObject *self, PyObject *args);
extern PyObject *
PyImaging_DrawWmf(PyObject *self, PyObject *args);
#endif
#ifdef HAVE_XCB
extern PyObject *
PyImaging_GrabScreenX11(PyObject *self, PyObject *args);
#endif

/* Experimental path stuff (in path.c) */
extern PyObject *
PyPath_Create(PyObject *self, PyObject *args);

/* Experimental outline stuff (in outline.c) */
extern PyObject *
PyOutline_Create(PyObject *self, PyObject *args);

extern PyObject *
PyImaging_MapBuffer(PyObject *self, PyObject *args);

static PyMethodDef functions[] = {

    /* Object factories */
    {"alpha_composite", (PyCFunction)_alpha_composite, METH_VARARGS},
    {"blend", (PyCFunction)_blend, METH_VARARGS},
    {"fill", (PyCFunction)_fill, METH_VARARGS},
    {"new", (PyCFunction)_new, METH_VARARGS},
    {"new_arrow", (PyCFunction)_new_arrow, METH_VARARGS},
    {"merge", (PyCFunction)_merge, METH_VARARGS},

    /* Codecs */
    {"bcn_decoder", (PyCFunction)PyImaging_BcnDecoderNew, METH_VARARGS},
    {"bcn_encoder", (PyCFunction)PyImaging_BcnEncoderNew, METH_VARARGS},
    {"bit_decoder", (PyCFunction)PyImaging_BitDecoderNew, METH_VARARGS},
    {"eps_encoder", (PyCFunction)PyImaging_EpsEncoderNew, METH_VARARGS},
    {"fli_decoder", (PyCFunction)PyImaging_FliDecoderNew, METH_VARARGS},
    {"gif_decoder", (PyCFunction)PyImaging_GifDecoderNew, METH_VARARGS},
    {"gif_encoder", (PyCFunction)PyImaging_GifEncoderNew, METH_VARARGS},
    {"hex_decoder", (PyCFunction)PyImaging_HexDecoderNew, METH_VARARGS},
    {"hex_encoder", (PyCFunction)PyImaging_EpsEncoderNew, METH_VARARGS}, /* EPS=HEX! */
#ifdef HAVE_LIBJPEG
    {"jpeg_decoder", (PyCFunction)PyImaging_JpegDecoderNew, METH_VARARGS},
    {"jpeg_encoder", (PyCFunction)PyImaging_JpegEncoderNew, METH_VARARGS},
#endif
#ifdef HAVE_OPENJPEG
    {"jpeg2k_decoder", (PyCFunction)PyImaging_Jpeg2KDecoderNew, METH_VARARGS},
    {"jpeg2k_encoder", (PyCFunction)PyImaging_Jpeg2KEncoderNew, METH_VARARGS},
#endif
#ifdef HAVE_LIBTIFF
    {"libtiff_decoder", (PyCFunction)PyImaging_LibTiffDecoderNew, METH_VARARGS},
    {"libtiff_encoder", (PyCFunction)PyImaging_LibTiffEncoderNew, METH_VARARGS},
#endif
    {"packbits_decoder", (PyCFunction)PyImaging_PackbitsDecoderNew, METH_VARARGS},
    {"pcd_decoder", (PyCFunction)PyImaging_PcdDecoderNew, METH_VARARGS},
    {"pcx_decoder", (PyCFunction)PyImaging_PcxDecoderNew, METH_VARARGS},
    {"pcx_encoder", (PyCFunction)PyImaging_PcxEncoderNew, METH_VARARGS},
    {"raw_decoder", (PyCFunction)PyImaging_RawDecoderNew, METH_VARARGS},
    {"raw_encoder", (PyCFunction)PyImaging_RawEncoderNew, METH_VARARGS},
    {"sgi_rle_decoder", (PyCFunction)PyImaging_SgiRleDecoderNew, METH_VARARGS},
    {"sun_rle_decoder", (PyCFunction)PyImaging_SunRleDecoderNew, METH_VARARGS},
    {"tga_rle_decoder", (PyCFunction)PyImaging_TgaRleDecoderNew, METH_VARARGS},
    {"tga_rle_encoder", (PyCFunction)PyImaging_TgaRleEncoderNew, METH_VARARGS},
    {"xbm_decoder", (PyCFunction)PyImaging_XbmDecoderNew, METH_VARARGS},
    {"xbm_encoder", (PyCFunction)PyImaging_XbmEncoderNew, METH_VARARGS},
#ifdef HAVE_LIBZ
    {"zip_decoder", (PyCFunction)PyImaging_ZipDecoderNew, METH_VARARGS},
    {"zip_encoder", (PyCFunction)PyImaging_ZipEncoderNew, METH_VARARGS},
#endif

    /* Memory mapping */
    {"map_buffer", (PyCFunction)PyImaging_MapBuffer, METH_VARARGS},

#ifdef _WIN32
    /* Display support */
    {"display", (PyCFunction)PyImaging_DisplayWin32, METH_VARARGS},
    {"display_mode", (PyCFunction)PyImaging_DisplayModeWin32, METH_VARARGS},
    {"grabscreen_win32", (PyCFunction)PyImaging_GrabScreenWin32, METH_VARARGS},
    {"grabclipboard_win32", (PyCFunction)PyImaging_GrabClipboardWin32, METH_VARARGS},
    {"createwindow", (PyCFunction)PyImaging_CreateWindowWin32, METH_VARARGS},
    {"eventloop", (PyCFunction)PyImaging_EventLoopWin32, METH_VARARGS},
    {"drawwmf", (PyCFunction)PyImaging_DrawWmf, METH_VARARGS},
#endif
#ifdef HAVE_XCB
    {"grabscreen_x11", (PyCFunction)PyImaging_GrabScreenX11, METH_VARARGS},
#endif

    /* Utilities */
    {"getcodecstatus", (PyCFunction)_getcodecstatus, METH_VARARGS},

    /* Special effects (experimental) */
    {"effect_mandelbrot", (PyCFunction)_effect_mandelbrot, METH_VARARGS},
    {"effect_noise", (PyCFunction)_effect_noise, METH_VARARGS},
    {"linear_gradient", (PyCFunction)_linear_gradient, METH_VARARGS},
    {"radial_gradient", (PyCFunction)_radial_gradient, METH_VARARGS},

    /* Drawing support stuff */
    {"font", (PyCFunction)_font_new, METH_VARARGS},
    {"draw", (PyCFunction)_draw_new, METH_VARARGS},

    /* Experimental path stuff */
    {"path", (PyCFunction)PyPath_Create, METH_VARARGS},

    /* Experimental arrow graphics stuff */
    {"outline", (PyCFunction)PyOutline_Create, METH_VARARGS},

    /* Resource management */
    {"get_stats", (PyCFunction)_get_stats, METH_VARARGS},
    {"reset_stats", (PyCFunction)_reset_stats, METH_VARARGS},
    {"get_alignment", (PyCFunction)_get_alignment, METH_VARARGS},
    {"get_block_size", (PyCFunction)_get_block_size, METH_VARARGS},
    {"get_blocks_max", (PyCFunction)_get_blocks_max, METH_VARARGS},
    {"get_use_block_allocator", (PyCFunction)_get_use_block_allocator, METH_VARARGS},
    {"set_alignment", (PyCFunction)_set_alignment, METH_VARARGS},
    {"set_block_size", (PyCFunction)_set_block_size, METH_VARARGS},
    {"set_blocks_max", (PyCFunction)_set_blocks_max, METH_VARARGS},
    {"set_use_block_allocator", (PyCFunction)_set_use_block_allocator, METH_VARARGS},
    {"clear_cache", (PyCFunction)_clear_cache, METH_VARARGS},

    {NULL, NULL} /* sentinel */
};

static int
module_traverse(PyObject *module, visitproc visit, void *arg) {
    ImagingState *state = get_imaging_state(module);
    Py_VISIT(state->image_type);
    Py_VISIT(state->font_type);
    Py_VISIT(state->draw_type);
    Py_VISIT(state->pixel_access_type);
    Py_VISIT(state->encoder_type);
    Py_VISIT(state->decoder_type);
    Py_VISIT(state->path_type);
    Py_VISIT(state->outline_type);
#ifdef _WIN32
    Py_VISIT(state->display_type);
#endif
    return 0;
}

static int
module_clear(PyObject *module) {
    ImagingState *state = get_imaging_state(module);
    Py_CLEAR(state->image_type);
    Py_CLEAR(state->font_type);
    Py_CLEAR(state->draw_type);
    Py_CLEAR(state->pixel_access_type);
    Py_CLEAR(state->encoder_type);
    Py_CLEAR(state->decoder_type);
    Py_CLEAR(state->path_type);
    Py_CLEAR(state->outline_type);
#ifdef _WIN32
    Py_CLEAR(state->display_type);
#endif
    return 0;
}

static void
module_free(void *module) {
    module_clear((PyObject *)module);
}

static int
setup_module(PyObject *m) {
    PyObject *d = PyModule_GetDict(m);
    const char *version = (char *)PILLOW_VERSION;

    ImagingState *state = get_imaging_state(m);
    if (PIL_create_type(m, &state->image_type, &ImagingCore_spec) < 0) {
        return -1;
    }
    if (PIL_create_type(m, &state->font_type, &ImagingFont_spec) < 0) {
        return -1;
    }
    if (PIL_create_type(m, &state->draw_type, &ImagingDraw_spec) < 0) {
        return -1;
    }
    if (PIL_create_type(m, &state->pixel_access_type, &PixelAccess_spec) < 0) {
        return -1;
    }
    if (PIL_create_type(m, &state->encoder_type, &ImagingEncoder_spec) < 0) {
        return -1;
    }
    if (PIL_create_type(m, &state->decoder_type, &ImagingDecoder_spec) < 0) {
        return -1;
    }
    if (PIL_create_type(m, &state->path_type, &Path_spec) < 0) {
        return -1;
    }
    if (PIL_create_type(m, &state->outline_type, &Outline_spec) < 0) {
        return -1;
    }
#ifdef _WIN32
    if (PIL_create_type(m, &state->display_type, &ImagingDisplay_spec) < 0) {
        return -1;
    }
#endif

#ifdef HAVE_LIBJPEG
    {
        extern int ImagingJpegVersion(void);
        int version_number = ImagingJpegVersion();
        PyObject *v =
            PyUnicode_FromFormat("%d.%d", version_number / 10, version_number % 10);
        if (!v) {
            return -1;
        }
        PyDict_SetItemString(d, "jpeglib_version", v);
        Py_DECREF(v);
    }
#endif

#ifdef HAVE_OPENJPEG
    {
        extern const char *ImagingJpeg2KVersion(void);
        PyObject *v = PyUnicode_FromString(ImagingJpeg2KVersion());
        if (!v) {
            return -1;
        }
        PyDict_SetItemString(d, "jp2klib_version", v);
        Py_DECREF(v);
    }
#endif

    PyObject *have_libjpegturbo;
#ifdef LIBJPEG_TURBO_VERSION
    have_libjpegturbo = Py_True;
    {
#define tostr1(a) #a
#define tostr(a) tostr1(a)
        PyObject *v = PyUnicode_FromString(tostr(LIBJPEG_TURBO_VERSION));
        if (!v) {
            return -1;
        }
        PyDict_SetItemString(d, "libjpeg_turbo_version", v);
        Py_DECREF(v);
#undef tostr
#undef tostr1
    }
#else
    have_libjpegturbo = Py_False;
#endif
    if (PyModule_AddObjectRef(m, "HAVE_LIBJPEGTURBO", have_libjpegturbo) < 0) {
        return -1;
    }

    PyObject *have_mozjpeg;
#ifdef JPEG_C_PARAM_SUPPORTED
    have_mozjpeg = Py_True;
#else
    have_mozjpeg = Py_False;
#endif
    if (PyModule_AddObjectRef(m, "HAVE_MOZJPEG", have_mozjpeg) < 0) {
        return -1;
    }

    PyObject *have_libimagequant;
#ifdef HAVE_LIBIMAGEQUANT
    have_libimagequant = Py_True;
    {
        extern int ImagingImageQuantVersion(void);
        int version_number = ImagingImageQuantVersion();
        PyObject *v = PyUnicode_FromFormat(
            "%d.%d.%d",
            version_number / 10000,
            (version_number / 100) % 100,
            version_number % 100
        );
        if (!v) {
            return -1;
        }
        PyDict_SetItemString(d, "imagequant_version", v);
        Py_DECREF(v);
    }
#else
    have_libimagequant = Py_False;
#endif
    if (PyModule_AddObjectRef(m, "HAVE_LIBIMAGEQUANT", have_libimagequant) < 0) {
        return -1;
    }

#ifdef HAVE_LIBZ
    /* zip encoding strategies */
    PyModule_AddIntConstant(m, "DEFAULT_STRATEGY", Z_DEFAULT_STRATEGY);
    PyModule_AddIntConstant(m, "FILTERED", Z_FILTERED);
    PyModule_AddIntConstant(m, "HUFFMAN_ONLY", Z_HUFFMAN_ONLY);
    PyModule_AddIntConstant(m, "RLE", Z_RLE);
    PyModule_AddIntConstant(m, "FIXED", Z_FIXED);
    {
        extern const char *ImagingZipVersion(void);
        PyObject *v = PyUnicode_FromString(ImagingZipVersion());
        if (!v) {
            return -1;
        }
        PyDict_SetItemString(d, "zlib_version", v);
        Py_DECREF(v);
    }
#endif

    PyObject *have_zlibng;
#ifdef ZLIBNG_VERSION
    have_zlibng = Py_True;
    {
        PyObject *v = PyUnicode_FromString(ZLIBNG_VERSION);
        if (!v) {
            return -1;
        }
        PyDict_SetItemString(d, "zlib_ng_version", v);
        Py_DECREF(v);
    }
#else
    have_zlibng = Py_False;
#endif
    if (PyModule_AddObjectRef(m, "HAVE_ZLIBNG", have_zlibng) < 0) {
        return -1;
    }

#ifdef HAVE_LIBTIFF
    {
        extern const char *ImagingTiffVersion(void);
        PyObject *v = PyUnicode_FromString(ImagingTiffVersion());
        if (!v) {
            return -1;
        }
        PyDict_SetItemString(d, "libtiff_version", v);
        Py_DECREF(v);
    }
#endif

    PyObject *have_xcb;
#ifdef HAVE_XCB
    have_xcb = Py_True;
#else
    have_xcb = Py_False;
#endif
    if (PyModule_AddObjectRef(m, "HAVE_XCB", have_xcb) < 0) {
        return -1;
    }

    PyObject *pillow_version = PyUnicode_FromString(version);
    if (!pillow_version) {
        return -1;
    }
    PyDict_SetItemString(d, "PILLOW_VERSION", pillow_version);
    Py_DECREF(pillow_version);

    return 0;
}

static PyModuleDef_Slot slots[] = {
    {Py_mod_exec, setup_module},
#ifdef PILLOW_PER_INTERPRETER_GIL
    {Py_mod_multiple_interpreters, Py_MOD_PER_INTERPRETER_GIL_SUPPORTED},
#endif
#ifdef Py_GIL_DISABLED
    {Py_mod_gil, Py_MOD_GIL_NOT_USED},
#endif
    {0, NULL}
};

PyMODINIT_FUNC
PyInit__imaging(void) {
    static PyModuleDef module_def = {
        PyModuleDef_HEAD_INIT,
        .m_name = "_imaging",
        .m_size = sizeof(ImagingState),
        .m_methods = functions,
        .m_slots = slots,
        .m_traverse = module_traverse,
        .m_clear = module_clear,
        .m_free = module_free,
    };

    return PyModuleDef_Init(&module_def);
}
