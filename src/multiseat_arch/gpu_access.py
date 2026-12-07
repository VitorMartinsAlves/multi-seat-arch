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


def configure_kwin_gpu(env: dict[str, str], card: str) -> None:
    """Select the render node of the leased card, not arbitrary seat0 GPUs."""
    env.pop("KWIN_RENDER_NODES", None)
    nodes = render_nodes(card)
    if nodes:
        # KWin >= 6.7.4 honors this; older supported builds discover by DRM id.
        env["KWIN_RENDER_NODES"] = ":".join(map(str, nodes))
    if not report_render_access(card):
        print(f"MSA GPU: KWin startup without verified render access for {card}",
              file=sys.stderr)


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


def gpu_status() -> dict:
    """Collect comparable renderer and scheduling information in each seat."""
    import shutil
    import subprocess

    seat = os.environ.get("XDG_SEAT", "")
    match = re.fullmatch(r"seat-(card[0-9]+)-[A-Za-z0-9_-]+", seat)
    card = os.environ.get("MSA_GPU_CARD", "") or (match.group(1) if match else "")
    nodes = render_nodes(card) if card else sorted(Path("/dev/dri").glob("renderD*"))
    result = {
        "uid": os.getuid(),
        "seat": seat,
        "card": card,
        "environment": {name: os.environ[name] for name in (
            "WAYLAND_DISPLAY", "DISPLAY", "DRI_PRIME", "LIBGL_ALWAYS_SOFTWARE",
            "MESA_LOADER_DRIVER_OVERRIDE", "GALLIUM_DRIVER", "VK_ICD_FILENAMES",
            "VK_DRIVER_FILES", "MESA_VK_WSI_PRESENT_MODE",
        ) if name in os.environ},
        "render_nodes": {str(node): os.access(node, os.R_OK | os.W_OK) for node in nodes},
        "nice": os.getpriority(os.PRIO_PROCESS, 0),
    }
    for name, flags in (("glxinfo", ["-B"]), ("vulkaninfo", ["--summary"])):
        binary = shutil.which(name)
        if not binary:
            result[name] = {"error": "command not installed"}
            continue
        try:
            proc = subprocess.run([binary, *flags], text=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=15, check=False)
            result[name] = {"returncode": proc.returncode, "output": proc.stdout}
        except (OSError, subprocess.TimeoutExpired) as exc:
            result[name] = {"error": str(exc)}
    return result
