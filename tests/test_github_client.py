"""Tests for GitHub client."""

import pytest
from unittest.mock import Mock, patch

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
    def test_get_organization_repositories(self, mock_github) -> None:
        """Test getting organization repositories."""
        # Setup mock
        mock_org = Mock()
        mock_repo1 = Mock()
        mock_repo1.name = "repo1"
        mock_repo1.description = "Test repo 1"
        mock_repo1.has_issues = True
        mock_repo1.has_wiki = False
        mock_repo1.allow_merge_commit = True
        mock_repo1.allow_rebase_merge = True
        mock_repo1.allow_squash_merge = False
        mock_repo1.default_branch = "main"
        mock_repo1.homepage = "https://repo1.example.com"

        mock_repo2 = Mock()
        mock_repo2.name = "repo2"
        mock_repo2.description = "Test repo 2"
        mock_repo2.has_issues = False
        mock_repo2.has_wiki = True
        mock_repo2.allow_merge_commit = False
        mock_repo2.allow_rebase_merge = True
        mock_repo2.allow_squash_merge = True
        mock_repo2.default_branch = "master"
        mock_repo2.homepage = "https://repo2.example.com"

        mock_org.get_repos.return_value = [mock_repo1, mock_repo2]
        mock_github.return_value.get_organization.return_value = mock_org

        client = GitHubClient("fake_token", "testorg")
        repos = client.get_organization_repositories()

        expected = [
            {
                "name": "repo1", 
                "description": "Test repo 1", 
                "has_issues": True, 
                "has_wiki": False,
                "allow_merge_commit": True,
                "allow_rebase_merge": True,
                "allow_squash_merge": False,
                "default_branch": "main",
                "homepage": "https://repo1.example.com"
            },
            {
                "name": "repo2", 
                "description": "Test repo 2", 
                "has_issues": False, 
                "has_wiki": True,
                "allow_merge_commit": False,
                "allow_rebase_merge": True,
                "allow_squash_merge": True,
                "default_branch": "master",
                "homepage": "https://repo2.example.com"
            }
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

    @patch('metainvenio.github_client.Github')
    def test_get_tag_protection(self, mock_github) -> None:
        """Test getting tag protection rules."""
        # Setup mock
        mock_org = Mock()
        mock_repo = Mock()
        mock_tag_protection = Mock()
        mock_tag_protection.pattern = "*"
        mock_tag_protection.required_status_checks = None
        mock_tag_protection.required_pull_request_reviews = None
        mock_tag_protection.restrictions = Mock()

        mock_repo.get_tag_protection.return_value = [mock_tag_protection]
        mock_org.get_repo.return_value = mock_repo
        mock_github.return_value.get_organization.return_value = mock_org

        client = GitHubClient("fake_token", "testorg")
        protections = client.get_tag_protection("testrepo")

        assert len(protections) == 1
        assert protections[0]["pattern"] == "*"

    @patch('metainvenio.github_client.Github')
    def test_create_tag_protection(self, mock_github) -> None:
        """Test creating tag protection rule."""
        # Setup mock
        mock_org = Mock()
        mock_repo = Mock()
        mock_org.get_repo.return_value = mock_repo
        mock_github.return_value.get_organization.return_value = mock_org

        client = GitHubClient("fake_token", "testorg")
        protection_config = {
            "pattern": "*",
            "required_status_checks": None,
            "required_pull_request_reviews": None,
            "restrictions": {"teams": ["maintainers"], "users": []}
        }
        client.create_tag_protection("testrepo", protection_config)

        # Verify that get_team_by_slug was called
        mock_org.get_team_by_slug.assert_called_once_with("maintainers")
        
        # Verify create_tag_protection was called with team object instead of team name
        expected_call_args = mock_repo.create_tag_protection.call_args
        assert expected_call_args.kwargs["pattern"] == "*"
        assert expected_call_args.kwargs["required_status_checks"] is None
        assert expected_call_args.kwargs["required_pull_request_reviews"] is None
        assert len(expected_call_args.kwargs["restrictions"]["teams"]) == 1
        assert expected_call_args.kwargs["restrictions"]["users"] == []
