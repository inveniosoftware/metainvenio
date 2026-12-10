# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the configuration file."""

from pathlib import Path

import pytest
import yaml

from metainvenio.config import ConfigError, load_config
from metainvenio.policy import (
    LINEAR_HISTORY,
    NO_FORCE_PUSH,
    PROTECT_TAGS,
    RESTRICT_PUSHES,
    expected_rulesets,
)


def test_overrides_are_merged_with_defaults(config_path: Path) -> None:
    """An override changes one setting and keeps the others."""
    config = load_config(config_path)
    repo_a, repo_b = config.repositories["repo-a"], config.repositories["repo-b"]
    assert repo_a.settings["has_wiki"] is False
    assert repo_b.settings == {**repo_a.settings, "has_wiki": True}
    assert repo_b.protected_branches == repo_a.protected_branches


def test_protected_tags_can_be_limited() -> None:
    """The release workflow of helm-invenio can create its own tags."""
    orgs = Path(__file__).parent.parent / "orgs"
    config = load_config(orgs / "inveniosoftware" / "repositories.yaml")

    def included(repo: str) -> list[str]:
        """Return the tags covered by the ruleset of a repository."""
        rulesets = expected_rulesets(config.repositories[repo])
        tags = next(r for r in rulesets if r["name"] == PROTECT_TAGS)
        include: list[str] = tags["conditions"]["ref_name"]["include"]
        return include

    assert included("helm-invenio") == ["refs/tags/v*"]
    assert included("invenio") == ["~ALL"]


def test_workflows_can_tag_counter_robots() -> None:
    """Its workflow creates the release tag."""
    orgs = Path(__file__).parent.parent / "orgs"
    config = load_config(orgs / "inveniosoftware" / "repositories.yaml")
    rulesets = expected_rulesets(config.repositories["counter-robots"])
    assert [r["name"] for r in rulesets] == [
        LINEAR_HISTORY,
        NO_FORCE_PUSH,
        RESTRICT_PUSHES,
    ]


@pytest.mark.parametrize("org", ["inveniosoftware", "inveniosoftware-test"])
def test_shipped_configurations_are_valid(org: str) -> None:
    """The configurations in this repository can be loaded."""
    path = Path(__file__).parent.parent / "orgs" / org / "repositories.yaml"
    assert load_config(path).org == org


def test_shipped_configurations_have_the_same_rules() -> None:
    """What is tried on the test organization is what production gets."""
    orgs = Path(__file__).parent.parent / "orgs"
    production, test = (
        yaml.safe_load((orgs / org / "repositories.yaml").read_text())["defaults"]
        for org in ("inveniosoftware", "inveniosoftware-test")
    )
    assert production == test


@pytest.mark.parametrize(
    "content, message",
    [
        ("", "'org' must be"),
        ("[]", "must be a mapping"),
        ("org: {", "not valid YAML"),
        ("{org: o, repos: {}}", "Unknown keys in top level: repos"),
        ("{org: o, defaults: {settings: {has_wikis: false}}}", "has_wikis"),
        ("{org: o, defaults: {settings: {has_wiki: 'no'}}}", "must be a bool"),
        ("{org: o, defaults: {security: {secret_scanning: 1}}}", "must be a bool"),
        ("{org: o, defaults: {security: {scan: true}}}", "Unknown keys"),
        ("{org: o, defaults: {protected_tags: true}}", "list of strings"),
        ("{org: o, defaults: {protected_branches: 1}}", "list of strings"),
        ("{org: o, repositories: {r: {descripton: x}}}", "Unknown keys in r"),
        ("{org: o, repositories: {r: {fork_pr_approval: x}}}", "must be one of"),
        ("{org: o, repositories: {r: {}}, ignore: [r]}", "Both in"),
    ],
)
def test_invalid_configuration(tmp_path: Path, content: str, message: str) -> None:
    """Mistakes are reported instead of silently disabling a rule."""
    path = tmp_path / "repositories.yaml"
    path.write_text(content)
    with pytest.raises(ConfigError, match=message):
        load_config(path)
