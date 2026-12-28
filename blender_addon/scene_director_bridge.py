"""Scene Director Bridge: a tiny command server that runs inside Blender.

Install it as an add-on (Edit > Preferences > Add-ons > Install from Disk) or start
Blender with it directly:

    blender --python blender_addon/scene_director_bridge.py            # with UI
    blender --background --python blender_addon/scene_director_bridge.py  # headless

It listens on 127.0.0.1 only (port 9876 by default, or SCENE_DIRECTOR_PORT) and speaks
newline-delimited JSON: {"cmd": "...", "args": {...}} -> {"ok": true, "result": ...}.
Only processes on the same machine can reach it. To drive it from elsewhere, SSH in
(for example over Tailscale) and run the agent on this machine.
"""

bl_info = {
    "name": "Scene Director Bridge",
    "author": "Wolfe Agents",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "Runs in the background; see the system console",
    "description": "Lets the Scene Director agent build and render scenes over a local socket",
    "category": "System",
}

import base64
import contextlib
import io
import json
import math
import os
import queue
import socket
import tempfile
import threading
import traceback

import bpy
import mathutils

HOST = "127.0.0.1"
PORT = int(os.environ.get("SCENE_DIRECTOR_PORT", "9876"))

_requests: "queue.Queue[tuple[dict, dict, threading.Event]]" = queue.Queue()
_server_thread = None
_stop = threading.Event()
_python_namespace: dict = {}


# ---------------------------------------------------------------- commands


def _vec(v):
    return [round(x, 4) for x in v]


def cmd_ping(_args):
    return {"blender": bpy.app.version_string, "background": bpy.app.background}


def cmd_scene_info(_args):
    scene = bpy.context.scene
    objects = []
    for obj in scene.objects:
        entry = {
            "name": obj.name,
            "type": obj.type,
            "location": _vec(obj.location),
            "rotation_euler_deg": [round(math.degrees(a), 2) for a in obj.rotation_euler],
            "scale": _vec(obj.scale),
            "dimensions": _vec(obj.dimensions),
            "visible_in_render": not obj.hide_render,
        }
        if obj.parent:
            entry["parent"] = obj.parent.name
        if obj.type == "MESH" and obj.data:
            entry["vertices"] = len(obj.data.vertices)
            entry["materials"] = [m.name for m in obj.data.materials if m]
        elif obj.type == "LIGHT":
            entry["light"] = {
                "kind": obj.data.type,
                "energy": obj.data.energy,
                "color": _vec(obj.data.color),
            }
        elif obj.type == "CAMERA":
            entry["camera"] = {"lens_mm": obj.data.lens, "type": obj.data.type}
        objects.append(entry)
    world = scene.world
    return {
        "scene": scene.name,
        "active_camera": scene.camera.name if scene.camera else None,
        "render_engine": scene.render.engine,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "frame_range": [scene.frame_start, scene.frame_end],
        "world": world.name if world else None,
        "object_count": len(objects),
        "objects": objects,
    }


def cmd_run_python(args):
    """Run bpy code. Names defined persist between calls (a REPL for the agent)."""
    code = args["code"]
    if not _python_namespace:
        _python_namespace.update({"bpy": bpy, "mathutils": mathutils, "math": math,
                                  "__name__": "scene_director"})
    out = io.StringIO()
    error = None
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            exec(compile(code, "<scene_director>", "exec"), _python_namespace)
    except Exception:
        error = traceback.format_exc(limit=4)
    return {"stdout": out.getvalue()[-8000:], "error": error}


def _pick_engine(requested):
    """Return the first engine name Blender accepts (EEVEE's id changed across versions)."""
    wanted = {"eevee": ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"], "cycles": ["CYCLES"],
              "workbench": ["BLENDER_WORKBENCH"]}.get(requested.lower(), [requested])
    render = bpy.context.scene.render
    current = render.engine
    try:
        for engine in wanted:
            try:
                render.engine = engine
                return engine
            except TypeError:
                continue
    finally:
        render.engine = current
    raise RuntimeError(f"No render engine available for {requested!r}")


def cmd_render(args):
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("The scene has no active camera. Add one and set scene.camera first.")
    render = scene.render
    saved = (render.engine, render.resolution_x, render.resolution_y,
             render.resolution_percentage, render.filepath, render.image_settings.file_format)
    path = args.get("path") or os.path.join(tempfile.gettempdir(), "scene_director_render.png")
    engine = _pick_engine(args.get("engine", "eevee"))
    try:
        render.engine = engine
        render.resolution_x = int(args.get("width", 960))
        render.resolution_y = int(args.get("height", 540))
        render.resolution_percentage = 100
        render.image_settings.file_format = "PNG"
        render.filepath = path
        if engine == "CYCLES":
            scene.cycles.samples = int(args.get("samples", 32))
            scene.cycles.use_denoising = True
        elif engine.startswith("BLENDER_EEVEE"):
            with contextlib.suppress(Exception):
                scene.eevee.taa_render_samples = int(args.get("samples", 32))
        bpy.ops.render.render(write_still=True)
    finally:
        if not args.get("keep_settings"):
            (render.engine, render.resolution_x, render.resolution_y,
             render.resolution_percentage, render.filepath,
             render.image_settings.file_format) = saved
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    return {"path": path, "engine": engine, "png_base64": data}


def cmd_save(args):
    path = os.path.abspath(os.path.expanduser(args["path"]))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    return {"path": path}


def cmd_reset(_args):
    """Empty the scene: remove every object and orphaned datablock."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in (bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                       bpy.data.cameras, bpy.data.curves, bpy.data.images):
        for block in list(collection):
            if block.users == 0:
                collection.remove(block)
    _python_namespace.clear()
    return {"objects": len(bpy.context.scene.objects)}


COMMANDS = {
    "ping": cmd_ping,
    "scene_info": cmd_scene_info,
    "run_python": cmd_run_python,
    "render": cmd_render,
    "save": cmd_save,
    "reset": cmd_reset,
}


def _execute(request):
    try:
        fn = COMMANDS[request.get("cmd")]
    except KeyError:
        return {"ok": False, "error": f"unknown command {request.get('cmd')!r}"}
    try:
        return {"ok": True, "result": fn(request.get("args") or {})}
    except Exception:
        return {"ok": False, "error": traceback.format_exc(limit=4)}


# ------------------------------------------------------------------ server


def _read_line(conn):
    buf = bytearray()
    while not buf.endswith(b"\n"):
        chunk = conn.recv(65536)
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def _handle(conn, run):
    with conn:
        line = _read_line(conn)
        if not line.strip():
            return
        try:
            request = json.loads(line)
        except json.JSONDecodeError as e:
            response = {"ok": False, "error": f"bad JSON: {e}"}
        else:
            response = run(request)
        conn.sendall(json.dumps(response).encode() + b"\n")


def _listen():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen(4)
    srv.settimeout(0.5)
    print(f"[scene-director] bridge listening on {HOST}:{PORT}", flush=True)
    return srv


def _run_on_main_thread(request):
    """Called from the socket thread: hand the request to Blender's main thread."""
    holder: dict = {}
    done = threading.Event()
    _requests.put((request, holder, done))
    done.wait()
    return holder["response"]


def _socket_thread():
    srv = _listen()
    with srv:
        while not _stop.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            threading.Thread(target=_handle, args=(conn, _run_on_main_thread),
                             daemon=True).start()


def _drain_queue():
    """bpy.app.timers callback: bpy is only safe to touch on the main thread."""
    while True:
        try:
            request, holder, done = _requests.get_nowait()
        except queue.Empty:
            break
        holder["response"] = _execute(request)
        done.set()
    return None if _stop.is_set() else 0.05


def serve_blocking():
    """Headless mode: there is no UI event loop, so serve on the main thread."""
    srv = _listen()
    with srv:
        while not _stop.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            conn.settimeout(None)
            _handle(conn, _execute)


def register():
    global _server_thread
    if _server_thread and _server_thread.is_alive():
        return
    _stop.clear()
    _server_thread = threading.Thread(target=_socket_thread, daemon=True)
    _server_thread.start()
    bpy.app.timers.register(_drain_queue, persistent=True)


def unregister():
    _stop.set()
    if bpy.app.timers.is_registered(_drain_queue):
        bpy.app.timers.unregister(_drain_queue)


if __name__ == "__main__":
    if bpy.app.background:
        serve_blocking()
    else:
        register()
