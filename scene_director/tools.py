"""The tools Claude uses to direct a Blender scene, and the code that runs them."""

from __future__ import annotations

import json
from pathlib import Path

from .bridge import BlenderBridge, BridgeError

TOOLS = [
    {
        "name": "get_scene_info",
        "description": (
            "Read the current Blender scene: every object with its type, location, rotation "
            "(degrees), scale, dimensions, materials, plus lights, the active camera and the "
            "render settings. Call it before changing a scene you have not built yourself, and "
            "whenever you are unsure where things are."
        ),
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "run_blender_python",
        "description": (
            "Run Python inside Blender (bpy, mathutils and math are already imported). Use the "
            "bpy.data API (bpy.data.meshes.new, bpy.data.objects.new, node trees) in preference "
            "to bpy.ops, which depends on UI context. Variables you define persist between calls. "
            "Returns printed output and any traceback; print what you need to check. Units are "
            "meters, Z is up, and the camera looks down its local -Z axis."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python source to execute."},
                "purpose": {"type": "string", "description": "One line: what this step does."},
            },
            "required": ["code", "purpose"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_preview",
        "description": (
            "Render the scene from the active camera and look at the image. Use it after each "
            "major change to check composition, lighting and scale against the brief, then fix "
            "what is wrong. Previews are small and fast; the final render is larger."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "note": {"type": "string", "description": "What you expect or want to check."},
                "final": {"type": "boolean", "description": "True for the full-quality final frame."},
            },
            "required": ["note"],
            "additionalProperties": False,
        },
    },
    {
        "name": "finish",
        "description": (
            "Call once the scene meets the brief and the last preview confirmed it. Saves the "
            ".blend file and renders the final frame."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "A short title for the shot."},
                "directors_notes": {
                    "type": "string",
                    "description": "Markdown: the shot list, choices made (lens, light, palette) and why.",
                },
            },
            "required": ["title", "directors_notes"],
            "additionalProperties": False,
        },
    },
]

SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}


def validate(name: str, args) -> str | None:
    """Return an error message if args don't match the tool's schema (eager streaming
    can deliver truncated input), else None."""
    schema = SCHEMAS.get(name)
    if schema is None:
        return f"Unknown tool {name!r}"
    if not isinstance(args, dict):
        return "Tool input must be a JSON object"
    for key in schema.get("required", []):
        if key not in args:
            return f"Missing required field {key!r}"
    for key, value in args.items():
        prop = schema["properties"].get(key)
        if prop is None:
            return f"Unexpected field {key!r}"
        expected = {"string": str, "boolean": bool}[prop["type"]]
        if not isinstance(value, expected):
            return f"Field {key!r} must be a {prop['type']}"
    return None


class Toolbox:
    def __init__(self, bridge: BlenderBridge, run_dir: Path, preview_size=(960, 540),
                 final_size=(1920, 1080), engine: str = "eevee"):
        self.bridge = bridge
        self.run_dir = run_dir
        self.preview_size = preview_size
        self.final_size = final_size
        self.engine = engine
        self.render_count = 0
        self.finished: dict | None = None

    def run(self, name: str, args: dict) -> tuple[list | str, bool]:
        """Execute one tool call. Returns (tool_result content, is_error)."""
        try:
            return getattr(self, f"_{name}")(**args), False
        except BridgeError as e:
            return f"Blender error:\n{e}", True

    def _get_scene_info(self):
        return json.dumps(self.bridge.call("scene_info"), indent=1)

    def _run_blender_python(self, code: str, purpose: str):
        result = self.bridge.call("run_python", code=code)
        text = result["stdout"] or "(no output)"
        if result["error"]:
            return f"{text}\n\nTraceback:\n{result['error']}"
        return text

    def _render(self, final: bool, label: str):
        self.render_count += 1
        width, height = self.final_size if final else self.preview_size
        path = self.run_dir / f"{self.render_count:02d}_{label}.png"
        result = self.bridge.call(
            "render", path=str(path), width=width, height=height,
            engine=self.engine, samples=64 if final else 16,
        )
        return result, path

    def _render_preview(self, note: str, final: bool = False):
        result, path = self._render(final, "final" if final else "preview")
        return [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": result["png_base64"]}},
            {"type": "text", "text": f"Rendered with {result['engine']} to {path.name}. "
                                     f"Check it against: {note}"},
        ]

    def _finish(self, title: str, directors_notes: str):
        blend = self.bridge.call("save", path=str(self.run_dir / "scene.blend"))["path"]
        _, final = self._render(True, "final")
        (self.run_dir / "directors_notes.md").write_text(f"# {title}\n\n{directors_notes}\n")
        self.finished = {"title": title, "blend": blend, "final_render": str(final)}
        return f"Saved {blend} and the final render {final.name}. You're done."


