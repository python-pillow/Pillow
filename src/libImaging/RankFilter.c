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

#define RANK_TILE 128

#define RANK_CE(type, a, b)            \
    do {                               \
        type _lo = RANK_MIN((a), (b)); \
        type _hi = RANK_MAX((a), (b)); \
        (a) = _lo;                     \
        (b) = _hi;                     \
    } while (0)

#define RANK_SORT3(type, a, b, c) \
    do {                          \
        RANK_CE(type, a, c);      \
        RANK_CE(type, a, b);      \
        RANK_CE(type, b, c);      \
    } while (0)

#define RANK_MEDIAN3(type, a, b, c) \
    do {                            \
        RANK_CE(type, a, b);        \
        (b) = RANK_MIN((b), (c));   \
        (b) = RANK_MAX((a), (b));   \
    } while (0)

#define RANK_SORT5(type, a, b, c, d, e) \
    do {                                \
        RANK_CE(type, a, d);            \
        RANK_CE(type, b, e);            \
        RANK_CE(type, a, c);            \
        RANK_CE(type, b, d);            \
        RANK_CE(type, a, b);            \
        RANK_CE(type, c, e);            \
        RANK_CE(type, b, c);            \
        RANK_CE(type, d, e);            \
        RANK_CE(type, c, d);            \
    } while (0)

#define RANK_SORT_COL5(type, col, c0, c1, c2, c3, c4) \
    do {                                              \
        (c0) = r0[col][i];                            \
        (c1) = r1[col][i];                            \
        (c2) = r2[col][i];                            \
        (c3) = r3[col][i];                            \
        (c4) = r4[col][i];                            \
        RANK_SORT5(type, c0, c1, c2, c3, c4);         \
    } while (0)

/* Sliding-window median filters for 3x3 and 5x5.
 * Each row's horizontal K-pixel runs are presorted once into a K-row ring
 * buffer per L1-sized tile, then combined branchlessly across x. */
#define DEFINE_RANK_MEDIAN_KERNELS(tag, type, pixel)                                   \
    static void rank_sort3_##tag(                                                      \
        const type *restrict src, type dst[3][RANK_TILE], int w                        \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            type a = pixel(src[i + 0]);                                                \
            type b = pixel(src[i + 1]);                                                \
            type c = pixel(src[i + 2]);                                                \
            RANK_SORT3(type, a, b, c);                                                 \
            dst[0][i] = a;                                                             \
            dst[1][i] = b;                                                             \
            dst[2][i] = c;                                                             \
        }                                                                              \
    }                                                                                  \
    static void rank_median_3_row_##tag(                                               \
        const type r0[3][RANK_TILE],                                                   \
        const type r1[3][RANK_TILE],                                                   \
        const type r2[3][RANK_TILE],                                                   \
        type *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        /* Each row is sorted (min, mid, max). Only max(mins), median(mids),           \
         * and min(maxs) can be the 3x3 median, so their median is the result. */      \
        for (int i = 0; i < w; i++) {                                                  \
            type lo = RANK_MAX(RANK_MAX(r0[0][i], r1[0][i]), r2[0][i]);                \
            type m0 = r0[1][i], mid = r1[1][i], m2 = r2[1][i];                         \
            RANK_MEDIAN3(type, m0, mid, m2);                                           \
            type hi = RANK_MIN(RANK_MIN(r0[2][i], r1[2][i]), r2[2][i]);                \
            RANK_MEDIAN3(type, lo, mid, hi);                                           \
            out[i] = pixel(mid);                                                       \
        }                                                                              \
    }                                                                                  \
    static void rank_median_3_##tag(Imaging im, Imaging imOut, int xsize, int ysize) { \
        type ring[3][3][RANK_TILE];                                                    \
        for (int x0 = 0; x0 < xsize; x0 += RANK_TILE) {                                \
            int w = xsize - x0;                                                        \
            if (w > RANK_TILE) {                                                       \
                w = RANK_TILE;                                                         \
            }                                                                          \
            for (int r = 0; r < 2; r++) {                                              \
                rank_sort3_##tag((const type *)im->image[r] + x0, ring[r], w);         \
            }                                                                          \
            for (int y = 0; y < ysize; y++) {                                          \
                int cur = (y + 2) % 3;                                                 \
                rank_sort3_##tag((const type *)im->image[y + 2] + x0, ring[cur], w);   \
                rank_median_3_row_##tag(                                               \
                    ring[y % 3],                                                       \
                    ring[(y + 1) % 3],                                                 \
                    ring[cur],                                                         \
                    (type *)imOut->image[y] + x0,                                      \
                    w                                                                  \
                );                                                                     \
            }                                                                          \
        }                                                                              \
    }                                                                                  \
    static void rank_sort5_##tag(                                                      \
        const type *restrict src, type dst[5][RANK_TILE], int w                        \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            type a = pixel(src[i + 0]);                                                \
            type b = pixel(src[i + 1]);                                                \
            type c = pixel(src[i + 2]);                                                \
            type d = pixel(src[i + 3]);                                                \
            type e = pixel(src[i + 4]);                                                \
            RANK_SORT5(type, a, b, c, d, e);                                           \
            dst[0][i] = a;                                                             \
            dst[1][i] = b;                                                             \
            dst[2][i] = c;                                                             \
            dst[3][i] = d;                                                             \
            dst[4][i] = e;                                                             \
        }                                                                              \
    }                                                                                  \
    static void rank_median_5_row_##tag(                                               \
        const type r0[5][RANK_TILE],                                                   \
        const type r1[5][RANK_TILE],                                                   \
        const type r2[5][RANK_TILE],                                                   \
        const type r3[5][RANK_TILE],                                                   \
        const type r4[5][RANK_TILE],                                                   \
        type *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        /* Sorting the 5 columns preserves row order. In a row- and                    \
         * column-sorted 5x5 matrix, the 6 upper-left and 6 lower-right                \
         * corners cannot be the median, leaving three central                         \
         * anti-diagonals whose max, median, and min determine the result. */          \
        for (int i = 0; i < w; i++) {                                                  \
            type c0, c1, c2, c3, c4;                                                   \
            RANK_SORT_COL5(type, 0, c0, c1, c2, c3, c4);                               \
            type a30 = c3, a40 = c4;                                                   \
            RANK_SORT_COL5(type, 1, c0, c1, c2, c3, c4);                               \
            type a21 = c2, a31 = c3, a41 = c4;                                         \
            RANK_SORT_COL5(type, 2, c0, c1, c2, c3, c4);                               \
            type a12 = c1, a22 = c2, a32 = c3;                                         \
            RANK_SORT_COL5(type, 3, c0, c1, c2, c3, c4);                               \
            type a03 = c0, a13 = c1, a23 = c2;                                         \
            RANK_SORT_COL5(type, 4, c0, c1, c2, c3, c4);                               \
            type a04 = c0, a14 = c1;                                                   \
            type lo = RANK_MAX(RANK_MAX(a03, a12), RANK_MAX(a21, a30));                \
            type hi = RANK_MIN(RANK_MIN(a14, a23), RANK_MIN(a32, a41));                \
            RANK_SORT5(type, a04, a13, a22, a31, a40);                                 \
            RANK_MEDIAN3(type, lo, a22, hi);                                           \
            out[i] = pixel(a22);                                                       \
        }                                                                              \
    }                                                                                  \
    static void rank_median_5_##tag(Imaging im, Imaging imOut, int xsize, int ysize) { \
        type ring[5][5][RANK_TILE];                                                    \
        for (int x0 = 0; x0 < xsize; x0 += RANK_TILE) {                                \
            int w = xsize - x0;                                                        \
            if (w > RANK_TILE) {                                                       \
                w = RANK_TILE;                                                         \
            }                                                                          \
            for (int r = 0; r < 4; r++) {                                              \
                rank_sort5_##tag((const type *)im->image[r] + x0, ring[r], w);         \
            }                                                                          \
            for (int y = 0; y < ysize; y++) {                                          \
                int cur = (y + 4) % 5;                                                 \
                rank_sort5_##tag((const type *)im->image[y + 4] + x0, ring[cur], w);   \
                rank_median_5_row_##tag(                                               \
                    ring[y % 5],                                                       \
                    ring[(y + 1) % 5],                                                 \
                    ring[(y + 2) % 5],                                                 \
                    ring[(y + 3) % 5],                                                 \
                    ring[cur],                                                         \
                    (type *)imOut->image[y] + x0,                                      \
                    w                                                                  \
                );                                                                     \
            }                                                                          \
        }                                                                              \
    }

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
