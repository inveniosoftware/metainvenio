"""Tests for GitHub client."""

import pytest
from unittest.mock import Mock, patch, MagicMock

from metainvenio.github_client import GitHubClient


class TestGitHubClient:
    """Test cases for GitHubClient."""
    
    @patch('metainvenio.github_client.Github')
    def test_init(self, mock_github) -> None:
        """Test GitHubClient initialization."""
        client = GitHubClient("fake_token", "testorg")
        mock_github.assert_called_once_with("fake_token")
        assert client is not None
    
    @patch('metainvenio.github_client.Github')
    def test_get_organization_teams(self, mock_github) -> None:
        """Test getting organization teams."""
        # Setup mock
        mock_org = Mock()
        mock_team1 = Mock()
        mock_team1.name = "architects"
        mock_team1.permission = "admin"
        mock_team2 = Mock()
        mock_team2.name = "maintainers"
        mock_team2.permission = "maintain"
        
        mock_org.get_teams.return_value = [mock_team1, mock_team2]
        mock_github.return_value.get_organization.return_value = mock_org
        
        client = GitHubClient("fake_token", "testorg")
        teams = client.get_organization_teams()
        
        expected = [
            {"name": "architects", "permission": "admin"},
            {"name": "maintainers", "permission": "maintain"}
        ]
        assert teams == expected
    
    @patch('metainvenio.github_client.Github')
    def test_get_team_members(self, mock_github) -> None:
        """Test getting team members."""
        # Setup mock
        mock_org = Mock()
        mock_team = Mock()
        mock_user1 = Mock()
        mock_user1.login = "user1"
        mock_user2 = Mock()
        mock_user2.login = "user2"
        
        mock_team.get_members.return_value = [mock_user1, mock_user2]
        mock_org.get_team_by_slug.return_value = mock_team
        mock_github.return_value.get_organization.return_value = mock_org
        
        client = GitHubClient("fake_token", "testorg")
        members = client.get_team_members("architects")
        
        assert members == ["user1", "user2"]
        mock_org.get_team_by_slug.assert_called_once_with("architects")
    
    @patch('metainvenio.github_client.Github')
    def test_update_team_members(self, mock_github) -> None:
        """Test updating team members."""
        # Setup mock
        mock_org = Mock()
        mock_team = Mock()
        mock_org.get_team_by_slug.return_value = mock_team
        mock_github.return_value.get_organization.return_value = mock_org
        
        # Mock current members
        mock_current_user = Mock()
        mock_current_user.login = "olduser"
        mock_team.get_members.return_value = [mock_current_user]
        
        # Mock users to add
        mock_user1 = Mock()
        mock_user2 = Mock()
        mock_github.return_value.get_user.side_effect = [mock_user1, mock_user2]
        
        client = GitHubClient("fake_token", "testorg")
        client.update_team_members("architects", ["newuser1", "newuser2"])
        
        # Verify old member was removed and new members were added
        mock_team.remove_membership.assert_called_once_with(mock_current_user)
        assert mock_team.add_membership.call_count == 2
        mock_team.add_membership.assert_any_call(mock_user1)
        mock_team.add_membership.assert_any_call(mock_user2)
    
    @patch('metainvenio.github_client.Github')
    def test_get_organization_repositories(self, mock_github) -> None:
        """Test getting organization repositories."""
        # Setup mock
        mock_org = Mock()
        mock_repo1 = Mock()
        mock_repo1.name = "repo1"
        mock_repo1.description = "Test repo 1"
        mock_repo1.has_issues = True
        mock_repo1.has_wiki = False
        
        mock_repo2 = Mock()
        mock_repo2.name = "repo2"
        mock_repo2.description = "Test repo 2"
        mock_repo2.has_issues = False
        mock_repo2.has_wiki = True
        
        mock_org.get_repos.return_value = [mock_repo1, mock_repo2]
        mock_github.return_value.get_organization.return_value = mock_org
        
        client = GitHubClient("fake_token", "testorg")
        repos = client.get_organization_repositories()
        
        expected = [
            {"name": "repo1", "description": "Test repo 1", "has_issues": True, "has_wiki": False},
            {"name": "repo2", "description": "Test repo 2", "has_issues": False, "has_wiki": True}
        ]
        assert repos == expected
    
    @patch('metainvenio.github_client.Github')
    def test_update_repository_settings(self, mock_github) -> None:
        """Test updating repository settings."""
        # Setup mock
        mock_org = Mock()
        mock_repo = Mock()
        mock_org.get_repo.return_value = mock_repo
        mock_github.return_value.get_organization.return_value = mock_org
        
        client = GitHubClient("fake_token", "testorg")
        settings = {
            "description": "Updated description",
            "has_issues": False,
            "has_wiki": True
        }
        client.update_repository_settings("testrepo", settings)
        
        mock_repo.edit.assert_called_once_with(
            description="Updated description",
            has_issues=False,
            has_wiki=True
        )
    
    @patch('metainvenio.github_client.Github')
    def test_set_repository_team_access(self, mock_github) -> None:
        """Test setting repository team access."""
        # Setup mock
        mock_org = Mock()
        mock_repo = Mock()
        mock_team = Mock()
        mock_org.get_repo.return_value = mock_repo
        mock_org.get_team_by_slug.return_value = mock_team
        mock_github.return_value.get_organization.return_value = mock_org
        
        client = GitHubClient("fake_token", "testorg")
        client.set_repository_team_access("testrepo", "architects", "admin")
        
        mock_team.add_to_repos.assert_called_once_with(mock_repo)
        mock_team.set_repo_permission.assert_called_once_with(mock_repo, "admin")
    
    @patch('metainvenio.github_client.Github')
    def test_add_repository_collaborator(self, mock_github) -> None:
        """Test adding repository collaborator."""
        # Setup mock
        mock_org = Mock()
        mock_repo = Mock()
        mock_user = Mock()
        mock_org.get_repo.return_value = mock_repo
        mock_github.return_value.get_organization.return_value = mock_org
        mock_github.return_value.get_user.return_value = mock_user
        
        client = GitHubClient("fake_token", "testorg")
        client.add_repository_collaborator("testrepo", "username", "maintain")
        
        mock_repo.add_to_collaborators.assert_called_once_with(mock_user, permission="maintain")
    
    @patch('metainvenio.github_client.Github')
    def test_get_branch_protection(self, mock_github) -> None:
        """Test getting branch protection rules."""
        # Setup mock
        mock_org = Mock()
        mock_repo = Mock()
        mock_branch = Mock()
        mock_protection = Mock()
        mock_protection.required_status_checks = None
        mock_protection.enforce_admins = True
        mock_protection.required_pull_request_reviews = None
        mock_protection.restrictions = None
        
        mock_branch.get_protection.return_value = mock_protection
        mock_repo.get_branch.return_value = mock_branch
        mock_org.get_repo.return_value = mock_repo
        mock_github.return_value.get_organization.return_value = mock_org
        
        client = GitHubClient("fake_token", "testorg")
        protection = client.get_branch_protection("testrepo", "main")
        
        assert protection is not None
        assert protection["enforce_admins"] == True
    
    @patch('metainvenio.github_client.Github')
    def test_set_branch_protection(self, mock_github) -> None:
        """Test setting branch protection rules."""
        # Setup mock
        mock_org = Mock()
        mock_repo = Mock()
        mock_branch = Mock()
        mock_repo.get_branch.return_value = mock_branch
        mock_org.get_repo.return_value = mock_repo
        mock_github.return_value.get_organization.return_value = mock_org
        
        client = GitHubClient("fake_token", "testorg")
        protection_config = {
            "required_status_checks": None,
            "enforce_admins": True,
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "restrictions": None
        }
        client.set_branch_protection("testrepo", "main", protection_config)
        
        mock_branch.edit_protection.assert_called_once_with(
            required_status_checks=None,
            enforce_admins=True,
            required_pull_request_reviews={"required_approving_review_count": 1},
            restrictions=None
        )