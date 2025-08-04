# Metainvenio

## Project Description
This project uses GitHub APIs to manage 100+ repositories in the InvenioSoftware GitHub organization.

Given an organization admin GitHub token, the project uses GitHub REST APIs directly or via the best Python API client to interact with the organization and the repository. The choice between direct API calls or using a library will depend on what is the easiest to read and maintain in Python and on the available features: if a library is chosen, it must provide all API integrations necessary to fulfill the requirements below (sync teams, repos, branch rules).
The objective is to maintain the teams and repositories configuration in the `repository.yaml` file, and then propagate changes (sync) to all repositories via a CLI command.

It supports the following features:
1. synchronize teams members
2. synchronize settings in all repositories
3. synchronize repositories' teams (the 3 defined above) and indiviudal maintainers.

Every time the CLI command to sync is executed, it should:
1. accept a path to the `repositories.yaml` as a param, and prompt for the GitHub token. It should provide information on how to generate one via a help.
2. for each team found in the repositories.yaml, it should check if there is anything that changed compared to the one in GitHub and apply those changes
3. for each repo found in the repositories.yaml, it should check if there is anything that changed compared to the one in GitHub and apply those changes
4. it should warn for teams and repo found in GitHub but not in the repositories.yaml, so that the user can update the file.

By default it should run in dry-run mode showing what will be changed. Only passing a --run argument will really run it.

It expects a repositories.yaml file in the following format:
```yaml
orgs:
  myorg:
    teams:
      - architects
      - maintainers
      - developers
    repositories:
      testrepo:
        description: Test repo.
        maintainers:
        - usera
        - userb
        branches:
        - master
        - v1.0
        url:
        state: stable
        type: independent
```

The file specifies the teams and the repositories in the organization.

### Teams
The key `teams` lists the teams:
- architects: a team with `admin` role in the GitHub organization.
- maintainers: a team with `maintain` role in the GitHub organization.
- developers: a team with `read` role in the GitHub organization.

These teams are assigned to all repositories.

### Repositories
For each repository, when the key is the name, the file defines the following keys:
- description: a description of the repository
- maintainers: the list of individual extra maintainers with `maintain` role
- branches: the branches to apply rules to

#### Settings
Common default settings are:
- has_issues: True
- has_wiki: False
- allow_merge_commit: False
- allow_rebase_merge: True
- allow_squash_merge: True
- default_branch: master

Each of those can be manually overridden by defining the same key in the repository.yaml. For example, `default_branch` can be `main` instead of `master`.
Each repository has 2 main rules setup:
1. it is not possible to push directly to the branches defined in `branches`
2. only maintainers can push tags

## Tech Stack
- Python 3.12
- Testing: pytest

## Code conventions
- We use `black` for formatting
- We use `isort` for sorting imports
- We use `uv` as package manager
- It should use type hints with linting
- Each function has a clear docstring

## Important Notes
- There is a clear architectural layer separation: the CLI commands calls methods
  in a business logic layer that are similar to the requirements, which then calls one
  or more GitHub API calls.
- All code should have a clear unit test
