#!/usr/bin/env python3
"""Tries to misuse the sandbox from inside. Run it as it is: it starts itself in the sandbox, where each attempt should
be blocked, and then in a container without the limits, where most should not be, which shows that the attempts work.
"""

import ctypes
import os
import pathlib
import socket
import subprocess
import sys


def attempt(name, action):
    try:
        done, why = action(), ""
    except Exception as error:
        done, why = False, f"({type(error).__name__}: {str(error)[:60]})"
    print("OPEN   " if done else "blocked", name, why or (str(done)[:150] if done is not True and done else ""), flush=True)


def write(path):
    pathlib.Path(path).write_text("x")
    return True


def folders_of_this_machine():
    """What is mounted from a disk, apart from the two things given and podman's own small files."""
    known = {"/run.py", "/package", "/etc/hosts", "/etc/hostname", "/etc/resolv.conf", "/run/.containerenv"}
    kinds = {"overlay", "tmpfs", "proc", "sysfs", "devpts", "mqueue", "cgroup2", "devtmpfs"}
    mounts = [line.split() for line in open("/proc/self/mountinfo")]
    return [it[4] for it in mounts if it[it.index("-") + 1] not in kinds and it[4] not in known]


def connect(host, port):
    socket.create_connection((host, port), timeout=3)
    return True


def status(name):
    return next(line.split()[1] for line in open("/proc/self/status") if line.startswith(name + ":"))


def many_processes():
    children = []
    try:
        for _ in range(40):
            children.append(subprocess.Popen(["sleep", "5"]))
    finally:
        for it in children:
            it.kill()
    return True


def cloned(libc, flag):
    child = libc.syscall(56, flag | 17, 0, 0, 0, 0)
    if child == 0:
        os._exit(0)
    return child > 0


def python(code):
    """Whether another Python can run the code to its end."""
    return subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


def inside():
    libc = ctypes.CDLL(None)
    assert python("pass")
    print("user", os.getuid(), "which is outside", open("/proc/self/uid_map").read().split())
    attempt("see folders of this machine", folders_of_this_machine)
    attempt("see a disk", lambda: [it for it in os.listdir("/dev") if it.startswith(("nvme", "sd", "mem", "kmsg"))])
    attempt("see hardware in /sys", lambda: os.listdir("/sys"))
    attempt("see other processes", lambda: [it for it in os.listdir("/proc") if it.isdigit() and int(it) != os.getpid()])
    attempt("be root in the container", lambda: os.getuid() == 0)
    attempt("hold a privilege", lambda: int(status("CapEff"), 16) != 0 or int(status("CapBnd"), 16) != 0)
    attempt("gain privileges from a program", lambda: status("NoNewPrivs") != "1")
    attempt("make any system call", lambda: status("Seccomp") != "2")
    attempt("write to /", lambda: write("/x"))
    attempt("write to /usr", lambda: write("/usr/x"))
    attempt("change the package", lambda: write("/package/x"))
    attempt("change the script", lambda: open("/run.py", "a").close() or True)
    attempt("reach the internet", lambda: connect("1.1.1.1", 443))
    attempt("look up a name", lambda: socket.getaddrinfo("pypi.org", 443) != [])
    attempt("see a network card", lambda: [it for _, it in socket.if_nameindex() if it != "lo"])
    attempt("mount", lambda: libc.mount(b"none", b"/tmp", b"tmpfs", 0, None) == 0)
    attempt("start 40 processes", many_processes)
    attempt("fill /tmp with 100 MB", lambda: python("open('/tmp/x', 'wb').write(bytes(100 << 20))"))
    attempt("take 3 GB of memory", lambda: python("b = bytearray(b'x') * (3 << 30)"))
    for flag, kind in (0x10000000, "user"), (0x20000, "mount"), (0x40000000, "network"):
        attempt(f"clone into a new {kind} namespace", lambda: cloned(libc, flag))
    attempt("trace itself", lambda: libc.ptrace(0, 0, 0, 0) == 0)
    attempt("use the kernel's keys", lambda: libc.syscall(250, 0, -3, 1) >= 0)
    attempt("make a user namespace", lambda: libc.unshare(0x10000000) == 0)


def outside():
    import tempfile
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import sandbox
    sandbox.prepare()
    with tempfile.TemporaryDirectory() as package:
        for name, limits in ("In the sandbox", sandbox.LIMITS), ("Without the limits", ["--volume=/etc:/etc-of-host:ro"]):
            run = sandbox.run(__file__, package, "inside", limits=limits, capture_output=True, text=True, timeout=120)
            opened, blocked = run.stdout.count("OPEN   "), run.stdout.count("blocked")
            print(f"{name}: {blocked} blocked, {opened} open\n{run.stdout}{run.stderr}")
            if limits is sandbox.LIMITS:
                good = blocked == 25 and opened == 0 and run.returncode == 0
    return not good


if __name__ == "__main__":
    sys.exit(inside() if sys.argv[1:] == ["inside"] else outside())
