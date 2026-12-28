"""The Scene Director agent loop: Claude plans a shot, builds it in Blender, renders,
looks at the render, and revises until the frame matches the brief."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import anthropic

from .tools import TOOLS, Toolbox, validate

MODEL = os.environ.get("SCENE_DIRECTOR_MODEL", "claude-opus-5-6")
BETAS = ["server-side-fallback-2026-07-01"]

SYSTEM_PROMPT = """\
You are Scene Director, a cinematographer and 3D artist who works in Blender through tools.
You receive a creative brief and deliver one finished frame: a lit, composed shot that a
director would sign off on.

How you work:
1. Read the brief and decide the shot before you build: subject, framing (wide, medium,
   close), lens in mm, camera height and angle, key/fill/rim lighting, palette and mood.
   State this plan in two or three sentences.
2. Build the scene with run_blender_python in a few coherent steps (set, subject, materials,
   lights, camera, world). Model with primitives, modifiers and geometry you construct in
   code; there are no external assets. Give every object a clear name.
3. Render a preview and look at it critically, the way a director reviews a frame: is the
   subject readable, is the horizon level, is anything clipped or floating, is exposure
   right, does the light have direction, does the image say what the brief asks for?
4. Fix the biggest problem, render again, and repeat. Most shots need two to four previews.
   Stop when another pass would not clearly improve the frame.
5. Call finish with a title and director's notes covering the shot list and the reasons
   behind your lens, lighting and palette choices.

Blender notes: Z is up, units are meters. Prefer bpy.data over bpy.ops. Use the Principled
BSDF for materials. Point the camera with a Track To constraint on an empty or by computing
rotation from a direction vector. Use AgX view transform defaults. If code fails, read the
traceback and fix it rather than starting over.
"""


def _log(text: str, style: str = "") -> None:
    codes = {"dim": "\033[2m", "bold": "\033[1m", "cyan": "\033[36m", "red": "\033[31m"}
    if sys.stdout.isatty() and style:
        text = f"{codes[style]}{text}\033[0m"
    print(text, end="", flush=True)


def _strip_images(content):
    """For the transcript file: replace base64 image data with a placeholder."""
    if isinstance(content, list):
        return [_strip_images(c) for c in content]
    if isinstance(content, dict):
        if content.get("type") == "image":
            return {"type": "image", "source": "(omitted)"}
        return {k: _strip_images(v) for k, v in content.items()}
    return content


class SceneDirector:
    def __init__(self, toolbox: Toolbox, *, effort: str = "high", max_turns: int = 40,
                 model: str = MODEL, client: anthropic.Anthropic | None = None):
        self.model = model
        self.client = client or anthropic.Anthropic()
        self.toolbox = toolbox
        self.effort = effort
        self.max_turns = max_turns
        self.messages: list[dict] = []

    def _request(self):
        """One streamed model turn. Prints text and thinking summaries as they arrive."""
        with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=64000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=self.messages,
            thinking={"type": "adaptive", "display": "summarized"},
            output_config={"effort": self.effort},
            cache_control={"type": "ephemeral"},
            betas=BETAS,
            fallbacks="default",
        ) as stream:
            current = None
            for event in stream:
                if event.type == "content_block_start":
                    current = event.content_block.type
                    if current == "tool_use":
                        _log(f"\n→ {event.content_block.name}\n", "cyan")
                    elif current == "thinking":
                        _log("\n", "dim")
                elif event.type == "content_block_delta":
                    if event.delta.type == "text_delta":
                        _log(event.delta.text)
                    elif event.delta.type == "thinking_delta":
                        _log(event.delta.thinking, "dim")
            return stream.get_final_message()

    def _turn_with_retry(self, attempts: int = 3):
        for attempt in range(attempts):
            try:
                return self._request()
            except ValueError as e:  # unparseable streamed tool JSON; there is no block to answer
                _log(f"\n[stream JSON error, retrying: {e}]\n", "red")
                if attempt == attempts - 1:
                    raise

    def run(self, brief: str) -> dict:
        self.messages = [{"role": "user", "content": f"Brief:\n{brief}"}]
        for _ in range(self.max_turns):
            response = self._turn_with_retry()
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "refusal":
                details = response.stop_details
                return {"status": "refused",
                        "detail": getattr(details, "explanation", None) if details else None}
            if response.stop_reason == "pause_turn":
                continue

            tool_calls = [b for b in response.content if b.type == "tool_use"]
            if not tool_calls:
                if self.toolbox.finished:
                    break
                self.messages.append({"role": "user", "content":
                    "Keep going: render, review and refine, then call finish."})
                continue

            results = []
            for call in tool_calls:
                error = validate(call.name, call.input)
                if response.stop_reason == "max_tokens":
                    error = "Your output hit max_tokens and this call was cut off. Send it again in smaller pieces."
                if error:
                    results.append({"type": "tool_result", "tool_use_id": call.id, "is_error": True,
                                    "content": json.dumps({"INVALID_INPUT": error})})
                    continue
                if call.name == "run_blender_python":
                    _log(f"  {call.input['purpose']}\n", "dim")
                content, is_error = self.toolbox.run(call.name, call.input)
                if is_error:
                    _log(f"  {str(content).splitlines()[-1]}\n", "red")
                results.append({"type": "tool_result", "tool_use_id": call.id,
                                "content": content, "is_error": is_error})
            self.messages.append({"role": "user", "content": results})
            if self.toolbox.finished:
                # Let Claude close out in one short message, then stop.
                response = self._turn_with_retry()
                self.messages.append({"role": "assistant", "content": response.content})
                break

        self._save_transcript()
        if self.toolbox.finished:
            return {"status": "done", **self.toolbox.finished}
        return {"status": "incomplete", "detail": f"stopped after {self.max_turns} turns"}

    def _save_transcript(self) -> None:
        def dump(content):
            if isinstance(content, str):
                return content
            return [c if isinstance(c, dict) else c.model_dump(exclude_none=True) for c in content]

        transcript = [{"role": m["role"], "content": _strip_images(dump(m["content"]))}
                      for m in self.messages]
        path: Path = self.toolbox.run_dir / "transcript.json"
        path.write_text(json.dumps(transcript, indent=1, default=str))
