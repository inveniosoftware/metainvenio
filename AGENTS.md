# Metainvenio

Applies the same configuration to the 100+ repositories of the `inveniosoftware` GitHub
organization, and keeps a history of the changes. The README describes the behavior, the
configuration, the workflows, and the decisions with their reasons: keep it up to date.

## Ground rules

- The same rules apply to every repository. `repositories.yaml` has only the rules, the
  repository names and their exceptions. Do not add what is managed directly on GitHub,
  such as descriptions.
- Local maintainers and additional rulesets are allowed: store and log them, never remove
  or revert them.
- Only single people should have direct access to a repository. Teams are reported, never
  removed: the organization roles of `core-maintainers` and `architects` cover everything.
- Settings that are not in the configuration are left untouched.
- Every change, seen or made, goes in the changelog.
- Nothing is changed on GitHub without showing the diff and getting a confirmation first.
- There is no CI: everything runs locally. Never add a workflow, or a secret, that can
  write to the organization.
- What cannot be read is unknown, not empty: never fix or log a change based on it.
- Tokens are never in this repository, in the output or in the errors. The write token is
  used only with `--run`.
- This repository is public: never read or write about private repositories. GitHub
  creates temporary ones to fix vulnerabilities.
- Never store or publish who does not have 2FA.
- Always link a repository to the page where the item can be checked or changed.
- The same situation must give identical files, so that the changelog shows only real
  changes.

## Architecture

Each layer uses only the ones below it.

| Module | Responsibility |
|---|---|
| `cli.py` | Commands, prompts and output |
| `sync.py` | Business logic: monitor, plan, apply |
| `policy.py`, `report.py` | Compare with the rules, present the result. No I/O |
| `history.py` | State and changelog files |
| `two_factor.py` | Find powerful accounts without secure 2FA |
| `links.py` | Link to the right GitHub page, in the report and the changelog |
| `tokens.py` | Read the tokens that the user saved in `~/.config` |
| `parallel.py` | Read several repositories at the same time. Never for changes |
| `progress.py` | Show what is happening, on the standard error |
| `snapshot.py` | Turn GitHub responses into plain, stable dictionaries |
| `config.py` | Load and validate the configuration |
| `github_client.py` | The only module that sends requests. Read-only by default |

## GitHub API pitfalls

- REST hides the merge settings from read-only tokens: they are read with GraphQL.
- Discussions and Sponsorships can be changed only with GraphQL.
- `bypass_actors` is never in lists of rulesets. It is documented as hidden from those who
  cannot edit the ruleset, but the read-only token of an owner got it (December 2026).
  Handle both cases.
- A ruleset created with the API has only the rules sent: unlike in the web interface,
  force pushes are not blocked by default.
- Who bypasses a ruleset bypasses all its rules: rules with different exceptions need
  different rulesets.
- A ruleset that restricts updates blocks merging pull requests. Those who can bypass it
  must tick a hidden "bypass rules" checkbox at every merge (December 2026). Do not
  restrict branch updates: write access decides who can merge.
- Linear history is checked on the whole history of a new branch, merge commits from
  before the ruleset included: creating a branch fails without a bypass (December 2026).
- The GitHub Actions app cannot bypass a ruleset: the API refuses it. Deploy keys can.
- `branchProtectionRules` is empty, not an error, for those who cannot see it. It is read
  apart, so that a token without access can do the rest.

## Conventions

- Python 3.12 or later, `uv`, `black`, `isort`, and `mypy` in strict typing.
- Every function has type hints and a short docstring.
- All code is tested with `pytest`, through the fake GitHub in `tests/conftest.py`. Extend
  it instead of mocking functions.
- Never write to `inveniosoftware` while developing: use `inveniosoftware-test`.
