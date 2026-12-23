"""Unpacks an orjson wheel from PyPI, for CPython 3.12 on x86-64 Linux: VERSION FOLDER. Installs nothing."""

import hashlib
import io
import json
import sys
import urllib.request
import zipfile

version, folder = sys.argv[1:]
with urllib.request.urlopen(f"https://pypi.org/pypi/orjson/{version}/json", timeout=60) as reply:
    files = json.load(reply)["urls"]
[wheel] = [it for it in files if "cp312-cp312-manylinux" in it["filename"] and "x86_64" in it["filename"]]
with urllib.request.urlopen(wheel["url"], timeout=60) as reply:
    data = reply.read()
if hashlib.sha256(data).hexdigest() != wheel["digests"]["sha256"]:
    sys.exit("The wheel doesn't have the hash that PyPI gives")
zipfile.ZipFile(io.BytesIO(data)).extractall(folder)
