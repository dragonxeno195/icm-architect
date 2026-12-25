#!/usr/bin/env python3
"""Download YouTube or Twitch media into 01_inbox/ without overwriting files.

Supports full downloads, timed live-stream captures (--duration), and finished
VOD section clipping (--section) using .venv/bin/yt-dlp and system ffmpeg.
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
LOGS_DIR = WORKSPACE_ROOT / "logs"
OUTPUT_TEMPLATE = "01_inbox/%(uploader)s - %(title)s [%(id)s].%(ext)s"
ALLOWED_DOMAINS = ("youtube.com", "youtu.be", "twitch.tv")

_UNIT_DURATION_RE = re.compile(
    r"^(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>\d+)s)?$",
    re.IGNORECASE,
)
_HMS_DURATION_RE = re.compile(r"^(?P<h>\d+):(?P<m>\d{2}):(?P<s>\d{2})$")
_MS_DURATION_RE = re.compile(r"^(?P<m>\d+):(?P<s>\d{2})$")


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


def build_command(
    url: str,
    audio_only: bool,
    ffmpeg_path: str,
    duration: str | None = None,
    section: str | None = None,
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

    if audio_only:
        cmd.extend(["-x", "--audio-format", "mp3", "--audio-quality", "0"])
    else:
        cmd.extend(["-f", "bv*+ba/b"])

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

    cmd.extend(["--", url])
    return cmd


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
    return parser.parse_args(argv)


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
        cmd = build_command(
            url=url,
            audio_only=args.audio_only,
            ffmpeg_path=ffmpeg_path,
            duration=normalized_duration,
            section=validated_section,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    log_path = LOGS_DIR / f"fetch_media_{timestamp}.log"

    mode_label = "audio-only (mp3)" if args.audio_only else "video (best video+audio)"
    print(f"Mode: {mode_label}")
    if normalized_duration is not None:
        print(f"Live capture duration: {normalized_duration}")
    if validated_section is not None:
        print(f"VOD section: {validated_section}")
    print(f"Output template: {OUTPUT_TEMPLATE}")
    print(f"Log file: {log_path.relative_to(WORKSPACE_ROOT)}")

    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"# fetch_media.py run at {timestamp} UTC\n")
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

    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
