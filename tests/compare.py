#!/usr/bin/env python3
"""Compares the program `json` with Python's json module. Usage: tests/compare.py [SEED]

Run `bazel build //json` first. Known differences, which the comparison allows for: this parser
refuses fractions, exponents, integers outside 64 bits, more than 254 levels and lone surrogates.
"""
import concurrent.futures, json, os, pathlib, random, re, subprocess, sys

PROGRAM = pathlib.Path(__file__).parent.parent / "bazel-bin/json/json"
LOW, HIGH = -(2**63), 2**63 - 1
SPACE = " \t\n\r"


class Pairs(list):
    """An object, with its duplicate keys."""


class Refused(Exception):
    pass


def compact(value):
    if isinstance(value, Pairs):
        return "{" + ",".join(compact(k) + ":" + compact(v) for k, v in value) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(compact, value)) + "]"
    return json.dumps(value, ensure_ascii=False)


def refuse(_):
    raise Refused


def integer(text):
    if not LOW <= int(text) <= HIGH:
        raise Refused
    return int(text)


def levels(value):
    deepest, waiting = 0, [(value, 0)]
    while waiting:
        it, above = waiting.pop()
        if isinstance(it, list):
            deepest = max(deepest, above + 1)
            inside = [v for _, v in it] if isinstance(it, Pairs) else it
            waiting += [(v, above + 1) for v in inside]
    return deepest


def expected(data):
    """What Python gives for the bytes, or None if they should be refused."""
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=Pairs, parse_float=refuse,
                           parse_constant=refuse, parse_int=integer)
        if levels(value) > 254:
            return None
        return compact(value).encode("utf-8")  # A lone surrogate can't be encoded.
    except (Refused, ValueError, RecursionError):
        return None


def check(data):
    run = subprocess.run([PROGRAM], input=data, capture_output=True)
    want = expected(data)
    if want is None:
        ok = run.returncode == 2 and run.stdout == b"" and run.stderr.startswith(b"json: ")
    else:
        ok = run.returncode == 0 and run.stdout == want and run.stderr == b""
    return ok, want is not None, data, run


# ---- Making texts

CHARS = ['"', "\\", "/", "\b", "\f", "\n", "\r", "\t", "\0", "\x1f", "\x7f", "é", "€", "\ud7ff", "\ue000", "\uffff",
         "😀", "\U0010ffff", "\u2028"]


def text(rng):
    return "".join(rng.choice(CHARS) if rng.random() < 0.4 else chr(rng.randrange(32, 127))
                   for _ in range(rng.choice([0, 1, 3, 8, 40])))


def value(rng, depth):
    kind = rng.randrange(8 if depth else 5)
    if kind == 0:
        return rng.choice([None, True, False])
    if kind < 3:
        return rng.choice([0, 1, -1, 9, 10, LOW, HIGH, rng.randint(LOW, HIGH), rng.randint(-1000, 1000)])
    if kind < 5:
        return text(rng)
    count = rng.choice([0, 1, 2, 5])
    if kind == 5:
        return Pairs((rng.choice(["", "a", text(rng)]), value(rng, depth - 1)) for _ in range(count))
    return [value(rng, depth - 1) for _ in range(count)]


def spaced(rng, it):
    """The value's text with random space, and with random escapes."""
    space = lambda: "".join(rng.choice(SPACE) for _ in range(rng.choice([0, 0, 1, 3])))
    def string(s):
        out = ""
        for c in s:
            if rng.random() < 0.2:
                units = c.encode("utf-16-be")
                hexed = "".join("\\u" + units[i:i + 2].hex() for i in range(0, len(units), 2))
                out += re.sub("[a-f]", lambda m: rng.choice([m[0], m[0].upper()]), hexed)
            else:
                out += json.dumps(c, ensure_ascii=False)[1:-1]
        return '"' + out + '"'
    def go(it):
        if isinstance(it, Pairs):
            body = ",".join(space() + string(k) + space() + ":" + go(v) for k, v in it) or space()
            body = "{" + body + "}"
        elif isinstance(it, list):
            body = "[" + (",".join(map(go, it)) or space()) + "]"
        else:
            body = string(it) if isinstance(it, str) else json.dumps(it)
        return space() + body + space()
    return go(it)


def spoiled(rng, data):
    data = bytearray(data)
    for _ in range(rng.choice([1, 1, 2])):
        at = rng.randrange(len(data) + 1)
        kind = rng.randrange(4)
        if kind == 0:
            del data[at:at + 1]
        elif kind == 1:
            data[at:at] = rng.choice([b",", b"]", b"[", b"}", b"{", b":", b'"', b"\\", b"0", b"-", b".5", b"e1",
                                      b"\xff", b"\xc0\x80", b"\xed\xa0\x80", b"\\ud800", b"\n", b"\x0b", b"null"])
        elif kind == 2 and at < len(data):
            data[at] = rng.randrange(256)
        else:
            del data[at:]
    return bytes(data)


def nested(depth, kind, core="0"):
    if kind == "array":
        return "[" * depth + core + "]" * depth
    if kind == "object":
        return '{"k":' * depth + core + "}" * depth
    opens = ["[" if i % 2 else '{"k":' for i in range(depth)]
    return "".join(opens) + core + "".join("]" if o == "[" else "}" for o in reversed(opens))


def groups(rng):
    random_values = [value(rng, rng.randrange(6)) for _ in range(3000)]
    yield "random documents, compact", [compact(v).encode() for v in random_values]
    yield "random documents, with space and escapes", [spaced(rng, v).encode() for v in random_values]
    yield "spoiled documents", [spoiled(rng, compact(v).encode()) for v in random_values * 2]
    yield "nesting 0 to 260", [nested(d, kind, core).encode() for d in range(261) for kind in ("array", "object", "mixed")
                               for core in ("0", "[]", '"x"')]
    # The output's size is exact: just below, at and just above each power of two.
    sizes = [2**p + off for p in range(3, 18) for off in range(-3, 4)] + [2**20 - 1, 2**20, 2**20 + 1]
    documents = []
    for size in sizes:
        documents.append('"' + "a" * (size - 2) + '"')
        if size >= 12:  # Strings, and then integers.
            documents.append('["' + "s" * (size - 9) + '",1,2]')
        if size >= 600:  # Full depth, so that 254 brackets close at the boundary.
            documents.append(nested(254, "array", '"' + "d" * (size - 510) + '"'))
            strings = '["ab","\\n",' + '"\\u0001",' * ((size - 60) // 9)
            documents.append(strings + "-9223372036854775808," + "1" * 5 + ',"' + "p" * ((size - 60) % 9) + '"]')
    yield "sizes around powers of two", [d.encode() for d in documents]
    yield "long lists", [("[" + ",".join(["1"] * 300_000) + "]").encode(),
                         ("{" + ",".join(['"k":""'] * 100_000) + "}").encode(), b" " * 1_000_000 + b"1"]
    yield "chosen texts", [t.encode("utf-8", "surrogatepass") if isinstance(t, str) else t for t in (
        "", " ", "-", "-0", "00", "01", "-01", "+1", "1.0", "1.", ".5", "1e5", "1E+2", "0x1", "1 2", "NaN", "Infinity",
        "9223372036854775807", "9223372036854775808", "-9223372036854775808", "-9223372036854775809", "9" * 400,
        "0" * 400, "nul", "nulll", "True", "'a'", "[1,]", "[,1]", "[1 2]", "[", "]", "[}", '{"a"}', '{"a":}', '{a:1}',
        '{"a":1,}', '{"a":1 "b":2}', '{,}', '{1:2}', '"', '"\\', '"\\u12', '"\\u12g4"', '"\\x"', '"\\uD83D\\uDE00"',
        '"\\ud83d"', '"\\ude00\\ud83d"', '"\\ud83dx"', '"\\ud83d\\n"', '"\\ud83d\\u0041"', '"\\u0000"', '"\t"',
        '"\x7f"', "\ufeff1", "\u00a01", "[1]\x0c", "// a\n1", "[1]]", b"\xff", b'"\xff"', b'"\xc3"', b'"\xf5\x80\x80\x80"')]


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else random.randrange(2**32)
    print(f"seed {seed}")
    rng, bad = random.Random(seed), 0
    sys.setrecursionlimit(10_000)
    with concurrent.futures.ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        for name, documents in groups(rng):
            results = list(pool.map(check, documents))
            failed = [r for r in results if not r[0]]
            bad += len(failed)
            accepted = sum(r[1] for r in results)
            print(f"{name}: {len(results)} texts, {accepted} accepted, {len(results) - accepted} refused, {len(failed)} differ")
            for _, _, data, run in failed[:5]:
                print("  ", data[:200], "->", run.returncode, run.stdout[:200], run.stderr[:100])
    return bad != 0


sys.exit(main())
