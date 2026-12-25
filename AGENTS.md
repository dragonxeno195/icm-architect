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
- **Default Mode:** Pause and wait for explicit user approval before:
  1. Moving, renaming, or overwriting files between pipeline stages.
  2. Deleting any file.
  3. Creating or modifying scripts in `_tools/` or presets in `04_presets/`.
  4. Running `git push` or changing Git remotes/config.
- **Override Comment:** Skip a pause only when the user's prompt includes an explicit override tag (`#force`, `auto-approve`, or `skip approval`).
- **Reporting:** After each approved step, briefly state what ran, which files changed, and what the next gated step is.
