# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Tests for the parallel reads."""

import threading

import pytest

from metainvenio.parallel import WORKERS, parallel_map


def test_runs_at_the_same_time_and_keeps_the_order() -> None:
    """It would fail with a timeout if the items were processed one by one."""
    barrier = threading.Barrier(WORKERS, timeout=10)

    def wait(item: int) -> int:
        """Wait for the other workers."""
        barrier.wait()
        return item * 2

    assert list(parallel_map(wait, range(WORKERS))) == [0, 2, 4, 6, 8]


def test_an_error_stops_the_remaining_items() -> None:
    """The error is raised without going through everything."""
    started = []
    release = threading.Event()

    def work(item: int) -> None:
        """Fail with the first item, and keep the other workers busy."""
        started.append(item)
        if item == 0:
            raise RuntimeError("failed")
        release.wait(0.2)

    with pytest.raises(RuntimeError, match="failed"):
        list(parallel_map(work, range(1000)))
    assert len(started) < 100
