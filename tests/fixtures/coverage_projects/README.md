# Coverage fixture projects (Sprint 29 Task 2.0, R6)

Small, self-contained projects the real-Vitest tests (`test_js_capture.py`, `test_js_capture_to_import.py`)
run the capture harness against. Each is copied into `tmp_path` before use; the committed tree is never run
in place.

| Project | Shape | Designed outcome |
|---|---|---|
| `js_only` | Vitest, `src/*.ts` + `.tsx`, tests in `tests/` | 11 tests: 9 pass, 1 **fail**, 1 **skip**; duplicate title `works` x2 (the `#n` rule), `it.each` in `.ts` and `.tsx`, nested `describe` |
| `mixed` | Python package `calc/` + `tests/` at the root, Vitest project in `web/` (same content as `js_only`) | vitest has 1 fail + 1 skip |

## Using them

```python
def test_x(coverage_project):                      # fixture in tests/conftest.py
    proj = coverage_project("js_only", link_node_modules=True)
```

Or `tests.coverage_projects.copy_project(name, dest, link_node_modules=False)`.

* **vitest resolution**: `link_node_modules=True` creates a `node_modules` symlink to the repo's
  own `<repo>/node_modules` *inside the tmp copy* (never committed). For `mixed` call
  `link_vitest_modules(proj / "web")`. The repo's vitest binary is
  `tests.coverage_projects.VITEST_BIN`; `run_vitest(dir, ...)` runs it directly (no `npx`).
  `NODE_AVAILABLE` is the `skipif` flag.
* **JSX**: the `.tsx` files use a local `h()` factory with the classic JSX runtime
  (`oxc.jsx` in `vitest.config.ts`), so no React dependency is needed.
* **Runtime ceiling**: each fixture's full run must finish in under 30 s (asserted in
  `tests/unit/test_coverage_fixtures.py`).
* The repo's own pytest ignores this directory (`norecursedirs` in `pyproject.toml`).
