# The checker

Compares orjson and packages meant to replace it with rattle-json's proved reader and writer, and looks for memory errors.
[RESULTS.md](RESULTS.md) has what it found in December 2026.
Needs podman 4 or newer, which runs without root, and `bazel build //json`.

| Run | What it does |
|---|---|
| `probe.py` | Tries to misuse the sandbox from inside, and shows that the attempts work without it |
| `fetch.py FOLDER NAME==VERSION...` | Downloads wheels, checks their SHA-256 and unpacks them, without running them |
| `check.py SEED FOLDER:MODULE...` | JSON documents: compares each package with the proved program |
| `values.py SEED COUNT FOLDER:MODULE...` | Dates, NumPy, dataclasses, options: compares each package with the first one given |
| `memory/build.py OUT NAME=SOURCE...` | Builds packages from source with AddressSanitizer. Then give `--memory` to the two above |
| `changing.py SEED COUNT FOLDER:MODULE...` | Callbacks and threads that change the objects being written, and leaks. Needs the builds of `memory/build.py` |
| `planted.py`, `memory/planted.py` | Check that planted bugs are found |

## What a result means

- **Proved:** only the reader and writer behind `bazel-bin/json/json`. A difference from them on a JSON document is a bug in the package.
- **Tested:** everything about the other packages. No difference means only that these random inputs showed none.
- **Not proved at all:** `values.py`, where the reference is another package. A difference says that one of the two is wrong, or that they mean to differ.
- **Trusted:** the scripts here, Python's `json`, podman, the Linux kernel, and Rattle, which is a research preview with known holes.
- **Memory errors in `changing.py`** may be outside what a project promises. meteorjson, for one, says that callbacks must not change what is being written.
- **Not covered:** free-threaded Python, other processors and other Python versions.
