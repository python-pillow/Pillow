/*
 * The Python Imaging Library.
 * $Id: //modules/pil/libImaging/Tiff.h#1 $
 *
 * declarations for the LibTiff-based Group3 and Group4 decoder
 *
 */

#ifndef _TIFFIO_
#include <tiffio.h>
#endif
#ifndef _TIFF_
#include <tiff.h>
#endif

#ifndef _PIL_LIBTIFF_
#define _PIL_LIBTIFF_

typedef struct {
    tdata_t data; /* tdata_t == void* */
    toff_t loc;   /* toff_t == uint32 */
    tsize_t size; /* tsize_t == int32 */
    int fp;
    uint32_t ifd; /* offset of the ifd, used for multipage
                   * Should be uint32 for libtiff 3.9.x
                   * uint64 for libtiff 4.0.x
                   */
    uint32_t expected_tile_width;
    uint32_t expected_tile_length;
    TIFF *tiff; /* Used in write */
    toff_t eof;
    int flrealloc; /* may we realloc */
} TIFFSTATE;

/* Convert C file descriptor to WinApi HFILE if LibTiff was compiled with tif_win32.c
 *
 * This cast is safe, as the top 32-bits of HFILE are guaranteed to be zero,
 * see
 * https://learn.microsoft.com/en-us/windows/win32/winprog64/interprocess-communication
 */
#ifndef USE_WIN32_FILEIO
#define fd_to_tiff_fd(fd) (fd)
#else
#define fd_to_tiff_fd(fd) ((int)_get_osfhandle(fd))
#endif

tsize_t
_tiffReadProc(thandle_t hdata, tdata_t buf, tsize_t size);
tsize_t
_tiffWriteProc(thandle_t hdata, tdata_t buf, tsize_t size);
toff_t
_tiffSeekProc(thandle_t hdata, toff_t off, int whence);
int
_tiffCloseProc(thandle_t hdata);
toff_t
_tiffSizeProc(thandle_t hdata);
int
_tiffMapProc(thandle_t hdata, tdata_t *pbase, toff_t *psize);
int
_tiffNullMapProc(thandle_t hdata, tdata_t *pbase, toff_t *psize);
void
_tiffUnmapProc(thandle_t hdata, tdata_t base, toff_t size);

extern TIFF *
ImagingLibTiffOpen(
    ImagingCodecState state, const char *filename, const char *mode, TIFFMapFileProc map
);
extern int
ImagingLibTiffInit(
    ImagingCodecState state,
    int fp,
    uint32_t offset,
    uint32_t expected_tile_width,
    uint32_t expected_tile_length
);
extern int
ImagingLibTiffEncodeInit(ImagingCodecState state, char *filename, int fp);
extern void
ImagingLibTiffEncodeCleanup(ImagingCodecState state);
extern int
ImagingLibTiffWriteTags(TIFFSTATE *clientstate, PyObject *tags, PyObject *types);

#endif
