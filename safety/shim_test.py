"""Tests the C shim, which no proof covers: its answers, its errors, and that it keeps no memory.

Usage: PYTHONPATH=FOLDER python3 shim_test.py. README.md says how to run it under AddressSanitizer.
"""

import gc
import json
import resource
import sys

import rattle_json as r


class Sub(str):
    pass


class Loud:
    def __repr__(self):
        raise RuntimeError("repr")


def raises(kind, call, *arguments):
    try:
        call(*arguments)
    except kind as error:
        assert type(error) is kind, type(error)
        return error
    raise AssertionError("it raised nothing")


def nest(depth, value):
    for i in range(depth):
        value = {"k": value} if i % 2 else [value]
    return value


GOOD = [
    None, True, False, 0, -1, 2**63 - 1, -(2**63), "", "a\0b", "é𝄞\"\\\n\x01", [], {}, (), (1, (2,)), [[]] * 3,
    {"": "", "a": [1, {"b": None}]}, nest(254, 1), ["x" * n for n in range(70)], {str(i): i for i in range(300)},
    0.0, -0.0, 1.5, 0.1, 1e16, 5e-324, 1.7976931348623157e308, [1, 1.0, {"x": -2.5e-10}],
]
BAD_TYPES = [
    1.5j, 2**63, -(2**63) - 1, "\ud800", ["\ud800"], {"\ud800": 1}, {1: 2}, {"a": {None: 1}}, b"", {1}, object(), Loud(),
    [1, [2, Loud()]], {"a": [1.5, 1j]}, nest(255, 1), Sub("a"), {Sub("a"): 1},
]
BAD_TEXTS = [
    b"", b" ", b"[", b"[1,]", b"{", b'{"a"', b'{"a":', b'{"a":1', b'{"a" 1}', b"1.", b".5", b"1e", b"1.e5", b"01.5", b"1e400", b"NaN", b"Infinity", b"01", b"-", b"nul", b"1 2",
    b'"\xff"', b"\xff", b'"\\ud800"', b'"\n"', b'"\\x"', b"9223372036854775808", b"[" * 255 + b"]" * 255, "\ud800", "é",
]


def run():
    for value in GOOD:
        text = r.dumps(value)
        assert text == json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        plain = json.loads(text)
        for form in (text, bytearray(text), memoryview(text), text.decode()):
            assert repr(r.loads(form)) == repr(plain)  # 1 == 1.0, and 0.0 == -0.0.
    for value in BAD_TYPES:
        raises(r.JSONEncodeError, r.dumps, value)
    for text in BAD_TEXTS:
        raises(r.JSONDecodeError, r.loads, text)
    for other in (None, 1, [], object()):
        raises(r.JSONDecodeError, r.loads, other)
    assert r.dumps([1e-5, 1e-6, float("nan"), float("inf"), -float("inf")]) == b"[0.00001,1e-6,null,null,null]"
    assert r.loads(b'{"a":1,"b":2,"a":3}') == {"a": 3, "b": 2}
    where = raises(r.JSONDecodeError, r.loads, '["é",\n x]')
    assert (where.lineno, where.colno, where.pos) == (2, 2, 7)
    loop = []
    loop.append(loop)
    raises(r.JSONEncodeError, r.dumps, loop)
    view = memoryview(b"[1]")
    view.release()
    raises(ValueError, r.loads, view)
    raises(BufferError, r.loads, memoryview(b"[1, 2]  ")[::2])
    # The array must be free to change again, whether or not it was good JSON.
    for text in (b"[1]", b"[1"):
        array = bytearray(text)
        try:
            r.loads(array)
        except ValueError:
            pass
        array.append(32)


assert issubclass(r.JSONDecodeError, json.JSONDecodeError)
assert issubclass(r.JSONEncodeError, TypeError)
constants = (None, True, False, r.JSONDecodeError, r.JSONEncodeError, "k")
for _ in range(20):
    run()
gc.collect()
before = ([sys.getrefcount(it) for it in constants], sys.getallocatedblocks(), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
for _ in range(rounds):
    run()
gc.collect()
after = ([sys.getrefcount(it) for it in constants], sys.getallocatedblocks(), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
print("references", before[0], after[0])
print("blocks", before[1], after[1], " peak KiB", before[2], after[2])
assert all(abs(x - y) < 50 for x, y in zip(before[0], after[0])), "a reference leaks"
assert abs(after[1] - before[1]) < 200, "a Python object leaks"
print("ok")
