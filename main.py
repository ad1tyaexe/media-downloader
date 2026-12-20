"""Entry point for media-downloader."""

from __future__ import annotations

import sys


def main() -> None:
    # The dependency check uses only the standard library, so it runs first.
    from dependencies import ensure_dependencies

    ensure_dependencies()

    from cli import app

    try:
        app(prog_name="media-downloader")
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(130)


if __name__ == "__main__":
    main()
