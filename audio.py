"""Audio-only downloads (MP3, M4A, WAV, OPUS) using yt-dlp and FFmpeg."""

from __future__ import annotations

import subprocess
from functools import lru_cache
from typing import Any

from rich.console import Console

from downloader import DownloadResult, output_template, run_download, safe_filename
from metadata import MediaError, load_media, validate_url

AUDIO_FORMATS = ("mp3", "m4a", "wav", "opus")
AUDIO_QUALITIES = ("128", "192", "256", "320")  # kbps
DEFAULT_FORMAT = "mp3"
DEFAULT_QUALITY = "192"

# FFmpeg encoder needed for each output format
_ENCODERS = {"mp3": "libmp3lame", "m4a": "aac", "wav": "pcm_s16le", "opus": "libopus"}


@lru_cache(maxsize=1)
def supported_formats() -> tuple[str, ...]:
    """Audio formats this machine's FFmpeg can actually produce."""
    try:
        output = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return AUDIO_FORMATS  # cannot tell; let FFmpeg report problems if any
    available = {line.split()[1] for line in output.splitlines() if len(line.split()) > 1}
    return tuple(fmt for fmt in AUDIO_FORMATS if _ENCODERS[fmt] in available)


def check_choices(fmt: str, quality: str) -> tuple[str, str]:
    fmt, quality = fmt.lower().strip(), str(quality).lower().strip().removesuffix("k")
    if fmt not in AUDIO_FORMATS:
        raise MediaError(f"Unsupported audio format '{fmt}'. Choose from: {', '.join(AUDIO_FORMATS)}.")
    if fmt not in supported_formats():
        raise MediaError(f"Your FFmpeg build cannot create {fmt.upper()} files (encoder {_ENCODERS[fmt]} missing).")
    if quality not in AUDIO_QUALITIES:
        raise MediaError(f"Unsupported audio quality '{quality}'. Choose from: {', '.join(AUDIO_QUALITIES)} (kbps).")
    return fmt, quality


def audio_options(fmt: str = DEFAULT_FORMAT, quality: str = DEFAULT_QUALITY) -> dict[str, Any]:
    """yt-dlp options that download the best audio and convert it with FFmpeg."""
    fmt, quality = check_choices(fmt, quality)
    extract: dict[str, Any] = {"key": "FFmpegExtractAudio", "preferredcodec": fmt}
    if fmt != "wav":  # WAV is uncompressed, so bitrate does not apply
        extract["preferredquality"] = quality
    return {"format": "bestaudio/best", "postprocessors": [extract]}


def download_audio(
    url: str,
    fmt: str = DEFAULT_FORMAT,
    quality: str = DEFAULT_QUALITY,
    filename: str | None = None,
    info: dict[str, Any] | None = None,
    console: Console | None = None,
) -> DownloadResult:
    """Download only the audio of a video to the Downloads folder."""
    url = validate_url(url)
    options = audio_options(fmt, quality)  # validate choices before any network access
    if info is None:
        info = load_media(url)
    options["outtmpl"] = output_template(safe_filename(filename))
    return run_download(url, options, console)
