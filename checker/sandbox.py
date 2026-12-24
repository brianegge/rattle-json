"""Runs a Python script that uses someone else's package, shut in by systemd.

The process has no network, a user that exists only while it runs, and a root folder of its own with only a read-only /usr,
the script and the package. `probe.py` checks this. It can't see other processes or gain privileges. This needs sudo, only to start systemd's service.
"""

import atexit
import pathlib
import shutil
import subprocess
import tempfile

LIMITS = {
    "DynamicUser": "yes",
    "PrivateNetwork": "yes",
    "RestrictAddressFamilies": "AF_UNIX",
    "IPAddressDeny": "any",
    "MountAPIVFS": "yes",
    "ReadOnlyPaths": "/",
    "InaccessiblePaths": "-+/sys",
    "PrivateDevices": "yes",
    "PrivateTmp": "yes",
    "PrivateIPC": "yes",
    "PrivateUsers": "yes",
    "ProtectProc": "invisible",
    "ProcSubset": "pid",
    "ProtectKernelTunables": "yes",
    "ProtectKernelModules": "yes",
    "ProtectKernelLogs": "yes",
    "ProtectControlGroups": "yes",
    "ProtectClock": "yes",
    "ProtectHostname": "yes",
    "RestrictNamespaces": "yes",
    "RestrictSUIDSGID": "yes",
    "RestrictRealtime": "yes",
    "LockPersonality": "yes",
    "NoNewPrivileges": "yes",
    "CapabilityBoundingSet": "",
    "SystemCallArchitectures": "native",
    "SystemCallFilter": "@system-service",
    "SystemCallErrorNumber": "EPERM",
    "UMask": "0077",
    "MemoryMax": "2G",
    "MemorySwapMax": "0",
    "OOMPolicy": "continue",
    "TasksMax": "16",
    "LimitCORE": "0",
    "RuntimeMaxSec": "300",
}


def new_root():
    """An empty root folder, with the places where systemd puts what the process may see."""
    root = pathlib.Path(tempfile.mkdtemp(prefix="sandbox-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    root.chmod(0o755)
    for folder in ("usr", "proc", "sys", "dev", "tmp", "run", "var/tmp", "etc", "root", "package"):
        (root / folder).mkdir(parents=True)
    (root / "run.py").touch()
    for name in ("lib", "lib64"):
        (root / name).symlink_to(f"usr/{name}")
    return root


ROOT = new_root()


def command(script, package=None, *arguments):
    """The command that runs `script` with the folder `package` on its path. Its standard streams are pipes."""
    seen = ["/usr", f"{pathlib.Path(script).resolve()}:/run.py"]
    if package:
        seen.append(f"{pathlib.Path(package).resolve()}:/package")
    options = [f"--property={name}={value}" for name, value in LIMITS.items()]
    options += [f"--property=RootDirectory={ROOT}"] + [f"--property=BindReadOnlyPaths={path}" for path in seen]
    return ["sudo", "-n", "systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--working-directory=/", *options,
            "/usr/bin/python3", "-I", "-B", "/run.py", *arguments]


def run(script, package=None, *arguments, **options):
    return subprocess.run(command(script, package, *arguments), **options)
