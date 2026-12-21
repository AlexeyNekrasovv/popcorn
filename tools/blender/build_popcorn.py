"""
Popcorn variant builder: metaball cluster -> voxel remesh -> displacement ->
decimated low-poly with UVs -> baked normal/AO/roughness -> glTF.

Run headless:
    blender -b -P build_popcorn.py -- --seed 1 --out ../public/models/popcorn_01

The shapes are built at game scale: the puff is ~0.35 units across, which is
what the three.js scene expects (the glass inner radius is 0.552).
"""

import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Matrix, Vector, noise as mnoise

# --------------------------------------------------------------------------
# args
# --------------------------------------------------------------------------

argv = sys.argv
argv = argv[argv.index("--") + 1:] if "--" in argv else []


def arg(name, default=None):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


SEED = int(arg("--seed", "1"))
OUT = arg("--out", "popcorn")
LOW_TARGET = int(arg("--tris", "14000"))
TEX_SIZE = int(arg("--tex", "1024"))
INPUT = arg("--input", None)

OUT_DIR = os.path.dirname(os.path.abspath(OUT))
BASE = os.path.basename(OUT)
os.makedirs(OUT_DIR, exist_ok=True)

random.seed(SEED)

# --------------------------------------------------------------------------
# scene reset
# --------------------------------------------------------------------------


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "NONE"
    return scene


scene = reset_scene()


def select_only(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


# --------------------------------------------------------------------------
# 1. high-poly source
#    --input takes an authored model (glb/obj/fbx) as the shape base instead
#    of generating petals. An artist-made silhouette beats anything assembled
#    from primitives; the pipeline then adds what such assets lack: smooth
#    shading, surface relief and a baked normal map.
# --------------------------------------------------------------------------

if INPUT:
    print(f"[popcorn] importing {INPUT}")
    bpy.ops.import_scene.gltf(filepath=INPUT)

    meshes = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    if not meshes:
        meshes = [o for o in scene.objects if o.type == "MESH"]
    if not meshes:
        raise SystemExit(f"no mesh found in {INPUT}")

    bpy.ops.object.select_all(action="DESELECT")
    for ob in meshes:
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")

    bpy.ops.object.join()
    popcorn = bpy.context.active_object
    popcorn.name = "PopcornHigh"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # normalise to the size the rest of the pipeline is tuned for
    dims = popcorn.dimensions
    f = 0.35 / max(dims.x, dims.y, dims.z)
    popcorn.data.transform(Matrix.Scale(f, 4))
    popcorn.data.update()

    for ob in list(scene.objects):
        if ob.type == "EMPTY":
            bpy.data.objects.remove(ob, do_unlink=True)

    print(f"[popcorn] imported mesh: {len(popcorn.data.polygons)} faces, "
          f"scaled x{f:.6f}")
else:
    parts = []

    def add_petal(direction, length, width, thick, dist):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0)
        ob = bpy.context.active_object
        ob.scale = (width, length, thick)
        ob.rotation_euler = direction.to_track_quat("Y", "Z").to_euler()
        ob.location = direction * dist
        parts.append(ob)
        return ob

    # core lump, so the middle is solid rather than hollow
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.062)
    core = bpy.context.active_object
    core.scale = (1.0, 0.95, 0.85)
    parts.append(core)

    petal_count = random.randint(5, 7)
    base_angle = random.uniform(0, math.tau)

    for i in range(petal_count):
        # petals fan around the equator, tilted up or down a little
        a = base_angle + (i / petal_count) * math.tau + random.uniform(-0.25, 0.25)
        tilt = random.uniform(-0.75, 0.75)
        direction = Vector(
            (
                math.cos(a) * math.cos(tilt),
                math.sin(tilt),
                math.sin(a) * math.cos(tilt),
            )
        ).normalized()

        add_petal(
            direction,
            length=random.uniform(0.085, 0.125),
            width=random.uniform(0.060, 0.082),
            thick=random.uniform(0.032, 0.048),
            dist=random.uniform(0.045, 0.070),
        )

    # small flaps tucked between the big petals — real popcorn has them
    for i in range(random.randint(2, 4)):
        a = random.uniform(0, math.tau)
        tilt = random.uniform(-0.9, 0.9)
        direction = Vector(
            (
                math.cos(a) * math.cos(tilt),
                math.sin(tilt),
                math.sin(a) * math.cos(tilt),
            )
        ).normalized()
        add_petal(
            direction,
            length=random.uniform(0.045, 0.060),
            width=random.uniform(0.032, 0.045),
            thick=random.uniform(0.022, 0.030),
            dist=random.uniform(0.075, 0.095),
        )

    bpy.ops.object.select_all(action="DESELECT")
    for ob in parts:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    popcorn = bpy.context.active_object
    popcorn.name = "PopcornHigh"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    print(f"[popcorn] petals joined: {len(popcorn.data.polygons)} faces")

# --------------------------------------------------------------------------
# 2. voxel remesh -> one clean, closed surface
# --------------------------------------------------------------------------

popcorn.data.remesh_voxel_size = 0.0022
popcorn.data.remesh_voxel_adaptivity = 0.0
bpy.ops.object.voxel_remesh()
print(f"[popcorn] after remesh: {len(popcorn.data.polygons)} faces")

# The small crumb lobes can end up as separate floating islands. Keep only
# the largest connected shell.
bpy.ops.mesh.separate(type="LOOSE")
parts = [o for o in bpy.context.selected_objects if o.type == "MESH"]
if len(parts) > 1:
    parts.sort(key=lambda o: len(o.data.vertices), reverse=True)
    main_part = parts[0]
    for extra in parts[1:]:
        bpy.data.objects.remove(extra, do_unlink=True)
    popcorn = main_part
    print(f"[popcorn] dropped {len(parts) - 1} disconnected island(s)")

# relax the voxel stair-stepping
smooth = popcorn.modifiers.new("Smooth", "SMOOTH")
smooth.factor = 0.6
smooth.iterations = 6
bpy.ops.object.modifier_apply(modifier=smooth.name)

# --------------------------------------------------------------------------
# 3. displacement: the big folds and the crispy crinkle
# --------------------------------------------------------------------------


def displace_clouds(obj, noise_scale, detail, strength, seed_offset=0):
    tex = bpy.data.textures.new(f"disp_{noise_scale}_{seed_offset}", type="CLOUDS")
    tex.noise_scale = noise_scale
    tex.noise_depth = detail
    tex.noise_basis = "BLENDER_ORIGINAL"

    mod = obj.modifiers.new("Displace", "DISPLACE")
    mod.texture = tex
    mod.strength = strength
    mod.mid_level = 0.5
    mod.texture_coords = "LOCAL"
    bpy.ops.object.modifier_apply(modifier=mod.name)


from mathutils import noise as mnoise


def displace_vertices(obj, fn):
    """Move every vertex along its normal by fn(co).

    Normals are snapshotted first: writing v.co inside the loop would
    otherwise leave later vertices using normals of an already-moved mesh.
    """
    me = obj.data
    normals = [v.normal.copy() for v in me.vertices]
    for v, n in zip(me.vertices, normals):
        v.co += n * fn(v.co.copy())
    me.update()


def clouds(co, scale, amp, offset):
    """Plain value-noise displacement. `scale` is the feature size in
    object units, `amp` the offset amplitude."""
    p = co * (1.0 / scale) + Vector((offset, offset * 1.7, offset * 0.6))
    return mnoise.noise(p) * amp


def cell_offset(co, cell_scale, crease_depth, bulge):
    """Voronoi F2-F1: zero on the border between two cells. Carve there,
    bulge in the middle — that is the puffed-starch look, and the creases
    are real geometry, not painted detail."""
    p = co / cell_scale
    dist, _pts = mnoise.voronoi(p, distance_metric="DISTANCE")
    edge = dist[1] - dist[0]
    crease = max(0.0, 1.0 - edge / 0.42)  # 1 on the border, 0 inside a cell
    return bulge * (1.0 - crease) - crease_depth * crease


select_only(popcorn)

# The petals already carry the macro form. Micro-relief has to stay light:
# heavy displacement on top of them is what turned the previous version
# into crinkled foil with no readable lobes.
displace_vertices(popcorn, lambda co: clouds(co, 0.13, 0.0075, 3.1))   # soft unevenness
displace_vertices(popcorn, lambda co: cell_offset(co, 0.055, 0.0045, 0.0))  # fine creases
displace_vertices(popcorn, lambda co: clouds(co, 0.022, 0.0016, 8.4))  # grain

popcorn.data.update()
print(f"[popcorn] high-poly done: {len(popcorn.data.polygons)} faces")

# --------------------------------------------------------------------------
# 4. low-poly: decimate, then UV
# --------------------------------------------------------------------------

low = popcorn.copy()
low.data = popcorn.data.copy()
low.name = "PopcornLow"
scene.collection.objects.link(low)

select_only(low)
tris_before = len(low.data.polygons)
dec = low.modifiers.new("Decimate", "DECIMATE")
dec.decimate_type = "COLLAPSE"
dec.ratio = min(1.0, LOW_TARGET / max(1, tris_before))
bpy.ops.object.modifier_apply(modifier=dec.name)

# triangulate first, THEN decimate: collapse works on faces, so decimating
# quads and triangulating afterwards doubles the triangle count
tri = low.modifiers.new("Triangulate", "TRIANGULATE")
bpy.ops.object.modifier_apply(modifier=tri.name)

tris_now = len(low.data.polygons)
if tris_now > LOW_TARGET:
    dec2 = low.modifiers.new("Decimate2", "DECIMATE")
    dec2.decimate_type = "COLLAPSE"
    dec2.ratio = LOW_TARGET / tris_now
    bpy.ops.object.modifier_apply(modifier=dec2.name)

print(f"[popcorn] low-poly: {len(low.data.polygons)} triangles")

# UV: sphere projection gives ONE island for a blobby closed mesh. Smart UV
# Project is wrong here — its angle threshold splits a crumpled surface into
# an island per triangle, and then every island bakes a single flat colour.
select_only(low)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.sphere_project(direction="ALIGN_TO_OBJECT", align="POLAR_ZY")
bpy.ops.uv.pack_islands(margin=0.01)
bpy.ops.object.mode_set(mode="OBJECT")

uv_layer = low.data.uv_layers.active
print(f"[popcorn] uv islands packed, uv layer: {uv_layer.name if uv_layer else 'NONE'}")

# smooth shading, no autosmooth: the baked normal map carries the detail
for poly in low.data.polygons:
    poly.use_smooth = True

smooth_count = sum(1 for p in low.data.polygons if p.use_smooth)
print(f"[popcorn] smooth-shaded faces: {smooth_count}/{len(low.data.polygons)}")

# Both meshes must be transformed by the SAME matrix, otherwise the low-poly
# no longer sits exactly on the high-poly and the bake smears.
from mathutils import Matrix

bb = [popcorn.matrix_world @ Vector(c) for c in popcorn.bound_box]
center = sum(bb, Vector()) / 8.0
factor = 0.35 / max(popcorn.dimensions)

M = Matrix.Scale(factor, 4) @ Matrix.Translation(-center)
for obj in (popcorn, low):
    obj.data.transform(M)
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    obj.data.update()

# --------------------------------------------------------------------------
# 5. bake normal / AO / roughness
# --------------------------------------------------------------------------

img_normal = bpy.data.images.new(f"{BASE}_normal", TEX_SIZE, TEX_SIZE, alpha=False)
img_normal.colorspace_settings.name = "Non-Color"

img_ao = bpy.data.images.new(f"{BASE}_ao", TEX_SIZE, TEX_SIZE, alpha=False)
img_ao.colorspace_settings.name = "Non-Color"

mat = bpy.data.materials.new(f"{BASE}_mat")
mat.use_nodes = True
nodes = mat.node_tree.nodes
links = mat.node_tree.links
nodes.clear()

out_node = nodes.new("ShaderNodeOutputMaterial")
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
tex_node = nodes.new("ShaderNodeTexImage")
tex_node.name = "BakeTarget"
uv_node = nodes.new("ShaderNodeUVMap")
links.new(uv_node.outputs["UV"], tex_node.inputs["Vector"])
links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

low.data.materials.clear()
low.data.materials.append(mat)

# bake settings
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 8
scene.cycles.use_denoising = False
scene.render.bake.margin = 8
scene.render.bake.use_clear = True

bake = scene.render.bake


def do_bake(bake_type, image, **kwargs):
    tex_node.image = image
    nodes.active = tex_node
    # selected-to-active needs BOTH objects selected, low-poly active
    bpy.ops.object.select_all(action="DESELECT")
    low.select_set(True)
    popcorn.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.bake(type=bake_type, **kwargs)
    image.filepath_raw = os.path.join(OUT_DIR, f"{BASE}_{bake_type.lower()}.png")
    image.file_format = "PNG"
    image.save()
    print(f"[bake] {bake_type} -> {image.filepath_raw}")


# cycles needs the high-poly visible as the source
popcorn.hide_render = False

do_bake("NORMAL", img_normal, normal_space="TANGENT", use_selected_to_active=True)
try:
    do_bake("AO", img_ao, use_selected_to_active=True)
except Exception as exc:  # AO from selected-to-active is version dependent
    print(f"[bake] AO from high-poly failed ({exc}); baking self-occlusion instead")
    popcorn.hide_render = True
    do_bake("AO", img_ao, use_selected_to_active=False)
    popcorn.hide_render = False

# --------------------------------------------------------------------------
# 6. material + export
# --------------------------------------------------------------------------

nodes.clear()
out_node = nodes.new("ShaderNodeOutputMaterial")
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
uv_node = nodes.new("ShaderNodeUVMap")
nrm_tex = nodes.new("ShaderNodeTexImage")
nrm_tex.image = img_normal
nrm_tex.image.colorspace_settings.name = "Non-Color"
nrm_map = nodes.new("ShaderNodeNormalMap")
links.new(uv_node.outputs["UV"], nrm_tex.inputs["Vector"])
links.new(nrm_tex.outputs["Color"], nrm_map.inputs["Color"])
links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])
links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

bsdf.inputs["Base Color"].default_value = (0.96, 0.92, 0.83, 1.0)
bsdf.inputs["Roughness"].default_value = 0.82

# export only the low-poly
bpy.context.view_layer.objects.active = low
select_only(low)
gltf_path = os.path.join(OUT_DIR, f"{BASE}.glb")
bpy.ops.export_scene.gltf(
    filepath=gltf_path,
    export_format="GLB",
    use_selection=True,
    export_apply=True,
    export_tangents=True,
    export_normals=True,
    export_texcoords=True,
    export_materials="EXPORT",
)
print(f"[export] {gltf_path}")
print("[done]")
