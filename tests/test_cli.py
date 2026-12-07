# SPDX-FileCopyrightText: 2025-2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the command line interface."""

from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result

from metainvenio.cli import main
from tests.conftest import FakeGitHub


@pytest.fixture(autouse=True)
def fake_session(github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every client use the fake GitHub."""
    monkeypatch.setattr("metainvenio.github_client.requests.Session", lambda: github)


def invoke(config_path: Path, command: str, *args: str, **kwargs: Any) -> Result:
    """Run a command with a token in the environment."""
    kwargs.setdefault("env", {"METAINVENIO_TOKEN": "secret"})
    return CliRunner().invoke(main, [command, "-c", str(config_path), *args], **kwargs)


def test_sync_is_a_dry_run_by_default(config_path: Path, github: FakeGitHub) -> None:
    """The changes are shown, not applied."""
    result = invoke(config_path, "sync")
    assert result.exit_code == 0
    assert "\n- setting has_wiki: true\n+ setting has_wiki: false" in result.output
    assert "Dry run" in result.output
    assert github.writes == []


def test_sync_run_shows_the_changes_and_asks(
    config_path: Path, github: FakeGitHub
) -> None:
    """Without a confirmation nothing is applied."""
    result = invoke(config_path, "sync", "--run", input="n\n")
    assert result.exit_code == 1
    assert "+ setting has_wiki: false" in result.output
    assert github.writes == []


def test_sync_run(config_path: Path, github: FakeGitHub) -> None:
    """Once confirmed the changes are applied, and then there is nothing left."""
    result = invoke(config_path, "sync", "--run", input="y\n")
    assert result.exit_code == 0, result.output
    assert github.writes
    assert "Nothing to apply" in invoke(config_path, "sync").output


def test_sync_run_stores_what_the_monitoring_cannot_see(
    config_path: Path, github: FakeGitHub
) -> None:
    """Even without changes, the report is clean again afterwards."""
    invoke(config_path, "sync", "--run", input="y\n")
    repo = github.repos["repo-a"]
    github.save_ruleset(repo, 1, dict(repo["rulesets"][1]))  # modified and restored
    github.writes.clear()

    github.admin = False
    assert invoke(config_path, "monitor").exit_code == 3
    github.admin = True
    assert "Nothing to apply" in invoke(config_path, "sync", "--run").output
    github.admin = False
    assert invoke(config_path, "monitor").exit_code == 0
    assert github.writes == []


def test_sync_reports_failures(config_path: Path, github: FakeGitHub) -> None:
    """A failed change gives a failed command."""
    path = "/repos/testorg/repo-a/private-vulnerability-reporting"
    github.failures = {f"PUT {path}": 403}
    result = invoke(config_path, "sync", "--run", input="y\n")
    assert result.exit_code == 1
    assert "1 changes failed" in result.output


def test_sync_of_an_unknown_repository(config_path: Path) -> None:
    """A typo is reported without a traceback."""
    result = invoke(config_path, "sync", "--repo", "nope")
    assert result.exit_code == 1
    assert "Error: Not in the configuration: nope" in result.output


def test_monitor_exit_codes(config_path: Path, github: FakeGitHub) -> None:
    """Scripts can tell when the report needs attention."""
    assert invoke(config_path, "monitor").exit_code == 3
    invoke(config_path, "sync", "--run", input="y\n")
    assert invoke(config_path, "monitor").exit_code == 0
    github.failures = {"/graphql": 401}
    assert invoke(config_path, "monitor").exit_code == 1


def test_discover(config_path: Path, github: FakeGitHub) -> None:
    """The output can be pasted in the configuration."""
    github.add_repo("new")
    assert invoke(config_path, "discover").output == "  new: {}\n"


def test_token_prompt_is_hidden(config_path: Path) -> None:
    """The token is asked when missing, and not echoed."""
    result = invoke(
        config_path, "sync", "--debug", env={"METAINVENIO_TOKEN": ""}, input="hush\n"
    )
    assert result.exit_code == 0
    assert "GitHub read token of testorg" in result.output
    assert "hush" not in result.output


def test_invalid_configuration(config_path: Path) -> None:
    """A mistake is reported without a traceback."""
    config_path.write_text("org: 1")
    result = invoke(config_path, "sync")
    assert result.exit_code == 1
    assert "Error: 'org' must be" in result.output
