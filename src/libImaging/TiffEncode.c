/*
 * The Python Imaging Library.
 * $Id: //modules/pil/libImaging/TiffEncode.c#1 $
 *
 * LibTiff-based encoder
 *
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include "../thirdparty/pythoncapi_compat.h"
#include "Imaging.h"

#ifdef HAVE_LIBTIFF

#include "TiffCodecs.h"

/* C type that TIFFSetField reads from its arguments for a single value of
   the given type: int, uint64_t, double or char * */
static int
tiff_scalar_arg_type(TIFFDataType type) {
    switch (type) {
        case TIFF_BYTE:
        case TIFF_SBYTE:
        case TIFF_UNDEFINED:
        case TIFF_SHORT:
        case TIFF_SSHORT:
        case TIFF_LONG:
        case TIFF_SLONG:
        case TIFF_IFD:
            return 1;
        case TIFF_LONG8:
        case TIFF_SLONG8:
        case TIFF_IFD8:
            return 2;
        case TIFF_FLOAT:
        case TIFF_DOUBLE:
        case TIFF_RATIONAL:
        case TIFF_SRATIONAL:
            return 3;
        case TIFF_ASCII:
            return 4;
        default:
            return 0;
    }
}

/* Size of the values that TIFFSetField copies from an array of the given
   type. libtiff stores custom RATIONAL arrays as floats. */
static int
tiff_array_item_size(TIFFDataType type) {
    switch (type) {
        case TIFF_BYTE:
        case TIFF_SBYTE:
        case TIFF_UNDEFINED:
        case TIFF_ASCII:
            return 1;
        case TIFF_SHORT:
        case TIFF_SSHORT:
            return 2;
        case TIFF_LONG:
        case TIFF_SLONG:
        case TIFF_IFD:
        case TIFF_FLOAT:
        case TIFF_RATIONAL:
        case TIFF_SRATIONAL:
            return 4;
        case TIFF_DOUBLE:
        case TIFF_LONG8:
        case TIFF_SLONG8:
        case TIFF_IFD8:
            return 8;
        default:
            return 0;
    }
}

/* Check that a value which will be passed to TIFFSetField as a single value
   of the given type, or as an array of len values, matches the definition
   of the field that libtiff will use. */
static int
tiff_needs_field_definition(int is_core_tag, int key) {
    return !is_core_tag || key == TIFFTAG_TRANSFERFUNCTION || key == TIFFTAG_COLORMAP ||
           key == TIFFTAG_YCBCRSUBSAMPLING || key == TIFFTAG_REFERENCEBLACKWHITE;
}

/* libtiff reads core tags with its own definition, whatever type the value
   has, so check that the value is of the same kind: an integer, a float or a
   string. Otherwise, a pointer to a string could be read as an integer. */
static int
tiff_core_field_matches(TIFFDataType field_type, TIFFDataType type) {
    if (field_type == TIFF_NOTYPE) {
        return 1;
    }
    int field_arg_type = tiff_scalar_arg_type(field_type);
    return field_arg_type && field_arg_type == tiff_scalar_arg_type(type);
}

static int
tiff_special_field_matches(
    int key, TIFFDataType type, int is_var_length, Py_ssize_t len, long bits_per_sample
) {
    if (key == TIFFTAG_COLORMAP) {
        // libtiff reads three arrays of 1 << BitsPerSample values
        return is_var_length && type == TIFF_SHORT && bits_per_sample >= 1 &&
               bits_per_sample <= 16 && len == 3 * ((Py_ssize_t)1 << bits_per_sample);
    }
    if (key == TIFFTAG_YCBCRSUBSAMPLING) {
        return is_var_length && type == TIFF_SHORT && len == 2;
    }
    return 0;
}

static int
tiff_field_matches(
    TIFFDataType field_type,
    int passcount,
    int writecount,
    TIFFDataType type,
    int is_var_length,
    Py_ssize_t len
) {
    if (field_type == TIFF_ASCII && !passcount) {
        // TIFFSetField reads a null-terminated string
        return !is_var_length && type == TIFF_ASCII;
    }
    if (!passcount && writecount == 1 && len == 1 &&
        (field_type == TIFF_BYTE || field_type == TIFF_UNDEFINED) &&
        (type == TIFF_BYTE || type == TIFF_UNDEFINED)) {
        // TIFFSetField reads a single byte value, e.g. EXIF FileSource
        return 1;
    }
    if (!is_var_length) {
        // TIFFSetField reads a single value
        return !passcount && writecount == 1 && tiff_scalar_arg_type(type) &&
               tiff_scalar_arg_type(type) == tiff_scalar_arg_type(field_type);
    }
    // TIFFSetField reads a pointer to the values, preceded by the number of
    // values if passcount is set. Otherwise, the number of values is fixed.
    if (!tiff_array_item_size(type) ||
        tiff_array_item_size(type) != tiff_array_item_size(field_type)) {
        return 0;
    }
    return passcount || (writecount > 1 && len == writecount);
}

static int
ImagingLibTiffSetField(TIFFSTATE *clientstate, ttag_t tag, ...) {
    // after tif_dir.c->TIFFSetField.
    va_list ap;
    int status;

    va_start(ap, tag);
    status = TIFFVSetField(clientstate->tiff, tag, ap);
    va_end(ap);
    return status;
}

static int
set_tiff_array_field(
    TIFFSTATE *clientstate, int key, int passcount, Py_ssize_t len, void *av
) {
    if (passcount) {
        return ImagingLibTiffSetField(clientstate, (ttag_t)key, len, av);
    }
    return ImagingLibTiffSetField(clientstate, (ttag_t)key, av);
}

static int
ImagingLibTiffFindField(
    TIFFSTATE *clientstate,
    int key,
    TIFFDataType *field_type,
    int *passcount,
    int *writecount
) {
    // Look up libtiff's own definition of a tag. TIFFMergeFieldInfo does not
    // replace the definition of a tag that libtiff already knows, so this is
    // what TIFFSetField will use for such tags.
    const TIFFField *fip = TIFFFindField(clientstate->tiff, (ttag_t)key, TIFF_ANY);

    if (!fip) {
        return 0;
    }
    *field_type = TIFFFieldDataType(fip);
    *passcount = TIFFFieldPassCount(fip);
    *writecount = TIFFFieldWriteCount(fip);
    return 1;
}

static int
ImagingLibTiffMergeFieldInfo(
    TIFFSTATE *clientstate, TIFFDataType field_type, int key, int is_var_length
) {
    // Refer to libtiff docs (http://www.simplesystems.org/libtiff/addingtags.html)
    uint32_t n;

    // custom fields added with ImagingLibTiffMergeFieldInfo are only used for
    // decoding, ignore readcount;
    int readcount = is_var_length ? TIFF_VARIABLE : 1;
    // we support writing a single value, or a variable number of values
    int writecount = is_var_length ? TIFF_VARIABLE : 1;
    // whether the first value should encode the number of values.
    int passcount = (is_var_length && field_type != TIFF_ASCII) ? 1 : 0;

    TIFFFieldInfo info[] = {
        {key,
         readcount,
         writecount,
         field_type,
         FIELD_CUSTOM,
         1,
         passcount,
         "CustomField"}
    };

    n = sizeof(info) / sizeof(info[0]);

    return TIFFMergeFieldInfo(clientstate->tiff, info, n);
}

int
ImagingLibTiffWriteTags(TIFFSTATE *clientstate, PyObject *tags, PyObject *types) {
    PyObject *item;
    Py_ssize_t pos;
    Py_ssize_t tags_size = PyList_Size(tags);
    for (pos = 0; pos < tags_size; pos++) {
        item = PyList_GetItemRef(tags, pos);
        if (item == NULL) {
            return -1;
        }

        if (!PyTuple_Check(item) || PyTuple_Size(item) != 2) {
            Py_DECREF(item);
            PyErr_SetString(PyExc_ValueError, "Invalid tags list");
            return -1;
        }
        Py_DECREF(item);
    }

    // This list also exists in TiffTags.py
    const int core_tags[] = {256, 257, 258, 259, 262,   263,   266,   274,   277,
                             278, 280, 281, 282, 283,   284,   286,   287,   296,
                             297, 301, 320, 321, 330,   333,   338,   339,   340,
                             341, 530, 531, 532, 32995, 32996, 32997, 32998, 65537};
    int num_core_tags = sizeof(core_tags) / sizeof(int);
    long bits_per_sample = 1;
    PyObject *key, *value;
    for (pos = 0; pos < tags_size; pos++) {
        item = PyList_GetItemRef(tags, pos);
        if (item == NULL) {
            return -1;
        }

        // We already checked that tags is a 2-tuple list.
        key = PyTuple_GET_ITEM(item, 0);
        int key_int = (int)PyLong_AsLong(key);
        value = PyTuple_GET_ITEM(item, 1);

        int status = 0;
        int is_core_tag = 0;
        int is_var_length = 0;
        int is_known_tag = 0;
        int passcount = 1;
        int writecount = 0;
        TIFFDataType type = TIFF_NOTYPE;
        TIFFDataType field_type = TIFF_NOTYPE;

        int i;
        for (i = 0; i < num_core_tags; i++) {
            if (core_tags[i] == key_int) {
                is_core_tag = 1;
                break;
            }
        }

        if (tiff_needs_field_definition(is_core_tag, key_int)) {
            is_known_tag = ImagingLibTiffFindField(
                clientstate, key_int, &field_type, &passcount, &writecount
            );
            if (is_known_tag && type == TIFF_NOTYPE) {
                type = field_type;
            }
            int scalar_type = tiff_scalar_arg_type(field_type);
            if (is_known_tag && passcount &&
                ((PyLong_Check(value) && (scalar_type == 1 || scalar_type == 2)) ||
                 (PyFloat_Check(value) && scalar_type == 3))) {
                // libtiff expects an array of values for this tag,
                // e.g. EXIF ISOSpeedRatings, so pass a single value as one item
                PyObject *new_item = Py_BuildValue("(O(O))", key, value);
                Py_DECREF(item);
                if (new_item == NULL) {
                    return -1;
                }
                item = new_item;
                key = PyTuple_GET_ITEM(item, 0);
                value = PyTuple_GET_ITEM(item, 1);
            }
        }

        if (!is_core_tag && types != NULL) {
            PyObject *tag_type;
            if (PyDict_GetItemRef(types, key, &tag_type) < 0) {
                Py_DECREF(item);
                return -1;  // Exception has been already set
            }
            if (tag_type) {
                int type_int = PyLong_AsLong(tag_type);
                if (type_int >= TIFF_BYTE && type_int <= TIFF_LONG8) {
                    type = (TIFFDataType)type_int;
                }
                Py_DECREF(tag_type);
            }
        }

        if (type == TIFF_NOTYPE) {
            // Autodetect type
            if (PyLong_Check(value)) {
                type = TIFF_LONG;
            } else if (PyFloat_Check(value)) {
                type = TIFF_DOUBLE;
            } else if (PyBytes_Check(value)) {
                type = TIFF_ASCII;
            }
        }

        if (PyTuple_Check(value)) {
            Py_ssize_t len;
            len = PyTuple_Size(value);

            is_var_length = 1;

            if (!len) {
                Py_DECREF(item);
                continue;
            }

            if (type == TIFF_NOTYPE) {
                // Autodetect type based on first item. Types should not be
                // changed for backwards compatibility.
                if (PyLong_Check(PyTuple_GetItem(value, 0))) {
                    type = TIFF_LONG;
                } else if (PyFloat_Check(PyTuple_GetItem(value, 0))) {
                    type = TIFF_FLOAT;
                }
            }
        } else if (type == TIFF_BYTE || type == TIFF_UNDEFINED) {
            is_var_length = 1;
        }
        if (!is_core_tag &&
            ImagingLibTiffMergeFieldInfo(clientstate, type, key_int, is_var_length)) {
            Py_DECREF(item);
            continue;
        }

        if (is_known_tag) {
            // Check that the value will be passed to TIFFSetField in the
            // form that libtiff's definition of the tag expects.
            Py_ssize_t len = 0;
            if (PyTuple_Check(value)) {
                len = PyTuple_Size(value);
            } else if (PyBytes_Check(value)) {
                len = PyBytes_Size(value);
            }
            if (!(tiff_special_field_matches(
                      key_int, type, is_var_length, len, bits_per_sample
                  ) ||
                  tiff_field_matches(
                      field_type, passcount, writecount, type, is_var_length, len
                  ))) {
                Py_DECREF(item);
                PyErr_SetString(
                    PyExc_ValueError,
                    "Tag value does not match libtiff field definition"
                );
                return -1;
            }
        } else if (is_core_tag && type != TIFF_NOTYPE) {
            int core_passcount, core_writecount;
            if (ImagingLibTiffFindField(
                    clientstate, key_int, &field_type, &core_passcount, &core_writecount
                ) &&
                !tiff_core_field_matches(field_type, type)) {
                Py_DECREF(item);
                PyErr_SetString(
                    PyExc_ValueError,
                    "Tag value does not match libtiff field definition"
                );
                return -1;
            }
        }

        if (type == TIFF_BYTE || type == TIFF_UNDEFINED ||
            key_int == TIFFTAG_INKNAMES) {
            if (!PyBytes_Check(value)) {
                Py_DECREF(item);
                PyErr_SetString(PyExc_ValueError, "Incorrect tag value type");
                return -1;
            }
            if (is_known_tag && !passcount && writecount == 1) {
                // A single byte value, passed to TIFFSetField by value
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (int)(UINT8)PyBytes_AsString(value)[0]
                );
            } else {
                status = set_tiff_array_field(
                    clientstate,
                    key_int,
                    passcount,
                    PyBytes_Size(value),
                    PyBytes_AsString(value)
                );
            }
        } else if (is_var_length) {
            Py_ssize_t len, i;
            len = PyTuple_Size(value);

            if (key_int == TIFFTAG_COLORMAP) {
                UINT16 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(UINT16));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = (UINT16)PyLong_AsLong(PyTuple_GetItem(value, i));
                    }
                    Py_ssize_t stride = (Py_ssize_t)1 << bits_per_sample;
                    status = ImagingLibTiffSetField(
                        clientstate, (ttag_t)key_int, av, av + stride, av + stride * 2
                    );
                    free(av);
                }
            } else if (
                key_int == TIFFTAG_DOTRANGE || key_int == TIFFTAG_HALFTONEHINTS ||
                key_int == TIFFTAG_PAGENUMBER || key_int == TIFFTAG_YCBCRSUBSAMPLING
            ) {
                status = ImagingLibTiffSetField(
                    clientstate,
                    (ttag_t)key_int,
                    (UINT16)PyLong_AsLong(PyTuple_GetItem(value, 0)),
                    (UINT16)PyLong_AsLong(PyTuple_GetItem(value, 1))
                );
            } else if (type == TIFF_SHORT) {
                UINT16 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(UINT16));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = (UINT16)PyLong_AsLong(PyTuple_GetItem(value, i));
                    }
                    status =
                        set_tiff_array_field(clientstate, key_int, passcount, len, av);
                    free(av);
                }
            } else if (type == TIFF_LONG) {
                UINT32 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(UINT32));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = (UINT32)PyLong_AsLong(PyTuple_GetItem(value, i));
                    }
                    status =
                        set_tiff_array_field(clientstate, key_int, passcount, len, av);
                    free(av);
                }
            } else if (type == TIFF_SBYTE) {
                INT8 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(INT8));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = (INT8)PyLong_AsLong(PyTuple_GetItem(value, i));
                    }
                    status =
                        set_tiff_array_field(clientstate, key_int, passcount, len, av);
                    free(av);
                }
            } else if (type == TIFF_SSHORT) {
                INT16 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(INT16));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = (INT16)PyLong_AsLong(PyTuple_GetItem(value, i));
                    }
                    status =
                        set_tiff_array_field(clientstate, key_int, passcount, len, av);
                    free(av);
                }
            } else if (type == TIFF_SLONG) {
                INT32 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(INT32));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = (INT32)PyLong_AsLong(PyTuple_GetItem(value, i));
                    }
                    status =
                        set_tiff_array_field(clientstate, key_int, passcount, len, av);
                    free(av);
                }
            } else if (
                type == TIFF_FLOAT || type == TIFF_RATIONAL || type == TIFF_SRATIONAL
            ) {
                FLOAT32 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(FLOAT32));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = (FLOAT32)PyFloat_AsDouble(PyTuple_GetItem(value, i));
                    }
                    status =
                        set_tiff_array_field(clientstate, key_int, passcount, len, av);
                    free(av);
                }
            } else if (type == TIFF_DOUBLE) {
                FLOAT64 *av;
                /* malloc check ok, calloc checks for overflow */
                av = calloc(len, sizeof(FLOAT64));
                if (av) {
                    for (i = 0; i < len; i++) {
                        av[i] = PyFloat_AsDouble(PyTuple_GetItem(value, i));
                    }
                    status =
                        set_tiff_array_field(clientstate, key_int, passcount, len, av);
                    free(av);
                }
            }
        } else {
            if (key_int == TIFFTAG_BITSPERSAMPLE) {
                bits_per_sample = PyLong_AsLong(value);
            }
            if (type == TIFF_SHORT) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (UINT16)PyLong_AsLong(value)
                );
            } else if (type == TIFF_LONG || type == TIFF_IFD) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (UINT32)PyLong_AsLong(value)
                );
            } else if (type == TIFF_SSHORT) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (INT16)PyLong_AsLong(value)
                );
            } else if (type == TIFF_SLONG) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (INT32)PyLong_AsLong(value)
                );
            } else if (type == TIFF_FLOAT) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (FLOAT32)PyFloat_AsDouble(value)
                );
            } else if (type == TIFF_SBYTE) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (INT8)PyLong_AsLong(value)
                );
            } else if (type == TIFF_ASCII) {
                if (!PyBytes_Check(value)) {
                    Py_DECREF(item);
                    PyErr_SetString(PyExc_ValueError, "Incorrect tag value type");
                    return -1;
                }
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, PyBytes_AsString(value)
                );
            } else if (
                type == TIFF_DOUBLE || type == TIFF_SRATIONAL || type == TIFF_RATIONAL
            ) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (FLOAT64)PyFloat_AsDouble(value)
                );
            } else if (type == TIFF_LONG8) {
                status = ImagingLibTiffSetField(
                    clientstate, (ttag_t)key_int, (uint64_t)PyLong_AsLongLong(value)
                );
            }
        }
        Py_DECREF(item);
        if (!status) {
            PyErr_SetString(PyExc_RuntimeError, "Error setting from dictionary");
            return -1;
        }
    }
    return 0;
}

int
ImagingLibTiffEncodeInit(ImagingCodecState state, char *filename, int fp) {
    // Open the FD or the pointer as a tiff file, for writing.
    // We may have to do some monkeying around to make this really work.
    // If we have a fp, then we're good.
    // If we have a memory string, we're probably going to have to malloc, then
    // shuffle bytes into the writescanline process.
    // Going to have to deal with the directory as well.

    TIFFSTATE *clientstate = (TIFFSTATE *)state->context;
    int bufsize = 64 * 1024;
    char *mode = "w";

    clientstate->loc = 0;
    clientstate->size = 0;
    clientstate->eof = 0;
    clientstate->data = 0;
    clientstate->flrealloc = 0;
    clientstate->fp = fp;

    state->state = 0;

    if (fp) {
        // Open using fd for writing
        clientstate->tiff = TIFFFdOpen(fd_to_tiff_fd(clientstate->fp), filename, mode);
    } else {
        // Open a buffer for writing
        // calloc a buffer to write the tif, we're going to need to realloc or something
        // if we need bigger.
        // calloc check ok, small constant allocation
        clientstate->data = calloc(bufsize, 1);
        clientstate->size = bufsize;
        clientstate->flrealloc = 1;

        if (!clientstate->data) {
            return 0;
        }

        clientstate->tiff = TIFFClientOpen(
            filename,
            mode,
            (thandle_t)clientstate,
            _tiffReadProc,
            _tiffWriteProc,
            _tiffSeekProc,
            _tiffCloseProc,
            _tiffSizeProc,
            _tiffNullMapProc,
            _tiffUnmapProc
        ); /*force no mmap*/
    }

    if (!clientstate->tiff) {
        return 0;
    }

    return 1;
}

void
ImagingLibTiffEncodeCleanup(ImagingCodecState state) {
    TIFFSTATE *clientstate = (TIFFSTATE *)state->context;
    TIFF *tiff = clientstate->tiff;

    if (tiff) {
        // TIFFClose in libtiff calls tif_closeproc and TIFFCleanup
        if (clientstate->fp) {
            // Python will manage the closing of the file rather than libtiff
            // So only call TIFFCleanup
            TIFFCleanup(tiff);
        } else {
            // When tif_closeproc refers to our custom _tiffCloseProc though,
            // that is fine, as it does not close the file
            TIFFClose(tiff);
        }
        clientstate->tiff = NULL;
    }
    if (clientstate->data) {
        free(clientstate->data);
        clientstate->data = 0;
    }
}

int
ImagingLibTiffEncode(Imaging im, ImagingCodecState state, UINT8 *buffer, int bytes) {
    /* One shot encoder. Encode everything to the tiff in the clientstate.
       If we're running off of a FD, then run once, we're good, everything
       ends up in the file, we close and we're done.

       If we're going to memory, then we need to write the whole file into memory, then
       parcel it back out to the pystring buffer bytes at a time.

    */

    TIFFSTATE *clientstate = (TIFFSTATE *)state->context;
    TIFF *tiff = clientstate->tiff;

    if (state->state == 0) {
        // state->buffer holds one row of the image, but TIFFWriteScanline reads
        // a scanline of the size described by the IMAGEWIDTH, SAMPLESPERPIXEL
        // and BITSPERSAMPLE tags, so these must not describe a larger row.
        if (TIFFScanlineSize64(tiff) > (uint64_t)state->bytes) {
            state->errcode = IMAGING_CODEC_CONFIG;
            return -1;
        }

        // Encoding line by line
        while (state->y < state->ysize) {
            state->shuffle(
                state->buffer,
                (UINT8 *)im->image[state->y + state->yoff] +
                    state->xoff * im->pixelsize,
                state->xsize
            );

            if (TIFFWriteScanline(
                    tiff, (tdata_t)(state->buffer), (uint32_t)state->y, 0
                ) == -1) {
                state->errcode = IMAGING_CODEC_BROKEN;
                return -1;
            }
            state->y++;
        }

        if (state->y == state->ysize) {
            state->state = 1;

            if (!TIFFFlush(tiff)) {
                // likely reason is memory.
                state->errcode = IMAGING_CODEC_MEMORY;
                return -1;
            }
            // reset the clientstate metadata to use it to read out the buffer.
            clientstate->loc = 0;
            clientstate->size = clientstate->eof;  // redundant?
        }
    }

    if (state->state == 1 && !clientstate->fp) {
        int read =
            (int)_tiffReadProc((thandle_t)clientstate, (tdata_t)buffer, (tsize_t)bytes);

        if (clientstate->loc == clientstate->eof) {
            state->errcode = IMAGING_CODEC_END;
        }
        return read;
    }

    state->errcode = IMAGING_CODEC_END;
    return 0;
}

#endif
