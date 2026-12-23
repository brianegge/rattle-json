"""One check of one library, run by compare.py in a process that may crash: MODULE CHECK SEED SECONDS."""

import importlib
import json
import math
import random
import struct
import sys
import time

module, check, seed, seconds = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
library = importlib.import_module(module)
rng = random.Random(seed)
done = 0


def finish(verdict):
    print(f"\n{verdict}|{done}")
    sys.exit(0)


def text():
    longest = rng.choice([20, 200, 3000])
    return rng.choice(["a", "\n", "é", "\x01"]) * rng.randrange(longest)


def scalar():
    return rng.choice([rng.randrange(10), rng.randrange(-(2**63), 2**63), None, True, False, -(2**63)])


def mixed():
    strings = rng.randrange(rng.choice([4, 40]))
    return [text() for _ in range(strings)] + [scalar() for _ in range(rng.randrange(rng.choice([4, 60, 600])))]


def nested():
    value = rng.choice([[], [1], [text()]])
    for _ in range(rng.randrange(1, 252)):  # In all, up to 254 levels.
        value = [value]
    return [text(), value]


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


if check in ("mixed", "nested"):
    make = {"mixed": mixed, "nested": nested}[check]
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = make()
        if library.dumps(value) != compact(value):
            finish("wrong output")
        done += 1
        if done % 50 == 0:
            print(done, flush=True)  # Survives a crash.
    finish("ok")

if check == "floats":
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        every = (struct.unpack("d", rng.randbytes(8))[0] for _ in range(rng.randrange(200)))
        value = [x for x in every if math.isfinite(x)]
        text = library.dumps(value)
        # Libraries lay floats out differently, so this compares what they say.
        if list(map(float.hex, json.loads(text))) != list(map(float.hex, value)):
            finish("wrong output")
        if list(map(float.hex, library.loads(compact(value)))) != list(map(float.hex, value)):
            finish("wrong value")
        done += 1
        if done % 50 == 0:
            print(done, flush=True)
    finish("ok")

if check == "loads":
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = {str(i): rng.choice([mixed, nested, scalar])() for i in range(rng.randrange(4))}
        good = compact(value)
        if library.loads(good) != value:
            finish("wrong value")
        bad = bytearray(good)
        for _ in range(rng.randrange(1, 4)):
            bad[rng.randrange(len(bad))] = rng.choice(b'[]{}",:\\u0-e.\x00\xff\xed ')
        try:
            library.loads(bytes(bad))
        except ValueError:
            pass
        done += 1
        if done % 50 == 0:
            print(done, flush=True)
    finish("ok")

done = 1
if check == "released view":
    # The memory stays alive here, so even a library that reads it does no harm.
    memory = bytearray(b"[1]")
    view = memoryview(memory)
    view.release()
    try:
        library.loads(view)
    except ValueError:
        finish("refused")
    finish("read it")

if check == "deep dumps":
    value = []
    for _ in range(100_000):
        value = [{"a": value}]
    try:
        library.dumps(value)
    except TypeError:
        finish("refused")
    finish("ok")

if check == "deep loads":
    try:
        library.loads(b"[" * 1_000_000 + b"]" * 1_000_000)
    except ValueError:
        finish("refused")
    finish("accepted")
