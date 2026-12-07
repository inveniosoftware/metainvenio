# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Load and validate the ``repositories.yaml`` configuration file."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from metainvenio.github_client import SECURITY, SETTINGS

FORK_PR_APPROVALS = (
    "first_time_contributors_new_to_github",
    "first_time_contributors",
    "all_external_contributors",
)


class ConfigError(ValueError):
    """The configuration file is invalid."""


@dataclass(frozen=True)
class RepoPolicy:
    """The rules that a repository is expected to follow."""

    default_branch: tuple[str, ...]
    settings: dict[str, Any]
    security: dict[str, bool]
    fork_pr_approval: str | None
    protected_branches: tuple[str, ...]
    protected_tags: tuple[str, ...]


@dataclass(frozen=True)
class Config:
    """The parsed configuration: one policy per monitored repository."""

    org: str
    team_roles: dict[str, tuple[str, ...]] = field(default_factory=dict)
    user_roles: dict[str, tuple[str, ...]] = field(default_factory=dict)
    repositories: dict[str, RepoPolicy] = field(default_factory=dict)
    ignore: frozenset[str] = frozenset()


def load_config(path: Path) -> Config:
    """Read the configuration file and resolve the policy of each repository.

    Raises:
        ConfigError: If the file is not valid.
    """
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"{path} is not valid YAML: {e}") from e

    raw = _mapping(raw, "the configuration")
    _reject_unknown(
        raw, {"org", "organization", "defaults", "repositories", "ignore"}, "top level"
    )
    org = raw.get("org")
    if not isinstance(org, str) or not org:
        raise ConfigError("'org' must be the name of the GitHub organization")

    organization = _mapping(raw.get("organization"), "organization")
    _reject_unknown(organization, {"teams", "users"}, "organization")

    defaults = _mapping(raw.get("defaults"), "defaults")
    repositories = {
        str(name): _build_policy(defaults, _mapping(overrides, name), str(name))
        for name, overrides in _mapping(raw.get("repositories"), "repositories").items()
    }
    _build_policy(defaults, {}, "defaults")  # validate even without repositories

    ignore = frozenset(_strings(raw.get("ignore") or [], "ignore"))
    if both := ignore & repositories.keys():
        raise ConfigError(f"Both in 'repositories' and 'ignore': {sorted(both)}")

    return Config(
        org=org,
        team_roles=_roles(organization.get("teams"), "organization.teams"),
        user_roles=_roles(organization.get("users"), "organization.users"),
        repositories=repositories,
        ignore=ignore,
    )


def _build_policy(
    defaults: dict[str, Any], overrides: dict[str, Any], where: str
) -> RepoPolicy:
    """Merge the overrides of one repository on top of the defaults."""
    allowed = set(RepoPolicy.__dataclass_fields__)
    _reject_unknown(defaults, allowed, "defaults")
    _reject_unknown(overrides, allowed, where)

    settings = {
        **_mapping(defaults.get("settings"), "defaults.settings"),
        **_mapping(overrides.get("settings"), f"{where}.settings"),
    }
    _reject_unknown(settings, set(SETTINGS), f"{where}.settings")
    for key, value in settings.items():
        expected_type = str if key in _TEXT_SETTINGS else bool
        if not isinstance(value, expected_type):
            raise ConfigError(
                f"{where}.settings.{key} must be a {expected_type.__name__}"
            )

    security = {
        **_mapping(defaults.get("security"), "defaults.security"),
        **_mapping(overrides.get("security"), f"{where}.security"),
    }
    _reject_unknown(security, set(SECURITY), f"{where}.security")
    if not all(isinstance(value, bool) for value in security.values()):
        raise ConfigError(f"{where}.security values must be a bool")

    merged = {**defaults, **overrides}
    approval = merged.get("fork_pr_approval")
    if approval is not None and approval not in FORK_PR_APPROVALS:
        raise ConfigError(
            f"{where}.fork_pr_approval must be one of {', '.join(FORK_PR_APPROVALS)}"
        )
    return RepoPolicy(
        default_branch=_strings(
            merged.get("default_branch") or [], f"{where}.default_branch"
        ),
        settings=settings,
        security=security,
        fork_pr_approval=approval,
        protected_branches=_strings(
            merged.get("protected_branches") or [], f"{where}.protected_branches"
        ),
        protected_tags=_strings(
            merged.get("protected_tags") or [], f"{where}.protected_tags"
        ),
    )


_TEXT_SETTINGS = {
    "pull_request_creation_policy",
    "squash_merge_commit_title",
    "squash_merge_commit_message",
}


def _mapping(value: Any, where: str) -> dict[str, Any]:
    """Return the value as a dictionary, an empty one when it is missing."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"'{where}' must be a mapping")
    return value


def _strings(value: Any, where: str) -> tuple[str, ...]:
    """Return a string or a list of strings as a tuple."""
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise ConfigError(f"'{where}' must be a string or a list of strings")
    return tuple(values)


def _roles(value: Any, where: str) -> dict[str, tuple[str, ...]]:
    """Return a mapping of team or user names to their organization roles."""
    return {
        name: _strings(roles, f"{where}.{name}")
        for name, roles in _mapping(value, where).items()
    }


def _reject_unknown(value: dict[str, Any], allowed: set[str], where: str) -> None:
    """Fail on unknown keys, so that a typo never silently disables a rule."""
    if unknown := value.keys() - allowed:
        raise ConfigError(
            f"Unknown keys in {where}: {', '.join(sorted(map(str, unknown)))}"
        )
