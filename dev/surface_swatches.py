"""Blender 4.5 LTS. Build a neutral, texture-free swatch scene in a fresh directory."""
import bpy
import sys
from pathlib import Path
from mathutils import Vector
sys.path.insert(0, str(Path(__file__).resolve().parent))
from atelier_surface import install, PROFILES


def experiment(target):
    if not bpy.app.background or bpy.context.preferences.filepaths.use_scripts_auto_execute:
        raise RuntimeError('use background mode with --disable-autoexec')
    if bpy.data.filepath:
        raise RuntimeError('run in an empty Blender process')
    target.mkdir(exist_ok=False, parents=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    scene.cycles.samples=6
    scene.cycles.use_denoising=False
    scene.cycles.max_bounces=0
    scene.render.resolution_percentage=100
    scene.render.resolution_x,scene.render.resolution_y=960,720
    scene.render.image_settings.file_format='PNG'
    scene.view_settings.view_transform='Standard'
    scene.world=bpy.data.worlds.new('Ground')
    scene.world.color=(.125,.127,.145)
    cam=bpy.data.objects.new('Study',bpy.data.cameras.new('Camera'))
    scene.collection.objects.link(cam)
    cam.location=(0,-1.,0)
    cam.rotation_euler=Vector((0.,1.,0.)).to_track_quat('-Z','Y').to_euler()
    cam.data.type='ORTHO'
    cam.data.ortho_scale=.401
    scene.camera=cam
    nodes=[]
    for j,k in enumerate(PROFILES):
        x=(j%4-1.5)*.1
        z=(1-j//4)*.1
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=32,radius=.043,location=(x,0,z))
        ob=bpy.context.object
        ob.name=k
        bpy.ops.object.shade_smooth()
        material=bpy.data.materials.new(k)
        ob.data.materials.append(material)
        material.use_nodes=True
        g=material.node_tree
        g.nodes.clear()
        out=g.nodes.new('ShaderNodeOutputMaterial')
        out.location=(740,0)
        e=g.nodes.new('ShaderNodeEmission')
        e.location=(501,0)
        incoming=g.nodes.new('ShaderNodeRGB').outputs[0]
        incoming.default_value=(.24,.143,.135,1.)
        g.links.new(incoming,e.inputs[0])
        g.links.new(e.outputs[0],out.inputs['Surface'])
        colour=install(material,incoming,k)
        g.links.new(colour,e.inputs[0])
        nodes.append(colour.node)
        try:
            install(material,incoming,k)
        except ValueError:
            pass
        else:
            raise AssertionError('double installation')
    for label,amount,side in [('base',0.,-1.),('left',1.,-1.),('right',1.,1.)]:
        for node in nodes:
            node.inputs['Intensity'].default_value=amount
            node.inputs['Softbox'].default_value=(.74*side,-.42,.41)
            node.inputs['Reflector'].default_value=(-side,.26,.18)
        scene.render.filepath=str(target/(label+'.png'))
        bpy.ops.render.render(write_still=True)
    scene.render.filepath='//right'
    bpy.ops.wm.save_as_mainfile(filepath=str(target/'swatches.blend'))
    print('Rows, left to right:',list(PROFILES))


if __name__=='__main__':
    experiment(Path(sys.argv[sys.argv.index('--')+1]).resolve())
