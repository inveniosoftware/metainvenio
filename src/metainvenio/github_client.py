"""GitHub API client layer for interacting with GitHub REST API."""

from typing import Dict, List, Any, Optional
from github import Github
from github.Organization import Organization
from github.Team import Team
from github.Repository import Repository


class GitHubClient:
    """GitHub API client for organization and repository management."""

    def __init__(self, token: str, org_name: str) -> None:
        """Initialize GitHub client.

        Args:
            token: GitHub API token
            org_name: GitHub organization name
        """
        self.github = Github(token)
        self.org_name = org_name
        self.org = self.github.get_organization(org_name)

    def get_organization_teams(self) -> List[Dict[str, Any]]:
        """Get all teams in the organization.

        Returns:
            List of team information dictionaries
        """
        teams = self.org.get_teams()
        return [{"name": team.name, "permission": team.permission} for team in teams]

    def get_organization_repositories(self) -> List[Dict[str, Any]]:
        """Get all repositories in the organization.

        Returns:
            List of repository information dictionaries
        """
        repos = self.org.get_repos()
        return [{
            "name": repo.name,
            "description": repo.description,
            "has_issues": repo.has_issues,
            "has_wiki": repo.has_wiki,
            "allow_merge_commit": repo.allow_merge_commit,
            "allow_rebase_merge": repo.allow_rebase_merge,
            "allow_squash_merge": repo.allow_squash_merge,
            "default_branch": repo.default_branch,
            "homepage": repo.homepage
        } for repo in repos]

    def get_repository_settings(self, repo_name: str) -> Dict[str, Any]:
        """Get repository settings.

        Args:
            repo_name: Name of the repository

        Returns:
            Repository settings dictionary
        """
        repo = self.org.get_repo(repo_name)
        return {
            "description": repo.description,
            "has_issues": repo.has_issues,
            "has_wiki": repo.has_wiki,
            "allow_merge_commit": repo.allow_merge_commit,
            "allow_rebase_merge": repo.allow_rebase_merge,
            "allow_squash_merge": repo.allow_squash_merge,
            "default_branch": repo.default_branch,
            "homepage": repo.homepage
        }

    def update_repository_settings(self, repo_name: str, settings: Dict[str, Any]) -> None:
        """Update repository settings.

        Args:
            repo_name: Name of the repository
            settings: Dictionary of settings to update
        """
        repo = self.org.get_repo(repo_name)
        repo.edit(**settings)

    def get_repository_teams(self, repo_name: str) -> List[Dict[str, Any]]:
        """Get teams with access to a repository.

        Args:
            repo_name: Name of the repository

        Returns:
            List of team access information
        """
        repo = self.org.get_repo(repo_name)
        teams = repo.get_teams()
        return [{"name": team.name, "permission": team.permission} for team in teams]

    def set_repository_team_access(self, repo_name: str, team_name: str, permission: str) -> None:
        """Set team access permission for a repository.

        Args:
            repo_name: Name of the repository
            team_name: Name of the team
            permission: Permission level to grant
        """
        repo = self.org.get_repo(repo_name)
        team = self.org.get_team_by_slug(team_name)
        team.add_to_repos(repo)
        team.set_repo_permission(repo, permission)

    def get_repository_collaborators(self, repo_name: str) -> List[Dict[str, Any]]:
        """Get individual collaborators for a repository.

        Args:
            repo_name: Name of the repository

        Returns:
            List of collaborator information
        """
        repo = self.org.get_repo(repo_name)
        collaborators = repo.get_collaborators()
        return [{"login": collab.login, "permissions": collab.permissions} for collab in collaborators]

    def add_repository_collaborator(self, repo_name: str, username: str, permission: str) -> None:
        """Add individual collaborator to repository.

        Args:
            repo_name: Name of the repository
            username: Username to add as collaborator
            permission: Permission level to grant
        """
        repo = self.org.get_repo(repo_name)
        user = self.github.get_user(username)
        repo.add_to_collaborators(user, permission=permission)

    def get_branch_protection(self, repo_name: str, branch_name: str) -> Optional[Dict[str, Any]]:
        """Get branch protection rules.

        Args:
            repo_name: Name of the repository
            branch_name: Name of the branch

        Returns:
            Branch protection information or None if not protected
        """
        try:
            repo = self.org.get_repo(repo_name)
            branch = repo.get_branch(branch_name)
            protection = branch.get_protection()
            return {
                "required_status_checks": protection.required_status_checks,
                "enforce_admins": protection.enforce_admins,
                "required_pull_request_reviews": protection.required_pull_request_reviews,
                "restrictions": protection.restrictions
            }
        except Exception:
            return None

    def set_branch_protection(self, repo_name: str, branch_name: str, protection_config: Dict[str, Any]) -> None:
        """Set branch protection rules.

        Args:
            repo_name: Name of the repository
            branch_name: Name of the branch
            protection_config: Protection configuration
        """
        repo = self.org.get_repo(repo_name)
        branch = repo.get_branch(branch_name)
        branch.edit_protection(**protection_config)

    def get_tag_protection(self, repo_name: str) -> List[Dict[str, Any]]:
        """Get tag protection rules.

        Args:
            repo_name: Name of the repository

        Returns:
            List of tag protection rules
        """
        repo = self.org.get_repo(repo_name)
        try:
            # GitHub API uses tag protection rules endpoint
            tag_protections = repo.get_tag_protection()
            return [{
                "pattern": protection.pattern,
                "required_status_checks": protection.required_status_checks,
                "required_pull_request_reviews": protection.required_pull_request_reviews,
                "restrictions": protection.restrictions
            } for protection in tag_protections]
        except Exception:
            return []

    def create_tag_protection(self, repo_name: str, protection_config: Dict[str, Any]) -> None:
        """Create tag protection rule.

        Args:
            repo_name: Name of the repository
            protection_config: Tag protection configuration
        """
        repo = self.org.get_repo(repo_name)
        
        # Resolve team names to team objects and usernames to user objects for restrictions
        config_copy = protection_config.copy()
        if 'restrictions' in config_copy and config_copy['restrictions']:
            restrictions = config_copy['restrictions'].copy()
            if 'teams' in restrictions:
                team_objects = []
                for team_name in restrictions['teams']:
                    team = self.org.get_team_by_slug(team_name)
                    team_objects.append(team)
                restrictions['teams'] = team_objects
            if 'users' in restrictions:
                user_objects = []
                for username in restrictions['users']:
                    user = self.github.get_user(username)
                    user_objects.append(user)
                restrictions['users'] = user_objects
            config_copy['restrictions'] = restrictions
        
        repo.create_tag_protection(**config_copy)
