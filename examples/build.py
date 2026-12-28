"""Build the editable study character in a fresh Blender process only."""
import sys
from pathlib import Path
import bpy

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root/'examples'), str(root/'examples'/'body')]
from body import form_body
from head import form_head
from garment import form_garment
from hair import form_hair

if not bpy.app.background or '--' not in sys.argv:
    raise SystemExit("Use Blender in background mode with -- output-directory")
out = Path(sys.argv[sys.argv.index('--')+1]).resolve()
out.mkdir(exist_ok=False, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.view_settings.view_transform = 'Standard'
rig = form_body.build()
previous = set(bpy.data.objects)
ctrl = form_head.build()
ctrl.name = 'Expressions'
form_head.pose(ctrl)
for obj in set(bpy.data.objects)-previous:
    if obj.parent is None:
        matrix = obj.matrix_world.copy()
        obj.parent = rig
        obj.parent_type = 'BONE'
        obj.parent_bone = 'head'
        obj.matrix_world = matrix
bpy.context.view_layer.update()
hair = form_hair.build()
form_hair.bind(rig,hair)
form_garment.build(rig)
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out/'study.blend'))
# Derived review file. Keep all authoring and drivers in the native source.
bpy.ops.export_scene.gltf(filepath=str(out/'study.glb'),export_format='GLB',
    export_animations=False,export_skins=True,export_morph=True)
