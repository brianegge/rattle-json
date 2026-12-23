#!/usr/bin/env python3
"""Usage: ./goals.py CRATE [WIDTH] [NAME..]. Shortens what dev.sh prints."""
import subprocess, sys
width = int(sys.argv[2]) if len(sys.argv) > 2 else 300
text = subprocess.run(["./dev.sh", sys.argv[1]] + sys.argv[3:4], capture_output=True, text=True).stdout
skip = ("ranges", "target", "wide_words", "this-call", "given ", "from Rattle", "mod proofs", "if a goal", "otherwise answer", "-- A tactic", "pub ")
print("\n".join(l[:width] for l in text.splitlines() if not l.strip().startswith(skip)))
