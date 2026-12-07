# KDE Plasma / KWin architecture

The only supported desktop is Plasma 6 on Wayland. Each output is assigned a DRM lease by drm-lease-manager, consumed by a patched KWin built from the installed version. XWayland is launched by KDE's wrapper. Fixed users and optional Atrium/PAM logins use separate user sessions and display sockets. The original system KWin remains untouched.

Build via `bash scripts/install.sh`; for dynamic login also build Atrium with `bash scripts/build-atrium-login-manager.sh` and enable it with `sudo multi-seat-arch login-enable`. To restore the ordinary KDE desktop, use `sudo multi-seat-arch restore`.

The kernel/driver must support DRM leasing. Validate both independent outputs, input routing, OpenGL and Vulkan rendering, and simultaneous gaming using [GPU_PERFORMANCE.md](GPU_PERFORMANCE.md) before enabling autostart.
