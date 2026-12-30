"""Bake the downloaded Mint CC0 meshes once. Run via Blender 4.3, never at game startup."""

import bpy
import sys
from mathutils import Vector, Matrix
from math import radians, pi
from bpy_extras.object_utils import world_to_camera_view
from pathlib import Path

assets, output, *jobs = sys.argv[sys.argv.index("--") + 1 :]
base, out = Path(assets).resolve(), Path(output).resolve()
out.mkdir(parents=True, exist_ok=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.sample_clamp_indirect = 2.0
scene.cycles.sample_clamp_direct = 4.0
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 3
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.world.use_nodes = True
nodes = scene.world.node_tree.nodes
links = scene.world.node_tree.links
env = nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(str(base / "cloud.hdr"))
links.new(env.outputs[0], nodes["Background"].inputs[0])
nodes["Background"].inputs[1].default_value = 0.38


def light(location, color, power, size):
    bpy.ops.object.light_add(type="AREA", location=location)
    obj = bpy.context.object
    obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
    obj.data.color = color
    obj.data.energy = power
    obj.data.shape = "DISK"
    obj.data.size = size


def bake(name, mode, filename):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(base / (name + ".glb")))
    mesh = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    mesh.rotation_euler.z += radians(-34 if name == "m0" else 0)
    bpy.context.view_layer.update()
    pts = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    mid = Vector([(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)])
    mesh.location -= mid
    bpy.context.view_layer.update()
    for slot in mesh.material_slots:
        material = slot.material
        shader = material.node_tree.nodes.get("Principled BSDF")
        if not shader:
            continue
        for key, level in [("Metallic", 0.48), ("Roughness", 0.29)]:
            pin = shader.inputs[key]
            for link in list(pin.links):
                material.node_tree.links.remove(link)
            pin.default_value = level
    flight = mode in ("up", "down", "carrier")
    scene.cycles.samples = 16 if flight else (96 if mode == "main" else 52)
    if flight:
        scene.render.resolution_x, scene.render.resolution_y = (840, 600) if mode == "carrier" else (360, 360)
        location = (0, 0.001 if mode == "up" else -0.001, 5)
        if mode == "up":
            mesh.rotation_euler.z += pi
        roll = 0
        light((-2, -1, 4), (0.86, 0.95, 1), 345, 3)
        light((2, 1, 1), (0.15, 0.72, 1) if mode == "up" else (1, 0.08, 0.03), 380, 1.6)
        light((-3, 3, 0.5), (1, 0.58, 0.23) if mode == "up" else (1, 0.1, 0.03), 360, 1.5)
    else:
        scene.render.resolution_x, scene.render.resolution_y = (1250, 810) if mode != "test" else (720, 480)
        location, roll = {
            "test": ((2.35, -2.65, 1.54), -17),
            "main": ((2.35, -2.40, 1.35), -5),
            "rear": ((3.2, 1.95, 1.46), -4),
            "bay": ((2.88, -1.85, 2.24), -8),
            "side": ((3.35, -1.15, 1.62), -13),
        }[mode]
        light((-2.3, 1.7, 1.45), (1, 0.47, 0.20), 410, 1.25)
        light((1.7, -1.35, 3.9), (0.64, 0.8, 1), 106, 2.5)
        light((-2, -0.5, -1.1), (0.13, 0.45, 1), 145, 1)
        light((0.05, 2.8, 1.55), (1, 0.83, 0.70), 118, 1.5)
    bpy.ops.object.camera_add(location=location)
    cam = scene.camera = bpy.context.object
    orient = (-cam.location).to_track_quat("-Z", "Y").to_matrix() @ Matrix.Rotation(radians(roll), 3, "Z")
    cam.rotation_euler = orient.to_euler()
    cam.data.type = "ORTHO" if flight else "PERSP"
    cam.data.ortho_scale = 2.15
    cam.data.lens = 58
    aspect = scene.render.resolution_y / scene.render.resolution_x
    bpy.context.view_layer.update()
    projected = [world_to_camera_view(scene, cam, mesh.matrix_world @ v.co) for v in mesh.data.vertices]
    x0, x1 = min(p.x for p in projected), max(p.x for p in projected)
    y0, y1 = min(p.y for p in projected), max(p.y for p in projected)
    scale = 0.935 / max(x1 - x0, y1 - y0)
    if flight:
        cam.data.ortho_scale /= scale
    else:
        cam.data.lens *= scale
    cam.data.shift_x = ((x1 + x0) * 0.5 - 0.5) * scale
    cam.data.shift_y = ((y1 + y0) * 0.5 - 0.5) * scale * aspect
    scene.render.filepath = str(out / (filename + ".png"))
    bpy.ops.render.render(write_still=True)


for job in jobs:
    bake(*job.split(":"))
