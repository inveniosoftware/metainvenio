# SPDX-FileCopyrightText: 2025-2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the business logic, from the configuration to the GitHub requests."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from metainvenio.policy import (
    LINEAR_HISTORY,
    NO_FORCE_PUSH,
    PROTECT_TAGS,
    RESTRICT_PUSHES,
    Finding,
    Kind,
)
from metainvenio.sync import Synchronizer
from tests.conftest import FakeGitHub

New = Callable[[], Synchronizer]


def find(findings: list[Finding], target: str, key: str) -> Finding | None:
    """Return a finding, if it exists."""
    return next((f for f in findings if (f.target, f.key) == (target, key)), None)


def run(synchronizer: New, *only: str) -> list[str]:
    """Plan and apply everything."""
    sync = synchronizer()
    return sync.apply(sync.plan(only), only)


def changelog(config_path: Path) -> str:
    """Return the content of the changelog."""
    return (config_path.parent / "CHANGELOG.md").read_text()


class TestApply:
    """Tests for the changes made to GitHub."""

    def test_second_run_has_nothing_to_do(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """What is applied is recognized as correct afterwards."""
        assert run(synchronizer) == []
        assert github.writes
        github.writes.clear()
        plan = synchronizer().plan()
        assert plan.findings == []
        assert run(synchronizer) == []
        assert github.writes == []

    def test_settings(self, synchronizer: New, github: FakeGitHub) -> None:
        """Settings are changed together, respecting the exceptions."""
        run(synchronizer)
        node_a, node_b = (github.repos[r]["node"] for r in ("repo-a", "repo-b"))
        assert node_a["hasWikiEnabled"] is False
        assert node_b["hasWikiEnabled"] is True
        assert node_a["hasDiscussionsEnabled"] is False
        # Not in the configuration: untouched.
        assert node_a["autoMergeAllowed"] is True
        assert node_a["squashMergeCommitTitle"] == "COMMIT_OR_PR_TITLE"
        assert len([w for w in github.writes if "has_wiki" in (w[2] or {})]) == 1
        assert github.repos["repo-a"]["approval"] == "first_time_contributors"

    def test_security(
        self, synchronizer: New, github: FakeGitHub, config_path: Path
    ) -> None:
        """Features are enabled, and can be disabled."""
        run(synchronizer)
        repo_a = github.repos["repo-a"]
        assert repo_a["reporting"] is True
        assert repo_a["analysis"] == {
            "secret_scanning": {"status": "enabled"},
            "secret_scanning_push_protection": {"status": "enabled"},
        }

        text = config_path.read_text().replace("reporting: true", "reporting: false")
        config_path.write_text(text)
        run(synchronizer)
        assert repo_a["reporting"] is False

    def test_hidden_security(self, synchronizer: New, github: FakeGitHub) -> None:
        """What the token cannot see is unknown, not disabled."""
        github.repos["repo-a"]["analysis"] = None
        finding = find(synchronizer().plan().findings, "repo-a", "secret_scanning")
        assert finding and finding.kind is Kind.UNKNOWN

    def test_rulesets(self, synchronizer: New, github: FakeGitHub) -> None:
        """Maintainers can create branches and tag, but nobody can force push."""
        run(synchronizer)
        rulesets = {r["name"]: r for r in github.repos["repo-a"]["rulesets"].values()}
        assert rulesets.keys() == {
            LINEAR_HISTORY,
            NO_FORCE_PUSH,
            RESTRICT_PUSHES,
            PROTECT_TAGS,
        }

        linear, force = rulesets[LINEAR_HISTORY], rulesets[NO_FORCE_PUSH]
        pushes = rulesets[RESTRICT_PUSHES]
        assert linear["rules"] == [{"type": "required_linear_history"}]
        assert force["rules"] == [{"type": "non_fast_forward"}]
        assert force["bypass_actors"] == []
        # Updates are not restricted: GitHub would block merging pull requests.
        assert {r["type"] for r in pushes["rules"]} == {"creation", "deletion"}
        assert {r["type"] for r in rulesets[PROTECT_TAGS]["rules"]} == {
            "creation",
            "update",
            "deletion",
        }
        # GitHub checks the whole history of a new branch, with its old merge commits.
        for ruleset in (linear, pushes, rulesets[PROTECT_TAGS]):
            assert [a["actor_id"] for a in ruleset["bypass_actors"]] == [2, 5]
        for ruleset in (linear, force, pushes):
            assert ruleset["conditions"]["ref_name"]["include"] == [
                "~DEFAULT_BRANCH",
                "refs/heads/maint-*",
            ]
        assert rulesets[PROTECT_TAGS]["target"] == "tag"

    def test_modified_ruleset_is_restored(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """A managed ruleset is updated in place, the others are left alone."""
        run(synchronizer)
        rulesets = github.repos["repo-a"]["rulesets"]
        managed = next(r for r in rulesets.values() if r["name"] == PROTECT_TAGS)
        extra = {**managed, "name": "local rule"}
        github.save_ruleset(github.repos["repo-a"], 99, extra)
        github.save_ruleset(
            github.repos["repo-a"],
            managed["id"],
            {**managed, "enforcement": "disabled"},
        )
        github.writes.clear()

        run(synchronizer)
        assert [(m, p) for m, p, _ in github.writes] == [
            ("PUT", f"/repos/testorg/repo-a/rulesets/{managed['id']}")
        ]
        assert rulesets[managed["id"]]["enforcement"] == "active"

    def test_organization_roles_are_only_reported(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """Missing and additional roles are for an owner to change."""
        github.role_teams = {1: [], 2: ["others"]}
        findings = synchronizer().plan().findings
        for key in ("core-maintainers", "others (additional roles)"):
            finding = find(findings, "organization", key)
            assert finding and finding.kind is Kind.MANUAL
        assert not find(findings, "organization", "sec")
        run(synchronizer)
        assert not [w for w in github.writes if "/orgs/" in w[1]]

    def test_local_access_is_never_changed(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """Direct access of teams is reported, the one of people is allowed."""
        github.repos["repo-a"]["collaborators"] = {"carol": "maintain"}
        github.repos["repo-a"]["teams"] = {"developers": "push"}
        run(synchronizer)
        assert not [w for w in github.writes if "collaborators" in w[1]]
        assert github.repos["repo-a"]["collaborators"] == {"carol": "maintain"}
        assert github.repos["repo-a"]["teams"] == {"developers": "push"}
        [finding] = synchronizer().plan().findings
        assert (finding.key, finding.kind) == ("direct_team_access", Kind.MANUAL)
        access = "[`repo-a`](https://github.com/testorg/repo-a/settings/access)"
        assert access in synchronizer().monitor().report

    def test_only_some_repositories(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """The other repositories and the organization are not touched or forgotten."""
        synchronizer().monitor()
        run(synchronizer, "repo-a")
        assert github.writes
        assert all(
            "repo-a" in p or (b or {}).get("repositoryId") == "ID_repo-a"
            for _, p, b in github.writes
        )
        state = synchronizer().history.state
        assert state.repositories.keys() == {"repo-a", "repo-b"}
        assert state.organization["team_members"] == {
            "core-maintainers": ["alice", "bob"]
        }
        with pytest.raises(ValueError, match="nope"):
            synchronizer().plan(["nope"])

    def test_one_failure_does_not_stop_the_others(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """Failures are returned, and the rest is applied."""
        sync = synchronizer()
        plan = sync.plan()
        github.failures = {"repo-a/rulesets": 422}
        errors = sync.apply(plan)
        assert len(errors) == 4
        assert all("422" in e and e.startswith("repo-a") for e in errors)
        assert len(github.repos["repo-b"]["rulesets"]) == 4
        assert sync.client.read_only


class TestPlan:
    """Tests for the findings that need a decision."""

    def test_writes_nothing(
        self, synchronizer: New, github: FakeGitHub, config_path: Path
    ) -> None:
        """A dry run has no effects, on GitHub or locally."""
        assert synchronizer().plan().fixes
        assert github.writes == []
        assert list(config_path.parent.iterdir()) == [config_path]

    def test_manual_findings(self, synchronizer: New, github: FakeGitHub) -> None:
        """Risky or unclear situations are reported, never fixed."""
        github.repos["repo-a"]["node"]["defaultBranchRef"] = {"name": "trunk"}
        github.repos["repo-a"]["classic"] = ["v1"]
        github.add_repo("new")
        github.add_repo("old", isArchived=True)
        findings = synchronizer().plan().findings
        for target, key in [
            ("repo-a", "default_branch"),
            ("repo-a", "classic_branch_protections"),
            ("new", "listed"),
        ]:
            finding = find(findings, target, key)
            assert finding and finding.kind is Kind.MANUAL
        assert not [f for f in findings if f.target == "old"]

    def test_archived_repositories_are_skipped(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """They are read-only: only the fact that they are archived is logged."""
        synchronizer().monitor()
        github.repos["repo-b"]["node"]["isArchived"] = True
        github.failures = {"repo-b/collaborators": 500, "repo-b/rulesets": 500}
        result = synchronizer().monitor()
        assert result.changes == ["`repo-b`: archived: `false` → `true`"]
        assert "repo-b" not in result.report
        run(synchronizer)
        assert github.writes
        assert not [w for w in github.writes if "repo-b" in str(w)]

    def test_missing_repository(self, synchronizer: New, github: FakeGitHub) -> None:
        """A deleted or renamed repository is reported."""
        del github.repos["repo-b"]
        assert find(synchronizer().plan().findings, "repo-b", "exists")

    def test_classic_protections_are_optional(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """A token that cannot read them can do all the rest."""
        github.forbidden_protections = True
        plan = synchronizer().plan()
        assert plan.fixes
        assert plan.observation.errors == {
            "classic branch protections": [
                "GraphQL request failed: Resource not accessible "
                "(organization.repositories.nodes.branchProtectionRules)"
            ]
        }
        only = synchronizer().plan(["repo-a"])
        assert not [f for f in only.findings if f.target == "organization"]

    def test_unreadable_is_not_empty(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """Without seeing the rulesets, none is created."""
        github.failures = {"/rulesets": 403, "/organization-roles": 403}
        plan = synchronizer().plan()
        assert not [f for f in plan.fixes if f.category in ("ruleset", "teams")]
        unknown = find(plan.findings, "repo-a", PROTECT_TAGS)
        assert unknown and unknown.kind is Kind.UNKNOWN
        assert find(plan.findings, "organization", "core-maintainers")
        assert plan.observation.errors.keys() == {"repo-a", "repo-b", "organization"}

    def test_discover(self, synchronizer: New, github: FakeGitHub) -> None:
        """Only the active repositories that are not listed are returned."""
        github.add_repo("new")
        github.add_repo("old", isArchived=True)
        github.add_repo("secret", isPrivate=True)
        assert synchronizer().discover() == ["new"]

    def test_private_names_are_not_published(
        self, synchronizer: New, github: FakeGitHub, config_path: Path
    ) -> None:
        """Nothing is written about private repositories that are not configured."""
        github.add_repo("secret", isPrivate=True)
        synchronizer().monitor()
        for path in config_path.parent.iterdir():
            assert "secret" not in path.read_text().replace("secret_scanning", "")


class TestHistory:
    """Tests for the state, the changelog and the report."""

    def test_monitor_never_writes_to_github(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """Monitoring only reads."""
        assert synchronizer().monitor().needs_attention
        assert github.writes == []

    def test_quiet_when_nothing_changes(
        self, synchronizer: New, config_path: Path
    ) -> None:
        """The same situation gives identical files: no commit, no notification."""

        def files() -> dict[str, str]:
            return {p.name: p.read_text() for p in config_path.parent.iterdir()}

        synchronizer().monitor()
        before = files()
        assert before.keys() == {
            "repositories.yaml",
            "state.json",
            "CHANGELOG.md",
            "REPORT.md",
        }
        assert synchronizer().monitor().changes == []
        assert files() == before

    def test_local_changes_are_logged(
        self, synchronizer: New, github: FakeGitHub, config_path: Path
    ) -> None:
        """A new maintainer is stored and logged, without needing attention."""
        run(synchronizer)
        github.repos["repo-a"]["collaborators"]["carol"] = "maintain"
        github.members["core-maintainers"].remove("bob")
        result = synchronizer().monitor()
        assert result.changes == [
            '`organization`: team_members / core-maintainers: removed `"bob"`',
            '`repo-a`: collaborators / carol: added `"maintain"`',
        ]
        assert not result.needs_attention
        state = json.loads((config_path.parent / "state.json").read_text())
        assert state["repositories"]["repo-a"]["collaborators"] == {"carol": "maintain"}

    def test_members_of_local_teams_are_logged(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """Repositories often have their own team of maintainers."""
        github.repos["repo-a"]["teams"] = {"a-maintainers": "maintain", "devs": "push"}
        github.members.update({"a-maintainers": ["carol"], "devs": ["dave"]})
        run(synchronizer)
        members = synchronizer().history.state.organization["team_members"]
        assert members.keys() == {"core-maintainers", "a-maintainers"}

        github.members["a-maintainers"].append("erin")
        result = synchronizer().monitor()
        assert result.changes == [
            '`organization`: team_members / a-maintainers: added `"erin"`'
        ]

    def test_changelog_tells_who_did_what(
        self, synchronizer: New, github: FakeGitHub, config_path: Path
    ) -> None:
        """Changes by others are separate from those of the tool, newest first."""
        synchronizer().monitor()
        github.repos["repo-b"]["collaborators"]["carol"] = "admin"
        run(synchronizer)
        text = changelog(config_path)
        applied, detected, start = text.split("\n## ")[1:]
        assert "applied by @admin" in applied
        assert "/testorg/repo-a/wiki): settings / has_wiki: `true` → `false`" in applied
        assert "carol" not in applied
        assert "detected on GitHub" in detected and "carol" in detected
        assert "Started monitoring 2 repositories" in start
        assert text.count("# Configuration changelog") == 1

    def test_read_only_token_after_an_admin_run(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """What is hidden keeps its known value, until the ruleset is modified."""
        github.repos["repo-a"]["classic"] = ["v1"]
        run(synchronizer)
        github.admin = False
        result = synchronizer().monitor()
        assert result.changes == []
        assert "Not visible" not in result.report
        assert "classic branch protections to replace" in result.report

        repo = github.repos["repo-a"]
        ruleset_id, ruleset = next(iter(repo["rulesets"].items()))
        github.save_ruleset(repo, ruleset_id, dict(ruleset))
        result = synchronizer().monitor()
        assert len(result.changes) == 1 and "updated_at" in result.changes[0]
        assert "bypass list hidden" in result.report

    def test_failed_read_is_not_a_change(
        self, synchronizer: New, github: FakeGitHub
    ) -> None:
        """A temporary error does not erase the state, but it is reported."""
        github.repos["repo-a"]["collaborators"]["carol"] = "admin"
        run(synchronizer)
        github.failures = {"/collaborators": 500}
        result = synchronizer().monitor()
        assert result.changes == []
        assert result.needs_attention and "## Errors" in result.report
        state = synchronizer().history.state
        assert state.repositories["repo-a"]["collaborators"] == {"carol": "admin"}

    def test_links(
        self, synchronizer: New, github: FakeGitHub, config_path: Path
    ) -> None:
        """Every item links to the page where it can be checked."""
        run(synchronizer)
        github.role_teams[1] = []
        github.repos["repo-a"]["collaborators"]["carol"] = "maintain"
        github.repos["repo-a"]["classic"] = ["v1"]
        github.members["core-maintainers"].append("dave")
        report = synchronizer().monitor().report
        url = "https://github.com"
        assert f"[`repo-a`]({url}/testorg/repo-a/settings/branches)" in report
        team = f"[`core-maintainers`]({url}/orgs/testorg/teams/core-maintainers)"
        assert team in report
        text = changelog(config_path)
        access = f"[`repo-a`]({url}/testorg/repo-a/settings/access)"
        assert f"- {access}: collaborators / carol: added" in text
        assert f"- {team}: team_members / core-maintainers: added" in text

    def test_repositories_come_and_go(
        self, synchronizer: New, github: FakeGitHub, config_path: Path
    ) -> None:
        """Adding and removing repositories is logged."""
        synchronizer().monitor()
        github.add_repo("repo-c")
        text = config_path.read_text()
        config_path.write_text(text.replace("  repo-a: {}", "  repo-c: {}"))
        changes = synchronizer().monitor().changes
        assert changes[0].startswith("`repo-a`: monitoring stopped")
        assert changes[1] == "`repo-c`: monitoring started"

    def test_state_of_another_organization(
        self, synchronizer: New, config_path: Path
    ) -> None:
        """States are not mixed up."""
        synchronizer().monitor()
        config_path.write_text(config_path.read_text().replace("testorg", "other"))
        with pytest.raises(ValueError, match="belongs to 'testorg'"):
            synchronizer()

    def test_report_groups_the_same_findings(self, synchronizer: New) -> None:
        """The report stays short with many repositories."""
        report = synchronizer().monitor().report
        assert (
            "- **setting has_discussions**: `true` → `false` (2): "
            "[`repo-a`](https://github.com/testorg/repo-a/discussions), "
            "[`repo-b`](https://github.com/testorg/repo-b/discussions)\n" in report
        )
        assert f"- **ruleset {PROTECT_TAGS}**: create (2)" in report
