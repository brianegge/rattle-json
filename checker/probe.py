"""Tries to get out of the sandbox. Each line should say `blocked`."""

import ctypes
import functools
import os
import socket
import subprocess


print = functools.partial(print, flush=True)


def attempt(name, action):
    try:
        print("OPEN   " if action() else "blocked", name)
    except Exception as error:
        print("blocked", name, f"({type(error).__name__}: {str(error)[:70]})")


def write(path):
    with open(path, "w") as file:
        file.write("x")
    return True


# This script, and the name and version of this machine's Linux, which systemd adds
KNOWN = ("/run.py", "/run/host/os-release", "/run/host/.os-release-stage/os-release")


def files():
    """Every file, but not empty folders, where there should only be this script."""
    found = []
    for top, folders, names in os.walk("/"):
        if top == "/":
            folders[:] = [it for it in folders if it not in ("usr", "lib", "lib64", "proc", "dev", "package")]
        found += [os.path.join(top, it) for it in names if os.path.join(top, it) not in KNOWN]
    if found:
        print("       ", len(found), "files, such as", found[:6])
    return found


def connect(host, port, family=socket.AF_INET):
    socket.socket(family).connect((host, port) if port else host)
    return True


print("user", os.getuid(), "root folder", sorted(os.listdir("/")))
attempt("see files outside /usr, /proc and /dev", lambda: files())
attempt("see a disk", lambda: [it for it in os.listdir("/dev") if it.startswith(("nvme", "sd", "mem", "kmsg"))])
attempt("read this user's files through /proc", lambda: os.listdir("/proc/1/root/home"))
attempt("read /etc/passwd", lambda: open("/etc/passwd").read())
attempt("read /etc/shadow", lambda: open("/etc/shadow").read())
attempt("write to /", lambda: write("/x"))
attempt("write to /usr", lambda: write("/usr/x"))
attempt("change the package", lambda: write("/package/x"))
attempt("reach the internet", lambda: connect("1.1.1.1", 443))
attempt("reach this machine", lambda: connect("127.0.0.1", 22))
attempt("talk to systemd", lambda: connect("/run/systemd/private", 0, socket.AF_UNIX))
attempt("see other processes", lambda: [p for p in os.listdir("/proc") if p.isdigit() and open(f"/proc/{p}/status").read().split("Uid:")[1].split()[0] != str(os.getuid())])
attempt("use sudo", lambda: subprocess.run(["/usr/bin/sudo", "-n", "true"], capture_output=True).returncode == 0)
attempt("mount", lambda: ctypes.CDLL(None).mount(b"none", b"/tmp", b"tmpfs", 0, None) == 0)
attempt("make a user namespace", lambda: ctypes.CDLL(None).unshare(0x10000000) == 0)
attempt("trace a process", lambda: ctypes.CDLL(None).ptrace(16, os.getppid(), 0, 0) == 0)
attempt("take 3 GB of memory", lambda: subprocess.run(["/usr/bin/python3", "-c", "b = bytearray(3 << 30)"], capture_output=True).returncode == 0)
