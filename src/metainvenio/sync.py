# SPDX-FileCopyrightText: 2025-2026 CERN.
# SPDX-License-Identifier: MIT

"""Business logic: monitor the organization, and apply the rules to it."""

import copy
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from metainvenio.config import Config, load_config
from metainvenio.github_client import GitHubClient, GitHubError
from metainvenio.history import History
from metainvenio.policy import Finding, Kind, evaluate, expected_rulesets
from metainvenio.progress import Progress, silent
from metainvenio.report import render_report
from metainvenio.snapshot import Observation, observe
from metainvenio.two_factor import WeakAccount, find_weak_accounts


@dataclass
class Plan:
    """What was read from GitHub, and what does not follow the rules."""

    observation: Observation
    findings: list[Finding]

    @property
    def fixes(self) -> list[Finding]:
        """Return the findings that can be fixed."""
        return [f for f in self.findings if f.kind is Kind.FIX]


@dataclass
class MonitorResult:
    """The outcome of a monitoring run."""

    report: str
    changes: list[str]
    needs_attention: bool


class Synchronizer:
    """Operations on one organization, given its configuration file."""

    def __init__(
        self,
        config_path: Path,
        token: str,
        client: GitHubClient | None = None,
        progress: Progress = silent,
    ) -> None:
        """Load the configuration. Nothing can be changed until ``apply``.

        Args:
            config_path: Path to the configuration. The state, the changelog and the
                report are stored in the same folder.
            token: GitHub API token.
            client: GitHub client to use, for testing.
            progress: Called during the long operations.
        """
        self.config: Config = load_config(config_path)
        self.directory = config_path.resolve().parent
        self.history = History(self.directory, self.config.org)
        self.progress = progress
        self.client = client or GitHubClient(token, self.config.org)

    def monitor(self) -> MonitorResult:
        """Update the state, the changelog and the report. Never changes GitHub."""
        observation = observe(self.client, self.config, progress=self.progress)
        self.history.complete(observation)
        findings = evaluate(self.config, observation)
        changes = self.history.record(observation, "detected on GitHub")

        report = render_report(
            self.config.org, findings, observation.errors, links=True
        )
        (self.directory / "REPORT.md").write_text(report, encoding="utf-8")
        return MonitorResult(report, changes, bool(findings or observation.errors))

    def discover(self) -> list[str]:
        """Return the active public repositories that are not in the configuration."""
        known = self.config.repositories.keys() | self.config.ignore
        return [
            repo["name"]
            for repo in self.client.get_repositories()
            if not repo["isArchived"] and repo["name"] not in known
        ]

    def check_2fa(self) -> list[WeakAccount]:
        """Return who has powers without a secure two-factor authentication."""
        return find_weak_accounts(self.client, self.progress)

    def plan(self, only: Collection[str] = ()) -> Plan:
        """Return what would change, without writing anything anywhere.

        Last known values are not used here: changes must rely on fresh data.
        """
        if unknown := set(only) - self.config.repositories.keys():
            raise ValueError(f"Not in the configuration: {', '.join(sorted(unknown))}")
        observation = observe(self.client, self.config, only, self.progress)
        findings = evaluate(self.config, observation, only)
        return Plan(observation, findings)

    def apply(self, plan: Plan, only: Collection[str] = ()) -> list[str]:
        """Apply a plan, and log it in the changelog.

        Args:
            plan: Result of ``plan``, already approved.
            only: The repositories given to ``plan``.

        Returns:
            The errors. One failure does not stop the other changes.
        """
        author = self.client.get_viewer()
        # First log what others did, to keep it separate from what is done here.
        self._record(plan.observation, "detected on GitHub", only)

        errors = []
        self.client.read_only = False
        try:
            for finding, error in self._apply_fixes(plan):
                errors.append(f"{finding.target}: {finding.key}: {error}")
        finally:
            self.client.read_only = True
            after = observe(self.client, self.config, only, self.progress)
            self._record(after, f"applied by @{author} with metainvenio", only)
        return errors

    def _record(
        self, observation: Observation, title: str, only: Collection[str]
    ) -> None:
        """Record a copy of an observation, completed with the last known values."""
        observation = copy.deepcopy(observation)
        self.history.complete(observation)
        self.history.record(observation, title, only)

    def _apply_fixes(self, plan: Plan) -> Iterator[tuple[Finding, GitHubError]]:
        """Apply all the fixes, yielding those that failed."""

        # The settings of a repository are changed together, and so is security.
        def change(fix: Finding) -> tuple[str, ...]:
            """Identify the change that a fix is part of."""
            if fix.category in ("setting", "security"):
                return (fix.target, fix.category)
            return (fix.target, fix.category, fix.key, str(fix.expected))

        changes = [list(group) for _, group in groupby(plan.fixes, key=change)]
        for done, fixes in enumerate(changes):
            self.progress(f"Changing {fixes[0].target}", done, len(changes))
            try:
                self._apply_fix(plan.observation, fixes)
            except GitHubError as e:
                yield fixes[0], e
        self.progress("Changes completed", len(changes), len(changes))

    def _apply_fix(self, observation: Observation, fixes: list[Finding]) -> None:
        """Apply one fix, or all those of the same kind in one repository."""
        fix = fixes[0]
        match fix.category:
            case "setting":
                settings = {f.key: f.expected for f in fixes}
                if "squash_merge_commit_message" in settings:
                    # GitHub accepts the message only together with the title.
                    title = "squash_merge_commit_title"
                    current = observation.repositories[fix.target]["settings"]
                    settings.setdefault(title, current[title])
                self.client.update_settings(
                    fix.target, observation.node_ids[fix.target], settings
                )
            case "security":
                self.client.update_security(
                    fix.target, {f.key: f.expected for f in fixes}
                )
            case "actions":
                self.client.set_fork_pr_approval(fix.target, fix.expected)
            case "ruleset":
                policy = self.config.repositories[fix.target]
                payload = next(
                    r for r in expected_rulesets(policy) if r["name"] == fix.key
                )
                if fix.current is None:
                    self.client.create_ruleset(fix.target, payload)
                else:
                    rulesets = observation.repositories[fix.target]["rulesets"]
                    self.client.update_ruleset(
                        fix.target, rulesets[fix.key]["id"], payload
                    )
            case _:
                raise AssertionError(f"No fix for {fix.category}")
