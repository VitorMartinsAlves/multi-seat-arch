"""Verify the real KWin process and renderer without changing driver settings."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path


def process_identity(pid: int, proc: Path = Path("/proc")) -> tuple[int, int] | None:
    try:
        fields = (proc / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
        # Field 3 is state, field 22 is starttime. Ignore zombies.
        if fields[0] in {"Z", "X", "x"}:
            return None
        return pid, int(fields[19])
    except (OSError, ValueError, IndexError):
        return None


def require_same_process(identity: tuple[int, int]) -> None:
    if process_identity(identity[0]) != identity:
        raise RuntimeError("KWin exited or restarted; the old desktop cannot recover its Wayland connections")


def compositor_renderer(info: str) -> dict:
    match = re.search(r"^OpenGL renderer string:\s*(.+)$", info, re.MULTILINE)
    renderer = match.group(1).strip() if match else None
    software = bool(re.search(r"llvmpipe|lavapipe|softpipe|swrast|software rasterizer",
                              renderer or "", re.I))
    if re.search(r"^Compositing Type:\s*QPainter\s*$", info, re.MULTILINE):
        return {"renderer": renderer, "hardware": False, "reason": "QPainter software composition"}
    if re.search(r"^Compositing is not active\s*$", info, re.MULTILINE):
        return {"renderer": renderer, "hardware": False, "reason": "composition inactive"}
    if software:
        return {"renderer": renderer, "hardware": False, "reason": "software renderer"}
    return {"renderer": renderer, "hardware": True if renderer else None, "reason": None}


def verify_renderer(pid: int, env: dict[str, str], timeout: float = 8.0) -> dict:
    """Only trust supportInformation from this exact KWin D-Bus owner."""
    busctl, qdbus = shutil.which("busctl"), shutil.which("qdbus6")
    if not busctl or not qdbus:
        return {"hardware": None, "reason": "D-Bus tools missing"}
    deadline = time.monotonic() + timeout

    def run(args):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        try:
            result = subprocess.run(args, env=env, text=True, capture_output=True,
                                    timeout=min(remaining, 2.0), check=False)
            return result.stdout.strip() if result.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            return None

    owner_cmd = [busctl, "--user", "call", "org.freedesktop.DBus",
                 "/org/freedesktop/DBus", "org.freedesktop.DBus",
                 "GetConnectionUnixProcessID", "s", "org.kde.KWin"]
    while time.monotonic() < deadline:
        owner = run(owner_cmd)
        if owner == f"u {pid}":
            info = run([qdbus, "org.kde.KWin", "/KWin", "supportInformation"])
            if info and run(owner_cmd) == owner:
                result = compositor_renderer(info)
                if result["hardware"] is not None:
                    return result
        elif owner and re.fullmatch(r"u \d+", owner):
            raise RuntimeError(f"Another KWin owns this user's D-Bus service ({owner}); expected PID {pid}")
        time.sleep(min(.15, max(0.0, deadline - time.monotonic())))
    return {"hardware": None, "reason": "renderer could not be verified"}
