"""
Turntable preview of an exported .glb: 4 angles, one PNG per angle.

Run:
    blender -b -P render_preview.py -- --glb path/to/model.glb --outdir path/to/out --prefix popcorn_01
"""

import bpy
import math
import os
import sys
from mathutils import Vector

argv = sys.argv
argv = argv[argv.index("--") + 1:] if "--" in argv else []


def arg(name, default=None):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


GLB = arg("--glb")
OUTDIR = arg("--outdir", ".")
PREFIX = arg("--prefix", "model")
RES = int(arg("--res", "512"))
ZOOM = float(arg("--zoom", "2.4"))
ANGLES = [int(a) for a in arg("--views", "0,90,180,270").split(",")]

os.makedirs(OUTDIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

bpy.ops.import_scene.gltf(filepath=GLB)

meshes = [o for o in scene.objects if o.type == "MESH"]
if not meshes:
    raise SystemExit("no mesh in glb")

# bounds of everything imported
low = Vector((1e30, 1e30, 1e30))
high = Vector((-1e30, -1e30, -1e30))
for obj in meshes:
    for corner in obj.bound_box:
        world = obj.matrix_world @ Vector(corner)
        low = Vector((min(low.x, world.x), min(low.y, world.y), min(low.z, world.z)))
        high = Vector((max(high.x, world.x), max(high.y, world.y), max(high.z, world.z)))
center = (low + high) / 2
size = max((high - low).x, (high - low).y, (high - low).z)

# neutral studio: grey backdrop, key + fill + rim
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.05, 0.055, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

def add_light(kind, loc, energy, size=2.0):
    data = bpy.data.lights.new(f"L_{kind}", type=kind)
    data.energy = energy
    if kind == "AREA":
        data.size = size
    light = bpy.data.objects.new(f"L_{kind}", data)
    light.location = loc
    scene.collection.objects.link(light)
    direction = center - light.location
    light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return light

add_light("AREA", center + Vector((size * 1.6, -size * 1.8, size * 1.6)), 45, size * 2)
add_light("AREA", center + Vector((-size * 2.0, -size * 1.0, size * 0.6)), 18, size * 2)
add_light("AREA", center + Vector((0, size * 2.2, size * 1.2)), 30, size * 2)

cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 85
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = RES
scene.render.resolution_y = RES
scene.render.film_transparent = False
scene.view_settings.view_transform = "Filmic" if "Filmic" in [
    v.name for v in scene.view_settings.bl_rna.properties["view_transform"].enum_items
] else "Standard"

distance = size * ZOOM

for angle in ANGLES:
    rad = math.radians(angle)
    cam.location = center + Vector((math.sin(rad) * distance, -math.cos(rad) * distance, size * 0.35))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(OUTDIR, f"{PREFIX}_view{angle:03d}.png")
    bpy.ops.render.render(write_still=True)
    print(f"[render] {scene.render.filepath}")

print("[done]")
