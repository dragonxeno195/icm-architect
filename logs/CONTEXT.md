# logs - Pipeline Execution & FFmpeg Logs

One job: capture per-run execution logs, FFmpeg stdout/stderr output, and verification summaries.

## Enters (Inputs)
- Runtime logs (`*.log`) emitted by scripts in [../_tools/CONTEXT.md](../_tools/CONTEXT.md) during pipeline runs.

## Process
1. Write timestamped `.log` files per run for auditability and troubleshooting.
2. Keep `logs/*.log` untracked by Git (ignored via [../.gitignore](../.gitignore)); never log secrets or credentials.

## Exits (Outputs)
- Diagnostic history inspected by the user or agent to verify stage runs and debug failures.

## Check
Confirm no secrets are written to logs and request user approval before deleting old log files.
