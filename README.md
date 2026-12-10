# Metainvenio

Applies the same configuration to all the repositories of the `inveniosoftware`
GitHub organization, and keeps the history of the changes, which GitHub does not.

## How it works

Each organization has a folder in `orgs/`:

| File | Written by | Content |
|---|---|---|
| `repositories.yaml` | you | The rules, the repositories, and their exceptions |
| `state.json` | the tool | The last known configuration, with the local maintainers |
| `CHANGELOG.md` | the tool | Every change seen or made, newest first |
| `REPORT.md` | the tool | What does not follow the rules now |

Only `repositories.yaml` is in git. The other files stay on the computer that runs the
tool: keep them, they are the history.

What the tool does with a difference:

| On GitHub | Action |
|---|---|
| Settings, security features, approval of fork workflows, the three [rulesets](#rulesets) below | Reported, fixed by `sync --run` |
| Local maintainers, other rulesets, members of the teams that maintain something | Allowed: stored and logged |
| Other default branch, classic branch protections, teams with direct access, organization roles, unlisted or missing repositories | Reported, never changed |
| Archived repositories | Skipped, because they are read-only |

The tool never removes people, teams or rulesets.

### Rulesets

| Ruleset | Applies to | Rule | Bypassed by |
|---|---|---|---|
| `Protect branches: no merge commits` | default branch, `maint-*` | Linear history | maintain and admin roles |
| `Protect branches: no force push` | default branch, `maint-*` | No force pushes | nobody |
| `Protect branches: only maintainers push` | default branch, `maint-*` | Create, delete | maintain and admin roles |
| `Protect tags: only maintainers` | all tags | Create, move, delete | maintain and admin roles |

The tool finds them by name: do not rename them, and do not use these names for other
rulesets.

Pushes are not restricted by a ruleset: GitHub then shows every pull request as blocked,
and maintainers must find and tick a "bypass rules" checkbox at every merge (tried in
December 2026). Who can push or merge depends on
the write access, that only maintainers and admins have. Workflows that create tags with
`GITHUB_TOKEN` are blocked.

## Decisions

What we chose for `inveniosoftware`, and why. The exact values are in
[`repositories.yaml`](orgs/inveniosoftware/repositories.yaml).

### Access

| Decision | Why |
|---|---|
| `core-maintainers` maintain and `architects` administer all the repositories, with organization roles | One place to manage access, instead of 100+ repositories |
| `core-maintainers` are security managers too, plus `ciurana-life`, who is not in the team | They handle the vulnerabilities of all the repositories |
| No team has direct access to a repository, only single people do | Local maintainers are exceptions, easy to see and review |
| All the members are in the `developers` team, with the "All-repository triage" organization role, and no direct access to repositories | They can request reviewers, assign and label issues and pull requests. Write access is not needed to contribute: pull requests come from forks |
| `developers` is secret, and its notifications are disabled | Mentioning it, or requesting its review, would notify every member |
| New members are added to `developers` in the invitation | GitHub has no team with all the members |
| Base permission of the organization: **Read**, not "No permission" | Maintainers can assign issues and pull requests to any member. With "No permission", GitHub does not find them |
| 2FA is not required, but checked for who has powers | GitHub can require it only from everybody, not only from admins and maintainers |

With Read, all the members can also read the private repositories of the organization: do
not put there what they should not see. They **cannot** see the temporary private forks of
the security advisories (GHSA), where vulnerabilities are fixed: we tested it with a member
without any other access.

### Who can do what

| Role | Merge pull requests, push to the default and `maint-*` branches | Create or delete `maint-*`, manage tags |
|---|---|---|
| Read: base permission of the organization | no | no |
| Triage: `developers`, every member | no | no |
| Write | yes | no |
| Maintain: `core-maintainers` | yes | yes |
| Admin: `architects` | yes | yes |

To let somebody merge in a repository, give them **Write** on it. Nobody can force push.
Pull requests cannot create merge commits, and only maintainers and admins can push them.

### Branches and tags

| Decision | Why |
|---|---|
| Only maintainers and admins push to, or merge into, the default and `maint-*` branches, because nobody else has write access | Releases are made from them |
| Linear history, bypassed by maintainers and admins | The history is easy to read. GitHub checks the whole history of a new branch, and old repositories have merge commits: without the bypass, nobody can create a `maint-*` branch there (December 2026) |
| No force pushes, for admins too | The history is never rewritten |
| Only maintainers and admins manage tags | Tags are the released versions |
| No required approvals | We trust the maintainers |
| Rulesets instead of the classic branch protections | Two systems that add up are confusing |

### Settings

| Decision | Why |
|---|---|
| Merge with squash or rebase, no merge commits | Needed by the linear history |
| Squash with the title of the pull request and the commit details | The same commit messages everywhere |
| Suggest updating the branches of pull requests | Changes are tested with the latest code |
| No auto-merge, and branches are not deleted after merging | Maintainers decide when |
| Issues, projects and pull requests on, for everybody | Everybody can contribute |
| Wiki off, unless it has pages | No empty pages, and nothing is lost |
| Discussions off, unless they are used | Questions stay in fewer places |
| Sponsorships and commit sign-off off | Not used |
| Secret scanning, push protection and private vulnerability reporting on | Free for public repositories |
| Workflows of first-time contributors from forks need an approval | Protects from abuse, without slowing down who already contributed |
| Code review limits on | Only who was explicitly given access can approve or request changes, not everybody on GitHub |
| The default permissions of the workflows are not changed | Making them read-only could break existing workflows |

GitHub has no API for a few settings, so the tool cannot check them. They are set by hand:

- in the organization, Moderation > Code review limits: limited on all repositories
- in each repository: "Preserve this repository", "Allow comments on individual commits"
  and "Auto-close issues with merged linked pull requests" on

Any other setting is up to the maintainers of each repository.

### This tool

| Decision | Why |
|---|---|
| No CI: monitoring and changes are run locally, and changes only after reviewing them | No token in GitHub can change the organization, and scheduled workflows stop after 60 days without commits |
| Changes made by maintainers are logged, not reverted | They can manage their repositories, and we keep the history |

## Monitor

Run locally:

```bash
uv run metainvenio monitor -c orgs/inveniosoftware/repositories.yaml
```

It never changes GitHub. It updates the state, the changelog and `REPORT.md`, and exits
with 3 when the report needs attention.

Private repositories are never read: GitHub creates temporary ones to fix
vulnerabilities, and they must not be revealed.

Organization roles such as "All-repository maintain" include this repository too.

### Tokens

Create two [fine-grained tokens](https://github.com/settings/personal-access-tokens/new)
for each organization, as one of its owners:

1. **Resource owner**: select the organization, not your account. Otherwise the
   organization permissions are not shown. If it is not in the list, allow fine-grained
   tokens in the organization settings, under Personal access tokens.
2. **Repository access**: All repositories.
3. **Permissions**: add these. Metadata is added automatically.

| Tab | Permission | Read-only token | Write token |
|---|---|---|---|
| Repositories | Administration | read | write |
| Organizations | Members | read | read |
| Organizations | Custom organization roles | read | read |

The organization permissions are only to check the organization roles, to log the changes
in the teams, and for `check-2fa`. Without them, remove `organization` from the
configuration: everything else works.

Use the tokens only locally, never as secrets in GitHub. Tokens expire: when GitHub
refuses them, renew them.

### Save the tokens

On your computer, save them in `~/.config/metainvenio/tokens.yaml`, outside of this
repository:

```yaml
inveniosoftware:
  read: github_pat_...
  write: github_pat_...
inveniosoftware-test:
  read: github_pat_...
  write: github_pat_...
```

Only you must be able to read it: `chmod 600 ~/.config/metainvenio/tokens.yaml`.

The write token is used only with `--run`. A missing token is asked. `METAINVENIO_TOKEN`, if
set, is used instead of the file.

### What the tokens can see

The GitHub documentation says that only tokens with write access see who can bypass a
ruleset. In practice, the read-only token of an organization owner sees it too. If it is
hidden, the tool uses the last known list until the ruleset is modified, and then reports it.

## Apply the changes

Changes are applied only from your computer, with the write token. The tool shows the diff
and asks before doing anything.

Try new rules on `inveniosoftware-test` first. Then use `--repo` to start with a few
repositories.

Install [uv](https://docs.astral.sh/uv/), and [save the tokens](#save-the-tokens).

```bash
config=orgs/inveniosoftware-test/repositories.yaml

uv run metainvenio discover -c $config           # list the repositories to add
uv run metainvenio sync -c $config               # dry run
uv run metainvenio sync -c $config --run         # show the changes, ask, apply
uv run metainvenio sync -c $config --repo NAME   # only one repository
uv run metainvenio monitor -c $config            # update state, changelog and report
```

### Check two-factor authentication

GitHub can require 2FA only from everybody. This lists the owners, admins and maintainers
who do not have it, or use an insecure method such as SMS:

```bash
uv run metainvenio check-2fa -c $config
```

It needs the token of an organization owner. Nothing is saved: do not publish the output.

## Configuration

`defaults` has the rules. Each repository can override any of them:

```yaml
repositories:
  invenio-app-rdm: {}
  some-repository:
    settings:
      has_discussions: true
    protected_branches: ["~DEFAULT_BRANCH", "refs/heads/maint-*", "refs/heads/v*"]
    protected_tags: ["refs/tags/v*"]
```

A setting that is not in the configuration is left untouched. Unknown keys are errors.

## Develop

```bash
uv run pytest
uv run mypy
uv run black src tests && uv run isort src tests
