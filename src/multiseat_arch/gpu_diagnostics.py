"""Read-only evidence for real GPU clients and CPU/cgroup scheduling.

DRM fdinfo counters are driver-dependent and cumulative. Their deltas are not
FPS and do not prove equal GPU allocation; missing counters remain unknown.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def parse_fdinfo(text: str) -> dict:
    fields = dict(line.split(":", 1) for line in text.splitlines() if ":" in line)
    fields = {k.strip(): v.strip() for k, v in fields.items()}
    if not fields.get("drm-driver"):
        return {}
    engines = {}
    memory = {}
    for key, value in fields.items():
        match = re.fullmatch(r"(\d+) ns", value)
        if key.startswith("drm-engine-") and match:
            engines[key.removeprefix("drm-engine-")] = int(match.group(1))
        m = re.fullmatch(r"(\d+)\s+(B|KiB|MiB|GiB)", value)
        if m and key.startswith(("drm-memory-", "drm-resident-", "drm-shared-", "drm-total-")):
            memory[key] = int(m.group(1)) * {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}[m.group(2)]
    return {"driver": fields["drm-driver"], "pci": fields.get("drm-pdev", ""),
            "client": fields.get("drm-client-id", ""), "engine_ns": engines, "memory_bytes": memory}


def drm_clients(pid: int, proc: Path = Path("/proc")) -> list[dict]:
    clients = {}
    root = proc / str(pid)
    try:
        entries = list((root / "fdinfo").iterdir())
    except OSError:
        return []
    for entry in entries:
        item = parse_fdinfo(read_text(entry))
        if not item:
            continue
        try:
            item["node"] = os.readlink(root / "fd" / entry.name)
        except OSError:
            item["node"] = ""
        # Duplicated descriptors share a client ID; don't count it twice.
        key = (item["driver"], item["pci"] or item["node"],
               item["client"] or f"fd:{entry.name}")
        clients[key] = item
    return list(clients.values())


def _cgroup_details(text: str) -> list[dict]:
    path = next((line[3:] for line in text.splitlines() if line.startswith("0::")), "")
    if not path:
        return []
    root = Path("/sys/fs/cgroup")
    current = (root / path.lstrip("/")).resolve()
    if not current.is_relative_to(root):
        return []
    result = []
    while current.is_relative_to(root):
        result.append({"path": "/" + str(current.relative_to(root)).removeprefix("."),
                       **{name: read_text(current / name)
                          for name in ("cpu.weight", "cpu.max", "cpuset.cpus.effective", "io.weight", "memory.high")
                          if (current / name).is_file()}})
        if current == root:
            break
        current = current.parent
    return result


def own_graphics_processes(proc: Path = Path("/proc")) -> dict[int, str]:
    """Find graphics processes of the current UID and seat, never other users."""
    names = {"kwin_wayland": "compositor", "Xwayland": "xwayland"}
    result = {}
    for path in proc.iterdir():
        if not path.name.isdigit():
            continue
        try:
            if path.stat().st_uid != os.getuid():
                continue
            name = read_text(path / "comm")
            if name not in names:
                continue
            env = (path / "environ").read_bytes().split(b"\0")
            seat = os.environ.get("XDG_SEAT", "")
            if seat and f"XDG_SEAT={seat}".encode() not in env:
                continue
            result[int(path.name)] = names[name]
        except OSError:
            continue
    return result


def _thread_snapshot(path: Path) -> dict:
    result = {}
    try:
        threads = list((path / "task").iterdir())
    except OSError:
        return result
    for thread in threads:
        try:
            tid = int(thread.name)
            fields = (thread / "stat").read_text().rsplit(")", 1)[1].split()
            values = read_text(thread / "schedstat").split()
            if len(values) != 3:
                continue
            result[str(tid)] = {"start_ticks": int(fields[19]), "runtime_ns": int(values[0]),
                                "runqueue_wait_ns": int(values[1]),
                                "scheduler": os.sched_getscheduler(tid),
                                "nice": os.getpriority(os.PRIO_PROCESS, tid),
                                "affinity": sorted(os.sched_getaffinity(tid))}
        except (OSError, ValueError, IndexError):
            continue
    return result


def _thread_delta(before: dict, after: dict, elapsed: float) -> dict:
    samples = []
    for tid, now in after.items():
        old = before.get(tid)
        if not old or old["start_ticks"] != now["start_ticks"]:
            continue
        runtime = now["runtime_ns"] - old["runtime_ns"]
        wait = now["runqueue_wait_ns"] - old["runqueue_wait_ns"]
        if runtime < 0 or wait < 0:
            continue
        samples.append({"tid": int(tid), "runtime_ms": round(runtime / 1e6, 3),
                        "runqueue_wait_ms": round(wait / 1e6, 3),
                        "scheduler": now["scheduler"], "nice": now["nice"],
                        "affinity": now["affinity"]})
    return {"matched_threads": len(samples), "threads_before": len(before),
            "threads_after": len(after),
            "cpu_cores_used": round(sum(s["runtime_ms"] for s in samples) / (elapsed * 1000), 3) if elapsed > 0 and samples else None,
            "runqueue_wait_ms": round(sum(s["runqueue_wait_ms"] for s in samples), 3) if samples else None,
            "threads": sorted(samples, key=lambda s: s["runqueue_wait_ms"], reverse=True)}


def process_snapshot(pid: int) -> dict:
    if pid <= 0:
        raise ValueError("PID must be positive")
    path = Path("/proc") / str(pid)
    if not path.exists():
        return {"pid": pid, "error": "process not present"}
    from .graphics_health import process_identity
    identity = process_identity(pid)
    if not identity:
        return {"pid": pid, "error": "process identity unavailable"}
    try:
        uid = path.stat().st_uid
    except OSError:
        return {"pid": pid, "error": "process disappeared"}
    result = {"pid": pid, "uid": uid, "start_ticks": identity[1], "name": read_text(path / "comm"),
              "cgroup": _cgroup_details(read_text(path / "cgroup")),
              "drm_clients": drm_clients(pid), "threads": _thread_snapshot(path)}
    try:
        result.update(nice=os.getpriority(os.PRIO_PROCESS, pid),
                      scheduler=os.sched_getscheduler(pid),
                      cpu_affinity=sorted(os.sched_getaffinity(pid)))
    except OSError as exc:
        result["scheduler_error"] = str(exc)
    return result


def _client_key(item: dict) -> tuple:
    return item["driver"], item["pci"] or item["node"], item["client"]


def engine_deltas(before: list[dict], after: list[dict], elapsed: float) -> list[dict]:
    if elapsed <= 0:
        return []
    previous = {_client_key(c): c for c in before if c["client"]}
    result = []
    for client in after:
        key = _client_key(client)
        old = previous.get(key)
        if not old:
            continue
        changes = {}
        for engine, total in client["engine_ns"].items():
            base = old["engine_ns"].get(engine)
            if base is not None and total >= base:
                changes[engine] = round((total - base) / 1e9 / elapsed * 100, 2)
        if changes:
            result.append({"driver": client["driver"], "pci": client["pci"],
                           "node": client["node"], "client": client["client"],
                           "engine_busy_percent": changes})
    return result


def sample_processes(pids: list[int], seconds: float) -> dict:
    if not 0.1 <= seconds <= 30:
        raise ValueError("sample seconds must be between 0.1 and 30")
    pids = sorted(set(pids))
    start = time.monotonic()
    before = {pid: process_snapshot(pid) for pid in pids}
    if pids:
        time.sleep(seconds)
    after = {pid: process_snapshot(pid) for pid in pids}
    end = time.monotonic()
    elapsed = end - start
    processes = []
    for pid in pids:
        previous, current = before[pid], after[pid]
        if "start_ticks" not in previous or previous["start_ticks"] != current.get("start_ticks"):
            processes.append({**current, "error": "process exited or identity changed during sample"})
            continue
        processes.append({**current, "engine_deltas": engine_deltas(
            previous.get("drm_clients", []), current.get("drm_clients", []), elapsed),
            "cpu_sample": _thread_delta(previous["threads"], current["threads"], elapsed)})
    return {"elapsed_seconds": round(elapsed, 3), "monotonic_start": start,
            "monotonic_end": end, "boot_id": read_text(Path("/proc/sys/kernel/random/boot_id")),
            "processes": processes}


def compare_live(pids_a: list[int], pids_b: list[int], seconds: float = 5.0) -> dict:
    """Read both game groups in one sample interval, never launch or tune them."""
    groups = [set(pids_a), set(pids_b)]
    if not all(groups) or groups[0] & groups[1] or any(p <= 0 for g in groups for p in g):
        raise ValueError("Supply distinct positive game PIDs for each seat")
    sample = sample_processes(sorted(groups[0] | groups[1]), seconds)
    grouped = [[p for p in sample["processes"] if p["pid"] in g] for g in groups]
    if any("error" in p for g in grouped for p in g):
        raise RuntimeError("Game process vanished or could not be sampled; repeat with the real game PIDs")
    uids = [{p["uid"] for p in g} for g in grouped]
    if len(uids[0]) != 1 or len(uids[1]) != 1 or uids[0] == uids[1]:
        raise ValueError("Each group must belong to a different logged-in user's UID")
    a, b = ({"uid": next(iter(uid)), "seat": f"uid:{next(iter(uid))}",
             "game_sample": {**sample, "processes": group}}
            for uid, group in zip(uids, grouped))
    result = compare_reports(a, b)
    # Live sampling does not run GLX or KWin D-Bus probes as root.
    result["warnings"] = [w for w in result["warnings"] if
                          "verified open render node" not in w and "GLX renderer not observed" not in w]
    result["sample"] = {k: v for k, v in sample.items() if k != "processes"}
    result["note"] = "Same sampling interval, game PIDs only; renderer probes remain per-seat gpu-status."
    return result


def renderer_summary(report: dict) -> dict:
    text = report.get("glxinfo", {}).get("output", "")
    renderer = re.search(r"^OpenGL renderer string:\s*(.+)$", text, re.MULTILINE)
    direct = re.search(r"^direct rendering:\s*(.+)$", text, re.MULTILINE)
    kwin = report.get("kwin", {}).get("output", "")
    from .graphics_health import compositor_renderer
    kwin_health = compositor_renderer(kwin)
    software = re.compile(r"llvmpipe|lavapipe|softpipe|swrast|software rasterizer", re.I)
    gl = renderer.group(1).strip() if renderer else ""
    compositor = kwin_health["renderer"]
    return {"glx_renderer": gl or None,
            "glx_direct": direct.group(1).strip() if direct else None,
            "glx_software": bool(software.search(gl)) if gl else None,
            "kwin_renderer": compositor or None,
            "kwin_software": (not kwin_health["hardware"]) if kwin_health["hardware"] is not None else None}


def compare_reports(a: dict, b: dict) -> dict:
    warnings = []
    ra, rb = renderer_summary(a), renderer_summary(b)
    for label, report, summary in (("A", a, ra), ("B", b, rb)):
        if not any(report.get("render_nodes", {}).values()):
            warnings.append(f"Seat {label}: no verified open render node")
        if summary["glx_software"] or summary["kwin_software"]:
            warnings.append(f"Seat {label}: software renderer detected")
        if summary["glx_direct"] == "No":
            warnings.append(f"Seat {label}: GLX indirect rendering")
        if not summary["glx_renderer"]:
            warnings.append(f"Seat {label}: GLX renderer not observed")
    if a.get("uid") == b.get("uid"):
        warnings.append("Reports appear to come from the same user; use distinct sessions")
    if a.get("seat") == b.get("seat"):
        warnings.append("Reports appear to come from the same seat")
    if a.get("card") != b.get("card"):
        warnings.append("Different KMS cards; check whether this is intentional")
    if ra["glx_renderer"] and rb["glx_renderer"] and ra["glx_renderer"] != rb["glx_renderer"]:
        warnings.append("Different OpenGL renderers")
    if a.get("environment", {}).get("DISPLAY") and a["environment"].get("DISPLAY") == b.get("environment", {}).get("DISPLAY"):
        warnings.append("Both reports point to the same XWayland display")
    def actual_processes(report):
        return (report.get("game_sample") or {}).get("processes", [])

    def scheduling(report):
        games = actual_processes(report)
        return [{"pid": p.get("pid"), "name": p.get("name"), "nice": p.get("nice"),
                 "scheduler": p.get("scheduler"), "cpu_affinity": p.get("cpu_affinity"),
                 "cpu_limits": [g.get("cpu.max") for g in p.get("cgroup", [])
                                if g.get("cpu.max") and not g["cpu.max"].startswith("max ")],
                 "cpu_weights": [g.get("cpu.weight") for g in p.get("cgroup", []) if g.get("cpu.weight")],
                 "cpu_sample": p.get("cpu_sample"),
                 "drm_clients": p.get("drm_clients", []), "engine_deltas": p.get("engine_deltas", [])}
                for p in games]

    sa, sb = scheduling(a), scheduling(b)
    if not sa or not sb:
        warnings.append("No sampled game process on one or both seats")
    else:
        def gpu_ids(procs):
            return {c["pci"] or c["node"] for p in procs for c in p["drm_clients"]
                    if c["pci"] or c["node"]}
        ga, gb = gpu_ids(sa), gpu_ids(sb)
        if ga and gb and ga != gb:
            warnings.append("Actual game processes use different DRM devices")
        if not ga or not gb:
            warnings.append("Game DRM device not observed on one or both seats")
        limits = lambda procs: {tuple(p["cpu_limits"]) for p in procs}
        if limits(sa) != limits(sb):
            warnings.append("Sampled game cgroup CPU quotas differ")
        weights = lambda procs: {tuple(p["cpu_weights"]) for p in procs}
        if weights(sa) != weights(sb):
            warnings.append("Sampled game cgroup CPU weight paths differ; inspect sibling groups")
        if {p["scheduler"] for p in sa} != {p["scheduler"] for p in sb}:
            warnings.append("Sampled game main-thread schedulers differ")
        affinities = lambda procs: {tuple(p["cpu_affinity"]) for p in procs if p["cpu_affinity"]}
        if affinities(sa) and affinities(sb) and affinities(sa) != affinities(sb):
            warnings.append("Sampled game CPU affinities differ")
        if {p["nice"] for p in sa} != {p["nice"] for p in sb}:
            warnings.append("Sampled game process nice levels differ")
    sample_a, sample_b = a.get("game_sample") or {}, b.get("game_sample") or {}
    overlap = None
    if sample_a.get("boot_id") and sample_a.get("boot_id") == sample_b.get("boot_id"):
        if all(k in sample for sample in (sample_a, sample_b) for k in ("monotonic_start", "monotonic_end")):
            overlap = max(0, min(sample_a["monotonic_end"], sample_b["monotonic_end"])
                          - max(sample_a["monotonic_start"], sample_b["monotonic_start"]))
            if overlap < .8 * min(sample_a["elapsed_seconds"], sample_b["elapsed_seconds"]):
                warnings.append("Sampling windows did not substantially overlap")
    return {"sample_overlap_seconds": round(overlap, 3) if overlap is not None else None,
            "seat_a": {"seat": a.get("seat"), "renderer": ra, "games": sa},
            "seat_b": {"seat": b.get("seat"), "renderer": rb, "games": sb},
            "compositor_a": a.get("compositor_sample"),
            "compositor_b": b.get("compositor_sample"),
            "warnings": warnings,
            "fps_balance": "not measured; compare in-game frame times and FPS"}
