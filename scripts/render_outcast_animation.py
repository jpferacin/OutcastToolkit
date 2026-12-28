# render_outcast_animation.py - execute with Blender Python, not .venv Python
import bpy
from mathutils import Vector
from pathlib import Path
import sys

ROOT = Path(r"C:\Repos\OutcastTools")
GLB = ROOT / "models" / "marion_walk_v9_2_refined10.glb"
OUT = ROOT / "renders" / "marion_walk_v9_2.mp4"
START, END, FPS = 0, 39, 25
RES_X, RES_Y = 1280, 720

if not GLB.is_file():
    raise FileNotFoundError(f"GLB introuvable : {GLB}")
OUT.parent.mkdir(parents=True, exist_ok=True)

# Start from a clean scene, then import model and animation.
# Keep a valid active object during glTF import (Blender 4.5 context workaround).
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add()
placeholder = bpy.context.object
placeholder.name = '_ImportContextPlaceholder'
bpy.ops.import_scene.gltf(filepath=str(GLB))
bpy.data.objects.remove(placeholder, do_unlink=True)
scene = bpy.context.scene
meshes = [o for o in scene.objects if o.type == 'MESH']
if not meshes:
    raise RuntimeError('Aucun maillage importe')
scene.frame_start, scene.frame_end = START, END
scene.render.fps = FPS

# Collect evaluated geometry at each frame, including armature deformation.
points = []
for frame in range(START, END + 1):
    scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    for obj in meshes:
        evaluated = obj.evaluated_get(dg)
        mesh = evaluated.to_mesh()
        try:
            world = evaluated.matrix_world
            points.extend(world @ v.co for v in mesh.vertices)
        finally:
            evaluated.to_mesh_clear()

lo = Vector((min(p[i] for p in points) for i in range(3)))
hi = Vector((max(p[i] for p in points) for i in range(3)))
center = (lo + hi) / 2
size = hi - lo
height = max(size.z, 0.1)

# Fixed orthographic camera covering the full animation.
cam_data = bpy.data.cameras.new('OutcastCamera')
cam = bpy.data.objects.new('OutcastCamera', cam_data)
scene.collection.objects.link(cam)
cam.location = center + Vector((0, -max(size.length, 1.0) * 2.5, height * 0.3))
cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam_data.type = 'ORTHO'
cam_data.ortho_scale = max(height * 2.3, size.x * 2.3 * RES_Y / RES_X, 0.5)  # extra margin for head and feet
scene.camera = cam

# Soft lighting.
world = bpy.data.worlds.new('OutcastWorld')
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
bg.inputs['Color'].default_value = (0.12, 0.14, 0.18, 1)
bg.inputs['Strength'].default_value = 0.8
for name, delta, power, scale in [
    ('Key', (0, -1.5, 1.5), 1200, 5),
    ('Fill', (1.5, -0.5, 0.6), 650, 4),
    ('Rim', (-1, 1.5, 1), 900, 3),
]:
    light_data = bpy.data.lights.new(name, 'AREA')
    light = bpy.data.objects.new(name, light_data)
    scene.collection.objects.link(light)
    light.location = center + Vector(delta) * max(height, 0.5)
    light.rotation_euler = (center - light.location).to_track_quat('-Z', 'Y').to_euler()
    light_data.energy = power
    light_data.shape = 'DISK'
    light_data.size = scale * max(height, 0.5)

scene.render.resolution_x = RES_X
scene.render.resolution_y = RES_Y
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.ffmpeg.audio_codec = 'NONE'
scene.render.filepath = str(OUT)
scene.frame_set(START)
print('Rendu MP4 vers :', OUT, flush=True)
bpy.ops.render.render(animation=True)
print('Termine :', OUT, flush=True)
