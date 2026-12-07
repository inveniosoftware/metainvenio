# SPDX-FileCopyrightText: 2025-2026 CERN.
# SPDX-License-Identifier: MIT

"""Command line interface."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import click

from metainvenio.config import ConfigError, load_config
from metainvenio.github_client import GitHubError
from metainvenio.progress import TerminalProgress
from metainvenio.report import render_diff, render_report
from metainvenio.sync import Synchronizer
from metainvenio.tokens import TokensError, load_token

NEEDS_ATTENTION = 3


def _find_token(
    context: click.Context, parameter: click.Parameter, value: str | None
) -> str:
    """Return the given token, or the saved one, or ask for it.

    The write token is used only with ``--run``.
    """
    if value:
        return value
    access = "write" if context.params.get("run") else "read"
    try:
        org = load_config(context.params["config"]).org
        token = load_token(org, access)
    except (ConfigError, TokensError) as e:
        raise click.ClickException(str(e)) from e
    if token:
        click.echo(f"Using the saved {access} token of {org}", err=True)
        return token
    prompt = f"GitHub {access} token of {org}"
    return str(click.prompt(prompt, hide_input=True, err=True))


def common_options(command: Callable[..., Any]) -> Callable[..., Any]:
    """Add the options shared by all the commands."""
    for option in (
        click.option(
            "--debug", is_flag=True, help="Log the requests sent to GitHub, no secrets."
        ),
        click.option(
            "--token",
            envvar="METAINVENIO_TOKEN",
            callback=_find_token,
            help="GitHub token. Prefer the file with the tokens, see the README.",
        ),
        click.option(
            "--config",
            "-c",
            type=click.Path(exists=True, dir_okay=False, path_type=Path),
            required=True,
            help="Configuration file, such as orgs/<name>/repositories.yaml.",
        ),
    ):
        command = option(command)
    return command


@click.group()
def main() -> None:
    """Apply the same configuration to all the repositories of an organization.

    The README explains how to create the GitHub tokens:

    \b
    - read-only, for `monitor` and `sync`
    - with write permissions, for `sync --run`
    """


@main.command()
@common_options
def monitor(config: Path, token: str, debug: bool) -> None:
    """Record what changed on GitHub. Never changes GitHub.

    Updates state.json, CHANGELOG.md and REPORT.md next to the configuration.
    Exits with 3 when the report needs attention.
    """
    synchronizer = _synchronizer(config, token, debug)
    try:
        result = synchronizer.monitor()
    except GitHubError as e:
        raise click.ClickException(str(e)) from e
    for line in result.changes:
        click.echo(line)
    if result.needs_attention:
        click.echo("REPORT.md needs attention.")
        raise click.exceptions.Exit(NEEDS_ATTENTION)
    click.echo("Everything follows the rules.")


@main.command()
@common_options
@click.option("--run", is_flag=True, help="Apply the changes, after confirmation.")
@click.option(
    "--repo", "repos", multiple=True, help="Only this repository. Can be repeated."
)
def sync(
    config: Path,
    token: str,
    debug: bool,
    run: bool,
    repos: tuple[str, ...],
) -> None:
    """Show what does not follow the rules, and fix it with --run.

    Without --run nothing is changed on GitHub, or in the state and changelog.
    """
    synchronizer = _synchronizer(config, token, debug)
    try:
        plan = synchronizer.plan(repos)
        click.echo(
            render_report(
                synchronizer.config.org, plan.findings, plan.observation.errors
            )
        )
        if not plan.fixes:
            click.echo("Nothing to apply.")
            if run:
                # Store what the read-only token of the monitoring cannot see.
                synchronizer.apply(plan, repos)
            return

        click.echo("Changes:\n")
        for line in render_diff(plan.findings).splitlines():
            color = {"- ": "red", "+ ": "green"}.get(line[:2])
            click.secho(line, fg=color, bold=color is None)

        if not run:
            click.echo("\nDry run: nothing was changed. Use --run to apply.")
            return
        click.confirm(
            f"\nApply these {len(plan.fixes)} changes to {synchronizer.config.org}?",
            abort=True,
        )
        click.echo(
            "Applying, then reading again to write the changelog. Do not stop it.",
            err=True,
        )
        errors = synchronizer.apply(plan, repos)
    except (GitHubError, ValueError) as e:
        raise click.ClickException(str(e)) from e

    for error in errors:
        click.secho(error, fg="red", err=True)
    if errors:
        raise click.ClickException(f"{len(errors)} changes failed.")
    click.echo("Done. The changes are in CHANGELOG.md.")


@main.command()
@common_options
def discover(config: Path, token: str, debug: bool) -> None:
    """List the repositories missing in the configuration, ready to be pasted."""
    synchronizer = _synchronizer(config, token, debug)
    try:
        for name in synchronizer.discover():
            click.echo(f"  {name}: {{}}")
    except GitHubError as e:
        raise click.ClickException(str(e)) from e


@main.command("check-2fa")
@common_options
def check_2fa(config: Path, token: str, debug: bool) -> None:
    """List owners, admins and maintainers without secure 2FA.

    Needs the token of an organization owner. The result is only printed: do not
    publish it. Exits with 3 when somebody is listed.
    """
    synchronizer = _synchronizer(config, token, debug)
    try:
        accounts = synchronizer.check_2fa()
    except GitHubError as e:
        raise click.ClickException(f"The check is not complete. {e}") from e
    if not accounts:
        click.echo("All owners, admins and maintainers have secure 2FA.")
        return
    for account in accounts:
        click.secho(f"{account.login}: {account.problem}", bold=True)
        for power in account.powers:
            click.echo(f"  {power}")
    raise click.exceptions.Exit(NEEDS_ATTENTION)


def _synchronizer(config: Path, token: str, debug: bool) -> Synchronizer:
    """Create the synchronizer, reporting an invalid configuration."""
    if debug:
        logging.basicConfig(format="%(name)s: %(message)s")
        logging.getLogger("metainvenio").setLevel(logging.DEBUG)
    try:
        return Synchronizer(config, token, progress=TerminalProgress())
    except (ConfigError, ValueError) as e:
        raise click.ClickException(str(e)) from e


if __name__ == "__main__":
    main()
