"""Business logic layer for synchronizing GitHub organizations and repositories."""

import logging
from typing import Any, Dict, List

import yaml

from metainvenio.exceptions import DryRunSkipped
from metainvenio.github_client import GitHubClient


class Synchronizer:
    """Main business logic class for synchronizing GitHub organization configuration."""

    def __init__(
        self, config_path: str, github_token: str, dry_run: bool = True
    ) -> None:
        """Initialize the sync manager.

        Args:
            config_path: Path to the repositories.yaml configuration file
            github_token: GitHub API token
            dry_run: If True, only show what would be changed without applying
        """
        self.config_path = config_path
        self.github_token = github_token
        self.dry_run = dry_run
        self.config = self._load_config()
        self._validate_config(self.config)

        # Extract organization name (assumes single org for now)
        self.org_name = list(self.config["orgs"].keys())[0]
        self.github_client = GitHubClient(github_token, self.org_name, dry_run)

        # Set up logger
        self.logger = logging.getLogger(__name__)

    def sync_all(self) -> None:
        """Synchronize all teams and repositories according to configuration."""
        self.sync_teams()
        self.sync_repositories()

    def sync_teams(self) -> None:
        """Synchronize organization teams with configuration."""
        org_config = self.config["orgs"][self.org_name]
        expected_teams = org_config.get("teams", [])

        # Get current teams from GitHub
        github_teams = self.github_client.get_organization_teams()
        github_team_names = [team["name"] for team in github_teams]

        # Check for missing teams
        for team_name in expected_teams:
            if team_name not in github_team_names:
                self.logger.warning(
                    "Team '%s' not found in GitHub organization '%s'",
                    team_name,
                    self.org_name,
                )

        # Check for extra teams
        for github_team in github_teams:
            if github_team["name"] not in expected_teams:
                self.logger.warning(
                    "Team '%s' found in GitHub but not in configuration",
                    github_team["name"],
                )

    def sync_repositories(self) -> None:
        """Synchronize all repositories settings and permissions."""
        org_config = self.config["orgs"][self.org_name]
        expected_repos = org_config.get("repositories", {})

        # Get current repositories from GitHub
        github_repos = self.github_client.get_organization_repositories()
        github_repo_names = [repo["name"] for repo in github_repos]

        # Default settings
        default_settings = {
            "has_issues": True,
            "has_wiki": False,
            "allow_merge_commit": False,
            "allow_rebase_merge": True,
            "allow_squash_merge": True,
            "default_branch": "master",
        }

        # Sync each expected repository
        for repo_name, repo_config in expected_repos.items():
            if repo_name not in github_repo_names:
                self.logger.warning(
                    "Repository '%s' not found in GitHub organization '%s'",
                    repo_name,
                    self.org_name,
                )
                continue

            self._sync_repository_settings(repo_name, repo_config, default_settings)
            self._sync_repository_teams(repo_name, org_config.get("teams", []))
            self._sync_repository_collaborators(repo_name, repo_config)
            self._sync_repository_branch_protection(
                repo_name, repo_config, default_settings
            )
            self._sync_repository_tag_protection(repo_name, repo_config)

        # Check for extra repositories
        for github_repo in github_repos:
            if github_repo["name"] not in expected_repos:
                self.logger.warning(
                    "Repository '%s' found in GitHub but not in configuration",
                    github_repo["name"],
                )

    def _load_config(self) -> Dict[str, Any]:
        """Load and parse the repositories.yaml configuration file.

        Returns:
            Parsed configuration dictionary
        """
        with open(self.config_path, "r") as f:
            return yaml.safe_load(f)

    def _validate_config(self, config: Dict[str, Any]) -> None:
        """Validate the configuration file structure.

        Args:
            config: Parsed configuration dictionary

        Raises:
            ValueError: If configuration is invalid
        """
        if "orgs" not in config:
            raise ValueError("Configuration must contain 'orgs' key")

        if not isinstance(config["orgs"], dict):
            raise ValueError("'orgs' must be a dictionary")

        if len(config["orgs"]) == 0:
            raise ValueError("At least one organization must be specified")

        # For now, we only support single organization
        if len(config["orgs"]) > 1:
            raise ValueError("Multiple organizations not yet supported")

    def _sync_repository_settings(
        self,
        repo_name: str,
        repo_config: Dict[str, Any],
        default_settings: Dict[str, Any],
    ) -> None:
        """Sync repository settings.

        Args:
            repo_name: Name of the repository
            repo_config: Repository configuration from YAML
            default_settings: Default repository settings
        """
        # Merge default settings with repo-specific overrides
        expected_settings = default_settings.copy()
        for key in default_settings.keys():
            if key in repo_config:
                expected_settings[key] = repo_config[key]

        # Add description
        if "description" in repo_config:
            expected_settings["description"] = repo_config["description"]

        # Add homepage URL - default to ReadTheDocs URL unless overridden
        if "url" in repo_config:
            expected_settings["homepage"] = repo_config["url"]
        else:
            expected_settings["homepage"] = f"https://{repo_name}.readthedocs.io"

        # Get current settings
        current_settings = self.github_client.get_repository_settings(repo_name)

        # Check what needs to be updated
        updates = {}
        for key, expected_value in expected_settings.items():
            if key in current_settings and current_settings[key] != expected_value:
                updates[key] = expected_value

        if updates:
            try:
                self.logger.info(
                    "Updating repository '%s' settings: %s", repo_name, updates
                )
                self.github_client.update_repository_settings(repo_name, updates)
            except DryRunSkipped as e:
                self.logger.info(
                    "[DRY-RUN] Would update repository '%s' settings: %s",
                    repo_name,
                    updates,
                )
                self.logger.debug(
                    "DryRunSkipped: %s %s with payload: %s",
                    e.operation,
                    e.endpoint,
                    e.payload,
                )

    def _sync_repository_teams(self, repo_name: str, expected_teams: List[str]) -> None:
        """Sync repository team access.

        Args:
            repo_name: Name of the repository
            expected_teams: List of expected team names
        """
        # Get current teams
        current_teams = self.github_client.get_repository_teams(repo_name)
        current_team_names = [team["name"] for team in current_teams]

        # Expected team permissions
        team_permissions = {
            "architects": "admin",
            "maintainers": "maintain",
            "developers": "read",
        }

        # Add missing teams
        for team_name in expected_teams:
            if team_name not in current_team_names:
                permission = team_permissions.get(team_name, "read")
                try:
                    self.logger.info(
                        "Adding team '%s' to repository '%s' with '%s' permission",
                        team_name,
                        repo_name,
                        permission,
                    )
                    self.github_client.set_repository_team_access(
                        repo_name, team_name, permission
                    )
                except DryRunSkipped as e:
                    self.logger.info(
                        "[DRY-RUN] Would add team '%s' to repository '%s' with '%s' permission",
                        team_name,
                        repo_name,
                        permission,
                    )
                    self.logger.debug(
                        "DryRunSkipped: %s %s with payload: %s",
                        e.operation,
                        e.endpoint,
                        e.payload,
                    )

        # Check for extra teams (warn only)
        for current_team in current_teams:
            if current_team["name"] not in expected_teams:
                self.logger.warning(
                    "Repository '%s' has extra team '%s' with '%s' permission",
                    repo_name,
                    current_team["name"],
                    current_team["permission"],
                )

    def _sync_repository_collaborators(
        self, repo_name: str, repo_config: Dict[str, Any]
    ) -> None:
        """Sync repository individual collaborators.

        Args:
            repo_name: Name of the repository
            repo_config: Repository configuration from YAML
        """
        expected_maintainers = repo_config.get("maintainers", [])

        # Get current collaborators
        current_collaborators = self.github_client.get_repository_collaborators(
            repo_name
        )
        current_maintainer_logins = [
            collab["login"]
            for collab in current_collaborators
            if collab.get("permissions", {}).get("maintain", False)
        ]

        # Add missing maintainers
        for maintainer in expected_maintainers:
            if maintainer not in current_maintainer_logins:
                try:
                    self.logger.info(
                        "Adding '%s' as maintainer to repository '%s'",
                        maintainer,
                        repo_name,
                    )
                    self.github_client.add_repository_collaborator(
                        repo_name, maintainer, "maintain"
                    )
                except DryRunSkipped as e:
                    self.logger.info(
                        "[DRY-RUN] Would add '%s' as maintainer to repository '%s'",
                        maintainer,
                        repo_name,
                    )
                    self.logger.debug(
                        "DryRunSkipped: %s %s with payload: %s",
                        e.operation,
                        e.endpoint,
                        e.payload,
                    )

    def _sync_repository_branch_protection(
        self,
        repo_name: str,
        repo_config: Dict[str, Any],
        default_settings: Dict[str, Any],
    ) -> None:
        """Sync repository branch protection rules.

        Args:
            repo_name: Name of the repository
            repo_config: Repository configuration from YAML
            default_settings: Default settings including default_branch
        """
        branches_to_protect = repo_config.get("branches", [])
        if not branches_to_protect:
            return

        # Expected protection configuration
        expected_protection = {
            "required_pull_request_reviews": {"required_approving_review_count": 1},
            "enforce_admins": True,
            "required_status_checks": None,
            "restrictions": None,
        }

        for branch_name in branches_to_protect:
            current_protection = self.github_client.get_branch_protection(
                repo_name, branch_name
            )

            if current_protection != expected_protection:
                try:
                    self.logger.info(
                        "Updating branch protection for '%s' in repository '%s'",
                        branch_name,
                        repo_name,
                    )
                    self.github_client.set_branch_protection(
                        repo_name, branch_name, expected_protection
                    )
                except DryRunSkipped as e:
                    self.logger.info(
                        "[DRY-RUN] Would update branch protection for '%s' in repository '%s'",
                        branch_name,
                        repo_name,
                    )
                    self.logger.debug(
                        "DryRunSkipped: %s %s with payload: %s",
                        e.operation,
                        e.endpoint,
                        e.payload,
                    )

    def _sync_repository_tag_protection(
        self, repo_name: str, repo_config: Dict[str, Any]
    ) -> None:
        """Sync repository tag protection rules.

        Args:
            repo_name: Name of the repository
            repo_config: Repository configuration from YAML
        """
        # Get current tag protection
        current_tag_protection = self.github_client.get_tag_protection(repo_name)

        # Get individual maintainers from repository config
        individual_maintainers = repo_config.get("maintainers", [])

        # Expected tag protection: maintainers team + individual repo maintainers can push tags
        expected_tag_protection = {
            "pattern": "*",
            "required_status_checks": None,
            "required_pull_request_reviews": None,
            "restrictions": {"teams": ["maintainers"], "users": individual_maintainers},
        }

        # Check if tag protection exists and matches expected
        needs_update = True
        if current_tag_protection:
            for protection in current_tag_protection:
                current_teams = protection.get("restrictions", {}).get("teams", [])
                current_users = protection.get("restrictions", {}).get("users", [])
                if (
                    protection.get("pattern") == "*"
                    and current_teams == ["maintainers"]
                    and set(current_users) == set(individual_maintainers)
                ):
                    needs_update = False
                    break

        if needs_update:
            try:
                self.logger.info(
                    "Creating tag protection for repository '%s' (teams: maintainers, users: %s)",
                    repo_name,
                    individual_maintainers,
                )
                # We need to resolve team names to actual team objects for the API
                self.github_client.create_tag_protection(
                    repo_name, expected_tag_protection
                )
            except DryRunSkipped as e:
                self.logger.info(
                    "[DRY-RUN] Would create tag protection for repository '%s' (teams: maintainers, users: %s)",
                    repo_name,
                    individual_maintainers,
                )
                self.logger.debug(
                    "DryRunSkipped: %s %s with payload: %s",
                    e.operation,
                    e.endpoint,
                    e.payload,
                )
