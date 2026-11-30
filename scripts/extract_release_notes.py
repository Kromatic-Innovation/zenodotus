#!/usr/bin/env python3
"""Extract one version's CHANGELOG.md section for use as a GitHub Release body.

Used by ``.github/workflows/release.yml`` (and by hand, to backfill releases for
tags that predate the workflow job)::

    python scripts/extract_release_notes.py --version 0.4.0 --output notes.md
    gh release create v0.4.0 --verify-tag --title v0.4.0 --notes-file notes.md

A section starts at the ``## [X.Y.Z]`` heading and ends at the next ``## ``
heading or at the trailing block of ``[X.Y.Z]: <url>`` link-reference
definitions, whichever comes first (a link reference followed by other text
before the next heading is an error). Fences must be closed. ``###`` subheadings (Added, Changed,
Maintenance, ...) are part of the section. Headings inside fenced code blocks
are ignored. The heading line itself is omitted from the output: the release
page already carries the tag name and date.

Fails loudly (exit 1, nothing written) when the version has no section, when
the section is empty, or when it exceeds GitHub's release-body limit, so a
workflow never publishes an empty or truncated release.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# GitHub rejects release bodies longer than this many characters.
GITHUB_BODY_LIMIT = 125_000

_H2 = re.compile(r"^## ")
_LINK_REF = re.compile(r"^\[[^\]]+\]:\s*\S")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


class ReleaseNotesError(Exception):
    """The release notes cannot be produced for the requested version."""


def _scan(lines: list[str]):
    """Yield (line, in_fence) per line, tracking CommonMark-style code fences.

    A fence closes only on the same character, at least as long as the opener.
    Raises ReleaseNotesError if a fence is still open at end of file.
    """
    opener = ""
    for line in lines:
        m = _FENCE.match(line)
        if m and not opener:
            opener = m.group(1)
            yield line, True
        elif m and opener and m.group(1)[0] == opener[0] and len(m.group(1)) >= len(opener):
            opener = ""
            yield line, True
        else:
            yield line, bool(opener)
    if opener:
        raise ReleaseNotesError(
            "CHANGELOG.md ends inside an unclosed code fence; close it so sections parse."
        )


def extract_section(changelog: str, version: str) -> str:
    """Return the body of the ``## [version]`` section of ``changelog``.

    Raises ReleaseNotesError if the section is missing, empty, too long, or if
    a link-reference line appears before the section's real end (which would
    silently cut the notes short).
    """
    heading = re.compile(rf"^## \[{re.escape(version)}\](\s|$)")
    body: list[str] = []
    found = False
    in_refs = False
    for line, in_fence in _scan(changelog.splitlines()):
        if not found:
            found = bool(heading.match(line)) and not in_fence
            continue
        if not in_fence and _H2.match(line):
            break
        if in_refs:
            if line.strip() and not _LINK_REF.match(line):
                raise ReleaseNotesError(
                    f"The '## [{version}]' section has a link-reference line "
                    f"followed by more text ({line[:40]!r}); move link references "
                    "to the end of the file so the notes are not cut short."
                )
        elif not in_fence and _LINK_REF.match(line):
            in_refs = True
        else:
            body.append(line)
    if not found:
        raise ReleaseNotesError(
            f"CHANGELOG.md has no '## [{version}]' section. Add one before tagging."
        )
    text = "\n".join(body).strip()
    if not text:
        raise ReleaseNotesError(
            f"The '## [{version}]' section of CHANGELOG.md is empty. Describe the release."
        )
    if len(text) > GITHUB_BODY_LIMIT:
        raise ReleaseNotesError(
            f"The '## [{version}]' section is {len(text)} characters, over GitHub's "
            f"{GITHUB_BODY_LIMIT}-character release-body limit. Shorten it."
        )
    return text + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--version", required=True, help="bare version, e.g. 0.4.0 (no leading v)")
    parser.add_argument("--changelog", type=Path, default=Path("CHANGELOG.md"))
    parser.add_argument("--output", type=Path, help="write here instead of stdout")
    args = parser.parse_args(argv)
    version = args.version.removeprefix("v")
    try:
        notes = extract_section(args.changelog.read_text(encoding="utf-8"), version)
    except (ReleaseNotesError, OSError, UnicodeDecodeError) as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    if args.output:
        args.output.write_text(notes, encoding="utf-8")
    else:
        sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
