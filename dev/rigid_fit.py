"""Compare rigid paths across interchangeable parts, including fixed interfaces.

All arrays are rest triangles in one world frame and one length unit. One
moving part is installed at a time. See rigid-fit.zh-CN.md for scope.
"""
from __future__ import annotations

import argparse
from itertools import combinations, product
import json
import math
from pathlib import Path

import numpy as np

if __package__:
    from .blocked_travel import forbidden, verify
    from .mesh_distance import MeshDistance
    from .surface_path import Key, _label, _mesh, _number, _vector, sweep_triangles
else:
    from blocked_travel import forbidden, verify
    from mesh_distance import MeshDistance
    from surface_path import Key, _label, _mesh, _number, _vector, sweep_triangles


def _fields(record, required, optional=()):
    if not isinstance(record, dict):
        raise ValueError("expected a JSON object")
    missing = set(required) - record.keys()
    extra = record.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"missing fields {missing}, unexpected fields {extra}")


def _list(values, length=None):
    if not isinstance(values, list) or not values or (
            length is not None and len(values) != length):
        raise ValueError(f"expected nonempty list, requested length {length}")
    return values


def _mapping(record):
    if not isinstance(record, dict) or not record:
        raise ValueError("expected nonempty map of names")
    for name in record:
        if "/" in _label(name) or name.strip() != name:
            raise ValueError("use part names without slashes or surrounding whitespace")
    return record


def _unit(v):
    v = _vector(_list(v, 3))
    length = math.hypot(*v)
    if not (0 < length < math.inf):
        raise ValueError("expected a nonzero vector of finite length")
    return tuple(n / length for n in v)


def _controls(packet):
    lo, hi = map(_number, _list(packet["travel"], 2))
    start, stop = map(_number, _list(packet["angles"], 2))
    if lo > hi or start > stop:
        raise ValueError("travel and unsigned control angles must be ordered")
    end_travel = list(map(_number, _list(packet.get("end_travel", [0, 0]), 2)))
    max_keys = packet.get("max_keys", 32)
    if type(max_keys) is not int or max_keys < 2:
        raise ValueError("invalid key limit")
    programs = {}
    for name, path in _mapping(packet["paths"]).items():
        path = [list(map(_number, _list(pair, 2))) for pair in _list(path)]
        if (not 2 <= len(path) <= max_keys or path[0] != [start, end_travel[0]]
                or path[-1] != [stop, end_travel[1]]
                or any(not lo <= t <= hi for _, t in path)
                or any(b[0] < a[0] for a, b in zip(path, path[1:]))):
            raise ValueError(f"{name}: check key count, endpoints, travel and angle order")
        programs[name] = path
    probes = packet.get("probe", [])
    if not isinstance(probes, list) or any(not start <= _number(a) <= stop for a in probes):
        raise ValueError("each probe must lie between the mandatory endpoint angles")
    return programs, list(dict.fromkeys(probes))


def plateau(angles, extension):
    """Pose family: pull out, turn fully, return. Validate with evaluate()."""
    a, b = map(_number, _list(angles, 2))
    t = _number(extension)
    return [[a, 0], [a, t], [b, t], [b, 0]] if t else [[a, 0], [b, 0]]


def _spec(packet):
    _fields(packet, ("fixed", "channels", "travel", "angles", "paths", "margin", "error"),
            ("interfaces", "end_travel", "max_keys", "probe"))
    programs, probes = _controls(packet)
    fixed, channels = {}, {}
    used = set()
    for part, variants in _mapping(packet["fixed"]).items():
        fixed[part] = [_label(v) for v in _list(variants)]
        for v in variants:
            if v in used:
                raise ValueError("fixed mesh reused or repeated in variants")
            used.add(v)
    for side, info in _mapping(packet["channels"]).items():
        _fields(info, ("moving", "pivot", "axis", "sign", "direction"))
        name = _label(info["moving"])
        sign = _number(info["sign"])
        if sign not in (-1., 1.) or name in used or side in fixed:
            raise ValueError("check sign, moving mesh and channel name")
        channels[side] = dict(moving=name, sign=sign,
                              pivot=_vector(_list(info["pivot"], 3)),
                              axis=_unit(info["axis"]), direction=_unit(info["direction"]))
    error = _number(packet["error"])
    margin = _number(packet["margin"])
    if not margin > error >= 0:
        raise ValueError("unsigned distances require margin > error >= 0")
    interfaces = {}
    if not isinstance(packet.get("interfaces", []), list):
        raise ValueError("interfaces must be a list of triples")
    for row in packet.get("interfaces", []):
        p, q, gap = _list(row, 3)
        key = tuple(sorted((_label(p), _label(q))))
        if p == q or not set(key) <= fixed.keys() or key in interfaces or _number(gap) <= error:
            raise ValueError("each distinct pair needs at most one gap strictly above error")
        interfaces[key] = gap
    return fixed, channels, programs, probes, interfaces


def _status(results):
    states = {result["status"] for result in results}
    return "hit" if "hit" in states else "clear" if states == {"clear"} else "unknown"


def _sweep(mesh, path, field, **kwargs):
    r = sweep_triangles(mesh, path, field, **kwargs)
    if r["sample_min"]:
        r["nearest_fixed"] = field.nearest(r["sample_min"]["point"])
    return r


def evaluate(packet, meshes, *, max_depth=52, max_queries=350_000, max_comparisons=128):
    """Enumerate declared assemblies and paths. No file access or mesh mutation.

    The first entry for each fixed part is its baseline. Sort feasible choices
    by number of changed fixed parts and then peak absolute travel. This is a
    comparison of supplied alternatives, not an optimum over all trajectories.
    """
    fixed, channels, programs, probes, interfaces = _spec(packet)
    count = math.prod(map(len, fixed.values()))
    work = count * (len(interfaces) + len(channels) * (len(programs) + len(probes)))
    if type(max_comparisons) is not int or work > max_comparisons:
        raise ValueError(f"reduce the {work} requested comparisons or raise max_comparisons")
    names = {v for vs in fixed.values() for v in vs} | {c["moving"] for c in channels.values()}
    if not names <= set(meshes):
        raise ValueError(f"missing triangle arrays {sorted(names - set(meshes))}")
    source = {name: _mesh(meshes[name]) for name in sorted(names)}
    pending = [list(pair) for pair in combinations(sorted(fixed), 2) if pair not in interfaces]
    common = dict(error=packet["error"], max_queries=max_queries, max_depth=max_depth)
    assemblies, ranking, cache = [], [], {}
    for selected in product(*fixed.values()):
        labels = dict(zip(fixed, selected))
        altered = [part for part, mesh in labels.items() if fixed[part][0] != mesh]
        obstacles = {name: source[mesh] for name, mesh in labels.items()}
        field = MeshDistance(obstacles)
        contacts = []
        for (p, q), gap in interfaces.items():
            key = (p, labels[p], q, labels[q])
            if key not in cache:
                cache[key] = _sweep(obstacles[p], [Key(), Key()], MeshDistance({q: obstacles[q]}),
                                    name=p, margin=gap, **common)
            contacts.append(dict(cache[key], pair=[p, q]))
        trials, stops = {}, []
        for side, ch in channels.items():
            moving = source[ch["moving"]]
            for a in probes:
                args = dict(axis=ch["axis"], pivot=ch["pivot"], angle=ch["sign"]*a,
                            direction=ch["direction"], travel=packet["travel"],
                            margin=packet["margin"], error=packet["error"])
                proof = forbidden(moving, obstacles, **args)
                if not verify(proof, moving, obstacles, **args):
                    raise ArithmeticError("inconsistent forbidden interval")
                stops.append(dict(channel=side, control=a, proof=proof))
        for name, path in programs.items():
            reports = {}
            for side, ch in channels.items():
                keys = [Key(ch["sign"]*a, tuple(t*u for u in ch["direction"])) for a, t in path]
                reports[side] = _sweep(source[ch["moving"]], keys, field, pivot=ch["pivot"],
                                       axis=ch["axis"], name=side, margin=packet["margin"], **common)
            motion = _status(reports.values())
            if motion == "clear" and any(s["proof"]["status"] == "blocked" for s in stops):
                raise ArithmeticError("sweep contradicts the fixed-angle certificate")
            combined = _status([*reports.values(), *contacts])
            peak = max(abs(t) for a, t in path)
            trials[name] = dict(motion=motion, declared=combined, channels=reports, peak=peak)
            if combined == "clear":
                ranking.append(dict(assembly=len(assemblies), path=name, changes=len(altered), peak=peak))
        assemblies.append(dict(selection=labels, changed=altered, probes=stops,
                               fixed_checks=contacts, paths=trials))
    ranking.sort(key=lambda item: (item["changes"], item["peak"]))
    return dict(assemblies=assemblies, clear_for_declared_checks=ranking, unchecked_fixed_pairs=pending,
                controls=packet, triangle_counts={name: len(mesh) for name, mesh in source.items()})


def example():
    """A tab, a bracket across its arc, and the bracket's neighbouring trim."""
    def face(x, y, z):
        return [[[x-.25, y-.25, z], [x+.25, y-.25, z], [x, y+.5, z]]]
    k = math.sqrt(50.)
    meshes = {"tab": face(10, 0, 0), "brass": face(k, k, 0),
              "flat": face(k, k, .02), "setback": face(k, k, -.7)}
    job = dict(fixed={"bracket": ["brass"], "trim": ["flat", "setback"]},
               channels={"hinge": dict(moving="tab", axis=[0, 0, 1], pivot=[0, 0, 0],
                                       direction=[0, 0, 1], sign=1)},
               angles=[0, 90], travel=[0, 1], margin=.1, error=.00001,
               paths={"turn": plateau([0, 90], 0), "lift": plateau([0, 90], .5)},
               probe=[45], interfaces=[["bracket", "trim", .05]])
    return job, meshes


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate JSON field")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input", type=Path, help="JSON job, see --template")
    group.add_argument("--example", action="store_true", help="run built-in test")
    group.add_argument("--template", action="store_true", help="print inline test data")
    parser.add_argument("--mesh", type=Path, help="explicit NPZ triangle archive for --input")
    parser.add_argument("--output", type=Path, help="create a new JSON report, never overwrite")
    parser.add_argument("--max-queries", type=int, default=350000, help="per individual sweep")
    parser.add_argument("--max-comparisons", type=int, default=128)
    args = parser.parse_args()
    if args.mesh and not args.input:
        parser.error("--mesh requires --input")
    try:
        if args.input:
            job = json.loads(args.input.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
            if not isinstance(job, dict):
                raise ValueError("expected a job object")
            if args.mesh:
                if "meshes" in job:
                    raise ValueError("choose inline meshes or --mesh, never both")
                arrays = np.load(args.mesh, allow_pickle=False)
                if not isinstance(arrays, np.lib.npyio.NpzFile):
                    raise ValueError("expected .npz triangle archive")
                with arrays:
                    if len(set(arrays.files)) != len(arrays.files):
                        raise ValueError("duplicate triangle name")
                    result = evaluate(job, arrays, max_queries=args.max_queries,
                                      max_comparisons=args.max_comparisons)
            else:
                result = evaluate(job, _mapping(job.pop("meshes", None)),
                                  max_queries=args.max_queries, max_comparisons=args.max_comparisons)
        else:
            job, meshes = example()
            result = dict(job, meshes=meshes) if args.template else evaluate(
                job, meshes, max_queries=args.max_queries, max_comparisons=args.max_comparisons)
        message = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf-8") as output:
                print(message, file=output)
        else:
            print(message)
    except (ValueError, TypeError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
