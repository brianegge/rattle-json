"""Fails each allocation that a call makes through Python, in turn. The shim must raise MemoryError each time.

Rattle's own heap doesn't use malloc. When that runs out, the process stops, as README.md says.

Usage: LD_PRELOAD=fail_malloc.so PYTHONMALLOC=malloc PYTHONPATH=FOLDER python3 no_memory_test.py
"""

import ctypes
import gc
import sys

import rattle_json as r

library = ctypes.PyDLL(None)
library.call_failing.argtypes = [ctypes.c_long, ctypes.py_object, ctypes.py_object]
library.call_failing.restype = ctypes.py_object
gc.disable()

text = '{"a":[1000000,"\u00e9",[null,true],{"b":"c","long key":[1.25,-3e-7]}],"d":123456789012}'
value = r.loads(text)
CALLS = [
    ("dumps", r.dumps, lambda: {"\u00e9" * n: ["\u00fc" * n, 5 + n, n / 7, ({},)] for n in range(1, 6)}),
    ("loads", r.loads, lambda: text.encode()),
    ("loads str", r.loads, lambda: "".join([text, " "])),
    ("refused text", r.loads, lambda: b'{"a":[1,2,x]}'),
    ("refused type", r.dumps, lambda: {"a": [1, 1.5, 1j]}),
]
for name, call, make in CALLS:
    failed = 0
    for count in range(10_000):
        argument = make()  # Fresh each time, since a str keeps its UTF-8.
        error = result = None
        try:
            result = library.call_failing(count, call, argument)
        except BaseException as it:
            error = it
        if not library.it_failed():  # The call made fewer allocations than this.
            break
        failed += 1
        if not isinstance(error, (MemoryError, ValueError, TypeError)) and result is None:
            sys.exit(f"{name}, allocation {count}: {error!r}")
        if result is not None and result != call(make()):
            sys.exit(f"{name}, allocation {count}: wrong answer")
    print(f"{name}: {failed} allocations failed in turn")
    assert failed
assert r.loads(r.dumps(value)) == value
print("ok")
