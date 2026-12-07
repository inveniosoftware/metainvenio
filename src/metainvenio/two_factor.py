# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Find who has powers in the organization without a secure two-factor authentication.

The result must never be stored or published: it is a list of easy targets.
"""

from dataclasses import dataclass, field

from metainvenio.github_client import GitHubClient
from metainvenio.parallel import parallel_map
from metainvenio.progress import Progress, silent
from metainvenio.snapshot import POWERFUL, canonical_role

# Organization roles that give no more than write access.
HARMLESS_ROLES = {"all_repo_read", "all_repo_triage", "all_repo_write"}


@dataclass
class WeakAccount:
    """An account with powers, and without a secure two-factor authentication."""

    login: str
    problem: str
    powers: list[str] = field(default_factory=list)


def find_weak_accounts(
    client: GitHubClient, progress: Progress = silent
) -> list[WeakAccount]:
    """Return the owners, admins and maintainers without secure 2FA.

    Any failure is raised: an incomplete check would look like a good result.
    """
    weak: dict[str, WeakAccount] = {}
    # Who has it disabled goes last, to win if GitHub returns it in both lists.
    for filter_, problem in (
        ("2fa_insecure", "insecure 2FA"),
        ("2fa_disabled", "no 2FA"),
    ):
        for login in client.get_logins_by_2fa(filter_):
            weak[login] = WeakAccount(login, problem)
    if not weak:
        return []

    teams: dict[str, list[str]] = {}

    def add(login: str, power: str) -> None:
        """Add a power, if the account is a weak one."""
        if login in weak:
            weak[login].powers.append(power)

    def add_team(team: str, power: str) -> None:
        """Add a power to the members of a team."""
        if team not in teams:
            teams[team] = [user["login"] for user in client.get_team_members(team)]
        for login in teams[team]:
            add(login, f"{power} (team {team})")

    for owner in client.get_owners():
        add(owner["login"], "organization owner")

    for role in client.get_organization_roles():
        name = canonical_role(role["name"])
        if name in HARMLESS_ROLES:
            continue
        for user in client.get_role_users(role["id"]):
            if user.get("assignment") != "indirect":
                add(user["login"], name)
        for team in client.get_role_teams(role["id"]):
            add_team(team["slug"], name)

    repos = [r["name"] for r in client.get_repositories() if not r["isArchived"]]
    access = parallel_map(
        lambda name: (client.get_collaborators(name), client.get_teams(name)), repos
    )
    for done, name in enumerate(repos):
        progress(f"Checking {name}", done, len(repos))
        collaborators, repo_teams = next(access)
        for user in collaborators:
            if user["role_name"] in POWERFUL:
                add(user["login"], f"{user['role_name']} on {name}")
        for team in repo_teams:
            direct = team.get("access_source", "direct") == "direct"
            if direct and team["permission"] in POWERFUL:
                add_team(team["slug"], f"{team['permission']} on {name}")

    progress("Check completed", len(repos), len(repos))

    accounts = [account for account in weak.values() if account.powers]
    return sorted(accounts, key=lambda a: (a.problem != "no 2FA", a.login.lower()))
