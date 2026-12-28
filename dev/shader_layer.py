"""Mask one scalar target without discarding the current material. Blender 4.5."""
import math


def _source(port):
    if len(port.links) > 1 or any(link.is_muted or not link.is_valid for link in port.links):
        raise ValueError("Use one active connection or a fixed value")
    return port.links[0].from_socket if port.links else None


def _downstream(start, target):
    pending = [start]
    seen = set()
    while pending:
        node = pending.pop()
        if node == target:
            return True
        if node not in seen:
            pending.extend(link.to_node for out in node.outputs for link in out.links)
            seen.add(node)
    return False


def _layer(port, key):
    """Refuse to adjust a partial layer or a layer hidden behind a second one."""
    nt = port.id_data
    mix = nt.nodes.get(key)
    fac = nt.nodes.get(key + ' / mask')
    if mix is None and fac is None:
        return None
    if (not mix or not fac or mix.get("cw_layer") != 1 or fac.get("cw_layer") != 1
            or mix.type != "MIX" or mix.data_type != "FLOAT"
            or fac.type != "MATH" or fac.operation != "MULTIPLY"
            or mix.mute or fac.mute or not mix.clamp_factor
            or _source(port) != mix.outputs[0] or _source(mix.inputs[0]) != fac.outputs[0]
            or fac.inputs[1].is_linked or mix.inputs[3].is_linked
            or not fac.inputs[0].is_linked or len(fac.outputs[0].links) != 1
            or len(mix.outputs[0].links) != 1):
        raise ValueError("Layer name occupied or route changed. Inspect links before editing")
    return mix, fac


def masked_float(port, mask, target, amount, key):
    """Mix old and target by clamp(mask * amount) on a single scalar input.

    Use on a working copy of a shader tree. Put animation on an upstream value
    node first. Keep masks and original inputs in the same node tree. A repeated
    call updates the layer in place. Detach in reverse order with remove_float.
    """
    if (not isinstance(key, str) or not key.strip() or len(key.encode('utf-8')) > 54
            or port.type != "VALUE" or port.is_output or not port.enabled
            or not mask.is_output or mask.type != "VALUE" or not mask.enabled
            or mask.id_data != port.id_data or mask.node.mute
            or not math.isfinite(target) or not 0 <= amount <= 1):
        raise ValueError("Use an input and an output in one tree, a short name, a finite target and amount 0..1")
    if _downstream(port.node, mask.node):
        raise ValueError("The mask depends on the surface it would change")
    nt = port.id_data
    pair = _layer(port, key)
    if pair:
        mix, fac = pair
        if _source(fac.inputs[0]) != mask:
            raise ValueError("Mask changed. Remove the old layer first")
        mix.inputs[3].default_value = target
        fac.inputs[1].default_value = amount
        return mix
    source = _source(port)
    if source is None and nt.animation_data is not None:
        raise ValueError("Route any animated default through an upstream scalar node before inserting a layer")
    if source is not None and source.type != 'VALUE':
        raise ValueError("Provide an explicit scalar conversion before the layer")
    # Wire the full replacement before moving the output connection.
    new = []
    try:
        fac = nt.nodes.new("ShaderNodeMath")
        new.append(fac)
        fac.name = fac.label = key + ' / mask'
        fac.operation = "MULTIPLY"
        fac['cw_layer'] = 1
        fac.inputs[1].default_value = amount
        fac.location = (port.node.location.x-420, port.node.location.y-240)
        nt.links.new(mask, fac.inputs[0])
        mix = nt.nodes.new("ShaderNodeMix")
        new.append(mix)
        mix.name = mix.label = key
        mix['cw_layer'] = 1
        mix.data_type = "FLOAT"
        mix.clamp_factor = True
        mix.location = (port.node.location.x-211, port.node.location.y-240)
        nt.links.new(fac.outputs[0], mix.inputs[0])
        if source is None:
            mix.inputs[2].default_value = port.default_value
        else:
            nt.links.new(source, mix.inputs[2])
        mix.inputs[3].default_value = target
        nt.links.new(mix.outputs[0], port)
        _layer(port, key)
        return mix
    except Exception:
        for node in reversed(new):
            nt.nodes.remove(node)
        if source is not None and not port.is_linked:
            nt.links.new(source, port)
        raise


def remove_float(port, key):
    """Reconnect the live upstream signal or reveal the untouched socket default."""
    pair = _layer(port, key)
    if not pair:
        return False
    mix, fac = pair
    nt = port.id_data
    original = _source(mix.inputs[2])
    if original is not None:
        nt.links.new(original, port)
    nt.nodes.remove(mix)
    nt.nodes.remove(fac)
    return True
