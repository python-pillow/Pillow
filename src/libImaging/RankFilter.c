/*
 * The Python Imaging Library
 * $Id$
 *
 * min, max, median filters
 *
 * history:
 * 2002-06-08 fl    Created
 *
 * Copyright (c) Secret Labs AB 2002.  All rights reserved.
 *
 * See the README file for information on usage and redistribution.
 */

#include "Imaging.h"

/* Fast rank algorithm (due to Wirth), based on public domain code
   by Nicolas Devillard, available at http://ndevilla.free.fr */

#define RANK_INNER_BODY(type, a, n, k) \
    int i, j, l, m;                    \
    type t;                            \
    l = 0;                             \
    m = n - 1;                         \
    while (l < m) {                    \
        t = a[k];                      \
        i = l;                         \
        j = m;                         \
        do {                           \
            while (a[i] < t) {         \
                i++;                   \
            }                          \
            while (t < a[j]) {         \
                j--;                   \
            }                          \
            if (i <= j) {              \
                type t2 = a[i];        \
                a[i] = a[j];           \
                a[j] = t2;             \
                i++;                   \
                j--;                   \
            }                          \
        } while (i <= j);              \
        if (j < k) {                   \
            l = i;                     \
        }                              \
        if (k < i) {                   \
            m = j;                     \
        }                              \
    }

#define RANK_MIN(a, b) ((a) < (b) ? (a) : (b))
#define RANK_MAX(a, b) ((a) < (b) ? (b) : (a))

#define RANK_IDENTITY(v) (v)
#define RANK_BSWAP16(v) ((UINT16)(((v) >> 8) | ((v) << 8)))

#include "RankMedianNetworks.h"

DEFINE_RANK_MEDIAN_KERNELS(u8, UINT8, RANK_IDENTITY)
DEFINE_RANK_MEDIAN_KERNELS(u16, UINT16, RANK_IDENTITY)
DEFINE_RANK_MEDIAN_KERNELS(u16_bswap, UINT16, RANK_BSWAP16)
DEFINE_RANK_MEDIAN_KERNELS(i32, INT32, RANK_IDENTITY)
DEFINE_RANK_MEDIAN_KERNELS(f32, FLOAT32, RANK_IDENTITY)

// MINMAX_BODY and RANK_BODY are only meant to be expanded
// inside ImagingRankFilter as they use its locals and labels.
//
// For both MINMAX_BODY and RANK_BODY,
// `pixel` converts a stored value to one that compares correctly
// in the native byte order, and converts it back.
// They are `RANK_IDENTITY` except when dealing with 16bpc images
// that are not in native byte order.

// Minimum or maximum (per `op`) over each size x size window.
#define MINMAX_BODY(type, op, pixel)                              \
    do {                                                          \
        ImagingSectionEnter(&cookie);                             \
        for (int y = 0; y < ysize; y++) {                         \
            type *out = (type *)imOut->image[y];                  \
            const type *in0 = (const type *)im->image[y];         \
            for (int x = 0; x < xsize; x++) {                     \
                out[x] = pixel(in0[x]);                           \
            }                                                     \
            for (int s = 0; s < size; s++) {                      \
                const type *row = (const type *)im->image[y + s]; \
                for (int s2 = (s == 0); s2 < size; s2++) {        \
                    const type *in = row + s2;                    \
                    for (int x = 0; x < xsize; x++) {             \
                        out[x] = op(out[x], pixel(in[x]));        \
                    }                                             \
                }                                                 \
            }                                                     \
            for (int x = 0; x < xsize; x++) {                     \
                out[x] = pixel(out[x]);                           \
            }                                                     \
        }                                                         \
        ImagingSectionLeave(&cookie);                             \
    } while (0)

// General rank: gather size x size windows into `buf`, then
// select the rank-th smallest value with RANK_INNER_BODY.
// malloc check ok: ImagingRankFilter rejects any size for which
//                  size * size * sizeof(FLOAT32) would overflow.
// restrict safe: buf is a private allocation, imOut is a fresh allocation.
#define RANK_BODY(type, pixel)                                            \
    do {                                                                  \
        type *restrict buf = malloc(size2 * sizeof(type));                \
        if (!buf) {                                                       \
            goto nomemory;                                                \
        }                                                                 \
        ImagingSectionEnter(&cookie);                                     \
        for (int y = 0; y < ysize; y++) {                                 \
            type *restrict out = (type *)imOut->image[y];                 \
            for (int x = 0; x < xsize; x++) {                             \
                type *restrict p = buf;                                   \
                for (int s = 0; s < size; s++) {                          \
                    const type *row = (const type *)im->image[y + s] + x; \
                    for (int s2 = 0; s2 < size; s2++) {                   \
                        *p++ = pixel(row[s2]);                            \
                    }                                                     \
                }                                                         \
                RANK_INNER_BODY(type, buf, size2, rank);                  \
                out[x] = pixel(buf[rank]);                                \
            }                                                             \
        }                                                                 \
        ImagingSectionLeave(&cookie);                                     \
        free(buf);                                                        \
    } while (0)

Imaging
ImagingRankFilter(Imaging im, int size, int rank) {
    Imaging imOut = NULL;
    ImagingSectionCookie cookie;
    int margin, size2;

    if (!im) {
        return (Imaging)ImagingError_ValueError(NULL);
    }

    if (im->bands != 1 || im->mode == IMAGING_MODE_P) {
        return (Imaging)ImagingError_ModeError(
            "only modes 1, L, I, F or I;16 variants supported"
        );
    }

    if (!(size & 1)) {
        return (Imaging)ImagingError_ValueError("bad filter size");
    }

    /* malloc check ok, for overflow in RANK_BODY */
    if (size > INT_MAX / (size * (int)sizeof(FLOAT32))) {
        return (Imaging)ImagingError_ValueError("filter size too large");
    }

    size2 = size * size;
    margin = (size - 1) / 2;

    if (rank < 0 || rank >= size2) {
        return (Imaging)ImagingError_ValueError("bad rank value");
    }

    // Every output pixel is written by the rank loop below
    int xsize = im->xsize - 2 * margin;
    int ysize = im->ysize - 2 * margin;
    imOut = ImagingNewDirty(im->mode, xsize, ysize);
    if (!imOut) {
        return NULL;
    }

#define RANK_DISPATCH(tag, type, pixel)                   \
    do {                                                  \
        if (rank == 0) {                                  \
            MINMAX_BODY(type, RANK_MIN, pixel);           \
        } else if (rank == size2 - 1) {                   \
            MINMAX_BODY(type, RANK_MAX, pixel);           \
        } else if (rank == size2 / 2 && size == 3) {      \
            ImagingSectionEnter(&cookie);                 \
            rank_median_3_##tag(im, imOut, xsize, ysize); \
            ImagingSectionLeave(&cookie);                 \
        } else if (rank == size2 / 2 && size == 5) {      \
            ImagingSectionEnter(&cookie);                 \
            rank_median_5_##tag(im, imOut, xsize, ysize); \
            ImagingSectionLeave(&cookie);                 \
        } else if (rank == size2 / 2 && size == 7) {      \
            ImagingSectionEnter(&cookie);                 \
            rank_median_7_##tag(im, imOut, xsize, ysize); \
            ImagingSectionLeave(&cookie);                 \
        } else {                                          \
            RANK_BODY(type, pixel);                       \
        }                                                 \
    } while (0)

    if (im->type == IMAGING_TYPE_I16) {
        // Compare in native byte order
        if (
#ifdef WORDS_BIGENDIAN
            im->mode == IMAGING_MODE_I_16 || im->mode == IMAGING_MODE_I_16L
#else
            im->mode == IMAGING_MODE_I_16B
#endif
        ) {
            RANK_DISPATCH(u16_bswap, UINT16, RANK_BSWAP16);
        } else {
            RANK_DISPATCH(u16, UINT16, RANK_IDENTITY);
        }
    } else if (im->image8) {
        RANK_DISPATCH(u8, UINT8, RANK_IDENTITY);
    } else if (im->type == IMAGING_TYPE_INT32) {
        RANK_DISPATCH(i32, INT32, RANK_IDENTITY);
    } else if (im->type == IMAGING_TYPE_FLOAT32) {
        RANK_DISPATCH(f32, FLOAT32, RANK_IDENTITY);
    } else {
        /* safety net (we shouldn't end up here) */
        ImagingDelete(imOut);
        return (Imaging)ImagingError_ModeError("mode not supported");
    }

    ImagingCopyPalette(imOut, im);

    return imOut;

nomemory:
    ImagingDelete(imOut);
    return (Imaging)ImagingError_MemoryError();
}
