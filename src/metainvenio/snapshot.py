# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Read the configuration of the organization from GitHub into plain dictionaries.

A section that cannot be read is left out of the snapshot and listed in
``Observation.errors``: "unknown" must never be mistaken for "empty".
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from metainvenio.config import Config
from metainvenio.github_client import SETTINGS, GitHubClient, GitHubError
from metainvenio.parallel import parallel_map
from metainvenio.progress import Progress, silent

Snapshot = dict[str, Any]

# Permissions that let somebody maintain a repository.
POWERFUL = ("maintain", "admin")


@dataclass
class Observation:
    """What was read from GitHub in one run."""

    organization: Snapshot = field(default_factory=dict)
    repositories: dict[str, Snapshot] = field(default_factory=dict)
    # Active public repositories that the configuration does not mention.
    unlisted: list[str] = field(default_factory=list)
    # Target (repository or "organization") -> what could not be read.
    errors: dict[str, list[str]] = field(default_factory=dict)
    # IDs needed to apply changes. They are not part of the stored state.
    node_ids: dict[str, str] = field(default_factory=dict)


def observe(
    client: GitHubClient,
    config: Config,
    only: Collection[str] = (),
    progress: Progress = silent,
) -> Observation:
    """Read the organization and its monitored repositories.

    Args:
        client: GitHub client.
        config: Configuration listing the repositories to read.
        only: Read only these repositories, and skip the organization.
        progress: Called before reading each repository.
    """
    observation = Observation()
    names = list(only or config.repositories)
    progress("Reading the list of repositories", 0, len(names) + 1)
    nodes = {node["name"]: node for node in client.get_repositories()}

    protections: dict[str, list[str]] = {}
    try:
        protections = client.get_branch_protections()
    except GitHubError as e:
        observation.errors["classic branch protections"] = [str(e)]

    def read(name: str) -> Snapshot | None:
        """Return the snapshot of a repository, if it exists."""
        node = nodes.get(name)
        return _read_repository(client, node, observation.errors) if node else None

    snapshots = parallel_map(read, names)
    for done, name in enumerate(names):
        progress(f"Reading {name}", done, len(names) + 1)
        snapshot = next(snapshots)
        if snapshot is not None:
            node = nodes[name]
            observation.node_ids[name] = node["id"]
            observation.repositories[name] = snapshot
            if name in protections and not node["isArchived"]:
                snapshot["classic_branch_protections"] = protections[name]

    if not only:
        progress("Reading the organization", len(names), len(names) + 1)
        if config.team_roles or config.user_roles:
            _read_organization(client, config, observation)
        known = config.repositories.keys() | config.ignore
        observation.unlisted = sorted(
            name
            for name, node in nodes.items()
            if name not in known and not node["isArchived"]
        )
    progress("Reading completed", len(names) + 1, len(names) + 1)
    return observation


def canonical_role(name: str) -> str:
    """Return one spelling for a role, however the UI or the API writes it.

    For example, "All-repository maintain" becomes "all_repo_maintain".
    """
    name = name.strip().lower().replace("-", "_").replace(" ", "_")
    return name.replace("all_repository_", "all_repo_")


def _read_section(
    errors: dict[str, list[str]],
    target: str,
    snapshot: Snapshot,
    section: str,
    read: Callable[[], Any],
) -> None:
    """Add a section to the snapshot, or record why it could not be read."""
    try:
        snapshot[section] = read()
    except GitHubError as e:
        errors.setdefault(target, []).append(f"{section}: {e}")


def _read_repository(
    client: GitHubClient, node: dict[str, Any], errors: dict[str, list[str]]
) -> Snapshot:
    """Return the snapshot of one repository."""
    name = node["name"]
    snapshot: Snapshot = {
        "archived": node["isArchived"],
        "default_branch": (node["defaultBranchRef"] or {}).get("name"),
        "settings": {
            rest: _setting_value(rest, node[graphql])
            for rest, graphql in SETTINGS.items()
        },
    }
    if node["isArchived"]:
        return snapshot  # read-only on GitHub, nothing else can change

    sections: dict[str, Callable[[], Any]] = {
        "collaborators": lambda: {
            user["login"]: user["role_name"] for user in client.get_collaborators(name)
        },
        "teams": lambda: {
            team["slug"]: team["permission"]
            for team in client.get_teams(name)
            if team.get("access_source", "direct") == "direct"
        },
        "rulesets": lambda: {
            ruleset["name"]: _ruleset_snapshot(ruleset)
            for ruleset in client.get_rulesets(name)
        },
        "security": lambda: client.get_security(name),
        "fork_pr_approval": lambda: client.get_fork_pr_approval(name),
    }
    for section, read in sections.items():
        _read_section(errors, name, snapshot, section, read)
    return snapshot


def _setting_value(rest_name: str, value: Any) -> Any:
    """Convert a GraphQL value to the one used by the REST API."""
    return value.lower() if rest_name == "pull_request_creation_policy" else value


def _ruleset_snapshot(ruleset: dict[str, Any]) -> Snapshot:
    """Return the relevant parts of a ruleset, in a stable order."""
    ref_name = (ruleset.get("conditions") or {}).get("ref_name") or {}
    snapshot: Snapshot = {
        "id": ruleset["id"],
        "target": ruleset["target"],
        "enforcement": ruleset["enforcement"],
        "include": sorted(ref_name.get("include", [])),
        "exclude": sorted(ref_name.get("exclude", [])),
        "rules": {
            rule["type"]: rule.get("parameters") or {}
            for rule in ruleset.get("rules", [])
        },
        "updated_at": _utc(ruleset["updated_at"]),
    }
    # Only returned to those who can edit the ruleset.
    if ruleset.get("bypass_actors") is not None:
        snapshot["bypass_actors"] = sorted(
            f"{a['actor_type']}:{a.get('actor_id')}:{a.get('bypass_mode', 'always')}"
            for a in ruleset["bypass_actors"]
        )
    return snapshot


def _utc(timestamp: str) -> str:
    """Normalize a timestamp: GitHub uses the time zone of whoever is asking."""
    return datetime.fromisoformat(timestamp).astimezone(UTC).isoformat()


def _read_organization(
    client: GitHubClient, config: Config, observation: Observation
) -> None:
    """Read who holds the organization roles, and who is in the teams."""

    def holders(kind: str) -> Callable[[], dict[str, list[str]]]:
        """Return a function that reads the roles assigned to teams or users."""

        def read() -> dict[str, list[str]]:
            """Return the roles that each team or user holds directly."""
            result: dict[str, list[str]] = {}
            for role, role_id in sorted(role_ids.items()):
                if kind == "teams":
                    items, key = client.get_role_teams(role_id), "slug"
                else:
                    items, key = client.get_role_users(role_id), "login"
                for item in items:
                    if item.get("assignment") != "indirect":
                        result.setdefault(item[key], []).append(role)
            return result

        return read

    def members() -> dict[str, list[str]]:
        """Return who is in the managed teams, and in those that maintain something."""
        teams = set(config.team_roles)
        for repository in observation.repositories.values():
            for team, permission in repository.get("teams", {}).items():
                if permission in POWERFUL:
                    teams.add(team)
        names = sorted(teams)
        users = parallel_map(client.get_team_members, names)
        return {
            team: sorted(user["login"] for user in team_users)
            for team, team_users in zip(names, users, strict=True)
        }

    errors, snapshot = observation.errors, observation.organization
    try:
        role_ids = {
            canonical_role(role["name"]): role["id"]
            for role in client.get_organization_roles()
        }
    except GitHubError as e:
        errors.setdefault("organization", []).append(f"roles: {e}")
    else:
        for kind in ("teams", "users"):
            _read_section(
                errors,
                "organization",
                snapshot,
                f"{kind[:-1]}_roles",
                holders(kind),
            )
    _read_section(errors, "organization", snapshot, "team_members", members)
