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


@pytest.fixture
def mock_team_members_empty():
    """Mock team members function that returns empty lists."""
    def get_team_members(team_name: str):
        return []
    return get_team_members


@pytest.fixture
def mock_team_members_with_data():
    """Mock team members function with specific member data."""
    team_members = {
        "architects": ["alice", "bob"],
        "maintainers": ["charlie", "diana"], 
        "developers": ["eve", "frank", "grace"]
    }
    
    def get_team_members(team_name: str):
        return team_members.get(team_name, [])
    return get_team_members


@pytest.fixture
def mock_team_members_outdated():
    """Mock team members function with outdated member data."""
    team_members = {
        "architects": ["olduser1", "olduser2"],  # Wrong members
        "maintainers": ["charlie"],  # Missing diana
        "developers": ["eve", "frank", "grace", "extrauser"]  # Extra user
    }
    
    def get_team_members(team_name: str):
        return team_members.get(team_name, [])
    return get_team_members