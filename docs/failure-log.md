# Failure log

Real mistakes the live agent makes, and how the render → critique → fix loop
recovers (or doesn't). This is evidence the system was actually run and
understood, so entries are only added from real runs — never invented.

**Status: empty. First live run pending Dec 29, 2026** (API credentials +
supervised run with Nolan). Mock-mode results do not belong here; they are in
the README status table, labeled as mock.

## Entry template

### YYYY-MM-DD — brief slug

- **Brief:** the exact prompt given to the agent
- **Model / effort / engine:** e.g. claude-opus-5-6, effort default, Eevee
- **What broke:** the concrete `bpy` mistake or bad frame (error text, or
  what was wrong in the preview render)
- **How the loop responded:** what the vision critique said, what changed in
  the next iteration, how many iterations it took
- **Outcome:** fixed / partially fixed / not fixed; final render path
- **Cost:** tokens + estimated USD for the scene (see `evals/cost.py`)
- **Lesson:** prompt, tool-schema, or scope change this suggests

## Entries

_None yet._
