# Second performance and freeze review

## Confirmed defects

1. AGL DRM lease manager treated disconnect/release of any connected client
   as revocation of the active owner's lease. The local patch checks ownership,
   clears failed grants, and refuses partial/default lease startup.
2. The greeter-to-session handoff could race the asynchronous socket disconnect.
   Atrium now retries acquisition for a bounded interval and releases on error.
3. Python supervisors could exit on SIGTERM without cleaning up descendants.
   Separate process groups and signal-aware cleanup stop the wrapper and KWin.
4. An authenticated seat with a known but inaccessible render node could
   silently start with a slow software path. Startup now fails explicitly.
5. The greeter unnecessarily launched an XWayland wrapper; only actual user
   sessions request XWayland.

## Presentation experiments

KWin 6.7.5 and 6.8.2 implement KWIN_DRM_NO_DIRECT_SCANOUT in drm_egl_layer.cpp.
An upstream report (https://bugs.kde.org/show_bug.cgi?id=528669) documents a
direct-scanout FPS regression on Intel. The default auto policy uses compositing
on shared cards; native mode is retained for comparison. The normal-priority
mode is opt-in; elevated GPU context priority is not assumed to be the culprit.

The Linux kernel automatically includes the CRTC primary and cursor planes
when the lessor does not enable universal planes; see
https://docs.kernel.org/gpu/drm-uapi.html and
https://lkml.indiana.edu/hypermail/linux/kernel/1906.0/06724.html.
Do not turn on universal planes blindly or invent plane IDs.
CRTC availability and actual presentation timing remain hardware-specific.

## Validation and limits

CI tests the patched upstream source, builds the real DRM lease manager,
and tests actual Linux permissions on a non-GPU file, process termination,
and synthetic benchmark rejection. KWin and Atrium full builds and simultaneous
games are not verified on the target hardware. Use GPU_PERFORMANCE.md to
measure both launch orders and inspect KWin trace logs if the screen freezes.
No process priority boost, CPU pinning, FPS cap or global driver setting is
introduced. The default shared-card compositing path trades potentially more
GPU copying and latency for reproducible behavior; use native for comparison.
