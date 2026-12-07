# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Tell what is happening during long operations."""

import shutil
import sys
import time
from collections.abc import Callable

# Called before each step with: what is happening, steps done, total steps.
# The last call has all the steps done.
Progress = Callable[[str, int, int], None]


def silent(message: str, done: int, total: int) -> None:
    """Show nothing."""


class TerminalProgress:
    """Show a line that updates itself, with an estimate of the time left.

    It uses the standard error, to stay out of the output that is saved or piped.
    When that is not a terminal, such as in a log file, it prints a line every now and then.
    """

    EVERY = 25

    def __init__(self) -> None:
        """Start measuring the time."""
        self._start = time.monotonic()

    def __call__(self, message: str, done: int, total: int) -> None:
        """Show the progress."""
        if done == 0:
            self._start = time.monotonic()
        text = f"[{done}/{total}] {message}"
        if not sys.stderr.isatty():
            if done % self.EVERY == 0 or done == total:
                print(text, file=sys.stderr, flush=True)
            return
        if done == total:
            text = ""  # leave a clean line for the result
        elif done:
            left = (time.monotonic() - self._start) / done * (total - done)
            text += f" ({format_time(left)} left)"
        width = shutil.get_terminal_size().columns - 1
        # Back to the start of the line, and clear it.
        print(f"\r\033[K{text[:width]}", end="", file=sys.stderr, flush=True)


def format_time(seconds: float) -> str:
    """Return a short duration, such as "2m 05s"."""
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes}m {rest:02}s" if minutes else f"{rest}s"
