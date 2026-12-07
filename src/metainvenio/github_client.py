# SPDX-FileCopyrightText: 2025-2026 CERN.
# SPDX-License-Identifier: MIT

"""GitHub API layer: the only module that talks to GitHub."""

import logging
import time
from collections.abc import Iterator
from typing import Any

import requests

API_URL = "https://api.github.com"
TIMEOUT = 30
MAX_ATTEMPTS = 4
MAX_WAIT = 120

# Repository settings: REST name -> GraphQL name. They are read with GraphQL because
# REST hides the merge settings from tokens without write access.
SETTINGS = {
    "has_issues": "hasIssuesEnabled",
    "has_projects": "hasProjectsEnabled",
    "has_pull_requests": "hasPullRequestsEnabled",
    "has_wiki": "hasWikiEnabled",
    "has_discussions": "hasDiscussionsEnabled",
    "has_sponsorships": "hasSponsorshipsEnabled",
    "pull_request_creation_policy": "pullRequestCreationPolicy",
    "allow_merge_commit": "mergeCommitAllowed",
    "allow_squash_merge": "squashMergeAllowed",
    "squash_merge_commit_title": "squashMergeCommitTitle",
    "squash_merge_commit_message": "squashMergeCommitMessage",
    "allow_rebase_merge": "rebaseMergeAllowed",
    "allow_update_branch": "allowUpdateBranch",
    "allow_auto_merge": "autoMergeAllowed",
    "delete_branch_on_merge": "deleteBranchOnMerge",
    "web_commit_signoff_required": "webCommitSignoffRequired",
}
# Settings that the REST API cannot change.
GRAPHQL_ONLY_SETTINGS = {"has_discussions", "has_sponsorships"}

REPOSITORIES_QUERY = """
query($org: String!, $cursor: String) {
  organization(login: $org) {
    repositories(
      first: 50, after: $cursor, privacy: PUBLIC, orderBy: {field: NAME, direction: ASC}
    ) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id name isArchived
        defaultBranchRef { name }
        %s
      }
    }
  }
}
""" % " ".join(
    SETTINGS.values()
)

# Apart from the rest, because some tokens are not allowed to read it.
BRANCH_PROTECTIONS_QUERY = """
query($org: String!, $cursor: String) {
  organization(login: $org) {
    repositories(
      first: 50, after: $cursor, privacy: PUBLIC, orderBy: {field: NAME, direction: ASC}
    ) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name viewerCanAdminister
        branchProtectionRules(first: 50) { nodes { pattern } }
      }
    }
  }
}
"""

# Security features, free in public repositories.
PRIVATE_REPORTING = "private_vulnerability_reporting"
SECURITY = ("secret_scanning", "secret_scanning_push_protection", PRIVATE_REPORTING)

UPDATE_REPOSITORY_MUTATION = """
mutation($input: UpdateRepositoryInput!) {
  updateRepository(input: $input) { clientMutationId }
}
"""


class GitHubError(Exception):
    """A request to GitHub failed."""


class ReadOnlyError(Exception):
    """A change was attempted with a read-only client."""


class GitHubClient:
    """Thin client for the GitHub REST and GraphQL APIs, scoped to an organization."""

    def __init__(
        self,
        token: str,
        org: str,
        read_only: bool = True,
        session: requests.Session | None = None,
    ) -> None:
        """Initialize the client.

        Args:
            token: GitHub API token.
            org: GitHub organization name.
            read_only: Refuse to send any request that changes something.
            session: HTTP session to use, for testing.
        """
        self.org = org
        self.read_only = read_only
        self.logger = logging.getLogger(__name__)
        self._session = session or requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    # Reads

    def get_viewer(self) -> str:
        """Return the login of the owner of the token."""
        login: str = self._graphql("query { viewer { login } }", {})["viewer"]["login"]
        return login

    def get_repositories(self) -> list[dict[str, Any]]:
        """Return all public repositories in the organization, as GraphQL nodes."""
        return self._paginate_repositories(REPOSITORIES_QUERY)

    def get_branch_protections(self) -> dict[str, list[str]]:
        """Return the patterns of the classic branch protections of each repository.

        Repositories are left out when the token cannot tell: GitHub returns an empty
        list, not an error, to those who are not admins.
        """
        protections = {}
        for node in self._paginate_repositories(BRANCH_PROTECTIONS_QUERY):
            patterns = [r["pattern"] for r in node["branchProtectionRules"]["nodes"]]
            if patterns or node["viewerCanAdminister"]:
                protections[node["name"]] = sorted(patterns)
        return protections

    def get_collaborators(self, repo: str) -> list[dict[str, Any]]:
        """Return the users with direct access to a repository."""
        return list(
            self._paginate(f"{self._repo(repo)}/collaborators", affiliation="direct")
        )

    def get_teams(self, repo: str) -> list[dict[str, Any]]:
        """Return the teams with access to a repository."""
        return list(self._paginate(f"{self._repo(repo)}/teams"))

    def get_rulesets(self, repo: str) -> list[dict[str, Any]]:
        """Return the full rulesets defined in a repository."""
        path = f"{self._repo(repo)}/rulesets"
        return [
            self._request("GET", f"{path}/{ruleset['id']}").json()
            for ruleset in self._paginate(path, includes_parents="false")
        ]

    def get_fork_pr_approval(self, repo: str) -> str:
        """Return which fork pull requests need approval to run workflows."""
        policy: str = self._request("GET", self._fork_pr_approval(repo)).json()[
            "approval_policy"
        ]
        return policy

    def get_security(self, repo: str) -> dict[str, bool]:
        """Return which security features are enabled in a public repository."""
        path = self._repo(repo)
        features = self._request("GET", path).json().get("security_and_analysis")
        if not features:
            raise GitHubError("hidden from this token")
        security = {
            name: features.get(name, {}).get("status") == "enabled"
            for name in SECURITY
            if name != PRIVATE_REPORTING
        }
        reporting = self._request("GET", f"{path}/private-vulnerability-reporting")
        return {**security, PRIVATE_REPORTING: reporting.json()["enabled"]}

    def get_organization_roles(self) -> list[dict[str, Any]]:
        """Return the roles available in the organization."""
        roles: list[dict[str, Any]] = self._request(
            "GET", f"/orgs/{self.org}/organization-roles"
        ).json()["roles"]
        return roles

    def get_role_teams(self, role_id: int) -> list[dict[str, Any]]:
        """Return the teams holding an organization role."""
        return list(
            self._paginate(f"/orgs/{self.org}/organization-roles/{role_id}/teams")
        )

    def get_role_users(self, role_id: int) -> list[dict[str, Any]]:
        """Return the users holding an organization role."""
        return list(
            self._paginate(f"/orgs/{self.org}/organization-roles/{role_id}/users")
        )

    def get_team_members(self, team: str) -> list[dict[str, Any]]:
        """Return the members of a team."""
        return list(self._paginate(f"/orgs/{self.org}/teams/{team}/members"))

    def get_owners(self) -> list[dict[str, Any]]:
        """Return the owners of the organization."""
        return list(self._paginate(f"/orgs/{self.org}/members", role="admin"))

    def get_logins_by_2fa(self, filter_: str) -> list[str]:
        """Return the members and outside collaborators with weak or no 2FA.

        Only the owners of the organization can see it.

        Args:
            filter_: Either ``2fa_disabled`` or ``2fa_insecure``.
        """
        return [
            user["login"]
            for kind in ("members", "outside_collaborators")
            for user in self._paginate(f"/orgs/{self.org}/{kind}", filter=filter_)
        ]

    # Writes

    def update_settings(
        self, repo: str, node_id: str, settings: dict[str, Any]
    ) -> None:
        """Change settings of a repository, given with their REST names."""
        rest = {k: v for k, v in settings.items() if k not in GRAPHQL_ONLY_SETTINGS}
        graphql = {
            SETTINGS[k]: v for k, v in settings.items() if k in GRAPHQL_ONLY_SETTINGS
        }
        if rest:
            self._request("PATCH", self._repo(repo), json=rest)
        if graphql:
            self._check_writable("updateRepository")
            self._graphql(
                UPDATE_REPOSITORY_MUTATION,
                {"input": {"repositoryId": node_id, **graphql}},
            )

    def update_security(self, repo: str, features: dict[str, bool]) -> None:
        """Enable or disable security features of a public repository."""
        path = self._repo(repo)
        analysis = {
            name: {"status": "enabled" if enabled else "disabled"}
            for name, enabled in features.items()
            if name != PRIVATE_REPORTING
        }
        if analysis:
            self._request("PATCH", path, json={"security_and_analysis": analysis})
        if PRIVATE_REPORTING in features:
            method = "PUT" if features[PRIVATE_REPORTING] else "DELETE"
            self._request(method, f"{path}/private-vulnerability-reporting")

    def set_fork_pr_approval(self, repo: str, policy: str) -> None:
        """Set which fork pull requests need approval to run workflows."""
        self._request(
            "PUT", self._fork_pr_approval(repo), json={"approval_policy": policy}
        )

    def create_ruleset(self, repo: str, ruleset: dict[str, Any]) -> None:
        """Create a ruleset in a repository."""
        self._request("POST", f"{self._repo(repo)}/rulesets", json=ruleset)

    def update_ruleset(
        self, repo: str, ruleset_id: int, ruleset: dict[str, Any]
    ) -> None:
        """Replace a ruleset in a repository."""
        self._request("PUT", f"{self._repo(repo)}/rulesets/{ruleset_id}", json=ruleset)

    # Internals

    def _repo(self, repo: str) -> str:
        """Return the API path of a repository."""
        return f"/repos/{self.org}/{repo}"

    def _fork_pr_approval(self, repo: str) -> str:
        """Return the API path of the fork pull requests approval policy."""
        return f"{self._repo(repo)}/actions/permissions/fork-pr-contributor-approval"

    def _check_writable(self, operation: str) -> None:
        """Raise if the client is not allowed to change anything."""
        if self.read_only:
            raise ReadOnlyError(f"Refused in read-only mode: {operation}")

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        """Run a GraphQL operation and return its data."""
        body = self._send(
            "POST",
            f"{API_URL}/graphql",
            retry_errors="mutation" not in query,
            json={"query": query, "variables": variables},
        ).json()
        if body.get("errors"):
            raise GitHubError(
                f"GraphQL request failed: {_graphql_messages(body['errors'])}"
            )
        data: dict[str, Any] = body["data"]
        return data

    def _paginate_repositories(self, query: str) -> list[dict[str, Any]]:
        """Return the repositories of all pages of a GraphQL query."""
        nodes: list[dict[str, Any]] = []
        cursor = None
        while True:
            data = self._graphql(query, {"org": self.org, "cursor": cursor})
            page = data["organization"]["repositories"]
            nodes.extend(page["nodes"])
            if not page["pageInfo"]["hasNextPage"]:
                return nodes
            cursor = page["pageInfo"]["endCursor"]

    def _paginate(self, path: str, **params: Any) -> Iterator[dict[str, Any]]:
        """Yield the items of all pages of a list endpoint."""
        url = f"{API_URL}{path}"
        query: dict[str, Any] | None = {"per_page": 100, **params}
        while url:
            response = self._send("GET", url, retry_errors=True, params=query)
            yield from response.json()
            url = response.links.get("next", {}).get("url", "")
            query = None  # already part of the next URL

    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        """Send a REST request, refusing changes in read-only mode."""
        if method != "GET":
            self._check_writable(f"{method} {path}")
        return self._send(
            method, f"{API_URL}{path}", retry_errors=method == "GET", **kwargs
        )

    def _send(
        self, method: str, url: str, retry_errors: bool, **kwargs: Any
    ) -> requests.Response:
        """Send a request, waiting and retrying when GitHub asks to slow down.

        Server errors are retried only with ``retry_errors``: a change that failed
        with a server error may still have been applied.
        """
        for attempt in range(1, MAX_ATTEMPTS + 1):
            last = attempt == MAX_ATTEMPTS
            try:
                response = self._session.request(method, url, timeout=TIMEOUT, **kwargs)
            except requests.RequestException as e:
                if last or not retry_errors:
                    raise GitHubError(f"{method} {url} failed: {e}") from e
                time.sleep(2**attempt)
                continue

            self.logger.debug("%s %s -> %s", method, url, response.status_code)
            if response.ok:
                return response

            wait = _retry_delay(response, attempt, retry_errors)
            if last or wait is None or wait > MAX_WAIT:
                break
            time.sleep(wait)

        raise GitHubError(
            f"{method} {url} failed with {response.status_code}: {_message(response)}"
        )


def _retry_delay(
    response: requests.Response, attempt: int, retry_errors: bool
) -> float | None:
    """Return the seconds to wait before retrying, or None to give up."""
    if response.status_code in (403, 429):
        if "Retry-After" in response.headers:
            return float(response.headers["Retry-After"])
        if response.headers.get("X-RateLimit-Remaining") == "0":
            reset = float(response.headers.get("X-RateLimit-Reset", 0))
            return max(reset - time.time(), 0) + 1
        if "secondary rate limit" in response.text:
            return 60  # what GitHub asks for when it does not say how long
    if response.status_code >= 500 and retry_errors:
        return float(2**attempt)
    return None


def _graphql_messages(errors: list[dict[str, Any]]) -> str:
    """Return the different error messages, with the fields that caused them."""
    messages = []
    for error in errors:
        # Without the positions in the lists, the same error is shown only once.
        path = ".".join(p for p in error.get("path", []) if isinstance(p, str))
        messages.append(error.get("message", "?") + (f" ({path})" if path else ""))
    return "; ".join(dict.fromkeys(messages))


def _message(response: requests.Response) -> str:
    """Return the error message sent by GitHub, with the validation details."""
    try:
        body = response.json()
        details = body.get("errors")
        message = str(body.get("message", ""))
    except (ValueError, AttributeError):
        return response.text[:200]
    return f"{message} {details}" if details else message
