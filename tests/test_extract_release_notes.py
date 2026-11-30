"""Tests for scripts/extract_release_notes.py (the GitHub Release body extractor).

No network. The real-CHANGELOG tests pin the sections the release backfill reads.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
_spec = importlib.util.spec_from_file_location(
    "extract_release_notes", ROOT / "scripts" / "extract_release_notes.py"
)
ern = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ern)

SAMPLE = """# Changelog

## [Unreleased]

### Maintenance

- pending thing

## [1.2.0] - 2026-01-02

Intro line.

### Added

- one

### Maintenance

- two

```
## not a heading
```

## [1.1.0] - 2026-01-01

- older

[1.2.0]: https://example.invalid/compare/v1.1.0...v1.2.0
[1.1.0]: https://example.invalid/releases/tag/v1.1.0
"""


def test_keeps_subheadings_and_stops_at_next_version():
    out = ern.extract_section(SAMPLE, "1.2.0")
    assert out.startswith("Intro line.")
    assert "### Added" in out and "### Maintenance" in out
    assert "## not a heading" in out
    assert "older" not in out and "pending thing" not in out
    assert "## [1.2.0]" not in out


def test_last_section_stops_at_link_reference_block():
    assert ern.extract_section(SAMPLE, "1.1.0") == "- older\n"


def test_version_match_is_exact():
    with pytest.raises(ern.ReleaseNotesError, match=r"no '## \[1\.2\]'"):
        ern.extract_section(SAMPLE, "1.2")


def test_missing_version_fails():
    with pytest.raises(ern.ReleaseNotesError, match=r"no '## \[9\.9\.9\]' section"):
        ern.extract_section(SAMPLE, "9.9.9")


def test_empty_section_fails():
    with pytest.raises(ern.ReleaseNotesError, match="empty"):
        ern.extract_section("## [1.0.0] - x\n\n## [0.9.0] - y\n- a\n", "1.0.0")


def test_oversized_section_fails():
    big = "## [1.0.0] - x\n" + "x" * (ern.GITHUB_BODY_LIMIT + 1) + "\n"
    with pytest.raises(ern.ReleaseNotesError, match="over GitHub"):
        ern.extract_section(big, "1.0.0")


def test_real_changelog_0_4_0():
    out = ern.extract_section(CHANGELOG.read_text(encoding="utf-8"), "0.4.0")
    assert "###" in out
    assert "## [0.3.0]" not in out and "[0.4.0]: https://" not in out


def test_real_changelog_0_1_1_is_short_and_bounded():
    out = ern.extract_section(CHANGELOG.read_text(encoding="utf-8"), "0.1.1")
    assert out.startswith("Initial packaging refinement")
    assert "0.1.0" not in out


def test_real_changelog_0_1_0_stops_before_link_references():
    out = ern.extract_section(CHANGELOG.read_text(encoding="utf-8"), "0.1.0")
    assert out.startswith("Initial bootstrap scaffold")
    assert "https://" not in out


def test_cli_missing_version_exits_nonzero_and_writes_nothing(tmp_path, capsys):
    dest = tmp_path / "notes.md"
    rc = ern.main(["--version", "9.9.9", "--changelog", str(CHANGELOG), "--output", str(dest)])
    assert rc == 1
    assert not dest.exists()
    assert "::error::" in capsys.readouterr().err


def test_cli_strips_leading_v_and_writes_output(tmp_path):
    dest = tmp_path / "notes.md"
    rc = ern.main(["--version", "v0.4.0", "--changelog", str(CHANGELOG), "--output", str(dest)])
    assert rc == 0
    assert dest.read_text(encoding="utf-8").strip()
