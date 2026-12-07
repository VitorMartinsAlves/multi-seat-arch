#!/usr/bin/env python3
"""Keep the inherited KMS capability private to KWin, not Wayland clients."""
from __future__ import annotations

import sys
from pathlib import Path

MARKER = "MULTI_SEAT_ARCH_PRIVATE_KMS"


def transform(path: Path, anchor: str, replacement: str) -> None:
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return
    if source.count(anchor) != 1:
        raise RuntimeError(f"KWin upstream anchor changed: {path}")
    path.write_text(source.replace(anchor, replacement, 1), encoding="utf-8")


def patch_tree(root: Path) -> None:
    server = root / "src/wayland_server.cpp"
    anchor = """    if (auto backend = qobject_cast<DrmBackend *>(kwinApp()->outputBackend())) {
        m_leaseManager = new DrmLeaseManagerV1(backend, m_display, m_display);
    }"""
    # The nested leasing protocol requires a non-master DRM fd, not the
    # compositor's own lease. A seat is already a lessee; don't advertise it
    # to VR clients or Xwayland. Ordinary linux-dmabuf is unaffected.
    transform(server, anchor, """    // MULTI_SEAT_ARCH_PRIVATE_KMS: this compositor already holds a lease.
    if (qEnvironmentVariableIsEmpty("KWIN_DRM_LEASE_FD") && qEnvironmentVariableIsEmpty("KWIN_DRM_LEASE")) {
        if (auto backend = qobject_cast<DrmBackend *>(kwinApp()->outputBackend())) {
            m_leaseManager = new DrmLeaseManagerV1(backend, m_display, m_display);
        }
    }""")
    main = root / "src/main_wayland.cpp"
    anchor = "    QProcessEnvironment environment = QProcessEnvironment::systemEnvironment();"
    transform(main, anchor, """    // MULTI_SEAT_ARCH_PRIVATE_KMS: inherited through the wrapper, but
    // never inherit this display-control fd into Xwayland or other apps.
    const QByteArray leaseFdValue = qgetenv("KWIN_DRM_LEASE_FD");
    if (!leaseFdValue.isEmpty()) {
        bool ok = false;
        const int leaseFd = leaseFdValue.toInt(&ok);
        const int flags = ok && leaseFd >= 3 ? fcntl(leaseFd, F_GETFD) : -1;
        if (flags < 0 || fcntl(leaseFd, F_SETFD, flags | FD_CLOEXEC) < 0) {
            std::cerr << "Invalid inherited DRM lease fd" << std::endl;
            return 1;
        }
    }
    QProcessEnvironment environment = QProcessEnvironment::systemEnvironment();
    environment.remove("KWIN_DRM_LEASE_FD");
    environment.remove("KWIN_DRM_LEASE");
    environment.remove("KWIN_DRM_DEVICES");
    environment.remove("KWIN_RENDER_NODES");
    environment.remove("MSA_KWIN_NORMAL_PRIORITY");
    environment.remove("KWIN_DRM_NO_DIRECT_SCANOUT");
    environment.remove("KWIN_LOG_PERFORMANCE_DATA");""")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-kwin-seat-isolation.py /path/to/kwin-source")
    patch_tree(Path(sys.argv[1]).resolve())
