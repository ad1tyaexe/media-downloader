"""URL validation, media information extraction and formatting helpers."""

from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Any, Iterator
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.extractor import gen_extractor_classes
from yt_dlp.utils import YoutubeDLError


class MediaError(Exception):
    """A problem the user can understand (bad URL, unavailable media, ...)."""


class QuietLogger:
    """yt-dlp logger that prints nothing and remembers errors."""

    def __init__(self) -> None:
        self.errors: list[str] = []

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        pass

    def error(self, msg: str) -> None:
        self.errors.append(clean_message(msg))


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# (substrings to look for in the yt-dlp message, explanation). Order matters.
_ERROR_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("ffmpeg", "ffprobe"), "FFmpeg could not process the media."),
    (
        ("unsupported url",),
        "This website is not supported by yt-dlp, or no downloadable media was found at this link.",
    ),
    (("private video", "this video is private"), "This video is private."),
    (
        ("sign in", "log in", "login required", "not a bot", "members-only", "members only"),
        "This media requires an account or sign-in, which this tool does not handle.",
    ),
    (
        ("not available in your country", "geo restrict", "geo-restrict", "in your country"),
        "This media is not available in your region.",
    ),
    (("drm",), "This media is protected by DRM and cannot be downloaded."),
    (
        ("http error 403", "forbidden"),
        "The website refused the request (access denied).",
    ),
    (
        ("video unavailable", "has been removed", "no longer available", "does not exist",
         "http error 404"),
        "This media is unavailable. It may have been removed, or the link may be wrong.",
    ),
    (
        ("unable to download", "urlopen error", "timed out", "name or service not known",
         "temporary failure in name resolution", "connection"),
        "Could not reach the website. Check your internet connection and the link.",
    ),
)


def clean_message(message: str) -> str:
    message = _ANSI_RE.sub("", str(message)).strip()
    return re.sub(r"^(ERROR:\s*)+", "", message)


def friendly_error(exc: BaseException) -> str:
    """Turn a yt-dlp exception into something understandable."""
    detail = clean_message(str(exc))
    detail = detail.splitlines()[0] if detail else ""
    if len(detail) > 300:
        detail = detail[:297] + "..."
    lowered = detail.lower()
    for needles, explanation in _ERROR_HINTS:
        if any(needle in lowered for needle in needles):
            return f"{explanation}\nDetails: {detail}"
    return detail or "yt-dlp failed for an unknown reason."


@contextmanager
def media_errors() -> Iterator[None]:
    """Convert yt-dlp and file-system errors into MediaError."""
    try:
        yield
    except MediaError:
        raise
    except YoutubeDLError as exc:
        raise MediaError(friendly_error(exc)) from exc
    except OSError as exc:
        raise MediaError(f"File system error: {exc}") from exc


# --------------------------------------------------------------------------
# URLs and extraction
# --------------------------------------------------------------------------

def validate_url(url: str) -> str:
    """Return the cleaned URL or raise MediaError."""
    url = (url or "").strip()
    if not url:
        raise MediaError("No URL was entered.")
    if any(char.isspace() for char in url):
        raise MediaError("A URL cannot contain spaces.")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise MediaError(
            "That does not look like a valid URL. It must start with http:// or https://"
        )
    return url


def has_site_extractor(url: str) -> bool:
    """True if yt-dlp has an extractor made for this website (not just the generic one)."""
    for extractor in gen_extractor_classes():
        if extractor.ie_key() != "Generic" and extractor.suitable(url):
            return True
    return False


def is_playlist(info: dict[str, Any]) -> bool:
    return info.get("_type") in ("playlist", "multi_video") or info.get("entries") is not None


def fetch_info(url: str, allow_playlist: bool = False) -> dict[str, Any]:
    """Extract media information without downloading anything."""
    options: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": not allow_playlist,
        "extract_flat": "in_playlist",
        "socket_timeout": 30,
        "logger": QuietLogger(),
    }
    with media_errors(), yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)
        if info is None:
            raise MediaError("No media information could be found at this link.")
        return ydl.sanitize_info(info)


def load_media(url: str, allow_playlist: bool = False) -> dict[str, Any]:
    """Validate the URL, check site support and return the media information."""
    url = validate_url(url)
    info = fetch_info(url, allow_playlist)
    if is_playlist(info) and not allow_playlist:
        raise MediaError(
            "This link is a playlist, not a single video. Use the playlist option instead."
        )
    return info


# --------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------

def format_duration(seconds: float | int | None) -> str:
    if not seconds:
        return "unknown"
    seconds = int(seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_size(size: float | int | None, approximate: bool = True) -> str:
    if not size:
        return "-"
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            text = f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            return f"~{text}" if approximate else text
        value /= 1024
    return "-"


def _size_of(fmt: dict[str, Any]) -> int | None:
    return fmt.get("filesize") or fmt.get("filesize_approx")


# --------------------------------------------------------------------------
# Formats, resolutions and subtitles
# --------------------------------------------------------------------------

def video_resolutions(info: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per available video height, highest first."""
    formats = info.get("formats") or []
    audio_sizes = [
        _size_of(fmt) or 0
        for fmt in formats
        if fmt.get("vcodec") == "none" and fmt.get("acodec") not in (None, "none")
    ]
    audio_size = max(audio_sizes, default=0)

    by_height: dict[int, list[dict[str, Any]]] = {}
    for fmt in formats:
        if fmt.get("vcodec") == "none" or not fmt.get("height"):
            continue
        by_height.setdefault(int(fmt["height"]), []).append(fmt)

    rows: list[dict[str, Any]] = []
    for height in sorted(by_height, reverse=True):
        group = by_height[height]
        best = max(group, key=lambda fmt: fmt.get("tbr") or 0)
        size = _size_of(best)
        if size and best.get("acodec") in (None, "none"):
            size += audio_size  # video-only stream: it gets merged with audio
        rows.append(
            {
                "height": height,
                "fps": max((fmt.get("fps") or 0 for fmt in group), default=0) or None,
                "containers": sorted({fmt.get("ext") for fmt in group if fmt.get("ext")}),
                "codec": (best.get("vcodec") or "-").split(".")[0],
                "size": size,
            }
        )
    return rows


def list_formats(info: dict[str, Any]) -> list[dict[str, Any]]:
    """All downloadable formats, as simple dictionaries for display."""
    rows: list[dict[str, Any]] = []
    for fmt in info.get("formats") or []:
        vcodec, acodec = fmt.get("vcodec"), fmt.get("acodec")
        if vcodec == "none" and acodec == "none":
            continue  # storyboards and other non-media entries
        if vcodec == "none":
            resolution = "audio only"
        elif fmt.get("height"):
            resolution = f"{fmt.get('width') or '?'}x{fmt['height']}"
        else:
            resolution = fmt.get("resolution") or "-"
        rows.append(
            {
                "id": str(fmt.get("format_id", "")),
                "ext": fmt.get("ext") or "-",
                "resolution": resolution,
                "fps": fmt.get("fps"),
                "vcodec": "-" if vcodec in (None, "none") else vcodec.split(".")[0],
                "acodec": "-" if acodec in (None, "none") else acodec.split(".")[0],
                "size": _size_of(fmt),
                "note": fmt.get("format_note") or "",
                "has_video": vcodec != "none",
                "has_audio": acodec != "none",
            }
        )
    return rows


def list_subtitles(info: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """Subtitles split into {"manual": {...}, "auto": {...}}, keyed by language code."""

    def collect(source: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for lang, entries in (source or {}).items():
            if lang == "live_chat" or not entries:
                continue
            result[lang] = {
                "name": next((e.get("name") for e in entries if e.get("name")), ""),
                "exts": sorted({e.get("ext") for e in entries if e.get("ext")}),
            }
        return result

    return {
        "manual": collect(info.get("subtitles")),
        "auto": collect(info.get("automatic_captions")),
    }
