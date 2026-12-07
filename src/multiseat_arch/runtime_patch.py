from __future__ import annotations

from types import ModuleType


def _seat_service_properties() -> list[str]:
    """Properties shared by every graphical seat service.

    systemd + PAM can preserve root capabilities while opening a PAM session
    before dropping to User=. bubblewrap (used by Steam pressure-vessel) and
    Chromium intentionally reject that state. The compositor does not need
    Linux capabilities because DRM access comes from the lease and evdev access
    comes from explicit per-seat ACLs, so make the user session capability-free.

    Keep namespaces explicitly available: Steam, Chromium, Flatpak and similar
    sandboxed applications create their own user/mount/pid namespaces.
    """
    return [
        "PAMName=login",
        "UMask=0006",
        "CapabilityBoundingSet=",
        "AmbientCapabilities=",
        "RestrictNamespaces=no",
        "PrivateUsers=no",
        "NoNewPrivileges=no",
        "Restart=on-failure",
        "RestartSec=1s",
        "TimeoutStartSec=20s",
        "ExecStartPre=/bin/sleep 0.1",
    ]


def install(backend: ModuleType) -> None:
    if getattr(backend, "_msa_runtime_patch_installed", False):
        return

    original_persist = backend._persist_activation_error

    def persist_activation_error(exc: BaseException) -> None:
        original_persist(exc)
        try:
            sections: list[str] = []
            commands = [
                ("SEATS", ["loginctl", "list-seats", "--no-legend"]),
                (
                    "MSA UNITS",
                    ["systemctl", "list-units", "--all", "--plain", "--no-legend", "msa-*"],
                ),
            ]
            for title, command in commands:
                result = backend._run(command, check=False)
                sections.append(f"\n--- {title} ---\n{result.stdout.strip()}\n")

            units = backend._list_units(("msa-seat-", "msa-dlm-"))
            for unit in units:
                log = backend._run(
                    ["journalctl", "-u", unit, "-b", "--no-pager", "-o", "cat", "-n", "160"],
                    check=False,
                ).stdout.strip()
                sections.append(f"\n--- {unit} ---\n{log}\n")

            lease_lines: list[str] = []
            for base in backend._lease_runtime_dirs():
                if not base.exists():
                    continue
                for path in sorted(base.iterdir()):
                    try:
                        stat = path.stat()
                        lease_lines.append(
                            f"{path} uid={stat.st_uid} gid={stat.st_gid} mode={oct(stat.st_mode & 0o777)}"
                        )
                    except OSError as error:
                        lease_lines.append(f"{path}: {error}")
            if lease_lines:
                sections.append("\n--- DRM LEASE FILES ---\n" + "\n".join(lease_lines) + "\n")

            with backend.LAST_ERROR.open("a", encoding="utf-8") as handle:
                handle.write("".join(sections))
        except Exception:
            pass

    backend._persist_activation_error = persist_activation_error
    backend._msa_runtime_patch_installed = True
