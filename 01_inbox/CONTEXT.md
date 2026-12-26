# 01_inbox - Immutable Raw Source Media

One job: receive and preserve untouched raw audio and video source files entering the pipeline.

## Enters (Inputs)
- Raw source drops (`.wav`, `.mp3`, `.mp4`, `.mkv`, `.mov`, `.webm`, `.flac`, `.m4a`) placed here by the user.

## Process
1. Read-only for agents: inspect metadata (e.g., `ffprobe`), duration, codec, and sample rate without altering files.
2. **Never delete, rename, or overwrite raw files in `01_inbox/`.**
3. Track individual clip metadata in [INDEX.md](INDEX.md) (committed in Git) while heavy media files remain gitignored alongside `.gitkeep` and `CONTEXT.md`.
   - Table columns: `| Stream Date | Notes / Description | Streamer / Title | Capture | Source URL | File in 01_inbox/ |`
   - `Stream Date` must be the date the stream originally aired (`YYYY-MM-DD`), not the date the clip was captured or trimmed.

## Exits (Outputs)
- Verified source file paths passed as read-only inputs to [../02_stems/CONTEXT.md](../02_stems/CONTEXT.md) or [../03_beats/CONTEXT.md](../03_beats/CONTEXT.md).

## Check
Confirm the target raw file exists, is non-empty, and has readable streams before proposing any downstream extraction or clipping.
