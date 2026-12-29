/*
 * The Python Imaging Library
 * $Id$
 *
 * platform declarations for the imaging core library
 *
 * Copyright (c) Fredrik Lundh 1995-2003.
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>

/* On 3.12 and 3.13, repeated isolated imports of standard library modules
   used by Pillow (including datetime) can crash across interpreter lifetimes. */
#if PY_VERSION_HEX >= 0x030E0000 && defined(Py_mod_multiple_interpreters) && \
    !defined(PYPY_VERSION)
#define PILLOW_PER_INTERPRETER_GIL
#endif

/* A process-wide resource is not protected by an interpreter's GIL.
   Per-image locks are still only needed on free-threaded builds. */
#if defined(Py_GIL_DISABLED) || defined(PILLOW_PER_INTERPRETER_GIL)
#define IMAGING_SHARED_MUTEX
#define SHARED_MUTEX_LOCK(m) PyMutex_Lock(m)
#define SHARED_MUTEX_UNLOCK(m) PyMutex_Unlock(m)
#else
#define SHARED_MUTEX_LOCK(m)
#define SHARED_MUTEX_UNLOCK(m)
#endif

#if defined(_WIN32) || defined(__CYGWIN__) /* WIN */

#define WIN32_LEAN_AND_MEAN
#include <Windows.h>

#ifdef __CYGWIN__
#undef _WIN64
#undef _WIN32
#undef __WIN32__
#undef WIN32
#endif

#else /* not WIN */
/* For System that are not Windows, we'll need to define these. */
/* We have to define them instead of using typedef because the JPEG lib also
   defines their own types with the same names, so we need to be able to undef
   ours before including the JPEG code. */

#include <stdint.h>

#define INT8 int8_t
#define UINT8 uint8_t
#define INT16 int16_t
#define UINT16 uint16_t
#define INT32 int32_t
#define UINT32 uint32_t

#endif /* not WIN */

/* assume IEEE; tweak if necessary (patches are welcome) */
#define FLOAT16 UINT16
#define FLOAT32 float
#define FLOAT64 double

#ifdef _MSC_VER
typedef signed __int64 int64_t;
#endif

#ifdef __GNUC__
#define GCC_VERSION (__GNUC__ * 10000 + __GNUC_MINOR__ * 100 + __GNUC_PATCHLEVEL__)
#endif
