#!/usr/bin/env python3
"""Downloads a wheel from PyPI, checks its SHA-256 and unpacks it, without running any of it.

Usage: checker/fetch.py FOLDER NAME==VERSION...
"""
import hashlib, io, json, pathlib, re, sys, urllib.request, zipfile

WHEEL = re.compile(r".*-(cp312-cp312|cp3\d+-abi3)-manylinux[^-]*x86_64\.whl")

for wanted in sys.argv[2:]:
    name, version = wanted.split("==")
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as page:
        files = json.load(page)["urls"]
    wheel = next(it for it in files if WHEEL.fullmatch(it["filename"]))
    with urllib.request.urlopen(wheel["url"], timeout=60) as page:
        data = page.read()
    if hashlib.sha256(data).hexdigest() != wheel["digests"]["sha256"]:
        sys.exit(f"{wanted}: the download's SHA-256 is wrong")
    folder = pathlib.Path(sys.argv[1]) / wanted
    folder.mkdir(parents=True)  # Fails if it exists.
    zipfile.ZipFile(io.BytesIO(data)).extractall(folder)
    print(wanted, wheel["filename"], wheel["digests"]["sha256"], wheel["upload_time"])
