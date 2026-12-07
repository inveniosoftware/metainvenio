# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the saved tokens."""

from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from metainvenio import cli
from tests.conftest import FakeGitHub

TOKENS = """
testorg:
  read: the-read-token
  write: the-write-token
"""


def save(home: Path, content: str, mode: int = 0o600) -> None:
    """Save the file with the tokens."""
    path = home / ".config" / "metainvenio" / "tokens.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(content)
    path.chmod(mode)


@pytest.fixture
def used(monkeypatch: pytest.MonkeyPatch, github: FakeGitHub) -> list[str]:
    """Return the tokens that the commands use."""
    tokens: list[str] = []

    def fake(config: Path, token: str, debug: bool) -> None:
        """Record the token, and stop."""
        tokens.append(token)
        raise SystemExit(0)

    monkeypatch.setattr(cli, "_synchronizer", fake)
    return tokens


def invoke(config_path: Path, *args: str, **kwargs: object) -> Result:
    """Run a command."""
    command = [args[0], "-c", str(config_path), *args[1:]]
    return CliRunner().invoke(cli.main, command, **kwargs)  # type: ignore[arg-type]


def test_write_token_only_to_apply(
    config_path: Path, home: Path, used: list[str]
) -> None:
    """Only --run uses the write token, wherever it is in the command."""
    save(home, TOKENS)
    results = [
        invoke(config_path, "monitor"),
        invoke(config_path, "sync"),
        invoke(config_path, "sync", "--run"),
        CliRunner().invoke(cli.main, ["sync", "--run", "-c", str(config_path)]),
    ]
    assert used == ["the-read-token"] * 2 + ["the-write-token"] * 2
    assert "Using the saved write token of testorg" in results[-1].stderr
    assert not any("-token" in result.output for result in results)


def test_variable_wins(config_path: Path, home: Path, used: list[str]) -> None:
    """The workflow gives the token with a variable."""
    save(home, TOKENS)
    invoke(config_path, "monitor", env={"METAINVENIO_TOKEN": "from-ci"})
    assert used == ["from-ci"]


@pytest.mark.parametrize("content", ["", "other: {write: x}", "testorg: {read: x}"])
def test_missing_token_is_asked(
    config_path: Path, home: Path, used: list[str], content: str
) -> None:
    """The read token never replaces the write one, nor the one of another org."""
    save(home, content)
    result = invoke(config_path, "sync", "--run", input="typed\n")
    assert used == ["typed"]
    assert "GitHub write token of testorg" in result.output
    assert "typed" not in result.output


@pytest.mark.parametrize(
    ("content", "mode", "error"),
    [
        (TOKENS, 0o644, "chmod 600"),
        ("testorg: hush", 0o600, "is not valid"),
        ("testorg: {read: 'hush", 0o600, "is not valid"),
        ("testorg: {read: [hush]}", 0o600, "is not valid"),
    ],
)
def test_wrong_file(
    config_path: Path,
    home: Path,
    used: list[str],
    content: str,
    mode: int,
    error: str,
) -> None:
    """Problems are explained without showing the tokens."""
    save(home, content, mode)
    result = invoke(config_path, "monitor")
    assert result.exit_code == 1
    assert error in result.output
    assert "hush" not in result.output
    assert used == []
