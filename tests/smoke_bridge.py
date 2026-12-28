"""Drive every tool against a real headless Blender, no API calls. Run: python tests/smoke_bridge.py"""
import sys, tempfile, time
from pathlib import Path
from scene_director.bridge import BlenderBridge, launch_headless
from scene_director.tools import Toolbox, validate

PORT = 9877
out = Path(tempfile.mkdtemp(prefix="sd-smoke-"))
proc = launch_headless(PORT, out / "blender.log")
try:
    bridge = BlenderBridge(port=PORT)
    print("ping", bridge.wait_until_ready(90))
    bridge.call("reset")
    tb = Toolbox(bridge, out, preview_size=(320, 180), final_size=(640, 360))
    code = '''
mesh = bpy.data.meshes.new("Ground"); import bmesh
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=10); bm.to_mesh(mesh)
bpy.context.scene.collection.objects.link(bpy.data.objects.new("Ground", mesh))
cube_mesh = bpy.data.meshes.new("Hero"); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bm.to_mesh(cube_mesh)
hero = bpy.data.objects.new("Hero", cube_mesh); hero.location = (0, 0, 0.5)
bpy.context.scene.collection.objects.link(hero)
sun = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN")); sun.rotation_euler = (0.8, 0.2, 0.6)
bpy.context.scene.collection.objects.link(sun)
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera")); cam.location = (5, -5, 3)
d = mathutils.Vector((0, 0, 0.5)) - cam.location
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
bpy.context.scene.collection.objects.link(cam); bpy.context.scene.camera = cam
print("built", len(bpy.context.scene.objects))
'''
    assert validate("run_blender_python", {"code": code, "purpose": "x"}) is None
    assert validate("run_blender_python", {"code": code}) is not None
    print(tb.run("run_blender_python", {"code": code, "purpose": "test"}))
    print(tb.run("run_blender_python", {"code": "1/0", "purpose": "error path"})[0][-40:])
    print(tb.run("get_scene_info", {})[0][:200])
    for engine in ("eevee", "cycles"):
        tb.engine = engine
        t = time.time(); content, err = tb.run("render_preview", {"note": "test"})
        assert not err, content
        print(engine, content[1]["text"], f"{time.time()-t:.1f}s", len(content[0]["source"]["data"]))
    print(tb.run("finish", {"title": "Smoke", "directors_notes": "ok"}))
    print("files:", sorted(p.name for p in out.iterdir()))
finally:
    proc.terminate()
