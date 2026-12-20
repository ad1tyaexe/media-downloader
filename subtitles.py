"""Subtitle downloading (manual subtitles and automatic captions, SRT or VTT)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from rich.console import Console

from downloader import DownloadResult, run_download
from metadata import MediaError, list_subtitles, load_media, validate_url

SUBTITLE_FORMATS = ("srt", "vtt")


def subtitle_options(languages: list[str], fmt: str, automatic: bool) -> dict[str, Any]:
    """yt-dlp options that fetch only subtitles (the video is not downloaded)."""
    if fmt not in SUBTITLE_FORMATS:
        raise MediaError(f"Unsupported subtitle format '{fmt}'. Choose SRT or VTT.")
    return {
        "skip_download": True,
        "writesubtitles": not automatic,
        "writeautomaticsub": automatic,
        # yt-dlp reads these as regular expressions, so match each code literally
        "subtitleslangs": [re.escape(lang) for lang in languages],
        "subtitlesformat": f"{fmt}/best",
        "postprocessors": [
            {"key": "FFmpegSubtitlesConvertor", "format": fmt, "when": "before_dl"}
        ],
        "outtmpl": "%(title).180B.%(ext)s",
    }


def download_subtitles(
    url: str,
    languages: list[str],
    fmt: str = "srt",
    automatic: bool = False,
    info: dict[str, Any] | None = None,
    console: Console | None = None,
) -> DownloadResult:
    """Download subtitles in the given languages.

    With automatic=False only subtitles written by people are used; with
    automatic=True only automatic captions are used.
    """
    url = validate_url(url)
    fmt = fmt.lower().strip().lstrip(".")
    if not languages:
        raise MediaError("Choose at least one subtitle language.")
    if info is None:
        info = load_media(url)

    available = list_subtitles(info)["auto" if automatic else "manual"]
    kind = "automatic captions" if automatic else "manual subtitles"
    if not available:
        other_exists = bool(list_subtitles(info)["manual" if automatic else "auto"])
        raise MediaError(f"This media has no {kind}." + (" Try the other type." if other_exists else ""))
    unknown = [lang for lang in languages if lang not in available]
    if unknown:
        raise MediaError(
            f"No {kind} in: {', '.join(unknown)}. Available: {', '.join(sorted(available))}"
        )

    result = run_download(url, subtitle_options(languages, fmt, automatic), console)
    result.files = _subtitle_files(result.info)
    if not result.files:
        raise MediaError("The subtitles could not be downloaded.")
    return result


def _subtitle_files(info: dict[str, Any]) -> list[Path]:
    files = []
    for sub in (info.get("requested_subtitles") or {}).values():
        if sub.get("filepath") and Path(sub["filepath"]).exists():
            files.append(Path(sub["filepath"]))
    return files
