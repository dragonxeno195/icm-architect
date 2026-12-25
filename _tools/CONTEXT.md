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
- **Output template:** `01_inbox/%(uploader)s - %(title)s [%(id)s].%(ext)s`
- **Logs:** Writes full command output to `logs/fetch_media_<YYYYMMDD_HHMMSS>.log`.
- **Examples (run from `/home/aiagent/workspace`):**
  ```bash
  # Default video + audio merge
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<id>"

  # Explicit video mode
  python3 _tools/fetch_media.py --url "https://www.twitch.tv/videos/<id>" --video

  # Best-quality MP3 audio only
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<id>" --audio-only

  # Timed live-stream capture (5 minutes, video or audio-only)
  python3 _tools/fetch_media.py --url "https://www.twitch.tv/<channel>" --duration 5m
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<live-id>" --duration 00:05:00 --audio-only

  # Clip a specific time range from a finished VOD
  python3 _tools/fetch_media.py --url "https://www.youtube.com/watch?v=<id>" --section "*00:01:00-00:06:00"
  python3 _tools/fetch_media.py --url "https://www.twitch.tv/videos/<id>" --section "*00:10:00-00:15:00" --audio-only
  ```

## Check
Human approval is required before creating, modifying, or deleting any script in `_tools/` (unless an explicit override tag is provided).
