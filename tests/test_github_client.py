# SPDX-FileCopyrightText: 2025-2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the GitHub API layer."""

import logging
from collections.abc import Callable
from typing import Any

import pytest
import requests

from metainvenio.github_client import GitHubClient, GitHubError, ReadOnlyError
from tests.conftest import FakeGitHub


class Scripted(requests.Session):
    """A session that returns the given responses in order."""

    def __init__(self, *responses: tuple[int, dict[str, str]] | Exception) -> None:
        """Store the responses, as status and headers."""
        super().__init__()
        self.responses = list(responses)

    def request(self, *args: Any, **kwargs: Any) -> requests.Response:
        """Return the next response."""
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        response = requests.Response()
        response.status_code = item[0]
        response.headers.update(item[1])
        response._content = b'{"approval_policy": "p", "message": "m", "errors": ["e"]}'
        return response


def test_lists_are_read_completely(github: FakeGitHub) -> None:
    """Both REST and GraphQL lists follow the pages."""
    github.page_size = 2
    for i in range(5):
        github.add_repo(f"extra-{i}")
    github.repos["repo-a"]["collaborators"] = {f"u{i}": "push" for i in range(5)}
    client = GitHubClient("t", "testorg", session=github)
    assert len(client.get_repositories()) == 7
    assert len(client.get_collaborators("repo-a")) == 5


def test_read_only_client_refuses_every_write(github: FakeGitHub) -> None:
    """Nothing is sent, for REST and GraphQL."""
    client = GitHubClient("t", "testorg", session=github)
    writes: tuple[Callable[[], None], ...] = (
        lambda: client.update_settings("repo-a", "ID", {"has_wiki": False}),
        lambda: client.update_settings("repo-a", "ID", {"has_discussions": False}),
        lambda: client.set_fork_pr_approval("repo-a", "x"),
        lambda: client.create_ruleset("repo-a", {}),
        lambda: client.update_ruleset("repo-a", 1, {}),
    )
    for write in writes:
        with pytest.raises(ReadOnlyError):
            write()
    assert github.writes == []


def test_waits_when_rate_limited(sleeps: list[float]) -> None:
    """GitHub says how long to wait, also for writes."""
    session = Scripted((403, {"Retry-After": "7"}), (204, {}))
    client = GitHubClient("t", "o", read_only=False, session=session)
    client.set_fork_pr_approval("r", "p")
    assert sleeps == [7]


def test_waits_when_there_are_too_many_requests(
    sleeps: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """GitHub does not always say how long to wait."""
    session = Scripted((403, {}), (200, {}))
    text = property(lambda self: "You have exceeded a secondary rate limit")
    monkeypatch.setattr(requests.Response, "text", text)
    assert GitHubClient("t", "o", session=session).get_fork_pr_approval("r") == "p"
    assert sleeps == [60]


def test_gives_up_when_the_wait_is_too_long(sleeps: list[float]) -> None:
    """An hour-long wait is an error."""
    headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "99999999999"}
    client = GitHubClient("t", "o", session=Scripted((403, headers)))
    with pytest.raises(GitHubError, match="403"):
        client.get_fork_pr_approval("r")
    assert sleeps == []


def test_retries_failed_reads() -> None:
    """Server and connection errors are retried."""
    session = Scripted((502, {}), requests.ConnectionError("x"), (200, {}))
    assert GitHubClient("t", "o", session=session).get_fork_pr_approval("r") == "p"


@pytest.mark.parametrize("failure", [(502, {}), requests.ConnectionError("x")])
def test_does_not_retry_failed_writes(failure: Any) -> None:
    """The change may have been applied already."""
    session = Scripted(failure, (201, {}))
    client = GitHubClient("t", "o", read_only=False, session=session)
    with pytest.raises(GitHubError):
        client.create_ruleset("r", {})
    assert len(session.responses) == 1


def test_error_has_the_details() -> None:
    """The validation errors of GitHub are shown."""
    client = GitHubClient("t", "o", session=Scripted((422, {})))
    with pytest.raises(GitHubError, match=r"422: m \['e'\]"):
        client.get_fork_pr_approval("r")


def test_graphql_errors_are_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    """GraphQL reports errors with a successful status."""
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"data": null, "errors": [{"message": "denied"}]}'
    session = requests.Session()
    monkeypatch.setattr(session, "request", lambda *a, **k: response)
    with pytest.raises(GitHubError, match="denied"):
        GitHubClient("t", "o", session=session).get_repositories()


def test_token_is_never_logged(
    github: FakeGitHub, caplog: pytest.LogCaptureFixture
) -> None:
    """Debug logs have the requests without the headers."""
    caplog.set_level(logging.DEBUG)
    GitHubClient("secret", "testorg", session=github).get_collaborators("repo-a")
    assert "collaborators" in caplog.text
    assert "secret" not in caplog.text
