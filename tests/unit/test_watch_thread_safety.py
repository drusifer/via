"""
Diagnose: does WatchService._execute fail due to check_same_thread?

TLDR:
    Regression test confirming that WatchService._reindex_file works correctly when
    invoked from a threading.Timer thread (which is how debounce fires). Verifies the
    SQLite connection does not raise a check_same_thread error and that symbol updates
    (Before -> After) are committed and queryable after the timer thread completes.

"""
import os
import tempfile
import threading
import time
from pathlib import Path

import pytest

from via.db.store import DatabaseStore
from via.parsers.python_parser import PythonParser
from via.parsers.registry import ParserRegistry
from via.services.indexing import IndexingService
from via.services.watch import WatchService


@pytest.fixture
def env(tmp_path):
    db_path = str(tmp_path / ".via" / "index.db")
    os.makedirs(str(tmp_path / ".via"))
    store = DatabaseStore(db_path, str(tmp_path))
    store.connect()
    store.initialize_schema()
    registry = ParserRegistry()
    registry.register(PythonParser())
    svc = IndexingService(store, registry)
    yield tmp_path, store, svc
    store.close()


def test_reindex_from_timer_thread_succeeds(env):
    """_reindex_file must work when called from a threading.Timer thread."""
    tmp_path, store, indexing_service = env
    py_file = tmp_path / "mod.py"
    py_file.write_text("class Before: pass\n")

    watch = WatchService(
        indexing_service=indexing_service,
        db_store=store,
        root_dir=str(tmp_path),
        debounce_seconds=0.05,
    )

    # Initial index via normal path (main thread, has transaction)
    indexing_service.index(str(tmp_path))

    # Simulate a timer-thread call — exactly what WatchService._execute does
    py_file.write_text("class After: pass\n")
    errors = []

    def run_in_thread():
        try:
            watch._reindex_file(str(py_file))
        except Exception as e:
            errors.append(e)

    t = threading.Timer(0.01, run_in_thread)
    t.start()
    t.join(timeout=5)

    assert not errors, f"_reindex_file raised in timer thread: {errors}"

    from via.core.types import MatchOp, SymbolType
    after = list(store.match(SymbolType.CLASS, MatchOp.GLOB, "After"))
    before = list(store.match(SymbolType.CLASS, MatchOp.GLOB, "Before"))

    assert len(after) >= 1, "After should be in DB — threading bug if 0"
    assert len(before) == 0, "Before should be replaced"


def test_debounce_timers_firing_together_do_not_share_a_transaction(env, caplog):
    """Timers for different files can fire in the same instant; their re-indexes must be serialised.

    Regression: 'cannot start a transaction within a transaction' dropped one file's symbols
    (seen as a ~1 in 5 flake of the live-watcher UAT).
    """
    from via.core.types import MatchOp, SymbolType

    tmp_path, store, indexing_service = env
    watch = WatchService(indexing_service, store, str(tmp_path), debounce_seconds=0.05)
    files = []
    for i in range(24):
        path = tmp_path / f"m{i}.py"
        path.write_text(f"class C{i}: pass\n")
        files.append(path)
    start = threading.Barrier(len(files))

    def fire(path):
        start.wait()
        watch._execute(str(path), "modified")

    with caplog.at_level("ERROR"):
        threads = [threading.Thread(target=fire, args=(p,)) for p in files]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

    assert [r.getMessage() for r in caplog.records if r.levelname == "ERROR"] == []
    for i in range(len(files)):
        assert len(list(store.match(SymbolType.CLASS, MatchOp.GLOB, f"C{i}"))) == 1
