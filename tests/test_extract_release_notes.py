"""Tests for scripts/extract_release_notes.py (the GitHub Release body extractor, issue 144).

No network. The script is loaded by path because scripts/ is not an installed package.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
_spec = importlib.util.spec_from_file_location(
    "extract_release_notes", ROOT / "scripts" / "extract_release_notes.py"
)
ern = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ern)

REAL = CHANGELOG.read_text(encoding="utf-8")
REAL_VERSIONS = re.findall(r"^## \[(\d[^\]]*)\]", REAL, flags=re.MULTILINE)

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


def test_keeps_subheadings():
    out = ern.extract_section(SAMPLE, "1.2.0")
    assert out.startswith("Intro line.")
    assert "### Added" in out and "### Maintenance" in out


def test_stops_at_next_version_and_omits_heading():
    out = ern.extract_section(SAMPLE, "1.2.0")
    assert "older" not in out and "pending thing" not in out
    assert "## [1.2.0]" not in out


def test_heading_inside_fence_is_kept_as_content():
    assert "## not a heading" in ern.extract_section(SAMPLE, "1.2.0")


def test_last_section_stops_at_link_reference_block():
    assert ern.extract_section(SAMPLE, "1.1.0") == "- older\n"


def test_output_has_single_trailing_newline_and_keeps_inner_blank_lines():
    out = ern.extract_section("## [1.0.0]\n\n\nA\n\nB\n\n\n## [0.9.0]\n- x\n", "1.0.0")
    assert out == "A\n\nB\n"


def test_crlf_input():
    out = ern.extract_section("## [1.0.0] - d\r\n- a\r\n## [0.9.0]\r\n- b\r\n", "1.0.0")
    assert out.strip() == "- a"


@pytest.mark.parametrize("version", ["1.2", "1x2x0", "Unreleased", "9.9.9"])
def test_missing_or_inexact_version_fails(version):
    with pytest.raises(ern.ReleaseNotesError, match=r"no '## \["):
        ern.extract_section(SAMPLE.replace("[Unreleased]", "[Next]"), version)


def test_version_with_no_date_and_prerelease_match():
    text = "## [1.0.0-rc.1]\n- a\n## [1.0.0]\n- b\n"
    assert ern.extract_section(text, "1.0.0-rc.1") == "- a\n"
    assert ern.extract_section(text, "1.0.0") == "- b\n"


@pytest.mark.parametrize(
    "text",
    [
        "## [1.0.0] - x\n\n## [0.9.0] - y\n- a\n",  # blank, then next heading
        "## [1.0.0] - x\n\n[1.0.0]: https://example.invalid/a\n",  # ends at link refs
        "## [1.0.0] - x\n   \n",  # ends at EOF
    ],
)
def test_empty_section_fails(text):
    with pytest.raises(ern.ReleaseNotesError, match="is empty"):
        ern.extract_section(text, "1.0.0")


def test_size_limit_boundary():
    ok = "## [1.0.0]\n" + "x" * ern.GITHUB_BODY_LIMIT + "\n"
    assert len(ern.extract_section(ok, "1.0.0").strip()) == ern.GITHUB_BODY_LIMIT
    with pytest.raises(ern.ReleaseNotesError, match="over GitHub"):
        ern.extract_section("## [1.0.0]\n" + "x" * (ern.GITHUB_BODY_LIMIT + 1), "1.0.0")


def test_unclosed_fence_fails():
    with pytest.raises(ern.ReleaseNotesError, match="unclosed code fence"):
        ern.extract_section("## [1.0.0]\n```\nfoo\n## [0.9.0]\n- b\n", "1.0.0")


def test_tilde_fence_is_honoured():
    tilde = "## [1.0.0]\n~~~\n## x\n[a]: b\n~~~\n- z\n## [0.9.0]\n- b\n"
    out = ern.extract_section(tilde, "1.0.0")
    assert "## x" in out and "- z" in out and "- b" not in out


def test_other_fence_marker_does_not_close_a_fence():
    mixed = "## [1.0.0]\n```\n~~~\n## x\n```\n- z\n## [0.9.0]\n- b\n"
    out = ern.extract_section(mixed, "1.0.0")
    assert "## x" in out and "- z" in out and "- b" not in out


def test_fenced_version_heading_is_not_a_section():
    text = "## [0.5.0]\n```\n## [1.0.0]\n- fake\n```\n## [1.0.0]\n- real\n"
    assert ern.extract_section(text, "1.0.0") == "- real\n"


def test_link_reference_inside_fence_does_not_end_section():
    text = "## [1.0.0]\n```\n[a]: b\n```\n- tail\n## [0.9.0]\n- x\n"
    assert "- tail" in ern.extract_section(text, "1.0.0")


def test_link_reference_followed_by_text_fails():
    with pytest.raises(ern.ReleaseNotesError, match="link-reference"):
        ern.extract_section("## [1.0.0]\n- a\n[x]: https://e.invalid\n- b\n", "1.0.0")


def test_real_changelog_has_the_released_versions():
    assert {"0.1.0", "0.1.1", "0.2.0", "0.3.0", "0.4.0"} <= set(REAL_VERSIONS)


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_every_real_section_extracts_cleanly(version):
    out = ern.extract_section(REAL, version)
    assert out.strip()
    assert not re.search(r"^## ", out, flags=re.MULTILINE)
    assert not re.search(r"^\[[^\]]+\]:\s*http", out, flags=re.MULTILINE)
    # The section is not cut short: its last prose line is in the output.
    section = REAL.split(f"## [{version}]", 1)[1]
    body = re.split(r"^## |^\[[^\]]+\]:\s", section, maxsplit=1, flags=re.MULTILINE)[0]
    last = [ln for ln in body.splitlines() if ln.strip()][-1]
    assert out.rstrip().endswith(last.rstrip())


def _write_changelog(tmp_path, text=SAMPLE):
    path = tmp_path / "CHANGELOG.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_cli_writes_output_and_strips_leading_v(tmp_path):
    dest = tmp_path / "notes.md"
    rc = ern.main(
        [
            "--version",
            "v1.2.0",
            "--changelog",
            str(_write_changelog(tmp_path)),
            "--output",
            str(dest),
        ]
    )
    assert rc == 0
    assert dest.read_text(encoding="utf-8") == ern.extract_section(SAMPLE, "1.2.0")


def test_cli_stdout_mode(tmp_path, capsys):
    rc = ern.main(["--version", "1.1.0", "--changelog", str(_write_changelog(tmp_path))])
    assert rc == 0
    assert capsys.readouterr().out == "- older\n"


@pytest.mark.parametrize(
    "version, text",
    [
        ("9.9.9", SAMPLE),
        ("1.0.0", "## [1.0.0]\n\n## [0.9.0]\n- a\n"),
        ("1.0.0", "## [1.0.0]\n" + "x" * (ern.GITHUB_BODY_LIMIT + 1) + "\n"),
    ],
)
def test_cli_failures_exit_1_write_nothing_and_annotate(tmp_path, capsys, version, text):
    dest = tmp_path / "notes.md"
    rc = ern.main(
        [
            "--version",
            version,
            "--changelog",
            str(_write_changelog(tmp_path, text)),
            "--output",
            str(dest),
        ]
    )
    assert rc == 1
    assert not dest.exists()
    assert capsys.readouterr().err.startswith("::error::")


def test_cli_missing_file_and_bad_encoding(tmp_path, capsys):
    assert ern.main(["--version", "1.0.0", "--changelog", str(tmp_path / "nope.md")]) == 1
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"## [1.0.0]\n\xff\xfe\n")
    assert ern.main(["--version", "1.0.0", "--changelog", str(bad)]) == 1
    assert capsys.readouterr().err.count("::error::") == 2
