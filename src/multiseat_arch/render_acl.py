"""Scoped render-node permissions for authenticated Atrium sessions.

Render nodes allow GPU command submission without KMS ownership. Never grant
access to primary card nodes. Keep ACLs ephemeral and preserve existing entries.
"""
from __future__ import annotations

import fcntl
import json
import os
import pwd
import re
import stat
import subprocess
import sys
import syslog
from contextlib import contextmanager
from pathlib import Path

from .gpu_access import render_nodes

STATE = Path("/run/multi-seat-arch-render")
SEAT_RE = re.compile(r"seat-(card[0-9]+)-[A-Za-z0-9_-]+")
NODE_RE = re.compile(r"/dev/dri/renderD[0-9]+")


def _log(message: str, *, error: bool = False) -> None:
    # PAM exec normally discards stdout/stderr. Keep useful diagnostics in
    # the journal without recording any authentication credentials.
    syslog.openlog("multi-seat-arch-render")
    syslog.syslog(syslog.LOG_WARNING if error else syslog.LOG_INFO, message)


def _command(*args: str) -> str:
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=5, env={"PATH": "/usr/bin", "LC_ALL": "C"}).stdout


def _acl(node: Path) -> dict[str, str]:
    entries = {}
    for line in _command("/usr/bin/getfacl", "-cpn", "--", str(node)).splitlines():
        fields = line.split("#", 1)[0].strip().split(":")
        if len(fields) == 3:
            entries[":".join(fields[:2])] = fields[2]
    return entries


def _can_read_write(user: str, node: Path) -> bool:
    # Test as the actual account, including its normal supplementary groups.
    account = pwd.getpwnam(user)
    groups = os.getgrouplist(user, account.pw_gid)
    return subprocess.run(
        ["/usr/bin/python", "-I", "-c",
         "import os,sys; fd=os.open(sys.argv[1],os.O_RDWR|os.O_CLOEXEC); os.close(fd)",
         str(node)], user=account.pw_uid,
        group=account.pw_gid, extra_groups=groups,
        env={"PATH": "/usr/bin", "LC_ALL": "C"},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        check=False).returncode == 0


def _identity(node: Path) -> list[int]:
    if not NODE_RE.fullmatch(str(node)):
        raise ValueError("not a render node")
    info = node.lstat()
    if not stat.S_ISCHR(info.st_mode):
        raise ValueError("not a character device")
    return [info.st_dev, info.st_ino, info.st_rdev]


@contextmanager
def _lock():
    if os.geteuid() != 0:
        raise PermissionError("render ACL helper requires root")
    STATE.mkdir(mode=0o700, exist_ok=True)
    info = STATE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise PermissionError("unsafe render ACL state directory")
    with (STATE / "lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _restore_record(record: dict) -> None:
    node = Path(record["node"])
    uid = int(record["uid"])
    if uid < 1000 or not NODE_RE.fullmatch(str(node)):
        raise ValueError("invalid render ACL record")
    try:
        if _identity(node) != record["identity"]:
            return
    except FileNotFoundError:
        return
    if _acl(node).get(f"user:{uid}") != "rw-":
        return  # do not overwrite an external ACL change
    old = record["old"]
    if old is None:
        _command("/usr/bin/setfacl", "-n", "-x", f"u:{uid}", "--", str(node))
    elif re.fullmatch(r"[r-][w-][x-]", old):
        _command("/usr/bin/setfacl", "-n", "-m", f"u:{uid}:{old}", "--", str(node))


def _restore_file(path: Path) -> None:
    records = json.loads(path.read_text())
    for record in records:
        _restore_record(record)
    path.unlink(missing_ok=True)


def _write(path: Path, records: list[dict]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(records))
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def grant(user: str, seat: str) -> None:
    match = SEAT_RE.fullmatch(seat)
    if not match:
        return
    account = pwd.getpwnam(user)
    if account.pw_uid < 1000 or account.pw_uid == 65534:
        return
    uid = account.pw_uid
    with _lock():
        path = STATE / f"{seat}-{uid}.json"
        records = json.loads(path.read_text()) if path.exists() else []
        # An already-open PAM session may invoke the hook again. Don't revoke
        # the existing ACL while its compositor and games are running.
        for node in render_nodes(match.group(1)):
            identity = _identity(node)
            if _can_read_write(user, node):
                continue
            acl = _acl(node)
            # Never widen the existing ACL mask and thus unrelated accounts'
            # access. A render node with a restrictive mask needs admin action.
            if not acl.get("mask:", acl.get("group:", "")).startswith("rw"):
                _log(f"Restrictive ACL mask on {node}", error=True)
                continue
            # If an administrator or udev changed this ACL since our first
            # grant, the new value is the baseline. Do not restore a stale
            # baseline from before that external change.
            records = [r for r in records if r.get("node") != str(node)]
            record = {"node": str(node), "uid": uid, "identity": identity,
                      "old": acl.get(f"user:{uid}")}
            records.append(record)
            _write(path, records)  # persist before mutation for crash recovery
            _command("/usr/bin/setfacl", "-n", "-m", f"u:{uid}:rw", "--", str(node))
            if not _can_read_write(user, node):
                _log(f"{user} still cannot open {node}", error=True)
            else:
                _log(f"Opened {node} as {user}")


def release(user: str, seat: str) -> None:
    if not SEAT_RE.fullmatch(seat):
        return
    account = pwd.getpwnam(user)
    with _lock():
        path = STATE / f"{seat}-{account.pw_uid}.json"
        if path.exists():
            _restore_file(path)


def cleanup_all() -> None:
    if os.geteuid() != 0 or not STATE.exists():
        return
    try:
        with _lock():
            for path in STATE.glob("seat-card*.json"):
                try:
                    _restore_file(path)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    _log(f"ACL cleanup: {exc}", error=True)
    except (OSError, ValueError) as exc:
        print(f"MSA render ACL cleanup: {exc}", file=sys.stderr)


def main(args: list[str]) -> int:
    try:
        if args == ["--cleanup"]:
            cleanup_all()
            return 0
        if args or os.geteuid() != 0 or os.environ.get("PAM_SERVICE") != "atrium":
            return 0
        user = os.environ.get("PAM_USER", "")
        seat = os.environ.get("XDG_SEAT", "")
        if user and seat:
            if os.environ.get("PAM_TYPE") == "open_session":
                grant(user, seat)
            elif os.environ.get("PAM_TYPE") == "close_session":
                release(user, seat)
        else:
            _log("PAM_USER or XDG_SEAT missing", error=True)
        return 0
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        _log(f"ACL operation failed: {exc}", error=True)
        return 1
