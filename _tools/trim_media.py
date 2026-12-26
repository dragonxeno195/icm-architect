#!/usr/bin/env python3
"""Losslessly trim audio or video clips inside 01_inbox/ using /usr/bin/ffmpeg.

Preserves original raw source files by writing <stem><suffix><ext> with
ffmpeg -n (never overwrite) and -c copy (instant stream copy).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
INBOX_DIR = (WORKSPACE_ROOT / "01_inbox").resolve()
INDEX_FILE = INBOX_DIR / "INDEX.md"
LOGS_DIR = WORKSPACE_ROOT / "logs"
DEFAULT_FFMPEG = Path("/usr/bin/ffmpeg")
PROTECTED_NAMES = {"CONTEXT.md", "INDEX.md", ".gitkeep"}

_UNIT_TS_RE = re.compile(
    r"^(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>\d+(?:\.\d+)?)s)?$",
    re.IGNORECASE,
)
_HMS_TS_RE = re.compile(r"^(?P<h>\d+):(?P<m>\d{2}):(?P<s>\d{2}(?:\.\d+)?)$")
_MS_TS_RE = re.compile(r"^(?P<m>\d+):(?P<s>\d{2}(?:\.\d+)?)$")
_NUM_TS_RE = re.compile(r"^\d+(?:\.\d+)?$")


def format_timestamp(total_seconds: float) -> str:
    """Format seconds as HH:MM:SS (or HH:MM:SS.mmm when fractional)."""
    whole = int(total_seconds)
    frac = round(total_seconds - whole, 3)
    if frac >= 1.0:
        whole += 1
        frac = 0.0
    hours, remainder = divmod(whole, 3600)
    minutes, seconds = divmod(remainder, 60)
    if frac > 0:
        ms = int(round(frac * 1000))
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{ms:03d}"
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def parse_timestamp(raw: str, *, allow_zero: bool = False) -> tuple[float, str]:
    """Parse seconds ('120'), units ('1m', '2m30s'), or '[HH:]MM:SS[.ms]'."""
    value = raw.strip()
    if not value:
        raise ValueError("Timestamp cannot be empty.")

    total_seconds: float | None = None

    if _NUM_TS_RE.match(value):
        total_seconds = float(value)
    elif match := _HMS_TS_RE.match(value):
        hours = int(match.group("h"))
        minutes = int(match.group("m"))
        seconds = float(match.group("s"))
        if minutes >= 60 or seconds >= 60:
            raise ValueError(f"Invalid HH:MM:SS timestamp: '{raw}'")
        total_seconds = hours * 3600 + minutes * 60 + seconds
    elif match := _MS_TS_RE.match(value):
        minutes = int(match.group("m"))
        seconds = float(match.group("s"))
        if seconds >= 60:
            raise ValueError(f"Invalid MM:SS timestamp: '{raw}'")
        total_seconds = minutes * 60 + seconds
    elif match := _UNIT_TS_RE.match(value):
        if any(match.group(unit) is not None for unit in ("h", "m", "s")):
            hours = int(match.group("h") or 0)
            minutes = int(match.group("m") or 0)
            seconds = float(match.group("s") or 0.0)
            total_seconds = hours * 3600 + minutes * 60 + seconds

    if total_seconds is None or total_seconds < 0 or (not allow_zero and total_seconds == 0):
        raise ValueError(
            f"Invalid timestamp '{raw}'. Use seconds (e.g. '120'), "
            "units (e.g. '1m', '2m30s'), or 'HH:MM:SS' (e.g. '00:02:00')."
        )

    return total_seconds, format_timestamp(total_seconds)


def resolve_ffmpeg() -> str:
    """Return /usr/bin/ffmpeg (falling back to PATH if needed)."""
    if DEFAULT_FFMPEG.is_file():
        return str(DEFAULT_FFMPEG)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError("Missing required dependency '/usr/bin/ffmpeg'.")


def validate_input(raw_path: str, *, check_exists: bool = True) -> Path:
    """Ensure the input file lives strictly inside 01_inbox/."""
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = WORKSPACE_ROOT / candidate
    resolved = candidate.resolve()

    if not resolved.is_relative_to(INBOX_DIR) or resolved == INBOX_DIR:
        raise ValueError(
            f"Input path must be a file inside 01_inbox/: {raw_path}"
        )
    if resolved.name in PROTECTED_NAMES:
        raise ValueError(
            f"Refusing to trim workspace metadata file: {resolved.name}"
        )
    if check_exists and not resolved.is_file():
        raise FileNotFoundError(f"Input file not found: {resolved}")
    return resolved


def build_output_path(
    input_path: Path,
    suffix: str,
    *,
    check_not_exists: bool = True,
) -> Path:
    """Build <stem><suffix><ext> inside 01_inbox/ without clobbering existing files."""
    if not suffix or "/" in suffix or "\\" in suffix or ".." in suffix:
        raise ValueError(
            f"Invalid --suffix '{suffix}'. Must be a non-empty filename suffix without path separators."
        )

    output_path = input_path.with_name(f"{input_path.stem}{suffix}{input_path.suffix}")
    resolved_out = output_path.resolve()
    if not resolved_out.is_relative_to(INBOX_DIR):
        raise ValueError(f"Output path escapes 01_inbox/: {output_path}")
    if resolved_out == input_path.resolve():
        raise ValueError("Output path matches input path; refusing to overwrite raw source.")
    if check_not_exists and resolved_out.exists():
        raise FileExistsError(
            f"Output file already exists (refusing to overwrite): {resolved_out}"
        )
    return resolved_out


def build_command(
    input_path: Path,
    output_path: Path,
    ffmpeg_path: str,
    start: str | None = None,
    end: str | None = None,
    duration: str | None = None,
) -> tuple[list[str], str]:
    """Build the lossless ffmpeg trim command and a human-readable range summary."""
    if start is None and end is None and duration is None:
        raise ValueError("Specify at least one of --start, --end, or --duration.")
    if end is not None and duration is not None:
        raise ValueError("--end and --duration cannot be used together.")

    start_sec: float | None = None
    start_hms: str | None = None
    if start is not None:
        start_sec, start_hms = parse_timestamp(start, allow_zero=True)

    end_sec: float | None = None
    end_hms: str | None = None
    if end is not None:
        end_sec, end_hms = parse_timestamp(end, allow_zero=False)
        if start_sec is not None and end_sec <= start_sec:
            raise ValueError(
                f"--end ({end_hms}) must be greater than --start ({start_hms})."
            )

    duration_hms: str | None = None
    if duration is not None:
        _, duration_hms = parse_timestamp(duration, allow_zero=False)

    cmd = [
        ffmpeg_path,
        "-n",
        "-hide_banner",
        "-loglevel",
        "warning",
        "-stats",
    ]
    if start_hms is not None:
        cmd.extend(["-ss", start_hms])
    if end_hms is not None:
        cmd.extend(["-to", end_hms])
    cmd.extend(["-i", str(input_path)])
    if duration_hms is not None:
        cmd.extend(["-t", duration_hms])
    cmd.extend(["-c", "copy"])
    if output_path.suffix.lower() in {".mp4", ".m4a", ".mov"}:
        cmd.extend(["-movflags", "+faststart"])
    cmd.append(str(output_path))

    parts: list[str] = []
    if start_hms is not None:
        parts.append(f"from {start_hms}")
    if end_hms is not None:
        parts.append(f"to {end_hms}")
    if duration_hms is not None:
        parts.append(f"len {duration_hms}")
    range_desc = ", ".join(parts)
    return cmd, range_desc


def upsert_index_content(
    content: str,
    input_name: str,
    output_name: str,
    range_desc: str,
    note: str,
    date_str: str,
) -> str:
    """Update an existing INDEX.md row for output_name or append a new row.

    Expected columns:
    | Stream Date | Notes / Description | Streamer / Title | Capture | Source URL | File in 01_inbox/ |
    """
    clean_note = " ".join(note.strip().splitlines()).replace("|", "/")
    lines = content.splitlines()

    inherited_stream_date = date_str
    inherited_title = Path(output_name).stem
    inherited_url = "local (01_inbox/)"
    target_token = f"`{output_name}`"
    source_token = f"`{input_name}`"

    updated = False
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cells) >= 6:
                if cells[5] == source_token:
                    inherited_stream_date = cells[0]
                    inherited_title = cells[2]
                    inherited_url = cells[4]
                if cells[5] == target_token:
                    cells[1] = clean_note
                    line = "| " + " | ".join(cells) + " |"
                    updated = True
        new_lines.append(line)

    if not updated:
        capture_cell = f"Trim ({range_desc}, `-c copy`)"
        row = (
            f"| {inherited_stream_date} | {clean_note} | {inherited_title} | "
            f"{capture_cell} | {inherited_url} | {target_token} |"
        )
        if not any(l.strip().startswith("| Stream Date |") for l in new_lines):
            if new_lines and new_lines[-1].strip():
                new_lines.append("")
            new_lines.append(
                "| Stream Date | Notes / Description | Streamer / Title | Capture | Source URL | File in 01_inbox/ |"
            )
            new_lines.append("|---|---|---|---|---|---|")
        new_lines.append(row)

    return "\n".join(new_lines) + "\n"


def update_index_file(
    input_name: str,
    output_name: str,
    range_desc: str,
    note: str,
    index_path: Path = INDEX_FILE,
) -> None:
    """Read and update 01_inbox/INDEX.md with the trimmed clip's note."""
    existing = index_path.read_text(encoding="utf-8") if index_path.is_file() else "# 01_inbox Clip Index\n"
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    updated = upsert_index_content(
        content=existing,
        input_name=input_name,
        output_name=output_name,
        range_desc=range_desc,
        note=note,
        date_str=date_str,
    )
    index_path.write_text(updated, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Losslessly trim a media file inside 01_inbox/ via /usr/bin/ffmpeg "
            "(-c copy, -n) without overwriting existing files."
        )
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to the source media file inside 01_inbox/.",
    )
    parser.add_argument(
        "--start",
        default=None,
        help="Timestamp to cut from, skipping everything before it (e.g. '00:02:00' or '120').",
    )
    end_group = parser.add_mutually_exclusive_group()
    end_group.add_argument(
        "--end",
        default=None,
        help="End timestamp in the source file, passed as -to (e.g. '00:04:00').",
    )
    end_group.add_argument(
        "--duration",
        default=None,
        help="Length to keep after --start, passed as -t (e.g. '60' or '1m').",
    )
    parser.add_argument(
        "--suffix",
        default="_trim",
        help="Filename suffix for trimmed output in 01_inbox/ (default: '_trim').",
    )
    parser.add_argument(
        "--note",
        default=None,
        help="Optional description to append or update for the output file in 01_inbox/INDEX.md.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        ffmpeg_path = resolve_ffmpeg()
        input_path = validate_input(args.input)
        output_path = build_output_path(input_path, args.suffix)
        cmd, range_desc = build_command(
            input_path=input_path,
            output_path=output_path,
            ffmpeg_path=ffmpeg_path,
            start=args.start,
            end=args.end,
            duration=args.duration,
        )
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    log_path = LOGS_DIR / f"trim_media_{timestamp}.log"

    print(f"Input:  {input_path.relative_to(WORKSPACE_ROOT)}")
    print(f"Output: {output_path.relative_to(WORKSPACE_ROOT)}")
    print(f"Trim:   {range_desc}")
    print(f"Log:    {log_path.relative_to(WORKSPACE_ROOT)}")

    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"# trim_media.py run at {timestamp} UTC\n")
        log_file.write(f"# Command: {shlex.join(cmd)}\n\n")
        log_file.flush()

        process = subprocess.Popen(
            cmd,
            cwd=str(WORKSPACE_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert process.stdout is not None
        for line in process.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            log_file.write(line)
        return_code = process.wait()

        log_file.write(f"\n# Exit code: {return_code}\n")

    if return_code == 0 and args.note is not None:
        update_index_file(
            input_name=input_path.name,
            output_name=output_path.name,
            range_desc=range_desc,
            note=args.note,
        )
        print(f"Updated index: {INDEX_FILE.relative_to(WORKSPACE_ROOT)}")

    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
