"""Command line: scene-director "a brief" [--headless] [--keep-scene] ..."""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

from .agent import SceneDirector
from .bridge import DEFAULT_PORT, BlenderBridge, BridgeError, launch_headless
from .tools import Toolbox


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "shot"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="scene-director",
                                description="Claude directs a Blender scene from a brief.")
    p.add_argument("brief", nargs="?", help="The creative brief (or use --brief-file).")
    p.add_argument("--brief-file", type=Path)
    p.add_argument("--headless", action="store_true",
                   help="Start Blender in the background instead of using an open Blender.")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--keep-scene", action="store_true",
                   help="Build on the current scene instead of starting empty.")
    p.add_argument("--engine", default="eevee", choices=["eevee", "cycles", "workbench"])
    p.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--max-turns", type=int, default=40)
    p.add_argument("--model", default=None, help="Claude model id (default: SCENE_DIRECTOR_MODEL env or claude-opus-5-6).")
    p.add_argument("--out", type=Path, default=Path("runs"))
    args = p.parse_args(argv)

    brief = args.brief_file.read_text() if args.brief_file else args.brief
    if not brief:
        p.error("give a brief, e.g. scene-director \"a lighthouse at dusk in a storm\"")

    run_dir = args.out / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{_slug(brief)}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "brief.md").write_text(brief + "\n")

    blender = None
    if args.headless:
        blender = launch_headless(args.port, log_path=run_dir / "blender.log")
    bridge = BlenderBridge(port=args.port)
    try:
        info = bridge.wait_until_ready(90 if args.headless else 3)
    except BridgeError as e:
        print(f"{e}\nOpen Blender with the bridge add-on enabled, or pass --headless.",
              file=sys.stderr)
        return 2
    print(f"Blender {info['blender']} connected. Output: {run_dir}\n")

    try:
        if not args.keep_scene:
            bridge.call("reset")
        toolbox = Toolbox(bridge, run_dir.resolve(), engine=args.engine)
        result = SceneDirector(toolbox, effort=args.effort, max_turns=args.max_turns, **({"model": args.model} if args.model else {})).run(brief)
    finally:
        if blender:
            blender.terminate()

    print(f"\n\n{result['status'].upper()}")
    for key, value in result.items():
        if key != "status" and value:
            print(f"  {key}: {value}")
    return 0 if result["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
