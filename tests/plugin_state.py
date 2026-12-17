"""Swap the pytest plugin's run history for the body of a test, never across its own `call` report."""

from contextlib import contextmanager

from via import pytest_plugin


@contextmanager
def swapped_test_runs(initial=None):
    """Yield a fresh ``via.pytest_plugin._TEST_RUNS`` and restore the real one before the test body returns.

    ``monkeypatch.setattr(pytest_plugin, "_TEST_RUNS", ...)`` is undone only in fixture teardown, i.e. AFTER pytest has
    logged this test's ``call`` report. When `via coverage run` records the suite, that report then lands in the
    replacement dict and the real one keeps only the ``setup`` entry (status ``None``), which `pytest_sessionfinish`
    writes as ``error`` for a test that passed. Restoring inside the body keeps the report where it belongs.
    """
    real = pytest_plugin._TEST_RUNS
    state = dict(initial or {})
    pytest_plugin._TEST_RUNS = state
    try:
        yield state
    finally:
        pytest_plugin._TEST_RUNS = real
