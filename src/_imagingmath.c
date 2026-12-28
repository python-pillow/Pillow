/*
 * The Python Imaging Library
 *
 * a simple math add-on for the Python Imaging Library
 *
 * history:
 * 1999-02-15 fl   Created
 * 2005-05-05 fl   Simplified and cleaned up for PIL 1.1.6
 *
 * Copyright (c) 1999-2005 by Secret Labs AB
 * Copyright (c) 2005 by Fredrik Lundh
 *
 * See the README file for information on usage and redistribution.
 */

#include <Python.h>

#include "libImaging/Imaging.h"

#include <stdint.h>
#include <math.h>
#include <float.h>

#define MATH_FUNC_UNOP_MAGIC "Pillow Math unary func"
#define MATH_FUNC_BINOP_MAGIC "Pillow Math binary func"

// Contract: `out` is the same size and type as `im1`,
//           and a different image.
#define UNOP(name, op, type)                           \
    static void name(Imaging out, Imaging im1) {       \
        int xsize = out->xsize;                        \
        for (int y = 0; y < out->ysize; y++) {         \
            type *restrict p0 = (type *)out->image[y]; \
            type *restrict p1 = (type *)im1->image[y]; \
            for (int x = 0; x < xsize; x++) {          \
                *p0 = op(*p1);                         \
                p0++;                                  \
                p1++;                                  \
            }                                          \
        }                                              \
    }

#define BINOP(name, op, type)                                 \
    static void name(Imaging out, Imaging im1, Imaging im2) { \
        int xsize = out->xsize;                               \
        for (int y = 0; y < out->ysize; y++) {                \
            type *restrict p0 = (type *)out->image[y];        \
            type *restrict p1 = (type *)im1->image[y];        \
            type *restrict p2 = (type *)im2->image[y];        \
            for (int x = 0; x < xsize; x++) {                 \
                *p0 = op(*p1, *p2);                           \
                p0++;                                         \
                p1++;                                         \
                p2++;                                         \
            }                                                 \
        }                                                     \
    }

static int
neg_i(int v1) {
    if (v1 == INT32_MIN) {
        PyErr_SetString(PyExc_ValueError, "value too large");
        return 0;
    }
    return -v1;
}
#define NEG_I(v1) neg_i(v1)
#define NEG_F(v1) -(v1)
#define INVERT(v1) ~(v1)

static int
add_sub_mul(int v1, int v2, int which) {
    int64_t result;
    if (which == 0) {
        result = (int64_t)v1 + v2;
    } else if (which == 1) {
        result = (int64_t)v1 - v2;
    } else {
        result = (int64_t)v1 * v2;
    }
    if (result < INT32_MIN || result > INT32_MAX) {
        PyErr_SetString(PyExc_ValueError, "value too large");
        return 0;
    }
    return (int)result;
}
#define ADD_I(v1, v2) add_sub_mul(v1, v2, 0)
#define ADD_F(v1, v2) (v1) + (v2)
#define SUB_I(v1, v2) add_sub_mul(v1, v2, 1)
#define SUB_F(v1, v2) (v1) - (v2)
#define MUL_I(v1, v2) add_sub_mul(v1, v2, 2)
#define MUL_F(v1, v2) (v1) * (v2)

#define MINOP(v1, v2) ((v1) < (v2)) ? (v1) : (v2)
#define MAXOP(v1, v2) ((v1) > (v2)) ? (v1) : (v2)

#define AND(v1, v2) (v1) & (v2)
#define OR(v1, v2) (v1) | (v2)
#define XOR(v1, v2) (v1) ^ (v2)

static int
diff_i(int v1, int v2) {
    int64_t result = (int64_t)v1 - v2;
    if (result < 0) {
        result = -result;
    }
    if (result > INT32_MAX) {
        PyErr_SetString(PyExc_ValueError, "value too large");
        return 0;
    }
    return (int)result;
}

static int
shift(int v1, int v2, int left) {
    if (v2 < 0) {
        PyErr_SetString(PyExc_ValueError, "negative shift count");
        return 0;
    } else if (v2 >= 32) {
        PyErr_SetString(PyExc_ValueError, "shift count too large");
        return 0;
    }
    if (!left) {
        return v1 >> v2;
    }
    int64_t result = (int64_t)v1 * ((int64_t)1 << v2);
    if (result < INT32_MIN || result > INT32_MAX) {
        PyErr_SetString(PyExc_ValueError, "value too large");
        return 0;
    }
    return (int)result;
}
#define LSHIFT(v1, v2) shift(v1, v2, 1)
#define RSHIFT(v1, v2) shift(v1, v2, 0)

static int
abs_i(int v1) {
    if (v1 == INT32_MIN) {
        PyErr_SetString(PyExc_ValueError, "value too large");
        return 0;
    }
    return abs(v1);
}
#define ABS_I(v1) abs_i(v1)
#define ABS_F(v1) fabs(v1)

/* --------------------------------------------------------------------
 * some day, we should add FPE protection mechanisms.  see pyfpe.h for
 * details.
 *
 * PyFPE_START_PROTECT("Error in foobar", return 0)
 * PyFPE_END_PROTECT(result)
 */

/* Handle potential overflow of INT32_MIN / -1 */
#define DIV_I(v1, v2) \
    ((v2) == 0) ? 0 : ((v2) == -1 && (v1) == INT32_MIN) ? INT32_MIN : (v1) / (v2)
#define DIV_F(v1, v2) ((v2) == 0.0F) ? 0.0F : (v1) / (v2)

#define MOD_I(v1, v2) ((v2) == 0 || (v2) == -1) ? 0 : (v1) % (v2)
#define MOD_F(v1, v2) ((v2) == 0.0F) ? 0.0F : fmod((v1), (v2))

static int
powi(int x, int y) {
    errno = 0;
    double v = round(pow(x, y));
    if (errno == EDOM) {
        return 0;
    }
    return v < INT32_MIN ? INT32_MIN : (v > INT32_MAX ? INT32_MAX : (int)v);
}

#define POW_I(v1, v2) powi(v1, v2)
#define POW_F(v1, v2) powf(v1, v2) /* FIXME: EDOM handling */

#define DIFF_I(v1, v2) diff_i(v1, v2)
#define DIFF_F(v1, v2) fabs((v1) - (v2))

#define EQ(v1, v2) (v1) == (v2)
#define NE(v1, v2) (v1) != (v2)
#define LT(v1, v2) (v1) < (v2)
#define LE(v1, v2) (v1) <= (v2)
#define GT(v1, v2) (v1) > (v2)
#define GE(v1, v2) (v1) >= (v2)

UNOP(abs_I, ABS_I, INT32)
UNOP(neg_I, NEG_I, INT32)

BINOP(add_I, ADD_I, INT32)
BINOP(sub_I, SUB_I, INT32)
BINOP(mul_I, MUL_I, INT32)
BINOP(div_I, DIV_I, INT32)
BINOP(mod_I, MOD_I, INT32)
BINOP(pow_I, POW_I, INT32)
BINOP(diff_I, DIFF_I, INT32)

UNOP(invert_I, INVERT, INT32)
BINOP(and_I, AND, INT32)
BINOP(or_I, OR, INT32)
BINOP(xor_I, XOR, INT32)
BINOP(lshift_I, LSHIFT, INT32)
BINOP(rshift_I, RSHIFT, INT32)

BINOP(min_I, MINOP, INT32)
BINOP(max_I, MAXOP, INT32)

BINOP(eq_I, EQ, INT32)
BINOP(ne_I, NE, INT32)
BINOP(lt_I, LT, INT32)
BINOP(le_I, LE, INT32)
BINOP(gt_I, GT, INT32)
BINOP(ge_I, GE, INT32)

UNOP(abs_F, ABS_F, FLOAT32)
UNOP(neg_F, NEG_F, FLOAT32)

BINOP(add_F, ADD_F, FLOAT32)
BINOP(sub_F, SUB_F, FLOAT32)
BINOP(mul_F, MUL_F, FLOAT32)
BINOP(div_F, DIV_F, FLOAT32)
BINOP(mod_F, MOD_F, FLOAT32)
BINOP(pow_F, POW_F, FLOAT32)
BINOP(diff_F, DIFF_F, FLOAT32)

BINOP(min_F, MINOP, FLOAT32)
BINOP(max_F, MAXOP, FLOAT32)

BINOP(eq_F, EQ, FLOAT32)
BINOP(ne_F, NE, FLOAT32)
BINOP(lt_F, LT, FLOAT32)
BINOP(le_F, LE, FLOAT32)
BINOP(gt_F, GT, FLOAT32)
BINOP(ge_F, GE, FLOAT32)

/**
 * Apply an unary operation to the input image and store the result in the output image.
 * The output image MUST be disparate from the input image,
 * otherwise the result will be undefined.
 *
 * Python arguments:
 * * op: A Capsule containing a pointer to the unary operation function.
 * * i0: A Capsule containing a pointer to the output Imaging object.
 * * i1: A Capsule containing a pointer to the input Imaging object.
 */
static PyObject *
_unop(PyObject *self, PyObject *args) {
    Imaging out;
    Imaging im1;
    void (*unop)(Imaging, Imaging);

    PyObject *op, *i0, *i1;
    if (!PyArg_ParseTuple(args, "OOO", &op, &i0, &i1)) {
        return NULL;
    }

    if (!PyCapsule_IsValid(op, MATH_FUNC_UNOP_MAGIC)) {
        PyErr_Format(PyExc_TypeError, "Expected '%s' Capsule", MATH_FUNC_UNOP_MAGIC);
        return NULL;
    }
    if (!PyCapsule_IsValid(i0, IMAGING_MAGIC) ||
        !PyCapsule_IsValid(i1, IMAGING_MAGIC)) {
        PyErr_Format(PyExc_TypeError, "Expected '%s' Capsule", IMAGING_MAGIC);
        return NULL;
    }

    unop = (void *)PyCapsule_GetPointer(op, MATH_FUNC_UNOP_MAGIC);
    if (!unop) {
        return NULL;
    }
    out = (Imaging)PyCapsule_GetPointer(i0, IMAGING_MAGIC);
    if (!out) {
        return NULL;
    }
    im1 = (Imaging)PyCapsule_GetPointer(i1, IMAGING_MAGIC);
    if (!im1) {
        return NULL;
    }

    unop(out, im1);
    if (PyErr_Occurred()) {
        return NULL;
    }

    Py_RETURN_NONE;
}

/**
 * Apply the given binary operation to the two input images and store the result in the
 * output image.
 * The output image MUST be disparate from the input images,
 * otherwise the result will be undefined.
 *
 * Python arguments:
 * * op: A Capsule containing a pointer to the binary operation function.
 * * i0: A Capsule containing a pointer to the output Imaging object.
 * * i1: A Capsule containing a pointer to the first input Imaging object.
 * * i2: A Capsule containing a pointer to the second input Imaging object.
 */
static PyObject *
_binop(PyObject *self, PyObject *args) {
    Imaging out;
    Imaging im1;
    Imaging im2;
    void (*binop)(Imaging, Imaging, Imaging);

    PyObject *op, *i0, *i1, *i2;
    if (!PyArg_ParseTuple(args, "OOOO", &op, &i0, &i1, &i2)) {
        return NULL;
    }

    if (!PyCapsule_IsValid(op, MATH_FUNC_BINOP_MAGIC)) {
        PyErr_Format(PyExc_TypeError, "Expected '%s' Capsule", MATH_FUNC_BINOP_MAGIC);
        return NULL;
    }
    if (!PyCapsule_IsValid(i0, IMAGING_MAGIC) ||
        !PyCapsule_IsValid(i1, IMAGING_MAGIC) ||
        !PyCapsule_IsValid(i2, IMAGING_MAGIC)) {
        PyErr_Format(PyExc_TypeError, "Expected '%s' Capsule", IMAGING_MAGIC);
        return NULL;
    }

    binop = (void *)PyCapsule_GetPointer(op, MATH_FUNC_BINOP_MAGIC);
    if (!binop) {
        return NULL;
    }
    out = (Imaging)PyCapsule_GetPointer(i0, IMAGING_MAGIC);
    if (!out) {
        return NULL;
    }
    im1 = (Imaging)PyCapsule_GetPointer(i1, IMAGING_MAGIC);
    if (!im1) {
        return NULL;
    }
    im2 = (Imaging)PyCapsule_GetPointer(i2, IMAGING_MAGIC);
    if (!im2) {
        return NULL;
    }

    binop(out, im1, im2);
    if (PyErr_Occurred()) {
        return NULL;
    }

    Py_RETURN_NONE;
}

static PyMethodDef _functions[] = {
    {"unop", _unop, 1}, {"binop", _binop, 1}, {NULL, NULL}
};

static void
install_unary(PyObject *d, char *name, void *func) {
    PyObject *v = PyCapsule_New(func, MATH_FUNC_UNOP_MAGIC, NULL);
    if (v) {
        PyDict_SetItemString(d, name, v);
        Py_DECREF(v);
    }
}

static void
install_binary(PyObject *d, char *name, void *func) {
    PyObject *v = PyCapsule_New(func, MATH_FUNC_BINOP_MAGIC, NULL);
    if (v) {
        PyDict_SetItemString(d, name, v);
        Py_DECREF(v);
    }
}

static int
setup_module(PyObject *m) {
    PyObject *d = PyModule_GetDict(m);

    install_unary(d, "abs_I", abs_I);
    install_unary(d, "neg_I", neg_I);
    install_binary(d, "add_I", add_I);
    install_binary(d, "sub_I", sub_I);
    install_binary(d, "diff_I", diff_I);
    install_binary(d, "mul_I", mul_I);
    install_binary(d, "div_I", div_I);
    install_binary(d, "mod_I", mod_I);
    install_binary(d, "min_I", min_I);
    install_binary(d, "max_I", max_I);
    install_binary(d, "pow_I", pow_I);

    install_unary(d, "invert_I", invert_I);
    install_binary(d, "and_I", and_I);
    install_binary(d, "or_I", or_I);
    install_binary(d, "xor_I", xor_I);
    install_binary(d, "lshift_I", lshift_I);
    install_binary(d, "rshift_I", rshift_I);

    install_binary(d, "eq_I", eq_I);
    install_binary(d, "ne_I", ne_I);
    install_binary(d, "lt_I", lt_I);
    install_binary(d, "le_I", le_I);
    install_binary(d, "gt_I", gt_I);
    install_binary(d, "ge_I", ge_I);

    install_unary(d, "abs_F", abs_F);
    install_unary(d, "neg_F", neg_F);
    install_binary(d, "add_F", add_F);
    install_binary(d, "sub_F", sub_F);
    install_binary(d, "diff_F", diff_F);
    install_binary(d, "mul_F", mul_F);
    install_binary(d, "div_F", div_F);
    install_binary(d, "mod_F", mod_F);
    install_binary(d, "min_F", min_F);
    install_binary(d, "max_F", max_F);
    install_binary(d, "pow_F", pow_F);

    install_binary(d, "eq_F", eq_F);
    install_binary(d, "ne_F", ne_F);
    install_binary(d, "lt_F", lt_F);
    install_binary(d, "le_F", le_F);
    install_binary(d, "gt_F", gt_F);
    install_binary(d, "ge_F", ge_F);

    return 0;
}

static PyModuleDef_Slot slots[] = {
    {Py_mod_exec, setup_module},
#ifdef Py_GIL_DISABLED
    {Py_mod_gil, Py_MOD_GIL_NOT_USED},
#endif
    {0, NULL}
};

PyMODINIT_FUNC
PyInit__imagingmath(void) {
    static PyModuleDef module_def = {
        PyModuleDef_HEAD_INIT,
        .m_name = "_imagingmath",
        .m_methods = _functions,
        .m_slots = slots
    };

    return PyModuleDef_Init(&module_def);
}
