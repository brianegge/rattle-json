#!/usr/bin/env python3
"""Builds packages from source with AddressSanitizer. Usage: checker/memory/build.py OUT NAME=SOURCE...

The code of a package only runs in containers without network (see ../sandbox.py). Beforehand `cargo vendor` downloads
the crates that a package's Cargo.lock names, if the source doesn't bring them; that runs none of its code.
"""
import concurrent.futures, io, pathlib, subprocess, sys, tarfile, tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import sandbox

IMAGE = "localhost/checker-memory"
CHANGED = ("--memory", "--memory-swap", "--pids-limit", "--timeout")
LIMITS = [it for it in sandbox.LIMITS if it.split("=")[0] not in CHANGED] + [
    "--memory=8g", "--memory-swap=8g", "--pids-limit=512", "--timeout=600", "--cpus=6", "--tmpfs=/work:rw,size=4g,nosuid,nodev,exec"]
VENDOR = """set -e; cp -r /package /work/src; cd /work/src; export CARGO_HOME=/work/cargo; mkdir -p .cargo
locked=--locked; [ -e Cargo.lock ] || locked=
cargo vendor $locked --versioned-dirs vendor-crates >>.cargo/config.toml; tar cf - ."""


def container(limits, source, *command):
    mounts = [f"--volume={pathlib.Path(source).resolve()}:/package:ro", f"--volume={HERE / 'build.sh'}:/build.sh:ro"]
    run = subprocess.run(["podman", "run", "--rm", *limits, *mounts, IMAGE, *command], capture_output=True, cwd=sandbox.FOLDER.name)
    return run.returncode, run.stdout, run.stderr.decode(errors="replace")


def unpack(data, folder):
    folder.mkdir(parents=True)
    tarfile.open(fileobj=io.BytesIO(data)).extractall(folder, filter="data")


def brings_crates(source):
    settings = source / ".cargo/config.toml"
    return settings.exists() and "vendored-sources" in settings.read_text()


def build(out, name, source):
    source = pathlib.Path(source)
    with tempfile.TemporaryDirectory() as folder:
        if (source / "Cargo.toml").exists() and not brings_crates(source):
            online = [it for it in LIMITS if it != "--network=none"]
            code, data, errors = container(online, source, "bash", "-c", VENDOR)
            if code:
                return f"{name}: cargo vendor failed\n{errors[-1500:]}"
            source = pathlib.Path(folder, "source")
            unpack(data, source)
        code, data, errors = container(LIMITS, source, "bash", "/build.sh", name)
    (out / f"{name}.log").write_text(errors)
    if code:
        return f"{name}: FAILED\n{errors[-2500:]}"
    unpack(data, out / name)
    return f"{name}: built"


def main():
    with tempfile.TemporaryDirectory() as empty:
        subprocess.run(["podman", "build", "--quiet", "--tag", IMAGE, "--file", HERE / "Containerfile", empty], check=True)
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for text in pool.map(lambda it: build(out, *it.split("=", 1)), sys.argv[2:]):
            print(text)


if __name__ == "__main__":
    main()
