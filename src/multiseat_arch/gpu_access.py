"""Report render-node access in the actual unprivileged Plasma session."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path


def render_nodes(card: str, sys_root: Path = Path("/sys/class/drm"),
                 dev_root: Path = Path("/dev/dri")) -> list[Path]:
    if not re.fullmatch(r"card[0-9]+", card):
        return []
    try:
        gpu = (sys_root / card / "device").resolve(strict=True)
    except OSError:
        return []
    result = []
    for node in sys_root.glob("renderD*"):
        if not re.fullmatch(r"renderD[0-9]+", node.name):
            continue
        try:
            if (node / "device").resolve(strict=True) == gpu:
                result.append(dev_root / node.name)
        except OSError:
            continue
    return sorted(result)


def configure_kwin_gpu(env: dict[str, str], card: str, *, required: bool = False) -> None:
    """Select the render node of the leased card, not arbitrary seat0 GPUs."""
    env.pop("KWIN_RENDER_NODES", None)
    nodes = render_nodes(card)
    if nodes:
        # KWin >= 6.7.4 honors this; older supported builds discover by DRM id.
        env["KWIN_RENDER_NODES"] = ":".join(map(str, nodes))
    if not report_render_access(card):
        message = f"MSA GPU: KWin startup without verified render access for {card}"
        if required and nodes:
            # A known GPU with denied access is a broken session, not an
            # acceptable 10 FPS software-rendering fallback.
            raise RuntimeError(message + "; inspect PAM render ACL and logind")
        print(message, file=sys.stderr)


def report_render_access(card: str) -> bool:
    nodes = render_nodes(card)
    for node in nodes:
        try:
            fd = os.open(node, os.O_RDWR | os.O_CLOEXEC)
        except OSError as exc:
            print(f"MSA GPU: uid={os.getuid()} {node}: {exc}", file=sys.stderr)
        else:
            os.close(fd)
            print(f"MSA GPU: uid={os.getuid()} {node}: hardware render node accessible", file=sys.stderr)
            return True
    if card:
        print(f"MSA GPU: no accessible render node for {card}; software rendering possible. "
              "Check the user's render group and Mesa/Vulkan drivers.", file=sys.stderr)
    return False


def gpu_status(pids: list[int] | None = None, seconds: float = 2.0) -> dict:
    """Collect comparable renderer and scheduling information in each seat."""
    import shutil
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    from .gpu_diagnostics import process_snapshot, renderer_summary, sample_processes, own_graphics_processes

    seat = os.environ.get("XDG_SEAT", "")
    match = re.fullmatch(r"seat-(card[0-9]+)-[A-Za-z0-9_-]+", seat)
    card = os.environ.get("MSA_GPU_CARD", "") or (match.group(1) if match else "")
    nodes = render_nodes(card) if card else sorted(Path("/dev/dri").glob("renderD*"))
    # Sample the game before running renderer probes, which could perturb it.
    graphics = own_graphics_processes()
    sample_pids = sorted(set(pids or []) | set(graphics))
    process_sample = sample_processes(sample_pids, seconds) if sample_pids else None
    if process_sample:
        for process in process_sample["processes"]:
            process["role"] = graphics.get(process["pid"], "game")
        compositor_sample = {**process_sample, "processes": [p for p in process_sample["processes"]
                             if p["role"] != "game"]}
        process_sample = {**process_sample, "processes": [p for p in process_sample["processes"]
                          if p["role"] == "game"]}
    else:
        compositor_sample = None
    access = {}
    for node in nodes:
        try:
            fd = os.open(node, os.O_RDWR | os.O_CLOEXEC)
        except OSError:
            access[str(node)] = False
        else:
            os.close(fd)
            access[str(node)] = True
    result = {
        "uid": os.getuid(),
        "seat": seat,
        "card": card,
        "environment": {name: os.environ[name] for name in (
            "WAYLAND_DISPLAY", "DISPLAY", "DRI_PRIME", "LIBGL_ALWAYS_SOFTWARE",
            "MESA_LOADER_DRIVER_OVERRIDE", "GALLIUM_DRIVER", "VK_ICD_FILENAMES",
            "VK_DRIVER_FILES", "MESA_VK_WSI_PRESENT_MODE", "MSA_GPU_PROFILE", "MSA_KWIN_TRACE_DIR",
        ) if name in os.environ},
        "render_nodes": access,
        "process": process_snapshot(os.getpid()),
        "game_sample": process_sample,
        "compositor_sample": compositor_sample,
    }
    probes = [
        ("glxinfo", "glxinfo", ["-B"]),
        ("vulkaninfo", "vulkaninfo", ["--summary"]),
        ("eglinfo", "eglinfo", ["-B"]),
        ("kwin", "qdbus6", ["org.kde.KWin", "/KWin", "supportInformation"]),
        ("outputs", "kscreen-doctor", ["-o"]),
        ("wayland", "wayland-info", []),
    ]
    session = os.environ.get("XDG_SESSION_ID", "")
    if session:
        probes.append(("logind", "loginctl", ["show-session", session,
                       "-p", "Active", "-p", "State", "-p", "Seat", "-p", "Type", "-p", "Scope"]))

    def probe(spec):
        name, program, flags = spec
        binary = shutil.which(program)
        if not binary:
            return name, {"error": "command not installed"}
        try:
            proc = subprocess.run([binary, *flags], text=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=15, check=False)
            return name, {"returncode": proc.returncode, "output": proc.stdout}
        except (OSError, subprocess.TimeoutExpired) as exc:
            return name, {"error": str(exc)}

    with ThreadPoolExecutor(max_workers=3) as pool:
        result.update(pool.map(probe, probes))
    result["renderer_summary"] = renderer_summary(result)
    return result
