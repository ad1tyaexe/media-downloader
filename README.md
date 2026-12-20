# media-downloader

![Status: Under Development](https://img.shields.io/badge/status-under%20development-orange)

A simple command-line media downloader for Linux, built on [yt-dlp](https://github.com/yt-dlp/yt-dlp) and FFmpeg.
Works interactively (menus) or with direct commands. Tested design target: Ubuntu and Debian.

## Features

- **Video** – best quality, a chosen resolution, or an exact format; audio and video streams are merged with FFmpeg into MP4 where possible
- **Audio** – MP3, M4A, WAV or OPUS with a choice of bitrate (128/192/256/320 kbps)
- **Playlists** – whole playlist or selected videos, one numbered file per entry, in a folder named after the playlist
- **Subtitles** – manual subtitles and automatic captions as SRT or VTT
- **Information** – title, uploader, duration, resolutions, formats, subtitles and estimated sizes, without downloading anything
- Progress bars, readable tables and clear error messages
- Startup dependency check with optional automatic installation (always asks first)

Everything is saved to `~/Downloads`.

## Installation

### 1. System packages

```bash
sudo apt update
sudo apt install -y ffmpeg pipx python3-venv
pipx ensurepath        # then open a new terminal
```

### 2. Install the program

```bash
git clone https://github.com/<your-username>/media-downloader.git
cd media-downloader
pipx install .
```

`pipx` puts the program and its Python packages (yt-dlp, Rich, Questionary, Typer) in their own isolated environment, which also avoids the "externally managed environment" error on current Debian, Ubuntu and Kali.

### Running from source instead

```bash
python3 main.py
```

If something is missing the program offers to install it. FFmpeg is installed with APT (using `sudo` only after you confirm); Python packages go into an isolated environment at `~/.local/share/media-downloader/venv`.

### Updating yt-dlp

Websites change often, so keep yt-dlp current:

```bash
pipx runpip media-downloader install -U yt-dlp
```

## Usage

Interactive menu:

```bash
media-downloader
```

Direct commands:

```bash
media-downloader video URL
media-downloader audio URL
media-downloader playlist URL
media-downloader subtitles URL
media-downloader info URL
media-downloader --help
```

### Options

| Command | Option | Meaning |
|---|---|---|
| `video` | `-r, --resolution 720` | `best` (default) or a height such as `720` / `1080p` |
| | `-f, --format-id ID` | exact format ID shown by `info` |
| | `-o, --output NAME` | custom filename (no extension) |
| `audio` | `-f, --format mp3` | `mp3`, `m4a`, `wav`, `opus` |
| | `-q, --quality 192` | bitrate in kbps: `128`, `192`, `256`, `320` |
| | `-o, --output NAME` | custom filename (no extension) |
| `playlist` | `-i, --items 1,3,5-7` | only these videos (default: all) |
| | `-a, --audio` | audio only (use with `-f` and `-q`) |
| | `-r, --resolution 720` | video resolution |
| `subtitles` | `-l, --lang en,es` | language codes (omit to list what is available) |
| | `--auto` | use automatic captions instead of manual subtitles |
| | `-f, --format srt` | `srt` or `vtt` |

Examples:

```bash
media-downloader video "https://example.com/watch?v=..." -r 720 -o "my video"
media-downloader audio "https://example.com/watch?v=..." -f m4a -q 256
media-downloader playlist "https://example.com/playlist?list=..." --audio --items 1-5
media-downloader subtitles "https://example.com/watch?v=..." -l en --auto -f vtt
```

Exit codes: `0` success, `1` error, `130` cancelled with Ctrl+C.

## Notes

- Downloads that yt-dlp refuses (DRM-protected or sign-in-only media) are reported as errors; this tool does not try to bypass DRM or access restrictions.
- Only download content you have the right to download. You are responsible for following the terms of the websites you use and your local laws.
- The "Choose specific format" option and `--format-id` accept video-only formats; the best audio is merged in automatically.

## License

MIT – see [LICENSE](LICENSE).
