"""Tests for sync business logic."""

import pytest
from unittest.mock import Mock, patch

from metainvenio.sync import Synchronizer
from metainvenio.github_client import GitHubClient


class TestSynchronizer:
    """Test cases for Synchronizer business logic."""

    def test_init(self, basic_config_file) -> None:
        """Test Synchronizer initialization."""
        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)
        assert sync is not None

    @patch('metainvenio.sync.GitHubClient')
    def test_sync_teams_all_exist_members_up_to_date(self, mock_client_class, empty_teams_file, mock_github_teams_basic, mock_team_members_empty, capfd) -> None:
        """Test teams sync when all teams exist and members are up-to-date."""
        # Setup mock client
        mock_client = Mock(spec=GitHubClient)
        mock_client_class.return_value = mock_client

        # Mock GitHub teams (all expected teams exist)
        mock_client.get_organization_teams.return_value = mock_github_teams_basic

        # Mock team members (all up-to-date, empty for this test)
        mock_client.get_team_members.side_effect = mock_team_members_empty

        sync = Synchronizer(empty_teams_file, "fake_token", dry_run=True)
        sync.sync_teams()

        # Verify no updates were called since members are up-to-date
        mock_client.update_team_members.assert_not_called()

        # Verify output shows no changes needed
        captured = capfd.readouterr()
        assert "No changes needed" in captured.out or "up-to-date" in captured.out

    @patch('metainvenio.sync.GitHubClient')
    def test_sync_teams_members_need_update(self, mock_client_class, teams_with_members_file, mock_github_teams_basic, mock_team_members_outdated, capfd) -> None:
        """Test teams sync when team members need to be updated."""
        # Setup mock client
        mock_client = Mock(spec=GitHubClient)
        mock_client_class.return_value = mock_client

        # Mock GitHub teams
        mock_client.get_organization_teams.return_value = mock_github_teams_basic

        # Mock team members - some teams have wrong members
        mock_client.get_team_members.side_effect = mock_team_members_outdated

        sync = Synchronizer(teams_with_members_file, "fake_token", dry_run=True)
        sync.sync_teams()

        # Verify update was planned (in dry-run mode)
        captured = capfd.readouterr()
        assert "Would update team" in captured.out or "architects" in captured.out

        # In dry-run mode, update should not be called
        mock_client.update_team_members.assert_not_called()

    @patch('metainvenio.sync.GitHubClient')
    def test_sync_teams_missing_team_raises_error(self, mock_client_class, basic_config_file, mock_github_teams_missing) -> None:
        """Test that sync fails when expected team doesn't exist in GitHub."""
        # Setup mock client
        mock_client = Mock(spec=GitHubClient)
        mock_client_class.return_value = mock_client

        # Mock GitHub teams - missing 'developers' team
        mock_client.get_organization_teams.return_value = mock_github_teams_missing

        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)

        # Should raise error when team doesn't exist
        with pytest.raises(ValueError, match="Team 'developers' not found in organization"):
            sync.sync_teams()

    @patch('metainvenio.sync.GitHubClient')
    def test_sync_teams_warns_about_extra_teams(self, mock_client_class, basic_config_file, mock_github_teams_with_extra, mock_team_members_empty, capfd) -> None:
        """Test that sync warns about teams in GitHub but not in config."""
        # Setup mock client
        mock_client = Mock(spec=GitHubClient)
        mock_client_class.return_value = mock_client

        # Mock GitHub teams - includes extra teams not in config
        mock_client.get_organization_teams.return_value = mock_github_teams_with_extra

        # Mock team members (all empty for simplicity)
        mock_client.get_team_members.side_effect = mock_team_members_empty

        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)
        sync.sync_teams()

        # Verify warning about extra teams
        captured = capfd.readouterr()
        assert "WARNING" in captured.out
        assert "extra-team" in captured.out
        assert "legacy-team" in captured.out
        assert "not found in configuration" in captured.out

    @patch('metainvenio.sync.GitHubClient')
    def test_sync_teams_actual_update_when_not_dry_run(self, mock_client_class, teams_with_members_file, mock_team_members_outdated, capfd) -> None:
        """Test that team members are actually updated when not in dry-run mode."""
        # Setup mock client
        mock_client = Mock(spec=GitHubClient)
        mock_client_class.return_value = mock_client

        # Mock GitHub teams - only test architects for simplicity
        mock_client.get_organization_teams.return_value = [
            {"name": "architects", "permission": "admin"}
        ]

        # Mock team members - architects has wrong members
        def mock_get_outdated_members(team_name):
            if team_name == "architects":
                return ["olduser1", "olduser2"]
            return []

        mock_client.get_team_members.side_effect = mock_get_outdated_members

        sync = Synchronizer(teams_with_members_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_teams()

        # Verify update was actually called with expected members from YAML file
        mock_client.update_team_members.assert_called_once_with("architects", ["alice", "bob"])

    @pytest.mark.parametrize("config_file_fixture", [
        "basic_config_file",
        "teams_with_members_file",
        "minimal_config_file",
        "empty_teams_file"
    ])
    @patch('metainvenio.sync.GitHubClient')
    def test_sync_teams_parametrized_configs(self, mock_client_class, config_file_fixture, request, mock_github_teams_basic, mock_team_members_empty) -> None:
        """Test team sync with different configuration files."""
        # Get the actual fixture value
        config_file = request.getfixturevalue(config_file_fixture)

        # Setup mock client
        mock_client = Mock(spec=GitHubClient)
        mock_client_class.return_value = mock_client

        # Mock GitHub teams and members
        mock_client.get_organization_teams.return_value = mock_github_teams_basic
        mock_client.get_team_members.side_effect = mock_team_members_empty

        # Test that sync doesn't crash with different config formats
        sync = Synchronizer(config_file, "fake_token", dry_run=True)
        sync.sync_teams()  # Should not raise any exceptions
