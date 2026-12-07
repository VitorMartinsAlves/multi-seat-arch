"""Generate only the requested DRM leases, with no global TOML overrides."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from collections.abc import Iterable

RUNTIME = Path("/run/multi-seat-arch-drm")
CONNECTOR = re.compile(r"(card[0-9]+)-([A-Za-z0-9_-]+)")


def lease_configs(connectors: Iterable[str]) -> dict[str, str]:
    cards: dict[str, list[tuple[str, str]]] = {}
    seen: set[str] = set()
    for connector in connectors:
        match = CONNECTOR.fullmatch(connector)
        if not match or connector in seen:
            raise ValueError(f"Invalid or duplicate DRM connector: {connector}")
        seen.add(connector)
        card, name = match.groups()
        cards.setdefault(card, []).append((connector, name))
    return {
        card: "\n".join(
            "[[lease]]\nname = " + json.dumps(full)
            + "\nconnectors = [" + json.dumps(name) + "]\n"
            for full, name in sorted(entries)
        )
        for card, entries in sorted(cards.items())
    }


def write_configs(connectors: Iterable[str], runtime: Path = RUNTIME) -> dict[str, Path]:
    configs = lease_configs(connectors)
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = runtime.lstat()
    if not runtime.is_dir() or runtime.is_symlink() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError(f"Unsafe DRM configuration directory: {runtime}")
    result = {}
    for card, contents in configs.items():
        path = runtime / f"{card}.toml"
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=runtime,
                                         prefix=".lease-", delete=False) as temp:
            try:
                temp.write(contents)
                temp.flush()
                os.replace(temp.name, path)
            finally:
                Path(temp.name).unlink(missing_ok=True)
        result[card] = path
    return result
