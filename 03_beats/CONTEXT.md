# 03_beats - Clipped Beats, Loops & Instrumentals

One job: hold clipped beat segments, loops, and trimmed instrumental cuts prepared from raw sources or stems.

## Enters (Inputs)
- Raw media from [../01_inbox/CONTEXT.md](../01_inbox/CONTEXT.md) and/or extracted stems from [../02_stems/CONTEXT.md](../02_stems/CONTEXT.md).
- Clipping scripts from [../_tools/CONTEXT.md](../_tools/CONTEXT.md) and timing/format presets from [../04_presets/CONTEXT.md](../04_presets/CONTEXT.md).

## Process
1. Trim, clip, or loop beats using deterministic `_tools/` scripts and approved timestamps/BPM targets.
2. Keep heavy media binaries out of Git; log FFmpeg runs to `logs/`.

## Exits (Outputs)
- Clean clipped beat/instrumental files ready for final formatting and staging into [../05_ready_to_mix/CONTEXT.md](../05_ready_to_mix/CONTEXT.md).

## Check
Human review and approval before moving/copying clipped beats to `05_ready_to_mix/` or overwriting existing cuts; verify clip duration and clean start/end boundaries.
