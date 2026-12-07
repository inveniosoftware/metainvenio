# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Present the findings: as a diff for the terminal, as Markdown for the report."""

import json
from itertools import groupby
from typing import Any

from metainvenio.links import organization_link, repository_link
from metainvenio.policy import ADDITIONAL_ROLES, ORGANIZATION, Finding, Kind

SECTIONS = {
    Kind.FIX: ("To apply", "`metainvenio sync --run` makes these changes."),
    Kind.MANUAL: ("To decide", "The tool never changes these."),
    Kind.UNKNOWN: (
        "Not visible",
        "The token used cannot read these, or only partially.",
    ),
}

EXPLANATIONS = {
    "classic_branch_protections": "classic branch protections to replace with rulesets",
    "direct_team_access": "teams with direct access: only single people should have it",
    "listed": "not in the configuration: add to `repositories` or `ignore`",
    "exists": "in the configuration, but not a public repository on GitHub",
}


def render_diff(findings: list[Finding]) -> str:
    """Return the changes to apply as a diff, grouped by repository."""
    lines = []
    for target, group in groupby(_fixable(findings), key=lambda f: f.target):
        lines.append(target)
        for finding in group:
            label = f"{finding.category} {finding.key}"
            if finding.current not in (None, []):
                lines.append(f"- {label}: {_show(finding.current)}")
            lines.append(f"+ {label}: {_show(finding.expected)}")
    return "\n".join(lines)


def render_report(
    org: str,
    findings: list[Finding],
    errors: dict[str, list[str]],
    links: bool = False,
) -> str:
    """Return the Markdown report, grouped by rule to be short with many repositories.

    It has no dates: the same situation always gives the same report, so that a
    different report means that there is something new to look at.

    Args:
        org: GitHub organization name.
        findings: What to report.
        errors: What could not be read.
        links: Link to the pages on GitHub. Not readable in a terminal.
    """
    parts = [f"# Configuration of {org}\n"]
    if not findings and not errors:
        parts.append("\nEverything follows the rules.\n")

    for kind, (title, description) in SECTIONS.items():
        selected = [f for f in findings if f.kind is kind]
        if not selected:
            continue
        parts.append(f"\n## {title}\n\n{description}\n\n")
        groups: dict[str, list[str]] = {}
        for finding in selected:
            target = _link(org, finding) if links else f"`{finding.target}`"
            groups.setdefault(_summary(finding), []).append(target)
        for summary, targets in sorted(groups.items()):
            names = ", ".join(sorted(targets))
            parts.append(f"- {summary} ({len(targets)}): {names}\n")

    if errors:
        parts.append("\n## Errors\n\nThese could not be read.\n\n")
        for target, messages in sorted(errors.items()):
            parts += [f"- `{target}`: {message}\n" for message in messages]

    return "".join(parts)


def _link(org: str, finding: Finding) -> str:
    """Return a link to the page where the finding can be checked."""
    if finding.target == ORGANIZATION:
        name = finding.key.removesuffix(ADDITIONAL_ROLES)
        return organization_link(org, finding.category, name)
    return repository_link(org, finding.target, finding.key, finding.category)


def _fixable(findings: list[Finding]) -> list[Finding]:
    """Return the findings that can be fixed, sorted by target."""
    return sorted(
        (f for f in findings if f.kind is Kind.FIX), key=lambda f: f.target.lower()
    )


def _summary(finding: Finding) -> str:
    """Describe a finding without its target, to group the same ones together."""
    if explanation := EXPLANATIONS.get(finding.key):
        return explanation
    label = f"**{finding.category} {finding.key}**"
    if finding.kind is Kind.UNKNOWN:
        if finding.expected is None:
            return label
        return f"{label}: bypass list hidden, run `metainvenio sync --run` to check it"
    if finding.category == "ruleset":
        return f"{label}: {'create' if finding.current is None else 'restore'}"
    return f"{label}: `{_show(finding.current)}` → `{_show(finding.expected)}`"


def _show(value: Any) -> str:
    """Format a value."""
    return value if isinstance(value, str) else json.dumps(value)
