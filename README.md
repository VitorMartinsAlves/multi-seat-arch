# Multi Seat Arch — One PC, multiple users on Linux

Multiseat on Arch Linux/CachyOS with KDE Plasma 6 and a shared GPU using DRM leases. Each physical monitor receives its own KWin Wayland session, keyboard, mouse and user. The system KWin package is not replaced. Other desktop environments are no longer supported.

**[Website (English)](https://vitormartinsalves.github.io/multi-seat-arch/) · [Site em português](https://vitormartinsalves.github.io/multi-seat-arch/pt-br/) · [Setup guide](https://vitormartinsalves.github.io/multi-seat-arch/guide/one-pc-two-users/)** (after GitHub Pages is enabled)

Use one computer with two monitors, keyboards and mice for separate users at the same time. An experimental open-source multiseat alternative for Arch Linux/CachyOS users looking for independent physical workstations, rather than an extended desktop or a virtual machine.

## Install

```bash
git clone https://github.com/VitorMartinsAlves/multi-seat-arch.git
cd multi-seat-arch
bash scripts/install.sh
multi-seat-arch doctor
multi-seat-arch-gui
```

The installer builds drm-lease-manager and an isolated patched KWin matching the installed version. It also builds the patched Atrium/PAM backend for independent KDE/SDDM login screens.

Configure one monitor per seat, assign peripherals, validate and start. Log in with distinct local users on the KDE greeters. Use `sudo multi-seat-arch restore` to return to the normal desktop. Do not enable boot autostart until both seats have been tested.

## Gaming and performance

Both seats must have access to the GPU render node, not just the compositor's leased display node. Check [the GPU validation guide](docs/GPU_PERFORMANCE.md). Hardware compatibility and simultaneous gaming FPS require testing on the target machine; CI cannot certify them.

## Development

```bash
python -m compileall -q src
python -m unittest discover -s tests -v
for script in scripts/*.sh; do bash -n "$script"; done
```

See [architecture](docs/plasma-experimental.md), [performance code review](docs/CODE_REVIEW_2026-12-07.md), [second review](docs/CODE_REVIEW_2026-12-07_SECOND_PASS.md), [third review](docs/CODE_REVIEW_2026-12-07_THIRD_PASS.md), [fourth review](docs/CODE_REVIEW_2026-12-07_FOURTH_PASS.md), and [attribution](ATTRIBUTION.md). GPL-2.0.
