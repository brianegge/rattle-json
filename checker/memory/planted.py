#!/usr/bin/env python3
"""Checks that memory errors are found: planted/planted.c makes four kinds on purpose. Usage: checker/memory/planted.py"""
import pathlib, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import sandbox

WANTED = {b"clean": '"read"', b"r1234": "heap-buffer-overflow", b"w1234": "heap-buffer-overflow",
          b"o1234": "heap-buffer-overflow", b"f1234": "heap-use-after-free"}
missed = 0
with tempfile.TemporaryDirectory() as out:
    subprocess.run([sys.executable, HERE / "build.py", out, f"planted={HERE / 'planted'}"], check=True)
    for text, words in WANTED.items():
        run = sandbox.run(HERE.parent / "runner.py", pathlib.Path(out, "planted"), "planted", memory=True, capture_output=True,
                          input=len(text).to_bytes(8, "little") + text)
        ok = words in run.stdout.decode() + run.stderr.decode()
        missed += not ok
        print("ok    " if ok else "MISSED", text.decode(), words)
    run = subprocess.run([sys.executable, HERE.parent / "changing.py", "1", "200", f"{pathlib.Path(out, 'planted')}:planted"], capture_output=True, text=True)
    for test in "change", "threads", "leaks":
        ok = f"planted {test}: " in run.stdout and f"planted {test}: 0 " not in run.stdout
        missed += not ok
        print("ok    " if ok else "MISSED", test)
sys.exit(missed != 0)
