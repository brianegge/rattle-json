"""Prints a table of speeds in MB/s for rattle-json, orjson and Python's json. Needs both extensions in PYTHONPATH."""

import json
import random
import time

import orjson
import rattle_json

ROUNDS = 60
r = random.Random(1)
documents = {
    "Records": [
        {"id": i, "name": f"user {i}", "tags": ["a", "bb", "ccc"], "active": True, "score": r.randrange(10**6)}
        for i in range(2000)
    ],
    "Integers": [r.randrange(-(2**63), 2**63) for _ in range(20000)],
    "Floats": [r.uniform(-1, 1) * 10 ** r.randrange(-5, 20) for _ in range(20000)],
    "Long strings": ["lorem ipsum " * 200] * 200,
}


def speed(size, call, argument):
    best = float("inf")
    for _ in range(ROUNDS):
        start = time.perf_counter()
        call(argument)
        best = min(best, time.perf_counter() - start)
    return size / best / 1e6


print(f"| Document | rattle-json dumps / loads | orjson {orjson.__version__} | Python's json |")
print("|---|---|---|---|")
for name, value in documents.items():
    text = json.dumps(value, separators=(",", ":")).encode()
    cells = [
        f"{speed(len(text), it.dumps, value):.0f} / {speed(len(text), it.loads, text):.0f}"
        for it in (rattle_json, orjson, json)
    ]
    print("|", " | ".join([name, *cells]), "|")
