/*
 * The Python Imaging Library
 * $Id$
 *
 * Alpha composite imSrc over imDst.
 * https://en.wikipedia.org/wiki/Alpha_compositing
 *
 * See the README file for details on usage and redistribution.
 */

#include "Imaging.h"

#define PRECISION_BITS 7

static inline Py_ALWAYS_INLINE UINT8
blend_channel(UINT8 src, UINT8 dst, UINT32 coef1, UINT32 coef2) {
    UINT32 tmp = src * coef1 + dst * coef2;
    return SHIFTFORDIV255(tmp + (0x80 << PRECISION_BITS)) >> PRECISION_BITS;
}

static inline Py_ALWAYS_INLINE void
alpha_composite(Imaging imOut, Imaging imDst, Imaging imSrc, int pixelsize) {
    int alpha = pixelsize - 1;
    // Invariant over the loop.
    int xsize = imDst->xsize;
    int ysize = imDst->ysize;

    for (int y = 0; y < ysize; y++) {
        // restrict safe: imDst/imSrc are read-only, imOut is a fresh allocation.
        UINT8 *restrict dst = imDst->rows_u8[y];
        UINT8 *restrict src = imSrc->rows_u8[y];
        UINT8 *restrict out = imOut->rows_u8[y];

        for (int x = 0; x < xsize; x++) {
            if (src[alpha] == 0) {
                memcpy(out, dst, pixelsize);
            } else {
                // Integer implementation with increased precision.
                // Each variable has extra meaningful bits.
                // Divisions are rounded.

                UINT32 blend = dst[alpha] * (255 - src[alpha]);
                UINT32 outa255 = src[alpha] * 255 + blend;
                // There we use 7 bits for precision.
                // We could use more, but we go beyond 32 bits.
                UINT32 coef1 = src[alpha] * 255 * 255 * (1 << PRECISION_BITS) / outa255;
                UINT32 coef2 = 255 * (1 << PRECISION_BITS) - coef1;

                out[0] = blend_channel(src[0], dst[0], coef1, coef2);
                if (pixelsize == 4) {
                    out[1] = blend_channel(src[1], dst[1], coef1, coef2);
                    out[2] = blend_channel(src[2], dst[2], coef1, coef2);
                }
                out[alpha] = SHIFTFORDIV255(outa255 + 0x80);
            }

            dst += pixelsize;
            src += pixelsize;
            out += pixelsize;
        }
    }
}

/**
 * Alpha-composite imSrc over imDst, returning a newly allocated result.
 *
 * Contract: imDst and imSrc are read-only and may alias each other.
 */
Imaging
ImagingAlphaComposite(Imaging imDst, Imaging imSrc) {
    Imaging imOut;

    /* Check arguments */
    if (!imDst || !imSrc) {
        return ImagingError_ValueError(NULL);
    }

    if (imDst->mode != IMAGING_MODE_RGBA && imDst->mode != IMAGING_MODE_LA) {
        return ImagingError_ModeError("images must have mode RGBA or LA");
    }

    if (imDst->mode != imSrc->mode || imDst->xsize != imSrc->xsize ||
        imDst->ysize != imSrc->ysize) {
        return ImagingError_Mismatch("images must have the same mode and size");
    }

    imOut = ImagingNewDirty(imDst->mode, imDst->xsize, imDst->ysize);
    if (!imOut) {
        return NULL;
    }

    if (imDst->pixelsize == 2) {
        alpha_composite(imOut, imDst, imSrc, 2);
    } else {
        alpha_composite(imOut, imDst, imSrc, 4);
    }
    return imOut;
}
