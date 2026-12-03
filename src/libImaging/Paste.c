/*
 * The Python Imaging Library
 * $Id$
 *
 * paste image on another image
 *
 * history:
 * 96-03-27 fl  Created
 * 96-07-16 fl  Support "1", "L" and "RGBA" masks
 * 96-08-16 fl  Merged with opaque paste
 * 97-01-17 fl  Faster blending, added support for RGBa images
 * 97-08-27 fl  Faster masking for 32-bit images
 * 98-02-02 fl  Fixed MULDIV255 macro for gcc
 * 99-02-02 fl  Added "RGBa" mask support
 * 99-02-06 fl  Rewritten.  Added support for masked fill operations.
 * 99-12-08 fl  Fixed matte fill.
 *
 * Copyright (c) Fredrik Lundh 1996-97.
 * Copyright (c) Secret Labs AB 1997-99.
 *
 * See the README file for information on usage and redistribution.
 */

#include "Imaging.h"

#include <math.h>

#define PREPARE_PASTE_LOOP()        \
    int y, y_end, offset;           \
    if (imOut == imIn && dy > sy) { \
        y = ysize - 1;              \
        y_end = -1;                 \
        offset = -1;                \
    } else {                        \
        y = 0;                      \
        y_end = ysize;              \
        offset = 1;                 \
    }

static inline void
paste(
    Imaging imOut,
    Imaging imIn,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* paste opaque region */

    dx *= pixelsize;
    sx *= pixelsize;

    xsize *= pixelsize;

    PREPARE_PASTE_LOOP();
    for (; y != y_end; y += offset) {
        memcpy(imOut->image[y + dy] + dx, imIn->image[y + sy] + sx, xsize);
    }
}

static inline void
paste_mask_1(
    Imaging imOut,
    Imaging imIn,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* paste with mode "1" mask */

    int x;

    PREPARE_PASTE_LOOP();
    if (imOut->image8) {
        int in_i16 = imIn->type == IMAGING_TYPE_I16;
        int out_i16 = imOut->type == IMAGING_TYPE_I16;
        for (; y != y_end; y += offset) {
            UINT8 *out = imOut->image8[y + dy] + dx;
            if (out_i16) {
                out += dx;
            }
            UINT8 *in = imIn->image8[y + sy] + sx;
            if (in_i16) {
                in += sx;
            }
            UINT8 *mask = imMask->image8[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                if (*mask) {
                    *out = *in;
                }
                if (in_i16) {
                    in++;
                }
                if (out_i16) {
                    out++;
                    if (*mask) {
                        *out = *in;
                    }
                }
                out++, in++, mask++;
            }
        }

    } else {
        for (; y != y_end; y += offset) {
            INT32 *out = imOut->image32[y + dy] + dx;
            INT32 *in = imIn->image32[y + sy] + sx;
            UINT8 *mask = imMask->image8[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                if (*mask++) {
                    *out = *in;
                }
                out++, in++;
            }
        }
    }
}

static inline void
paste_mask_L(
    Imaging imOut,
    Imaging imIn,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* paste with mode "L" matte */

    int x;
    unsigned int tmp1;

    PREPARE_PASTE_LOOP();
    if (imOut->image8) {
        int in_i16 = imIn->type == IMAGING_TYPE_I16;
        int out_i16 = imOut->type == IMAGING_TYPE_I16;
        if (!in_i16 && !out_i16) {
            for (; y != y_end; y += offset) {
                UINT8 *out = imOut->image8[y + dy] + dx;
                UINT8 *in = imIn->image8[y + sy] + sx;
                UINT8 *mask = imMask->image8[y + sy] + sx;
                for (x = 0; x < xsize; x++) {
                    *out = BLEND(*mask, *out, *in, tmp1);
                    out++, in++, mask++;
                }
            }
        } else {
            for (; y != y_end; y += offset) {
                UINT8 *out = imOut->image8[y + dy] + dx;
                if (out_i16) {
                    out += dx;
                }
                UINT8 *in = imIn->image8[y + sy] + sx;
                if (in_i16) {
                    in += sx;
                }
                UINT8 *mask = imMask->image8[y + sy] + sx;
                for (x = 0; x < xsize; x++) {
                    *out = BLEND(*mask, *out, *in, tmp1);
                    if (in_i16) {
                        in++;
                    }
                    if (out_i16) {
                        out++;
                        *out = BLEND(*mask, *out, *in, tmp1);
                    }
                    out++, in++, mask++;
                }
            }
        }
    } else {
        for (; y != y_end; y += offset) {
            UINT8 *out = (UINT8 *)(imOut->image32[y + dy] + dx);
            UINT8 *in = (UINT8 *)(imIn->image32[y + sy] + sx);
            UINT8 *mask = (UINT8 *)(imMask->image8[y + sy] + sx);
            for (x = 0; x < xsize; x++) {
                UINT8 a = mask[0];
                out[0] = BLEND(a, out[0], in[0], tmp1);
                out[1] = BLEND(a, out[1], in[1], tmp1);
                out[2] = BLEND(a, out[2], in[2], tmp1);
                out[3] = BLEND(a, out[3], in[3], tmp1);
                out += 4;
                in += 4;
                mask++;
            }
        }
    }
}

static inline void
paste_mask_RGBA(
    Imaging imOut,
    Imaging imIn,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* paste with mode "RGBA" matte */

    int x;
    unsigned int tmp1;

    PREPARE_PASTE_LOOP();
    if (imOut->image8) {
        for (; y != y_end; y += offset) {
            UINT8 *out = imOut->image8[y + dy] + dx;
            UINT8 *in = imIn->image8[y + sy] + sx;
            UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx * 4 + 3;
            for (x = 0; x < xsize; x++) {
                *out = BLEND(*mask, *out, *in, tmp1);
                out++, in++, mask += 4;
            }
        }

    } else {
        for (; y != y_end; y += offset) {
            UINT8 *out = (UINT8 *)(imOut->image32[y + dy] + dx);
            UINT8 *in = (UINT8 *)(imIn->image32[y + sy] + sx);
            UINT8 *mask = (UINT8 *)(imMask->image32[y + sy] + sx);
            for (x = 0; x < xsize; x++) {
                UINT8 a = mask[3];
                out[0] = BLEND(a, out[0], in[0], tmp1);
                out[1] = BLEND(a, out[1], in[1], tmp1);
                out[2] = BLEND(a, out[2], in[2], tmp1);
                out[3] = BLEND(a, out[3], in[3], tmp1);
                out += 4;
                in += 4;
                mask += 4;
            }
        }
    }
}

static inline void
paste_mask_RGBa(
    Imaging imOut,
    Imaging imIn,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* paste with mode "RGBa" matte */

    int x;
    unsigned int tmp1;

    PREPARE_PASTE_LOOP();
    if (imOut->image8) {
        for (; y != y_end; y += offset) {
            UINT8 *out = imOut->image8[y + dy] + dx;
            UINT8 *in = imIn->image8[y + sy] + sx;
            UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx * 4 + 3;
            for (x = 0; x < xsize; x++) {
                *out = PREBLEND(*mask, *out, *in, tmp1);
                out++, in++, mask += 4;
            }
        }

    } else {
        for (; y != y_end; y += offset) {
            UINT8 *out = (UINT8 *)(imOut->image32[y + dy] + dx);
            UINT8 *in = (UINT8 *)(imIn->image32[y + sy] + sx);
            UINT8 *mask = (UINT8 *)(imMask->image32[y + sy] + sx);
            for (x = 0; x < xsize; x++) {
                UINT8 a = mask[3];
                out[0] = PREBLEND(a, out[0], in[0], tmp1);
                out[1] = PREBLEND(a, out[1], in[1], tmp1);
                out[2] = PREBLEND(a, out[2], in[2], tmp1);
                out[3] = PREBLEND(a, out[3], in[3], tmp1);
                out += 4;
                in += 4;
                mask += 4;
            }
        }
    }
}

/*
 * I;16, I and F pixels are single numbers wider than a byte. Blending them
 * with a mask has to work on the whole value, not on each of its bytes.
 */
static inline int
i16_bigendian(Imaging im) {
    return im->mode == IMAGING_MODE_I_16B
#ifdef WORDS_BIGENDIAN
           || im->mode == IMAGING_MODE_I_16N
#endif
        ;
}

static inline double
get_wide(Imaging im, const UINT8 *p) {
    INT32 i;
    FLOAT32 f;
    switch (im->type) {
        case IMAGING_TYPE_I16:
            return i16_bigendian(im) ? (p[0] << 8) + p[1] : p[0] + (p[1] << 8);
        case IMAGING_TYPE_INT32:
            memcpy(&i, p, sizeof(i));
            return i;
        default:
            memcpy(&f, p, sizeof(f));
            return f;
    }
}

static inline void
put_wide(Imaging im, UINT8 *p, double v) {
    INT32 i;
    FLOAT32 f;
    switch (im->type) {
        case IMAGING_TYPE_I16:
            i = v <= 0.0 ? 0 : v >= 65535.0 ? 65535 : (INT32)(v + 0.5);
            if (i16_bigendian(im)) {
                p[0] = (UINT8)(i >> 8);
                p[1] = (UINT8)i;
            } else {
                p[0] = (UINT8)i;
                p[1] = (UINT8)(i >> 8);
            }
            break;
        case IMAGING_TYPE_INT32:
            v = floor(v + 0.5);
            i = v <= INT32_MIN ? INT32_MIN : v >= INT32_MAX ? INT32_MAX : (INT32)v;
            memcpy(p, &i, sizeof(i));
            break;
        default:
            f = (FLOAT32)v;
            memcpy(p, &f, sizeof(f));
            break;
    }
}

static inline double
blend_wide(double out, double in, UINT8 a, int premultiplied) {
    /* return the side that is used as it is, so that a NaN or infinity on
       the ignored side does not leak through a multiplication by zero */
    if (a == 255) {
        return in;
    }
    if (a == 0 && !premultiplied) {
        return out;
    }
    if (premultiplied) {
        return in + out * (255 - a) / 255.0;
    }
    return (in * a + out * (255 - a)) / 255.0;
}

static inline void
paste_mask_wide(
    Imaging imOut,
    Imaging imIn,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* paste an I;16, I or F image with mode "L", "LA", "RGBA" or "RGBa" matte */

    int x;
    /* the alpha is the only band of "L", and the last of the other modes */
    int mask_step = imMask->mode == IMAGING_MODE_L ? 1 : 4;
    int mask_offset = mask_step - 1;
    int premultiplied = imMask->mode == IMAGING_MODE_RGBa;

    PREPARE_PASTE_LOOP();
    for (; y != y_end; y += offset) {
        UINT8 *out = (UINT8 *)imOut->image[y + dy] + dx * pixelsize;
        UINT8 *in = (UINT8 *)imIn->image[y + sy] + sx * pixelsize;
        UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx * mask_step + mask_offset;
        for (x = 0; x < xsize; x++) {
            put_wide(
                imOut,
                out,
                blend_wide(
                    get_wide(imOut, out), get_wide(imIn, in), *mask, premultiplied
                )
            );
            out += pixelsize;
            in += pixelsize;
            mask += mask_step;
        }
    }
}

int
ImagingPaste(
    Imaging imOut, Imaging imIn, Imaging imMask, int dx0, int dy0, int dx1, int dy1
) {
    int64_t xsize, ysize;
    int pixelsize;
    int sx0, sy0;
    ImagingSectionCookie cookie;

    if (!imOut || !imIn) {
        (void)ImagingError_ValueError(NULL);
        return -1;
    }

    pixelsize = imOut->pixelsize;

    xsize = (int64_t)dx1 - dx0;
    ysize = (int64_t)dy1 - dy0;

    if (xsize != imIn->xsize || ysize != imIn->ysize) {
        (void)ImagingError_Mismatch("box must match image size");
        return -1;
    }

    if (pixelsize != imIn->pixelsize) {
        (void)ImagingError_Mismatch("images must have compatible modes");
        return -1;
    }

    if (imMask && (xsize != imMask->xsize || ysize != imMask->ysize)) {
        (void)ImagingError_Mismatch("mask must have the same size as the image");
        return -1;
    }

    /* Determine which region to copy */
    sx0 = sy0 = 0;
    if (dx0 < 0) {
        xsize += dx0, sx0 = -dx0, dx0 = 0;
    }
    if (dx0 + xsize > imOut->xsize) {
        xsize = imOut->xsize - dx0;
    }
    if (dy0 < 0) {
        ysize += dy0, sy0 = -dy0, dy0 = 0;
    }
    if (dy0 + ysize > imOut->ysize) {
        ysize = imOut->ysize - dy0;
    }

    if (xsize <= 0 || ysize <= 0) {
        return 0;
    }

    if (!imMask) {
        ImagingSectionEnter(&cookie);
        paste(imOut, imIn, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_1) {
        ImagingSectionEnter(&cookie);
        paste_mask_1(imOut, imIn, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (
        imOut->type != IMAGING_TYPE_UINT8 &&
        (imMask->mode == IMAGING_MODE_L || imMask->mode == IMAGING_MODE_LA ||
         imMask->mode == IMAGING_MODE_RGBA || imMask->mode == IMAGING_MODE_RGBa)
    ) {
        ImagingSectionEnter(&cookie);
        paste_mask_wide(
            imOut, imIn, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize
        );
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_L) {
        ImagingSectionEnter(&cookie);
        paste_mask_L(imOut, imIn, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_LA || imMask->mode == IMAGING_MODE_RGBA) {
        ImagingSectionEnter(&cookie);
        paste_mask_RGBA(
            imOut, imIn, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize
        );
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_RGBa) {
        ImagingSectionEnter(&cookie);
        paste_mask_RGBa(
            imOut, imIn, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize
        );
        ImagingSectionLeave(&cookie);
    } else {
        (void)ImagingError_ValueError("bad transparency mask");
        return -1;
    }

    return 0;
}

static inline void
fill(
    Imaging imOut, const UINT8 *ink, int dx, int dy, int xsize, int ysize, int pixelsize
) {
    /* fill opaque region */

    int x, y;
    UINT8 ink8 = 0;
    INT32 ink32 = 0L;

    memcpy(&ink32, ink, pixelsize);
    memcpy(&ink8, ink, sizeof(ink8));

    if (pixelsize == 1 || ink32 == 0L) {
        dx *= pixelsize;
        xsize *= pixelsize;
        for (y = 0; y < ysize; y++) {
            memset(imOut->image[y + dy] + dx, ink8, xsize);
        }

    } else if (imOut->image8) {
        /* I;16: copy the ink bytes as they are (ImagingFill2 already
           swapped them into the mode's byte order). */
        dx *= pixelsize;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = (UINT8 *)imOut->image[y + dy] + dx;
            for (x = 0; x < xsize; x++, out += pixelsize) {
                memcpy(out, ink, pixelsize);
            }
        }

    } else {
#if defined _WIN32 && !defined _WIN64
        int i;
        dx *= pixelsize;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = (UINT8 *)imOut->image[y + dy] + dx;
            for (x = 0; x < xsize; x++) {
                for (i = 0; i < pixelsize; i++) {
                    *out++ = ink[i];
                }
            }
        }
#else
        for (y = 0; y < ysize; y++) {
            INT32 *out = imOut->image32[y + dy] + dx;
            for (x = 0; x < xsize; x++) {
                out[x] = ink32;
            }
        }
#endif
    }
}

static inline void
fill_mask_1(
    Imaging imOut,
    const UINT8 *ink,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* fill with mode "1" mask */

    int x, y;

    if (imOut->image8) {
        int i16 = imOut->type == IMAGING_TYPE_I16;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = imOut->image8[y + dy] + dx;
            if (i16) {
                out += dx;
            }
            UINT8 *mask = imMask->image8[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                if (*mask++) {
                    out[0] = ink[0];
                    if (i16) {
                        out[1] = ink[1];
                    }
                }
                out += pixelsize;
            }
        }
    } else {
        INT32 ink32 = 0L;
        memcpy(&ink32, ink, pixelsize);
        for (y = 0; y < ysize; y++) {
            INT32 *out = imOut->image32[y + dy] + dx;
            UINT8 *mask = imMask->image8[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                if (*mask++) {
                    *out = ink32;
                }
                out++;
            }
        }
    }
}

static inline void
fill_mask_L(
    Imaging imOut,
    const UINT8 *ink,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* fill with mode "L" matte */

    int x, y, i;
    unsigned int tmp1;

    if (imOut->image8) {
        for (y = 0; y < ysize; y++) {
            UINT8 *out = imOut->image8[y + dy] + dx;
            UINT8 *mask = imMask->image8[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                *out = BLEND(*mask, *out, ink[0], tmp1);
                out++, mask++;
            }
        }

    } else {
        int alpha_channel =
            imOut->mode == IMAGING_MODE_RGBa || imOut->mode == IMAGING_MODE_RGBA ||
            imOut->mode == IMAGING_MODE_La || imOut->mode == IMAGING_MODE_LA ||
            imOut->mode == IMAGING_MODE_PA;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = (UINT8 *)imOut->image[y + dy] + dx * pixelsize;
            UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                for (i = 0; i < pixelsize; i++) {
                    UINT8 channel_mask = *mask;
                    if (alpha_channel && i != 3 && channel_mask != 0) {
                        channel_mask =
                            255 - (255 - channel_mask) * (1 - (255 - out[3]) / 255);
                    }
                    out[i] = BLEND(channel_mask, out[i], ink[i], tmp1);
                }
                out += pixelsize;
                mask++;
            }
        }
    }
}

static inline void
fill_mask_RGBA(
    Imaging imOut,
    const UINT8 *ink,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* fill with mode "RGBA" matte */

    int x, y, i;
    unsigned int tmp1;

    if (imOut->image8) {
        sx = sx * 4 + 3;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = imOut->image8[y + dy] + dx;
            UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                *out = BLEND(*mask, *out, ink[0], tmp1);
                out++, mask += 4;
            }
        }

    } else {
        dx *= pixelsize;
        sx = sx * 4 + 3;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = (UINT8 *)imOut->image[y + dy] + dx;
            UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                for (i = 0; i < pixelsize; i++) {
                    *out = BLEND(*mask, *out, ink[i], tmp1);
                    out++;
                }
                mask += 4;
            }
        }
    }
}

static inline void
fill_mask_RGBa(
    Imaging imOut,
    const UINT8 *ink,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* fill with mode "RGBa" matte */

    int x, y, i;
    unsigned int tmp1;

    if (imOut->image8) {
        sx = sx * 4 + 3;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = imOut->image8[y + dy] + dx;
            UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                *out = PREBLEND(*mask, *out, ink[0], tmp1);
                out++, mask += 4;
            }
        }

    } else {
        dx *= pixelsize;
        sx = sx * 4 + 3;
        for (y = 0; y < ysize; y++) {
            UINT8 *out = (UINT8 *)imOut->image[y + dy] + dx;
            UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx;
            for (x = 0; x < xsize; x++) {
                for (i = 0; i < pixelsize; i++) {
                    *out = PREBLEND(*mask, *out, ink[i], tmp1);
                    out++;
                }
                mask += 4;
            }
        }
    }
}

static inline void
fill_mask_wide(
    Imaging imOut,
    const UINT8 *ink,
    Imaging imMask,
    int dx,
    int dy,
    int sx,
    int sy,
    int xsize,
    int ysize,
    int pixelsize
) {
    /* fill an I;16, I or F image with mode "L", "RGBA" or "RGBa" matte */

    int x, y;
    int mask_step = imMask->mode == IMAGING_MODE_L ? 1 : 4;
    int mask_offset = mask_step - 1;
    int premultiplied = imMask->mode == IMAGING_MODE_RGBa;
    double value = get_wide(imOut, ink);

    for (y = 0; y < ysize; y++) {
        UINT8 *out = (UINT8 *)imOut->image[y + dy] + dx * pixelsize;
        UINT8 *mask = (UINT8 *)imMask->image[y + sy] + sx * mask_step + mask_offset;
        for (x = 0; x < xsize; x++) {
            put_wide(
                imOut,
                out,
                blend_wide(get_wide(imOut, out), value, *mask, premultiplied)
            );
            out += pixelsize;
            mask += mask_step;
        }
    }
}

int
ImagingFill2(
    Imaging imOut, const void *ink, Imaging imMask, int dx0, int dy0, int dx1, int dy1
) {
    ImagingSectionCookie cookie;
    int64_t xsize, ysize;
    int pixelsize;
    int sx0, sy0;

    if (!imOut || !ink) {
        (void)ImagingError_ValueError(NULL);
        return -1;
    }

    pixelsize = imOut->pixelsize;

    UINT8 ink16[4] = {0};
    if (imOut->type == IMAGING_TYPE_I16) {
        /* getink() gives I;16 ink in little endian order, whatever the mode */
        const UINT8 *ink8 = ink;
        if (i16_bigendian(imOut)) {
            ink16[0] = ink8[1];
            ink16[1] = ink8[0];
        } else {
            ink16[0] = ink8[0];
            ink16[1] = ink8[1];
        }
        ink = ink16;
    }

    xsize = (int64_t)dx1 - dx0;
    ysize = (int64_t)dy1 - dy0;

    if (imMask && (xsize != imMask->xsize || ysize != imMask->ysize)) {
        (void)ImagingError_Mismatch("mask must have the same size as the image");
        return -1;
    }

    /* Determine which region to fill */
    sx0 = sy0 = 0;
    if (dx0 < 0) {
        xsize += dx0;
        if (xsize <= 0) {
            return 0;
        }
        sx0 = -dx0, dx0 = 0;
    }
    if (dx0 + xsize > imOut->xsize) {
        xsize = imOut->xsize - dx0;
    }
    if (dy0 < 0) {
        ysize += dy0;
        if (ysize <= 0) {
            return 0;
        }
        sy0 = -dy0, dy0 = 0;
    }
    if (dy0 + ysize > imOut->ysize) {
        ysize = imOut->ysize - dy0;
    }

    if (xsize <= 0 || ysize <= 0) {
        return 0;
    }

    if (!imMask) {
        ImagingSectionEnter(&cookie);
        fill(imOut, ink, dx0, dy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_1) {
        ImagingSectionEnter(&cookie);
        fill_mask_1(imOut, ink, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (
        imOut->type != IMAGING_TYPE_UINT8 &&
        (imMask->mode == IMAGING_MODE_L || imMask->mode == IMAGING_MODE_RGBA ||
         imMask->mode == IMAGING_MODE_RGBa)
    ) {
        ImagingSectionEnter(&cookie);
        fill_mask_wide(imOut, ink, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_L) {
        ImagingSectionEnter(&cookie);
        fill_mask_L(imOut, ink, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_RGBA) {
        ImagingSectionEnter(&cookie);
        fill_mask_RGBA(imOut, ink, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else if (imMask->mode == IMAGING_MODE_RGBa) {
        ImagingSectionEnter(&cookie);
        fill_mask_RGBa(imOut, ink, imMask, dx0, dy0, sx0, sy0, xsize, ysize, pixelsize);
        ImagingSectionLeave(&cookie);
    } else {
        (void)ImagingError_ValueError("bad transparency mask");
        return -1;
    }

    return 0;
}
