# Third performance review

## Concrete findings

- DLM socket receive/send could block a seat startup indefinitely; retry counts
  did not bound a blocking request. Set socket timeouts and a monotonic retry
  deadline. Avoid SIGPIPE, mark received DRM fd close-on-exec, release invalid
  client slots, and fix short config option parsing.
- The activation path started DLM without waiting for configured sockets.
  Build with libsystemd notify and start as Type=notify with bounded readiness.
  Restrict the socket directory to root; Atrium obtains leases before dropping
  privileges. The normal dynamic login is the supported path.
- The supervisor overwrote FD 198 unnecessarily and picked any newly created
  Wayland socket. Pass the original verified lease fd, identify the wrapper
  child and its exact socket, and check reported output names.
- The benchmark accepted duplicated captures, short/truncated captures and
  periodic logs as though every row represented a frame. Validate elapsed
  nanoseconds and independent captures; reject short or inconsistent logs.
  Flag large elapsed gaps and sample compositor/Xwayland DRM clients as well.
- KWin's upstream compatible-device selection already prefers hardware render
  nodes where Vulkan and EGL capabilities are equivalent; no new blanket
  changes to GPU priority, vblank, fences, or driver parameters were made.

## Evidence boundaries

Reviewed the pinned DLM transport and server, Atrium acquisition, KDE KWin
6.8.2 GPU manager and wrapper, and MangoHud CSV writer. Added a real compiled
library transport test to the Arch CI job, plus Python regression tests.
Neither socket tests nor static review establish FPS on the user's physical GPU.
A physical simultaneous benchmark in both launch orders is still required.

## Release gate

The transport and lease-readiness changes address startup/handoff failures;
they are not evidence of a steady-state FPS improvement. Do not mark the
shared-GPU issue resolved based on them. The workflow now supports manual
runs from Actions > CI > Run workflow; require successful checks for the
actual installed commit, not an older green run. Verify both the native and
auto presentation profiles on hardware before preferring one for a specific GPU.
