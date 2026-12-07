# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Run several reads at the same time."""

from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor

# GitHub allows 900 reads per minute: with more workers it would slow them down.
WORKERS = 5


def parallel_map[T, R](function: Callable[[T], R], items: Iterable[T]) -> Iterator[R]:
    """Yield the result for each item, in the order of the items.

    Only for reads: GitHub asks to make changes one at a time.
    """
    executor = ThreadPoolExecutor(WORKERS)
    try:
        yield from executor.map(function, items)
    finally:
        # After an error or Ctrl+C, do not go on with the remaining items.
        executor.shutdown(cancel_futures=True)
