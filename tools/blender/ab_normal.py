"""
A/B render of a .glb: one frame with the baked normal map, one without.

If the two images are nearly identical the bake is not reaching the material,
whatever the file structure claims.

Run:
    blender -b -P ab_normal.py -- --glb model.glb --outdir out --prefix m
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
ZOOM = float(arg("--zoom", "1.7"))
os.makedirs(OUTDIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=GLB)

meshes = [o for o in scene.objects if o.type == "MESH"]
low = Vector((1e30,) * 3)
high = Vector((-1e30,) * 3)
for obj in meshes:
    for corner in obj.bound_box:
        w = obj.matrix_world @ Vector(corner)
        low = Vector((min(low[i], w[i]) for i in range(3)))
        high = Vector((max(high[i], w[i]) for i in range(3)))
center = (low + high) / 2
size = max((high - low)[:])

world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.05, 0.055, 1)


def add_light(loc, energy, size_l):
    data = bpy.data.lights.new("L", type="AREA")
    data.energy = energy
    data.size = size_l
    obj = bpy.data.objects.new("L", data)
    obj.location = loc
    scene.collection.objects.link(obj)
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()


add_light(center + Vector((size * 0.6, -size * 1.4, size * 1.4)), 40, size * 2)
add_light(center + Vector((-size * 1.8, -size * 0.8, size * 0.4)), 12, size * 2)

cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 85
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam.location = center + Vector((0, -size * ZOOM, size * 0.25))
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()

scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = RES
scene.render.resolution_y = RES

# locate the normal-map link in the imported material
mat = meshes[0].data.materials[0]
nt = mat.node_tree
normal_link = None
normal_map_node = None
for link in nt.links:
    if link.to_socket.name == "Normal":
        normal_link = link
        normal_map_node = link.from_node
        break

print(f"[ab] normal map node: {normal_map_node.name if normal_map_node else 'NONE'}")

scene.render.filepath = os.path.join(OUTDIR, f"{PREFIX}_with_normal.png")
bpy.ops.render.render(write_still=True)

if normal_link:
    nt.links.remove(normal_link)
    scene.render.filepath = os.path.join(OUTDIR, f"{PREFIX}_no_normal.png")
    bpy.ops.render.render(write_still=True)
    print("[ab] rendered with and without normal map")
else:
    print("[ab] FAIL: material has no normal input connected")

print("[done]")
