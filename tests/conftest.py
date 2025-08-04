"""Pytest configuration and fixtures for metainvenio tests."""

import pytest
from pathlib import Path
from typing import Dict, Any, List
from unittest.mock import Mock
import yaml


@pytest.fixture
def fixtures_dir() -> Path:
    """Path to the test fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_configs(fixtures_dir: Path) -> Dict[str, Dict[str, Any]]:
    """Load all sample configurations into a single fixture."""
    configs = {}
    config_files = [
        "basic-config.yaml",
        "repo-settings.yaml", 
        "multiple-repos.yaml",
        "url-settings.yaml"
    ]
    
    for config_file in config_files:
        config_name = config_file.replace("-", "_").replace(".yaml", "")
        with open(fixtures_dir / config_file, 'r') as f:
            configs[config_name] = yaml.safe_load(f)
    
    return configs


class MockGitHubBuilder:
    """Builder pattern for creating GitHub API mocks."""
    
    def __init__(self):
        self.github_mock = Mock()
        self.org_mock = Mock()
        self.repos = []
        self.teams = []
        
        self.github_mock.return_value.get_organization.return_value = self.org_mock
    
    def with_repos(self, repo_configs: List[Dict[str, Any]]) -> 'MockGitHubBuilder':
        """Add repository mocks."""
        self.repos = []
        for config in repo_configs:
            repo_mock = Mock()
            # Set attributes first
            for key, value in config.items():
                if not callable(value):  # Don't override methods with data
                    setattr(repo_mock, key, value)
            
            # Set default mock methods (but allow overrides from config)
            if 'get_teams' not in config:
                repo_mock.get_teams.return_value = []
            if 'get_collaborators' not in config:
                repo_mock.get_collaborators.return_value = []
            if 'get_tag_protection' not in config:
                repo_mock.get_tag_protection.return_value = []
            
            # Now set any method overrides from config
            for key, value in config.items():
                if callable(value):
                    setattr(repo_mock, key, value)
            
            self.repos.append(repo_mock)
        
        self.org_mock.get_repos.return_value = self.repos
        # For single repo access
        if self.repos:
            self.org_mock.get_repo.return_value = self.repos[0]
        
        return self
    
    def with_teams(self, team_configs: List[Dict[str, Any]]) -> 'MockGitHubBuilder':
        """Add team mocks."""
        self.teams = []
        for config in team_configs:
            team_mock = Mock()
            for key, value in config.items():
                setattr(team_mock, key, value)
            self.teams.append(team_mock)
        
        self.org_mock.get_teams.return_value = self.teams
        if self.teams:
            self.org_mock.get_team_by_slug.return_value = self.teams[0]
        
        return self
    
    def with_users(self, usernames: List[str]) -> 'MockGitHubBuilder':
        """Add user mocks."""
        def mock_get_user(username):
            user_mock = Mock()
            user_mock.login = username
            return user_mock
        
        self.github_mock.return_value.get_user.side_effect = mock_get_user
        return self
    
    def build(self) -> Mock:
        """Return the configured GitHub mock."""
        return self.github_mock


@pytest.fixture
def mock_github_builder() -> MockGitHubBuilder:
    """Factory for creating GitHub API mocks."""
    return MockGitHubBuilder()


@pytest.fixture
def default_repo_settings() -> Dict[str, Any]:
    """Default repository settings."""
    return {
        "has_issues": True,
        "has_wiki": False,
        "allow_merge_commit": False,
        "allow_rebase_merge": True,
        "allow_squash_merge": True,
        "default_branch": "master"
    }


@pytest.fixture
def standard_teams() -> List[Dict[str, Any]]:
    """Standard organization teams."""
    return [
        {"name": "architects", "permission": "admin"},
        {"name": "maintainers", "permission": "maintain"},
        {"name": "developers", "permission": "read"}
    ]


@pytest.fixture
def basic_repo() -> Dict[str, Any]:
    """Standard repository configuration."""
    return {
        "name": "testrepo",
        "description": "Test repository",
        "has_issues": True,
        "has_wiki": False,
        "allow_merge_commit": False,
        "allow_rebase_merge": True,
        "allow_squash_merge": True,
        "default_branch": "master",
        "homepage": None
    }