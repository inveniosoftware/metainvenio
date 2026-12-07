# SPDX-FileCopyrightText: 2025-2026 CERN.
# SPDX-License-Identifier: MIT

"""A fake GitHub, so that tests exercise everything except the network."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from metainvenio.github_client import SETTINGS, GitHubClient
from metainvenio.sync import Synchronizer

CONFIG = """
org: testorg
organization:
  teams:
    core-maintainers: All-repository maintain
  users:
    sec: Security manager
defaults:
  default_branch: [master, main]
  settings:
    has_wiki: false
    has_discussions: false
    allow_merge_commit: false
    squash_merge_commit_message: COMMIT_MESSAGES
  security:
    secret_scanning: true
    secret_scanning_push_protection: true
    private_vulnerability_reporting: true
  fork_pr_approval: first_time_contributors
  protected_branches: ["~DEFAULT_BRANCH", "refs/heads/maint-*"]
  protected_tags: ["~ALL"]
repositories:
  repo-a: {}
  repo-b:
    settings:
      has_wiki: true
"""


class FakeGitHub(requests.Session):
    """Emulate the GitHub endpoints in use, keeping the changes in memory.

    Like GitHub, it hides some data when ``admin`` is False.
    """

    def __init__(self) -> None:
        """Start with an organization that does not follow the rules."""
        super().__init__()
        self.admin = True
        self.forbidden_protections = False
        self.writes: list[tuple[str, str, Any]] = []
        self.failures: dict[str, int] = {}  # end of "METHOD path" -> status
        self.page_size = 100
        self.clock = 0
        self.repos: dict[str, dict[str, Any]] = {}
        self.add_repo("repo-a")
        self.add_repo("repo-b")
        self.roles = {"all_repo_maintain": 1, "security_manager": 2}
        self.role_teams: dict[int, list[str]] = {1: ["core-maintainers"], 2: []}
        self.role_users: dict[int, list[str]] = {1: [], 2: ["sec"]}
        self.members = {"core-maintainers": ["alice", "bob"]}
        self.owners = ["owner"]
        # (members or outside_collaborators, filter) -> logins
        self.weak_2fa: dict[tuple[str, str], list[str]] = {}

    def add_repo(self, name: str, **node: Any) -> dict[str, Any]:
        """Add a repository with the GitHub defaults."""
        settings: dict[str, Any] = {graphql: True for graphql in SETTINGS.values()}
        settings["pullRequestCreationPolicy"] = "ALL"
        settings["squashMergeCommitTitle"] = "COMMIT_OR_PR_TITLE"
        settings["squashMergeCommitMessage"] = "PR_BODY"
        self.repos[name] = {
            "node": {
                "id": f"ID_{name}",
                "name": name,
                "isArchived": False,
                "isPrivate": False,
                "defaultBranchRef": {"name": "master"},
                **settings,
                **node,
            },
            "collaborators": {},
            "teams": {},
            "rulesets": {},
            "classic": [],
            "analysis": {"secret_scanning": {"status": "disabled"}},
            "reporting": False,
            "approval": "first_time_contributors_new_to_github",
        }
        return self.repos[name]

    def request(  # type: ignore[override]
        self, method: str, url: str, **kwargs: Any
    ) -> requests.Response:
        """Answer a request."""
        parts = urlsplit(url)
        params = {k: v[0] for k, v in parse_qs(parts.query).items()}
        params.update(kwargs.get("params") or {})
        payload: Any = kwargs.get("json")
        for suffix, status in self.failures.items():
            if f"{method} {parts.path}".endswith(suffix):
                return self._response({"message": "nope"}, status)

        if parts.path == "/graphql":
            return self._graphql(payload or {})
        kind = parts.path.removeprefix("/orgs/testorg/")
        if kind in ("members", "outside_collaborators"):
            logins = self.weak_2fa.get((kind, params.get("filter", "")), [])
            if params.get("role") == "admin":
                logins = self.owners
            return self._page([{"login": u} for u in logins], url, 1)
        if method != "GET":
            self.writes.append((method, parts.path, payload))
        status, body = self._rest(method, parts.path, payload)
        if method == "GET" and isinstance(body, list):
            return self._page(body, url.split("?")[0], int(params.get("page", 1)))
        return self._response(body, status)

    def _page(self, items: list[Any], url: str, page: int) -> requests.Response:
        """Return one page of a list, with the link to the next one."""
        start, end = (page - 1) * self.page_size, page * self.page_size
        response = self._response(items[start:end])
        if end < len(items):
            response.headers["Link"] = f'<{url}?page={page + 1}>; rel="next"'
        return response

    def _graphql(self, payload: dict[str, Any]) -> requests.Response:
        """Answer a GraphQL operation."""
        query, variables = payload["query"], payload["variables"]
        if "viewer {" in query:
            return self._response({"data": {"viewer": {"login": "admin"}}})
        if "mutation" in query:
            self.writes.append(("MUTATION", "/graphql", variables["input"]))
            values = dict(variables["input"])
            node_id = values.pop("repositoryId")
            for repo in self.repos.values():
                if repo["node"]["id"] == node_id:
                    repo["node"].update(values)
            return self._response({"data": {}})

        if self.forbidden_protections and "branchProtectionRules" in query:
            path = ["organization", "repositories", "nodes", 0, "branchProtectionRules"]
            error = {"message": "Resource not accessible", "path": path}
            return self._response({"data": None, "errors": [error, error]})
        assert "privacy: PUBLIC" in query
        start = int(variables["cursor"] or 0)
        nodes = [
            {
                **repo["node"],
                "viewerCanAdminister": self.admin,
                "branchProtectionRules": {
                    "nodes": [{"pattern": p} for p in repo["classic"] if self.admin]
                },
            }
            for repo in self.repos.values()
            if not repo["node"]["isPrivate"]
        ]
        end = start + self.page_size
        page = {
            "pageInfo": {"hasNextPage": end < len(nodes), "endCursor": str(end)},
            "nodes": nodes[start:end],
        }
        return self._response({"data": {"organization": {"repositories": page}}})

    def _rest(self, method: str, path: str, payload: Any) -> tuple[int, Any]:
        """Answer a REST request with a status and a body."""
        if match := re.fullmatch(r"/repos/testorg/([^/]+)(/.*)?", path):
            return self._repo(method, self.repos[match[1]], match[2] or "", payload)
        if path == "/orgs/testorg/organization-roles":
            roles = [{"name": n, "id": i} for n, i in self.roles.items()]
            return 200, {"total_count": len(roles), "roles": roles}
        if match := re.fullmatch(r"/orgs/testorg/teams/([^/]+)/members", path):
            if match[1] not in self.members:
                return 404, {"message": "Not Found"}
            return 200, [{"login": login} for login in self.members[match[1]]]

        prefix = "/orgs/testorg/organization-roles"
        if match := re.fullmatch(rf"{prefix}/(\d+)/teams", path):
            return 200, [{"slug": s} for s in self.role_teams[int(match[1])]]
        if match := re.fullmatch(rf"{prefix}/(\d+)/users", path):
            inherited = {"login": "alice", "assignment": "indirect"}
            users = [{"login": u} for u in self.role_users[int(match[1])]]
            return 200, [*users, inherited]
        raise AssertionError(f"Unexpected request: {method} {path}")

    def _repo(
        self, method: str, repo: dict[str, Any], path: str, payload: Any
    ) -> tuple[int, Any]:
        """Answer a REST request about a repository."""
        match method, path:
            case "GET", "":
                return 200, {"security_and_analysis": repo["analysis"]}
            case "GET", "/private-vulnerability-reporting":
                return 200, {"enabled": repo["reporting"]}
            case ("PUT" | "DELETE"), "/private-vulnerability-reporting":
                repo["reporting"] = method == "PUT"
                return 204, None
            case "PATCH", "" if "security_and_analysis" in payload:
                repo["analysis"].update(payload["security_and_analysis"])
                return 200, {}
            case "PATCH", "":
                if "squash_merge_commit_message" in payload:
                    assert "squash_merge_commit_title" in payload
                for key, value in payload.items():
                    repo["node"][SETTINGS[key]] = value
                return 200, {}
            case "GET", "/collaborators":
                users = repo["collaborators"].items()
                return 200, [{"login": u, "role_name": r} for u, r in users]
            case "GET", "/teams":
                teams = repo["teams"].items()
                inherited = {"slug": "core-maintainers", "permission": "maintain"}
                return 200, [
                    *({"slug": t, "permission": p} for t, p in teams),
                    {**inherited, "access_source": "organization"},
                ]
            case "GET", "/actions/permissions/fork-pr-contributor-approval":
                return 200, {"approval_policy": repo["approval"]}
            case "PUT", "/actions/permissions/fork-pr-contributor-approval":
                repo["approval"] = payload["approval_policy"]
                return 204, None
            case "GET", "/rulesets":
                # As on GitHub, the list does not have the rules.
                keys = ("id", "name", "target")
                return 200, [{k: r[k] for k in keys} for r in repo["rulesets"].values()]
            case "POST", "/rulesets":
                self.save_ruleset(repo, len(repo["rulesets"]) + 1, payload)
                return 201, {}

        ruleset_id = int(path.removeprefix("/rulesets/"))
        if method == "PUT":
            # As on GitHub, what is not sent is kept.
            self.save_ruleset(
                repo, ruleset_id, {**repo["rulesets"][ruleset_id], **payload}
            )
        ruleset = dict(repo["rulesets"][ruleset_id])
        if not self.admin:
            del ruleset["bypass_actors"]
        return 200, ruleset

    def save_ruleset(
        self, repo: dict[str, Any], ruleset_id: int, payload: dict[str, Any]
    ) -> None:
        """Store a ruleset with a new modification time."""
        self.clock += 1
        repo["rulesets"][ruleset_id] = {
            **payload,
            "id": ruleset_id,
            "updated_at": f"2026-01-01T10:00:{self.clock:02}.000+02:00",
        }

    @staticmethod
    def _response(body: Any, status: int = 200) -> requests.Response:
        """Build a response."""
        response = requests.Response()
        response.status_code = status
        response._content = b"" if body is None else json.dumps(body).encode()
        return response


@pytest.fixture
def github() -> FakeGitHub:
    """Return the fake GitHub."""
    return FakeGitHub()


@pytest.fixture(autouse=True)
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the waiting times instead of waiting."""
    waited: list[float] = []
    monkeypatch.setattr("metainvenio.github_client.time.sleep", waited.append)
    return waited


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """Return the path of a valid configuration."""
    path = tmp_path / "repositories.yaml"
    path.write_text(CONFIG)
    return path


@pytest.fixture
def synchronizer(github: FakeGitHub, config_path: Path) -> Callable[[], Synchronizer]:
    """Return a function that starts a new run, reloading all the files."""

    def create() -> Synchronizer:
        client = GitHubClient("secret", "testorg", session=github)
        return Synchronizer(config_path, "secret", client)

    return create


@pytest.fixture(autouse=True)
def home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: Any) -> Path:
    """Never read the real tokens of who runs the tests."""
    path = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(path))
    monkeypatch.delenv("METAINVENIO_TOKEN", raising=False)
    return path
