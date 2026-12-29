/*
 * The Python Imaging Library
 * $Id$
 *
 * various special effects and image generators
 *
 * history:
 * 1997-05-21 fl   Just for fun
 * 1997-06-05 fl   Added mandelbrot generator
 * 2003-05-24 fl   Added perlin_turbulence generator (in progress)
 *
 * Copyright (c) 1997-2003 by Fredrik Lundh.
 * Copyright (c) 1997 by Secret Labs AB.
 *
 * See the README file for information on usage and redistribution.
 */

#include "Imaging.h"

#include <math.h>

/* rand() may use process-global state without internal synchronization. */
#ifdef IMAGING_SHARED_MUTEX
static PyMutex random_mutex;
#endif

/**
 * Generate a grayscale Mandelbrot set covering the given extent.
 * Allocates a new image of the given size and returns it.
 *
 * @param xsize Width of the output image in pixels.
 * @param ysize Height of the output image in pixels.
 * @param extent Array of four doubles specifying the extent of the Mandelbrot set to
 *               generate: [left, upper, right, lower].
 * @param quality Each pixel iterates at most quality + 1 times. Must be >= 2.
 * @return A new grayscale image containing the Mandelbrot set,
 *         or NULL with a Python error set if an error occurred.
 */
Imaging
ImagingEffectMandelbrot(int xsize, int ysize, double extent[4], int quality) {
    Imaging im;
    int x, y, k;
    double width, height;
    double x1, y1, xi2, yi2, cr, ci, radius;
    double dr, di;

    /* Check arguments */
    width = extent[2] - extent[0];
    height = extent[3] - extent[1];
    if (width < 0.0 || height < 0.0 || quality < 2) {
        return (Imaging)ImagingError_ValueError(
            "extent width and height must be >= 0 and quality must be >= 2"
        );
    }

    im = ImagingNewDirty(IMAGING_MODE_L, xsize, ysize);
    if (!im) {
        return NULL;
    }

    dr = width / (xsize - 1);
    di = height / (ysize - 1);

    radius = 100.0;

    for (y = 0; y < ysize; y++) {
        UINT8 *buf = im->image8[y];
        for (x = 0; x < xsize; x++) {
            x1 = y1 = xi2 = yi2 = 0.0;
            cr = x * dr + extent[0];
            ci = y * di + extent[1];
            for (k = 1;; k++) {
                y1 = 2 * x1 * y1 + ci;
                x1 = xi2 - yi2 + cr;
                xi2 = x1 * x1;
                yi2 = y1 * y1;
                if ((xi2 + yi2) > radius) {
                    buf[x] = k * 255 / quality;
                    break;
                }
                if (k > quality) {
                    buf[x] = 0;
                    break;
                }
            }
        }
    }
    return im;
}

/**
 * Generate Gaussian noise centered around 128 with the given standard deviation.
 * Allocates a new grayscale image of the given size and returns it.
 *
 * @param xsize Width of the output image in pixels.
 * @param ysize Height of the output image in pixels.
 * @param sigma Standard deviation of the Gaussian noise.
 * @return A new grayscale image containing the Gaussian noise,
 *         or NULL with a Python error set if an error occurred.
 */
Imaging
ImagingEffectNoise(int xsize, int ysize, float sigma) {
    Imaging imOut;
    int x, y;
    int nextok;
    double this, next;

    imOut = ImagingNewDirty(IMAGING_MODE_L, xsize, ysize);
    if (!imOut) {
        return NULL;
    }

    SHARED_MUTEX_LOCK(&random_mutex);
    next = 0.0;
    nextok = 0;

    for (y = 0; y < imOut->ysize; y++) {
        UINT8 *out = imOut->image8[y];
        for (x = 0; x < imOut->xsize; x++) {
            if (nextok) {
                this = next;
                nextok = 0;
            } else {
                /* after numerical recipes */
                double v1, v2, radius, factor;
                do {
                    v1 = rand() * (2.0 / RAND_MAX) - 1.0;
                    v2 = rand() * (2.0 / RAND_MAX) - 1.0;
                    radius = v1 * v1 + v2 * v2;
                } while (radius >= 1.0);
                factor = sqrt(-2.0 * log(radius) / radius);
                this = factor * v1;
                next = factor * v2;
            }
            out[x] = CLIP8(128 + sigma * this);
        }
    }

    SHARED_MUTEX_UNLOCK(&random_mutex);
    return imOut;
}

/**
 * Randomly spread pixels in an image into a new image,
 * with a maximum distance of `distance` pixels.
 *
 * @param imIn Input image.
 * @param distance Maximum distance to spread pixels.
 * @return A new image with pixels randomly spread,
 *         or NULL with a Python error set if an error occurred.
 */
Imaging
ImagingEffectSpread(Imaging imIn, int distance) {
    Imaging imOut;
    int x, y;

    imOut = ImagingNewDirty(imIn->mode, imIn->xsize, imIn->ysize);

    if (!imOut) {
        return NULL;
    }

#define SPREAD(type)                                                              \
    if (distance == 0) {                                                          \
        for (y = 0; y < imOut->ysize; y++) {                                      \
            memcpy(imOut->image[y], imIn->image[y], imIn->linesize);              \
        }                                                                         \
    } else {                                                                      \
        for (y = 0; y < imOut->ysize; y++) {                                      \
            type *out = (type *)imOut->image[y];                                  \
            type *in = (type *)imIn->image[y];                                    \
            for (x = 0; x < imOut->xsize; x++) {                                  \
                int xx = x + (rand() % distance) - distance / 2;                  \
                int yy = y + (rand() % distance) - distance / 2;                  \
                if (xx >= 0 && xx < imIn->xsize && yy >= 0 && yy < imIn->ysize) { \
                    ((type *)imOut->image[yy])[xx] = in[x];                       \
                    out[x] = ((type *)imIn->image[yy])[xx];                       \
                } else {                                                          \
                    out[x] = in[x];                                               \
                }                                                                 \
            }                                                                     \
        }                                                                         \
    }

    SHARED_MUTEX_LOCK(&random_mutex);
    if (imIn->pixelsize == 1) {
        SPREAD(UINT8);
    } else if (imIn->pixelsize == 2) {
        SPREAD(UINT16);
    } else {
        SPREAD(INT32);
    }

    SHARED_MUTEX_UNLOCK(&random_mutex);

    ImagingCopyPalette(imOut, imIn);

    return imOut;
}
