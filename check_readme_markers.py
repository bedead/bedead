#!/usr/bin/env python3
"""Validate that a README contains the quote markers used by main.py.

Run directly to check README.md before the quote update runs:

    python check_readme_markers.py [path/to/README.md]

Exits with status 0 when the markers are valid and 1 otherwise.
"""

import argparse
import sys
from pathlib import Path

START_MARKER = "<!-- QUOTE:START -->"
END_MARKER = "<!-- QUOTE:END -->"


def validate_markers(content: str) -> list[str]:
    """Return a list of problems with the quote markers in ``content``.

    An empty list means the content has exactly one START marker followed by
    exactly one END marker.
    """
    errors: list[str] = []
    start_count = content.count(START_MARKER)
    end_count = content.count(END_MARKER)

    if start_count == 0:
        errors.append(f"Missing {START_MARKER} marker.")
    elif start_count > 1:
        errors.append(f"Found {start_count} {START_MARKER} markers; expected exactly one.")

    if end_count == 0:
        errors.append(f"Missing {END_MARKER} marker.")
    elif end_count > 1:
        errors.append(f"Found {end_count} {END_MARKER} markers; expected exactly one.")

    if start_count == 1 and end_count == 1 and content.index(START_MARKER) > content.index(END_MARKER):
        errors.append(f"{START_MARKER} must appear before {END_MARKER}.")

    return errors


def check_readme(path: str | Path) -> list[str]:
    """Read ``path`` as UTF-8 and return marker validation errors."""
    content = Path(path).read_text(encoding="utf-8")
    return validate_markers(content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that a README contains valid quote markers.")
    parser.add_argument(
        "readme",
        nargs="?",
        default="README.md",
        help="Path to the README file to check (default: README.md)",
    )
    args = parser.parse_args(argv)

    try:
        errors = check_readme(args.readme)
    except (OSError, UnicodeError) as error:
        print(f"[ERROR] Could not read {args.readme}: {error}", file=sys.stderr)
        return 1

    if errors:
        for error in errors:
            print(f"[ERROR] {error}", file=sys.stderr)
        return 1

    print(f"[OK] Quote markers are valid in {args.readme}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
