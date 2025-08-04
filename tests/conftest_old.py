"""Pytest configuration and fixtures for metainvenio tests."""

import pytest
import os
from pathlib import Path
from typing import Dict, Any
import yaml


@pytest.fixture
def fixtures_dir() -> Path:
    """Path to the test fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def basic_config_file(fixtures_dir: Path) -> str:
    """Basic configuration file with simple team list and one repository."""
    return str(fixtures_dir / "basic-config.yaml")


@pytest.fixture
def teams_with_members_file(fixtures_dir: Path) -> str:
    """Configuration file with teams containing specific members."""
    return str(fixtures_dir / "teams-with-members.yaml")


@pytest.fixture
def minimal_config_file(fixtures_dir: Path) -> str:
    """Minimal configuration file with single team and repository."""
    return str(fixtures_dir / "minimal-config.yaml")


@pytest.fixture
def empty_teams_file(fixtures_dir: Path) -> str:
    """Configuration file with empty team member lists."""
    return str(fixtures_dir / "empty-teams.yaml")


@pytest.fixture
def basic_config_data(basic_config_file: str) -> Dict[str, Any]:
    """Load and return basic configuration data."""
    with open(basic_config_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def teams_with_members_data(teams_with_members_file: str) -> Dict[str, Any]:
    """Load and return teams with members configuration data."""
    with open(teams_with_members_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def minimal_config_data(minimal_config_file: str) -> Dict[str, Any]:
    """Load and return minimal configuration data."""
    with open(minimal_config_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def empty_teams_data(empty_teams_file: str) -> Dict[str, Any]:
    """Load and return empty teams configuration data."""
    with open(empty_teams_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def repo_settings_file(fixtures_dir: Path) -> str:
    """Configuration file with detailed repository settings."""
    return str(fixtures_dir / "repo-settings.yaml")


@pytest.fixture
def multiple_repos_file(fixtures_dir: Path) -> str:
    """Configuration file with multiple repositories."""
    return str(fixtures_dir / "multiple-repos.yaml")


@pytest.fixture
def default_settings_file(fixtures_dir: Path) -> str:
    """Configuration file with repository using default settings."""
    return str(fixtures_dir / "default-settings.yaml")


@pytest.fixture
def url_settings_file(fixtures_dir: Path) -> str:
    """Configuration file with URL settings (default and custom)."""
    return str(fixtures_dir / "url-settings.yaml")


@pytest.fixture
def repo_settings_data(repo_settings_file: str) -> Dict[str, Any]:
    """Load and return repository settings configuration data."""
    with open(repo_settings_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def multiple_repos_data(multiple_repos_file: str) -> Dict[str, Any]:
    """Load and return multiple repositories configuration data."""
    with open(multiple_repos_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture
def default_settings_data(default_settings_file: str) -> Dict[str, Any]:
    """Load and return default settings configuration data."""
    with open(default_settings_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture(params=[
    "basic-config.yaml",
    "teams-with-members.yaml", 
    "minimal-config.yaml",
    "empty-teams.yaml"
])
def config_file_parametrized(fixtures_dir: Path, request) -> str:
    """Parametrized fixture that provides different config files."""
    return str(fixtures_dir / request.param)


@pytest.fixture
def mock_github_teams_basic():
    """Mock GitHub teams data for basic configuration."""
    return [
        {"name": "architects", "permission": "admin"},
        {"name": "maintainers", "permission": "maintain"},
        {"name": "developers", "permission": "read"}
    ]


@pytest.fixture
def mock_github_teams_with_extra():
    """Mock GitHub teams data that includes extra teams not in config."""
    return [
        {"name": "architects", "permission": "admin"},
        {"name": "maintainers", "permission": "maintain"},
        {"name": "developers", "permission": "read"},
        {"name": "extra-team", "permission": "read"},
        {"name": "legacy-team", "permission": "maintain"}
    ]


@pytest.fixture
def mock_github_teams_missing():
    """Mock GitHub teams data missing expected teams."""
    return [
        {"name": "architects", "permission": "admin"},
        {"name": "maintainers", "permission": "maintain"}
        # 'developers' team is missing
    ]




# Repository mock fixtures
@pytest.fixture
def mock_github_repos_basic():
    """Mock GitHub repositories data for basic scenarios."""
    return [
        {
            "name": "testrepo",
            "description": "Existing test repo",
            "has_issues": True,
            "has_wiki": False,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": False,
            "default_branch": "master"
        }
    ]


@pytest.fixture
def mock_github_repos_multiple():
    """Mock GitHub repositories data for multiple repos scenario."""
    return [
        {
            "name": "repo1",
            "description": "Old description for repo1",
            "has_issues": False,
            "has_wiki": True,
            "allow_merge_commit": False,
            "allow_rebase_merge": False,
            "allow_squash_merge": True,
            "default_branch": "main"
        },
        {
            "name": "repo2",
            "description": "Old description for repo2",
            "has_issues": True,
            "has_wiki": False,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": True,
            "default_branch": "master"
        },
        {
            "name": "repo3",
            "description": "Old description for repo3",
            "has_issues": True,
            "has_wiki": True,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": True,
            "default_branch": "main"
        }
    ]


@pytest.fixture
def mock_github_repos_with_extra():
    """Mock GitHub repositories with extra repos not in config."""
    return [
        {
            "name": "testrepo",
            "description": "Existing test repo",
            "has_issues": True,
            "has_wiki": False,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": True,
            "default_branch": "master"
        },
        {
            "name": "extra-repo",
            "description": "Extra repository not in config",
            "has_issues": True,
            "has_wiki": True,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": True,
            "default_branch": "main"
        }
    ]


@pytest.fixture
def mock_repo_teams_empty():
    """Mock repository teams function that returns empty teams."""
    def get_repository_teams(repo_name: str):
        return []
    return get_repository_teams


@pytest.fixture
def mock_repo_teams_with_data():
    """Mock repository teams function with existing team assignments."""
    repo_teams = {
        "testrepo": [
            {"name": "architects", "permission": "admin"},
            {"name": "maintainers", "permission": "maintain"}
        ],
        "repo1": [
            {"name": "developers", "permission": "read"}
        ],
        "repo2": []
    }
    
    def get_repository_teams(repo_name: str):
        return repo_teams.get(repo_name, [])
    return get_repository_teams


@pytest.fixture
def mock_repo_collaborators_empty():
    """Mock repository collaborators function that returns empty collaborators."""
    def get_repository_collaborators(repo_name: str):
        return []
    return get_repository_collaborators


@pytest.fixture
def mock_repo_collaborators_with_data():
    """Mock repository collaborators function with existing collaborators."""
    repo_collaborators = {
        "testrepo": [
            {"login": "olduser1", "permissions": {"maintain": True}},
            {"login": "olduser2", "permissions": {"maintain": True}}
        ],
        "repo1": [
            {"login": "wronguser", "permissions": {"maintain": True}}
        ],
        "repo2": []
    }
    
    def get_repository_collaborators(repo_name: str):
        return repo_collaborators.get(repo_name, [])
    return get_repository_collaborators


@pytest.fixture
def default_repo_settings():
    """Default repository settings as defined in the specification."""
    return {
        "has_issues": True,
        "has_wiki": False,
        "allow_merge_commit": False,
        "allow_rebase_merge": True,
        "allow_squash_merge": True,
        "default_branch": "master"
    }


@pytest.fixture
def mock_branch_protection_up_to_date():
    """Mock branch protection that matches expected configuration."""
    def get_branch_protection(repo_name: str, branch_name: str):
        return {
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "enforce_admins": True,
            "required_status_checks": None,
            "restrictions": None
        }
    return get_branch_protection


@pytest.fixture
def mock_branch_protection_needs_update():
    """Mock branch protection that needs updating."""
    def get_branch_protection(repo_name: str, branch_name: str):
        return {
            "required_pull_request_reviews": None,
            "enforce_admins": False,
            "required_status_checks": None,
            "restrictions": None
        }
    return get_branch_protection


@pytest.fixture
def mock_branch_protection_none():
    """Mock branch protection that returns None (no protection)."""
    def get_branch_protection(repo_name: str, branch_name: str):
        return None
    return get_branch_protection


@pytest.fixture
def mock_tag_protection_up_to_date():
    """Mock tag protection that matches expected configuration."""
    def get_tag_protection(repo_name: str):
        return [{
            "pattern": "*",
            "required_status_checks": None,
            "required_pull_request_reviews": None,
            "restrictions": {
                "teams": ["maintainers"],
                "users": []
            }
        }]
    return get_tag_protection


@pytest.fixture
def mock_tag_protection_empty():
    """Mock tag protection that returns empty (no protection)."""
    def get_tag_protection(repo_name: str):
        return []
    return get_tag_protection


@pytest.fixture
def expected_branch_protection():
    """Expected branch protection configuration."""
    return {
        "required_pull_request_reviews": {"required_approving_review_count": 1},
        "enforce_admins": True,
        "required_status_checks": None,
        "restrictions": None
    }


@pytest.fixture
def expected_tag_protection():
    """Expected tag protection configuration."""
    return {
        "pattern": "*",
        "required_status_checks": None,
        "required_pull_request_reviews": None,
        "restrictions": {
            "teams": ["maintainers"],
            "users": []
        }
    }