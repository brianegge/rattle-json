"""Runs inside the sandbox: gives documents to a package and prints what it made of each, one line per document.

Standard input holds each document after its length (8 bytes). The argument is the package's name.
"""
import importlib, json, os, sys

sys.set_int_max_str_digits(0)
out = os.fdopen(os.dup(1), "w", encoding="ascii")
os.dup2(2, 1)  # What the package prints goes elsewhere.
sys.path.insert(0, "/package")
package = importlib.import_module(sys.argv[1])
print("ready", file=out, flush=True)

while size := sys.stdin.buffer.read(8):
    data = sys.stdin.buffer.read(int.from_bytes(size, "little"))
    answer = {}
    try:
        answer["read"] = json.dumps(package.loads(data))
    except Exception as e:
        answer["refused"] = f"{type(e).__name__}: {e}"[:200]
    try:  # The writer gets Python's value, so that it doesn't depend on the package's reader.
        value = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        pass
    else:
        try:
            answer["written"] = package.dumps(value).decode("latin-1")
        except Exception as e:
            answer["unwritten"] = f"{type(e).__name__}: {e}"[:200]
    print(json.dumps(answer), file=out, flush=True)
