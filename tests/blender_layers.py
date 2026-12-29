"""Run only in Blender background mode with factory settings. No file is written.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/blender_layers.py
"""
from pathlib import Path
import math
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dev import native_forms as forms


def check():
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use an empty, unsaved background session")
    frame = bpy.data.objects.new("ruler", None)
    bpy.context.scene.collection.objects.link(frame)
    frame.location = (4, 2, 1)
    frame.rotation_euler = (.25, -.15, .75)
    frame.scale = (1.25, .5, 2)

    def slab(name, front, back=None):
        mesh = bpy.data.meshes.new(name)
        corners = [(-3, -3), (3, -3), (3, 3), (-3, 3)]
        vertices = [(x, front, z) for x, z in corners]
        faces = [(0, 1, 2, 3)]
        if back is not None:
            vertices += [(x, back, z) for x, z in corners]
            faces += [(7, 6, 5, 4)]
            for i in range(4):
                j = (i+1)%4
                faces.append((j, i, i+4, j+4))
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.parent = frame
        return dict(object=obj.name)

    target = dict(**slab('surface', 0, 2), frame=frame.name)
    samples = dict(a=slab('outer', -12, -10), b=slab('inner', -6, -4),
                   c=slab('solid', -12, 0), d=slab('open', -12))
    graph = bpy.context.evaluated_depsgraph_get()
    objects = bpy.context.view_layer.objects
    head = forms.snapshot(objects, graph, target)
    for keys in ('ab', 'c', 'd'):
        spec = dict(levels=[-1, 0, 1], rays=[-2, 0, 2],
                    parts={k:samples[k] for k in keys})
        forms.fringe_config(spec)
        result = forms.fringe_sections(objects, graph, dict(**target, fringe=spec), head)
        assert len(result['rows']) == 3
        for row in result['rows']:
            assert len(row['rays']) == 3
            for ray in row['rays']:
                # World distance along the transformed local Y axis, at half scale.
                assert math.isclose(ray['span'], 6, abs_tol=1e-5)
                if keys == 'd':
                    assert ray['surfaces'] and 'occupied' not in ray
                else:
                    values = [ray[key] for key in ('occupied', 'between', 'clearance')]
                    expected = (2, 2, 2) if keys == 'ab' else (6, 0, 0)
                    assert all(math.isclose(a,b,abs_tol=1e-5) for a,b in zip(values,expected))
        print('PASS',keys,'9 rays, span 6, occupancy',result['rows'][0]['rays'][0].get('occupied'))


if __name__ == '__main__':
    check()
