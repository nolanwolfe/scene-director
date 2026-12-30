# Failure log

Real mistakes the live agent makes, and how the render → critique → fix loop
recovers (or doesn't). This is evidence the system was actually run and
understood, so entries are only added from real runs — never invented.

**Status: first live run logged Dec 30, 2026.** Mock-mode results do not
belong here; they are in the README status table, labeled as mock.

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

### 2026-12-30 — lighthouse on a basalt cliff

- **Brief:** "A lone lighthouse on a basalt cliff at blue hour, storm rolling
  in, warm lamp the only saturated color. Low angle, wide lens, the lighthouse
  on the right third."
- **Model / effort / engine:** claude-opus-5-6 (default), effort default, Eevee
- **What broke:** (1) Tower profile rounding error left a NaN at the top ring.
  (2) Lamp halo card sat in front of the tower, washing it with amber spill.
  (3) Warm spill light tinted tower/foam pink, then showed as "lava seams" in
  the cliff's lower joints. (4) Rim highlights clipped to white on water and
  causeway in the first preview.
- **How the loop responded:** Caught and fixed the NaN before the first
  preview. Diagnosed the spill with a temporary close-up camera ("the halo
  card was the culprit"), moved it behind the tower, light-linked/limited the
  spill reach to the cliff crown, cut rim highlights, lowered exposure so the
  lamp stays brightest. Three previews, then finish.
- **Outcome:** Fixed. Final 1920x1080 frame "Last Light Before the Front";
  before/after in the README.
- **Cost:** ~$1 API for the run (as reported by Nolan).
- **Lesson:** The critique loop earns its keep on lighting, not geometry —
  every fix after the NaN was a light-placement/intensity judgment made from
  looking at the frame, not from error messages.
