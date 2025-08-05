"""GitHub API client layer for interacting with GitHub REST API."""

import json
import logging
from typing import Any, Dict, List, Optional

import requests

from .exceptions import DryRunSkipped


class GitHubClient:
    """GitHub API client for organization and repository management."""

    def __init__(self, token: str, org_name: str, dry_run: bool = False) -> None:
        """Initialize GitHub client.

        Args:
            token: GitHub API token
            org_name: GitHub organization name
            dry_run: If True, skip write operations and raise DryRunSkipped
        """
        self.token = token
        self.org_name = org_name
        self.dry_run = dry_run
        self.base_url = "https://api.github.com"
        self.headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        # Set up logger
        self.logger = logging.getLogger(__name__)

    def _make_request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        """Make HTTP request to GitHub API.

        Args:
            method: HTTP method (GET, POST, PUT, PATCH, DELETE)
            endpoint: API endpoint (without base URL)
            **kwargs: Additional arguments for requests

        Returns:
            Response object

        Raises:
            DryRunSkipped: If dry-run mode and write operation
            Exception: If request fails
        """
        url = f"{self.base_url}/{endpoint.lstrip('/')}"

        # Log request details for debugging
        self._log_request_debug(method, url, kwargs)

        # In dry-run mode, skip write operations
        if self.dry_run and method.upper() in ["POST", "PUT", "PATCH", "DELETE"]:
            payload = kwargs.get("json", {})
            raise DryRunSkipped(method.upper(), endpoint, payload)

        # Make the actual request
        response = requests.request(method, url, headers=self.headers, **kwargs)

        if not response.ok:
            raise Exception(
                f"GitHub API request failed: {method} {endpoint} -> {response.status_code}: {response.text}"
            )

        return response

    def _log_request_debug(self, method: str, url: str, kwargs: Dict[str, Any]) -> None:
        """Log request details for debugging.

        Args:
            method: HTTP method
            url: Full URL
            kwargs: Request arguments
        """
        endpoint = url.replace(self.base_url, "")

        # Log basic request info at INFO level
        self.logger.info("%s %s", method, endpoint)

        # Log detailed request info at DEBUG level
        if self.logger.isEnabledFor(logging.DEBUG):
            debug_info = {"method": method, "endpoint": endpoint, "url": url}

            # Add request payload for write operations
            if method.upper() in ["POST", "PUT", "PATCH"] and "json" in kwargs:
                debug_info["payload"] = kwargs["json"]

            # Add query parameters if present
            if "params" in kwargs and kwargs["params"]:
                debug_info["params"] = kwargs["params"]

            self.logger.debug(
                "GitHub API request details: %s", json.dumps(debug_info, indent=2)
            )

    def get_organization_teams(self) -> List[Dict[str, Any]]:
        """Get all teams in the organization.

        Returns:
            List of team information dictionaries
        """
        response = self._make_request("GET", f"/orgs/{self.org_name}/teams")
        teams = response.json()
        return [
            {"name": team["name"], "permission": team.get("permission", "read")}
            for team in teams
        ]

    def get_organization_repositories(self) -> List[Dict[str, Any]]:
        """Get all repositories in the organization.

        Returns:
            List of repository information dictionaries
        """
        response = self._make_request(
            "GET", f"/orgs/{self.org_name}/repos", params={"per_page": 100}
        )
        repos = response.json()
        return [
            {
                "name": repo["name"],
                "description": repo["description"],
                "has_issues": repo["has_issues"],
                "has_wiki": repo["has_wiki"],
                "allow_merge_commit": repo["allow_merge_commit"],
                "allow_rebase_merge": repo["allow_rebase_merge"],
                "allow_squash_merge": repo["allow_squash_merge"],
                "default_branch": repo["default_branch"],
                "homepage": repo["homepage"],
            }
            for repo in repos
        ]

    def get_repository_settings(self, repo_name: str) -> Dict[str, Any]:
        """Get repository settings.

        Args:
            repo_name: Name of the repository

        Returns:
            Repository settings dictionary
        """
        response = self._make_request("GET", f"/repos/{self.org_name}/{repo_name}")
        repo = response.json()
        return {
            "description": repo["description"],
            "has_issues": repo["has_issues"],
            "has_wiki": repo["has_wiki"],
            "allow_merge_commit": repo["allow_merge_commit"],
            "allow_rebase_merge": repo["allow_rebase_merge"],
            "allow_squash_merge": repo["allow_squash_merge"],
            "default_branch": repo["default_branch"],
            "homepage": repo["homepage"],
        }

    def update_repository_settings(
        self, repo_name: str, settings: Dict[str, Any]
    ) -> None:
        """Update repository settings.

        Args:
            repo_name: Name of the repository
            settings: Dictionary of settings to update
        """
        self._make_request(
            "PATCH", f"/repos/{self.org_name}/{repo_name}", json=settings
        )

    def get_repository_teams(self, repo_name: str) -> List[Dict[str, Any]]:
        """Get teams with access to a repository.

        Args:
            repo_name: Name of the repository

        Returns:
            List of team access information
        """
        response = self._make_request(
            "GET", f"/repos/{self.org_name}/{repo_name}/teams"
        )
        teams = response.json()
        return [
            {"name": team["name"], "permission": team["permission"]} for team in teams
        ]

    def _get_team_by_slug(self, team_slug: str) -> Dict[str, Any]:
        """Get team information by slug.

        Args:
            team_slug: Team slug

        Returns:
            Team information
        """
        response = self._make_request("GET", f"/orgs/{self.org_name}/teams/{team_slug}")
        return response.json()

    def set_repository_team_access(
        self, repo_name: str, team_name: str, permission: str
    ) -> None:
        """Set team access permission for a repository.

        Args:
            repo_name: Name of the repository
            team_name: Name of the team
            permission: Permission level to grant
        """
        # First add the team to the repository, then set permissions
        self._make_request(
            "PUT",
            f"/orgs/{self.org_name}/teams/{team_name}/repos/{self.org_name}/{repo_name}",
            json={"permission": permission},
        )

    def get_repository_collaborators(self, repo_name: str) -> List[Dict[str, Any]]:
        """Get individual collaborators for a repository.

        Args:
            repo_name: Name of the repository

        Returns:
            List of collaborator information
        """
        response = self._make_request(
            "GET", f"/repos/{self.org_name}/{repo_name}/collaborators"
        )
        collaborators = response.json()
        return [
            {"login": collab["login"], "permissions": collab["permissions"]}
            for collab in collaborators
        ]

    def add_repository_collaborator(
        self, repo_name: str, username: str, permission: str
    ) -> None:
        """Add individual collaborator to repository.

        Args:
            repo_name: Name of the repository
            username: Username to add as collaborator
            permission: Permission level to grant
        """
        self._make_request(
            "PUT",
            f"/repos/{self.org_name}/{repo_name}/collaborators/{username}",
            json={"permission": permission},
        )

    def get_branch_protection(
        self, repo_name: str, branch_name: str
    ) -> Optional[Dict[str, Any]]:
        """Get branch protection rules.

        Args:
            repo_name: Name of the repository
            branch_name: Name of the branch

        Returns:
            Branch protection information or None if not protected
        """
        try:
            response = self._make_request(
                "GET",
                f"/repos/{self.org_name}/{repo_name}/branches/{branch_name}/protection",
            )
            protection = response.json()
            return {
                "required_status_checks": protection.get("required_status_checks"),
                "enforce_admins": protection.get("enforce_admins"),
                "required_pull_request_reviews": protection.get(
                    "required_pull_request_reviews"
                ),
                "restrictions": protection.get("restrictions"),
            }
        except Exception as e:
            self.logger.debug(
                "Branch '%s' in repository '%s' has no protection rules: %s",
                branch_name,
                repo_name,
                e,
            )
            return None

    def set_branch_protection(
        self, repo_name: str, branch_name: str, protection_config: Dict[str, Any]
    ) -> None:
        """Set branch protection rules.

        Args:
            repo_name: Name of the repository
            branch_name: Name of the branch
            protection_config: Protection configuration
        """
        self._make_request(
            "PUT",
            f"/repos/{self.org_name}/{repo_name}/branches/{branch_name}/protection",
            json=protection_config,
        )

    def get_tag_protection(self, repo_name: str) -> List[Dict[str, Any]]:
        """Get tag protection rules (rulesets) for a repository.

        Args:
            repo_name: Name of the repository

        Returns:
            List of tag protection information
        """
        try:
            response = self._make_request(
                "GET", f"/repos/{self.org_name}/{repo_name}/rulesets"
            )
            rulesets = response.json()
            tag_rulesets = []

            for ruleset in rulesets:
                if ruleset.get("target") == "tag":
                    # Convert ruleset format to match expected tag protection format
                    tag_protection = {
                        "pattern": "*",  # Rulesets use conditions instead
                        "required_status_checks": None,
                        "required_pull_request_reviews": None,
                        "restrictions": {"teams": [], "users": []},
                    }

                    # Extract bypass actors as restrictions
                    if "bypass_actors" in ruleset:
                        for actor in ruleset["bypass_actors"]:
                            if actor["actor_type"] == "Team":
                                try:
                                    team_response = self._make_request(
                                        "GET", f"/teams/{actor['actor_id']}"
                                    )
                                    team = team_response.json()
                                    tag_protection["restrictions"]["teams"].append(
                                        team["slug"]
                                    )
                                except Exception as e:
                                    self.logger.debug(
                                        "Could not resolve team ID %s: %s",
                                        actor["actor_id"],
                                        e,
                                    )
                            elif actor["actor_type"] == "User":
                                try:
                                    user_response = self._make_request(
                                        "GET", f"/user/{actor['actor_id']}"
                                    )
                                    user = user_response.json()
                                    tag_protection["restrictions"]["users"].append(
                                        user["login"]
                                    )
                                except Exception as e:
                                    self.logger.debug(
                                        "Could not resolve user ID %s: %s",
                                        actor["actor_id"],
                                        e,
                                    )

                    tag_rulesets.append(tag_protection)

            return tag_rulesets
        except Exception as e:
            self.logger.error(
                "Failed to get tag protection rulesets for %s: %s", repo_name, e
            )
            return []

    def create_tag_protection(
        self, repo_name: str, protection_config: Dict[str, Any]
    ) -> None:
        """Create tag protection rule using repository rulesets.

        Args:
            repo_name: Name of the repository
            protection_config: Tag protection configuration
        """
        # Create the base ruleset data
        ruleset_data = {
            "name": "Tag Protection",
            "target": "tag",
            "enforcement": "active",
            "rules": [{"type": "creation", "parameters": {}}],
            "conditions": {"ref_name": {"include": ["~ALL"], "exclude": []}},
        }

        # Build bypass actors from restrictions if any
        if "restrictions" in protection_config and protection_config["restrictions"]:
            restrictions = protection_config["restrictions"]
            bypass_actors = []

            try:
                # Add teams that can bypass the rule
                if "teams" in restrictions:
                    for team_name in restrictions["teams"]:
                        team = self._get_team_by_slug(team_name)
                        bypass_actors.append(
                            {
                                "actor_id": team["id"],
                                "actor_type": "Team",
                                "bypass_mode": "always",
                            }
                        )

                # Add users that can bypass the rule
                if "users" in restrictions:
                    for username in restrictions["users"]:
                        user_response = self._make_request("GET", f"/users/{username}")
                        user = user_response.json()
                        bypass_actors.append(
                            {
                                "actor_id": user["id"],
                                "actor_type": "User",
                                "bypass_mode": "always",
                            }
                        )

                # Add bypass actors to ruleset data
                if bypass_actors:
                    ruleset_data["bypass_actors"] = bypass_actors

            except Exception as e:
                # If we can't resolve team/user IDs (e.g., in dry-run with fake token),
                # we'll still proceed with the ruleset creation call which will be
                # properly handled by dry-run logic
                self.logger.debug(
                    "Could not resolve team/user IDs for bypass actors: %s", e
                )
                # In dry-run mode, add placeholder bypass actors to show intent
                if self.dry_run:
                    placeholder_actors = []
                    if "teams" in restrictions:
                        for team_name in restrictions["teams"]:
                            placeholder_actors.append(
                                {
                                    "actor_id": f"<team:{team_name}>",
                                    "actor_type": "Team",
                                    "bypass_mode": "always",
                                }
                            )
                    if "users" in restrictions:
                        for username in restrictions["users"]:
                            placeholder_actors.append(
                                {
                                    "actor_id": f"<user:{username}>",
                                    "actor_type": "User",
                                    "bypass_mode": "always",
                                }
                            )
                    if placeholder_actors:
                        ruleset_data["bypass_actors"] = placeholder_actors

        # Make the API call - this will raise DryRunSkipped in dry-run mode
        self._make_request(
            "POST", f"/repos/{self.org_name}/{repo_name}/rulesets", json=ruleset_data
        )
