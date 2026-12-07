# KDE multiseat performance review — 2026-12-07

## Findings and changes

| Severity | Finding | Resolution |
|---|---|---|
| Critical | The previous createNonMasterFd patch duplicated the compositor's DRM lease; that method serves wp_drm_lease_device_v1, not XWayland rendering. | Stop advertising nested DRM leasing in already-leased KWin and keep the inherited fd close-on-exec in KWin. VR direct DRM leasing within MSA is not supported. |
| High | KWin's render device scan was independent of its selected display card. | Discover the matching render node using sysfs and set KWIN_RENDER_NODES for KWin versions supporting it. Never force software rendering or override application GPU selection. |
| High | Authenticated users had an isolated Wayland runtime but a normal systemd/D-Bus runtime; the KDE wrapper publishes relative socket names. | Keep isolated directories only for the shared greeter account and use the canonical user runtime after authentication. Preserve the seat-local X11 display/authority pair and clear stale activation variables. |
| High | The lease manager used the global/default configuration, potentially creating leases for unselected connectors and consuming scarce CRTC/plane resources. | Generate explicit per-card configuration for enabled seats and use a pinned lease manager source. Do not guess hardware plane IDs. |
| Critical | The legacy input ACL layer used Seat.user even in dynamic login, while the GUI populated the same legacy username for all seats. | Do not issue legacy input ACLs in Atrium mode. KWin uses the authenticated logind session for input access; old project grants are revoked by the normal cleanup. |
| High | Access checks used permission bits, not actual render-node open, and the PAM grant could revoke an existing grant when reopened. | Open as the actual user and keep repeated grants idempotent; preserve prior ACLs. Exercise real ACLs with two disposable users in Arch CI; this is not physical GPU validation. |
| Medium | A listening wrapper socket was mistaken for compositor readiness; failure before returning a child handle could leave KWin running. | Protocol-level Wayland readiness check and terminate failed launches; monitor compositor and session lifetimes. |
| Medium | Tests only patched synthetic KWin fixtures; build stamp could be written before staged binary dependency validation. | CI now applies patches to real KWin 6.7.5/6.8.2 and pinned Atrium source; validate staged binary dependencies before installing. |
| Medium | Previous CPU/I/O weight changes applied to the fixed-user compatibility route, not the normal Atrium/PAM login. | Report actual game cgroups, scheduler and CPU affinity rather than assume equal weights. No privileged global scheduler tuning. |
| Medium | Renderer enumeration did not prove what the real game used. | Add per-process DRM fdinfo samples and comparison of seat-local reports. |

## Sources checked

- KDE KWin v6.7.5 and v6.8.2: src/core/gpumanager.cpp,
  src/core/session_logind.cpp, src/core/drmdevice.cpp, src/wayland_server.cpp,
  src/wayland/drmlease_v1.cpp, src/helpers/wayland_wrapper/kwin_wrapper.cpp.
- Atrium revision 94db43b9e6dc6c109b03d5dd40668c938987a96e: session runner,
  auth/PAM, privilege dropping and compositor environment.
- AGL DRM lease manager revision 68c48758c46d93c8e83abb2fb1ec168fa13d1a53:
  lease configuration, connector/CRTC/plane selection and client socket lifetime.
- Linux DRM uAPI: https://docs.kernel.org/gpu/drm-uapi.html
- Wayland DRM leasing protocol: https://wayland.app/protocols/drm-lease-v1

## Remaining physical verification

This is an architecture and runtime correction, not proof of equal FPS.
Actual KWin/Atrium builds and two physical sessions must be tested on the target
GPU. Hardware plane topology and driver GPU scheduling cannot be validated in
a CPU-only GitHub Actions runner. A single-compositor approach such as a
split-screen instance launcher differs fundamentally from two isolated KWin
sessions; consider it only if the real two-seat benchmark still demonstrates
an imbalance after the corrected rendering path is verified. Follow
[GPU_PERFORMANCE.md](GPU_PERFORMANCE.md).
