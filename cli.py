"""Command-line interface (Typer). Uses the same functions as the interactive menu."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Optional

import typer

import audio as audio_module
import downloader
import interface
import metadata
import playlist as playlist_module
import subtitles as subtitles_module
from metadata import MediaError

app = typer.Typer(
    add_completion=False,
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
    help="Download video, audio, playlists and subtitles. Run without a command for the interactive menu.",
)


@contextmanager
def handled() -> Iterator[None]:
    """Show understandable errors and exit with a failure code instead of a traceback."""
    try:
        yield
    except MediaError as exc:
        interface.print_error(str(exc))
        raise typer.Exit(1) from None
    except KeyboardInterrupt:
        interface.console.print("\n[yellow]Cancelled.[/]")
        raise typer.Exit(130) from None


def _finish(result: downloader.DownloadResult) -> None:
    interface.show_result(result)
    if not result.files:
        raise typer.Exit(1)


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """Start the interactive menu when no command is given."""
    if ctx.invoked_subcommand is None:
        with handled():
            interface.run_main_menu()


@app.command()
def video(
    url: str = typer.Argument(..., help="Link to the video."),
    resolution: str = typer.Option("best", "--resolution", "-r", help="'best' or a height such as 720 or 1080p."),
    format_id: Optional[str] = typer.Option(None, "--format-id", "-f", help="Exact format ID (see the 'info' command)."),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Custom filename, without extension."),
) -> None:
    """Download a video to your Downloads folder."""
    with handled():
        height = downloader.parse_resolution(resolution)
        info = metadata.load_media(url)
        interface.show_summary(info)
        _finish(
            downloader.download_video(
                url, height=height, format_id=format_id, filename=output, info=info, console=interface.console
            )
        )


@app.command()
def audio(
    url: str = typer.Argument(..., help="Link to the video or audio."),
    format: str = typer.Option(audio_module.DEFAULT_FORMAT, "--format", "-f", help="mp3, m4a, wav or opus."),
    quality: str = typer.Option(audio_module.DEFAULT_QUALITY, "--quality", "-q", help="Bitrate in kbps: 128, 192, 256 or 320."),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Custom filename, without extension."),
) -> None:
    """Download only the audio, converted with FFmpeg."""
    with handled():
        audio_module.check_choices(format, quality)
        info = metadata.load_media(url)
        interface.show_summary(info)
        _finish(
            audio_module.download_audio(
                url, fmt=format, quality=quality, filename=output, info=info, console=interface.console
            )
        )


@app.command()
def playlist(
    url: str = typer.Argument(..., help="Link to the playlist."),
    items: Optional[str] = typer.Option(None, "--items", "-i", help="Only these videos, e.g. 1,3,5-7. Default: all."),
    as_audio: bool = typer.Option(False, "--audio", "-a", help="Download audio only."),
    resolution: str = typer.Option("best", "--resolution", "-r", help="Video resolution: 'best' or a height such as 720."),
    format: str = typer.Option(audio_module.DEFAULT_FORMAT, "--format", "-f", help="Audio format with --audio."),
    quality: str = typer.Option(audio_module.DEFAULT_QUALITY, "--quality", "-q", help="Audio bitrate in kbps with --audio."),
) -> None:
    """Download a whole playlist, or selected videos from it."""
    with handled():
        height = downloader.parse_resolution(resolution)
        if as_audio:
            audio_module.check_choices(format, quality)
        info = playlist_module.load_playlist(url)
        interface.show_playlist(info, limit=15)
        selected = None
        if items:
            selected = playlist_module.parse_selection(items, len(playlist_module.playlist_entries(info)))
        _finish(
            playlist_module.download_playlist(
                url, audio=as_audio, fmt=format, quality=quality, height=height,
                items=selected, info=info, console=interface.console,
            )
        )


@app.command()
def subtitles(
    url: str = typer.Argument(..., help="Link to the video."),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language codes, e.g. en or en,es. Omit to list what is available."),
    auto: bool = typer.Option(False, "--auto", help="Use automatic captions instead of manual subtitles."),
    format: str = typer.Option("srt", "--format", "-f", help="srt or vtt."),
) -> None:
    """Download subtitles in SRT or VTT format."""
    with handled():
        info = metadata.load_media(url)
        if not lang:
            interface.show_subtitles(info)
            interface.console.print("Choose languages with [bold]--lang[/] (and [bold]--auto[/] for automatic captions).")
            raise typer.Exit(1)
        languages = [code.strip() for code in lang.split(",") if code.strip()]
        _finish(
            subtitles_module.download_subtitles(
                url, languages, fmt=format, automatic=auto, info=info, console=interface.console
            )
        )


@app.command()
def info(url: str = typer.Argument(..., help="Link to a video or playlist.")) -> None:
    """Show title, duration, formats, subtitles and sizes. Nothing is downloaded."""
    with handled():
        interface.show_url_information(url)
