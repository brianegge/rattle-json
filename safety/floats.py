"""Compares rattle_json with orjson 3.13.0 on floats, byte for byte and bit for bit, in about a minute.

Where they read a number differently, Python's float says who is right. Python's rounding is exact.

Usage: PYTHONPATH=FOLDER:ORJSON python3 floats.py [SEED]. Every core gets its own seed.
"""

import collections
import concurrent.futures
import decimal
import math
import os
import random
import struct
import sys

import orjson
import rattle_json

ROUNDS = 6000
MISREAD, SHORTEST = "orjson misread", "shortest misread"  # Names of counts


def of_bits(bits):
    return struct.unpack("<d", bits.to_bytes(8, "little"))[0]


def bits_of(x):
    return int.from_bytes(struct.pack("<d", x), "little")


def any_bits(rng):
    return of_bits(rng.getrandbits(64))


def everyday(rng):
    return round(rng.uniform(-1, 1) * 10 ** rng.randrange(1, 12), rng.randrange(7))


def near_a_power_of_two(rng):
    middle = rng.randrange(1, 2046) << 52
    return of_bits(middle + rng.randrange(-3, 4) | rng.getrandbits(1) << 63)


def near_a_power_of_ten(rng):
    return of_bits(max(0, bits_of(10.0 ** rng.randrange(-323, 309)) + rng.randrange(-3, 4)))


def few_bits(rng):
    """Between 2^49 and 2^55, where many a float lies exactly between two decimals."""
    return math.ldexp(rng.randrange(2**52, 2**53), rng.randrange(-4, 3))


def subnormal(rng):
    return of_bits(rng.randrange(2 ** rng.randrange(1, 53)))


def halfway(rng):
    """The exact decimal between two floats, or that with a last digit added to it, or taken off."""
    x = abs(any_bits(rng))
    if not math.isfinite(x) or not math.isfinite(math.nextafter(x, math.inf)):
        return "0.5"
    with decimal.localcontext(prec=2000):
        middle = (decimal.Decimal(x) + decimal.Decimal(math.nextafter(x, math.inf))) / 2
    text = str(middle)
    if "E" not in text:
        text = f"{middle:E}"
    digits, exponent = text.split("E")
    if "." not in digits:
        digits += ".0"
    return digits + rng.choice(["", "0", "1", "0" * 30 + "1"]) + "e" + exponent if rng.random() < 0.7 else digits[:-1] + "e" + exponent


def spoiled(rng):
    text = repr(any_bits(rng)) if rng.random() < 0.5 else repr(everyday(rng))
    at = rng.randrange(len(text) + 1)
    return text[:at] + rng.choice(["", ".", "e", "E", "-", "+", "0", "00", "9" * 30, "e400", "e-400"]) + text[at + rng.randrange(2) :]


def read(library, text):
    try:
        value = library.loads(text)
    except ValueError:
        return "refused"
    return float.hex(value) if type(value) is float else value


def compare_writing(value):
    """What is wrong with how we write a list of floats, or ""."""
    ours, theirs = rattle_json.dumps(value), orjson.dumps(value)
    if ours != theirs:
        pairs = zip(value, ours[1:-1].split(b","), theirs[1:-1].split(b","))
        return "dumps: " + str(next(it for it in pairs if it[1] != it[2]))
    back = rattle_json.loads(ours)
    if [None if not math.isfinite(x) else bits_of(x) for x in value] != [None if x is None else bits_of(x) for x in back]:
        return f"round trip: {value}"
    return ""


def compare_reading(text, counts):
    """What is wrong with how we read a number, or "". Counts what orjson misreads."""
    ours, theirs = read(rattle_json, text), read(orjson, text)
    if ours == theirs and type(ours) is type(theirs):
        return ""
    if type(ours) is str and type(theirs) is str and ours == float.hex(float(text)):
        counts[MISREAD] += 1
        counts[SHORTEST] = min(counts.get(SHORTEST, 9999), len(text))
        return ""
    # Known: orjson takes integers up to 2^64 - 1, and turns larger ones into floats.
    whole = text.lstrip("-").isdigit() and not -(2**63) <= int(text) < 2**63
    if whole and ours == "refused":
        return ""
    return f"loads: {text} is {ours} here and {theirs} there"


def work(seed):
    rng = random.Random(seed)
    counts = collections.Counter()
    for _ in range(ROUNDS):
        for make in (any_bits, everyday, near_a_power_of_two, near_a_power_of_ten, few_bits, subnormal):
            wrong = compare_writing([make(rng) for _ in range(100)])
            if wrong:
                return wrong, counts
            counts[make.__name__] += 100
        for make in [halfway] * 20 + [spoiled] * 20:
            wrong = compare_reading(make(rng), counts)
            if wrong:
                return wrong, counts
            counts[make.__name__] += 1
    return "", counts


if __name__ == "__main__":
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else random.randrange(2**32)
    workers = max(1, (os.cpu_count() or 2) * 3 // 4)
    print("orjson", orjson.__version__, "seed", seed)
    with concurrent.futures.ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(work, range(seed, seed + workers)))
    for name in ("any_bits", "everyday", "near_a_power_of_two", "near_a_power_of_ten", "few_bits", "subnormal",
                 "halfway", "spoiled", MISREAD):
        print(f"{name}: {sum(counts.get(name, 0) for _, counts in results)}")
    print("shortest text misread:", min(counts.get(SHORTEST, 9999) for _, counts in results), "bytes")
    wrong = [message for message, _ in results if message]
    print("\n".join(wrong) if wrong else "0 differ")
    sys.exit(bool(wrong))
