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
| `01_inbox/` | Product (raw input) | [01\_inbox/CONTEXT.md](01_inbox/CONTEXT.md) | Media & local `INDEX.md` ignored; `.gitkeep`, `CONTEXT.md` & [INDEX.template.md](01_inbox/INDEX.template.md) tracked |
| `02_stems/` | Product (stage 2) | [02\_stems/CONTEXT.md](02_stems/CONTEXT.md) | Media ignored; `.gitkeep` & `CONTEXT.md` tracked |
| `03_beats/` | Product (stage 3) | [03\_beats/CONTEXT.md](03_beats/CONTEXT.md) | Media ignored; `.gitkeep` & `CONTEXT.md` tracked |
| `04_presets/` | Factory (config) | [04\_presets/CONTEXT.md](04_presets/CONTEXT.md) | Tracked (text/JSON/YAML presets, `.gitkeep`, `CONTEXT.md`; heavy binaries ignored) |
| `05_ready_to_mix/` | Product (stage 5) | [05\_ready\_to\_mix/CONTEXT.md](05_ready_to_mix/CONTEXT.md) | Media ignored; `.gitkeep` & `CONTEXT.md` tracked |
| `logs/` | Operational logs | [logs/CONTEXT.md](logs/CONTEXT.md) | `*.log` ignored; `.gitkeep` & `CONTEXT.md` tracked |

## Upstream Skill Files (Intact)
The `icm-architect` skill files ([SKILL.md](SKILL.md), [README.md](README.md), [LICENSE](LICENSE), `assets/`, `references/`, `scripts/`) remain untouched at the repository root as methodology reference and templates.

## Available Tools
See [TOOLS.md](TOOLS.md) for the high-level workflow overview.
- [**`_tools/fetch_media.py`**](_tools/fetch_media.py) — Downloads YouTube or Twitch media into `01_inbox/` using `.venv/bin/yt-dlp` and `ffmpeg` with `--no-overwrites` (output template: `01_inbox/%(uploader)s - %(title)s [%(id)s].%(ext)s`; run logs written to `logs/`; optional `--note` auto-logs to local gitignored `01_inbox/INDEX.md`).
  - Best video + audio merged (default):
    ```bash
    python3 _tools/fetch_media.py --url "<youtube-or-twitch-url>" --video
    ```
  - Best-quality MP3 audio extraction with index note:
    ```bash
    python3 _tools/fetch_media.py --url "<youtube-or-twitch-url>" --audio-only --note "<short description>"
    ```
  - Timed live-stream capture (`--duration`, accepts seconds, `5m`, or `HH:MM:SS`):
    ```bash
    python3 _tools/fetch_media.py --url "https://www.twitch.tv/<channel>" --duration 5m
    ```
  - Finished VOD / video section clip (`--section`, passed to `--download-sections`):
    ```bash
    python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<id>" --section "*00:01:00-00:06:00" --audio-only
    ```
- [**`_tools/trim_media.py`**](_tools/trim_media.py) — Losslessly trims a clip inside `01_inbox/` via `/usr/bin/ffmpeg` (`-ss` before `-i`, `-c copy`, `-n` never overwrite), writing `<stem><suffix><ext>` and optionally updating local gitignored `01_inbox/INDEX.md` via `--note`.
  - Trim from `--start` to `--end`:
    ```bash
    python3 _tools/trim_media.py --input "01_inbox/<clip>.mp3" --start 00:02:00 --end 00:04:00 --note "trimmed highlight"
    ```
  - Trim from `--start` for a fixed `--duration`:
    ```bash
    python3 _tools/trim_media.py --input "01_inbox/<clip>.mp4" --start 120 --duration 1m --suffix _hook
    ```
- [**`_tools/clean_audio.py`**](_tools/clean_audio.py) — Modular, non-destructive audio cleaner (`--cut-pauses`, `--strip-tts` hook/stub, `--spikes extract|remove`, `--dry-run`, `-n` never overwrite).
  ```bash
  python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --cut-pauses --spikes remove --dry-run
  ```

## Boundaries & Gates
- **Raw protection:** Files in `01_inbox/` are immutable source inputs—never delete or overwrite them.
- **Factory vs. Product:** `_tools/` and `04_presets/` are reusable factory assets (tracked in Git; gated for approval before edits). `01_inbox/`, `02_stems/`, `03_beats/`, `05_ready_to_mix/`, and `logs/` hold run-specific local artifacts (heavy media and `.log` files ignored by [.gitignore](.gitignore)).
- **Human-in-the-loop:** Every stage transition, deletion, factory edit (`_tools/`, `04_presets/`), or `git push` requires explicit user approval unless `#force`, `auto-approve`, or `skip approval` is given.
