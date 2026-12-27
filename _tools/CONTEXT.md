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

## Available Scripts

### `fetch_media.py`
Downloads YouTube or Twitch media into `01_inbox/` via `.venv/bin/yt-dlp` and `ffmpeg` without overwriting existing files (`--no-overwrites --no-post-overwrites`).

- **Flags:**
  - `--url <URL>` (required): YouTube or Twitch link
  - `--video` (default): download best video + audio merged via `ffmpeg` (`-f bv*+ba/b`)
  - `--audio-only`: extract best-quality MP3 (`-x --audio-format mp3 --audio-quality 0`)
  - `--duration <LEN>` (optional): timed live-stream capture (accepts seconds like `300`, units like `5m`, or `HH:MM:SS` like `00:05:00`); passes `--hls-use-mpegts --downloader ffmpeg --downloader-args "ffmpeg_i:-t <HH:MM:SS>"`
  - `--section <RANGE>` (optional): clip a finished VOD/video range via `--download-sections` (e.g. `*00:01:00-00:06:00`); mutually exclusive with `--duration`
  - `--format <SPEC>` (optional): override `yt-dlp` format selector (e.g. `234`); audio-only YouTube `--section` runs also automatically fall back to HLS `234/ba[protocol*=m3u8]/ba` on `403`/seek failure
  - `--note <TEXT>` (optional): appends or updates the downloaded clip's row in local gitignored `01_inbox/INDEX.md` (schema in [../01\_inbox/INDEX.template.md](../01_inbox/INDEX.template.md)) using `Stream Date` from stream metadata
- **Output template:** `01_inbox/%(uploader)s - %(title)s [%(id)s].%(ext)s`
- **Logs:** Writes full command output to `logs/fetch_media_<YYYYMMDD_HHMMSS>.log`.
- **Examples (run from `/home/aiagent/workspace`):**
  ```bash
  # Default video + audio merge
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<id>"

  # Explicit video mode
  python3 _tools/fetch_media.py --url "https://www.twitch.tv/videos/<id>" --video

  # Best-quality MP3 audio only with automatic INDEX.md logging
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<id>" --audio-only --note "highlight clip"

  # Timed live-stream capture (5 minutes, video or audio-only)
  python3 _tools/fetch_media.py --url "https://www.twitch.tv/<channel>" --duration 5m
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<live-id>" --duration 00:05:00 --audio-only

  # Clip a specific time range from a finished VOD
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<id>" --section "*00:01:00-00:06:00"
  python3 _tools/fetch_media.py --url "https://www.twitch.tv/videos/<id>" --section "*00:10:00-00:15:00" --audio-only
  ```

### `trim_media.py`
Losslessly trims a raw clip inside `01_inbox/` using `/usr/bin/ffmpeg` (`-ss` before `-i`, `-c copy`, `-n` never overwrite), writing `<stem><suffix><ext>` alongside the original without altering raw inputs.

- **Flags:**
  - `--input <PATH>` (required): path to a file inside `01_inbox/`
  - `--start <TS>` (optional): timestamp to cut from (`00:02:00`, `120`, `2m`)
  - `--end <TS>` (optional): end timestamp in the source file (`-to`); mutually exclusive with `--duration`
  - `--duration <LEN>` (optional): length to keep after `--start` (`60`, `1m`, `00:01:00`), passed as `-t`; mutually exclusive with `--end`
  - `--suffix <STR>` (default `_trim`): output filename suffix inside `01_inbox/`
  - `--note <TEXT>` (optional): appends or updates the description for the trimmed file in local gitignored `01_inbox/INDEX.md` (schema in [../01\_inbox/INDEX.template.md](../01_inbox/INDEX.template.md))
- **Logs:** Writes `ffmpeg` output to `logs/trim_media_<YYYYMMDD_HHMMSS>.log`.
- **Examples (run from `/home/aiagent/workspace`):**
  ```bash
  # Keep 00:02:00 through 00:04:00 and log note in 01_inbox/INDEX.md
  python3 _tools/trim_media.py --input "01_inbox/<clip>.mp3" --start 00:02:00 --end 00:04:00 --note "clean segment"

  # Skip the first 120s and keep the next 1 minute with a custom suffix
  python3 _tools/trim_media.py --input "01_inbox/<clip>.mp4" --start 120 --duration 1m --suffix _hook

  # Drop the first 45s and keep everything through the end of the clip
  python3 _tools/trim_media.py --input "01_inbox/<clip>.mp3" --start 45
  ```

### `clean_audio.py`
Modular, non-destructive audio cleaner using stdlib Python and `/usr/bin/ffmpeg` (`-n`, never overwrites originals). Each filter is independently selectable (`--cut-pauses`, `--strip-tts`, `--spikes extract|remove`), with `--dry-run` to preview commands.

- **Logs:** Writes diagnostics to `logs/clean_audio_<YYYYMMDD_HHMMSS>.log` (skipped on `--dry-run`).
- **TTS Note:** `--strip-tts` provides a stub notice explaining that reliable automatic TTS detection requires Phase 2 ASR/diarization, plus a `--tts-ranges` hook for explicit JSON or `start-end` cuts.
- **Examples (run from `/home/aiagent/workspace`):**
  ```bash
  python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --cut-pauses --dry-run
  python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --spikes remove --spike-target-db -12
  python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --spikes extract --spike-db -6 --suffix _spikes
  ```

## Check
- **Script changes:** Human approval (`Request Review`) is required before creating, modifying, or deleting any script in `_tools/` (unless an explicit override tag is provided).
- **Execution gates:** Per [../AGENTS.md](../AGENTS.md), running `fetch_media.py --audio-only` and `trim_media.py` (including `01_inbox/INDEX.md` updates) is auto-approved; running `fetch_media.py --video` (or any full video download) still requires review.
