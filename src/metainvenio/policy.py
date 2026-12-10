# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Compare what is on GitHub with the configured rules. Pure logic, no I/O."""

from collections.abc import Collection
from dataclasses import dataclass
from enum import Enum
from typing import Any

from metainvenio.config import Config, RepoPolicy
from metainvenio.snapshot import Observation, Snapshot, canonical_role

ORGANIZATION = "organization"
ADDITIONAL_ROLES = " (additional roles)"

# Repository roles have fixed IDs on GitHub.
MAINTAIN, ADMIN = 2, 5
MAINTAINERS_AND_ADMINS = [
    {"actor_type": "RepositoryRole", "actor_id": role, "bypass_mode": "always"}
    for role in (MAINTAIN, ADMIN)
]

# Rulesets are found by name: one renamed on GitHub is created again.
LINEAR_HISTORY = "Protect branches: no merge commits"
NO_FORCE_PUSH = "Protect branches: no force push"
RESTRICT_PUSHES = "Protect branches: only maintainers push"
PROTECT_TAGS = "Protect tags: only maintainers"


class Kind(Enum):
    """What can be done about a finding."""

    FIX = "fix"  # `sync --run` fixes it
    MANUAL = "manual"  # somebody has to decide
    UNKNOWN = "unknown"  # the token cannot see it


@dataclass(frozen=True)
class Finding:
    """A difference between GitHub and the rules."""

    target: str
    category: str
    key: str
    current: Any
    expected: Any
    kind: Kind = Kind.FIX


def evaluate(
    config: Config, observation: Observation, only: Collection[str] = ()
) -> list[Finding]:
    """Return everything that does not follow the rules.

    Local collaborators, teams and additional rulesets are allowed, so they are
    never findings: the changelog keeps track of them.

    Args:
        config: Configuration with the rules.
        observation: What is on GitHub.
        only: The observation covers only these repositories.
    """
    findings = _evaluate_organization(config, observation)
    for name in only or config.repositories:
        if snapshot := observation.repositories.get(name):
            findings += evaluate_repository(name, config.repositories[name], snapshot)
        else:
            findings.append(
                Finding(name, "repository", "exists", False, True, Kind.MANUAL)
            )
    findings += [
        Finding(name, "repository", "listed", False, True, Kind.MANUAL)
        for name in observation.unlisted
    ]
    return findings


def evaluate_repository(
    name: str, policy: RepoPolicy, snapshot: Snapshot
) -> list[Finding]:
    """Return the differences between a repository and its policy."""
    if snapshot["archived"]:
        return []  # read-only on GitHub

    findings = []
    branch = snapshot["default_branch"]
    if policy.default_branch and branch not in policy.default_branch:
        # Renaming a branch breaks clones and open pull requests: never automatic.
        expected = " or ".join(policy.default_branch)
        findings.append(
            Finding(name, "repository", "default_branch", branch, expected, Kind.MANUAL)
        )

    for key, expected_value in policy.settings.items():
        current = snapshot["settings"][key]
        if current != expected_value:
            findings.append(Finding(name, "setting", key, current, expected_value))

    security = snapshot.get("security")
    for key, enabled in policy.security.items():
        if security is None:
            findings.append(_unknown(name, "security", key))
        elif security[key] != enabled:
            findings.append(Finding(name, "security", key, security[key], enabled))

    if policy.fork_pr_approval:
        current = snapshot.get("fork_pr_approval")
        if current is None:
            findings.append(_unknown(name, "actions", "fork_pr_approval"))
        elif current != policy.fork_pr_approval:
            findings.append(
                Finding(
                    name,
                    "actions",
                    "fork_pr_approval",
                    current,
                    policy.fork_pr_approval,
                )
            )

    findings += _evaluate_rulesets(name, policy, snapshot)

    # Classic protections add up with rulesets, so they can block what rulesets allow.
    if patterns := snapshot.get("classic_branch_protections"):
        key = "classic_branch_protections"
        findings.append(Finding(name, "repository", key, patterns, [], Kind.MANUAL))

    # The teams with an organization role have access to all the repositories anyway.
    if teams := snapshot.get("teams"):
        key = "direct_team_access"
        findings.append(Finding(name, "repository", key, teams, {}, Kind.MANUAL))
    return findings


def expected_rulesets(policy: RepoPolicy) -> list[dict[str, Any]]:
    """Return the rulesets that a repository must have, as sent to the API.

    Who bypasses a ruleset bypasses all its rules. No force pushes must hold for
    maintainers too, so it cannot be in a ruleset that they bypass.
    """
    rulesets = []
    if policy.protected_branches:
        branches = list(policy.protected_branches)
        rulesets += [
            # GitHub checks the whole history of a new branch, and old repositories
            # have merge commits: without bypass, nobody could create a maint-* branch.
            # Pull requests cannot create merge commits anyway: the setting is off.
            _ruleset(
                LINEAR_HISTORY,
                "branch",
                branches,
                ["required_linear_history"],
                MAINTAINERS_AND_ADMINS,
            ),
            _ruleset(NO_FORCE_PUSH, "branch", branches, ["non_fast_forward"], []),
            # Not "update": every pull request would show as blocked, and maintainers
            # would tick a hidden bypass checkbox. Write access decides who can merge.
            _ruleset(
                RESTRICT_PUSHES,
                "branch",
                branches,
                ["creation", "deletion"],
                MAINTAINERS_AND_ADMINS,
            ),
        ]
    if policy.protected_tags:
        rulesets.append(
            _ruleset(
                PROTECT_TAGS,
                "tag",
                list(policy.protected_tags),
                ["creation", "update", "deletion"],
                MAINTAINERS_AND_ADMINS,
            )
        )
    return rulesets


def _ruleset(
    name: str,
    target: str,
    include: list[str],
    rules: list[str],
    bypass_actors: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the API payload of a ruleset."""
    return {
        "name": name,
        "target": target,
        "enforcement": "active",
        "conditions": {"ref_name": {"include": include, "exclude": []}},
        "rules": [{"type": rule} for rule in rules],
        "bypass_actors": bypass_actors,
    }


def _evaluate_rulesets(
    name: str, policy: RepoPolicy, snapshot: Snapshot
) -> list[Finding]:
    """Compare the rulesets managed by this tool, ignoring all the others."""
    expected = expected_rulesets(policy)
    if "rulesets" not in snapshot:
        return [_unknown(name, "ruleset", r["name"]) for r in expected]

    findings = []
    for ruleset in expected:
        wanted = _comparable(ruleset)
        found = snapshot["rulesets"].get(ruleset["name"])
        if found is None:
            findings.append(Finding(name, "ruleset", ruleset["name"], None, wanted))
            continue
        current = {key: found.get(key) for key in wanted}
        current["rules"] = sorted(found["rules"])
        if current["bypass_actors"] is None:
            # Judge the rest on its own, then say that this part is not visible.
            without_bypass = {**wanted, "bypass_actors": None}
            if current == without_bypass:
                kind = Kind.UNKNOWN
                findings.append(
                    Finding(name, "ruleset", ruleset["name"], current, wanted, kind)
                )
                continue
        if current != wanted:
            findings.append(Finding(name, "ruleset", ruleset["name"], current, wanted))
    return findings


def _comparable(ruleset: dict[str, Any]) -> dict[str, Any]:
    """Return an API payload in the same form as a ruleset snapshot."""
    return {
        "target": ruleset["target"],
        "enforcement": ruleset["enforcement"],
        "include": sorted(ruleset["conditions"]["ref_name"]["include"]),
        "exclude": [],
        "rules": sorted(rule["type"] for rule in ruleset["rules"]),
        "bypass_actors": sorted(
            f"{a['actor_type']}:{a['actor_id']}:{a['bypass_mode']}"
            for a in ruleset["bypass_actors"]
        ),
    }


def _evaluate_organization(config: Config, observation: Observation) -> list[Finding]:
    """Compare the organization roles: reported, and changed only by hand."""
    findings = []
    for kind, expected in (("teams", config.team_roles), ("users", config.user_roles)):
        section = observation.organization.get(f"{kind[:-1]}_roles")
        if section is None:
            # Nothing was read when only some repositories were requested.
            if ORGANIZATION in observation.errors:
                findings += [_unknown(ORGANIZATION, kind, name) for name in expected]
            continue
        for name in sorted(expected.keys() | section.keys()):
            current = section.get(name, [])
            wanted = [canonical_role(role) for role in expected.get(name, ())]
            for role in wanted:
                if role not in current:
                    findings.append(
                        Finding(ORGANIZATION, kind, name, current, role, Kind.MANUAL)
                    )
            if extra := [role for role in current if role not in wanted]:
                key = f"{name}{ADDITIONAL_ROLES}"
                findings.append(
                    Finding(ORGANIZATION, kind, key, extra, [], Kind.MANUAL)
                )
    return findings


def _unknown(target: str, category: str, key: str) -> Finding:
    """Return a finding for something that the token cannot see."""
    return Finding(target, category, key, None, None, Kind.UNKNOWN)
