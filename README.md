# Multi Seat Arch — KDE Plasma

Multiseat on Arch Linux/CachyOS with KDE Plasma 6 and a shared GPU using DRM leases. Each physical monitor receives its own KWin Wayland session, keyboard, mouse and user. The system KWin package is not replaced. Other desktop environments are no longer supported.

## Install

```bash
git clone -b experimental/plasma-drm-lease-v1 https://github.com/VitorMartinsAlves/multi-seat-arch.git
cd multi-seat-arch
bash scripts/install.sh
multi-seat-arch doctor
multi-seat-arch-gui
```

The installer builds drm-lease-manager and an isolated patched KWin matching the installed version. For independent KDE/SDDM login screens, also run `bash scripts/build-atrium-login-manager.sh` and `sudo multi-seat-arch login-enable`. Fixed-user sessions do not require Atrium.

Configure one monitor and distinct local user per seat, assign peripherals, validate and start. Use `sudo multi-seat-arch restore` to return to the normal desktop. Do not enable boot autostart until both seats have been tested.

## Gaming and performance

Both seats must have access to the GPU render node, not just the compositor's leased display node. Check [the GPU validation guide](docs/GPU_PERFORMANCE.md). Hardware compatibility and simultaneous gaming FPS require testing on the target machine; CI cannot certify them.

## Development

```bash
python -m compileall -q src
python -m unittest discover -s tests -v
for script in scripts/*.sh; do bash -n "$script"; done
```

See [architecture](docs/plasma-experimental.md) and [attribution](ATTRIBUTION.md). GPL-2.0.
