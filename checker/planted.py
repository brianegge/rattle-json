#!/usr/bin/env python3
"""Checks the checker: packages with one planted bug each must all be caught, and one without a bug must pass.

Usage: checker/planted.py. Run `bazel build //json` first.
"""
import pathlib, subprocess, sys, tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tests"))
CORRECT = '''
import json, sys
sys.path.insert(0, "/package")
import compare
def refuse(_): raise ValueError
def loads(data): return json.loads(data.decode("utf-8"), parse_constant=refuse)
def pairs(it): return compare.Pairs((k, pairs(v)) for k, v in it.items()) if isinstance(it, dict) else [pairs(v) for v in it] if isinstance(it, list) else it
def dumps(value): return compare.compact(pairs(value)).encode("utf-8")
right_loads, right_dumps = loads, dumps
'''
BUGS = {  # The planted code, and what the checker should say
    "none": ("", "no differences"),
    "trailing_comma": ("def loads(d): return right_loads(d.replace(b',]', b']'))", "accepts what is not JSON"),
    "bad_utf8": ("def loads(d): return json.loads(d.decode('utf-8', 'replace'), parse_constant=refuse)", "accepts what is not JSON"),
    "first_key_wins": ("def loads(d): return json.loads(d.decode(), parse_constant=refuse, object_pairs_hook=lambda p: dict(reversed(p)))", "reads another value"),
    "last_digit": ("""import math
def off(t): x = float(t); return math.nextafter(x, 9) if len(t) > 700 else x
def loads(d): return json.loads(d.decode(), parse_constant=refuse, parse_float=off)""", "reads another value"),
    "depth": ("def loads(d):\n    if b'[' * 254 in d: raise ValueError\n    return right_loads(d)", "refuses JSON"),
    "raw_control": ("def dumps(v): return right_dumps(v).replace(b'\\\\u001f', b'\\x1f')", "writes another value"),
    "escapes_more": ("def dumps(v): return right_dumps(v).replace(b'\\x7f', b'\\\\u007f')", "same value in other bytes"),
    "lost_byte": ("def dumps(v): r = right_dumps(v); return r[:-1] if len(r) == 4096 else r", "writes another value"),
    "crash": ("import os\ndef loads(d): return os.abort() if d == b'1e23' else right_loads(d)", "crashed"),
}

with tempfile.TemporaryDirectory() as top:
    pathlib.Path(top).chmod(0o755)
    packages = []
    for name, (code, _) in BUGS.items():
        folder = pathlib.Path(top, name)
        folder.mkdir()
        (folder / f"{name}.py").write_text(CORRECT + code + "\n")
        (folder / "compare.py").write_text(pathlib.Path(sys.path[0], "compare.py").read_text())
        packages.append(f"{folder}:{name}")
    check = pathlib.Path(__file__).resolve().parent / "check.py"
    text = subprocess.run([sys.executable, check, "7", *packages], capture_output=True, text=True, check=True).stdout
parts = {it.split(":")[0]: it for it in text.split("\n\n")[1:]}
missed = [name for name, (_, words) in BUGS.items() if words not in parts[name]]
for name in BUGS:
    print("MISSED" if name in missed else "ok    ", name, "->", [it.strip() for it in parts[name].splitlines() if not it.startswith("   ")][:4])
sys.exit(bool(missed))
