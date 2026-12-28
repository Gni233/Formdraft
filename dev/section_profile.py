"""Section evaluated Blender meshes in world XY and sample the front/back at fixed X.
Input units are millimetres, -Y faces front. No writes to the loaded blend.
"""
import argparse
import sys
import json
import hashlib
from pathlib import Path

import numpy as np


def section(triangles, height):
    """Return an unordered list of XY segments cut by z=height.

    Use a half-open plane test. Omit coplanar facets and zero-length segments.
    Adjacent triangles may contribute coincident edges. Never assume a closed solid.
    """
    if len(triangles) == 0:
        return np.empty((0, 2, 2), dtype=float)
    below = triangles[:, :, 2] < height
    t = triangles[below.any(axis=1) & ~below.all(axis=1)]
    u = np.roll(t, -1, axis=1)
    cross = (t[:, :, 2] < height) != (u[:, :, 2] < height)
    a, b = t[cross], u[cross]
    frac = (height - a[:, 2]) / (b[:, 2] - a[:, 2])
    lines = (a[:, :2] + frac[:, None] * (b - a)[:, :2]).reshape(-1, 2, 2)
    return lines[np.linalg.norm(lines[:, 1] - lines[:, 0], axis=1) > 1e-7]


def depths(lines, offset):
    """Outer bounds plus every unique hit, retaining gaps or ambiguous overlaps."""
    hit = (lines[:, 0, 0] < offset) != (lines[:, 1, 0] < offset)
    a, b = lines[hit, 0], lines[hit, 1]
    frac = (offset - a[:, 0]) / (b[:, 0] - a[:, 0])
    ys = np.unique(np.round(a[:, 1] + frac * (b - a)[:, 1], 4)).tolist()
    return dict(x_mm=offset, hits_mm=ys, outer_span_mm=round(ys[-1] - ys[0], 4) if len(ys) > 1 else None)


def snapshot(obj, graph, scale):
    ob = obj.evaluated_get(graph)
    mesh = ob.to_mesh()
    try:
        mesh.calc_loop_triangles()
        verts = np.array([ob.matrix_world @ p.co for p in mesh.vertices], dtype=np.float64)
        faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype=np.int32)
        if not len(faces) or not np.isfinite(verts).all():
            raise ValueError(f"Expected finite triangulated geometry for {obj.name}")
        return verts[faces] * scale
    finally:
        ob.to_mesh_clear()


def main(args):
    import bpy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--object", action="append", required=True, help="Exact mesh name. Repeat to compare surfaces.")
    parser.add_argument("--height", nargs="+", required=True, type=float, help="Z levels in world mm")
    parser.add_argument("--x", nargs="+", type=float, default=[0.0])
    parser.add_argument("--out", required=True, type=Path, help="New private JSON path")
    cfg = parser.parse_args(args)
    if not bpy.app.background or bpy.context.preferences.filepaths.use_scripts_auto_execute:
        parser.error("Run in Blender background with --disable-autoexec.")
    if cfg.out.exists() or not np.isfinite(cfg.height + cfg.x).all():
        parser.error("Use a new path and finite levels.")
    scene = bpy.context.scene
    scale = 1000.0 * scene.unit_settings.scale_length
    report = dict(frame=scene.frame_current, units="mm", mm_per_unit=scale, objects={})
    graph = bpy.context.evaluated_depsgraph_get()
    for name in cfg.object:
        obj = scene.objects[name]
        if obj.type != 'MESH':
            parser.error(f"Expected a mesh for {name}")
        tri = snapshot(obj, graph, scale)
        rows = []
        for z in cfg.height:
            lines = section(tri, z)
            rows.append(dict(z_mm=z, samples=[depths(lines, x) for x in cfg.x],
                             segments_xy_mm=lines.round(4).tolist()))
        report["objects"][name] = dict(
            sha256_world_tri_mm=hashlib.sha256(tri.astype("<f8").tobytes()).hexdigest(),
            sections=rows)
    cfg.out.parent.mkdir(parents=True, exist_ok=True)
    with cfg.out.open("x", encoding="utf-8") as fp:
        json.dump(report, fp, ensure_ascii=False, allow_nan=False)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
