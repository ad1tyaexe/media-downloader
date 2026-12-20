"""Video downloading and the shared download engine used by every download type."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yt_dlp
from rich.console import Console
from rich.markup import escape
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.table import Column

from metadata import MediaError, QuietLogger, load_media, media_errors, validate_url, video_resolutions

# Extensions people may type at the end of a custom filename; yt-dlp adds the real one.
_KNOWN_EXTENSIONS = {
    ".mp4", ".mkv", ".webm", ".mov", ".mp3", ".m4a", ".wav", ".opus", ".srt", ".vtt",
}

_PROCESSING_LABELS = {
    "Merger": "Merging video and audio",
    "ExtractAudio": "Converting audio",
    "FFmpegExtractAudio": "Converting audio",
    "FFmpegSubtitlesConvertor": "Converting subtitles",
    "FFmpegVideoRemuxer": "Remuxing video",
}


@dataclass
class DownloadResult:
    files: list[Path] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def downloads_dir() -> Path:
    """The user's Downloads folder (created if it does not exist)."""
    path = Path.home() / "Downloads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_filename(name: str | None) -> str | None:
    """Make a user-typed filename safe: no folders, no template codes, no extension."""
    if name is None or not name.strip():
        return None
    cleaned = yt_dlp.utils.sanitize_filename(name.strip())
    cleaned = cleaned.strip(" .")
    for extension in _KNOWN_EXTENSIONS:
        if cleaned.lower().endswith(extension):
            cleaned = cleaned[: -len(extension)].rstrip(" .")
            break
    if not cleaned:
        raise MediaError("The filename you entered is not valid.")
    return cleaned.replace("%", "%%")  # '%' would be read as a yt-dlp template code


def output_template(name: str | None) -> str:
    return f"{name or '%(title).180B'}.%(ext)s"


def parse_resolution(value: str | int | None) -> int | None:
    """'best' / None -> None (best quality); '720', '720p' or 720 -> 720."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in ("", "best"):
        return None
    text = text.removesuffix("p")
    if not text.isdigit() or int(text) <= 0:
        raise MediaError(f"'{value}' is not a valid resolution. Use 'best' or a number like 720.")
    return int(text)


def collect_files(info: dict[str, Any]) -> list[Path]:
    """Final file paths of everything yt-dlp downloaded (single item or playlist)."""
    items = info.get("entries") if info.get("entries") is not None else [info]
    files: list[Path] = []
    for item in items:
        for download in (item or {}).get("requested_downloads") or []:
            filepath = download.get("filepath")
            if filepath and Path(filepath) not in files:
                files.append(Path(filepath))
    return files


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------

def run_download(url: str, options: dict[str, Any], console: Console | None = None) -> DownloadResult:
    """Run yt-dlp with a Rich progress display. Shared by video, audio and playlists."""
    console = console or Console()
    logger = QuietLogger()
    progress = Progress(
        SpinnerColumn(),
        TextColumn(
            "[bold]{task.description}",
            table_column=Column(width=44, no_wrap=True, overflow="ellipsis"),
        ),
        BarColumn(),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeRemainingColumn(),
        console=console,
    )
    transfers: dict[str, TaskID] = {}
    processing: dict[str, TaskID] = {}

    def label(info: dict[str, Any]) -> str:
        title = escape(str(info.get("title") or info.get("id") or "media"))
        index, count = info.get("playlist_index"), info.get("n_entries")
        return f"[{index}/{count}] {title}" if index and count else title

    def on_progress(data: dict[str, Any]) -> None:
        key = data.get("filename") or ""
        if data["status"] == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            done = data.get("downloaded_bytes") or 0
            if key not in transfers:
                transfers[key] = progress.add_task(label(data.get("info_dict") or {}), total=total)
            progress.update(transfers[key], completed=done, total=total)
        elif data["status"] == "finished" and key in transfers:
            size = data.get("total_bytes") or data.get("downloaded_bytes")
            progress.update(transfers[key], completed=size, total=size, visible=False)

    def on_postprocess(data: dict[str, Any]) -> None:
        name = data.get("postprocessor", "")
        if name == "MoveFiles":
            if data["status"] == "finished":
                title = (data.get("info_dict") or {}).get("title") or "done"
                progress.console.print(f"[green]✔[/] {escape(str(title))}")
            return
        if data["status"] == "started":
            if name not in processing:  # yt-dlp can report the same step twice
                text = _PROCESSING_LABELS.get(name, f"Processing ({name})")
                processing[name] = progress.add_task(text, total=None)
        elif name in processing:
            progress.remove_task(processing.pop(name))

    merged: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": logger,
        "paths": {"home": str(downloads_dir())},
        "noplaylist": True,
        "retries": 5,
        "fragment_retries": 5,
        "socket_timeout": 30,
        **options,
        "progress_hooks": [on_progress],
        "postprocessor_hooks": [on_postprocess],
    }

    with media_errors(), progress, yt_dlp.YoutubeDL(merged) as ydl:
        info = ydl.extract_info(url, download=True)
        if info is None:
            raise MediaError("Nothing was downloaded.")
        info = ydl.sanitize_info(info)

    return DownloadResult(files=collect_files(info), errors=logger.errors, info=info)


# --------------------------------------------------------------------------
# Video
# --------------------------------------------------------------------------

def video_options(
    info: dict[str, Any] | None = None,
    height: int | None = None,
    format_id: str | None = None,
) -> dict[str, Any]:
    """yt-dlp options for a video download (best quality, a height, or an exact format)."""
    options: dict[str, Any] = {"merge_output_format": "mp4"}

    if format_id:
        chosen = next(
            (f for f in (info or {}).get("formats") or [] if str(f.get("format_id")) == format_id),
            None,
        )
        if info is not None and chosen is None:
            raise MediaError(f"Format '{format_id}' does not exist for this media. Run 'info' to list formats.")
        video_only = chosen is not None and chosen.get("acodec") == "none" and chosen.get("vcodec") != "none"
        options["format"] = f"{format_id}+bestaudio/{format_id}" if video_only else format_id
        return options

    # Prefer H.264/MP4 at a given resolution so the result plays almost everywhere.
    options["format_sort"] = ["res", "fps", "vcodec:h264", "ext:mp4:m4a"]
    if height:
        available = [row["height"] for row in video_resolutions(info or {})]
        if available and min(available) > height:
            listing = ", ".join(f"{h}p" for h in available)
            raise MediaError(f"No stream at or below {height}p. Available resolutions: {listing}")
        options["format"] = f"bv*[height<={height}]+ba/b[height<={height}]"
    else:
        options["format"] = "bv*+ba/b"
    return options


def download_video(
    url: str,
    height: int | None = None,
    format_id: str | None = None,
    filename: str | None = None,
    info: dict[str, Any] | None = None,
    console: Console | None = None,
) -> DownloadResult:
    """Download a single video to the Downloads folder."""
    url = validate_url(url)
    if info is None:
        info = load_media(url)
    options = video_options(info, height, format_id)
    options["outtmpl"] = output_template(safe_filename(filename))
    return run_download(url, options, console)
