"""Session-level GPU and sandbox diagnostics for Plasma."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path


def _command_result(command: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=8, check=False)
        return proc.returncode, proc.stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)


def _write_session_health() -> None:
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    path = runtime / "multi-seat-arch-health.log"
    lines = [
        f"uid={os.getuid()}",
        f"seat={os.environ.get('XDG_SEAT', '')}",
        f"wayland={os.environ.get('WAYLAND_DISPLAY', '')}",
        f"display={os.environ.get('DISPLAY', '')}",
    ]
    try:
        status = Path("/proc/self/status").read_text(encoding="utf-8")
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs"):
            match = re.search(rf"^{key}:\s*(.+)$", status, flags=re.MULTILINE)
            if match:
                lines.append(f"{key}={match.group(1).strip()}")
    except OSError as exc:
        lines.append(f"status_error={exc}")
    for name in ("unshare", "bwrap"):
        binary = shutil.which(name)
        if not binary:
            continue
        command = [binary, "--user", "--map-root-user", "/usr/bin/true"] if name == "unshare" else [binary, "--unshare-user", "--unshare-pid", "--ro-bind", "/", "/", "/usr/bin/true"]
        code, output = _command_result(command)
        lines.append(f"{name}_rc={code}")
        if output:
            lines.append(f"{name}_output={output}")
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


