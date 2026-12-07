"""The required ``CI Required`` check must run on merge-queue batches (#159).

Under a GitHub merge queue, a required check that never triggers on
``merge_group`` leaves every queued PR waiting until the queue timeout. These
tests pin the trigger, and the absence of PR-only context that would break (or
silently mis-evaluate) on a ``merge_group`` event, in the workflow that
produces ``CI Required``. Stdlib only: the dev extras carry no YAML parser, so
the checks read the workflow text directly.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"

# PR-only context named by #159. Any of these in a step needs a merge_group
# guard (or a switch to github.event.merge_group.*).
PR_ONLY_CONTEXT = (
    "github.head_ref",
    "github.base_ref",
    "github.event.pull_request",
    "GITHUB_HEAD_REF",
    "GITHUB_BASE_REF",
)
GUARD = "github.event_name != 'merge_group'"


def _strip_comments(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] if line.lstrip().startswith("#") else line
                     for line in text.splitlines())


def _top_level_block(text: str, key: str) -> str:
    """Return the indented body under a top-level ``key:`` line."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"^{re.escape(key)}:\s*$", line):
            body = []
            for nxt in lines[i + 1:]:
                if nxt and not nxt[0].isspace() and not nxt.lstrip().startswith("#"):
                    break
                body.append(nxt)
            return "\n".join(body)
    raise AssertionError(f"no top-level `{key}:` block in {CI.name}")


def _job_blocks(text: str) -> dict[str, str]:
    jobs = _top_level_block(text, "jobs")
    blocks: dict[str, str] = {}
    current = None
    for line in jobs.splitlines():
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            current = m.group(1)
            blocks[current] = ""
        elif current:
            blocks[current] += line + "\n"
    return blocks


def _required_workflows() -> list[Path]:
    return [p for p in sorted(WORKFLOWS.glob("*.y*ml"))
            if re.search(r"^\s*name:\s*['\"]?CI Required['\"]?\s*$",
                         p.read_text(), re.MULTILINE)]


def test_ci_yml_is_the_only_workflow_producing_ci_required():
    # No path-filtered twin: exactly one workflow defines the CI Required job.
    assert _required_workflows() == [CI]


@pytest.mark.parametrize("wf", _required_workflows(), ids=lambda p: p.name)
def test_triggers_on_merge_group_checks_requested(wf):
    on = _top_level_block(_strip_comments(wf.read_text()), "on")
    m = re.search(r"^  merge_group:\s*\n((?:    .*\n?)*)", on, re.MULTILINE)
    assert m, f"{wf.name}: `on:` has no merge_group trigger"
    assert re.search(r"types:\s*\[\s*checks_requested\s*\]", m.group(1)), (
        f"{wf.name}: merge_group must use types: [checks_requested]"
    )


@pytest.mark.parametrize("wf", _required_workflows(), ids=lambda p: p.name)
def test_pr_only_context_is_guarded_on_merge_group(wf):
    text = _strip_comments(wf.read_text())
    for job, body in _job_blocks(text).items():
        for step in re.split(r"\n\s*- ", body):
            used = [ctx for ctx in PR_ONLY_CONTEXT if ctx in step]
            if used:
                assert GUARD in step or GUARD in body, (
                    f"{wf.name} job {job!r} reads PR-only context {used} "
                    f"without `if: {GUARD}`"
                )


@pytest.mark.parametrize("wf", _required_workflows(), ids=lambda p: p.name)
def test_concurrency_is_merge_group_safe(wf):
    text = _strip_comments(wf.read_text())
    for m in re.finditer(r"concurrency:(.*(?:\n\s{2,}.*)*)", text):
        block = m.group(1)
        assert "head_ref" not in block and "pull_request.number" not in block, (
            f"{wf.name}: concurrency keyed on PR context; use github.ref"
        )


def test_aggregator_treats_a_guarded_skip_as_passing():
    agg = _job_blocks(_strip_comments(CI.read_text()))["ci-required"]
    assert "if: always()" in agg
    assert re.search(r"success\|skipped\)", agg), "skipped must count as green"


def test_guard_check_catches_an_unguarded_pr_only_step(tmp_path):
    """Negative control: the guard test fails on an unguarded head_ref step."""
    bad = tmp_path / "ci.yml"
    bad.write_text(
        "on:\n  merge_group:\n    types: [checks_requested]\n"
        "jobs:\n  lint:\n    name: CI Required\n    steps:\n"
        "      - run: echo ${{ github.head_ref }}\n"
    )
    with pytest.raises(AssertionError, match="PR-only context"):
        test_pr_only_context_is_guarded_on_merge_group(bad)
    bad.write_text(bad.read_text().replace(
        "      - run:", f"      - if: {GUARD}\n        run:"))
    test_pr_only_context_is_guarded_on_merge_group(bad)
