# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the progress of long operations."""

import sys
from pathlib import Path

import pytest

from metainvenio.github_client import GitHubClient
from metainvenio.progress import TerminalProgress, format_time
from metainvenio.sync import Synchronizer
from tests.conftest import FakeGitHub


def test_terminal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line is updated with the time left, and cleared at the end."""
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    times = iter([0, 0, 30])
    monkeypatch.setattr("metainvenio.progress.time.monotonic", lambda: next(times))
    progress = TerminalProgress()
    progress("Reading a", 0, 4)
    progress("Reading b", 1, 4)
    progress("Done", 4, 4)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.split("\r\033[K") == [
        "",
        "[0/4] Reading a",
        "[1/4] Reading b (1m 30s left)",
        "",
    ]


def test_not_a_terminal(capsys: pytest.CaptureFixture[str]) -> None:
    """The logs of CI get only some lines."""
    progress = TerminalProgress()
    for i in range(61):
        progress("Step", i, 60)
    assert capsys.readouterr().err.splitlines() == [
        "[0/60] Step",
        "[25/60] Step",
        "[50/60] Step",
        "[60/60] Step",
    ]


def test_format_time() -> None:
    """Durations are short."""
    assert [format_time(s) for s in (0.4, 59, 125)] == ["0s", "59s", "2m 05s"]


def test_operations_report_every_step(github: FakeGitHub, config_path: Path) -> None:
    """Each phase starts from zero and gets to the end."""
    steps: list[tuple[str, int, int]] = []
    client = GitHubClient("secret", "testorg", session=github)
    sync = Synchronizer(config_path, "secret", client, lambda *step: steps.append(step))
    sync.monitor()
    assert steps == [
        ("Reading the list of repositories", 0, 3),
        ("Reading repo-a", 0, 3),
        ("Reading repo-b", 1, 3),
        ("Reading the organization", 2, 3),
        ("Reading completed", 3, 3),
    ]
    steps.clear()
    sync.apply(sync.plan())
    changes = [s for s in steps if s[0].startswith("Chang")]
    assert [done for _, done, _ in changes] == list(range(len(changes)))
    assert changes[-1][1] == changes[-1][2]
