"""Tests for sync business logic - refactored to only mock external dependencies."""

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

    @patch('metainvenio.github_client.Github')
    def test_sync_teams_exist_in_organization(self, mock_github, basic_config_file) -> None:
        """Test that required teams exist in the organization."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock teams exist in organization
        mock_team1 = Mock()
        mock_team1.name = "architects"
        mock_team1.permission = "admin"
        
        mock_team2 = Mock()
        mock_team2.name = "maintainers"
        mock_team2.permission = "maintain"
        
        mock_team3 = Mock()
        mock_team3.name = "developers"
        mock_team3.permission = "read"
        
        mock_org.get_teams.return_value = [mock_team1, mock_team2, mock_team3]
        
        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)
        sync.sync_teams()
        
        # Should not raise any errors - teams exist

    @patch('metainvenio.github_client.Github')
    def test_sync_teams_missing_team_raises_error(self, mock_github, basic_config_file) -> None:
        """Test that sync fails when expected team doesn't exist in GitHub."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock GitHub teams - missing 'developers' team
        mock_team1 = Mock()
        mock_team1.name = "architects"
        mock_team1.permission = "admin"
        
        mock_team2 = Mock()
        mock_team2.name = "maintainers"
        mock_team2.permission = "maintain"
        
        # 'developers' team is missing
        mock_org.get_teams.return_value = [mock_team1, mock_team2]
        
        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)
        
        # Should raise error when team doesn't exist
        with pytest.raises(ValueError, match="Team 'developers' not found in organization"):
            sync.sync_teams()

    @patch('metainvenio.github_client.Github')
    def test_sync_teams_warns_about_extra_teams(self, mock_github, basic_config_file, capfd) -> None:
        """Test that sync warns about teams in GitHub but not in config."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock GitHub teams - includes extra teams not in config
        mock_team1 = Mock()
        mock_team1.name = "architects"
        mock_team1.permission = "admin"
        
        mock_team2 = Mock()
        mock_team2.name = "maintainers"
        mock_team2.permission = "maintain"
        
        mock_team3 = Mock()
        mock_team3.name = "developers"
        mock_team3.permission = "read"
        
        mock_team4 = Mock()
        mock_team4.name = "extra-team"
        mock_team4.permission = "read"
        
        mock_team5 = Mock()
        mock_team5.name = "legacy-team"
        mock_team5.permission = "maintain"
        
        mock_org.get_teams.return_value = [mock_team1, mock_team2, mock_team3, mock_team4, mock_team5]
        
        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)
        sync.sync_teams()
        
        # Verify warning about extra teams
        captured = capfd.readouterr()
        assert "WARNING" in captured.out
        assert "extra-team" in captured.out
        assert "legacy-team" in captured.out
        assert "not found in configuration" in captured.out

    # Repository synchronization tests
    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_settings_up_to_date(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when settings are up-to-date."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with current settings matching config
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        # Mock teams assigned to repo (all 3 teams with correct permissions)
        mock_team1 = Mock()
        mock_team1.name = "architects"
        mock_team1.permission = "admin"
        mock_team2 = Mock()
        mock_team2.name = "maintainers"
        mock_team2.permission = "maintain"
        mock_team3 = Mock()
        mock_team3.name = "developers"
        mock_team3.permission = "read"
        mock_repo.get_teams.return_value = [mock_team1, mock_team2, mock_team3]
        
        # Mock individual maintainers (matching config)
        mock_collab1 = Mock()
        mock_collab1.login = "alice"
        mock_collab1.permissions = {"maintain": True}
        mock_collab2 = Mock()
        mock_collab2.login = "bob"
        mock_collab2.permissions = {"maintain": True}
        mock_repo.get_collaborators.return_value = [mock_collab1, mock_collab2]
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # Verify no settings updates were called
        mock_repo.edit.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_settings_need_update(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when settings need to be updated."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with outdated settings
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Existing test repo"  # Different from config
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = True  # Different from config
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = False  # Different from config
        mock_repo.default_branch = "master"
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        # Mock empty teams and collaborators
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # In dry-run mode, update should not be called
        mock_repo.edit.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_actual_update_when_not_dry_run(self, mock_github, repo_settings_file) -> None:
        """Test repository sync actually updates when not in dry-run mode."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with outdated settings
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Existing test repo"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = True  # Different from config
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = False  # Different from config
        mock_repo.default_branch = "master"
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        # Mock empty teams and collaborators
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_repositories()
        
        # Verify update was actually called with expected settings from YAML
        mock_repo.edit.assert_called_once_with(
            description="Test repository with custom settings",
            has_issues=True,
            has_wiki=False,
            allow_merge_commit=False,
            allow_rebase_merge=True,
            allow_squash_merge=True,
            default_branch="master"
        )

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_team_access_needs_assignment(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when teams need to be assigned to repository."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with correct settings
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        
        # Mock repository has no teams assigned (needs all 3 teams)
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock organization teams
        mock_team1 = Mock()
        mock_team1.name = "architects"
        mock_team2 = Mock()
        mock_team2.name = "maintainers"
        mock_team3 = Mock()
        mock_team3.name = "developers"
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        mock_org.get_team_by_slug.side_effect = lambda name: {
            "architects": mock_team1,
            "maintainers": mock_team2,
            "developers": mock_team3
        }[name]
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # In dry-run mode, team assignments should not be called
        mock_team1.add_to_repos.assert_not_called()
        mock_team2.add_to_repos.assert_not_called()
        mock_team3.add_to_repos.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_maintainers_need_update(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when individual maintainers need to be updated."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        
        # Mock existing collaborators (wrong ones - should be alice, bob)
        mock_old_collab1 = Mock()
        mock_old_collab1.login = "olduser1"
        mock_old_collab1.permissions = {"maintain": True}
        mock_old_collab2 = Mock()
        mock_old_collab2.login = "olduser2"
        mock_old_collab2.permissions = {"maintain": True}
        mock_repo.get_collaborators.return_value = [mock_old_collab1, mock_old_collab2]
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        # Mock empty teams
        mock_repo.get_teams.return_value = []
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # In dry-run mode, collaborator updates should not be called
        mock_repo.add_to_collaborators.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_actual_maintainer_update_when_not_dry_run(self, mock_github, repo_settings_file) -> None:
        """Test repository sync actually updates maintainers when not in dry-run mode."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        
        # Mock existing collaborators (wrong ones)
        mock_old_collab = Mock()
        mock_old_collab.login = "olduser"
        mock_old_collab.permissions = {"maintain": True}
        mock_repo.get_collaborators.return_value = [mock_old_collab]
        mock_repo.get_teams.return_value = []
        
        # Mock new users to add
        mock_alice = Mock()
        mock_bob = Mock()
        mock_github.return_value.get_user.side_effect = lambda name: {
            "alice": mock_alice,
            "bob": mock_bob
        }[name]
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_repositories()
        
        # Verify maintainers were updated
        mock_repo.remove_from_collaborators.assert_called_once_with(mock_old_collab)
        assert mock_repo.add_to_collaborators.call_count == 2
        mock_repo.add_to_collaborators.assert_any_call(mock_alice, permission="maintain")
        mock_repo.add_to_collaborators.assert_any_call(mock_bob, permission="maintain")

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_warns_about_extra_repos(self, mock_github, basic_config_file, capfd) -> None:
        """Test repository sync warns about repositories in GitHub but not in config."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repositories - includes extra repo not in config
        mock_repo1 = Mock()
        mock_repo1.name = "testrepo"
        mock_repo1.description = "Existing test repo"
        mock_repo1.has_issues = True
        mock_repo1.has_wiki = False
        mock_repo1.allow_merge_commit = True
        mock_repo1.allow_rebase_merge = True
        mock_repo1.allow_squash_merge = True
        mock_repo1.default_branch = "master"
        mock_repo1.get_teams.return_value = []
        mock_repo1.get_collaborators.return_value = []
        
        mock_repo2 = Mock()
        mock_repo2.name = "extra-repo"
        mock_repo2.description = "Extra repository not in config"
        mock_repo2.has_issues = True
        mock_repo2.has_wiki = True
        mock_repo2.allow_merge_commit = True
        mock_repo2.allow_rebase_merge = True
        mock_repo2.allow_squash_merge = True
        mock_repo2.default_branch = "main"
        mock_repo2.get_teams.return_value = []
        mock_repo2.get_collaborators.return_value = []
        
        mock_org.get_repos.return_value = [mock_repo1, mock_repo2]
        mock_org.get_repo.side_effect = lambda name: mock_repo1 if name == "testrepo" else mock_repo2
        
        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # Verify warning about extra repository
        captured = capfd.readouterr()
        assert "WARNING" in captured.out
        assert "extra-repo" in captured.out
        assert "not found in configuration" in captured.out

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_default_settings(self, mock_github, default_settings_file, default_repo_settings, capfd) -> None:
        """Test repository sync applies default settings when not specified."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with different settings
        mock_repo = Mock()
        mock_repo.name = "default-repo"
        mock_repo.description = "Old description"
        mock_repo.has_issues = False  # Should be True (default)
        mock_repo.has_wiki = True     # Should be False (default)
        mock_repo.allow_merge_commit = True   # Should be False (default)
        mock_repo.allow_rebase_merge = False  # Should be True (default)
        mock_repo.allow_squash_merge = False  # Should be True (default)
        mock_repo.default_branch = "main"     # Should be "master" (default)
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        sync = Synchronizer(default_settings_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_repositories()
        
        # Verify default settings were applied
        expected_settings = {
            "description": "Repository using all default settings",
            **default_repo_settings
        }
        mock_repo.edit.assert_called_once_with(**expected_settings)

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_warns_about_extra_teams_in_repo(self, mock_github, basic_config_file, capfd) -> None:
        """Test repository sync warns about repositories having extra teams that aren't organization teams."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with correct settings
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repo."
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        
        # Mock repository has correct organization teams PLUS extra unknown teams
        mock_team1 = Mock()
        mock_team1.name = "architects"
        mock_team1.permission = "admin"
        
        mock_team2 = Mock()
        mock_team2.name = "maintainers"
        mock_team2.permission = "maintain"
        
        mock_team3 = Mock()
        mock_team3.name = "developers"
        mock_team3.permission = "read"
        
        # Extra teams that shouldn't be on the repository
        mock_extra_team1 = Mock()
        mock_extra_team1.name = "random-team"
        mock_extra_team1.permission = "read"
        
        mock_extra_team2 = Mock()
        mock_extra_team2.name = "legacy-project-team"
        mock_extra_team2.permission = "maintain"
        
        mock_repo.get_teams.return_value = [mock_team1, mock_team2, mock_team3, mock_extra_team1, mock_extra_team2]
        mock_repo.get_collaborators.return_value = []
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(basic_config_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # Verify warning about extra teams assigned to repository
        captured = capfd.readouterr()
        assert "WARNING" in captured.out
        assert "random-team" in captured.out
        assert "legacy-project-team" in captured.out
        assert "not one of the organization teams" in captured.out or "unexpected team" in captured.out

    # Branch and Tag Protection Tests
    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_branch_protection_up_to_date(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when branch protection rules are up-to-date."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock branches with correct protection (master, v1.0 from repo_settings_file)
        mock_master_branch = Mock()
        mock_master_branch.name = "master"
        mock_master_protection = Mock()
        mock_master_protection.required_pull_request_reviews = Mock()
        mock_master_protection.required_pull_request_reviews.required_approving_review_count = 1
        mock_master_protection.enforce_admins = True
        mock_master_protection.required_status_checks = None
        mock_master_protection.restrictions = None
        mock_master_branch.get_protection.return_value = mock_master_protection
        
        mock_v1_branch = Mock()
        mock_v1_branch.name = "v1.0"
        mock_v1_protection = Mock()
        mock_v1_protection.required_pull_request_reviews = Mock()
        mock_v1_protection.required_pull_request_reviews.required_approving_review_count = 1
        mock_v1_protection.enforce_admins = True
        mock_v1_protection.required_status_checks = None
        mock_v1_protection.restrictions = None
        mock_v1_branch.get_protection.return_value = mock_v1_protection
        
        mock_repo.get_branch.side_effect = lambda name: {
            "master": mock_master_branch,
            "v1.0": mock_v1_branch
        }[name]
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # Verify no branch protection updates were called
        mock_master_branch.edit_protection.assert_not_called()
        mock_v1_branch.edit_protection.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_branch_protection_needs_update(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when branch protection rules need to be updated."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock branches with INCORRECT protection
        mock_master_branch = Mock()
        mock_master_branch.name = "master"
        mock_master_branch.get_protection.side_effect = Exception("Branch is not protected")  # No protection
        
        mock_v1_branch = Mock()
        mock_v1_branch.name = "v1.0"
        mock_v1_protection = Mock()
        mock_v1_protection.required_pull_request_reviews = None  # Wrong - should require PR reviews
        mock_v1_protection.enforce_admins = False  # Wrong - should be True
        mock_v1_protection.required_status_checks = None
        mock_v1_protection.restrictions = None
        mock_v1_branch.get_protection.return_value = mock_v1_protection
        
        mock_repo.get_branch.side_effect = lambda name: {
            "master": mock_master_branch,
            "v1.0": mock_v1_branch
        }[name]
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # In dry-run mode, protection updates should not be called
        mock_master_branch.edit_protection.assert_not_called()
        mock_v1_branch.edit_protection.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_branch_protection_actual_update_when_not_dry_run(self, mock_github, repo_settings_file) -> None:
        """Test repository sync actually updates branch protection when not in dry-run mode."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock branches with no protection
        mock_master_branch = Mock()
        mock_master_branch.name = "master"
        mock_master_branch.get_protection.side_effect = Exception("Branch is not protected")
        
        mock_v1_branch = Mock()
        mock_v1_branch.name = "v1.0"
        mock_v1_branch.get_protection.side_effect = Exception("Branch is not protected")
        
        mock_repo.get_branch.side_effect = lambda name: {
            "master": mock_master_branch,
            "v1.0": mock_v1_branch
        }[name]
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_repositories()
        
        # Verify branch protection was actually set
        expected_protection = {
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "enforce_admins": True,
            "required_status_checks": None,
            "restrictions": None
        }
        mock_master_branch.edit_protection.assert_called_once_with(**expected_protection)
        mock_v1_branch.edit_protection.assert_called_once_with(**expected_protection)

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_default_branch_protection(self, mock_github, default_settings_file) -> None:
        """Test repository sync applies branch protection to default branch when using default settings."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository using default branch (master)
        mock_repo = Mock()
        mock_repo.name = "default-repo"
        mock_repo.description = "Repository using all default settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"  # Default branch
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock default branch (main from default_settings_file) with no protection
        mock_main_branch = Mock()
        mock_main_branch.name = "main"
        mock_main_branch.get_protection.side_effect = Exception("Branch is not protected")
        
        mock_repo.get_branch.return_value = mock_main_branch
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(default_settings_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_repositories()
        
        # Verify branch protection was set on the single branch defined in config
        expected_protection = {
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "enforce_admins": True,
            "required_status_checks": None,
            "restrictions": None
        }
        mock_main_branch.edit_protection.assert_called_once_with(**expected_protection)

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_tag_protection_up_to_date(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when tag protection rules are up-to-date."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock tag protection rules (maintainers team + individual repo maintainers can push tags)
        mock_tag_protection = Mock()
        mock_tag_protection.pattern = "*"  # All tags
        mock_tag_protection.required_status_checks = None
        mock_tag_protection.required_pull_request_reviews = None
        # Mock restrictions that allow maintainers team + individual maintainers (alice, bob)
        mock_restrictions = Mock()
        mock_maintainers_team = Mock()
        mock_maintainers_team.name = "maintainers"
        mock_restrictions.teams = [mock_maintainers_team]
        mock_restrictions.users = ["alice", "bob"]  # Individual repo maintainers from repo-settings.yaml
        mock_tag_protection.restrictions = mock_restrictions
        
        mock_repo.get_tag_protection.return_value = [mock_tag_protection]
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # Verify no tag protection updates were called
        mock_repo.create_tag_protection.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_tag_protection_needs_update(self, mock_github, repo_settings_file, capfd) -> None:
        """Test repository sync when tag protection rules need to be updated."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock NO tag protection (needs to be created)
        mock_repo.get_tag_protection.return_value = []
        
        # Mock maintainers team for restrictions
        mock_maintainers_team = Mock()
        mock_maintainers_team.name = "maintainers"
        mock_org.get_team_by_slug.return_value = mock_maintainers_team
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # In dry-run mode, tag protection creation should not be called
        mock_repo.create_tag_protection.assert_not_called()

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_tag_protection_actual_update_when_not_dry_run(self, mock_github, repo_settings_file) -> None:
        """Test repository sync actually updates tag protection when not in dry-run mode."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository
        mock_repo = Mock()
        mock_repo.name = "testrepo"
        mock_repo.description = "Test repository with custom settings"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        # Mock NO tag protection (needs to be created)
        mock_repo.get_tag_protection.return_value = []
        
        # Mock maintainers team for restrictions
        mock_maintainers_team = Mock()
        mock_maintainers_team.name = "maintainers"
        mock_org.get_team_by_slug.return_value = mock_maintainers_team
        
        # Mock individual users for tag protection
        mock_alice = Mock()
        mock_alice.login = "alice"
        mock_bob = Mock()
        mock_bob.login = "bob"
        def mock_get_user(username):
            if username == "alice":
                return mock_alice
            elif username == "bob":
                return mock_bob
            else:
                raise ValueError(f"Unexpected username: {username}")
        mock_github.return_value.get_user.side_effect = mock_get_user
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(repo_settings_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_repositories()
        
        # Verify tag protection was actually created with both maintainers team and individual users
        # Note: The implementation resolves usernames to user objects, so we need to check the call
        mock_repo.create_tag_protection.assert_called_once()
        call_args = mock_repo.create_tag_protection.call_args
        assert call_args.kwargs["pattern"] == "*"
        assert call_args.kwargs["required_status_checks"] is None
        assert call_args.kwargs["required_pull_request_reviews"] is None
        assert len(call_args.kwargs["restrictions"]["teams"]) == 1  # maintainers team
        assert len(call_args.kwargs["restrictions"]["users"]) == 2  # alice and bob as user objects

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_default_url_setting(self, mock_github, url_settings_file, capfd) -> None:
        """Test repository sync applies default ReadTheDocs URL when no URL is specified."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with default URL
        mock_repo = Mock()
        mock_repo.name = "default-url-repo"
        mock_repo.description = "Current description"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.homepage = None  # No current homepage
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(url_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # Verify the output mentions setting default ReadTheDocs URL
        captured = capfd.readouterr()
        assert "default-url-repo.readthedocs.io" in captured.out
        assert "[DRY-RUN] Would update repository 'default-url-repo' settings" in captured.out

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_custom_url_setting(self, mock_github, url_settings_file, capfd) -> None:
        """Test repository sync applies custom URL when URL is specified in config."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository with custom URL
        mock_repo = Mock()
        mock_repo.name = "custom-url-repo"
        mock_repo.description = "Current description"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.homepage = None  # No current homepage
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(url_settings_file, "fake_token", dry_run=True)
        sync.sync_repositories()
        
        # Verify the output mentions setting custom URL from config
        captured = capfd.readouterr()
        assert "custom-docs.example.com" in captured.out
        assert "[DRY-RUN] Would update repository 'custom-url-repo' settings" in captured.out

    @patch('metainvenio.github_client.Github')
    def test_sync_repositories_url_actual_update_when_not_dry_run(self, mock_github, url_settings_file) -> None:
        """Test repository sync actually updates URL when not in dry-run mode."""
        # Setup mock PyGithub
        mock_org = Mock()
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock repository that needs URL update
        mock_repo = Mock()
        mock_repo.name = "default-url-repo"
        mock_repo.description = "Repository with default ReadTheDocs URL"
        mock_repo.has_issues = True
        mock_repo.has_wiki = False
        mock_repo.allow_merge_commit = False
        mock_repo.allow_rebase_merge = True
        mock_repo.allow_squash_merge = True
        mock_repo.default_branch = "master"
        mock_repo.homepage = None  # No current homepage, needs to be set
        mock_repo.get_teams.return_value = []
        mock_repo.get_collaborators.return_value = []
        
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        
        sync = Synchronizer(url_settings_file, "fake_token", dry_run=False)  # Not dry-run
        sync.sync_repositories()
        
        # Verify that repository settings were actually updated with the default URL
        mock_repo.edit.assert_called_once()
        call_args = mock_repo.edit.call_args
        assert "homepage" in call_args.kwargs
        assert call_args.kwargs["homepage"] == "https://default-url-repo.readthedocs.io"