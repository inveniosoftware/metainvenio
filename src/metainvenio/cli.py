"""CLI module for metainvenio."""

import logging
from http.client import HTTPConnection

import click
from metainvenio.sync import Synchronizer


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
    "--debug",
    is_flag=True,
    default=False,
    help="Enable debug logging to see HTTP requests and responses",
)
def sync(config: str, run: bool, debug: bool) -> None:
    """Synchronize GitHub organization teams and repositories based on configuration file.
    
    By default runs in dry-run mode. Use --run to actually apply changes.
    
    You will be prompted for a GitHub token.
    To generate a token, go to: https://github.com/settings/tokens
    Required scopes: repo, admin:org
    """
    # Enable debug logging if requested
    if debug:
        enable_debug_logging()
        click.echo("🐛 Debug logging enabled - HTTP requests and responses will be shown")
    
    # Get GitHub token
    token = click.prompt("GitHub token", type=str)
    
    try:
        # Initialize synchronizer
        dry_run = not run
        synchronizer = Synchronizer(config, token, dry_run)
        
        if dry_run:
            click.echo("🔍 Running in DRY-RUN mode - no changes will be made")
        else:
            click.echo("⚡ Running in EXECUTE mode - changes will be applied")
        
        if debug:
            click.echo("📡 GitHub API calls will be logged below:")
            click.echo("-" * 50)
        
        # Run synchronization
        synchronizer.sync_all()
        
        if dry_run:
            click.echo("✅ Dry-run completed - use --run to apply changes")
        else:
            click.echo("✅ Synchronization completed successfully")
            
    except Exception as e:
        click.echo(f"❌ Error: {e}", err=True)
        raise click.Abort()


def enable_debug_logging() -> None:
    """Enable comprehensive debug logging for HTTP requests and responses."""
    # Enable HTTP connection debug logging for detailed request/response info
    HTTPConnection.debuglevel = 1
    
    # Configure root logging with clean format
    logging.basicConfig(
        level=logging.DEBUG,
        format='🔍 %(name)s: %(message)s'
    )
    
    # Configure urllib3 logging to show connection details
    urllib3_logger = logging.getLogger("urllib3.connectionpool")
    urllib3_logger.setLevel(logging.DEBUG)
    urllib3_logger.propagate = True
    
    # Configure requests logging
    requests_logger = logging.getLogger("requests.packages.urllib3")
    requests_logger.setLevel(logging.DEBUG)
    requests_logger.propagate = True



def main() -> None:
    """Main entry point for the CLI."""
    sync()


if __name__ == "__main__":
    main()