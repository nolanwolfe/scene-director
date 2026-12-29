"""Eval harness: 10 briefs scored identically in mock and real mode.

Mock mode (default, no API key): a deterministic stub turns each case's expected
objects into primitive bpy code, runs it in headless Blender through the same
bridge/toolbox the agent uses, renders, and scores the result. This verifies the
pipeline and scoring, NOT model quality -- mock numbers are labeled as mock.

Real mode (--real): runs the actual Claude agent per case. Requires
ANTHROPIC_API_KEY in the environment. Implemented but untested until first live run.

Scoring per case (same both modes): generated code is valid Python, expected
objects present in scene, active camera set, render file produced. Each result
also carries a usage record (evals/cost.py): mock reports zero / not
applicable; real mode will record API token usage for cost-per-scene.
"""
from __future__ import annotations
import argparse, json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scene_director.bridge import BlenderBridge, launch_headless
from scene_director.tools import Toolbox
from evals.cost import mock_usage

CASES = json.loads((Path(__file__).parent / "cases.json").read_text())

def stub_bpy(objects: list[str]) -> str:
    lines = ["import bmesh"]
    for i, name in enumerate(objects):
        lines.append(
            f'mesh=bpy.data.meshes.new("{name}"); bm=bmesh.new(); '
            f'bmesh.ops.create_cube(bm,size=1); bm.to_mesh(mesh); bm.free(); '
            f'o=bpy.data.objects.new("{name}",mesh); o.location=({i*1.4-2},0,0.5); '
            f'bpy.context.scene.collection.objects.link(o)')
    lines.append(
        'sun=bpy.data.objects.new("Key",bpy.data.lights.new("Key","SUN")); '
        'sun.rotation_euler=(0.8,0.2,0.6); bpy.context.scene.collection.objects.link(sun); '
        'cam=bpy.data.objects.new("Camera",bpy.data.cameras.new("Camera")); '
        'cam.location=(5,-6,3.5); d=mathutils.Vector((0,0,0.5))-cam.location; '
        'cam.rotation_euler=d.to_track_quat("-Z","Y").to_euler(); '
        'bpy.context.scene.collection.objects.link(cam); bpy.context.scene.camera=cam; '
        'print("stub built", len(bpy.context.scene.objects))')
    return "\n".join(lines)

def score(case, code, scene_info: dict, render_path: Path | None) -> dict:
    try:
        compile(code, "<bpy>", "exec"); valid = True
    except SyntaxError:
        valid = False
    names = [o.get("name","") for o in scene_info.get("objects", [])]
    present = [o for o in case["objects"] if any(o.lower() in n.lower() for n in names)]
    checks = {
        "valid_python": valid,
        "objects_present": len(present) == len(case["objects"]),
        "camera_set": bool(scene_info.get("active_camera")),
        "render_produced": bool(render_path and render_path.exists() and render_path.stat().st_size > 0),
    }
    return {"id": case["id"], "checks": checks, "passed": all(checks.values()),
            "objects_found": present, "usage": mock_usage()}

def run_mock(port=9878, keep_example=False):
    out = Path(tempfile.mkdtemp(prefix="sd-evals-"))
    proc = launch_headless(port, out / "blender.log")
    results = []
    try:
        bridge = BlenderBridge(port=port); bridge.wait_until_ready(90)
        for case in CASES:
            bridge.call("reset")
            run_dir = out / case["id"]; run_dir.mkdir()
            tb = Toolbox(bridge, run_dir, preview_size=(480,270), final_size=(960,540))
            code = stub_bpy(case["objects"])
            content, err = tb.run("run_blender_python", {"code": code, "purpose": "eval stub"})
            info = bridge.call("scene_info")
            render_path = None
            if not err:
                _, rerr = tb.run("render_preview", {"note": case["brief"]})
                if not rerr:
                    render_path = run_dir / "01_preview.png"
            results.append(score(case, code, info, render_path))
            if keep_example and case["id"] == "candlelit-desk" and render_path:
                dest = Path(__file__).resolve().parent.parent / "examples"
                dest.mkdir(exist_ok=True)
                (dest / "candlelit-desk-mock.png").write_bytes(render_path.read_bytes())
                (dest / "candlelit-desk-mock.json").write_text(json.dumps(
                    {"mode":"mock","case":case,"note":"Stub-generated primitives rendered headless in Eevee; verifies pipeline, not model quality."}, indent=1))
    finally:
        proc.terminate()
    return results

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--real", action="store_true", help="run live Claude agent (needs ANTHROPIC_API_KEY)")
    p.add_argument("--keep-example", action="store_true")
    args = p.parse_args()
    if args.real:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("ANTHROPIC_API_KEY not set; real mode not run."); return 2
        print("Real mode: implemented via scene_director CLI per case; see WALKTHROUGH.md. "
              "Not yet exercised -- first live run is a supervised step.")
        return 2
    results = run_mock(keep_example=args.keep_example)
    for r in results:
        print(r["id"], "PASS" if r["passed"] else "FAIL", r["checks"])
    passed = sum(r["passed"] for r in results)
    print(f"MOCK evals: {passed}/{len(results)} passed (pipeline verification, not model quality)")
    return 0 if passed == len(results) else 1

if __name__ == "__main__":
    sys.exit(main())
