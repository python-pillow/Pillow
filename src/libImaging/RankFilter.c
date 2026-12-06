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

/* Sliding histogram rank filter for 8-bit images (Huang, 1979).
   Moving the window one pixel to the right removes one column and adds
   another, so each step costs O(size) instead of the O(size^2) needed to
   copy and select the whole window. "below" counts the window samples
   less than v, the current output value, which moves only a little
   between neighbouring pixels. */

/* Count the values in the size x size window whose top left is in[0][0] */
static void
FillHistogram(int *hist, UINT8 **in, int size) {
    int x, i;

    memset(hist, 0, 256 * sizeof(int));
    for (i = 0; i < size; i++) {
        for (x = 0; x < size; x++) {
            hist[in[i][x]]++;
        }
    }
}

/* Move the window from column x - 1 to column x, and return the change
   in the number of samples below v */
static inline int
SlideHistogram(int *hist, UINT8 **in, int x, int size, int v) {
    int i, delta = 0;

    for (i = 0; i < size; i++) {
        UINT8 removed = in[i][x - 1];
        UINT8 added = in[i][x + size - 1];
        hist[removed]--;
        hist[added]++;
        delta += (added < v) - (removed < v);
    }
    return delta;
}

/* Starting from v, find the value with exactly rank samples below it,
   keeping *below in step */
static inline int
SeekRank(const int *hist, int rank, int v, int *below) {
    while (*below > rank) {
        *below -= hist[--v];
    }
    while (*below + hist[v] <= rank) {
        *below += hist[v++];
    }
    return v;
}

static void
RankRowUINT8(UINT8 *out, UINT8 **in, int xsize, int size, int rank) {
    int x, v, below = 0;
    int hist[256];

    FillHistogram(hist, in, size);
    v = SeekRank(hist, rank, 0, &below);
    out[0] = (UINT8)v;

    for (x = 1; x < xsize; x++) {
        below += SlideHistogram(hist, in, x, size, v);
        v = SeekRank(hist, rank, v, &below);
        out[x] = (UINT8)v;
    }
}

static void
RankUINT8(Imaging imOut, Imaging im, int size, int rank) {
    int y;

    if (imOut->xsize <= 0) {
        return;
    }
    for (y = 0; y < imOut->ysize; y++) {
        RankRowUINT8(imOut->image8[y], &im->image8[y], imOut->xsize, size, rank);
    }
}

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

#define RANK_DISPATCH(type, pixel)              \
    do {                                        \
        if (rank == 0) {                        \
            MINMAX_BODY(type, RANK_MIN, pixel); \
        } else if (rank == size2 - 1) {         \
            MINMAX_BODY(type, RANK_MAX, pixel); \
        } else {                                \
            RANK_BODY(type, pixel);             \
        }                                       \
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
            RANK_DISPATCH(UINT16, RANK_BSWAP16);
        } else {
            RANK_DISPATCH(UINT16, RANK_IDENTITY);
        }
    } else if (im->image8) {
        if (rank == 0 || rank == size2 - 1) {
            RANK_DISPATCH(UINT8, RANK_IDENTITY);
        } else {
            ImagingSectionEnter(&cookie);
            RankUINT8(imOut, im, size, rank);
            ImagingSectionLeave(&cookie);
        }
    } else if (im->type == IMAGING_TYPE_INT32) {
        RANK_DISPATCH(INT32, RANK_IDENTITY);
    } else if (im->type == IMAGING_TYPE_FLOAT32) {
        RANK_DISPATCH(FLOAT32, RANK_IDENTITY);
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
