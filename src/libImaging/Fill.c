/*
 * The Python Imaging Library
 * $Id$
 *
 * fill image with constant pixel value
 *
 * history:
 * 95-11-26 fl moved from Imaging.c
 * 96-05-17 fl added radial fill, renamed wedge to linear
 * 98-06-23 fl changed ImageFill signature
 *
 * Copyright (c) Secret Labs AB 1997-98.  All rights reserved.
 * Copyright (c) Fredrik Lundh 1995-96.
 *
 * See the README file for information on usage and redistribution.
 */

#include "Imaging.h"

#include <math.h>

/**
 * Fill an entire image with a constant colour, in place.
 */
Imaging
ImagingFill(Imaging im, const void *colour) {
    ImagingSectionCookie cookie;

    /* 0-width or 0-height image. No need to do anything */
    if (!im->linesize || !im->ysize) {
        return im;
    }

    // xsize and ysize are invariant during the loops below.
    int xsize = im->xsize;
    int ysize = im->ysize;

    ImagingSectionEnter(&cookie);
    MUTEX_LOCK(&im->mutex);
    if (im->type == IMAGING_TYPE_I16) {
        const UINT8 *ink = colour;
        int bigendian = isImageI16BigEndian(im);
        UINT8 *row = im->rows_u8[0];
        for (int x = 0; x < xsize; x++) {
            row[2 * x] = ink[bigendian];
            row[2 * x + 1] = ink[!bigendian];
        }
        for (int y = 1; y < ysize; y++) {
            memcpy(im->rows_u8[y], row, (size_t)xsize * 2);
        }
        /* LCOV_EXCL_START */
    } else if (im->pixelsize == 1 || im->pixelsize == 2 || im->pixelsize == 4) {
        /* LCOV_EXCL_STOP */
        union {
            INT32 i32;
            UINT16 u16;
        } c = {0};
        memcpy(&c, colour, im->pixelsize);
        if (im->pixelsize == 2 && c.u16 != 0) {
            for (int y = 0; y < ysize; y++) {
                UINT16 *restrict row = im->rows_u16[y];
                for (int x = 0; x < xsize; x++) {
                    row[x] = c.u16;
                }
            }
        } else if (im->pixelsize == 4 && c.i32 != 0) {
            for (int y = 0; y < ysize; y++) {
                // Restrict safe: sole owner of image data here.
                INT32 *restrict row = im->rows_i32[y];
                for (int x = 0; x < xsize; x++) {
                    row[x] = c.i32;
                }
            }
        } else {
            unsigned char cc = (unsigned char)*(UINT8 *)colour;
            for (int y = 0; y < ysize; y++) {
                memset(im->image[y], cc, im->linesize);
            }
        }
    }
    MUTEX_UNLOCK(&im->mutex);
    ImagingSectionLeave(&cookie);

    return im;
}

Imaging
ImagingFillLinearGradient(const ModeID mode) {
    Imaging im;

    if (mode != IMAGING_MODE_1 && mode != IMAGING_MODE_L && mode != IMAGING_MODE_P &&
        mode != IMAGING_MODE_I && mode != IMAGING_MODE_F) {
        return (Imaging)ImagingError_ModeError("only modes 1, L, P, I or F supported");
    }

    im = ImagingNewDirty(mode, 256, 256);
    if (!im) {
        return NULL;
    }

    // Branch on pixel type outside the loops so the compiler can tighten them.
    // Restrict safe: sole owner of the freshly-allocated image data here.
    /* expected: im->bands == 1 */
    if (im->type == IMAGING_TYPE_UINT8) {
        for (int y = 0; y < 256; y++) {
            memset(im->rows_u8[y], (unsigned char)y, 256);
        }
    } else if (im->type == IMAGING_TYPE_FLOAT32) {
        for (int y = 0; y < 256; y++) {
            FLOAT32 *restrict row = im->rows_f32[y];
            for (int x = 0; x < 256; x++) {
                row[x] = y;
            }
        }
    } else {
        for (int y = 0; y < 256; y++) {
            INT32 *restrict row = im->rows_i32[y];
            for (int x = 0; x < 256; x++) {
                row[x] = y;
            }
        }
    }

    return im;
}

Imaging
ImagingFillRadialGradient(const ModeID mode) {
    Imaging im;

    if (mode != IMAGING_MODE_1 && mode != IMAGING_MODE_L && mode != IMAGING_MODE_P &&
        mode != IMAGING_MODE_I && mode != IMAGING_MODE_F) {
        return (Imaging)ImagingError_ModeError("only modes 1, L, P, I or F supported");
    }

    im = ImagingNewDirty(mode, 256, 256);
    if (!im) {
        return NULL;
    }

#define ASSIGN_ROW(row, y)                                                            \
    for (int x = 0; x < 256; x++) {                                                   \
        int d =                                                                       \
            (int)sqrt((double)((x - 128) * (x - 128) + (y - 128) * (y - 128)) * 2.0); \
        row[x] = d >= 255 ? 255 : d;                                                  \
    }

    // Branch on pixel type outside the loops so the compiler can tighten them.
    // Restrict safe: sole owner of the freshly-allocated image data here.
    /* expected: im->bands == 1 */
    if (im->type == IMAGING_TYPE_UINT8) {
        for (int y = 0; y < 256; y++) {
            UINT8 *restrict row = im->rows_u8[y];
            ASSIGN_ROW(row, y);
        }
    } else if (im->type == IMAGING_TYPE_FLOAT32) {
        for (int y = 0; y < 256; y++) {
            FLOAT32 *restrict row = im->rows_f32[y];
            ASSIGN_ROW(row, y);
        }
    } else {
        for (int y = 0; y < 256; y++) {
            INT32 *restrict row = im->rows_i32[y];
            ASSIGN_ROW(row, y);
        }
    }
#undef ASSIGN_ROW

    return im;
}
