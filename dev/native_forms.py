"""Read an open Blender model, section selected skin and render neutral turn views.

Run from a clean Blender process, using absolute paths for the last two arguments.
blender -b --factory-startup --disable-autoexec -t 8 MODEL.blend --python-exit-code 1
    -P dev/native_forms.py -- CONFIG.json EMPTY_DIRECTORY

CONFIG contains face, body or both. Each entry selects a mesh by "object" and
an anatomical "frame" (defaults to that object). +Z is up and -Y faces forward.
Supply face.eye_z in the frame's original local units. Use a separate mesh or
select the desired surface explicitly. "material" is an exact name or zero-based
slot. "vertex_group" is a name or list of names whose summed weights must reach
"min_weight" (default 0.5) at all three corners. Filters intersect. Set
"opposite" to true in a region for three additional reverse angles.

Optional face.eye_pairs maps "pupil", "inner" and "outer" to two anchors each,
in front-view screen-left, screen-right order. Each anchor names an "object"
and a list of "vertices" in its evaluated mesh before surface selection.
The report gives their mean positions in the same aligned space as the head.
Use a neutral saved frame for neutral eyes. Input order and pose are preserved.

Uses the loaded frame's evaluated viewport mesh. No object-name heuristics,
pose corrections, hidden geometry recovery, cap generation or aesthetic verdict.
Review the selected boundaries in the pictures before interpreting any extrema.
"""
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np


SIZE = 768
ANGLES = {"front": 0, "near": -22, "turn": -45, "side": -90}


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _name(x):
    return isinstance(x, str) and x.strip()


def _validate_eye_pairs(pairs):
    if not isinstance(pairs, dict) or set(pairs) != {"pupil", "inner", "outer"}:
        raise ValueError("face.eye_pairs needs pupil, inner and outer pairs.")
    for name, pair in pairs.items():
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"eye_pairs.{name} needs two anchors in screen order.")
        for i, anchor in enumerate(pair):
            label = f"eye_pairs.{name}[{i}]"
            if (not isinstance(anchor, dict) or set(anchor) != {"object", "vertices"}
                    or not _name(anchor["object"])):
                raise ValueError(f"{label} needs a mesh object and vertices.")
            indices = anchor["vertices"]
            if (not isinstance(indices, list) or not indices
                    or any(type(j) is not int or j < 0 for j in indices)
                    or len(set(indices)) != len(indices)):
                raise ValueError(f"{label} needs distinct nonnegative vertex indices.")


def validate(config):
    if not isinstance(config, dict) or not config or set(config) - {"face", "body"}:
        raise ValueError("Select face, body or both.")
    for region, spec in config.items():
        keys = {"object", "frame", "material", "vertex_group", "min_weight", "opposite"}
        if region == "face":
            keys.update(("eye_z", "eye_pairs", "fringe"))
        if not isinstance(spec, dict) or set(spec) - keys or not _name(spec.get("object")):
            raise ValueError(f"Check {region} object and field names.")
        if "frame" in spec and not _name(spec["frame"]):
            raise ValueError("frame must identify an object.")
        if region == "face" and not _number(spec.get("eye_z")):
            raise ValueError("Supply finite face.eye_z in frame-local coordinates.")
        if spec.get("eye_pairs") not in (None, {}):
            _validate_eye_pairs(spec["eye_pairs"])
        if "fringe" in spec:
            fringe_config(spec["fringe"])
        if type(spec.get("opposite", False)) is not bool:
            raise ValueError("opposite must be boolean.")
        if "material" in spec:
            m = spec["material"]
            if not (_name(m) or (type(m) is int and m >= 0)):
                raise ValueError("material must identify a name or a zero-based slot.")
        if "vertex_group" in spec:
            groups = spec["vertex_group"]
            if isinstance(groups, str):
                groups = [groups]
            if (not isinstance(groups, list) or not groups or not all(map(_name, groups))
                    or len(groups) != len(set(groups))):
                raise ValueError("Select distinct vertex group names.")
            w = spec.get("min_weight", 0.5)
            if not _number(w) or not 0 < w <= 1:
                raise ValueError("min_weight must be in (0, 1].")
        elif "min_weight" in spec:
            raise ValueError("min_weight requires vertex_group.")


def aligned(vertices, world, frame):
    """Remove the frame's position and orientation, keeping world distances.

    QR preserves the local XY plane even under parent shear. Positive diagonal
    signs orient local +Z up and local +X rightward.
    """
    a = frame[:3, :3]
    if not np.isfinite(frame).all() or np.linalg.matrix_rank(a) != 3:
        raise ValueError("Anatomical frame is singular or invalid.")
    axes, r = np.linalg.qr(a)
    axes *= np.sign(r.diagonal())
    transform = axes.T @ world[:3, :3]
    xyz = vertices @ transform.T + (world[:3, 3] - frame[:3, 3]) @ axes
    if not np.isfinite(xyz).all() or np.linalg.matrix_rank(transform) != 3:
        raise ValueError("Invalid surface transform or coordinates.")
    return xyz, float(abs(r[2, 2])), np.linalg.det(transform) < 0


def read_eye_pairs(objects, graph, spec):
    """Read validated anchors once per evaluated mesh, before the first render."""
    pairs = spec.get("eye_pairs")
    if not pairs:
        return {}
    ref = objects[spec.get("frame", spec["object"])].evaluated_get(graph)
    if not ref.is_evaluated:
        raise ValueError("The eye frame must be evaluated in the active view layer.")
    frame = np.array(ref.matrix_world)
    result = {key: [None, None] for key in pairs}
    by_object = {}
    for key, pair in pairs.items():
        for side, anchor in enumerate(pair):
            by_object.setdefault(anchor["object"], []).append((key, side, anchor["vertices"]))
    for name, anchors in by_object.items():
        obj = objects.get(name)
        if obj is None or obj.type != "MESH":
            raise ValueError(f"Expected an eye anchor mesh in the active view layer: {name}")
        ob = obj.evaluated_get(graph)
        if not ob.is_evaluated:
            raise ValueError(f"Eye anchor mesh is not evaluated: {name}")
        world = np.array(ob.matrix_world)
        mesh = ob.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
        try:
            for key, side, indices in anchors:
                if max(indices) >= len(mesh.vertices):
                    raise ValueError(f"eye_pairs.{key}[{side}] index outside evaluated mesh: {name}")
                points = np.array([mesh.vertices[i].co[:] for i in indices], dtype=float)
                xyz, _, _ = aligned(points, world, frame)
                result[key][side] = xyz.mean(axis=0).tolist()
        finally:
            ob.to_mesh_clear()
    return result


def _slot(names, value):
    if isinstance(value, str):
        if names.count(value) != 1:
            raise ValueError("Missing or ambiguous material name. Use a slot number.")
        return names.index(value)
    if not 0 <= value < len(names) or not names[value]:
        raise ValueError("Empty or missing material slot.")
    return value


def snapshot(objects, graph, spec):
    """Copy only selected evaluated triangles. Leave the source scene untouched."""
    obj = objects[spec["object"]]
    if obj.type != 'MESH':
        raise ValueError("object must be a mesh in the current view layer.")
    frame = objects[spec.get("frame", obj.name)].evaluated_get(graph)
    ob = obj.evaluated_get(graph)
    if not ob.is_evaluated or not frame.is_evaluated:
        raise ValueError("Surface and frame must both be evaluated in the active view layer.")
    mesh = ob.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        mesh.calc_loop_triangles()
        verts = np.empty((len(mesh.vertices), 3), np.float32)
        mesh.vertices.foreach_get("co", verts.ravel())
        tris = np.empty((len(mesh.loop_triangles), 3), np.int32)
        mesh.loop_triangles.foreach_get("vertices", tris.ravel())
        keep = np.ones(len(tris), bool)
        if "material" in spec:
            slot = _slot([s.name for s in ob.material_slots], spec["material"])
            slots = np.empty(len(tris), np.int32)
            mesh.loop_triangles.foreach_get("material_index", slots)
            keep &= slots == slot
        if "vertex_group" in spec:
            names = spec["vertex_group"]
            groups = {ob.vertex_groups[n].index for n in ([names] if isinstance(names, str) else names)}
            weights = np.array([sum(g.weight for g in v.groups if g.group in groups)
                                for v in mesh.vertices])
            keep &= (weights[tris] >= spec.get("min_weight", 0.5)).all(axis=1)
        if not keep.any():
            raise ValueError("The selected surface contains no triangles.")
        smooth = np.empty(len(tris), bool)
        mesh.loop_triangles.foreach_get("use_smooth", smooth)
        indices, faces = np.unique(tris[keep].ravel(), return_inverse=True)
        xyz, z_scale, flip = aligned(verts[indices], np.array(ob.matrix_world),
                                     np.array(frame.matrix_world))
        faces = faces.reshape(-1, 3)
        if flip:
            faces = faces[:, ::-1]
        return xyz, faces, smooth[keep], z_scale, len(tris)
    finally:
        ob.to_mesh_clear()


def cut(triangles, z):
    """Intersect triangles with a horizontal plane. Edges include their high end.

    Coplanar facets and isolated points are omitted. A section may be open or
    have several components. Segments are unordered, without inferred joins.
    """
    a = triangles
    below = a[:, :, 2] < z
    a = a[below.any(axis=1) & ~below.all(axis=1)]
    b = np.roll(a, -1, axis=1)
    mask = (a[:, :, 2] < z) != (b[:, :, 2] < z)
    a, b = a[mask], b[mask]
    t = (z - a[:, 2]) / (b[:, 2] - a[:, 2])
    xy = (a[:, :2] + t[:, None] * (b[:, :2] - a[:, :2])).reshape(-1, 2, 2)
    return xy[np.any(xy[:, 0] != xy[:, 1], axis=1)]


def direction(deg):
    a = math.radians(deg)
    return np.array([math.cos(a), math.sin(a)])


def boundary_edges(xyz, faces):
    """Locate open and non-manifold edges, including cuts made by selection."""
    edges = np.stack((faces, np.roll(faces, -1, axis=1)), axis=2).reshape(-1, 2)
    edges.sort(axis=1)
    ids = edges[:, 0].astype(np.int64) * len(xyz) + edges[:, 1]
    ids, counts = np.unique(ids, return_counts=True)
    a, b = np.divmod(ids[counts != 2], len(xyz))
    return xyz[np.column_stack((a, b))]


def fringe_config(spec):
    """Only accept explicit, nonduplicated physical selections."""
    if not isinstance(spec,dict) or set(spec)!={'levels','rays','parts'}:
        raise ValueError('face.fringe needs levels, rays and parts. See PROFILES.md.')
    for key in ('levels','rays'):
        values=spec[key]
        if (not isinstance(values,list) or not 3<=len(values)<=12
            or not all(map(_number,values)) or len(set(values))!=len(values)):
            raise ValueError('Provide 3 to 12 distinct finite coordinates in fringe.'+key)
    if not isinstance(spec['parts'],dict) or not spec['parts']:
        raise ValueError('Supply forelock mesh selections by id, without ink shells.')
    seen=set()
    for key,item in spec['parts'].items():
        fields={'object','material','vertex_group','min_weight'}
        if not _name(key) or not isinstance(item,dict) or set(item)-fields:
            raise ValueError('Each fringe part needs a named mesh, optionally filtered by group or material.')
        validate({'body':item})
        token=json.dumps(item,sort_keys=True)
        if token in seen:
            raise ValueError('Duplicate fringe selection, combine its labels or isolate components.')
        seen.add(token)


def ray_depths(lines,x):
    """X fixed, +Y extends away from the viewer. Count triangle-edge hits once."""
    depths=[]
    for a,b in lines:
        if min(a[0],b[0])<=x<max(a[0],b[0]):
            depths.append(float(a[1]+(x-a[0])*(b[1]-a[1])/(b[0]-a[0])))
    return sorted(depths)


def depth_layers(skin,parts,closed,x):
    hits=ray_depths(skin,x)
    result=dict(x=float(x),skin=hits[0] if hits else None,layers=[],surfaces=[])
    if not hits:
        return result
    face=hits[0]
    for key,lines in parts.items():
        ys=ray_depths(lines,x)
        if not closed[key] or len(ys)%2:
            result['surfaces'].extend(dict(id=key,y=y) for y in ys if y<face)
            continue
        for first,last in zip(ys[::2],ys[1::2]):
            if first>=face or last<=first:
                continue
            result['layers'].append(dict(id=key,front=first,back=last))
    bands=sorted((v['front'],min(v['back'],face)) for v in result['layers'])
    sheets=[v['y'] for v in result['surfaces']]
    if not bands and not sheets:
        return result
    first=min([a for a,b in bands]+sheets)
    last=max([b for a,b in bands]+sheets)
    result.update(span=face-first,clearance=face-last)
    # Never fabricate the far wall of a strip, card or open material seam.
    # Keep sheet/surface positions, but no thickness for that ray.
    if sheets:
        return result
    occupied=0.
    end=first
    for a,b in bands:
        occupied+=max(0.,b-max(a,end))
        end=max(b,end)
    result.update(occupied=occupied,between=max(0.,last-first-occupied),
                  overlap=max(0.,sum(b-a for a,b in bands)-occupied),
                  beyond=max(0.,max(v['back']-face for v in result['layers'])))
    return result


def fringe_sections(objects,graph,face,head):
    spec=face['fringe']
    xyz,faces,_,zscale,_=head
    frame=face.get('frame',face['object'])
    mat=np.array(objects[frame].evaluated_get(graph).matrix_world)
    xscale=float(np.linalg.norm(mat[:3,0]))
    parts={}
    closed={}
    for key,selection in spec['parts'].items():
        if selection['object']==face['object'] and not ('vertex_group' in selection or 'material' in selection):
            raise ValueError('Select hair separately from head skin.')
        verts,polys,_,_,_=snapshot(objects,graph,dict(selection,frame=frame))
        parts[key]=verts[polys]
        closed[key]=not len(boundary_edges(verts,polys))
    rows=[]
    for level in sorted(spec['levels'],reverse=True):
        z=level*zscale
        skin=cut(xyz[faces],z)
        strands={k:cut(tri,z) for k,tri in parts.items()}
        rays=[depth_layers(skin,strands,closed,x*xscale) for x in sorted(spec['rays'])]
        if not any('span' in r for r in rays):
            raise ValueError(f'No ray sees selected fringe before face at level {level}. Check frame or station.')
        rows.append(dict(z=z,level=level,skin=skin.tolist(),strands={k:v.tolist() for k,v in strands.items() if len(v)},rays=rays))
    return dict(closed=closed,rows=rows)


def rim_points(edges, z):
    below = edges[:, :, 2] < z
    crossing = edges[below[:, 0] != below[:, 1]]
    a, b = crossing[:, 0], crossing[:, 1]
    t = (z - a[:, 2]) / (b[:, 2] - a[:, 2])
    return a[:, :2] + t[:, None] * (b[:, :2] - a[:, :2])


def section(lines, z, angles, rim=None):
    """Linear extrema occur at cut endpoints. Retain depth ambiguity at ties."""
    row = dict(z=float(z), segments=len(lines), supports={})
    if not len(lines):
        return row
    xy = lines.reshape(-1, 2)
    row.update(x_range=[float(xy[:, 0].min()), float(xy[:, 0].max())],
               y_range=[float(xy[:, 1].min()), float(xy[:, 1].max())])
    eps = 64 * np.finfo(float).eps * np.abs(xy).max()
    for view, deg in angles.items():
        u = xy @ direction(deg)
        border = rim @ direction(deg) if rim is not None else np.empty(0)
        edges = row["supports"][view] = {}
        for edge, i in (("left", u.argmin()), ("right", u.argmax())):
            y = xy[np.abs(u - u[i]) <= eps, 1]
            edges[edge] = dict(u=float(u[i]), xy=xy[i].tolist(),
                               boundary=bool(np.any(np.abs(border - u[i]) <= eps)),
                               y_range=[float(y.min()), float(y.max())])
    return row


def _gap(a, b):
    """Signed minimum Y displacement, suppressing ambiguous support changes."""
    return max(0., b[0] - a[1]) + min(0., b[1] - a[0])


def _peaks(values):
    """Rank local peaks in this profile. No preferred silhouette is encoded."""
    peaks = []
    for i, item in values.items():
        v = abs(item[0])
        if (v > 1.e-10 and v > abs(values.get(i-1, (0,))[0])
                and v >= abs(values.get(i+1, (0,))[0])):
            peaks.append(item)
    return [record for _, record in sorted(peaks, key=lambda p: -abs(p[0]))[:2]]


def _shift_peaks(steps):
    """Separate sudden support changes from a steady front-to-back drift."""
    excess = {}
    for i, (rate, record) in steps.items():
        neighbours = [abs(steps[j][0]) for j in (i-1, i+1) if j in steps]
        if neighbours:
            excess[i] = max(0., abs(rate) - max(neighbours)), record
    return _peaks(excess)


def diagnostics(rows, angles):
    """Locate sharp turns and depth jumps without bridging gaps in the cut."""
    alerts = []
    for view, yaw in angles.items():
        for edge in ("left", "right"):
            turns, jumps = {}, {}
            previous = slope = None
            for i, row in enumerate(rows):
                if view not in row["supports"] or row["supports"][view][edge]["boundary"]:
                    previous = slope = None
                    continue
                p = row["supports"][view][edge]
                if previous is not None:
                    z = rows[i-1]["z"]
                    dz = row["z"] - z
                    du = (p["u"] - previous["u"]) / dz
                    base = dict(view=view, edge=edge, section=i-1, z=z)
                    if slope is not None:
                        turn = math.degrees(math.atan(du) - math.atan(slope))
                        turns[i] = turn, dict(base, kind="slope_change", du_dz=[slope, du],
                                              turn_deg=turn)
                    if abs(yaw) != 90:
                        delta = _gap(previous["y_range"], p["y_range"])
                        jumps[i] = delta / dz, dict(base, kind="support_shift", to_z=row["z"],
                                                   delta_y=delta, from_xy=previous["xy"],
                                                   to_xy=p["xy"])
                    slope = du
                previous = p
            alerts.extend(_peaks(turns))
            alerts.extend(_shift_peaks(jumps))
    return alerts


def measure(xyz, faces, eye_z, angles):
    low, high = xyz.min(axis=0), xyz.max(axis=0)
    if np.any(low >= high):
        raise ValueError("The selected geometry must span all three dimensions.")
    bottom, top = low[2], high[2]
    if eye_z is None:
        levels = np.linspace(bottom, top, 97)[1:-1]
    else:
        if not bottom < eye_z < top:
            raise ValueError("eye_z must be inside the selected surface height.")
        levels = np.r_[np.linspace(bottom, eye_z, 65)[1:], np.linspace(eye_z, top, 33)[1:-1]]
    tri = xyz[faces]
    lo, hi = tri[:, :, 2].min(axis=1), tri[:, :, 2].max(axis=1)
    rims = boundary_edges(xyz, faces)
    rows = [section(cut(tri[(lo < z) & (hi >= z)], z), z, angles, rim_points(rims, z))
            for z in levels]
    if not any(row["segments"] for row in rows):
        raise ValueError("No horizontal section intersects this selection.")
    # Rank the jaw-to-eye band for heads. Keep the entire skull in the views.
    return dict(bounds=[low.tolist(), high.tolist()], eye_z=eye_z, sections=rows,
                boundary_edges=len(rims),
                alerts=diagnostics(rows if eye_z is None else rows[:64], angles))


def framing(xyz, angles):
    """Keep the four standard crops identical when reverse views are enabled."""
    centre = (xyz.min(axis=0) + xyz.max(axis=0)) * 0.5
    offsets = xyz - centre
    yaws = set(angles.values()) | {-a for a in angles.values()}
    radius = max(np.abs(offsets[:, :2] @ direction(a)).max() for a in yaws)
    span = 2.2 * max(radius, np.abs(offsets[:, 2]).max())
    return centre, float(span)


def png_without_stamps(data):
    """Drop Blender's source path and run-specific stamps. Copy pixel chunks verbatim."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected PNG output.")
    result = bytearray(data[:8])
    start = 8
    while start + 12 <= len(data):
        size = int.from_bytes(data[start:start+4], "big")
        kind = data[start+4:start+8]
        end = start + size + 12
        if end > len(data):
            break
        if kind not in (b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"):
            result.extend(data[start:end])
        if kind == b"IEND":
            return bytes(result)
        start = end
    raise ValueError("Incomplete PNG output.")


def render(region, xyz, faces, smooth, angles, centre, span, out):
    """Render isolated geometry with a fixed diffuse light rig. No source data links."""
    import bpy
    from mathutils import Vector

    scene = bpy.data.scenes.new("Inspection")
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.dither_intensity = 0
    scene.render.use_compositing = scene.render.use_sequencer = False
    scene.view_settings.view_transform = "Standard"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.use_denoising = scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 0
    scene.world = bpy.data.worlds.new("Backdrop")
    scene.world.color = (0.026,) * 3

    def link(data):
        obj = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(obj)
        return obj

    # The same uniform normalization keeps camera clip distances independent of
    # source units. All reported coordinates remain in the original scale.
    mesh = bpy.data.meshes.new("Surface")
    mesh.from_pydata(((xyz - centre) / span).tolist(), [], faces.tolist())
    mesh.polygons.foreach_set("use_smooth", smooth)
    mesh.update()
    link(mesh)
    clay = bpy.data.materials.new("Neutral")
    clay.use_nodes = True
    node = next(n for n in clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    node.inputs["Base Color"].default_value = (0.48, 0.48, 0.48, 1)
    node.inputs["Roughness"].default_value = 1
    node.inputs["Specular IOR Level"].default_value = 0
    node.inputs["Emission Color"].default_value = (0.055, 0.055, 0.055, 1)
    node.inputs["Emission Strength"].default_value = 1
    mesh.materials.append(clay)
    for origin, energy in [((-0.8, -1, 1.2), 3.2), ((1, -0.25, 0.6), 1.1),
                           ((-0.6, 1, -0.5), 0.5)]:
        lamp = link(bpy.data.lights.new("Light", type="SUN"))
        lamp.data.energy = energy
        lamp.data.angle = 0.04
        lamp.rotation_euler = Vector(origin).to_track_quat("Z", "Y").to_euler()
    camera = scene.camera = link(bpy.data.cameras.new("Ortho"))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 1
    views = []
    for name, yaw in angles.items():
        c, s = direction(yaw)
        camera.location = (4*s, -4*c, 0)
        camera.rotation_euler = (math.pi / 2, 0, math.radians(yaw))
        path = out / f"{region}-{name}.png"
        scene.render.filepath = str(path)
        result = bpy.ops.render.render(write_still=True, scene=scene.name)
        if 'FINISHED' not in result or not path.is_file():
            raise RuntimeError(f"Could not render {path.name}.")
        path.write_bytes(png_without_stamps(path.read_bytes()))
        views.append(path.name)
    return views


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main(args):
    import bpy
    if not bpy.app.background or bpy.context.preferences.filepaths.use_scripts_auto_execute:
        raise ValueError("Run Blender in background with --disable-autoexec.")
    if len(args) != 2 or not all(Path(p).is_absolute() for p in args):
        raise ValueError("Supply absolute paths to the config and empty output directory.")
    source = Path(bpy.data.filepath)
    if not source.is_file():
        raise ValueError("Open a saved Blender file before invoking the probe.")
    config_path, out = map(Path, args)
    raw_config = config_path.read_bytes()
    config = json.loads(raw_config.decode("utf-8-sig"))
    validate(config)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Use an empty output directory.")
    scene = bpy.context.scene
    report = dict(model_sha256=digest(source), blender=bpy.app.version_string,
                  config_sha256=hashlib.sha256(raw_config).hexdigest(), frame=scene.frame_current,
                  autoexec_blocked=bool(bpy.app.autoexec_fail),
                  units="Blender units", scene_scale_length=scene.unit_settings.scale_length,
                  method="Viewport evaluated triangles. +Z up, -Y front. "
                         "u = X cos(yaw) + Y sin(yaw). Edges are screen left/right. "
                         "Rank up to two local peaks per edge and kind, below eye level for face. "
                         "Skip extrema touching open or non-manifold edges and gaps in selection. "
                         "Review prompts only. No continuity or aesthetic verdict.",
                  regions={})
    graph = bpy.context.evaluated_depsgraph_get()
    objects = bpy.context.view_layer.objects
    snapshots = {k: snapshot(objects, graph, spec) for k, spec in config.items()}
    eye_pairs = read_eye_pairs(objects, graph, config.get("face", {}))
    for region, spec in config.items():
        xyz, faces, smooth, z_scale, total = snapshots[region]
        eye_z = spec["eye_z"] * z_scale if "eye_z" in spec else None
        angles = ANGLES.copy()
        if spec.get("opposite"):
            angles.update({f"{k}-opposite": -v for k, v in ANGLES.items() if v})
        result = measure(xyz, faces, eye_z, angles)
        if region == "face" and eye_pairs:
            result["eye_pairs"] = eye_pairs
        if region == "face" and "fringe" in spec:
            result["fringe"] = fringe_sections(objects, graph, spec, snapshots[region])
        centre, span = framing(xyz, angles)
        views = render(region, xyz, faces, smooth, angles, centre, span, out)
        modifiers = objects[spec["object"]].modifiers
        mismatches = [m.name for m in modifiers if m.show_viewport != m.show_render or
                      (m.type == "SUBSURF" and m.levels != m.render_levels)]
        result.update(selection=spec, evaluated_triangles=total, triangles=len(faces),
                      viewport_render_modifier_differences=mismatches,
                      frame_z_scale=z_scale, yaw_deg=angles, centre=centre.tolist(),
                      ortho_scale=span, size_px=SIZE, views=views,
                      view_sha256={v: digest(out / v) for v in views})
        for alert in result["alerts"]:
            view = alert["view"]
            support = result["sections"][alert["section"]]["supports"][view][alert["edge"]]
            offset = support["u"] - centre[:2] @ direction(angles[view])
            alert["image_x_px"] = float(SIZE * (0.5 + offset / span))
            alert["image_y_px"] = float(SIZE * (0.5 - (alert["z"] - centre[2]) / span))
        report["regions"][region] = result
    if digest(source) != report["model_sha256"] or digest(config_path) != report["config_sha256"]:
        raise ValueError("Model or selection changed during inspection.")
    with (out / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
