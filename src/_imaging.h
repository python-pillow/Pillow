/* Private to the _imaging extension. */
#pragma once

#include "pytypes.h"

typedef struct {
    PyTypeObject *image_type;
    PyTypeObject *font_type;
    PyTypeObject *draw_type;
    PyTypeObject *pixel_access_type;
    PyTypeObject *encoder_type;
    PyTypeObject *decoder_type;
    PyTypeObject *path_type;
    PyTypeObject *outline_type;
#ifdef _WIN32
    PyTypeObject *display_type;
#endif
} ImagingState;

static inline ImagingState *
get_imaging_state(PyObject *module) {
    return PyModule_GetState(module);
}

/* All of the extension's types are final. */
static inline ImagingState *
get_imaging_type_state(PyTypeObject *type) {
    return PyType_GetModuleState(type);
}

extern PyType_Spec ImagingEncoder_spec;
extern PyType_Spec ImagingDecoder_spec;
extern PyType_Spec Path_spec;
extern PyType_Spec Outline_spec;
#ifdef _WIN32
extern PyType_Spec ImagingDisplay_spec;
#endif

extern PyObject *
PyImagingNew(PyTypeObject *type, Imaging im);

extern int
PyImaging_VisitBuffer(Imaging im, visitproc visit, void *arg);

extern Imaging
PyImaging_AsImaging(PyTypeObject *type, PyObject *op);

extern Py_ssize_t
PyPath_Flatten(PyTypeObject *type, PyObject *data, double **pxy);

extern ImagingOutline
PyOutline_AsOutline(PyTypeObject *type, PyObject *outline);
