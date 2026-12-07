# Simultaneous gaming validation

A 200 versus 10–15 FPS imbalance is not a normal acceptance target. Equal
access to the render node and equivalent KWin paths are necessary, but the
kernel/driver still schedules one physical GPU and DRM leasing allocates
display objects, not GPU time. No FPS result is inferred from unit tests.

## Update

Restore the regular desktop before rebuilding the isolated KWin. Install with
`bash scripts/install.sh`, then verify `multi-seat-arch doctor`. The new engine
build pins its reviewed upstream revision and generates per-card lease config
for only the enabled monitors. Do not enable boot autostart before physical tests.

## Gather evidence on both seats, without sudo

First run the same game and identify its actual process (not just the Steam
launcher) with `ps -u "$USER" -o pid,comm`. Use an extra `--pid` for any relevant
rendering child.

```bash
multi-seat-arch gpu-status --pid GAME_PID --sample-seconds 5 > seat-a.json
# On the other logged-in seat:
multi-seat-arch gpu-status --pid GAME_PID --sample-seconds 5 > seat-b.json
# After placing both files in the same directory:
multi-seat-arch gpu-compare seat-a.json seat-b.json
```

The report checks actual open(O_RDWR) render-node access, OpenGL/GLX direct
rendering, EGL, Vulkan enumeration, KWin support info, display modes, logind
state, CPU affinity, cgroup CPU/I/O weights and real game DRM fdinfo counters.
DRM engine deltas depend on driver support; missing counters mean unknown.
Vulkan enumeration can include software devices even when the game uses a
hardware GPU. Neither open() nor a renderer string alone proves balanced FPS.

If a render node is denied, inspect `journalctl -b -t multi-seat-arch-render` and `journalctl -b -u msa-app-login-manager.service`
and `getfacl /dev/dri/renderD*`. The PAM hook grants only the selected render
node and records prior permissions. Never chmod primary card nodes or grant
the whole video group to compensate. The code deliberately does not widen an
existing restrictive ACL mask; administrator action is required in that case.

## Physical acceptance test

Use the same lightweight game, scene, resolution, refresh rate, graphics settings,
and API. Record average FPS, 1% low and frametimes with MangoHud or the game's
benchmark. Repeat at least three runs per case after shader warmup.

| Case | A | B |
|---|---|---|
| Single A | game running | idle |
| Single B | idle | game running |
| Simultaneous A first | game running | game running |
| Simultaneous B first | game running | game running |

Compare native Wayland and XWayland/Proton separately. Record both seats' solo
baseline and simultaneous-to-solo FPS ratios, not just absolute FPS. Test
uncapped first; a separate run with equal caps is useful for diagnosing GPU
saturation but is not a fix. Ensure native and 32-bit graphics drivers required
by the game are installed (vendor-specific; no blanket installation here).
Use comparable screen settings; fractional scaling, refresh rates, VRR and
direct scanout may otherwise produce different paths.

If both seats use hardware rendering but FPS remains asymmetric, compare game
engine activity, CPU limits and KWin output/presentation timing. If performance
follows launch order rather than monitor/user, investigate GPU scheduling and
the competing compositors. If it follows a monitor, inspect its CRTC/planes,
refresh rate and mode. The kernel does not guarantee 50/50 GPU time, and two
separate compositors are not equivalent to two games in one desktop session.

No physical GPU benchmark is performed by the CI.
