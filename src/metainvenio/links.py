# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Link to the GitHub page where something can be checked or changed."""

# What the link is about, in the report or in the changelog -> page of the repository.
PAGES = {
    "setting": "/settings",
    "settings": "/settings",
    "default_branch": "/settings",
    "has_wiki": "/wiki",
    "has_discussions": "/discussions",
    "security": "/settings/security_analysis",
    "actions": "/settings/actions",
    "fork_pr_approval": "/settings/actions",
    "ruleset": "/settings/rules",
    "rulesets": "/settings/rules",
    "classic_branch_protections": "/settings/branches",
    "collaborators": "/settings/access",
    "teams": "/settings/access",
    "direct_team_access": "/settings/access",
}


def repository_link(org: str, repo: str, *topics: str) -> str:
    """Return a Markdown link to a repository.

    Args:
        org: GitHub organization name.
        repo: Repository name.
        topics: What it is about. The first one with a page is used.
    """
    page = next((PAGES[topic] for topic in topics if topic in PAGES), "")
    return f"[`{repo}`](https://github.com/{org}/{repo}{page})"


def organization_link(org: str, kind: str = "", name: str = "") -> str:
    """Return a Markdown link to a team, a user, or the organization itself."""
    page = {"teams": f"/teams/{name}", "users": f"/people/{name}"}.get(kind, "")
    url = (
        f"https://github.com/orgs/{org}{page}" if page else f"https://github.com/{org}"
    )
    return f"[`{name or 'organization'}`]({url})"
