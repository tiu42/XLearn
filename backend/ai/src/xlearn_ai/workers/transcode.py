"""Turning an uploaded video into an MP4 every browser plays (UC-16 2a): H.264 and AAC, at most
1080p, with the index at the start so it plays before it has all arrived. MP4 instead of the HLS
of 9.6 (21/12/2026). A file that is like that already is only repackaged, which takes seconds.

All of it blocks: call it from a thread.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from xlearn_ai.settings import get_settings

MAX_WIDTH, MAX_HEIGHT = 1920, 1080
# Above this the video is encoded again: it would not play smoothly on the office network.
MAX_COPY_BITRATE = 6_000_000
# The file comes from outside: only these containers (a playlist could name other files or
# addresses to open), only from the disk.
SAFE_INPUT = ("-protocol_whitelist", "file", "-format_whitelist", "mov,mp4,matroska,webm")


class VideoError(Exception):
    """The file cannot become a video, however often it is tried. ``code`` tells why."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Stopped(Exception):
    """Told to stop."""


@dataclass(frozen=True)
class Source:
    video_index: int
    audio_index: int | None
    duration_ms: int  # 0 when the file does not say
    copy_video: bool
    copy_audio: bool


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _is_film(stream: dict[str, Any]) -> bool:
    """Not the cover image some files carry."""
    attached = stream.get("disposition", {}).get("attached_pic")
    return stream.get("codec_type") == "video" and not attached


def probe(path: Path) -> Source:
    command = [get_settings().ffprobe_path, "-v", "error", *SAFE_INPUT]
    command += ["-show_format", "-show_streams", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, timeout=120, check=False)
    if result.returncode != 0:
        raise VideoError("UNREADABLE")
    found = json.loads(result.stdout)
    streams: list[dict[str, Any]] = found.get("streams", [])
    video = next((s for s in streams if _is_film(s)), None)
    if video is None:
        raise VideoError("NO_VIDEO")
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    info = found.get("format", {})
    seconds = _number(info.get("duration")) or _number(video.get("duration"))
    bitrate = _number(video.get("bit_rate")) or _number(info.get("bit_rate"))
    return Source(
        video_index=video["index"],
        audio_index=audio["index"] if audio else None,
        duration_ms=round(seconds * 1000),
        copy_video=(
            video.get("codec_name") == "h264"
            and video.get("pix_fmt") in ("yuv420p", "yuvj420p")
            and video.get("width", 0) <= MAX_WIDTH
            and video.get("height", 0) <= MAX_HEIGHT
            and 0 < bitrate <= MAX_COPY_BITRATE
        ),
        copy_audio=audio is not None and audio.get("codec_name") == "aac",
    )


def _arguments(source: Source, path: Path, target: Path) -> list[str]:
    arguments = [get_settings().ffmpeg_path, "-v", "error", "-nostdin", "-y"]
    arguments += [*SAFE_INPUT, "-i", str(path), "-map", f"0:{source.video_index}"]
    if source.copy_video:
        arguments += ["-c:v", "copy"]
    else:
        scale = (
            f"scale=w='min({MAX_WIDTH},iw)':h='min({MAX_HEIGHT},ih)'"
            ":force_original_aspect_ratio=decrease:force_divisible_by=2"
        )
        arguments += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-vf", scale]
        arguments += ["-maxrate", "5M", "-bufsize", "10M", "-pix_fmt", "yuv420p", "-fpsmax", "30"]
    if source.audio_index is not None:
        arguments += ["-map", f"0:{source.audio_index}"]
        arguments += (
            ["-c:a", "copy"] if source.copy_audio else ["-c:a", "aac", "-b:a", "128k", "-ac", "2"]
        )
    # Where and with what it was filmed is nobody's business.
    arguments += ["-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart"]
    return [*arguments, "-progress", "pipe:1", "-nostats", "-f", "mp4", str(target)]


def transcode(
    path: Path, target: Path, *, on_progress: Callable[[int], None], stop: threading.Event
) -> int:
    """Writes the MP4 to ``target``; returns its length in ms. ``on_progress`` gets 0–99."""
    source = probe(path)
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            _arguments(source, path, target), stdout=subprocess.PIPE, stderr=errors, text=True
        )
        try:
            assert process.stdout is not None
            for line in process.stdout:  # a few lines every half second
                if stop.is_set():
                    raise Stopped
                name, _, value = line.strip().partition("=")
                if name == "out_time_us" and value.isdigit() and source.duration_ms:
                    on_progress(min(99, int(value) // (source.duration_ms * 10)))
            code = process.wait()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            if process.stdout is not None:
                process.stdout.close()
        if code != 0:
            errors.seek(0)
            detail = errors.read()[-2000:].decode(errors="replace")
            raise RuntimeError(f"ffmpeg exited with {code}: {detail}")
    duration_ms = probe(target).duration_ms
    if duration_ms <= 0:
        raise VideoError("UNREADABLE")
    return duration_ms
