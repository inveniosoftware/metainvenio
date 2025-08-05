"""Compact tests for Synchronizer using builder pattern and consolidated fixtures."""

import pytest
from unittest.mock import patch, Mock
from metainvenio.sync import Synchronizer


class TestSynchronizerCompact:
    """Compact test suite for Synchronizer."""

    @patch("metainvenio.github_client.Github")
    def test_repository_settings_sync(
        self, mock_github, sample_configs, mock_github_builder, basic_repo, capfd
    ):
        """Test repository settings synchronization (dry-run and actual)."""
        # Test data - repo needs settings update
        outdated_repo = basic_repo.copy()
        outdated_repo.update(
            {
                "description": "Old description",
                "has_issues": False,
                "homepage": "https://old-url.com",
            }
        )

        github_mock = mock_github_builder.with_repos([outdated_repo]).build()
        mock_github.return_value = github_mock.return_value

        config_file = self._create_temp_config(
            {
                "orgs": {
                    "testorg": {
                        "teams": ["architects", "maintainers", "developers"],
                        "repositories": {
                            "testrepo": {
                                "description": "Updated description",
                                "has_issues": True,
                                "url": "https://testrepo.readthedocs.io",
                            }
                        },
                    }
                }
            }
        )

        # Test dry-run mode
        sync = Synchronizer(config_file, "fake_token", dry_run=True)
        sync.sync_repositories()

        captured = capfd.readouterr()
        assert "[DRY-RUN] Would update repository 'testrepo' settings" in captured.out
        assert "description" in captured.out
        assert "has_issues" in captured.out

        # Test actual update
        sync = Synchronizer(config_file, "fake_token", dry_run=False)
        sync.sync_repositories()

        # Get the actual mock repo object from the builder
        repo_mock = (
            github_mock.return_value.get_organization.return_value.get_repo.return_value
        )
        repo_mock.edit.assert_called_once()
        call_kwargs = repo_mock.edit.call_args.kwargs
        assert call_kwargs["description"] == "Updated description"
        assert call_kwargs["has_issues"] is True
        assert call_kwargs["homepage"] == "https://testrepo.readthedocs.io"

    @patch("metainvenio.github_client.Github")
    def test_url_settings(self, mock_github, mock_github_builder, basic_repo, capfd):
        """Test URL settings - default ReadTheDocs and custom URLs."""
        test_cases = [
            {
                "name": "default-url-repo",
                "config": {"description": "Repo with default URL"},
                "expected_url": "https://default-url-repo.readthedocs.io",
            },
            {
                "name": "custom-url-repo",
                "config": {
                    "description": "Repo with custom URL",
                    "url": "https://custom.example.com",
                },
                "expected_url": "https://custom.example.com",
            },
        ]

        for case in test_cases:
            repo = basic_repo.copy()
            repo["name"] = case["name"]
            repo["homepage"] = None  # Needs URL update

            github_mock = mock_github_builder.with_repos([repo]).build()
            mock_github.return_value = github_mock.return_value

            config_file = self._create_temp_config(
                {
                    "orgs": {
                        "testorg": {
                            "teams": ["maintainers"],
                            "repositories": {case["name"]: case["config"]},
                        }
                    }
                }
            )

            sync = Synchronizer(config_file, "fake_token", dry_run=True)
            sync.sync_repositories()

            captured = capfd.readouterr()
            assert case["expected_url"] in captured.out

    @patch("metainvenio.github_client.Github")
    def test_branch_and_tag_protection(
        self, mock_github, mock_github_builder, basic_repo
    ):
        """Test branch and tag protection rules."""
        repo = basic_repo.copy()
        repo.update(
            {
                "get_branch": Mock(
                    side_effect=lambda name: self._mock_branch(protected=False)
                ),
                "get_tag_protection": Mock(return_value=[]),
            }
        )

        github_mock = (
            mock_github_builder.with_repos([repo])
            .with_teams([{"name": "maintainers"}])
            .with_users(["alice", "bob"])
            .build()
        )
        mock_github.return_value = github_mock.return_value

        config_file = self._create_temp_config(
            {
                "orgs": {
                    "testorg": {
                        "teams": ["maintainers"],
                        "repositories": {
                            "testrepo": {
                                "description": "Test repo",
                                "maintainers": ["alice", "bob"],
                                "branches": ["master", "develop"],
                            }
                        },
                    }
                }
            }
        )

        sync = Synchronizer(config_file, "fake_token", dry_run=False)
        sync.sync_repositories()

        # Get the actual mock repo object from the builder
        repo_mock = (
            github_mock.return_value.get_organization.return_value.get_repo.return_value
        )

        # Verify branch protection calls (2 branches × 2 calls each: check + set)
        assert repo_mock.get_branch.call_count == 4  # master and develop, 2 calls each

        # Verify tag protection was created with maintainers team + individual users
        repo_mock.create_tag_protection.assert_called_once()
        call_kwargs = repo_mock.create_tag_protection.call_args.kwargs
        assert call_kwargs["pattern"] == "*"
        assert len(call_kwargs["restrictions"]["teams"]) == 1  # maintainers team
        assert len(call_kwargs["restrictions"]["users"]) == 2  # alice, bob

    @patch("metainvenio.github_client.Github")
    def test_team_validation(
        self, mock_github, mock_github_builder, standard_teams, capfd
    ):
        """Test team existence validation and warnings."""
        # Mock missing and extra teams
        github_teams = standard_teams + [{"name": "extra-team", "permission": "read"}]
        github_teams.remove(
            {"name": "developers", "permission": "read"}
        )  # Remove developers

        github_mock = (
            mock_github_builder.with_teams(github_teams).with_repos([]).build()
        )
        mock_github.return_value = github_mock.return_value

        config_file = self._create_temp_config(
            {
                "orgs": {
                    "testorg": {
                        "teams": [
                            "architects",
                            "maintainers",
                            "developers",
                        ],  # developers missing
                        "repositories": {},
                    }
                }
            }
        )

        sync = Synchronizer(config_file, "fake_token")
        sync.sync_teams()

        captured = capfd.readouterr()
        assert "WARNING: Team 'developers' not found in GitHub" in captured.out
        assert (
            "WARNING: Team 'extra-team' found in GitHub but not in configuration"
            in captured.out
        )

    def _create_temp_config(self, config_data: dict) -> str:
        """Helper to create temporary config file."""
        import tempfile
        import yaml

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            yaml.dump(config_data, f)
            return f.name

    def _mock_branch(self, protected: bool = False) -> Mock:
        """Helper to create branch mock."""
        branch_mock = Mock()
        if protected:
            protection_mock = Mock()
            protection_mock.required_pull_request_reviews = {
                "required_approving_review_count": 1
            }
            protection_mock.enforce_admins = True
            protection_mock.required_status_checks = None
            protection_mock.restrictions = None
            branch_mock.get_protection.return_value = protection_mock
        else:
            branch_mock.get_protection.side_effect = Exception(
                "Branch is not protected"
            )
        return branch_mock


class TestGitHubClientCompact:
    """Compact tests for GitHubClient."""

    @patch("metainvenio.github_client.Github")
    def test_repository_operations(self, mock_github):
        """Test repository CRUD operations."""
        from metainvenio.github_client import GitHubClient

        # Setup consolidated mock
        mock_repo = Mock()
        mock_repo.name = "test-repo"
        mock_repo.description = "Test repository"
        mock_repo.has_issues = True
        mock_repo.homepage = "https://test.com"

        mock_org = Mock()
        mock_org.get_repos.return_value = [mock_repo]
        mock_org.get_repo.return_value = mock_repo
        mock_github.return_value.get_organization.return_value = mock_org

        client = GitHubClient("fake_token", "testorg")

        # Test get repositories
        repos = client.get_organization_repositories()
        assert len(repos) == 1
        assert repos[0]["name"] == "test-repo"
        assert repos[0]["homepage"] == "https://test.com"

        # Test update settings
        client.update_repository_settings("test-repo", {"description": "Updated"})
        mock_repo.edit.assert_called_with(description="Updated")

    @patch("metainvenio.github_client.Github")
    def test_protection_operations(self, mock_github):
        """Test branch and tag protection operations."""
        from metainvenio.github_client import GitHubClient

        mock_branch = Mock()
        mock_repo = Mock()
        mock_repo.get_branch.return_value = mock_branch
        mock_repo.get_tag_protection.return_value = []

        mock_team = Mock()
        mock_user = Mock()

        mock_org = Mock()
        mock_org.get_repo.return_value = mock_repo
        mock_org.get_team_by_slug.return_value = mock_team

        mock_github.return_value.get_organization.return_value = mock_org
        mock_github.return_value.get_user.return_value = mock_user

        client = GitHubClient("fake_token", "testorg")

        # Test branch protection
        protection_config = {
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "enforce_admins": True,
        }
        client.set_branch_protection("test-repo", "main", protection_config)
        mock_branch.edit_protection.assert_called_with(**protection_config)

        # Test tag protection with team and user resolution
        tag_config = {
            "pattern": "*",
            "restrictions": {"teams": ["maintainers"], "users": ["alice"]},
        }
        client.create_tag_protection("test-repo", tag_config)

        # Verify team and user objects were resolved
        call_kwargs = mock_repo.create_tag_protection.call_args.kwargs
        assert call_kwargs["restrictions"]["teams"] == [mock_team]
        assert call_kwargs["restrictions"]["users"] == [mock_user]
