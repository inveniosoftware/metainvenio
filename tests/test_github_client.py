"""Tests for GitHub client."""

import pytest
import requests
from unittest.mock import Mock, patch

from metainvenio.github_client import GitHubClient


class TestGitHubClient:
    """Test cases for GitHubClient."""

    def test_init(self) -> None:
        """Test GitHubClient initialization."""
        client = GitHubClient("fake_token", "testorg")
        assert client.token == "fake_token"
        assert client.org_name == "testorg"
        assert client.dry_run == False
        assert client.base_url == "https://api.github.com"
        assert "Authorization" in client.headers
        assert client.headers["Authorization"] == "token fake_token"

    def test_init_with_dry_run(self) -> None:
        """Test GitHubClient initialization with dry_run mode."""
        client = GitHubClient("fake_token", "testorg", dry_run=True)
        assert client.token == "fake_token"
        assert client.org_name == "testorg"
        assert client.dry_run == True

    @patch("metainvenio.github_client.requests.request")
    def test_make_request_success(self, mock_request) -> None:
        """Test successful API request."""
        mock_response = Mock()
        mock_response.ok = True
        mock_response.json.return_value = {"test": "data"}
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        response = client._make_request("GET", "/test/endpoint")

        mock_request.assert_called_once_with(
            "GET", "https://api.github.com/test/endpoint", headers=client.headers
        )
        assert response == mock_response

    @patch("metainvenio.github_client.requests.request")
    def test_make_request_failure(self, mock_request) -> None:
        """Test API request failure."""
        mock_response = Mock()
        mock_response.ok = False
        mock_response.status_code = 404
        mock_response.text = "Not Found"
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")

        with pytest.raises(Exception) as exc_info:
            client._make_request("GET", "/test/endpoint")

        assert "GitHub API request failed" in str(exc_info.value)
        assert "404" in str(exc_info.value)

    def test_make_request_dry_run_write_operation(self) -> None:
        """Test write operations in dry-run mode raise DryRunSkipped."""
        from metainvenio.exceptions import DryRunSkipped

        client = GitHubClient("fake_token", "testorg", dry_run=True)

        # In dry-run mode, write operations should raise DryRunSkipped
        with pytest.raises(DryRunSkipped) as exc_info:
            client._make_request("POST", "/test/endpoint", json={"test": "data"})

        assert "POST" in str(exc_info.value)
        assert "/test/endpoint" in str(exc_info.value)

    @patch("metainvenio.github_client.requests.request")
    def test_make_request_dry_run_read_operation(self, mock_request) -> None:
        """Test read operations work normally in dry-run mode."""
        mock_response = Mock()
        mock_response.ok = True
        mock_response.json.return_value = {"test": "data"}
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg", dry_run=True)

        # In dry-run mode, read operations should still execute
        response = client._make_request("GET", "/test/endpoint")

        # Should make actual request
        mock_request.assert_called_once()
        assert response.json() == {"test": "data"}

    @patch("metainvenio.github_client.requests.request")
    def test_get_organization_teams(self, mock_request) -> None:
        """Test getting organization teams."""
        mock_response = Mock()
        mock_response.ok = True
        mock_response.json.return_value = [
            {"name": "architects", "permission": "admin"},
            {"name": "maintainers", "permission": "maintain"},
            {"name": "developers"},  # Test default permission
        ]
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        teams = client.get_organization_teams()

        expected = [
            {"name": "architects", "permission": "admin"},
            {"name": "maintainers", "permission": "maintain"},
            {"name": "developers", "permission": "read"},
        ]
        assert teams == expected
        mock_request.assert_called_once_with(
            "GET", "https://api.github.com/orgs/testorg/teams", headers=client.headers
        )

    @patch("metainvenio.github_client.requests.request")
    def test_get_organization_repositories(self, mock_request) -> None:
        """Test getting organization repositories."""
        mock_response = Mock()
        mock_response.ok = True
        mock_response.json.return_value = [
            {
                "name": "repo1",
                "description": "Test repo 1",
                "has_issues": True,
                "has_wiki": False,
                "allow_merge_commit": True,
                "allow_rebase_merge": True,
                "allow_squash_merge": False,
                "default_branch": "main",
                "homepage": "https://repo1.example.com",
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
                "homepage": "https://repo2.example.com",
            },
        ]
        mock_request.return_value = mock_response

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
                "homepage": "https://repo1.example.com",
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
                "homepage": "https://repo2.example.com",
            },
        ]
        assert repos == expected
        mock_request.assert_called_once_with(
            "GET",
            "https://api.github.com/orgs/testorg/repos",
            headers=client.headers,
            params={"per_page": 100},
        )

    @patch("metainvenio.github_client.requests.request")
    def test_get_repository_settings(self, mock_request) -> None:
        """Test getting repository settings."""
        mock_response = Mock()
        mock_response.ok = True
        mock_response.json.return_value = {
            "name": "testrepo",
            "description": "Test repo",
            "has_issues": True,
            "has_wiki": False,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": False,
            "default_branch": "main",
            "homepage": "https://example.com",
        }
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        settings = client.get_repository_settings("testrepo")

        expected = {
            "description": "Test repo",
            "has_issues": True,
            "has_wiki": False,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": False,
            "default_branch": "main",
            "homepage": "https://example.com",
        }
        assert settings == expected

    @patch("metainvenio.github_client.requests.request")
    def test_update_repository_settings(self, mock_request) -> None:
        """Test updating repository settings."""
        mock_response = Mock()
        mock_response.ok = True
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        settings = {
            "description": "Updated description",
            "has_issues": False,
            "has_wiki": True,
        }
        client.update_repository_settings("testrepo", settings)

        mock_request.assert_called_once_with(
            "PATCH",
            "https://api.github.com/repos/testorg/testrepo",
            headers=client.headers,
            json=settings,
        )

    @patch("metainvenio.github_client.requests.request")
    def test_set_repository_team_access(self, mock_request) -> None:
        """Test setting repository team access."""
        mock_response = Mock()
        mock_response.ok = True
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        client.set_repository_team_access("testrepo", "architects", "admin")

        mock_request.assert_called_once_with(
            "PUT",
            "https://api.github.com/orgs/testorg/teams/architects/repos/testorg/testrepo",
            headers=client.headers,
            json={"permission": "admin"},
        )

    @patch("metainvenio.github_client.requests.request")
    def test_add_repository_collaborator(self, mock_request) -> None:
        """Test adding repository collaborator."""
        mock_response = Mock()
        mock_response.ok = True
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        client.add_repository_collaborator("testrepo", "username", "maintain")

        mock_request.assert_called_once_with(
            "PUT",
            "https://api.github.com/repos/testorg/testrepo/collaborators/username",
            headers=client.headers,
            json={"permission": "maintain"},
        )

    @patch("metainvenio.github_client.requests.request")
    def test_get_branch_protection(self, mock_request) -> None:
        """Test getting branch protection rules."""
        mock_response = Mock()
        mock_response.ok = True
        mock_response.json.return_value = {
            "required_status_checks": None,
            "enforce_admins": {"enabled": True},
            "required_pull_request_reviews": None,
            "restrictions": None,
        }
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        protection = client.get_branch_protection("testrepo", "main")

        assert protection is not None
        assert protection["enforce_admins"] == {"enabled": True}

    @patch("metainvenio.github_client.requests.request")
    def test_get_branch_protection_none(self, mock_request) -> None:
        """Test getting branch protection when not protected."""
        mock_response = Mock()
        mock_response.ok = False
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        protection = client.get_branch_protection("testrepo", "main")

        assert protection is None

    @patch("metainvenio.github_client.requests.request")
    def test_set_branch_protection(self, mock_request) -> None:
        """Test setting branch protection rules."""
        mock_response = Mock()
        mock_response.ok = True
        mock_request.return_value = mock_response

        client = GitHubClient("fake_token", "testorg")
        protection_config = {
            "required_status_checks": None,
            "enforce_admins": True,
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "restrictions": None,
        }
        client.set_branch_protection("testrepo", "main", protection_config)

        mock_request.assert_called_once_with(
            "PUT",
            "https://api.github.com/repos/testorg/testrepo/branches/main/protection",
            headers=client.headers,
            json=protection_config,
        )

    @patch("metainvenio.github_client.requests.request")
    def test_get_tag_protection(self, mock_request) -> None:
        """Test getting tag protection rules."""
        mock_response = Mock()
        mock_response.ok = True
        mock_response.json.return_value = [
            {
                "id": 1,
                "name": "Tag Protection",
                "target": "tag",
                "enforcement": "active",
                "bypass_actors": [
                    {"actor_id": 123, "actor_type": "Team", "bypass_mode": "always"}
                ],
            }
        ]
        mock_request.return_value = mock_response

        # Mock the team lookup
        mock_team_response = Mock()
        mock_team_response.ok = True
        mock_team_response.json.return_value = {"id": 123, "slug": "maintainers"}

        with patch(
            "metainvenio.github_client.requests.request",
            side_effect=[mock_response, mock_team_response],
        ):
            client = GitHubClient("fake_token", "testorg")
            protections = client.get_tag_protection("testrepo")

        assert len(protections) == 1
        assert protections[0]["pattern"] == "*"
        assert "maintainers" in protections[0]["restrictions"]["teams"]

    @patch("metainvenio.github_client.requests.request")
    def test_create_tag_protection(self, mock_request) -> None:
        """Test creating tag protection rule."""
        # Mock team lookup response
        mock_team_response = Mock()
        mock_team_response.ok = True
        mock_team_response.json.return_value = {
            "id": 123,
            "name": "maintainers",
            "slug": "maintainers",
        }

        # Mock ruleset creation response
        mock_create_response = Mock()
        mock_create_response.ok = True

        mock_request.side_effect = [mock_team_response, mock_create_response]

        client = GitHubClient("fake_token", "testorg")
        protection_config = {
            "pattern": "*",
            "required_status_checks": None,
            "required_pull_request_reviews": None,
            "restrictions": {"teams": ["maintainers"], "users": []},
        }
        client.create_tag_protection("testrepo", protection_config)

        # Verify team lookup was called
        assert mock_request.call_count == 2
        team_call = mock_request.call_args_list[0]
        assert team_call[0][0] == "GET"
        assert "teams/maintainers" in team_call[0][1]

        # Verify ruleset creation was called
        create_call = mock_request.call_args_list[1]
        assert create_call[0][0] == "POST"
        assert "rulesets" in create_call[0][1]
        assert "bypass_actors" in create_call[1]["json"]
        assert create_call[1]["json"]["bypass_actors"][0]["actor_id"] == 123
