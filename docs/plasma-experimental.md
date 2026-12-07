# KDE Plasma / KWin architecture

The only supported desktop is Plasma 6 on Wayland. Each output is assigned a DRM lease by drm-lease-manager, consumed by a patched KWin built from the installed version. XWayland is launched by KDE's wrapper. Atrium/PAM logins use separate user sessions and display sockets. The original system KWin remains untouched.

Build via `bash scripts/install.sh`; the installer also builds Atrium for dynamic login. To restore the ordinary KDE desktop, use `sudo multi-seat-arch restore`.

The kernel/driver must support DRM leasing. Validate both independent outputs, input routing, OpenGL and Vulkan rendering, and simultaneous gaming using [GPU_PERFORMANCE.md](GPU_PERFORMANCE.md) before enabling autostart.
