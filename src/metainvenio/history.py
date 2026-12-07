# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Keep the last known state and a changelog, because GitHub keeps no history."""

import copy
import json
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from metainvenio.links import organization_link, repository_link
from metainvenio.snapshot import Observation, Snapshot

CHANGELOG_HEADER = """# Configuration changelog

Every change seen in the GitHub organization, newest first.
Written by metainvenio: do not edit.
"""


@dataclass
class State:
    """The last known configuration of the organization."""

    org: str
    organization: Snapshot = field(default_factory=dict)
    repositories: dict[str, Snapshot] = field(default_factory=dict)


class History:
    """The state and changelog files, stored next to the configuration."""

    def __init__(self, directory: Path, org: str) -> None:
        """Load the state, starting from an empty one if there is none."""
        self.state_path = directory / "state.json"
        self.changelog_path = directory / "CHANGELOG.md"
        self.is_new = not self.state_path.exists()
        self.state = State(org)
        if not self.is_new:
            self.state = State(**json.loads(self.state_path.read_text("utf-8")))
            if self.state.org != org:
                raise ValueError(
                    f"{self.state_path} belongs to '{self.state.org}', not to '{org}'"
                )

    def complete(self, observation: Observation) -> None:
        """Fill what could not be read with the last known values."""
        _carry_over(self.state.organization, observation.organization)
        for name, snapshot in observation.repositories.items():
            previous = self.state.repositories.get(name, {})
            _carry_over(previous, snapshot)
            for key, ruleset in snapshot.get("rulesets", {}).items():
                old = previous.get("rulesets", {}).get(key, {})
                # Same timestamp: the hidden bypass list has not changed either.
                if all(old.get(k) == ruleset[k] for k in ("id", "updated_at")):
                    _carry_over(old, ruleset)

    def record(
        self, observation: Observation, title: str, only: Collection[str] = ()
    ) -> list[str]:
        """Save a completed observation, and log what changed since the last one.

        Args:
            observation: What was read, after calling ``complete``.
            title: Title of the changelog entry.
            only: The observation covers only these repositories.

        Returns:
            The lines added to the changelog.
        """
        old, new = self.state, copy.deepcopy(self.state)
        new.repositories = dict(observation.repositories)
        if only:
            for name, snapshot in old.repositories.items():
                if name not in only:
                    new.repositories[name] = snapshot
        else:
            new.organization = observation.organization

        if self.is_new:
            lines = [f"Started monitoring {len(new.repositories)} repositories."]
        else:
            lines = _describe("organization", old.organization, new.organization)
            for name in sorted(old.repositories.keys() | new.repositories.keys()):
                before = old.repositories.get(name)
                after = new.repositories.get(name)
                if before is None:
                    lines.append(f"`{name}`: monitoring started")
                elif after is None:
                    lines.append(
                        f"`{name}`: monitoring stopped (removed from the "
                        "configuration, or no longer visible on GitHub)"
                    )
                else:
                    lines += _describe(name, before, after)

        # The changelog goes first: if interrupted, the change is logged again
        # instead of being lost.
        if lines:
            self._log(title, lines)
        self.state, self.is_new = new, False
        content = json.dumps(vars(new), indent=2, sort_keys=True) + "\n"
        _write(self.state_path, content)
        return lines

    def _log(self, title: str, lines: list[str]) -> None:
        """Add an entry on top of the changelog."""
        entries = ""
        if self.changelog_path.exists():
            entries = self.changelog_path.read_text("utf-8")
            entries = entries.removeprefix(CHANGELOG_HEADER)
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        entry = f"\n## {now}: {title}\n\n" + "".join(
            f"- {_add_link(self.state.org, line)}\n" for line in lines
        )
        _write(self.changelog_path, CHANGELOG_HEADER + entry + entries)


def _write(path: Path, content: str) -> None:
    """Replace a file in one step, so that it is never half written."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _carry_over(previous: Snapshot, snapshot: Snapshot) -> None:
    """Copy the missing keys from the previous snapshot."""
    for key, value in previous.items():
        snapshot.setdefault(key, copy.deepcopy(value))


def _add_link(org: str, line: str) -> str:
    """Link the target of a line to the page where the change can be seen."""
    if not line.startswith("`"):
        return line
    target, _, text = line[1:].partition("`: ")
    section, *path = text.split(": ")[0].split(" / ")
    if target == "organization":
        kind = {"team_members": "teams", "team_roles": "teams", "user_roles": "users"}
        link = organization_link(org, kind.get(section, ""), path[0] if path else "")
    else:
        # A setting can have its own page, such as the wiki.
        topics = [*path[:1], section] if section == "settings" else [section]
        link = repository_link(org, target, *topics)
    return f"{link}: {text}"


def _describe(target: str, old: Snapshot, new: Snapshot) -> list[str]:
    """Return one line for each difference between two snapshots."""
    return [f"`{target}`: {line}" for line in _diff("", old, new)]


def _diff(path: str, old: Any, new: Any) -> list[str]:
    """Compare two values recursively."""
    if old == new:
        return []
    if isinstance(old, dict) and isinstance(new, dict):
        lines = []
        for key in sorted(old.keys() | new.keys()):
            where = f"{path} / {key}" if path else key
            if key not in old:
                lines.append(f"{where}: added {_show(new[key])}")
            elif key not in new:
                # A hidden bypass list is not a removed one.
                if key != "bypass_actors":
                    lines.append(f"{where}: removed (was {_show(old[key])})")
            else:
                lines += _diff(where, old[key], new[key])
        return lines
    if isinstance(old, list) and isinstance(new, list):
        return [f"{path}: added {_show(v)}" for v in new if v not in old] + [
            f"{path}: removed {_show(v)}" for v in old if v not in new
        ]
    return [f"{path}: {_show(old)} → {_show(new)}"]


def _show(value: Any) -> str:
    """Format a value for the changelog."""
    return f"`{json.dumps(value, sort_keys=True)}`"
