# How I built this

I built Scene Director with Claude Code. I directed the work. Claude wrote most of the code.

## The problem

Code that runs without errors can still produce a bad picture. I wanted an agent that plans the shot, builds it in Blender, looks at the frame, and revises until the image matches the brief.

[CONFIRM: Is that the problem you set out to solve?]

## My role

I decided the concept, the tool list, the vision critique loop, and the safety and honesty rules. The README says design decisions, scope, and final review are mine. The first commit credits Claude Opus 5.5 as co-author.

[CONFIRM: Which of those choices did you make, and which did Claude propose?]
[CONFIRM: Did you reject any alternative, such as many narrow Blender tools or a remote bridge?]

## What Claude Code did

Claude Code wrote the agent loop, Blender add-on, tools, CLI, and smoke test. Later commits added mock evals, unit tests, cost scaffolding, and the failure log. On the lighthouse run, Claude wrote the `bpy`, looked at the previews, and revised the frame.

## Decisions and tradeoffs

One general `run_blender_python` tool covers the whole `bpy` API. Narrow tools exist only for scene reads, renders, and finishing.

The bridge binds to `127.0.0.1` only. There is no sandbox. The README says to treat briefs and model output as code execution.

Mock evals check the pipeline, not model quality, and they are labeled mock. `--real` is still a stub: it prints a message and exits.

Status stayed honest. Earlier READMEs said the live loop had not been run. After Dec 30, the README and failure log record the lighthouse run. Mock results stayed labeled mock.

## How I tested it

Unit tests pass 11/11. The smoke test drives every tool in headless Blender. Mock evals pass 10/10. A commit note says those checks were verified on mini.

The first live runs were on Dec 30, 2026, on my Mac mini, as I reported. A red cube brief finished DONE in about 50 seconds with 3 previews and cost about $0.13. A lighthouse brief finished DONE in about 5 minutes with 6 previews and cost about $1. Claude caught a NaN in the tower before the first preview, then fixed sea glint that looked like sparks, spray that looked like smoke, a pink tint on the tower, and lamp glow in the cliff joints that looked like lava. The title was "Last Light Before the Front." The repo holds the frames and a failure-log entry.

[CONFIRM: The failure log says three lighthouse previews. You reported six. Which count is right?]

## What went wrong and what's next

The lighthouse needed visual fixes after the NaN. `--real` evals are still a stub. Cost tracking is not wired into the agent. Python errors are not flagged as `is_error`. Next: real evals on the 10 briefs, cost on each run, and `is_error` when Blender Python fails.

[CONFIRM: Is that the next work you actually want?]
