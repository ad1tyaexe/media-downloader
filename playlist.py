"""Playlist information and downloading."""

from __future__ import annotations

from typing import Any

from rich.console import Console

from audio import DEFAULT_FORMAT, DEFAULT_QUALITY, audio_options
from downloader import DownloadResult, run_download, video_options
from metadata import MediaError, fetch_info, is_playlist, validate_url

# One folder per playlist; each entry gets its own numbered file.
PLAYLIST_TEMPLATE = "%(playlist_title|Playlist).100B/%(playlist_index)s - %(title).150B.%(ext)s"


def load_playlist(url: str) -> dict[str, Any]:
    """Validate the URL and return playlist information (entries are not resolved)."""
    url = validate_url(url)
    info = fetch_info(url, allow_playlist=True)
    if not is_playlist(info):
        raise MediaError("This link is a single video, not a playlist. Use the video option instead.")
    if not playlist_entries(info):
        raise MediaError("This playlist is empty or none of its videos are available.")
    return info


def playlist_entries(info: dict[str, Any]) -> list[dict[str, Any]]:
    """Numbered entries: [{'index', 'title', 'duration', 'id'}, ...] (1-based)."""
    entries = []
    for index, entry in enumerate(info.get("entries") or [], start=1):
        if not entry:
            continue
        entries.append(
            {
                "index": index,
                "title": entry.get("title") or entry.get("id") or f"Video {index}",
                "duration": entry.get("duration"),
                "id": entry.get("id"),
            }
        )
    return entries


def playlist_summary(info: dict[str, Any]) -> dict[str, Any]:
    entries = playlist_entries(info)
    durations = [e["duration"] for e in entries if e["duration"]]
    return {
        "title": info.get("title") or "Untitled playlist",
        "uploader": info.get("uploader") or info.get("channel") or "unknown",
        "count": len(entries),
        "total_duration": sum(durations) if durations else None,
        "complete_duration": len(durations) == len(entries),
    }


def parse_selection(text: str, count: int) -> list[int]:
    """Parse '1,3,5-7' into [1, 3, 5, 6, 7], checking every number against the playlist size."""
    chosen: set[int] = set()
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        start_text, dash, end_text = part.partition("-")
        if not start_text.isdigit() or (dash and not end_text.isdigit()):
            raise MediaError(f"'{part}' is not a valid selection. Use numbers like 1,3,5-7.")
        start, end = int(start_text), int(end_text) if dash else int(start_text)
        if start > end:
            raise MediaError(f"'{part}' is a backwards range.")
        if start < 1 or end > count:
            raise MediaError(f"'{part}' is outside the playlist (it has {count} videos).")
        chosen.update(range(start, end + 1))
    if not chosen:
        raise MediaError("No videos selected.")
    return sorted(chosen)


def download_playlist(
    url: str,
    audio: bool = False,
    fmt: str = DEFAULT_FORMAT,
    quality: str = DEFAULT_QUALITY,
    height: int | None = None,
    items: list[int] | None = None,
    info: dict[str, Any] | None = None,
    console: Console | None = None,
) -> DownloadResult:
    """Download a whole playlist, or only the numbered `items`, as video or audio."""
    url = validate_url(url)
    if info is None:
        info = load_playlist(url)
    count = len(playlist_entries(info))

    options = audio_options(fmt, quality) if audio else video_options(info=None, height=height)
    options.update(
        {
            "noplaylist": False,
            "ignoreerrors": "only_download",  # one unavailable video must not stop the rest
            "outtmpl": PLAYLIST_TEMPLATE,
        }
    )
    if items:
        if any(i < 1 or i > count for i in items):
            raise MediaError(f"Selection is outside the playlist (it has {count} videos).")
        options["playlist_items"] = ",".join(str(i) for i in sorted(set(items)))

    result = run_download(url, options, console)
    wanted = len(set(items)) if items else count
    if len(result.files) < wanted and not result.errors:
        result.errors.append(f"Only {len(result.files)} of {wanted} videos were downloaded.")
    return result
