"""JavaScript source-root resolution (Task 2.2a; C19-C25, ADR-29-10)."""

import json
import os
import sqlite3
import time

import pytest

from tests.coverage_projects import copy_project
from via.commands import source_roots
from via.commands.source_roots import (
    INDEX_ROW_LIMIT,
    JS_FALLBACK_NOTE,
    InvalidSourceRoot,
    discover_js_roots_ex,
    is_js_auto_excluded,
    is_js_source_file,
    parse_include_patterns,
    path_matches_include,
    resolve_js_roots,
    strip_jsonc,
    tsconfig_roots,
    validate_source_root,
)


def _index(root, paths):
    (root / ".via").mkdir(exist_ok=True)
    conn = sqlite3.connect(root / ".via" / "index.db")
    conn.execute("CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL)")
    conn.executemany("INSERT OR IGNORE INTO files (path) VALUES (?)", [(p,) for p in paths])
    conn.commit()
    conn.close()


def _dirs(root, *names):
    for name in names:
        (root / name).mkdir(parents=True, exist_ok=True)


@pytest.fixture
def project(tmp_path):
    _dirs(tmp_path, "src/ui", "src/lib", "web/static", "tests", "dist")
    return tmp_path


# --- validate_source_root for JS --------------------------------------------------------------

def test_js_roots_are_directories_only(project):
    (project / "mod.py").write_text("x = 1\n")
    (project / "file.js").write_text("x\n")

    assert validate_source_root("src", str(project), language="javascript") == "src"
    for value in ("mod", "file.js", "src.ui", "nope"):
        with pytest.raises(InvalidSourceRoot):
            validate_source_root(value, str(project), language="javascript")


@pytest.mark.parametrize("value", ["../x", "/etc", "a,b", "-evil", "a b", "x=y", "C:/x", "src/..", "node_modules", "a\x1b[0m"])
def test_hostile_js_roots_are_rejected(project, value):
    with pytest.raises(InvalidSourceRoot):
        validate_source_root(value, str(project), language="javascript")


def test_symlink_out_js_root_is_rejected(project, tmp_path_factory):
    os.symlink(tmp_path_factory.mktemp("outside"), project / "escape")

    with pytest.raises(InvalidSourceRoot):
        validate_source_root("escape", str(project), language="javascript")


def test_dot_is_the_whole_project_form_only_when_allowed(project):
    assert validate_source_root(".", str(project), allow_whole_project=True, language="javascript") == "."
    with pytest.raises(InvalidSourceRoot):
        validate_source_root(".", str(project), language="javascript")


# --- index discovery ---------------------------------------------------------------------------

@pytest.mark.parametrize("path,expected", [
    ("src/app.js", True), ("src/app.tsx", True), ("src/app.ts", True), ("src/app.mjs", True),
    ("src/app.test.js", False), ("src/app.spec.ts", False), ("tests/app.js", False), ("src/__tests__/a.js", False),
    ("vitest.config.ts", False), ("src/x.config.js", False), ("src/types.d.ts", False), ("src/a.min.js", False),
    ("node_modules/x/index.js", False), ("dist/a.js", False), ("build/a.js", False), (".hidden/a.js", False),
    ("coverage/lcov/a.js", False), ("src/readme.md", False), ("e2e/a.js", False),
    # Sprint 30 (ADR-30-2): agent folders, the Vitest harness and test/coverage output folders are not source.
    ("agents/trin/shots/a.js", False), ("agents/tools/x.mjs", False), ("src/agents/planner.js", True),
    (".agents/x.js", False), (".claude/x.js", False), (".codex/x.js", False), (".continue/x.js", False),
    (".cursor/x.js", False), (".gemini/x.js", False),
    ("via/data/js/via_vitest_setup.mjs", False), ("via/data/js/vitest.via.config.mjs", False),
    ("vendored/pkg/via_vitest_setup.mjs", False), ("scripts/security-scan-js.mjs", True),
    ("htmlcov/c.js", False), ("playwright-report/a.js", False), ("test-results/a.js", False),
    ("storybook-static/a.js", False), ("src/htmlcov/a.js", False),
])
def test_production_file_classification(path, expected):
    assert is_js_source_file(path) is expected


@pytest.mark.parametrize("path,excluded", [
    ("agents/trin/shots/a.js", True), ("agents/tools/x.mjs", True), ("src/agents/planner.js", False),
    ("agents.js", False), (".agents/x.js", True), (".windsurf/x.js", True), (".kiro/x.js", True),
    ("via/data/js/via_vitest_setup.mjs", True), ("a/b/vitest.via.config.mjs", True),
    ("scripts/security-scan-js.mjs", False), ("src/app.js", False), ("tests/a.js", True), ("src/build/y.js", True),
    ("htmlcov/c.js", True), ("playwright-report/a.js", True), ("test-results/a.js", True),
    ("storybook-static/a.js", True), ("src/.hidden/a.js", True),
])
def test_the_auto_exclusion_predicate(path, excluded):
    assert is_js_auto_excluded(path) is excluded


def test_discovery_uses_the_shared_auto_exclusion_predicate(monkeypatch):
    seen = []
    monkeypatch.setattr(source_roots, "is_js_auto_excluded", lambda path: seen.append(path) or True)

    assert is_js_source_file("src/app.js") is False
    assert seen == ["src/app.js"]


def test_discovery_finds_outermost_source_dirs(project):
    _index(project, [
        "src/ui/a.js", "src/ui/deep/b.ts", "src/lib/c.tsx", "web/static/d.js", "tests/e.test.js",
        "vitest.config.js", "dist/f.js", "node_modules/x/g.js", "README.md",
    ])

    result = discover_js_roots_ex(str(project))

    assert result.roots == ["src/lib", "src/ui", "web/static"]
    assert result.dropped == 0


def test_root_level_files_alone_find_nothing(project):
    _index(project, ["index.js", "util.js"])

    assert discover_js_roots_ex(str(project)).roots == []


def test_discovery_without_an_index_finds_nothing(tmp_path):
    assert discover_js_roots_ex(str(tmp_path)).roots == []


def test_hostile_index_rows_are_dropped_and_counted(project, tmp_path_factory):
    os.symlink(tmp_path_factory.mktemp("outside"), project / "linked")
    _index(project, [
        "src/ui/a.js", "../x/a.js", "/abs/a.js", "a\\b/a.js", "linked/a.js", "bad\x1b[31m/a.js", "bidi\u202e/a.js",
    ])

    result = discover_js_roots_ex(str(project))

    assert result.roots == ["src/ui"]
    assert result.dropped == 6


def test_index_query_is_bounded_and_flags_truncation(tmp_path):
    _index(tmp_path, [f"d{i}/a.js" for i in range(INDEX_ROW_LIMIT + 3000)])

    started = time.monotonic()
    result = discover_js_roots_ex(str(tmp_path))

    assert result.truncated is True
    assert result.roots == [] and result.dropped >= INDEX_ROW_LIMIT  # none exist on disk: all dropped, counted
    assert time.monotonic() - started < 20


def test_index_is_opened_read_only(project):
    _index(project, ["src/ui/a.js"])
    db = project / ".via" / "index.db"
    db.chmod(0o444)
    before = db.read_bytes()

    discover_js_roots_ex(str(project))

    assert db.read_bytes() == before


def test_this_repos_web_static_is_discovered_from_a_real_index(tmp_path):
    _dirs(tmp_path, "via/web/static", "tests/js")
    _index(tmp_path, ["via/web/static/app.js", "via/web/static/d3.js", "tests/js/app.test.js", "eslint.config.js"])

    assert discover_js_roots_ex(str(tmp_path)).roots == ["via/web/static"]


# --- coverage.include (C22) --------------------------------------------------------------------

@pytest.mark.parametrize("patterns,roots", [
    (["src/**"], ["src"]),
    (["src/**/*.ts"], ["src"]),
    (["src/ui/**/*.tsx", "src/lib/**"], ["src/lib", "src/ui"]),
    (["src"], ["src"]),
    (["./src/**"], ["src"]),
    (["src/ui/a.js"], ["src/ui"]),
    (["src/**", "src/ui/**"], ["src"]),
])
def test_whitelisted_include_forms_become_roots(project, patterns, roots):
    (project / "src" / "ui" / "a.js").write_text("x\n")

    found, notes = parse_include_patterns(patterns, str(project))

    assert found == roots
    assert notes == []


@pytest.mark.parametrize("patterns", [
    ["../**"], ["{a,b}/**"], ["!x"], ["**/*"], ["**/*.ts"], ["src/*.js"], ["src/**/*.{ts,tsx}"], ["/etc/**"],
    ["a" * 10240], ["src/**/foo/**"], ["src/*/x"], [""], [123], ["src/**", "src/{x}/**"],
])
def test_unsupported_include_forms_fall_through_with_a_note(project, patterns):
    found, notes = parse_include_patterns(patterns, str(project))

    assert found == []
    assert all(len(n) < 400 for n in notes)


@pytest.mark.parametrize("pattern", ["node_modules/**", "tests/**", "src/../x/**", "src/__tests__/**"])
def test_patterns_naming_tests_node_modules_or_dotdot_are_dropped(project, pattern):
    found, notes = parse_include_patterns([pattern], str(project))

    assert found == []
    assert notes and "ignoring" in notes[0]


def test_more_than_64_patterns_fall_through(project):
    found, notes = parse_include_patterns(["src/**"] * 65, str(project))

    assert found == [] and "more than 64" in notes[-1]


def test_include_pattern_notes_are_escaped(project):
    _, notes = parse_include_patterns(["src/\x1b[31m**"], str(project))

    assert notes and "\x1b" not in notes[0]


def test_include_patterns_are_relative_to_the_js_project_directory(project):
    _dirs(project, "web/src")

    found, _ = parse_include_patterns(["src/**"], str(project), base="web")

    assert found == ["web/src"]


@pytest.mark.parametrize("pattern,path,expected", [
    ("src/**", "src/a/b.js", True), ("src/**", "lib/b.js", False), ("src/**/*.ts", "src/a/b.ts", True),
    ("src/**/*.ts", "src/a/b.js", False), ("**/*.ts", "x/y.ts", True), ("src/a.js", "src/a.js", True),
    ("src", "src/a.js", True), ("src/**", "srcx/a.js", False), ("../x/**", "x/a.js", False),
])
def test_matching_never_builds_a_regex_from_the_pattern(pattern, path, expected):
    assert path_matches_include(pattern, path) is expected


# --- tsconfig (C23) ----------------------------------------------------------------------------

def test_tokenizer_keeps_comment_markers_inside_strings():
    text = '{ // note\n "a": "http://x/*not*/y", /* c */ "b": [1, 2,], }'

    assert json.loads(strip_jsonc(text)) == {"a": "http://x/*not*/y", "b": [1, 2]}


def test_tokenizer_handles_escaped_quotes_and_trailing_commas():
    assert json.loads(strip_jsonc('{"a": "q\\"//x", "b": {"c": 1,},}')) == {"a": 'q"//x', "b": {"c": 1}}


def test_tsconfig_include_with_comments_and_trailing_commas(project):
    (project / "tsconfig.json").write_text(
        '{\n // roots\n "compilerOptions": {"x": "//y"},\n "include": ["src/**/*", "web/static/**/*.js",],\n}\n'
    )

    roots, notes = tsconfig_roots(str(project))

    assert roots == ["src", "web/static"] and notes == []


def test_tsconfig_extends_is_followed_inside_the_project(project):
    (project / "tsconfig.base.json").write_text('{"include": ["src/**/*"]}')
    (project / "tsconfig.json").write_text('{"extends": "./tsconfig.base"}')

    assert tsconfig_roots(str(project))[0] == ["src"]


def test_tsconfig_child_include_overrides_parent(project):
    (project / "tsconfig.base.json").write_text('{"include": ["src/**/*"]}')
    (project / "tsconfig.json").write_text('{"extends": "./tsconfig.base.json", "include": ["web/static"]}')

    assert tsconfig_roots(str(project))[0] == ["web/static"]


def test_tsconfig_include_is_resolved_relative_to_the_defining_file(project):
    _dirs(project, "cfg")
    (project / "cfg" / "base.json").write_text('{"include": ["../src/**/*"]}')
    (project / "tsconfig.json").write_text('{"extends": "./cfg/base.json"}')

    assert tsconfig_roots(str(project))[0] == ["src"]


def test_cyclic_extends_terminates(project):
    (project / "a.json").write_text('{"extends": "./b.json"}')
    (project / "b.json").write_text('{"extends": "./a.json"}')
    (project / "tsconfig.json").write_text('{"extends": "./a.json"}')

    roots, notes = tsconfig_roots(str(project))

    assert roots == [] and any("cyclic" in n for n in notes)


def test_extends_chain_deeper_than_five_is_cut_off(project):
    for i in range(8):
        (project / f"c{i}.json").write_text(json.dumps({"extends": f"./c{i + 1}.json"}))
    (project / "c8.json").write_text('{"include": ["src/**/*"]}')
    (project / "tsconfig.json").write_text('{"extends": "./c0.json"}')

    assert tsconfig_roots(str(project))[0] == []


@pytest.mark.parametrize("extends", ["../../outside.json", "/etc/tsconfig.json", "@tsconfig/node20/tsconfig.json", "some-package"])
def test_extends_outside_the_project_is_ignored(project, tmp_path_factory, extends):
    outside = tmp_path_factory.mktemp("o")
    (outside / "outside.json").write_text('{"include": ["src/**/*"]}')
    (project / "tsconfig.json").write_text(json.dumps({"extends": extends}))

    assert tsconfig_roots(str(project))[0] == []


def test_symlinked_tsconfig_pointing_outside_is_ignored(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("o")
    (outside / "t.json").write_text('{"include": ["src/**/*"]}')
    (project / "tsconfig.json").symlink_to(outside / "t.json")

    assert tsconfig_roots(str(project))[0] == []


def test_oversized_malformed_or_deep_tsconfig_is_ignored(project):
    (project / "tsconfig.json").write_text('{"include": ["src"], "x": "' + "a" * (300 * 1024) + '"}')
    assert tsconfig_roots(str(project))[0] == []
    (project / "tsconfig.json").write_text("{not json")
    assert tsconfig_roots(str(project))[0] == []
    (project / "tsconfig.json").write_text('{"include": ["src"], "x": ' + "[" * 100 + "]" * 100 + "}")
    assert tsconfig_roots(str(project))[0] == []


def test_tsconfig_ignores_exclude_files_and_references(project):
    (project / "tsconfig.json").write_text(
        '{"exclude": ["src"], "files": ["web/static/a.js"], "references": [{"path": "src"}]}'
    )

    assert tsconfig_roots(str(project))[0] == []


def test_tsconfig_with_more_than_64_includes_falls_through(project):
    (project / "tsconfig.json").write_text(json.dumps({"include": ["src"] * 70}))

    roots, notes = tsconfig_roots(str(project))

    assert roots == ["src"]  # only the first 64 entries are read; the rest are never expanded
    assert notes == []


# --- precedence (ADR-29-10) ---------------------------------------------------------------------

def _indexed(project):
    _index(project, ["src/ui/a.js", "web/static/d.js"])
    (project / "tsconfig.json").write_text('{"include": ["src/**/*"]}')


def test_explicit_js_source_wins(project):
    _indexed(project)

    result = resolve_js_roots(str(project), ["web/static"], coverage_include=["src/**"])

    assert (result.roots, result.tag, result.whole_project) == (["web/static"], "--js-source", False)


def test_dot_is_the_whole_project(project):
    result = resolve_js_roots(str(project), ["."])

    assert result.whole_project and result.roots == ["."] and result.tag == "--js-source"


def test_coverage_include_beats_tsconfig_and_index(project):
    _indexed(project)

    result = resolve_js_roots(str(project), None, coverage_include=["web/static/**"])

    assert (result.roots, result.tag) == (["web/static"], "vitest coverage.include")


def test_tsconfig_beats_index(project):
    _indexed(project)

    result = resolve_js_roots(str(project))

    assert (result.roots, result.tag) == (["src"], "tsconfig include")


def test_index_is_used_when_nothing_else_applies(project):
    _index(project, ["src/ui/a.js"])

    result = resolve_js_roots(str(project))

    assert (result.roots, result.tag, result.whole_project) == (["src/ui"], "index", False)


def test_unsupported_coverage_include_falls_through_to_the_next_tier(project):
    _indexed(project)

    result = resolve_js_roots(str(project), None, coverage_include=["src/**/*.{ts,tsx}"])

    assert result.tag == "tsconfig include"
    assert any("not understood" in n for n in result.notes)


def test_nothing_found_falls_back_to_the_whole_project_with_the_literal_note(project):
    result = resolve_js_roots(str(project))

    assert result.whole_project and result.roots == ["."] and result.tag == ""
    assert JS_FALLBACK_NOTE in result.notes
    assert JS_FALLBACK_NOTE == (
        "Note: no JS sources auto-detected; measuring the whole project (use --source/--js-source to choose)"
    )


def test_js_dir_scopes_tsconfig_and_include_to_the_subproject(tmp_path):
    project = copy_project("mixed", tmp_path)
    _index(project, ["web/src/math.ts", "web/src/Greeting.tsx", "web/src/h.ts", "web/tests/math.test.ts"])

    result = resolve_js_roots(str(project), js_dir="web")

    assert (result.roots, result.tag) == (["web/src"], "index")
    assert resolve_js_roots(str(project), None, ["src/**"], js_dir="web").roots == ["web/src"]


# --- layouts on the fixture projects -------------------------------------------------------------

def test_js_src_layout_excludes_colocated_tests(tmp_path):
    project = copy_project("js_src_layout", tmp_path)
    _index(project, ["src/util.ts", "src/util.test.ts"])

    assert discover_js_roots_ex(str(project)).roots == ["src"]


def test_monorepo_finds_both_package_roots(tmp_path):
    project = copy_project("monorepo", tmp_path)
    _index(project, [
        "packages/a/src/index.ts", "packages/b/src/index.ts",
        "packages/a/tests/index.test.ts", "packages/b/tests/index.test.ts",
    ])

    assert discover_js_roots_ex(str(project)).roots == ["packages/a/src", "packages/b/src"]


def test_nothing_found_fixture_falls_back(tmp_path):
    project = copy_project("nothing_found", tmp_path)
    _index(project, ["script.py", "tool.js", "test_script.py"])

    assert resolve_js_roots(str(project)).whole_project is True


# --- Sprint 30: agent folders are skipped in auto discovery, with a Note -------------------------------

def test_discovery_skips_agent_folders_and_the_harness_but_keeps_scripts(tmp_path):
    _dirs(tmp_path, "agents/trin/shots", "via/data/js", "scripts", "via/web/static")
    _index(tmp_path, [
        "agents/trin/shots/a.js", "via/data/js/via_vitest_setup.mjs", "via/data/js/vitest.via.config.mjs",
        "scripts/s.mjs", "via/web/static/app.js",
    ])

    result = discover_js_roots_ex(str(tmp_path))

    assert result.roots == ["scripts", "via/web/static"]
    assert result.agent_skipped == 1


def test_the_agent_folder_note_appears_only_when_something_was_skipped(tmp_path):
    _dirs(tmp_path, "agents/lib", "src")
    _index(tmp_path, ["agents/lib/a.js", "agents/lib/b.js", "src/app.js"])

    resolution = resolve_js_roots(str(tmp_path))

    assert resolution.roots == ["src"]
    assert "Note: skipped 2 JS file(s) in agent folders (agents/); use --js-source to measure them" in resolution.notes


def test_no_agent_folder_note_when_nothing_was_skipped(tmp_path):
    _dirs(tmp_path, "src", "src/agents")
    _index(tmp_path, ["src/app.js", "src/agents/planner.js"])

    resolution = resolve_js_roots(str(tmp_path))

    assert resolution.roots == ["src"]
    assert not [n for n in resolution.notes if "agent folders" in n]
    assert discover_js_roots_ex(str(tmp_path)).agent_skipped == 0
