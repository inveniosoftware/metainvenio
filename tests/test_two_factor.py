# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the two-factor authentication check."""

from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from metainvenio.cli import main
from tests.conftest import FakeGitHub


@pytest.fixture(autouse=True)
def fake_session(github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every client use the fake GitHub."""
    monkeypatch.setattr("metainvenio.github_client.requests.Session", lambda: github)


def check(config_path: Path) -> Result:
    """Run the command."""
    env = {"METAINVENIO_TOKEN": "secret"}
    return CliRunner().invoke(main, ["check-2fa", "-c", str(config_path)], env=env)


def test_everybody_is_secure(config_path: Path) -> None:
    """A clean result is successful."""
    result = check(config_path)
    assert result.exit_code == 0
    assert "All owners, admins and maintainers have secure 2FA" in result.output


def test_lists_only_accounts_with_powers(config_path: Path, github: FakeGitHub) -> None:
    """Every way of getting powers is considered, and nothing is saved."""
    github.roles["all_repo_triage"] = 3
    github.role_teams = {1: ["core-maintainers"], 2: [], 3: ["triagers"]}
    github.role_users = {1: [], 2: ["sec"], 3: ["triager"]}
    github.members.update(triagers=["triager"], local=["dave"], devs=["writer"])
    github.repos["repo-a"]["collaborators"] = {"carol": "maintain", "writer": "push"}
    github.repos["repo-b"]["teams"] = {"local": "admin", "devs": "push"}
    github.add_repo("old", isArchived=True)["collaborators"] = {"writer": "admin"}
    github.weak_2fa = {
        ("members", "2fa_disabled"): ["owner", "bob", "writer", "triager", "nobody"],
        ("members", "2fa_insecure"): ["sec", "dave", "bob"],
        ("outside_collaborators", "2fa_disabled"): ["carol"],
    }

    result = check(config_path)
    assert result.exit_code == 3
    assert result.stdout.splitlines() == [
        "bob: no 2FA",
        "  all_repo_maintain (team core-maintainers)",
        "carol: no 2FA",
        "  maintain on repo-a",
        "owner: no 2FA",
        "  organization owner",
        "dave: insecure 2FA",
        "  admin on repo-b (team local)",
        "sec: insecure 2FA",
        "  security_manager",
    ]
    assert list(config_path.parent.iterdir()) == [config_path]
    assert github.writes == []


@pytest.mark.parametrize(
    "path", ["/members", "/outside_collaborators", "/organization-roles", "/teams"]
)
def test_incomplete_check_fails(
    config_path: Path, github: FakeGitHub, path: str
) -> None:
    """Something that cannot be read is never taken as secure."""
    github.weak_2fa = {("members", "2fa_disabled"): ["bob"]}
    github.failures = {path: 403}
    result = check(config_path)
    assert result.exit_code == 1
    assert "The check is not complete" in result.output
