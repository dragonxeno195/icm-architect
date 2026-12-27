# Axiom Audio & Clipping Tools

Deterministic local wrappers for low-token, audio-first live clipping and lossless trimming on top of the ICM folder structure.

## How It Works
- **Agent as orchestrator:** Rather than rewriting `yt-dlp` or `ffmpeg` commands from scratch every session, the agent calls small local scripts in `_tools/` and routes via [MAP.md](MAP.md) and scoped `CONTEXT.md` files.
- **Non-destructive by default:** Original captures are never overwritten, and heavy media files and logs stay gitignored.
- **Relative paths only:** [MAP.md](MAP.md) references relative folder paths so the workflow behaves the same regardless of the active branch.

## Tools

### 1. [`_tools/fetch_media.py`](_tools/fetch_media.py)
Wraps `.venv/bin/yt-dlp` and `ffmpeg` with `--no-overwrites --no-post-overwrites`, timed live capture (`--duration`), VOD section clipping (`--section`), optional `--format` override, automatic HLS audio fallback (`234/ba[protocol*=m3u8]/ba`) when YouTube audio-only `--section` requests hit a `403`/seek error, and automatic local `01_inbox/INDEX.md` logging (`--note`).

```bash
# Audio-only MP3 with automatic INDEX.md logging (auto-approved)
python3 _tools/fetch_media.py --url "<URL>" --audio-only --note "<short description>"

# Timed live-stream capture (e.g., 5 minutes, audio-only)
python3 _tools/fetch_media.py --url "<LIVE_URL>" --audio-only --duration 5m --note "<short description>"

# Clip a specific range from a finished VOD
python3 _tools/fetch_media.py --url "<VOD_URL>" --audio-only --section "*00:01:00-00:06:00" --note "<short description>"

# Full video + audio merge (gated: requires review per AGENTS.md)
python3 _tools/fetch_media.py --url "<URL>" --video --note "<short description>"
```

- **Output template:** `01_inbox/%(uploader)s - %(title)s [%(id)s].%(ext)s`
- **Logs:** `logs/fetch_media_<YYYYMMDD_HHMMSS>.log` (gitignored)

### 2. [`_tools/trim_media.py`](_tools/trim_media.py)
Wraps `/usr/bin/ffmpeg` (`-ss` before `-i`, `-c copy`, `-n`) for instant lossless trimming inside `01_inbox/` without altering raw source files, optionally logging or updating notes in local `01_inbox/INDEX.md`.

```bash
# Keep 00:01:20 through 00:02:35 and log to INDEX.md (auto-approved)
python3 _tools/trim_media.py --input "01_inbox/<clip>.mp3" --start 00:01:20 --end 00:02:35 --note "<short description>"

# Keep 1 minute starting at 120s with a custom filename suffix
python3 _tools/trim_media.py --input "01_inbox/<clip>.mp3" --start 120 --duration 1m --suffix _hook --note "<short description>"
```

- **Output naming:** `<stem><suffix><ext>` inside `01_inbox/` (default suffix: `_trim`)
- **Logs:** `logs/trim_media_<YYYYMMDD_HHMMSS>.log` (gitignored)

### 3. [`_tools/clean_audio.py`](_tools/clean_audio.py)
Modular, non-destructive audio cleaner powered by stdlib Python and `/usr/bin/ffmpeg` (`-n`, never overwrites originals). Run none, one, any combination, or all filters independently, and preview commands with `--dry-run`.

```bash
# Preview CapCut-style long pause removal without writing files
python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --cut-pauses --silence-db -35 --min-pause 0.7 --dry-run

# Tame loud spikes for music/vocal prep (compressor + lookahead limiter)
python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --spikes remove --spike-db -6 --spike-target-db -12

# Isolate loud spikes into one compilation clip (two-pass peak scan + trim/concat)
python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --spikes extract --spike-db -6 --spike-pad 0.5 --suffix _spikes

# TTS removal hook/stub (prints guidance unless --tts-ranges <file> is supplied)
python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --strip-tts --tts-ranges tts_ranges.txt

# Combine multiple filters in one run
python3 _tools/clean_audio.py --input "01_inbox/<clip>.mp3" --cut-pauses --spikes remove --dry-run
```

- **Filters:**
  - `--cut-pauses`: `silenceremove` with `--silence-db` (default `-35.0`), `--min-pause` (default `0.7`), `--pause-pad` (default `0.15`)
  - `--strip-tts`: clean hook/stub; pass `--tts-ranges` (JSON or `start-end` text) for explicit cuts while automated TTS detection awaits Phase 2 ASR/diarization
  - `--spikes {extract,remove}`: `extract` isolates spikes `>= --spike-db` (padded by `--spike-pad`, filtered by `--spike-min-dur`); `remove` tames spikes via `acompressor` + `alimiter` targeting `--spike-target-db`
- **Output naming:** `<stem><suffix><ext>` alongside input (default suffix: `_clean`), or explicit `--output <PATH>`
- **Logs:** `logs/clean_audio_<YYYYMMDD_HHMMSS>.log` (gitignored; not written on `--dry-run`)

## Clip Index Contract (`01_inbox/INDEX.md`)
Kept local and gitignored (empty tracked schema in [`01_inbox/INDEX.template.md`](01_inbox/INDEX.template.md)) so downloaded video titles and URLs stay out of public Git history. Columns:

`| Stream Date | Notes / Description | Streamer / Title | Capture | Source URL | File in 01_inbox/ |`

- **`Stream Date`:** Date the stream originally aired (`YYYY-MM-DD`), not the date it was clipped or trimmed.
- **`trim_media.py --note`** automatically inherits `Stream Date`, `Streamer / Title`, and `Source URL` from the parent clip row.

## Approval Policy Summary ([`AGENTS.md`](AGENTS.md))
- **Auto-approved:** `_tools/fetch_media.py --audio-only` and `_tools/trim_media.py` (including `01_inbox/INDEX.md` updates).
- **Gated (`Request Review`):** `_tools/fetch_media.py --video` (or full video downloads), moving/deleting files, modifying `_tools/` or `04_presets/`, and any `git commit` or `git push`.

## Media Policy
Heavy media binaries (`.mp3`, `.wav`, `.mp4`, etc.), logs, and local captures in `01_inbox/` are excluded via `.gitignore`. Track only scripts, documentation, and lightweight templates.

## Responsible Use
These tools are intended for workflows that follow applicable platform terms of service and creator guidelines. If you are a rights holder or creator and have a concern about any repository content, open an issue or reach out to request removal.
