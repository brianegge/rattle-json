// For no_memory_test.py: makes one chosen allocation of the process fail.
#define _GNU_SOURCE
#include <stddef.h>

void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t);

static long left = -1;  // How many more succeed before the one that fails. Negative: none fails.
static int failed;

typedef struct _object PyObject;
extern PyObject *PyObject_CallOneArg(PyObject *, PyObject *);

// Calls a Python function, and fails the allocation after `count` others.
PyObject *call_failing(long count, PyObject *function, PyObject *argument) {
    left = count;
    PyObject *result = PyObject_CallOneArg(function, argument);
    failed = left < 0;
    left = -1;
    return result;
}

// Whether the last call got as far as that allocation.
int it_failed(void) { return failed; }

static int fails(void) { return left >= 0 && left-- == 0; }

void *malloc(size_t size) { return fails() ? NULL : __libc_malloc(size); }
void *calloc(size_t count, size_t size) { return fails() ? NULL : __libc_calloc(count, size); }
void *realloc(void *old, size_t size) { return fails() ? NULL : __libc_realloc(old, size); }
