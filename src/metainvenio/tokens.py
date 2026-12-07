# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Read the GitHub tokens saved by the user, outside of the project."""

from pathlib import Path

import yaml


class TokensError(Exception):
    """The file with the tokens cannot be used. Never shows its content."""


def tokens_path() -> Path:
    """Return where the tokens are saved."""
    return Path.home() / ".config" / "metainvenio" / "tokens.yaml"


def load_token(org: str, access: str) -> str | None:
    """Return a saved token, if any.

    There is no fallback from one access to the other: the write token is used only
    when asking for it.

    Args:
        org: GitHub organization name.
        access: ``read`` or ``write``.
    """
    path = tokens_path()
    if not path.exists():
        return None
    if path.stat().st_mode & 0o077:
        raise TokensError(f"Other users can read the tokens. Run: chmod 600 {path}")
    try:
        data = yaml.safe_load(path.read_text("utf-8")) or {}
        token = (data.get(org) or {}).get(access)
    except (yaml.YAMLError, AttributeError):
        # Without the original error, which can quote a token.
        raise TokensError(f"{path} is not valid: see the README") from None
    if token is not None and not isinstance(token, str):
        raise TokensError(f"{path}: the {access} token of {org} is not valid")
    return token or None
