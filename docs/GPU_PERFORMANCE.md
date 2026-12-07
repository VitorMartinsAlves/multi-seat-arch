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

## Presentation compatibility and frame pacing

The default profile `auto` chooses compositing (no direct scanout) on cards
with multiple enabled seats and native KWin behavior on single-seat cards.
This is a deliberately reversible compatibility choice: direct scanout can
reduce copying and latency, but can also trigger driver-specific frame-pacing
problems. KDE bug 528669 describes lower FPS with direct scanout on Intel
hardware; that is not proof of this project's root cause.

```bash
sudo multi-seat-arch gpu-profile auto
sudo multi-seat-arch gpu-profile native
sudo multi-seat-arch gpu-profile composited
sudo multi-seat-arch gpu-profile normal-priority
```

Choose one profile and fully restore/reactivate multiseat before testing both
seats. A snapshot is taken on activation; existing compositors are not changed.
Normal-priority is an experiment that also suppresses elevated EGL context
priority requests, not a guaranteed improvement. Normal desktop KWin is untouched.
No mode sets a game FPS limit.

To capture KWin presentation timing, select a profile with `--trace`, restore
and reactivate, reproduce the stutter and log out to flush the files:

```bash
sudo multi-seat-arch gpu-profile auto --trace
# Files: ~/.local/state/multi-seat-arch/kwin-traces/<seat-login>/*.csv
multi-seat-arch gpu-trace-summary "/path/to/kwin perf statistics DP-1.csv"
sudo multi-seat-arch gpu-profile auto
```

Tracing grows files with every output presentation; use briefly. Idle output
gaps are normal, so analyze the active gameplay interval. KWin presentation
statistics are not in-game FPS.

For game acceptance use MangoHud `log_interval=0`, steady-state matching scenes
and comparable capture lengths, without FPS caps. Name the CSVs according to
their actual seat and launch order:

```bash
multi-seat-arch gpu-benchmark --solo-a solo-a.csv --solo-b solo-b.csv \
  --first-a a-first-a.csv --first-b a-first-b.csv \
  --reverse-a b-first-a.csv --reverse-b b-first-b.csv
```

The default acceptance thresholds are mean FPS >=30, normalized balance >=0.75,
no >=250 ms frame freeze, and bounded p99 frametime regression. Adjust FPS and
balance thresholds to the game/hardware via --min-fps and --min-balance.
The synthetic regression case 200 vs 15 FPS is deliberately rejected.
No benchmark is run automatically by CI on physical GPUs.

## Third review: lease readiness and trustworthy captures

The root-owned DLM socket directory is private to Atrium and the daemon.
The service now uses systemd READY notification before launching the login
manager. A lease request has bounded socket waits, safe handling of closed
peers, and a bounded retry deadline. The launcher identifies the KWin child
and its exact socket instead of accepting an unrelated new Wayland socket.
It rejects a different reported physical output when the protocol exposes names.

`gpu-status` now samples KWin and Xwayland alongside game processes, allowing
comparison of compositor contention even when no game PID is supplied.
`gpu-benchmark` rejects duplicate CSVs, malformed data, inconsistent per-frame
sampling and captures shorter than 30 seconds by default (`--min-seconds`).
It also flags elapsed gaps of 250 ms or more. A passing report still cannot
certify the game was played in identical scenes or that the files were captured
simultaneously; record those conditions manually.

## Fifth review: isolate the contention variables

The profiles now form an independent two-by-two experiment. Keep the existing
auto default until real measurements show otherwise.

| Profile | Direct scanout | Elevated EGL priority |
|---|---|---|
| native | Upstream default | Upstream default |
| composited | Disabled | Upstream default |
| native-normal-priority | Upstream default | Suppressed |
| normal-priority | Disabled | Suppressed |

With both games running, collect their real PIDs and run once:

```bash
sudo multi-seat-arch gpu-live --pid-a 1234 --pid-b 5678 --seconds 10 > simultaneous.json
```

Replace the sample PIDs. Repeat flags for additional game processes of the same
user. This samples the two groups in the same monotonic time window, compares
CPU quota and weight paths, thread scheduling, affinity, cumulative runnable
queue delay, GPU engine activity and driver-reported DRM memory. It does not
change priority or launch any program as root. Use gpu-status in each actual
session to verify the renderer and compositor. Missing data remains unknown;
per-thread wait totals and memory across clients must not be interpreted as
wall-clock delay or unique physical GPU memory. CPU schedstat wait accounting
depends on the kernel configuration. The report measures contention, not FPS.

The benchmark also requires each simultaneous run to retain at least 40% of
its own solo FPS by default (adjust with --min-solo-fraction). This prevents an
equally degraded result such as 200/200 FPS solo and 40/40 simultaneous from
passing merely because the slowdown is symmetric. This is an explicit
acceptance target, not an FPS cap or a guarantee for every workload.
