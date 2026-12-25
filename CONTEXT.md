# Axiom Audio & Clipping Workspace — Pipeline Context

The flow in one line: ingest raw media, extract stems and clipped beats, apply reusable presets and deterministic tools, and stage verified tracks ready to mix.

| Folder | Job |
|---|---|
| [`01_inbox/`](01_inbox/CONTEXT.md) | Receive and preserve immutable raw source media |
| [`02_stems/`](02_stems/CONTEXT.md) | Hold extracted audio tracks and isolated stems |
| [`03_beats/`](03_beats/CONTEXT.md) | Hold clipped beats, loops, and instrumental cuts |
| [`04_presets/`](04_presets/CONTEXT.md) | Store reusable FFmpeg, audio, and clipping presets |
| [`05_ready_to_mix/`](05_ready_to_mix/CONTEXT.md) | Stage checked, normalized assets ready for mixing |
| [`_tools/`](_tools/CONTEXT.md) | Reusable Python and `ffmpeg` utility scripts |
| [`logs/`](logs/CONTEXT.md) | Per-run processing logs and FFmpeg reports |

Each folder's own `CONTEXT.md` specifies its inputs, process, outputs, and approval check. See [MAP.md](MAP.md) for boundaries and [AGENTS.md](AGENTS.md) for operating rules.

- **Factory (stable, tracked in Git):** `_tools/`, `04_presets/`
- **Product (per-run, media ignored by Git):** `01_inbox/`, `02_stems/`, `03_beats/`, `05_ready_to_mix/`, `logs/`

Status lives on disk: a stage is ready when its expected outputs exist locally and have passed human review. `.gitkeep` placeholders do not count as stage output.
