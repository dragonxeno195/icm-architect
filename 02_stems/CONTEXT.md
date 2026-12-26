# 02_stems - Extracted Audio & Isolated Stems

One job: hold audio tracks and isolated stems (vocals, drums, bass, instruments) extracted from raw sources.

## Enters (Inputs)
- Read-only raw media from [../01_inbox/CONTEXT.md](../01_inbox/CONTEXT.md).
- Extraction commands/scripts from [../_tools/CONTEXT.md](../_tools/CONTEXT.md) and settings from [../04_presets/CONTEXT.md](../04_presets/CONTEXT.md).

## Process
1. Extract lossless/working audio or separate stems without modifying source files in `01_inbox/`.
2. Use consistent, descriptive filenames (e.g., `<source>_vocals.wav`, `<source>_drums.wav`).
3. Keep heavy audio binaries out of Git; record processing output in `logs/`.

## Exits (Outputs)
- Verified stem files ready for beat alignment in [../03_beats/CONTEXT.md](../03_beats/CONTEXT.md) or final staging in [../05_ready_to_mix/CONTEXT.md](../05_ready_to_mix/CONTEXT.md).

## Check
Human approval before overwriting existing stems or promoting outputs to the next stage; verify non-empty audio, sample rate, and channel layout.
