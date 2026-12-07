"""One immutable presentation policy per activation; normal KDE is untouched."""
from __future__ import annotations

import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

SETTINGS = Path("/etc/multi-seat-arch/gpu-profile.json")
ACTIVE = Path("/run/multi-seat-arch-gpu-profile.json")
MODES = {"auto", "native", "composited", "normal-priority", "native-normal-priority"}


def read_policy(path: Path = SETTINGS) -> dict:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {"mode": "auto", "trace": False}
    if not isinstance(data, dict) or data.get("mode") not in MODES or type(data.get("trace")) is not bool:
        raise ValueError(f"Invalid GPU profile: {path}")
    return data


def _write(path: Path, data: dict) -> None:
    if os.geteuid() != 0:
        raise PermissionError("GPU profiles require root")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".msa-gpu-", delete=False) as tmp:
        try:
            json.dump(data, tmp)
            tmp.flush()
            os.fchmod(tmp.fileno(), 0o644)
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def set_policy(mode: str, trace: bool = False) -> None:
    if mode not in MODES:
        raise ValueError("Invalid GPU profile")
    _write(SETTINGS, {"mode": mode, "trace": trace})


def snapshot(connectors, settings: Path = SETTINGS, active: Path = ACTIVE) -> None:
    data = read_policy(settings)
    data["card_counts"] = dict(Counter(c.split("-", 1)[0] for c in connectors))
    _write(active, data)


def clear_active(path: Path = ACTIVE) -> None:
    # Recovery should never be blocked by failure to remove diagnostic state.
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def apply_profile(env: dict[str, str], card: str, *, greeter: bool = False,
                  policy: dict | None = None) -> Path | None:
    # Ignore stale/inherited tuning values: both sessions on a card should
    # take the same path. This never changes the normal distro KWin.
    for key in ("KWIN_DRM_NO_DIRECT_SCANOUT", "MSA_KWIN_NORMAL_PRIORITY",
                "KWIN_LOG_PERFORMANCE_DATA", "MSA_KWIN_TRACE_DIR", "MSA_GPU_PROFILE"):
        env.pop(key, None)
    data = read_policy(ACTIVE) if policy is None else policy
    mode = data["mode"]
    shared = data.get("card_counts", {}).get(card, 0) > 1
    effective = "composited" if mode == "auto" and shared else "native" if mode == "auto" else mode
    if effective in {"composited", "normal-priority"}:
        env["KWIN_DRM_NO_DIRECT_SCANOUT"] = "1"
    if effective in {"normal-priority", "native-normal-priority"}:
        env["MSA_KWIN_NORMAL_PRIORITY"] = "1"
    env["MSA_GPU_PROFILE"] = effective
    if greeter or not data["trace"]:
        return None
    # Trace files contain frame timings, not screenshots or credentials.
    # Per-login private directories avoid overwrite and mixed-seat CSV data.
    state = Path.home() / ".local/state/multi-seat-arch/kwin-traces"
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    seat = env.get("XDG_SEAT", "seat")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", seat):
        raise ValueError("Invalid trace seat name")
    directory = Path(tempfile.mkdtemp(prefix=f"{seat}-", dir=state))
    env["KWIN_LOG_PERFORMANCE_DATA"] = "1"
    env["MSA_KWIN_TRACE_DIR"] = str(directory)
    return directory
