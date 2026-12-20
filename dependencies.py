"""Startup dependency checks and installation.

This module uses only the standard library, so it can run before Rich,
Questionary, Typer or yt-dlp are available.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MIN_PYTHON = (3, 9)

# import name -> pip package name
PIP_PACKAGES = {
    "yt_dlp": "yt-dlp",
    "rich": "rich",
    "questionary": "questionary",
    "typer": "typer",
}

# Isolated environment used when the app is run straight from source
# (when installed with pipx or inside a venv, that environment is used instead).
APP_VENV = Path.home() / ".local" / "share" / "media-downloader" / "venv"


@dataclass(frozen=True)
class Missing:
    name: str
    kind: str  # "python", "apt" or "pip"
    package: str


# --------------------------------------------------------------------------
# Checking
# --------------------------------------------------------------------------

def in_virtualenv() -> bool:
    return sys.prefix != sys.base_prefix


def app_venv_python() -> Path:
    return APP_VENV / "bin" / "python"


def find_missing() -> list[Missing]:
    """Return everything that is required but not available."""
    missing: list[Missing] = []
    if sys.version_info < MIN_PYTHON:
        missing.append(Missing("Python 3.9 or newer", "python", "python3"))
    for binary in ("ffmpeg", "ffprobe"):
        if shutil.which(binary) is None:
            missing.append(Missing(binary, "apt", "ffmpeg"))
    for module, package in PIP_PACKAGES.items():
        if importlib.util.find_spec(module) is None:
            missing.append(Missing(package, "pip", package))
    return missing


def reexec_in_app_venv() -> None:
    """Restart inside the app's own venv if it has the packages we lack here."""
    if in_virtualenv() or not app_venv_python().exists():
        return
    if not any(item.kind == "pip" for item in find_missing()):
        return
    source_dir = Path(__file__).resolve().parent
    script = source_dir / "main.py"
    if not script.exists():
        return
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(source_dir), env.get("PYTHONPATH", "")) if part
    )
    python = str(app_venv_python())
    sys.stdout.flush()
    os.execve(python, [python, str(script), *sys.argv[1:]], env)


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def _apt_commands() -> list[list[str]] | None:
    """APT commands to install FFmpeg, or None if APT/sudo is unavailable."""
    if shutil.which("apt-get") is None:
        return None
    prefix: list[str] = []
    if os.geteuid() != 0:
        if shutil.which("sudo") is None:
            return None
        prefix = ["sudo"]
    return [
        prefix + ["apt-get", "update"],
        prefix + ["apt-get", "install", "-y", "ffmpeg"],
    ]


def _pip_target_python() -> Path:
    """Interpreter whose environment packages should be installed into."""
    return Path(sys.executable) if in_virtualenv() else app_venv_python()


def _pip_commands(packages: list[str]) -> list[list[str]]:
    commands: list[list[str]] = []
    if not in_virtualenv() and not app_venv_python().exists():
        commands.append([sys.executable, "-m", "venv", str(APP_VENV)])
    commands.append(
        [str(_pip_target_python()), "-m", "pip", "install", "--upgrade", *packages]
    )
    return commands


def _plan(missing: list[Missing]) -> tuple[list[list[str]], list[str]]:
    """Build the automatic install commands, plus notes on what cannot be automated."""
    commands: list[list[str]] = []
    notes: list[str] = []

    if any(item.kind == "apt" for item in missing):
        apt = _apt_commands()
        if apt is None:
            notes.append("FFmpeg cannot be installed automatically (APT or sudo not found).")
        else:
            commands.extend(apt)

    pip_packages = [item.package for item in missing if item.kind == "pip"]
    if pip_packages:
        commands.extend(_pip_commands(pip_packages))

    if any(item.kind == "python" for item in missing):
        notes.append("Python itself cannot be upgraded automatically.")
    return commands, notes


def manual_instructions(missing: list[Missing]) -> list[str]:
    """Shell commands the user can run themselves."""
    lines: list[str] = []
    if any(item.kind == "python" for item in missing):
        lines.append("sudo apt update && sudo apt install -y python3 python3-venv python3-pip")
    if any(item.kind == "apt" for item in missing):
        lines.append("sudo apt update && sudo apt install -y ffmpeg")
    pip_packages = [item.package for item in missing if item.kind == "pip"]
    if pip_packages:
        joined = " ".join(pip_packages)
        if in_virtualenv():
            lines.append(f"python3 -m pip install {joined}")
        else:
            lines.append("sudo apt install -y python3-venv   # if the next command fails")
            lines.append(f"python3 -m venv {APP_VENV}")
            lines.append(f"{APP_VENV}/bin/pip install {joined}")
    return lines


# --------------------------------------------------------------------------
# Interaction
# --------------------------------------------------------------------------

def _print_missing(missing: list[Missing]) -> None:
    print("\nMissing dependencies:")
    for item in missing:
        print(f"  - {item.name}")


def _print_manual(missing: list[Missing]) -> None:
    print("\nInstall the missing dependencies with:\n")
    for line in manual_instructions(missing):
        print(f"  {line}")
    print("\nThen start media-downloader again.")


def _ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(1)


def _run(command: list[str]) -> bool:
    """Run a command without a shell. Returns True on success."""
    print(f"\n$ {shlex.join(command)}")
    try:
        return subprocess.run(command).returncode == 0
    except OSError as exc:
        print(f"Could not run command: {exc}")
        return False


def _install(missing: list[Missing]) -> None:
    commands, notes = _plan(missing)
    for note in notes:
        print(f"\n{note}")
    if not commands:
        _print_manual(missing)
        sys.exit(1)

    print("\nThe following commands will be run:\n")
    for command in commands:
        print(f"  {shlex.join(command)}")
    if any(command[0] == "sudo" for command in commands):
        print("\nNote: 'sudo' will ask for your password.")
    if _ask("\nProceed with the installation? [y/N] ").lower() not in ("y", "yes"):
        print("Installation cancelled.")
        sys.exit(1)

    for command in commands:
        if not _run(command):
            print("\nA command failed. Installation stopped.")
            _print_manual(missing)
            sys.exit(1)


def ensure_dependencies() -> None:
    """Check all dependencies; offer to fix anything that is missing."""
    reexec_in_app_venv()
    missing = find_missing()
    if not missing:
        return

    _print_missing(missing)

    if not sys.stdin.isatty():
        _print_manual(missing)
        sys.exit(1)

    print("\n  1. Install automatically")
    print("  2. Show manual installation instructions")
    print("  3. Exit")
    choice = ""
    while choice not in ("1", "2", "3"):
        choice = _ask("\nChoose an option [1-3]: ")

    if choice == "3":
        sys.exit(1)
    if choice == "2":
        _print_manual(missing)
        sys.exit(0)

    _install(missing)
    importlib.invalidate_caches()
    reexec_in_app_venv()  # packages went into the app venv: continue inside it

    still_missing = find_missing()
    if still_missing:
        print("\nSome dependencies are still missing after installation:")
        for item in still_missing:
            print(f"  - {item.name}")
        _print_manual(still_missing)
        sys.exit(1)
    print("\nAll dependencies are installed.\n")
