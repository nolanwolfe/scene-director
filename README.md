# Scene Director

**A Claude agent that directs Blender — and critiques its own frames.** Give it a creative
brief; it plans the shot like a cinematographer, builds the set, lights and camera in
Blender, renders a preview, *looks at the frame*, and revises until the image matches the
brief. The differentiator is that vision loop: code that runs without errors can still
produce a bad picture, so Claude judges the rendered image — composition, lighting, missing
objects — and fixes what it sees, iteration by iteration. Then it saves the `.blend`,
renders the final frame and writes director's notes explaining its choices.

## Before / after: the critique loop

> **Live run pending Dec 29, 2026.** This section will show iteration 1 vs. the final
> frame from the first supervised live run, with Claude's own critique quoted between
> them. No live images exist yet, so nothing is shown here rather than faking it; the
> only render in this repo today is the labeled mock example
> (`examples/candlelit-desk-mock.png`, stub primitives). See Status below.

```
scene-director "A lone lighthouse on a basalt cliff at blue hour, storm rolling in, warm
lamp the only saturated color. Low angle, wide lens, the lighthouse on the right third."
```

Built by [Wolfe Agents](https://wolfeagents.com) on the Claude API (Claude Opus 5.6 by default; configurable).

## How it works

```
 brief ──▶ Claude Opus 5.6 ──tool calls──▶ Python agent loop ──JSON/socket──▶ Blender add-on
              ▲                                   │                              (bpy, main thread)
              └──── renders (images) + stdout ◀───┘
```

The loop is plan → build → render → critique → fix:

| Tool | What it does |
|---|---|
| `get_scene_info` | Structured read of every object, light, camera and render setting |
| `run_blender_python` | Runs `bpy` code inside Blender; variables persist between calls like a REPL |
| `render_preview` | Renders from the active camera and returns the **image** to Claude |
| `finish` | Saves `scene.blend`, renders the final frame, writes `directors_notes.md` |

Design choices worth noting:

- **Vision closes the loop.** Code that runs without errors can still produce a bad
  frame: a floating object, a crooked horizon, light that blows out. Rendered previews go back to
  Claude as image blocks so it judges the *picture*, not just the code.
- **One general tool beats fifty narrow ones.** Instead of `add_cube`/`set_light_color`
  wrappers, Claude writes `bpy` directly, which covers the whole API (geometry nodes, modifiers,
  shader graphs). Narrow tools exist only where structure helps: scene reads, renders, finishing.
- **Main-thread safety.** `bpy` isn't thread-safe. The add-on's socket thread queues
  requests, and a `bpy.app.timers` callback runs them on Blender's main thread. In
  `--background` mode, with no event loop, it serves on the main thread directly.
- **Streaming with eager tool input.** Long `bpy` scripts stream as they're written. Because
  eager streaming skips server-side validation, every tool input is validated against its schema
  before it runs, and turns cut off by `max_tokens` are never executed.
- **Adaptive thinking + effort.** Opus decides how much to think per turn; `--effort`
  trades depth for speed and cost. Thinking summaries stream to the terminal so you can watch
  the director reason.
- **Refusal fallback.** Requests opt into server-side `fallbacks: "default"`.
- **Every run is reproducible.** `runs/<timestamp>-<slug>/` holds the brief, every preview,
  the final frame, the `.blend`, director's notes and a JSON transcript.

## Quick start

Requirements: Python 3.10+, Blender 4.2+ (tested on 5.1), and a Claude API account.

```bash
git clone https://github.com/nolanwolfe/scene-director && cd scene-director
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
export ANTHROPIC_API_KEY=...        # or: ant auth login

# Headless: Blender starts in the background and quits when done
scene-director --headless "a ramen stall in the rain at night, neon reflections"

# Live: watch the scene being built in Blender's viewport
blender --python blender_addon/scene_director_bridge.py   # or install it as an add-on
scene-director "a still life of three pears on linen, Dutch golden age lighting"
```

Options: `--engine eevee|cycles|workbench`, `--effort low…max`, `--keep-scene` to build
on what's open, `--max-turns`, `--brief-file brief.md`. More briefs are in
[`examples/briefs.md`](examples/briefs.md).

Test the Blender side with no API calls: `python tests/smoke_bridge.py`.

## Security

`run_blender_python` executes model-written Python with your user's permissions. There is
**no sandbox**: treat briefs and model output as code execution. The bridge
binds to `127.0.0.1` only, so nothing off the machine can reach it. To drive it remotely,
SSH in (for example over Tailscale) and run the CLI there. Run it in an account or VM
you're comfortable giving that access to.

## License

MIT

## Status and measured results (Dec 29, 2026)

Honest status: the Blender pipeline is verified; the live Claude loop is implemented
but not yet exercised end-to-end (first live run pending API credentials).

| Check | Result | Mode |
|---|---|---|
| Bridge smoke test (`tests/smoke_bridge.py`) | Pass — Eevee preview 0.6s, Cycles 0.3s, .blend + final render saved | Headless Blender 5.1.2, no API |
| Unit tests (`python -m unittest discover tests`) | 11/11 pass | No Blender/API |
| Eval harness (`python evals/run_evals.py`) | 10/10 pass | **Mock** — deterministic stub bpy; verifies pipeline + scoring, not model quality |
| Live Claude agent (tool use → render → vision critique) | Not yet run | Real mode pending |

Evals: `evals/cases.json` holds 10 briefs with expected objects; `evals/run_evals.py`
scores valid Python / objects present / camera set / render produced, identically in
mock and real (`--real`, needs `ANTHROPIC_API_KEY`) modes. Example mock render:
`examples/candlelit-desk-mock.png` (stub primitives, labeled as mock).

Model: `--model` flag or `SCENE_DIRECTOR_MODEL` env var; default `claude-opus-5-6`.

## Future work

Ideas from community feedback and the design's own open questions — deliberately
*not* built yet. The current version stays Claude-only so the eval baseline
(pass rate, iterations, cost per scene) is clean before anything is compared
against it.

- **Multi-model critique.** An independent critic — a different or cheaper
  vision model reviewing intermediate renders while Claude builds — could catch
  blind spots the builder overlooks and cut cost per scene, since preview
  critique doesn't need the strongest model. Worth testing only after the
  Claude-only baseline numbers exist.
- **Cost per scene, measured.** `evals/cost.py` records API token usage per
  run and estimates USD from caller-supplied rates (no hard-coded prices);
  mock mode reports zero / not applicable. Real numbers land with the first
  live eval run.
- **Iteration caps for cost.** Bound critique iterations and preview size so a
  scene has a predictable cost ceiling, and report quality vs. cap in evals.
- **Failure log.** Real `bpy` mistakes and loop recoveries get logged in
  [`docs/failure-log.md`](docs/failure-log.md) — currently empty, pending the
  first live run.

## Disclosure

Built by Nolan Wolfe with AI assistance (Claude Code for the initial build; Muse
orchestrated an overnight verification/eval pass over SSH with Nolan's explicit
confirmation). Design decisions, scope, and final review are Nolan's.
The Status section above lists what has been verified and what is still untested.
