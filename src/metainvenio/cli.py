"""CLI module for metainvenio."""

from typing import Optional

import click


@click.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, readable=True),
    required=True,
    help="Path to the repositories.yaml configuration file",
)
@click.option(
    "--run",
    is_flag=True,
    default=False,
    help="Actually execute changes (default is dry-run mode)",
)
@click.option(
    "--token",
    "-t",
    type=str,
    help="GitHub token (will be prompted if not provided)",
)
def sync(config: str, run: bool, token: Optional[str]) -> None:
    """Synchronize GitHub organization teams and repositories based on configuration file.
    
    By default runs in dry-run mode. Use --run to actually apply changes.
    
    GitHub token can be provided via --token or will be prompted.
    To generate a token, go to: https://github.com/settings/tokens
    Required scopes: repo, admin:org
    """
    pass


def main() -> None:
    """Main entry point for the CLI."""
    sync()


if __name__ == "__main__":
    main()