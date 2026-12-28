"""Client for the Blender bridge add-on, plus a helper that launches Blender headless."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

ADDON = Path(__file__).resolve().parent.parent / "blender_addon" / "scene_director_bridge.py"
DEFAULT_PORT = int(os.environ.get("SCENE_DIRECTOR_PORT", "9876"))


class BridgeError(RuntimeError):
    pass


class BlenderBridge:
    def __init__(self, host: str = "127.0.0.1", port: int = DEFAULT_PORT, timeout: float = 600):
        self.host, self.port, self.timeout = host, port, timeout

    def call(self, cmd: str, **args):
        with socket.create_connection((self.host, self.port), timeout=self.timeout) as s:
            s.sendall(json.dumps({"cmd": cmd, "args": args}).encode() + b"\n")
            buf = bytearray()
            while not buf.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk:
                    break
                buf.extend(chunk)
        response = json.loads(buf)
        if not response.get("ok"):
            raise BridgeError(response.get("error", "unknown bridge error"))
        return response["result"]

    def wait_until_ready(self, seconds: float = 60) -> dict:
        deadline = time.monotonic() + seconds
        while True:
            try:
                return self.call("ping")
            except OSError:
                if time.monotonic() > deadline:
                    raise BridgeError(f"No Blender bridge on {self.host}:{self.port}")
                time.sleep(0.5)


def find_blender() -> str:
    candidates = [
        os.environ.get("BLENDER"),
        shutil.which("blender"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
        r"C:\Program Files\Blender Foundation\Blender\blender.exe",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    raise BridgeError("Blender not found. Install it or set BLENDER=/path/to/blender.")


def launch_headless(port: int = DEFAULT_PORT, log_path: Path | None = None) -> subprocess.Popen:
    env = {**os.environ, "SCENE_DIRECTOR_PORT": str(port)}
    log = open(log_path, "w") if log_path else subprocess.DEVNULL
    return subprocess.Popen(
        [find_blender(), "--background", "--factory-startup", "--python", str(ADDON)],
        env=env, stdout=log, stderr=subprocess.STDOUT,
    )
