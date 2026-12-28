"""Relative shape keys on existing meshes. Deltas are in mesh-local coordinates."""
from math import isfinite

import bpy
from mathutils import Vector


def controls(names, name="Face.Controls", collection=None):
    """Create an empty with unit sliders. No selection changes, no scene reset."""
    names = tuple(names)
    if len(set(names)) != len(names) or any(
        not k.isidentifier() or len(k.encode("utf8")) > 63 for k in names
    ):
        raise ValueError("Use distinct identifier names of at most 63 UTF-8 bytes")
    obj = bpy.data.objects.new(name, None)
    (collection or bpy.context.collection).objects.link(obj)
    obj.empty_display_type = 'CIRCLE'
    obj.empty_display_size = .025
    for key in names:
        obj[key] = 0.
        obj.id_properties_ui(key).update(min=0., max=1., default=0., precision=3)
    return obj


def add_relative(obj, name, deltas, ctrl, rule=None):
    """Add an editable key with a simple driver, preserving existing keys.

    deltas maps vertex index to a local (dx, dy, dz). All other vertices retain
    their Basis coordinates. rule is (expression, {variable: slider}) or None
    for direct control with the same name. Use trusted rules only.
    """
    if obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.data.users != 1:
        raise ValueError("Select a single-user mesh in Object Mode")
    keys = obj.data.shape_keys
    if (not name or len(name.encode('utf8')) > 63 or name == "Basis"
            or (keys and (not keys.use_relative or name in keys.key_blocks))):
        raise ValueError("A new key name and relative shape keys are required")
    expression, sources = ("v", {"v": name}) if rule is None else rule
    if len(expression.encode("utf8")) > 255 or any(
        not alias.isascii() or not alias.isidentifier() or prop not in ctrl
        for alias, prop in sources.items()
    ):
        raise ValueError("Check driver length, variable identifiers and input controls")
    for index, offset in deltas.items():
        if not isinstance(index, int) or not 0 <= index < len(obj.data.vertices):
            raise ValueError(f"Vertex index {index} does not belong to this mesh")
        if len(offset) != 3 or not all(isfinite(x) for x in offset):
            raise ValueError(f"Invalid displacement for vertex {index}")
    if not deltas:
        raise ValueError("Provide at least one displacement")
    created_basis = keys is None
    if created_basis:
        obj.shape_key_add(name="Basis", from_mix=False)
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=name, from_mix=False)
    try:
        key.relative_key = basis
        for index, offset in deltas.items():
            key.data[index].co = basis.data[index].co + Vector(offset)
        driver = key.driver_add("value").driver
        driver.type = 'SCRIPTED'
        for alias, prop in sources.items():
            var = driver.variables.new()
            var.name = alias
            var.type = 'SINGLE_PROP'
            var.targets[0].id = ctrl
            var.targets[0].data_path = f'["{bpy.utils.escape_identifier(prop)}"]'
        driver.expression = expression
        if not driver.is_simple_expression:
            raise ValueError("This driver is outside Blender's simple expression subset")
    except Exception:
        key.driver_remove("value")
        obj.shape_key_remove(key)
        if created_basis:
            obj.shape_key_remove(basis)
        raise
    return key
