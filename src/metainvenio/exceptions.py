"""Custom exceptions for metainvenio."""


class DryRunSkipped(Exception):
    """Exception raised when a write operation is skipped in dry-run mode.

    This allows the calling code to handle dry-run operations gracefully
    without needing to check dry_run flags everywhere.
    """

    def __init__(self, operation: str, endpoint: str, payload: dict = None):
        """Initialize DryRunSkipped exception.

        Args:
            operation: HTTP method (POST, PUT, PATCH, DELETE)
            endpoint: API endpoint that would have been called
            payload: Request payload that would have been sent
        """
        self.operation = operation
        self.endpoint = endpoint
        self.payload = payload

        message = f"Dry-run: {operation} {endpoint} skipped"
        if payload:
            message += f" (payload: {len(str(payload))} chars)"

        super().__init__(message)
