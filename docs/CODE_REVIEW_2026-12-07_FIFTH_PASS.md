# Fifth performance review

- Rechecked the current main runtime and pinned DLM code, KWin 6.8.4 render
  loop/commit thread, EGL context creation and kernel GPU scheduling contract.
  DRM leasing does not assign a percentage of GPU execution to each user.
  KWin requests elevated EGL context priority independently of the game's
  render context. Two independent compositors can contend even when both use
  hardware rendering. This is a hypothesis, not a measured diagnosis.
- The existing normal-priority experiment also disabled direct scanout,
  confounding the two variables. Add native-normal-priority so they can be
  compared independently without changing the default or driver settings.
- Separate gpu-status calls could compare non-overlapping workloads. Add a
  simultaneous read-only sampler, detect changed process identities, expose
  per-thread CPU scheduling and runnable wait, and parse DRM memory counters.
  Compare unequal CPU quota paths even if both seats have quotas. Report
  actual overlap when reports share a boot and monotonic time base.
- Benchmark previously accepted a perfectly balanced but severe slowdown.
  Require a configurable fraction of solo performance per seat, in addition
  to absolute FPS, balance and stalls. Add regression tests.

The old 200 vs 10–15 FPS symptom remains unverified on hardware. None of the
diagnostics assigns GPU time or changes kernel fences; no new global tuning
or cap was introduced. Compare all four presentation profiles in identical
scenes, with both launch orders, on the target GPU before declaring a fix.
