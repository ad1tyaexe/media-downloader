"""Terminal interface: logo, menus, tables and the interactive flows.

Every flow calls the same download functions that the direct commands use.
"""

from __future__ import annotations

from typing import Any, Callable

import questionary
from questionary import Choice, Separator, Style
from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

import audio
import downloader
import metadata
import playlist
import subtitles
from metadata import MediaError, format_duration, format_size

console = Console()

STYLE = Style(
    [
        ("qmark", "fg:#00d7ff bold"),
        ("question", "bold"),
        ("pointer", "fg:#00d7ff bold"),
        ("highlighted", "fg:#00d7ff bold"),
        ("selected", "fg:#5fd75f"),
        ("answer", "fg:#5fd75f bold"),
        ("separator", "fg:#8a6bff"),
    ]
)

LOGO = (
    r" __  __ _____ ____ ___    _    ",
    r"|  \/  | ____|  _ \_ _|  / \   ",
    r"| |\/| |  _| | | | | |  / _ \  ",
    r"| |  | | |___| |_| | | / ___ \ ",
    r"|_|  |_|_____|____/___/_/   \_" + "\\",
)
LOGO_COLORS = ("#00e5ff", "#00b8ff", "#4d8dff", "#8a6bff", "#c05cff")


# --------------------------------------------------------------------------
# Display helpers
# --------------------------------------------------------------------------

def show_logo() -> None:
    console.print()
    width = max(len(line) for line in LOGO)
    for line, color in zip(LOGO, LOGO_COLORS):
        console.print(Text(line.ljust(width), style=f"bold {color}"), justify="center")
    console.print(Text("D O W N L O A D E R", style="bold white"), justify="center")
    console.print(Text("powered by yt-dlp and FFmpeg", style="dim"), justify="center")
    console.print()


def print_error(message: str) -> None:
    console.print(Panel(Text(message), title="Error", border_style="red", expand=False))


def show_summary(info: dict[str, Any]) -> None:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan", no_wrap=True)
    grid.add_column()
    grid.add_row("Title", escape(str(info.get("title") or "unknown")))
    grid.add_row("Uploader", escape(str(info.get("uploader") or info.get("channel") or "unknown")))
    grid.add_row("Duration", format_duration(info.get("duration")))
    grid.add_row("Website", escape(str(info.get("extractor_key") or "unknown")))
    console.print(Panel(grid, title="Media information", border_style="cyan", expand=False))
    if not metadata.has_site_extractor(info.get("webpage_url") or info.get("original_url") or ""):
        console.print("[dim]No site-specific extractor; using yt-dlp's generic extractor.[/]")


def show_resolutions(info: dict[str, Any]) -> list[dict[str, Any]]:
    rows = metadata.video_resolutions(info)
    if not rows:
        console.print("[dim]No separate resolutions are listed for this media.[/]")
        return rows
    table = Table(title="Available resolutions", box=box.ROUNDED, header_style="bold cyan")
    table.add_column("#", justify="right")
    table.add_column("Resolution")
    table.add_column("FPS", justify="right")
    table.add_column("Containers")
    table.add_column("Video codec")
    table.add_column("Est. size", justify="right")
    for number, row in enumerate(rows, start=1):
        table.add_row(
            str(number),
            f"{row['height']}p",
            str(round(row["fps"])) if row["fps"] else "-",
            ", ".join(row["containers"]) or "-",
            row["codec"],
            format_size(row["size"]),
        )
    console.print(table)
    return rows


def show_formats(info: dict[str, Any]) -> list[dict[str, Any]]:
    rows = metadata.list_formats(info)
    table = Table(title="Available formats", box=box.ROUNDED, header_style="bold cyan")
    for column in ("ID", "Ext", "Resolution", "FPS", "Video", "Audio", "Size", "Note"):
        table.add_column(column)
    for row in rows:
        table.add_row(
            escape(row["id"]),
            row["ext"],
            row["resolution"],
            str(round(row["fps"])) if row["fps"] else "-",
            row["vcodec"],
            row["acodec"],
            format_size(row["size"]),
            escape(row["note"]),
        )
    console.print(table)
    return rows


def show_subtitles(info: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    subs = metadata.list_subtitles(info)
    table = Table(title="Available subtitles", box=box.ROUNDED, header_style="bold cyan", show_lines=True)
    table.add_column("Type", no_wrap=True)
    table.add_column("Languages")
    for key, title in (("manual", "Manual subtitles"), ("auto", "Automatic captions")):
        languages = sorted(subs[key])
        if not languages:
            text = "[dim]none[/]"
        else:
            shown = ", ".join(escape(lang) for lang in languages[:40])
            text = shown + (f" ... and {len(languages) - 40} more" if len(languages) > 40 else "")
        table.add_row(title, text)
    console.print(table)
    return subs


def show_playlist(info: dict[str, Any], limit: int = 30) -> None:
    summary = playlist.playlist_summary(info)
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan", no_wrap=True)
    grid.add_column()
    grid.add_row("Playlist", escape(summary["title"]))
    grid.add_row("Uploader", escape(str(summary["uploader"])))
    grid.add_row("Videos", str(summary["count"]))
    if summary["total_duration"]:
        suffix = "" if summary["complete_duration"] else " (some durations unknown)"
        grid.add_row("Total length", format_duration(summary["total_duration"]) + suffix)
    console.print(Panel(grid, title="Playlist information", border_style="cyan", expand=False))

    entries = playlist.playlist_entries(info)
    table = Table(box=box.ROUNDED, header_style="bold cyan")
    table.add_column("#", justify="right")
    table.add_column("Title", overflow="ellipsis", max_width=70, no_wrap=True)
    table.add_column("Duration", justify="right")
    for entry in entries[:limit]:
        table.add_row(str(entry["index"]), escape(entry["title"]), format_duration(entry["duration"]))
    console.print(table)
    if len(entries) > limit:
        console.print(f"[dim]... and {len(entries) - limit} more videos[/]")


def show_full_info(info: dict[str, Any]) -> None:
    """Everything the 'Video Information' option shows. Downloads nothing."""
    show_summary(info)
    show_resolutions(info)
    show_formats(info)
    show_subtitles(info)


def show_result(result: downloader.DownloadResult) -> None:
    for error in result.errors:
        console.print(f"[yellow]Warning:[/] {escape(error)}")
    if not result.files:
        print_error("Nothing was downloaded.")
        return
    lines = Text("\n".join(str(path) for path in result.files))
    plural = "file" if len(result.files) == 1 else "files"
    console.print(
        Panel(lines, title=f"Saved {len(result.files)} {plural}", border_style="green", expand=False)
    )


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------

def ask_url() -> str | None:
    answer = questionary.text("Enter the URL (leave empty to go back):", style=STYLE).ask()
    return answer.strip() if answer and answer.strip() else None


def ask_filename() -> str | None:
    answer = questionary.text(
        "Output filename (leave empty to use the media title):", style=STYLE
    ).ask()
    return answer.strip() if answer and answer.strip() else None


def _fetch(url: str) -> dict[str, Any]:
    with console.status("[cyan]Checking the link and reading media information..."):
        return metadata.load_media(url)


def _fetch_playlist(url: str) -> dict[str, Any]:
    with console.status("[cyan]Reading playlist information..."):
        return playlist.load_playlist(url)


def choose_video_quality(info: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[int | None, str | None] | None:
    """Returns (height, format_id) or None if cancelled."""
    choices = [Choice("Best available quality", value=("best", None))]
    for row in rows:
        detail = ", ".join(row["containers"])
        size = format_size(row["size"])
        title = f"{row['height']}p" + (f"  ({detail}" + (f", {size}" if row["size"] else "") + ")")
        choices.append(Choice(title, value=("height", row["height"])))
    if info.get("formats"):
        choices.append(Choice("Pick a specific format (advanced)", value=("format", None)))

    answer = questionary.select("Choose a quality:", choices=choices, style=STYLE).ask()
    if answer is None:
        return None
    kind, value = answer
    if kind == "best":
        return None, None
    if kind == "height":
        return value, None

    formats = show_formats(info)
    format_choices = [
        Choice(
            f"{row['id']}  -  {row['ext']}, {row['resolution']}"
            + (f", {row['vcodec']}" if row["has_video"] else "")
            + (f", {row['acodec']}" if row["has_audio"] else "")
            + (f", {format_size(row['size'])}" if row["size"] else ""),
            value=row["id"],
        )
        for row in formats
    ]
    format_id = questionary.select("Choose a format:", choices=format_choices, style=STYLE).ask()
    return None if format_id is None else (None, format_id)


# --------------------------------------------------------------------------
# Flows
# --------------------------------------------------------------------------

def video_flow() -> None:
    url = ask_url()
    if not url:
        return
    info = _fetch(url)
    show_summary(info)
    rows = show_resolutions(info)
    choice = choose_video_quality(info, rows)
    if choice is None:
        return
    height, format_id = choice
    filename = ask_filename()
    result = downloader.download_video(
        url, height=height, format_id=format_id, filename=filename, info=info, console=console
    )
    show_result(result)


def audio_flow() -> None:
    url = ask_url()
    if not url:
        return
    info = _fetch(url)
    show_summary(info)
    fmt = questionary.select(
        "Audio format:", choices=[f.upper() for f in audio.supported_formats()], style=STYLE
    ).ask()
    if fmt is None:
        return
    quality = audio.DEFAULT_QUALITY
    if fmt.lower() != "wav":
        quality = questionary.select(
            "Audio quality (kbps):",
            choices=list(audio.AUDIO_QUALITIES),
            default=audio.DEFAULT_QUALITY,
            style=STYLE,
        ).ask()
        if quality is None:
            return
    filename = ask_filename()
    result = audio.download_audio(
        url, fmt=fmt.lower(), quality=quality, filename=filename, info=info, console=console
    )
    show_result(result)


def playlist_flow() -> None:
    url = ask_url()
    if not url:
        return
    info = _fetch_playlist(url)
    show_playlist(info)
    entries = playlist.playlist_entries(info)

    scope = questionary.select(
        "What do you want to download?",
        choices=[
            Choice("The whole playlist", value="all"),
            Choice("Choose videos from a list", value="pick"),
            Choice("Enter video numbers (e.g. 1,3,5-7)", value="numbers"),
        ],
        style=STYLE,
    ).ask()
    if scope is None:
        return
    items: list[int] | None = None
    if scope == "pick":
        items = questionary.checkbox(
            "Select videos (space to toggle, enter to confirm):",
            choices=[
                Choice(f"{e['index']:>3}. {e['title'][:70]}  [{format_duration(e['duration'])}]", value=e["index"])
                for e in entries
            ],
            validate=lambda selected: True if selected else "Select at least one video.",
            style=STYLE,
        ).ask()
        if items is None:
            return
    elif scope == "numbers":
        def check(text: str) -> bool | str:
            try:
                playlist.parse_selection(text, len(entries))
                return True
            except MediaError as exc:
                return str(exc)

        text = questionary.text("Video numbers:", validate=check, style=STYLE).ask()
        if text is None:
            return
        items = playlist.parse_selection(text, len(entries))

    kind = questionary.select(
        "Download as:", choices=[Choice("Video", value="video"), Choice("Audio only", value="audio")], style=STYLE
    ).ask()
    if kind is None:
        return

    height = None
    fmt, quality = audio.DEFAULT_FORMAT, audio.DEFAULT_QUALITY
    if kind == "video":
        answer = questionary.select(
            "Maximum resolution:",
            choices=[Choice("Best available", value=0)]
            + [Choice(f"{h}p", value=h) for h in (2160, 1440, 1080, 720, 480, 360)],
            style=STYLE,
        ).ask()
        if answer is None:
            return
        height = answer or None
    else:
        chosen = questionary.select(
            "Audio format:", choices=[f.upper() for f in audio.supported_formats()], style=STYLE
        ).ask()
        if chosen is None:
            return
        fmt = chosen.lower()
        if fmt != "wav":
            quality = questionary.select(
                "Audio quality (kbps):", choices=list(audio.AUDIO_QUALITIES),
                default=audio.DEFAULT_QUALITY, style=STYLE,
            ).ask()
            if quality is None:
                return

    result = playlist.download_playlist(
        url, audio=(kind == "audio"), fmt=fmt, quality=quality, height=height,
        items=items, info=info, console=console,
    )
    show_result(result)


def subtitles_flow() -> None:
    url = ask_url()
    if not url:
        return
    info = _fetch(url)
    show_summary(info)
    subs = show_subtitles(info)
    if not subs["manual"] and not subs["auto"]:
        raise MediaError("This media has no subtitles or captions.")

    kinds = []
    if subs["manual"]:
        kinds.append(Choice("Manual subtitles", value="manual"))
    if subs["auto"]:
        kinds.append(Choice("Automatic captions", value="auto"))
    kind = kinds[0].value if len(kinds) == 1 else questionary.select("Subtitle type:", choices=kinds, style=STYLE).ask()
    if kind is None:
        return

    available = subs[kind]
    languages = questionary.checkbox(
        "Select languages (space to toggle, enter to confirm):",
        choices=[
            Choice(f"{lang}" + (f"  -  {data['name']}" if data["name"] else ""), value=lang)
            for lang, data in sorted(available.items())
        ],
        validate=lambda selected: True if selected else "Select at least one language.",
        style=STYLE,
    ).ask()
    if languages is None:
        return
    fmt = questionary.select(
        "Subtitle format:", choices=[Choice(f.upper(), value=f) for f in subtitles.SUBTITLE_FORMATS], style=STYLE
    ).ask()
    if fmt is None:
        return
    result = subtitles.download_subtitles(
        url, languages, fmt=fmt, automatic=(kind == "auto"), info=info, console=console
    )
    show_result(result)


def info_flow() -> None:
    url = ask_url()
    if not url:
        return
    show_url_information(url)


def show_url_information(url: str) -> None:
    """Show information for a video or a playlist. Nothing is downloaded."""
    with console.status("[cyan]Checking the link and reading media information..."):
        info = metadata.load_media(url, allow_playlist=True)
    if metadata.is_playlist(info):
        show_playlist(info)
    else:
        show_full_info(info)


# --------------------------------------------------------------------------
# Main menu
# --------------------------------------------------------------------------

MENU: tuple[tuple[str, str, Callable[[], None]], ...] = (
    ("Download Video", "video", video_flow),
    ("Download Audio", "audio", audio_flow),
    ("Download Playlist", "playlist", playlist_flow),
    ("Download Subtitles", "subtitles", subtitles_flow),
    ("Video Information", "info", info_flow),
)


def run_main_menu() -> None:
    """The interactive mode: show the menu until the user exits."""
    flows = {key: flow for _, key, flow in MENU}
    while True:
        console.clear()
        show_logo()
        choices = [Choice(title, value=key) for title, key, _ in MENU]
        choices.append(Separator())
        choices.append(Choice("Exit", value="exit"))
        choice = questionary.select(
            "What would you like to do?", choices=choices, use_shortcuts=False, style=STYLE
        ).ask()
        if choice in (None, "exit"):
            console.print("[cyan]Goodbye![/]")
            return
        try:
            flows[choice]()
        except MediaError as exc:
            print_error(str(exc))
        except KeyboardInterrupt:
            console.print("\n[yellow]Cancelled.[/]")
        console.print()
        questionary.press_any_key_to_continue("Press any key to return to the menu...", style=STYLE).ask()
