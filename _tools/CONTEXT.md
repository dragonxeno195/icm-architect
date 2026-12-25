# _tools - Reusable Audio & Clipping Scripts

One job: store deterministic Python and `ffmpeg` utility scripts invoked by pipeline stages.

## Enters (Inputs)
- Approved script specifications, CLI parameters, and presets from [../04_presets/CONTEXT.md](../04_presets/CONTEXT.md).

## Process
1. Keep scripts deterministic, non-destructive to `01_inbox/`, and runnable from `/home/aiagent/workspace`.
2. Write run diagnostics to `logs/*.log` when processing media batches.
3. Track all scripts in Git (never store secrets or media binaries here).

## Exits (Outputs)
- Reusable `.py` and shell/FFmpeg utility scripts called across `02_stems/`, `03_beats/`, and `05_ready_to_mix/`.

## Check
Human approval is required before creating, modifying, or deleting any script in `_tools/` (unless an explicit override tag is provided).
