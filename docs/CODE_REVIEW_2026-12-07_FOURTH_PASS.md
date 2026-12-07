# Fourth performance review

## Findings and fixes

- A successful open of a render node proves access, not the renderer selected by
  KWin. On the authenticated desktop, query supportInformation from the exact
  compositor D-Bus PID and reject confirmed software composition. Unknown
  evidence remains unknown (warn/log rather than infer hardware acceleration).
- The wrapper can silently restart KWin while games still hold dead Wayland
  connections. Track the real KWin PID and kernel start time; stop that session
  if the compositor disappears or is replaced. This is explicit failure and
  recovery, not transparent game preservation.
- A Wayland protocol round trip with no physical output is not a ready seat.
  Reject it.
- Arch currently ships KWin 6.8.4. Extend the source patch matrix and add a native
  Arch compilation/staged linkage job for the exact distro version. Previous
  CI only applied patches to KWin sources.
- Correct the upstream DLM help format patch so its idempotency check cannot
  accidentally skip the actual correction.

## Limits

The graphics checks apply to authenticated KDE sessions, not the shared greeter
UID. No GPU scheduling algorithm or driver setting is changed. These changes
prevent some unusable sessions and distinguish actual compositor failure from
game stuttering, but do not establish that two concurrent games receive equal
GPU service. Keep the previous profiles reversible and use the six-capture
benchmark in GPU_PERFORMANCE.md. Do not merge without CI on this commit.
