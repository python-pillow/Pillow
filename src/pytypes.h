/* Private heap types, owned by a single extension module instance. */
#pragma once

#include <Python.h>

/* Like the former static types, these cannot be modified, subclassed or
   instantiated directly from Python. */
#define PIL_TYPE_FLAGS                               \
    (Py_TPFLAGS_DEFAULT | Py_TPFLAGS_IMMUTABLETYPE | \
     Py_TPFLAGS_DISALLOW_INSTANTIATION | Py_TPFLAGS_HAVE_GC)

static inline int
PIL_create_type(PyObject *module, PyTypeObject **type, PyType_Spec *spec) {
    *type = (PyTypeObject *)PyType_FromModuleAndSpec(module, spec, NULL);
    return *type ? 0 : -1;
}

static inline void *
PIL_alloc(PyTypeObject *type) {
    return type->tp_alloc(type, 0);
}

/* For instances with no other references to Python objects. */
static inline int
PIL_traverse(PyObject *self, visitproc visit, void *arg) {
    Py_VISIT(Py_TYPE(self));
    return 0;
}

/* Call after untracking the instance and releasing its resources. */
static inline void
PIL_free(void *self) {
    PyTypeObject *type = Py_TYPE((PyObject *)self);
    type->tp_free(self);
    Py_DECREF(type);
}
