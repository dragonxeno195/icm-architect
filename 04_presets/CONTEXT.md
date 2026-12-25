# 04_presets - Reusable Audio & Clipping Presets

One job: store stable, version-controlled preset configs (FFmpeg filterchains, loudness targets, export profiles, clipping templates).

## Enters (Inputs)
- Approved configuration files (`.json`, `.yaml`, `.toml`, `.txt`, `.md`) defining repeatable audio/clipping parameters.

## Process
1. Keep presets declarative, documented, and free of hardcoded secrets or heavy media files.
2. Track text/config presets in Git as part of the workspace factory.

## Exits (Outputs)
- Referenced as read-only configuration by scripts in [../_tools/CONTEXT.md](../_tools/CONTEXT.md) during `02_stems/`, `03_beats/`, and `05_ready_to_mix/` runs.

## Check
Human approval is required before creating, editing, or deleting any preset in `04_presets/` (unless an explicit override tag is provided).
