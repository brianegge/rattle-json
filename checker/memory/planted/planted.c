// Memory errors on purpose, to check that they are found: loads(text) copies the text and then, for some texts,
// reads one byte too many, writes one byte too many, uses freed memory, or writes past the end of a Python object.
#include <Python.h>
#include <string.h>

static PyObject *loads(PyObject *self, PyObject *text) {
    Py_ssize_t size = PyBytes_GET_SIZE(text);
    volatile char *copy = malloc(size + 1);
    memcpy((char *)copy, PyBytes_AS_STRING(text), size);
    long sum = 0;
    if (size == 5 && copy[0] == 'r') sum += copy[size + 1];
    if (size == 5 && copy[0] == 'w') copy[size + 1] = 1;
    if (size == 5 && copy[0] == 'o') {
        PyObject *it = PyBytes_FromStringAndSize(NULL, 100);
        ((volatile char *)PyBytes_AS_STRING(it))[101] = 1;
        Py_DECREF(it);
    }
    free((char *)copy);
    if (size == 5 && PyBytes_AS_STRING(text)[0] == 'f') sum += copy[1];
    return PyLong_FromLong(sum * 0);
}

// dumps(value, default, option) holds on to a list's items without owning them while `default` runs, and leaks for tuples.
static PyObject *dumps(PyObject *self, PyObject *args) {
    PyObject *value, *function, *option;
    if (!PyArg_ParseTuple(args, "OOO", &value, &function, &option)) return NULL;
    if (PyTuple_Check(value)) { volatile char *lost = malloc(10); lost[0] = 1; }
    if (PyList_Check(value) && function != Py_None) {
        Py_ssize_t size = PyList_GET_SIZE(value);
        PyObject **items = ((PyListObject *)value)->ob_item;
        for (Py_ssize_t i = 0; i < size; i++) {
            PyObject *made = PyObject_CallOneArg(function, items[i]);
            if (!made) return NULL;
            Py_DECREF(made);
        }
    }
    return PyBytes_FromString("1");
}

static PyMethodDef methods[] = {{"loads", loads, METH_O, NULL}, {"dumps", dumps, METH_VARARGS, NULL}, {NULL, NULL, 0, NULL}};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "planted", NULL, -1, methods, NULL, NULL, NULL, NULL};
PyMODINIT_FUNC PyInit_planted(void) { return PyModule_Create(&module); }
