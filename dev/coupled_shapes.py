"""One static shape control for a surface and its independently fitted attachments.

Blender 4.5. Use local mesh coordinates in Blender units and stable vertex order.
All absolute target shapes are measured from their own mesh's relative-key basis.
There is no animation, Python driver expression, re-projection or skin binding.
"""
import numpy as np


def _positions(vertices):
    data = np.empty((len(vertices), 3), np.float32)
    vertices.foreach_get('co', data.ravel())
    return data


def _validate(obj, ref, to, name, tolerance):
    if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.data.users != 1
            or not obj.is_editable or not obj.data.is_editable):
        raise ValueError("Choose one editable single-user mesh in object mode")
    if obj.show_only_shape_key:
        raise ValueError("Unpin the active key before checking the evaluated shape")
    keys = obj.data.shape_keys
    if keys:
        if not keys.is_editable or not keys.use_relative or name in keys.key_blocks:
            raise ValueError("Use a fresh name on a relative shape-key stack")
        if any(k.value != 0 for k in list(keys.key_blocks)[1:]):
            raise ValueError("Return the mesh to its basis first")
    basis = _positions(keys.reference_key.data if keys else obj.data.vertices)
    a, b = np.asarray(ref, dtype=np.float32), np.asarray(to, dtype=np.float32)
    if (not basis.size or basis.shape != a.shape or b.shape != a.shape
            or not np.isfinite(basis).all() or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise ValueError("Both samples must be finite, nonempty, vertex-ordered N by 3 arrays")
    if np.abs(basis - a).max() > tolerance:
        raise ValueError("Reference sample does not match the local basis of " + obj.name)
    return np.ascontiguousarray(b)


def coupled_shape(name, parts, *, tolerance=1e-7):
    """Add one master and one native AVERAGE driver per following surface.

    parts is an ordered sequence of (object, reference_xyz, target_xyz). The first
    object's new shape key is the sole slider. Participants need not share topology
    with each other. Endpoints for any one mesh must have the same correspondence.
    Validation happens before mutation. Returns the key blocks in input order.
    """
    if not isinstance(name, str) or not name.strip() or '\0' in name or len(name.encode()) > 63:
        raise ValueError("Use a nonempty key name of at most 63 UTF-8 bytes")
    parts = list(parts)
    if len(parts) < 2 or len({o.as_pointer() for o, _, _ in parts}) != len(parts):
        raise ValueError("Supply a master and at least one distinct follower")
    if not np.isfinite(tolerance) or tolerance < 0:
        raise ValueError("Maximum coordinate error must be finite and nonnegative")
    targets = [_validate(o, a, b, name, tolerance) for o, a, b in parts]
    created = []
    driven = []
    blocks = []
    indices = [(obj, obj.active_shape_key_index) for obj, _, _ in parts]
    try:
        for (obj, _, _), endpoint in zip(parts, targets):
            if obj.data.shape_keys is None:
                basis = obj.shape_key_add(name="Basis", from_mix=False)
                created.append((obj, basis))
            key = obj.shape_key_add(name=name, from_mix=False)
            created.append((obj, key))
            if key.name != name:
                raise ValueError("Unexpected key rename on " + obj.name)
            key.data.foreach_set("co", endpoint.ravel())
            key.value = 0.
            key.slider_min, key.slider_max = 0., 1.
            if blocks:
                curve = key.driver_add("value")
                driven.append(key)
                driver = curve.driver
                driver.type = 'AVERAGE'
                var = driver.variables.new()
                var.type = 'SINGLE_PROP'
                target = var.targets[0]
                target.id_type = 'KEY'
                target.id = blocks[0].id_data
                target.data_path = blocks[0].path_from_id("value")
            blocks.append(key)
            obj.data.update()
        return blocks
    except Exception:
        for key in reversed(driven):
            key.driver_remove("value")
        for obj, key in reversed(created):
            obj.shape_key_remove(key)
        raise
    finally:
        for obj, index in indices:
            obj.active_shape_key_index = index
