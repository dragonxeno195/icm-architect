#!/usr/bin/env python3
"""Download YouTube or Twitch media into 01_inbox/ without overwriting files.

Supports full downloads, timed live-stream captures (--duration), finished VOD
section clipping (--section), and automatic 01_inbox/INDEX.md logging (--note)
using .venv/bin/yt-dlp and system ffmpeg.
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
from urllib.parse import urlparse


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
YTDLP_BIN = WORKSPACE_ROOT / ".venv" / "bin" / "yt-dlp"
INBOX_DIR = WORKSPACE_ROOT / "01_inbox"
INDEX_FILE = INBOX_DIR / "INDEX.md"
LOGS_DIR = WORKSPACE_ROOT / "logs"
OUTPUT_TEMPLATE = "01_inbox/%(uploader)s - %(title)s [%(id)s].%(ext)s"
ALLOWED_DOMAINS = ("youtube.com", "youtu.be", "twitch.tv")
YOUTUBE_DOMAINS = ("youtube.com", "youtu.be")
HLS_AUDIO_FALLBACK_FORMAT = "234/ba[protocol*=m3u8]/ba"
META_PREFIX = "__AXIOM_META__"
META_PRINT_TEMPLATE = (
    f"after_move:{META_PREFIX}%(filepath)s\t%(uploader)s\t%(title)s\t"
    "%(release_date)s\t%(upload_date)s"
)

_UNIT_DURATION_RE = re.compile(
    r"^(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>\d+)s)?$",
    re.IGNORECASE,
)
_HMS_DURATION_RE = re.compile(r"^(?P<h>\d+):(?P<m>\d{2}):(?P<s>\d{2})$")
_MS_DURATION_RE = re.compile(r"^(?P<m>\d+):(?P<s>\d{2})$")
_YYYYMMDD_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


def validate_url(url: str) -> str:
    """Ensure the URL is an HTTP(S) YouTube or Twitch link."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid URL (expected http/https link): {url}")

    host = parsed.hostname.lower()
    is_allowed = any(
        host == domain or host.endswith(f".{domain}")
        for domain in ALLOWED_DOMAINS
    )
    if not is_allowed:
        raise ValueError(
            f"Unsupported host '{host}'. Only YouTube and Twitch URLs are supported."
        )
    return url.strip()


def parse_duration(raw: str) -> str:
    """Parse duration (e.g. '300', '5m', '1h30m', '05:00', '00:05:00') to HH:MM:SS."""
    value = raw.strip()
    if not value:
        raise ValueError("Duration cannot be empty.")

    total_seconds: int | None = None

    if value.isdigit():
        total_seconds = int(value)
    elif match := _HMS_DURATION_RE.match(value):
        hours, minutes, seconds = (
            int(match.group("h")),
            int(match.group("m")),
            int(match.group("s")),
        )
        if minutes >= 60 or seconds >= 60:
            raise ValueError(f"Invalid HH:MM:SS duration: '{raw}'")
        total_seconds = hours * 3600 + minutes * 60 + seconds
    elif match := _MS_DURATION_RE.match(value):
        minutes, seconds = int(match.group("m")), int(match.group("s"))
        if seconds >= 60:
            raise ValueError(f"Invalid MM:SS duration: '{raw}'")
        total_seconds = minutes * 60 + seconds
    elif match := _UNIT_DURATION_RE.match(value):
        if any(match.group(unit) is not None for unit in ("h", "m", "s")):
            hours = int(match.group("h") or 0)
            minutes = int(match.group("m") or 0)
            seconds = int(match.group("s") or 0)
            total_seconds = hours * 3600 + minutes * 60 + seconds

    if total_seconds is None or total_seconds <= 0:
        raise ValueError(
            f"Invalid duration '{raw}'. Use positive seconds (e.g. '300'), "
            "units (e.g. '5m', '1h30m'), or 'HH:MM:SS' (e.g. '00:05:00')."
        )

    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def validate_section(raw: str) -> str:
    """Validate non-empty yt-dlp --download-sections specification."""
    value = raw.strip()
    if not value:
        raise ValueError("Section cannot be empty (e.g. '*00:01:00-00:06:00').")
    if value.startswith("-"):
        raise ValueError(f"Section cannot start with '-': '{raw}'")
    return value


def check_dependencies() -> str:
    """Verify .venv/bin/yt-dlp, ffmpeg, and 01_inbox/ are present."""
    if not YTDLP_BIN.is_file():
        raise FileNotFoundError(
            f"Missing yt-dlp binary at {YTDLP_BIN}. "
            "Run: python3 -m venv .venv && .venv/bin/pip install -U 'yt-dlp[default]'"
        )

    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        raise FileNotFoundError(
            "Missing required dependency 'ffmpeg' on PATH."
        )

    if not INBOX_DIR.is_dir():
        raise FileNotFoundError(
            f"Missing inbox directory: {INBOX_DIR}"
        )

    return ffmpeg_path


def is_youtube_url(url: str) -> bool:
    """Return True if the URL points to a YouTube domain."""
    host = (urlparse(url.strip()).hostname or "").lower()
    return any(
        host == domain or host.endswith(f".{domain}")
        for domain in YOUTUBE_DOMAINS
    )


def should_fallback_to_hls(
    url: str,
    audio_only: bool,
    section: str | None,
    explicit_format: str | None,
    return_code: int,
    output_text: str,
) -> bool:
    """Return True when a failed audio-only YouTube VOD section should retry via HLS 234."""
    if return_code == 0 or not audio_only or section is None:
        return False
    if explicit_format is not None or not is_youtube_url(url):
        return False
    lowered = output_text.lower()
    return any(token in lowered for token in ("403", "forbidden", "ffmpeg exited"))


def build_command(
    url: str,
    audio_only: bool,
    ffmpeg_path: str,
    duration: str | None = None,
    section: str | None = None,
    emit_meta: bool = False,
    format_spec: str | None = None,
) -> list[str]:
    """Build the yt-dlp command with non-overwrite protections."""
    if duration is not None and section is not None:
        raise ValueError("--duration and --section cannot be used together.")

    cmd = [
        str(YTDLP_BIN),
        "--no-overwrites",
        "--no-post-overwrites",
        "--ffmpeg-location",
        ffmpeg_path,
        "-o",
        str(WORKSPACE_ROOT / OUTPUT_TEMPLATE),
    ]

    cleaned_format = format_spec.strip() if format_spec and format_spec.strip() else None
    if cleaned_format:
        if cleaned_format.startswith("-"):
            raise ValueError(f"Format selector cannot start with '-': '{format_spec}'")
        cmd.extend(["-f", cleaned_format])
    elif not audio_only:
        cmd.extend(["-f", "bv*+ba/b"])

    if audio_only:
        cmd.extend(["-x", "--audio-format", "mp3", "--audio-quality", "0"])

    if duration is not None:
        normalized_duration = parse_duration(duration)
        cmd.extend(
            [
                "--hls-use-mpegts",
                "--downloader",
                "ffmpeg",
                "--downloader-args",
                f"ffmpeg_i:-t {normalized_duration}",
            ]
        )

    if section is not None:
        validated_section = validate_section(section)
        cmd.extend(["--download-sections", validated_section])

    if emit_meta:
        cmd.extend(["--no-quiet", "--print", META_PRINT_TEMPLATE])

    cmd.extend(["--", url])
    return cmd


def format_stream_date(
    release_date: str | None,
    upload_date: str | None,
    fallback_date: str,
) -> str:
    """Convert yt-dlp release_date/upload_date (YYYYMMDD) to YYYY-MM-DD."""
    for candidate in (release_date, upload_date):
        if candidate and (match := _YYYYMMDD_RE.match(candidate.strip())):
            return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
    return fallback_date


def format_streamer_title(uploader: str | None, title: str | None, fallback: str) -> str:
    """Format 'Uploader — Title' cleanly for INDEX.md."""
    clean = lambda s: " ".join(s.strip().splitlines()).replace("|", "/")
    up = clean(uploader) if uploader and uploader.strip() not in {"", "NA"} else ""
    ti = clean(title) if title and title.strip() not in {"", "NA"} else ""
    if up and ti:
        return f"{up} — {ti}"
    return ti or up or clean(fallback)


def format_capture_label(
    audio_only: bool,
    duration: str | None = None,
    section: str | None = None,
    format_used: str | None = None,
    used_hls_fallback: bool = False,
) -> str:
    """Summarize capture flags for the Capture column in INDEX.md."""
    mode = "`--audio-only` MP3" if audio_only else "`--video`"
    if used_hls_fallback:
        mode = f"{mode}, HLS fallback `234`"
    elif format_used and format_used.strip():
        mode = f"{mode}, fmt `{format_used.strip()}`"
    if duration:
        return f"`--duration {duration}` ({mode})"
    if section:
        return f"`--section {section}` ({mode})"
    return mode


def parse_meta_line(line: str) -> dict[str, str] | None:
    """Parse a __AXIOM_META__ line emitted by yt-dlp --print."""
    if not line.startswith(META_PREFIX):
        return None
    payload = line[len(META_PREFIX):].rstrip("\r\n")
    parts = payload.split("\t")
    if len(parts) < 5:
        return None
    return {
        "filepath": parts[0],
        "uploader": parts[1],
        "title": parts[2],
        "release_date": parts[3],
        "upload_date": parts[4],
    }


def upsert_index_content(
    content: str,
    stream_date: str,
    note: str,
    streamer_title: str,
    capture: str,
    source_url: str,
    filename: str,
) -> str:
    """Update an existing INDEX.md row for filename or append a new row.

    Expected columns:
    | Stream Date | Notes / Description | Streamer / Title | Capture | Source URL | File in 01_inbox/ |
    """
    clean_note = " ".join(note.strip().splitlines()).replace("|", "/")
    clean_title = " ".join(streamer_title.strip().splitlines()).replace("|", "/")
    target_token = f"`{filename}`"
    lines = content.splitlines()

    updated = False
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cells) >= 6 and cells[5] == target_token:
                cells[1] = clean_note
                line = "| " + " | ".join(cells) + " |"
                updated = True
        new_lines.append(line)

    if not updated:
        row = (
            f"| {stream_date} | {clean_note} | {clean_title} | "
            f"{capture} | {source_url} | {target_token} |"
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
    stream_date: str,
    note: str,
    streamer_title: str,
    capture: str,
    source_url: str,
    filename: str,
    index_path: Path = INDEX_FILE,
) -> None:
    """Read and update 01_inbox/INDEX.md with the downloaded clip's metadata."""
    existing = (
        index_path.read_text(encoding="utf-8")
        if index_path.is_file()
        else "# 01_inbox Clip Index\n"
    )
    updated = upsert_index_content(
        content=existing,
        stream_date=stream_date,
        note=note,
        streamer_title=streamer_title,
        capture=capture,
        source_url=source_url,
        filename=filename,
    )
    index_path.write_text(updated, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Download YouTube or Twitch media into 01_inbox/ via "
            ".venv/bin/yt-dlp and ffmpeg without overwriting existing files."
        )
    )
    parser.add_argument(
        "--url",
        required=True,
        help="YouTube or Twitch URL to download.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--audio-only",
        action="store_true",
        help="Extract best-quality MP3 audio (-x --audio-format mp3 --audio-quality 0).",
    )
    mode_group.add_argument(
        "--video",
        action="store_true",
        help="Download best video+audio merged via ffmpeg (default).",
    )
    range_group = parser.add_mutually_exclusive_group()
    range_group.add_argument(
        "--duration",
        default=None,
        help=(
            "Record a live stream for a fixed duration and exit cleanly "
            "(e.g. '300', '5m', or '00:05:00')."
        ),
    )
    range_group.add_argument(
        "--section",
        default=None,
        help=(
            "Clip a specific time range from a finished VOD or video via "
            "--download-sections (e.g. '*00:01:00-00:06:00')."
        ),
    )
    parser.add_argument(
        "--format",
        dest="format_spec",
        default=None,
        help=(
            "Optional yt-dlp format selector override "
            "(e.g. '234' or '234/ba[protocol*=m3u8]/ba')."
        ),
    )
    parser.add_argument(
        "--note",
        default=None,
        help="Optional description to log automatically into 01_inbox/INDEX.md.",
    )
    return parser.parse_args(argv)


def run_ytdlp(cmd: list[str], log_file) -> tuple[int, list[dict[str, str]], str]:
    """Execute yt-dlp, streaming output to stdout and log_file while capturing metadata."""
    meta_records: list[dict[str, str]] = []
    captured_lines: list[str] = []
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
        log_file.write(line)
        captured_lines.append(line)
        if parsed_meta := parse_meta_line(line):
            meta_records.append(parsed_meta)
            continue
        sys.stdout.write(line)
        sys.stdout.flush()
    return_code = process.wait()
    return return_code, meta_records, "".join(captured_lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        url = validate_url(args.url)
        ffmpeg_path = check_dependencies()
        normalized_duration = (
            parse_duration(args.duration) if args.duration is not None else None
        )
        validated_section = (
            validate_section(args.section) if args.section is not None else None
        )
        explicit_format = (
            args.format_spec.strip()
            if args.format_spec and args.format_spec.strip()
            else None
        )
        cmd = build_command(
            url=url,
            audio_only=args.audio_only,
            ffmpeg_path=ffmpeg_path,
            duration=normalized_duration,
            section=validated_section,
            emit_meta=args.note is not None,
            format_spec=explicit_format,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    timestamp = now_utc.strftime("%Y%m%d_%H%M%S")
    log_path = LOGS_DIR / f"fetch_media_{timestamp}.log"

    mode_label = "audio-only (mp3)" if args.audio_only else "video (best video+audio)"
    print(f"Mode: {mode_label}")
    if explicit_format is not None:
        print(f"Format: {explicit_format}")
    if normalized_duration is not None:
        print(f"Live capture duration: {normalized_duration}")
    if validated_section is not None:
        print(f"VOD section: {validated_section}")
    print(f"Output template: {OUTPUT_TEMPLATE}")
    print(f"Log file: {log_path.relative_to(WORKSPACE_ROOT)}")

    used_hls_fallback = False
    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"# fetch_media.py run at {timestamp} UTC\n")
        log_file.write(f"# Command: {shlex.join(cmd)}\n\n")
        log_file.flush()

        return_code, meta_records, combined_output = run_ytdlp(cmd, log_file)

        if should_fallback_to_hls(
            url=url,
            audio_only=args.audio_only,
            section=validated_section,
            explicit_format=explicit_format,
            return_code=return_code,
            output_text=combined_output,
        ):
            fallback_msg = (
                "[fallback] Audio-only VOD section failed (403/seek error); "
                f"retrying with HLS audio format '{HLS_AUDIO_FALLBACK_FORMAT}' "
                "(--download-sections + mp3)..."
            )
            print(fallback_msg)
            fallback_cmd = build_command(
                url=url,
                audio_only=True,
                ffmpeg_path=ffmpeg_path,
                duration=normalized_duration,
                section=validated_section,
                emit_meta=args.note is not None,
                format_spec=HLS_AUDIO_FALLBACK_FORMAT,
            )
            log_file.write(f"\n# {fallback_msg}\n")
            log_file.write(f"# Fallback command: {shlex.join(fallback_cmd)}\n\n")
            log_file.flush()

            return_code, meta_records, _ = run_ytdlp(fallback_cmd, log_file)
            used_hls_fallback = True

        log_file.write(f"\n# Exit code: {return_code}\n")

    if return_code == 0 and args.note is not None:
        fallback_date = now_utc.strftime("%Y-%m-%d")
        capture_label = format_capture_label(
            audio_only=args.audio_only,
            duration=normalized_duration,
            section=validated_section,
            format_used=explicit_format,
            used_hls_fallback=used_hls_fallback,
        )
        if meta_records:
            for meta in meta_records:
                filename = Path(meta["filepath"]).name
                stream_date = format_stream_date(
                    meta.get("release_date"),
                    meta.get("upload_date"),
                    fallback_date,
                )
                streamer_title = format_streamer_title(
                    meta.get("uploader"),
                    meta.get("title"),
                    fallback=Path(filename).stem,
                )
                update_index_file(
                    stream_date=stream_date,
                    note=args.note,
                    streamer_title=streamer_title,
                    capture=capture_label,
                    source_url=url,
                    filename=filename,
                )
            print(f"Updated index: {INDEX_FILE.relative_to(WORKSPACE_ROOT)}")
        else:
            print(
                "Warning: download succeeded but yt-dlp emitted no post-move filename; "
                "01_inbox/INDEX.md was not updated.",
                file=sys.stderr,
            )

    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
