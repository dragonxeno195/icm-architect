# MAP.md — Axiom Audio & Clipping Pipeline Map

Defines folder boundaries, pipeline stages, and Git tracking contracts for `/home/aiagent/workspace`.

## Pipeline Flow

```
01_inbox/ (raw sources, read-only)
   ├──▶ 02_stems/ (isolated vocals, instruments, audio extracts)
   └──▶ 03_beats/ (instrumentals, loops, clipped beat segments)
           │
           ▼  (+ 04_presets/ & _tools/)
     05_ready_to_mix/ (aligned, normalized deliverables ready for mixing)
```

## Folder Contracts

| Folder | Role | Contract | Git Tracking |
|---|---|---|---|
| `_tools/` | Factory (code) | [\_tools/CONTEXT.md](_tools/CONTEXT.md) | Tracked (Python & `ffmpeg` scripts, `.gitkeep`, `CONTEXT.md`) |
| `01_inbox/` | Product (raw input) | [01\_inbox/CONTEXT.md](01_inbox/CONTEXT.md) | Media ignored; `.gitkeep` & `CONTEXT.md` tracked |
| `02_stems/` | Product (stage 2) | [02\_stems/CONTEXT.md](02_stems/CONTEXT.md) | Media ignored; `.gitkeep` & `CONTEXT.md` tracked |
| `03_beats/` | Product (stage 3) | [03\_beats/CONTEXT.md](03_beats/CONTEXT.md) | Media ignored; `.gitkeep` & `CONTEXT.md` tracked |
| `04_presets/` | Factory (config) | [04\_presets/CONTEXT.md](04_presets/CONTEXT.md) | Tracked (text/JSON/YAML presets, `.gitkeep`, `CONTEXT.md`; heavy binaries ignored) |
| `05_ready_to_mix/` | Product (stage 5) | [05\_ready\_to\_mix/CONTEXT.md](05_ready_to_mix/CONTEXT.md) | Media ignored; `.gitkeep` & `CONTEXT.md` tracked |
| `logs/` | Operational logs | [logs/CONTEXT.md](logs/CONTEXT.md) | `*.log` ignored; `.gitkeep` & `CONTEXT.md` tracked |

## Upstream Skill Files (Intact)
The `icm-architect` skill files ([SKILL.md](SKILL.md), [README.md](README.md), [LICENSE](LICENSE), `assets/`, `references/`, `scripts/`) remain untouched at the repository root as methodology reference and templates.

## Boundaries & Gates
- **Raw protection:** Files in `01_inbox/` are immutable source inputs—never delete or overwrite them.
- **Factory vs. Product:** `_tools/` and `04_presets/` are reusable factory assets (tracked in Git; gated for approval before edits). `01_inbox/`, `02_stems/`, `03_beats/`, `05_ready_to_mix/`, and `logs/` hold run-specific local artifacts (heavy media and `.log` files ignored by [.gitignore](.gitignore)).
- **Human-in-the-loop:** Every stage transition, deletion, factory edit (`_tools/`, `04_presets/`), or `git push` requires explicit user approval unless `#force`, `auto-approve`, or `skip approval` is given.
