# AGENTS.md

Entry point for any AI agent operating inside `/home/aiagent/workspace`.

## Read First
1. Read [MAP.md](MAP.md) for folder boundaries and pipeline stages.
2. Read [CONTEXT.md](CONTEXT.md) at the root and inside any folder before reading, processing, or modifying files there.
3. Prefer deterministic scripts in `_tools/` over ad-hoc inline shell commands.

## Environment Boundaries
- Stay strictly inside `/home/aiagent/workspace`.
- Never run `sudo` or modify files outside `/home/aiagent`.
- Never delete or overwrite raw source files in `01_inbox/`.
- Keep heavy media files (`.wav`, `.mp3`, `.mp4`, `.mkv`, `.mov`, `.webm`, `.flac`, `.m4a`) and secrets (`.env`, `*.key`) out of Git.
- Commit changes as `Axiom Agent <agent@builtbyaxiom.ca>` on a feature branch—never push directly to `main`.

## Execution & Approval Policy (Human-in-the-Loop)
- **Auto-Approved (no review pause needed):**
  - `python3 _tools/fetch_media.py` when run with `--audio-only` (and logging the new entry to [01_inbox/INDEX.md](01_inbox/INDEX.md)).
  - `python3 _tools/trim_media.py` for trimming existing files inside `01_inbox/` (writes a new file with `-n` and never overwrites the original) and updating notes in [01_inbox/INDEX.md](01_inbox/INDEX.md).
- **Gated (`Request Review` required by default):** Pause and wait for explicit user approval before:
  1. Running `python3 _tools/fetch_media.py --video` (or any full video download).
  2. Moving, renaming, or overwriting files between pipeline stages.
  3. Deleting any file.
  4. Creating or modifying scripts in `_tools/` or presets in `04_presets/`.
  5. Running `git commit`, `git push`, or changing Git remotes/config.
- **Override Comment:** Skip a pause only when the user's prompt includes an explicit override tag (`#force`, `auto-approve`, or `skip approval`).
- **Reporting:** After each step, briefly state what ran, which files changed, and what the next gated step is.
