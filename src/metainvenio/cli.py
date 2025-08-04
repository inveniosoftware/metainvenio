"""CLI module for metainvenio."""

import logging
from http.client import HTTPConnection

import click
import github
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
    "--token",
    "-t",
    type=str,
    required=True,
    help="GitHub token (short-lived tokens are recommended)",
)
@click.option(
    "--debug",
    is_flag=True,
    default=False,
    help="Enable debug logging to see HTTP requests and responses",
)
def sync(config: str, run: bool, token: str, debug: bool) -> None:
    """Synchronize GitHub organization teams and repositories based on configuration file.
    
    By default runs in dry-run mode. Use --run to actually apply changes.
    
    GitHub token is required via --token.
    To generate a token, go to: https://github.com/settings/tokens
    Required scopes: repo, admin:org
    """
    # Enable debug logging if requested
    if debug:
        enable_debug_logging()
        click.echo("🐛 Debug logging enabled - HTTP requests and responses will be shown")
    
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
    # Enable PyGithub's built-in debug logging
    github.enable_console_debug_logging()
    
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
    
    # Configure PyGithub specific logging
    github_logger = logging.getLogger("github")
    github_logger.setLevel(logging.DEBUG)
    github_logger.propagate = True
    
    # Add custom formatter for GitHub requests
    _setup_github_request_logging()


def _setup_github_request_logging() -> None:
    """Set up custom logging for GitHub API requests to show clean output."""
    def custom_log_function(verb: str, url: str, request_headers: dict, 
                          input_data: str, status: int, response_headers: dict, 
                          output: str) -> None:
        """Custom log function to show clean GitHub API request info."""
        # Extract useful information
        method = verb.upper()
        endpoint = url.replace('https://api.github.com', '')
        
        # Format the log message
        if status >= 200 and status < 300:
            status_icon = "✅"
        elif status >= 400:
            status_icon = "❌"
        else:
            status_icon = "ℹ️"
        
        print(f"📡 {status_icon} {method} {endpoint} → {status}")
        
        # Show request body for POST/PUT/PATCH
        if input_data and method in ['POST', 'PUT', 'PATCH']:
            print(f"   📤 Request: {input_data[:200]}{'...' if len(input_data) > 200 else ''}")
        
        # Show response for errors
        if status >= 400 and output:
            print(f"   📥 Response: {output[:200]}{'...' if len(output) > 200 else ''}")
    
    # Note: This would need to be applied to the GitHub client instance
    # We'll add a method to apply this to the synchronizer
    import sys
    setattr(sys.modules[__name__], '_custom_github_log', custom_log_function)


def main() -> None:
    """Main entry point for the CLI."""
    sync()


if __name__ == "__main__":
    main()