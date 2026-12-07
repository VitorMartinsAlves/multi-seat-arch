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
    return sorted(dev_root / node.name for node in sys_root.glob("renderD*")
                  if (node / "device").resolve() == gpu)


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
