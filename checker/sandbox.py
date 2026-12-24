"""Runs a Python script that uses someone else's package, shut in a podman container. `probe.py` checks the limits.

The container has no network, no privileges, a read-only file system and nothing of this machine but the script
and the package, both read-only. Podman runs without root, and the container's user isn't the one who starts it.
It shares this machine's Linux kernel, so a hole in the kernel is a way out.
"""

import json
import pathlib
import subprocess
import tempfile

# Python 3.12 on Debian 13
IMAGE = "docker.io/library/python@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd"

FOLDER = tempfile.TemporaryDirectory(prefix="sandbox-")  # Podman also leaves a file here when memory runs out.

# System calls that podman allows by default but no JSON package needs, and that have led to holes in the kernel
FORBIDDEN = {"unshare", "setns", "mount", "umount", "umount2", "pivot_root", "fsopen", "fsmount", "fsconfig", "fspick",
             "move_mount", "open_tree", "mount_setattr", "keyctl", "add_key", "request_key", "ptrace", "process_vm_readv",
             "process_vm_writev", "bpf", "perf_event_open", "userfaultfd", "io_uring_setup", "io_uring_enter",
             "io_uring_register", "clone", "clone3"}
NEW_NAMESPACES = 0x7E020080  # The flags of `clone` that make one


def system_calls():
    """The path of podman's list of allowed system calls, without those above. Unlisted ones fail."""
    rules = json.loads(pathlib.Path("/usr/share/containers/seccomp.json").read_text())
    for rule in rules["syscalls"]:
        rule["names"] = [it for it in rule["names"] if it not in FORBIDDEN]
    rules["syscalls"] = [it for it in rules["syscalls"] if it["names"]]
    plain = {"index": 0, "value": NEW_NAMESPACES, "valueTwo": 0, "op": "SCMP_CMP_MASKED_EQ"}
    rules["syscalls"].append({"names": ["clone"], "action": "SCMP_ACT_ALLOW", "args": [plain]})
    path = pathlib.Path(FOLDER.name, "system-calls.json")
    path.write_text(json.dumps(rules))
    return path


LIMITS = [
    "--network=none",
    "--user=1000:1000",
    "--cap-drop=all",
    "--security-opt=no-new-privileges",
    "--security-opt=mask=/sys",
    f"--security-opt=seccomp={system_calls()}",
    "--passwd=false",  # Podman would add the name of the user who starts it.
    "--read-only",
    "--read-only-tmpfs=false",
    "--tmpfs=/tmp:rw,size=64m,nosuid,nodev,noexec",
    "--ipc=none",
    "--memory=2g",
    "--memory-swap=2g",
    "--pids-limit=16",
    "--ulimit=core=0:0",
    "--timeout=300",
    "--http-proxy=false",
    "--log-driver=none",
    "--pull=never",
]


# For packages that memory/build.py has built. The checker of memory errors has to be loaded before Python, and Python
# has to take each object's memory from malloc, so that a write just outside an object is found too.
MEMORY = {"image": "localhost/checker-memory", "python": ["-s", "-P", "-B"], "environment": [
    "LD_PRELOAD=/usr/lib/llvm-19/lib/clang/19/lib/linux/libclang_rt.asan-x86_64.so", "PYTHONMALLOC=malloc", "ASAN_OPTIONS=detect_leaks=0:exitcode=99",
    "UBSAN_OPTIONS=print_stacktrace=1", "ASAN_SYMBOLIZER_PATH=/usr/bin/llvm-symbolizer"]}


def command(script, package=None, *arguments, limits=LIMITS, image=IMAGE, python=("-I", "-B"), environment=(), beside=()):
    """The command that runs `script` with the folder `package` at /package. Its standard streams are pipes."""
    seen = [(script, "/run.py")] + ([(package, "/package")] if package else []) + [(it, f"/{pathlib.Path(it).name}") for it in beside]
    mounts = [f"--mount=type=bind,source={pathlib.Path(it).resolve()},target={to},readonly" for it, to in seen]
    return ["podman", "run", "--rm", "--interactive", *limits, *mounts, *(f"--env={it}" for it in environment), image,
            "python3", *python, "/run.py", *arguments]


def run(script, package=None, *arguments, limits=LIMITS, memory=False, image=IMAGE, beside=(), **options):
    line = command(script, package, *arguments, limits=limits, beside=beside, **(MEMORY if memory else {"image": image}))
    return subprocess.run(line, cwd=FOLDER.name, **options)


def report(run):
    """Why a run stopped: the report of a memory error, if there is one, or else its last words."""
    text = run.stderr.decode(errors="replace")
    start = text.find("ERROR: AddressSanitizer")
    if start < 0:
        start = text.find("runtime error:")
    lines = text[start:].splitlines()[:14] if start >= 0 else text.splitlines()[-4:]
    return f"exit {run.returncode}: " + "\n".join(lines)


def prepare():
    """Downloads the image if it isn't here yet."""
    if subprocess.run(["podman", "image", "exists", IMAGE]).returncode:
        subprocess.run(["podman", "pull", "--quiet", IMAGE], check=True)
