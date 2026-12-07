"""Offline, quantitative acceptance tests. No synthetic FPS claims."""
from __future__ import annotations

import csv
import math
import statistics
from pathlib import Path


def _rows(path: Path, column: str):
    # MangoHud starts with a hardware metadata header and values. Find the
    # real sample header; reject summary CSVs and partial data.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        for row in reader:
            names = [x.strip().lower() for x in row]
            if column in names:
                break
        else:
            raise ValueError(f"{path}: missing {column} column")
        for row in reader:
            if len(row) == len(names):
                yield dict(zip(names, row))


def mango_frames(path: Path) -> list[float]:
    result = []
    for row in _rows(path, "frametime"):
        try:
            value = float(row["frametime"])
        except ValueError:
            continue
        if math.isfinite(value) and value > 0:
            result.append(value)
    if len(result) < 100:
        raise ValueError(f"{path}: need at least 100 valid frames; use log_interval=0")
    return result


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * fraction) - 1)]


def summary(frames: list[float]) -> dict:
    if not frames or any(not math.isfinite(x) or x <= 0 for x in frames):
        raise ValueError("Frame times must be finite and positive")
    worst = sorted(frames, reverse=True)[:max(1, math.ceil(len(frames) * .01))]
    return {
        "frames": len(frames),
        "mean_fps": round(1000 / statistics.mean(frames), 2),
        "one_percent_low_fps": round(1000 / statistics.mean(worst), 2),
        "p99_ms": round(percentile(frames, .99), 2),
        "worst_ms": round(max(frames), 2),
        "stalls_100ms": sum(x >= 100 for x in frames),
        "stalls_250ms": sum(x >= 250 for x in frames),
    }


def benchmark(data: dict[str, list[float]], min_fps=30.0, min_balance=0.75) -> dict:
    if not math.isfinite(min_fps) or min_fps <= 0 or not 0 < min_balance <= 1:
        raise ValueError("Invalid benchmark thresholds")
    stats = {key: summary(frames) for key, frames in data.items()}
    cases = {}
    for name in ("first", "reverse"):
        a, b = stats[f"{name}_a"], stats[f"{name}_b"]
        # Normalize against each monitor's own solo baseline.
        ra = statistics.mean(data["solo_a"]) / statistics.mean(data[f"{name}_a"])
        rb = statistics.mean(data["solo_b"]) / statistics.mean(data[f"{name}_b"])
        balance = min(ra, rb) / max(ra, rb)
        issues = []
        if balance < min_balance:
            issues.append("unbalanced simultaneous/solo performance")
        for label, s, baseline in (("A", a, stats["solo_a"]), ("B", b, stats["solo_b"])):
            if s["mean_fps"] < min_fps:
                issues.append(f"seat {label} below minimum mean FPS")
            if s["p99_ms"] > max(50, baseline["p99_ms"] * 2):
                issues.append(f"seat {label} p99 frame-time regression")
            if s["stalls_250ms"]:
                issues.append(f"seat {label} has >=250 ms freeze(s)")
        cases[name] = {"solo_fraction_a": round(ra, 3), "solo_fraction_b": round(rb, 3),
                       "normalized_balance": round(balance, 3), "issues": issues}
    return {"passes_thresholds": not any(c["issues"] for c in cases.values()),
            "thresholds": {"minimum_fps": min_fps, "minimum_normalized_balance": min_balance},
            "runs": stats, "simultaneous_cases": cases,
            "note": "Valid only for per-frame logs with equivalent steady-state scenes; repeat each case."}


def summarize_kwin(path: Path) -> dict:
    stamps = []
    late = []
    for row in _rows(path, "pageflip timestamp"):
        try:
            stamp = int(row["pageflip timestamp"])
            target = int(row["target pageflip timestamp"])
        except (ValueError, KeyError):
            continue
        if stamp <= 0:
            continue
        stamps.append(stamp)
        if target > 0:
            late.append(max(0, stamp - target) / 1e6)
    intervals = [(b-a)/1e6 for a,b in zip(stamps, stamps[1:]) if b > a]
    if not intervals:
        raise ValueError("No valid KWin presentation intervals")
    return {"presentations": len(stamps), "non_monotonic_intervals": len(stamps)-1-len(intervals),
            "presentation_interval_p99_ms": round(percentile(intervals, .99), 2),
            "longest_gap_ms": round(max(intervals), 2),
            "gaps_250ms": sum(x >= 250 for x in intervals),
            "lateness_p99_ms": round(percentile(late, .99), 2) if late else None,
            "note": "KWin output presentations are not game FPS; idle periods are legitimate gaps."}
