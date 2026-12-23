"""Compares libraries on the faults that orjson's advisories describe, in about a minute.

Usage: compare.py LABEL=MODULE:FOLDER.. where FOLDER holds the module, as made by fetch.py or `bazel build`.

The documents are random and ordinary. Python's debug allocator puts guard bytes around each block and stops
the process if they changed. That watches orjson's buffer but not Rattle's heap: README.md has what stands in for it.
"""

import concurrent.futures
import os
import pathlib
import resource
import signal
import subprocess
import sys

SECONDS = 20
SEEDS = 3
CHECKS = [("mixed", SEEDS), ("nested", SEEDS), ("floats", SEEDS), ("loads", SEEDS),
          ("released view", 1), ("deep dumps", 1), ("deep loads", 1)]
CHILD = pathlib.Path(__file__).with_name("child.py")


def run(module, folder, check, seed):
    result = subprocess.run(
        [sys.executable, CHILD, module, check, str(seed), str(SECONDS)],
        capture_output=True,
        text=True,
        errors="replace",
        env={"PYTHONMALLOC": "debug", "PYTHONPATH": folder},
        preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)),
    )
    lines = result.stdout.split()
    if result.returncode == 0:
        verdict, done = result.stdout.strip().splitlines()[-1].split("|")
        return verdict, int(done)
    done = int(lines[-1]) if lines and lines[-1].isdigit() else 0
    if "are not all FORBIDDENBYTE" in result.stderr:
        return "HEAP OVERRUN", done
    if result.returncode == -signal.SIGILL and module == "rattle_json":
        return "STOPPED by a run-time check", done  # How a Rattle program panics.
    if result.returncode < 0:
        return f"CRASH (signal {-result.returncode})", done
    return "error: " + (result.stderr.strip().splitlines() or ["?"])[-1][:80], done


libraries = [(label, *rest.split(":", 1)) for label, rest in (argument.split("=", 1) for argument in sys.argv[1:])]
jobs = [(library, check, seed) for library in libraries for check, seeds in CHECKS for seed in range(seeds)]
with concurrent.futures.ThreadPoolExecutor(max(1, (os.cpu_count() or 2) * 3 // 4)) as pool:
    results = dict(zip(jobs, pool.map(lambda job: run(job[0][1], job[0][2], job[1], job[2]), jobs)))
for library in libraries:
    print(library[0])
    for check, seeds in CHECKS:
        found = [results[library, check, seed] for seed in range(seeds)]
        verdicts = {}
        for verdict, _ in found:
            verdicts[verdict] = verdicts.get(verdict, 0) + 1
        told = ", ".join(f"{verdict} x{count}" if seeds > 1 else verdict for verdict, count in sorted(verdicts.items()))
        print(f"  {check:14} {told}  ({sum(done for _, done in found)} documents)")
