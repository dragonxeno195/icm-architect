#!/usr/bin/env python3
"""Modular, non-destructive audio cleaning tool powered by stdlib Python and ffmpeg.

Every filter is independent and user-selectable (run none, one, any combination,
or all). Original input files are never modified or overwritten (-n).

Available filters:
  --cut-pauses            Remove long silences (CapCut-style auto-cut).
  --strip-tts             Hook/stub for TTS donation message removal; accepts
                          --tts-ranges <file> for explicit timestamp cuts until
                          Phase 2 ASR/diarization is wired.
  --spikes extract|remove Two-mode loud spike handling:
                            extract: isolate loud spikes into one output clip
                            remove:  tame loud spikes with compressor + limiter
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = WORKSPACE_ROOT / "logs"
DEFAULT_FFMPEG = Path("/usr/bin/ffmpeg")
DEFAULT_FFPROBE = Path("/usr/bin/ffprobe")
PROTECTED_NAMES = {"CONTEXT.md", "INDEX.md", ".gitkeep"}

# FFmpeg acompressor / alimiter bounds (linear amplitude, NOT dB)
ACOMPRESSOR_MIN_LINEAR = 0.000976563
ALIMITER_MIN_LINEAR = 0.0625

_PTS_TIME_RE = re.compile(r"pts_time:(-?\d+(?:\.\d+)?)")
_PEAK_LEVEL_RE = re.compile(
    r"lavfi\.astats\.Overall\.Peak_level=([^\s]+)"
)
_HMS_RE = re.compile(r"^(?P<h>\d+):(?P<m>\d{2}):(?P<s>\d{2}(?:\.\d+)?)$")
_MS_RE = re.compile(r"^(?P<m>\d+):(?P<s>\d{2}(?:\.\d+)?)$")
_NUM_RE = re.compile(r"^\d+(?:\.\d+)?$")


def db_to_linear(db_value: float, *, min_linear: float = 0.0, max_linear: float = 1.0) -> float:
    """Convert a decibel value to clamped linear amplitude."""
    linear = math.pow(10.0, db_value / 20.0)
    return max(min_linear, min(max_linear, linear))


def parse_timestamp_seconds(raw: str) -> float:
    """Parse seconds ('12.5') or '[HH:]MM:SS[.ms]' into float seconds."""
    value = raw.strip()
    if _NUM_RE.match(value):
        return float(value)
    if match := _HMS_RE.match(value):
        h, m, s = int(match.group("h")), int(match.group("m")), float(match.group("s"))
        if m >= 60 or s >= 60:
            raise ValueError(f"Invalid HH:MM:SS timestamp: '{raw}'")
        return h * 3600 + m * 60 + s
    if match := _MS_RE.match(value):
        m, s = int(match.group("m")), float(match.group("s"))
        if s >= 60:
            raise ValueError(f"Invalid MM:SS timestamp: '{raw}'")
        return m * 60 + s
    raise ValueError(f"Invalid timestamp '{raw}'. Expected seconds or [HH:]MM:SS[.ms].")


def resolve_binary(preferred: Path, name: str) -> str:
    """Return preferred binary path or fall back to PATH lookup."""
    if preferred.is_file():
        return str(preferred)
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"Missing required dependency '{name}' ({preferred}).")


def validate_workspace_path(raw_path: str, *, label: str, check_exists: bool) -> Path:
    """Ensure a path stays strictly inside /home/aiagent/workspace."""
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = WORKSPACE_ROOT / candidate
    resolved = candidate.resolve()

    if not resolved.is_relative_to(WORKSPACE_ROOT.resolve()) or resolved == WORKSPACE_ROOT.resolve():
        raise ValueError(f"{label} must be inside {WORKSPACE_ROOT}: {raw_path}")
    if resolved.name in PROTECTED_NAMES:
        raise ValueError(f"Refusing to use protected workspace file as {label}: {resolved.name}")
    if check_exists and not resolved.is_file():
        raise FileNotFoundError(f"{label} not found: {resolved}")
    return resolved


def resolve_output_path(
    input_path: Path,
    suffix: str,
    explicit_output: str | None,
    *,
    check_not_exists: bool = True,
) -> Path:
    """Compute a non-destructive output path inside /home/aiagent/workspace."""
    if explicit_output is not None:
        output_path = validate_workspace_path(
            explicit_output,
            label="Output path",
            check_exists=False,
        )
    else:
        if not suffix or "/" in suffix or "\\" in suffix or ".." in suffix:
            raise ValueError(
                f"Invalid --suffix '{suffix}'. Use a non-empty filename suffix without path separators."
            )
        output_path = input_path.with_name(f"{input_path.stem}{suffix}{input_path.suffix}")
        output_path = output_path.resolve()

    if output_path == input_path.resolve():
        raise ValueError("Output path matches input path; refusing to overwrite original.")
    if check_not_exists and output_path.exists():
        raise FileExistsError(
            f"Output file already exists (refusing to overwrite): {output_path}"
        )
    return output_path


def codec_args_for_path(path: Path) -> list[str]:
    """Select clean audio-only encoding args based on output extension."""
    ext = path.suffix.lower()
    if ext == ".mp3":
        return ["-vn", "-c:a", "libmp3lame", "-q:a", "0"]
    if ext == ".wav":
        return ["-vn", "-c:a", "pcm_s16le"]
    if ext == ".flac":
        return ["-vn", "-c:a", "flac"]
    if ext in {".m4a", ".mp4"}:
        return ["-vn", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    return ["-vn"]


def merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Sort and merge overlapping or adjacent (start, end) intervals."""
    valid = sorted((s, e) for s, e in intervals if e > s)
    if not valid:
        return []
    merged: list[tuple[float, float]] = [valid[0]]
    for start, end in valid[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def parse_tts_ranges_text(text: str) -> list[tuple[float, float]]:
    """Parse TTS timestamp ranges from JSON or line-based 'start-end' text."""
    stripped = text.strip()
    if not stripped:
        return []

    raw_pairs: list[tuple[float, float]] = []
    if stripped.startswith("["):
        data = json.loads(stripped)
        if not isinstance(data, list):
            raise ValueError("JSON --tts-ranges must be a list of [start, end] pairs.")
        for item in data:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                s = float(item[0]) if isinstance(item[0], (int, float)) else parse_timestamp_seconds(str(item[0]))
                e = float(item[1]) if isinstance(item[1], (int, float)) else parse_timestamp_seconds(str(item[1]))
            elif isinstance(item, dict) and "start" in item and "end" in item:
                s = float(item["start"]) if isinstance(item["start"], (int, float)) else parse_timestamp_seconds(str(item["start"]))
                e = float(item["end"]) if isinstance(item["end"], (int, float)) else parse_timestamp_seconds(str(item["end"]))
            else:
                raise ValueError(f"Invalid JSON range entry: {item!r}")
            if e <= s or s < 0:
                raise ValueError(f"Invalid TTS range ({s}, {e}); require 0 <= start < end.")
            raw_pairs.append((s, e))
    else:
        for line_no, raw_line in enumerate(stripped.splitlines(), start=1):
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            if "-" not in line:
                raise ValueError(
                    f"Line {line_no} in --tts-ranges must be 'start-end' (got {raw_line!r})."
                )
            left, right = line.split("-", 1)
            s = parse_timestamp_seconds(left)
            e = parse_timestamp_seconds(right)
            if e <= s or s < 0:
                raise ValueError(
                    f"Line {line_no} has invalid TTS range ({s}, {e}); require 0 <= start < end."
                )
            raw_pairs.append((s, e))

    return merge_intervals(raw_pairs)


def detect_tts_ranges(input_path: Path, ranges_file: Path | None) -> tuple[list[tuple[float, float]], str | None]:
    """Hook for TTS donation message detection & removal.

    If `ranges_file` is supplied, loads explicit timestamp ranges to strip.
    Otherwise returns an empty list plus a stub notice explaining what is
    needed for automated detection (Phase 2 ASR/diarization).
    """
    if ranges_file is not None:
        text = ranges_file.read_text(encoding="utf-8")
        return parse_tts_ranges_text(text), None

    notice = (
        f"[stub] --strip-tts: automatic TTS voice/alert-chime detection on '{input_path.name}' "
        "is not reliable with stdlib Python + ffmpeg alone. Wire Phase 2 ASR/diarization "
        "(e.g., Whisper transcript + donation chime/voice classifier) into detect_tts_ranges(), "
        "or pass --tts-ranges <file> with explicit 'start-end' timestamps to cut."
    )
    return [], notice


def build_cut_pauses_filter(silence_db: float, min_pause: float, pause_pad: float) -> str:
    """Build FFmpeg silenceremove filter string for CapCut-style pause cutting."""
    if silence_db > 0:
        raise ValueError(f"--silence-db must be <= 0 dB (got {silence_db}).")
    if min_pause <= 0:
        raise ValueError(f"--min-pause must be > 0 seconds (got {min_pause}).")
    if pause_pad < 0 or pause_pad >= min_pause:
        raise ValueError(
            f"--pause-pad must be >= 0 and < --min-pause ({min_pause}) (got {pause_pad})."
        )
    return (
        "silenceremove="
        f"start_periods=1:start_duration=0.05:start_threshold={silence_db:g}dB:"
        f"start_silence={pause_pad:g}:"
        f"stop_periods=-1:stop_duration={min_pause:g}:stop_threshold={silence_db:g}dB:"
        f"stop_silence={pause_pad:g}:detection=rms"
    )


def build_strip_tts_filter(ranges: list[tuple[float, float]]) -> str:
    """Build FFmpeg aselect filter that removes explicit TTS time ranges."""
    merged = merge_intervals(ranges)
    if not merged:
        raise ValueError("Cannot build --strip-tts filter from empty ranges.")
    terms = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in merged)
    return f"aselect='not({terms})',asetpts=N/SR/TB"


def build_spike_remove_filter(spike_db: float, spike_target_db: float) -> str:
    """Build FFmpeg compressor + limiter chain to tame loud spikes.

    Uses linear amplitude values because FFmpeg acompressor (threshold) and
    alimiter (limit) expect linear floats, not dB strings.
    """
    if spike_db > 0:
        raise ValueError(f"--spike-db must be <= 0 dB (got {spike_db}).")
    if spike_target_db > 0:
        raise ValueError(f"--spike-target-db must be <= 0 dB (got {spike_target_db}).")

    comp_threshold = db_to_linear(spike_target_db, min_linear=ACOMPRESSOR_MIN_LINEAR, max_linear=1.0)
    limit_db = min(spike_db, spike_target_db + 3.0)
    limiter_limit = db_to_linear(limit_db, min_linear=ALIMITER_MIN_LINEAR, max_linear=1.0)

    return (
        f"acompressor=threshold={comp_threshold:.6f}:ratio=8:attack=5:release=120:makeup=1,"
        f"alimiter=limit={limiter_limit:.6f}:attack=3:release=50:level=false"
    )


def build_spike_analysis_command(ffmpeg_path: str, input_path: Path) -> list[str]:
    """Build Pass 1 FFmpeg command to scan per-window peak levels (dBFS)."""
    return [
        ffmpeg_path,
        "-hide_banner",
        "-loglevel",
        "info",
        "-i",
        str(input_path),
        "-af",
        "astats=metadata=1:reset=5,ametadata=print:key=lavfi.astats.Overall.Peak_level",
        "-f",
        "null",
        "-",
    ]


def parse_peak_levels(stderr_text: str) -> list[tuple[float, float]]:
    """Parse (pts_time, peak_db) pairs emitted by astats + ametadata."""
    samples: list[tuple[float, float]] = []
    current_pts: float | None = None
    for line in stderr_text.splitlines():
        if pts_match := _PTS_TIME_RE.search(line):
            current_pts = float(pts_match.group(1))
        elif peak_match := _PEAK_LEVEL_RE.search(line):
            if current_pts is None:
                continue
            raw_val = peak_match.group(1).strip().lower()
            if raw_val in {"-inf", "-infinity", "nan"}:
                peak_db = float("-inf")
            else:
                try:
                    peak_db = float(raw_val)
                except ValueError:
                    continue
            samples.append((current_pts, peak_db))
            current_pts = None
    return samples


def extract_spike_intervals(
    samples: list[tuple[float, float]],
    spike_db: float,
    min_dur: float,
    pad: float,
    total_dur: float | None = None,
) -> list[tuple[float, float]]:
    """Group peak samples >= spike_db into padded, merged (start, end) intervals."""
    if not samples:
        return []
    raw_intervals: list[tuple[float, float]] = []
    seg_start: float | None = None
    seg_end: float | None = None

    for idx, (pts, peak_db) in enumerate(samples):
        step = (samples[idx + 1][0] - pts) if idx + 1 < len(samples) else 0.025
        frame_end = pts + max(0.0, step)
        if peak_db >= spike_db:
            if seg_start is None:
                seg_start = pts
            seg_end = frame_end
        else:
            if seg_start is not None and seg_end is not None:
                if seg_end - seg_start >= min_dur:
                    raw_intervals.append((seg_start, seg_end))
                seg_start = None
                seg_end = None

    if seg_start is not None and seg_end is not None and seg_end - seg_start >= min_dur:
        raw_intervals.append((seg_start, seg_end))

    padded: list[tuple[float, float]] = []
    for start, end in raw_intervals:
        p_start = max(0.0, start - pad)
        p_end = end + pad
        if total_dur is not None:
            p_end = min(total_dur, p_end)
        if p_end > p_start:
            padded.append((p_start, p_end))

    return merge_intervals(padded)


def build_single_pass_command(
    ffmpeg_path: str,
    input_path: Path,
    output_path: Path,
    audio_filters: list[str],
) -> list[str]:
    """Build a single-pass non-destructive FFmpeg command from chained -af filters."""
    cmd = [
        ffmpeg_path,
        "-n",
        "-hide_banner",
        "-loglevel",
        "warning",
        "-stats",
        "-i",
        str(input_path),
    ]
    if audio_filters:
        cmd.extend(["-af", ",".join(audio_filters)])
    cmd.extend(codec_args_for_path(output_path))
    cmd.append(str(output_path))
    return cmd


def build_spike_extract_command(
    ffmpeg_path: str,
    input_path: Path,
    output_path: Path,
    intervals: list[tuple[float, float]],
    post_filters: list[str] | None = None,
) -> list[str]:
    """Build Pass 2 FFmpeg command to trim and concatenate spike intervals."""
    merged = merge_intervals(intervals)
    if not merged:
        raise ValueError("No loud spike intervals to extract.")

    parts: list[str] = []
    labels: list[str] = []
    for idx, (start, end) in enumerate(merged):
        label = f"s{idx}"
        labels.append(f"[{label}]")
        parts.append(f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[{label}]")

    if len(labels) == 1:
        stream_label = labels[0]
    else:
        parts.append(f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1[cat]")
        stream_label = "[cat]"

    map_target = stream_label
    if post_filters:
        parts.append(f"{stream_label}{','.join(post_filters)}[out]")
        map_target = "[out]"

    cmd = [
        ffmpeg_path,
        "-n",
        "-hide_banner",
        "-loglevel",
        "warning",
        "-stats",
        "-i",
        str(input_path),
        "-filter_complex",
        ";".join(parts),
        "-map",
        map_target,
    ]
    cmd.extend(codec_args_for_path(output_path))
    cmd.append(str(output_path))
    return cmd


def probe_duration(ffprobe_path: str, input_path: Path) -> float | None:
    """Return media duration in seconds via ffprobe, or None if unavailable."""
    proc = subprocess.run(
        [
            ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(input_path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Modular, non-destructive audio cleaning tool powered by stdlib Python "
            "and ffmpeg. Run none, one, any combination, or all cleaning filters."
        )
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to the input media file inside /home/aiagent/workspace.",
    )
    out_group = parser.add_mutually_exclusive_group()
    out_group.add_argument(
        "--suffix",
        default="_clean",
        help="Filename suffix for cleaned output alongside input (default: '_clean').",
    )
    out_group.add_argument(
        "--output",
        default=None,
        help="Optional explicit output path inside /home/aiagent/workspace.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned ffmpeg command(s) without executing or writing files.",
    )

    pause_group = parser.add_argument_group("Long pause removal")
    pause_group.add_argument(
        "--cut-pauses",
        action="store_true",
        help="Remove long silent pauses (CapCut-style auto-cut via silenceremove).",
    )
    pause_group.add_argument(
        "--silence-db",
        type=float,
        default=-35.0,
        help="Silence threshold in dBFS (default: -35.0).",
    )
    pause_group.add_argument(
        "--min-pause",
        type=float,
        default=0.7,
        help="Minimum silence duration in seconds to cut (default: 0.7).",
    )
    pause_group.add_argument(
        "--pause-pad",
        type=float,
        default=0.15,
        help="Seconds of natural silence to keep around cuts (default: 0.15).",
    )

    tts_group = parser.add_argument_group("TTS message removal (hook/stub)")
    tts_group.add_argument(
        "--strip-tts",
        action="store_true",
        help=(
            "Strip TTS donation messages (stub unless --tts-ranges is provided; "
            "automated detection awaits Phase 2 ASR/diarization)."
        ),
    )
    tts_group.add_argument(
        "--tts-ranges",
        default=None,
        help="Optional JSON or text file of 'start-end' ranges to cut for --strip-tts.",
    )

    spike_group = parser.add_argument_group("Loud spike handling (two modes)")
    spike_group.add_argument(
        "--spikes",
        choices=("extract", "remove"),
        default=None,
        help=(
            "'extract' isolates loud spikes into one clip for reaction compilations; "
            "'remove' tames spikes with compressor + limiter for vocal/music prep."
        ),
    )
    spike_group.add_argument(
        "--spike-db",
        type=float,
        default=-6.0,
        help="Peak threshold in dBFS defining a loud spike (default: -6.0).",
    )
    spike_group.add_argument(
        "--spike-pad",
        type=float,
        default=0.5,
        help="Seconds of padding before/after each spike in extract mode (default: 0.5).",
    )
    spike_group.add_argument(
        "--spike-min-dur",
        type=float,
        default=0.15,
        help="Minimum spike duration in seconds in extract mode (default: 0.15).",
    )
    spike_group.add_argument(
        "--spike-target-db",
        type=float,
        default=-12.0,
        help="Compression threshold target in dBFS for --spikes remove (default: -12.0).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.cut_pauses and not args.strip_tts and args.spikes is None:
        print("No cleaning filters selected; nothing to do.")
        return 0

    try:
        ffmpeg_path = resolve_binary(DEFAULT_FFMPEG, "ffmpeg")
        input_path = validate_workspace_path(args.input, label="Input file", check_exists=True)
        output_path = resolve_output_path(
            input_path,
            suffix=args.suffix,
            explicit_output=args.output,
            check_not_exists=True,
        )
        tts_ranges_path = (
            validate_workspace_path(args.tts_ranges, label="--tts-ranges file", check_exists=True)
            if args.tts_ranges is not None
            else None
        )

        # Build modular filters and validate thresholds early
        af_filters: list[str] = []
        tts_notice: str | None = None

        if args.strip_tts:
            tts_ranges, tts_notice = detect_tts_ranges(input_path, tts_ranges_path)
            if tts_ranges:
                af_filters.append(build_strip_tts_filter(tts_ranges))

        if args.cut_pauses:
            af_filters.append(
                build_cut_pauses_filter(
                    silence_db=args.silence_db,
                    min_pause=args.min_pause,
                    pause_pad=args.pause_pad,
                )
            )

        if args.spikes == "remove":
            af_filters.append(
                build_spike_remove_filter(
                    spike_db=args.spike_db,
                    spike_target_db=args.spike_target_db,
                )
            )

        if args.spikes == "extract":
            if args.spike_db > 0:
                raise ValueError(f"--spike-db must be <= 0 dB (got {args.spike_db}).")
            if args.spike_pad < 0:
                raise ValueError(f"--spike-pad must be >= 0 seconds (got {args.spike_pad}).")
            if args.spike_min_dur <= 0:
                raise ValueError(f"--spike-min-dur must be > 0 seconds (got {args.spike_min_dur}).")
    except (ValueError, FileNotFoundError, FileExistsError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if tts_notice:
        print(tts_notice)

    active_steps: list[str] = []
    if args.cut_pauses:
        active_steps.append(
            f"cut-pauses ({args.silence_db:g}dB, min={args.min_pause:g}s, pad={args.pause_pad:g}s)"
        )
    if args.strip_tts:
        active_steps.append("strip-tts (ranges)" if tts_ranges_path else "strip-tts (stub)")
    if args.spikes == "remove":
        active_steps.append(f"spikes:remove (spike={args.spike_db:g}dB, target={args.spike_target_db:g}dB)")
    elif args.spikes == "extract":
        active_steps.append(
            f"spikes:extract (spike>={args.spike_db:g}dB, min={args.spike_min_dur:g}s, pad={args.spike_pad:g}s)"
        )

    print(f"Input:   {input_path.relative_to(WORKSPACE_ROOT)}")
    print(f"Output:  {output_path.relative_to(WORKSPACE_ROOT)}")
    print(f"Filters: {', '.join(active_steps)}")

    if args.spikes != "extract" and not af_filters:
        print("No active audio filters to run (stub-only mode); no output file written.")
        return 0

    if args.dry_run:
        print("Mode:    dry-run (no files or logs will be written)")
        if args.spikes == "extract":
            pass1 = build_spike_analysis_command(ffmpeg_path, input_path)
            template_pass2 = build_spike_extract_command(
                ffmpeg_path,
                input_path,
                output_path,
                intervals=[(0.0, 1.0)],
                post_filters=af_filters or None,
            )
            print(f"[plan pass 1 - analyze peaks] {shlex.join(pass1)}")
            print(
                "[plan pass 2 - extract template (actual ranges come from pass 1)] "
                f"{shlex.join(template_pass2)}"
            )
        else:
            cmd = build_single_pass_command(ffmpeg_path, input_path, output_path, af_filters)
            print(f"[plan] {shlex.join(cmd)}")
        return 0

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    log_path = LOGS_DIR / f"clean_audio_{timestamp}.log"
    print(f"Log:     {log_path.relative_to(WORKSPACE_ROOT)}")

    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"# clean_audio.py run at {timestamp} UTC\n")
        log_file.write(f"# Filters: {', '.join(active_steps)}\n\n")
        if tts_notice:
            log_file.write(f"# {tts_notice}\n\n")

        if args.spikes == "extract":
            pass1_cmd = build_spike_analysis_command(ffmpeg_path, input_path)
            log_file.write(f"# Pass 1: {shlex.join(pass1_cmd)}\n")
            log_file.flush()
            pass1 = subprocess.run(pass1_cmd, capture_output=True, text=True)
            log_file.write(pass1.stderr + "\n")
            if pass1.returncode != 0:
                print(pass1.stderr, file=sys.stderr)
                log_file.write(f"# Pass 1 exit code: {pass1.returncode}\n")
                return pass1.returncode

            ffprobe_path = resolve_binary(DEFAULT_FFPROBE, "ffprobe")
            total_dur = probe_duration(ffprobe_path, input_path)
            samples = parse_peak_levels(pass1.stderr)
            intervals = extract_spike_intervals(
                samples=samples,
                spike_db=args.spike_db,
                min_dur=args.spike_min_dur,
                pad=args.spike_pad,
                total_dur=total_dur,
            )
            if not intervals:
                msg = (
                    f"No loud spikes detected >= {args.spike_db:g}dB "
                    f"(min duration {args.spike_min_dur:g}s); no output written."
                )
                print(msg)
                log_file.write(f"# {msg}\n")
                return 0

            print(f"Detected {len(intervals)} spike segment(s).")
            cmd = build_spike_extract_command(
                ffmpeg_path=ffmpeg_path,
                input_path=input_path,
                output_path=output_path,
                intervals=intervals,
                post_filters=af_filters or None,
            )
        else:
            cmd = build_single_pass_command(ffmpeg_path, input_path, output_path, af_filters)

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
