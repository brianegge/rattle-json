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

static PyMethodDef methods[] = {{"loads", loads, METH_O, NULL}, {NULL, NULL, 0, NULL}};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "planted", NULL, -1, methods, NULL, NULL, NULL, NULL};
PyMODINIT_FUNC PyInit_planted(void) { return PyModule_Create(&module); }
