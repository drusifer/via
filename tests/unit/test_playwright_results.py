"""Playwright JSON reporter validation and shared test inventory behavior."""

import json
import sqlite3

import pytest

from via.commands import playwright_results as pw
from via.db.store import DatabaseStore


@pytest.fixture
def project(tmp_path):
    spec = tmp_path / "tests" / "e2e" / "app.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("// playwright source\n")
    db = tmp_path / "index.db"
    with DatabaseStore(str(db), str(tmp_path)) as store:
        store.initialize_schema()
        yield tmp_path, spec, store


def _attempt(status, duration, retry=0, **fields):
    return {"status": status, "duration": duration, "retry": retry, **fields}


def _case(title, *attempts, expected="passed", outcome="expected", repeat=None):
    test = {
        "projectName": "chromium", "projectId": "chromium", "expectedStatus": expected,
        "status": outcome, "results": list(attempts),
    }
    if repeat is not None:
        test["repeatEachIndex"] = repeat
    return {"title": title, "file": "app.spec.ts", "line": 10, "column": 5, "tests": [test]}


def _artifact(project, cases, *, repeat_each=1, errors=None):
    root, spec, _ = project
    stats = dict(startTime="2026-12-21T22:00:00.000Z", duration=5000,
                 expected=0, unexpected=0, flaky=0, skipped=0)
    for case in cases:
        for test in case["tests"]:
            stats[test["status"]] += 1
    raw = {
        "config": {"rootDir": str(spec.parent), "projects": [
            {"id": "chromium", "name": "chromium", "repeatEach": repeat_each},
        ]},
        "suites": [{"title": "app.spec.ts", "file": "app.spec.ts", "suites": [
            {"title": "Query > shell", "file": "app.spec.ts", "specs": cases},
        ]}],
        "errors": errors or [],
        "stats": stats,
    }
    path = root / "playwright.json"
    path.write_text(json.dumps(raw))
    return path


def _rows(store, *, partial=False):
    return {row["details"]["title_path"][-1]: row
            for row in store.get_runner_test_runs("playwright", partial=partial)}


def test_native_outcomes_attempts_details_and_digest(project):
    _, _, store = project
    secret = "EXCLUDED_BROWSER_VALUE"
    raw_attempt = _attempt("passed", 300, 1, stdout=[{"text": secret}],
                           attachments=[{"body": secret}], errors=[{"message": secret}])
    path = _artifact(project, [
        _case("retried", _attempt("failed", 200), raw_attempt, outcome="flaky"),
        _case("known failure", _attempt("failed", 20), expected="failed"),
        _case("timed out", _attempt("timedOut", 3000), outcome="unexpected"),
        _case("unexpected pass", _attempt("passed", 40), expected="failed", outcome="unexpected"),
        _case("skipped", _attempt("skipped", 0), expected="skipped", outcome="skipped"),
    ])
    manifest = pw.import_playwright_results(store, path, scope="complete")
    assert manifest["status"] == "complete"
    rows = _rows(store)
    assert tuple(rows["retried"][key] for key in ("status", "duration_seconds")) == ("pass", 0.5)
    details = rows["retried"]["details"]
    assert details == {
        "project": "chromium", "spec_path": "tests/e2e/app.spec.ts",
        "title_path": ["Query > shell", "retried"], "repeat_index": 0,
        "outcome": "flaky", "expected_status": "passed", "final_status": "passed",
        "attempts": [{"retry": 0, "status": "failed", "duration_seconds": 0.2},
                     {"retry": 1, "status": "passed", "duration_seconds": 0.3}],
    }
    assert rows["known failure"]["status"] == "pass"
    assert rows["known failure"]["details"]["final_status"] == "failed"
    assert rows["timed out"]["details"]["final_status"] == "timedOut"
    assert rows["unexpected pass"]["status"] == rows["timed out"]["status"] == "fail"
    assert rows["skipped"]["status"] == "skip"
    assert secret not in json.dumps(rows)
    assert set(row["language"] for row in rows.values()) == {"javascript"}
    raw_attempt["stdout"] = [{"text": "different ignored output"}]
    assert pw.import_playwright_results(store, _artifact(project, [
        _case("retried", _attempt("failed", 200), raw_attempt, outcome="flaky"),
        _case("known failure", _attempt("failed", 20), expected="failed"),
        _case("timed out", _attempt("timedOut", 3000), outcome="unexpected"),
        _case("unexpected pass", _attempt("passed", 40), expected="failed", outcome="unexpected"),
        _case("skipped", _attempt("skipped", 0), expected="skipped", outcome="skipped"),
    ]), scope="complete")["digest"] == manifest["digest"]


def test_repeat_requires_authoritative_identity_and_keeps_partial_repeat_id(project):
    _, _, store = project
    repeated = _case("repeat", _attempt("passed", 110), repeat=1)
    repeated["tests"] += _case("repeat", _attempt("passed", 220), repeat=0)["tests"]
    complete = pw.import_playwright_results(store, _artifact(project, [repeated], repeat_each=2), scope="complete")
    assert complete["status"] == "complete"
    full = {row["details"]["repeat_index"]: row for row in store.get_runner_test_runs("playwright")}
    assert set(full) == {0, 1}
    assert full[0]["test_id"] != full[1]["test_id"]
    ambiguous = _case("repeat", _attempt("passed", 110))
    assert pw.import_playwright_results(
        store, _artifact(project, [ambiguous], repeat_each=2), scope="partial", selection="shard 2/2",
    )["status"] == "rejected"
    assert store.get_runner_capture("playwright")["published"] == complete
    assert pw.import_playwright_results(
        store, _artifact(project, [_case("repeat", _attempt("passed", 50), repeat=1)], repeat_each=2),
        scope="partial", selection="shard 2/2",
    )["status"] == "partial"
    assert _rows(store, partial=True)["repeat"]["test_id"] == full[1]["test_id"]


@pytest.mark.parametrize("bad_path", ["../outside.spec.ts", "/outside.spec.ts", "C:/outside.spec.ts", "link.spec.ts"])
def test_unsafe_path_rejects_bundle_without_replacing_published_rows(project, tmp_path, bad_path):
    _, spec, store = project
    path = _artifact(project, [_case("published", _attempt("passed", 100))])
    published = pw.import_playwright_results(store, path, scope="complete")
    outside = tmp_path.parent / f"{tmp_path.name}-outside.spec.ts"
    if bad_path == "link.spec.ts":
        outside.write_text("// external")
        (spec.parent / bad_path).symlink_to(outside)
    case = _case("invalid", _attempt("passed", 100))
    case["file"] = bad_path
    result = pw.import_playwright_results(store, _artifact(project, [case]), scope="complete")
    assert result["status"] == "rejected"
    assert store.get_runner_capture("playwright")["published"] == published
    assert set(_rows(store)) == {"published"}


def test_complete_partial_and_rejected_capture_preserve_typed_links_and_other_runner(project):
    _, spec, store = project
    initial = _artifact(project, [_case("kept", _attempt("passed", 200)), _case("removed", _attempt("passed", 100))])
    first = pw.import_playwright_results(store, initial, scope="complete")
    kept = _rows(store)["kept"]
    symbol = store.get_symbol_id(kept["test_id"], "test", "<test>", None)
    src = store.insert_symbol("control", "function", str(spec), 1, "control", language="javascript")
    vitest = store.insert_symbol("v", "test", "<test>", 0, "v", language="javascript")
    store.upsert_test_run("v", "pass", 0.1, "t", language="javascript")
    measured = store.insert_relationship(src, symbol, "covered-by")
    typed = store.insert_relationship(src, symbol, "asserted-by")
    other = store.insert_relationship(src, vitest, "covered-by")

    interrupted = _artifact(project, [_case("kept", _attempt("interrupted", 100), outcome="skipped")])
    partial = pw.import_playwright_results(store, interrupted, scope="partial", selection="interrupted")
    assert (partial["status"], partial["selection"]) == ("partial", "interrupted")
    assert _rows(store)["kept"] == kept
    assert _rows(store, partial=True)["kept"]["details"]["final_status"] == "interrupted"
    assert store.get_runner_capture("playwright")["published"] == first
    assert {row[0] for row in store.conn.execute("SELECT id FROM symbol_references")} == {measured, typed, other}

    missing = _artifact(project, [_case("kept", _attempt(
        "failed", 50, error={"message": "browserType.launch: Executable doesn't exist at /secret/driver"},
    ), outcome="unexpected")])
    result = pw.import_playwright_results(store, missing, scope="complete")
    assert (result["status"], result["reason"]) == ("rejected", "browser-unavailable")
    assert "secret" not in json.dumps(store.get_runner_capture("playwright"))
    assert _rows(store)["kept"] == kept

    out = pw.import_playwright_results(
        store, _artifact(project, [_case("kept", _attempt("failed", 140), outcome="unexpected")]),
        scope="complete",
    )
    assert out["status"] == "complete" and out["digest"] != first["digest"]
    assert set(_rows(store)) == {"kept"}
    assert _rows(store)["kept"]["status"] == "fail"
    assert _rows(store)["kept"]["test_id"] == kept["test_id"]
    assert store.get_symbol_id(kept["test_id"], "test", "<test>", None) == symbol
    assert not _rows(store, partial=True)
    assert {row[0] for row in store.conn.execute("SELECT id FROM symbol_references")} == {typed, other}
    assert store.get_test_run("v")["status"] == "pass"


def test_malformed_or_setup_failure_bundles_leave_results_intact(project):
    _, _, store = project
    path = _artifact(project, [_case("published", _attempt("passed", 100))])
    published = pw.import_playwright_results(store, path, scope="complete")
    for case, reason in (
        (_case("bad duration", _attempt("passed", -1)), "invalid-attempt"),
        (_case("bad retries", _attempt("passed", 10, 1)), "invalid-attempt"),
        (_case("bad outcome", _attempt("failed", 10)), "inconsistent-outcome"),
        (_case("incomplete", _attempt("interrupted", 10), outcome="skipped"), "incomplete-run"),
    ):
        result = pw.import_playwright_results(store, _artifact(project, [case]), scope="complete")
        assert (result["status"], result["reason"]) == ("rejected", reason)
    result = pw.import_playwright_results(
        store, _artifact(project, [], errors=[{"message": "server setup failure with a secret"}]),
        scope="complete",
    )
    assert (result["status"], result["reason"]) == ("rejected", "runner-error")
    server = pw.import_playwright_results(
        store, _artifact(project, [], errors=[{"message": "Timed out waiting 20000ms from config.webServer."}]),
        scope="complete",
    )
    assert (server["status"], server["reason"]) == ("rejected", "server-setup")
    assert store.get_runner_capture("playwright")["published"] == published
    assert set(_rows(store)) == {"published"}
    assert "secret" not in json.dumps(store.get_runner_capture("playwright"))


def test_complete_rejects_declared_shard_and_partial_keeps_sparse_new_ids(project):
    _, _, store = project
    path = _artifact(project, [_case("published", _attempt("passed", 100))])
    published = pw.import_playwright_results(store, path, scope="complete")
    path = _artifact(project, [_case("new case", _attempt("passed", 300))])
    doc = json.loads(path.read_text())
    doc["config"]["shard"] = {"current": 1, "total": 2}
    path.write_text(json.dumps(doc))
    rejected = pw.import_playwright_results(store, path, scope="complete")
    assert rejected["reason"] == "incomplete-run"
    partial = pw.import_playwright_results(store, path, scope="partial", selection="shard 1/2")
    assert (partial["status"], partial["tests"]) == ("partial", 1)
    assert store.get_runner_capture("playwright")["published"] == published
    assert set(_rows(store)) == {"published"}
    extra = _rows(store, partial=True)["new case"]["test_id"]
    assert store.get_symbol_id(extra, "test", "<test>", None) is not None
    assert store.get_test_run(extra) is None


def test_failure_after_writes_rolls_back_results_edges_and_capture(project, monkeypatch):
    _, spec, store = project
    path = _artifact(project, [_case("published", _attempt("passed", 100))])
    pw.import_playwright_results(store, path, scope="complete")
    published = _rows(store)["published"]
    published_symbol = store.get_symbol_id(published["test_id"], "test", "<test>", None)
    src = store.insert_symbol("control", "function", str(spec), 1, "control", language="javascript")
    edge = store.insert_relationship(src, published_symbol, "covered-by")
    manifest = store.get_runner_capture("playwright")
    original = store.upsert_test_run

    def fail_after_write(*args, **kwargs):
        assert original(*args, **kwargs)
        raise sqlite3.OperationalError("simulated write failure")

    monkeypatch.setattr(store, "upsert_test_run", fail_after_write)
    path = _artifact(project, [_case("new", _attempt("passed", 300))])
    with pytest.raises(sqlite3.OperationalError, match="simulated write failure"):
        pw.import_playwright_results(store, path, scope="complete")
    assert store.get_runner_capture("playwright") == manifest
    assert _rows(store) == {"published": published}
    assert store.count_test_symbols(runner="playwright") == 1
    assert store.conn.execute("SELECT id FROM symbol_references").fetchone()[0] == edge


def test_latest_partial_prunes_only_unreferenced_superseded_identities(project):
    _, spec, store = project
    pw.import_playwright_results(
        store, _artifact(project, [_case("published", _attempt("passed", 100))]), scope="complete",
    )
    old = [_case(title, _attempt("passed", 200)) for title in ("disposable", "with evidence", "retained")]
    pw.import_playwright_results(
        store, _artifact(project, old), scope="partial", selection="first filter",
    )

    def symbol(row):
        return store.get_symbol_id(row["test_id"], "test", "<test>", None)

    previous = _rows(store, partial=True)
    retained = symbol(previous["retained"])
    source = store.insert_symbol("control", "function", str(spec), 1, "control", language="javascript")
    inbound = store.insert_relationship(source, symbol(previous["with evidence"]), "asserted-by")
    pw.import_playwright_results(
        store, _artifact(project, [_case("next", _attempt("passed", 200)), old[-1]]),
        scope="partial", selection="second filter",
    )
    assert set(_rows(store, partial=True)) == {"next", "retained"}
    assert symbol(previous["disposable"]) is None
    assert symbol(previous["with evidence"]) is not None
    assert symbol(_rows(store, partial=True)["retained"]) == retained
    assert store.conn.execute("SELECT id FROM symbol_references").fetchone()[0] == inbound
    assert set(_rows(store)) == {"published"}
