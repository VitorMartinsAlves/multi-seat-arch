# Simultaneous gaming on two Plasma seats

A large FPS imbalance is a regression to diagnose, not an expected GPU-sharing ratio. The fixed-user compatibility services use equal default CPU and I/O weights and the application service receives the existing render supplementary group. The normal Atrium/PAM login grants a temporary ACL only on the render node associated with the authenticated user's seat when the user lacks read/write access. It restores the prior ACL on logout, normal restore or activation recovery. It never changes the card node or adds permanent group memberships. The session health log also records sandbox support.

From a terminal on **each** seat, run `multi-seat-arch gpu-status` (without sudo) to capture a comparable JSON report. For manual checks, compare:

```bash
id
echo "$XDG_SEAT $WAYLAND_DISPLAY $DISPLAY"
ls -l /dev/dri/
glxinfo -B
vulkaninfo --summary
systemctl --user show-environment | grep -E 'DISPLAY|DRI_PRIME|LIBGL|MESA|VK_'
```

Look for llvmpipe/lavapipe, different GPUs, missing DRI3, or an unexpected software-rendering override. The session journal reports whether the corresponding render node can actually be opened by that user. If access remains denied, review the Atrium PAM helper journal and the node ACL; an administrator may explicitly grant a trusted local gaming account membership with `sudo usermod -aG render USER` if appropriate, then fully log out and log back in. Do not chmod card nodes or add users to the video group to bypass DRM isolation.

Benchmark the same game, scene, resolution and refresh rate: seat A alone, seat B alone, both simultaneously, then reverse launch order. Record average FPS, 1% low, GPU engine utilization and CPU load. Compare native Wayland and XWayland/Proton separately. If both report hardware rendering but the second seat still stalls, investigate KWin/DRM lease presentation timing and driver scheduling, not just process priority. Optionally use equal in-game FPS caps to prevent an uncapped game from saturating the GPU, but do not treat a cap as a fix for a broken rendering path.

No physical GPU benchmark is performed by the CI.
