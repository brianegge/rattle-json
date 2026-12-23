// The Python module `rattle_json`. No proof covers this file: it is trusted, and only tested.
// It uses the limited API, so one build serves CPython 3.12 and later.

#define PY_SSIZE_T_CLEAN
#define Py_LIMITED_API 0x030C0000
#include <Python.h>
#include <stdbool.h>
#include <stdint.h>

// The writer and the parser have the same limit. This one bounds the shim's own recursion.
#define MAX_DEPTH 254

typedef struct Builder Builder;
typedef struct Value Value;
typedef struct Text Text;
typedef struct {
    uint32_t problem;
    size_t offset;
} Failure;

// python/src/lib.rt. A slice is two arguments: an address and a length.
Builder *rj_builder(void);
void rj_builder_free(Builder *);
void rj_put_null(Builder *);
void rj_put_bool(Builder *, bool);
void rj_put_int(Builder *, int64_t);
void rj_put_float(Builder *, double);
bool rj_put_str(Builder *, const uint8_t *, size_t);
bool rj_close_array(Builder *, size_t);
bool rj_close_object(Builder *, size_t);
Text *rj_write(const Builder *);
const uint8_t *rj_text(const Text *, size_t *);
void rj_text_free(Text *);
Value *rj_parse(const uint8_t *, size_t, Failure *);
void rj_value_free(Value *);
uint32_t rj_kind(const Value *);
bool rj_bool(const Value *);
int64_t rj_int(const Value *);
double rj_float(const Value *);
const uint8_t *rj_str(const Value *, size_t *);
size_t rj_count(const Value *);
const Value *rj_item(const Value *, size_t);
const uint8_t *rj_key(const Value *, size_t, size_t *);

enum { KIND_NULL, KIND_BOOL, KIND_INT, KIND_FLOAT, KIND_STR, KIND_ARRAY, KIND_OBJECT };

static const char *const PROBLEMS[] = {
    "the text ends too early",
    "unexpected byte",
    "a point or an exponent has no digits",
    "the number doesn't fit 64 bits",
    "a number has a needless zero in front",
    "nested deeper than 254 levels",
    "bad escape in a string",
    "half a surrogate pair in a string",
    "unescaped control character in a string",
    "a string is not UTF-8",
    "something follows the value",
};

static PyObject *encode_error;
static PyObject *decode_error;

// dumps

static int put(Builder *, PyObject *, int depth);

static int put_text(Builder *builder, PyObject *text) {
    Py_ssize_t length;
    const char *bytes = PyUnicode_AsUTF8AndSize(text, &length);
    if (!bytes) {
        if (PyErr_ExceptionMatches(PyExc_UnicodeError)) {
            PyErr_SetString(encode_error, "str is not valid UTF-8: surrogates not allowed");
        }
        return -1;
    }
    if (!rj_put_str(builder, (const uint8_t *)bytes, (size_t)length)) {
        PyErr_SetString(encode_error, "str is not valid UTF-8");
        return -1;
    }
    return 0;
}

// Nothing here runs Python code, so a list or a dict can't change while it is read.
static int put(Builder *builder, PyObject *object, int depth) {
    if (object == Py_None) {
        rj_put_null(builder);
        return 0;
    }
    if (PyBool_Check(object)) {
        rj_put_bool(builder, object == Py_True);
        return 0;
    }
    if (PyLong_CheckExact(object)) {
        int overflow;
        long long n = PyLong_AsLongLongAndOverflow(object, &overflow);
        if (overflow) {
            PyErr_SetString(encode_error, "Integer exceeds 64-bit range");
            return -1;
        }
        if (n == -1 && PyErr_Occurred()) return -1;
        rj_put_int(builder, n);
        return 0;
    }
    if (PyFloat_CheckExact(object)) {
        rj_put_float(builder, PyFloat_AsDouble(object));
        return 0;
    }
    if (PyUnicode_CheckExact(object)) return put_text(builder, object);

    bool list = PyList_CheckExact(object), tuple = PyTuple_CheckExact(object);
    if (!list && !tuple && !PyDict_CheckExact(object)) {
        PyErr_Format(encode_error, "Type is not JSON serializable: %R", (PyObject *)Py_TYPE(object));
        return -1;
    }
    if (depth == MAX_DEPTH) {
        PyErr_SetString(encode_error, "Recursion limit reached");
        return -1;
    }
    bool closed;
    if (list || tuple) {
        Py_ssize_t count = list ? PyList_Size(object) : PyTuple_Size(object);
        for (Py_ssize_t i = 0; i < count; i++) {
            PyObject *item = list ? PyList_GetItem(object, i) : PyTuple_GetItem(object, i);
            if (!item || put(builder, item, depth + 1)) return -1;
        }
        closed = rj_close_array(builder, (size_t)count);
    } else {
        Py_ssize_t at = 0;
        size_t count = 0;
        PyObject *key, *value;
        while (PyDict_Next(object, &at, &key, &value)) {
            if (!PyUnicode_CheckExact(key)) {
                PyErr_SetString(encode_error, "Dict key must be str");
                return -1;
            }
            if (put_text(builder, key) || put(builder, value, depth + 1)) return -1;
            count++;
        }
        closed = rj_close_object(builder, count);
    }
    if (!closed) {
        PyErr_SetString(PyExc_SystemError, "rattle_json: the shim lost count");
        return -1;
    }
    return 0;
}

static PyObject *dumps(PyObject *module, PyObject *object) {
    (void)module;
    PyObject *result = NULL;
    Builder *builder = rj_builder();
    if (!put(builder, object, 0)) {
        Text *text = rj_write(builder);
        if (text) {
            size_t length;
            const uint8_t *bytes = rj_text(text, &length);
            result = PyBytes_FromStringAndSize((const char *)bytes, (Py_ssize_t)length);
            rj_text_free(text);
        } else {
            PyErr_SetString(encode_error, "Recursion limit reached");
        }
    }
    rj_builder_free(builder);
    return result;
}

// loads

static PyObject *take(const Value *value) {
    switch (rj_kind(value)) {
    case KIND_NULL:
        return Py_NewRef(Py_None);
    case KIND_BOOL:
        return PyBool_FromLong(rj_bool(value));
    case KIND_INT:
        return PyLong_FromLongLong(rj_int(value));
    case KIND_FLOAT:
        return PyFloat_FromDouble(rj_float(value));
    case KIND_STR: {
        size_t length;
        const uint8_t *bytes = rj_str(value, &length);
        return PyUnicode_FromStringAndSize((const char *)bytes, (Py_ssize_t)length);
    }
    case KIND_ARRAY: {
        size_t count = rj_count(value);
        PyObject *list = PyList_New((Py_ssize_t)count);
        for (size_t i = 0; list && i < count; i++) {
            PyObject *item = take(rj_item(value, i));
            if (!item || PyList_SetItem(list, (Py_ssize_t)i, item)) Py_CLEAR(list);
        }
        return list;
    }
    case KIND_OBJECT: {
        size_t count = rj_count(value);
        PyObject *dict = PyDict_New();
        for (size_t i = 0; dict && i < count; i++) {
            size_t length;
            const uint8_t *bytes = rj_key(value, i, &length);
            PyObject *key = PyUnicode_FromStringAndSize((const char *)bytes, (Py_ssize_t)length);
            PyObject *item = key ? take(rj_item(value, i)) : NULL;
            // A key that comes twice keeps its last value, as in the json module.
            if (!item || PyDict_SetItem(dict, key, item)) Py_CLEAR(dict);
            Py_XDECREF(key);
            Py_XDECREF(item);
        }
        return dict;
    }
    }
    PyErr_SetString(PyExc_SystemError, "rattle_json: unknown kind of value");
    return NULL;
}

// Raises json.JSONDecodeError's subclass, which takes a message, the text and a position in it.
static void refuse(const Failure *failure, const uint8_t *bytes, size_t length) {
    const char *why = failure->problem < sizeof PROBLEMS / sizeof *PROBLEMS ? PROBLEMS[failure->problem] : "refused";
    size_t offset = failure->offset < length ? failure->offset : length;
    PyObject *text = PyUnicode_DecodeUTF8((const char *)bytes, (Py_ssize_t)length, "replace");
    PyObject *before = text ? PyUnicode_DecodeUTF8((const char *)bytes, (Py_ssize_t)offset, "replace") : NULL;
    PyObject *error = before ? PyObject_CallFunction(decode_error, "sOn", why, text, PyUnicode_GetLength(before)) : NULL;
    if (error) PyErr_SetObject(decode_error, error);
    Py_XDECREF(error);
    Py_XDECREF(before);
    Py_XDECREF(text);
}

static PyObject *load(const uint8_t *bytes, size_t length) {
    Failure failure = {0, 0};
    Value *value = rj_parse(bytes, length, &failure);
    if (!value) {
        refuse(&failure, bytes, length);
        return NULL;
    }
    PyObject *result = take(value);
    rj_value_free(value);
    return result;
}

static PyObject *loads(PyObject *module, PyObject *object) {
    (void)module;
    if (PyUnicode_Check(object)) {
        Py_ssize_t length;
        const char *bytes = PyUnicode_AsUTF8AndSize(object, &length);
        if (!bytes) {
            if (!PyErr_ExceptionMatches(PyExc_UnicodeError)) return NULL;
            PyErr_Clear();
            Failure failure = {9, 0};
            refuse(&failure, (const uint8_t *)"", 0);
            return NULL;
        }
        return load((const uint8_t *)bytes, (size_t)length);
    }
    if (!PyBytes_Check(object) && !PyByteArray_Check(object) && !PyMemoryView_Check(object)) {
        PyObject *error = PyObject_CallFunction(
            decode_error, "ssi", "Input must be bytes, bytearray, memoryview, or str", "", 0);
        if (error) PyErr_SetObject(decode_error, error);
        Py_XDECREF(error);
        return NULL;
    }
    // This holds the memory until it is released. It raises ValueError for a memoryview that was released.
    Py_buffer view;
    if (PyObject_GetBuffer(object, &view, PyBUF_SIMPLE)) return NULL;
    PyObject *result = load(view.buf, (size_t)view.len);
    PyBuffer_Release(&view);
    return result;
}

static PyMethodDef methods[] = {
    {"dumps", dumps, METH_O, "dumps(obj, /) -> bytes\n\nCompact JSON."},
    {"loads", loads, METH_O, "loads(obj, /)\n\nReads bytes, bytearray, memoryview or str."},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef definition = {
    PyModuleDef_HEAD_INIT, "rattle_json", "JSON by a reader and a writer that are proved.", -1, methods,
    NULL, NULL, NULL, NULL,
};

PyMODINIT_FUNC PyInit_rattle_json(void) {
    PyObject *json = PyImport_ImportModule("json");
    PyObject *base = json ? PyObject_GetAttrString(json, "JSONDecodeError") : NULL;
    Py_XDECREF(json);
    if (!base) return NULL;
    decode_error = PyErr_NewException("rattle_json.JSONDecodeError", base, NULL);
    Py_DECREF(base);
    encode_error = PyErr_NewException("rattle_json.JSONEncodeError", PyExc_TypeError, NULL);
    PyObject *module = decode_error && encode_error ? PyModule_Create(&definition) : NULL;
    if (!module) return NULL;
    if (PyModule_AddObjectRef(module, "JSONDecodeError", decode_error)
        || PyModule_AddObjectRef(module, "JSONEncodeError", encode_error)) {
        Py_DECREF(module);
        return NULL;
    }
    return module;
}
