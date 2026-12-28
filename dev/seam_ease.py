"""Walk matched intervals along two stitch lines, preserving declared fullness.

Input is in millimetres along the seam, already oriented in the same direction.
No source files are changed. Neither stitch connectivity nor fit is certified.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def number(value, field):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    return value


def walk(*, support_mm, panel_mm, stations, segments, tolerance_mm):
    """Each directed interval declares its own intended panel minus support length."""
    tol = number(tolerance_mm, "tolerance_mm")
    if tol < 0:
        raise ValueError("negative tolerance")
    if not all(isinstance(seq, list) for seq in (support_mm, panel_mm, stations, segments)):
        raise ValueError("expected four lists")
    if not segments or not len(panel_mm) == len(support_mm) == len(stations) == len(segments) + 1:
        raise ValueError("supply one specification per station interval")
    if any(not isinstance(s, str) or not s.strip() for s in stations) or len(set(stations)) != len(stations):
        raise ValueError("use unique nonempty paired station names")
    for seq in support_mm, panel_mm:
        for length in seq:
            number(length, "station")
        if seq[0] != 0 or any(b <= a for a, b in zip(seq, seq[1:])):
            raise ValueError("measure forwards from zero along each stitch line")
    rows, running, failed = [], 0.0, False
    for i, segment in enumerate(segments):
        if not isinstance(segment, dict) or set(segment) != {"mode", "extra_mm"}:
            raise ValueError("each sewn interval needs mode and planned extra_mm")
        mode = segment["mode"]
        if mode not in ("plain", "ease", "gather", "pleat"):
            raise ValueError("unknown or unsewn edge. Split free edges out of the seam first")
        extra = number(segment["extra_mm"], "extra_mm")
        if (mode == "plain" and extra != 0) or (mode != "plain" and extra <= 0):
            raise ValueError("plain needs zero extra, or name the fuller side panel and give a positive extra")
        support = support_mm[i + 1] - support_mm[i]
        panel = panel_mm[i + 1] - panel_mm[i]
        residual = panel - support - extra
        running = number(running + residual, "running_mm")
        outside = max(abs(residual), abs(running)) > tol + 1e-9
        failed |= outside
        rows.append(dict(start=stations[i], end=stations[i + 1], mode=mode,
                         support_mm=support, panel_mm=panel, planned_extra_mm=extra,
                         residual_mm=residual, running_mm=running, outside=outside))
    return dict(status="review" if failed else "within_declared_lengths",
                final_residual_mm=running, intervals=rows, fit="unknown")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        result = walk(**json.loads(args.path.read_text(encoding="utf-8-sig")))
    except (OSError, TypeError, ValueError, OverflowError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(result["status"] == "review")


if __name__ == "__main__":
    raise SystemExit(main())
