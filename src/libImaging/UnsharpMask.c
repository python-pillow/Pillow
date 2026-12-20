/* PILusm, a gaussian blur and unsharp masking library for PIL
   By Kevin Cazabon, copyright 2003
   kevin_cazabon@hotmail.com
   kevin@cazabon.com */

/* Originally released under LGPL.  Graciously donated to PIL
   for distribution under the standard PIL license in 2009." */

#include "Imaging.h"

static inline UINT8
clip8(int in) {
    if (in >= 255) {
        return 255;
    }
    if (in <= 0) {
        return 0;
    }
    return (UINT8)in;
}

Imaging
ImagingUnsharpMask(
    Imaging imOut, Imaging imIn, float radius, int percent, int threshold
) {
    ImagingSectionCookie cookie;
    Imaging result;

    int x, y, diff;

    if (imIn->type != IMAGING_TYPE_UINT8) {
        return ImagingError_ModeError(
            "only modes 1, L, LA, La, P, PA, RGB, RGBX, RGBA, CMYK, YCbCr, LAB or HSV "
            "supported"
        );
    }

    /* First, do a gaussian blur on the image, putting results in imOut
       temporarily. All other format checks are in gaussian blur. */
    result = ImagingGaussianBlur(imOut, imIn, radius, radius, 3);
    if (!result) {
        return NULL;
    }

    /* Now, go through each pixel, compare "normal" pixel to blurred
       pixel. If the difference is more than threshold values, apply
       the OPPOSITE correction to the amount of blur, multiplied by
       percent. */

    ImagingSectionEnter(&cookie);

    for (y = 0; y < imIn->ysize; y++) {
        UINT8 *lineIn = imIn->rows_u8[y];
        UINT8 *lineOut = imOut->rows_u8[y];
        for (x = 0; x < imIn->linesize; x++) {
            /* compare in/out pixels, apply sharpening */
            diff = lineIn[x] - lineOut[x];
            if (abs(diff) > threshold) {
                /* add the diff*percent to the original pixel */
                lineOut[x] = clip8(lineIn[x] + diff * percent / 100);
            } else {
                /* new pixel is the same as imIn */
                lineOut[x] = lineIn[x];
            }
        }
    }

    ImagingSectionLeave(&cookie);

    return imOut;
}
