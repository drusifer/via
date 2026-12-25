"""JavaScript test intent and the worker-file layout the importer reads."""

import json

import pytest

from via.commands import js_detect
from via.commands.js_detect import JsDetection, count_worker_files, detect_javascript


def test_no_javascript_intent_detects_nothing(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"name": "x", "dependencies": {"left-pad": "1"}}))

    assert detect_javascript(tmp_path) == JsDetection()


@pytest.mark.parametrize("section", ["dependencies", "devDependencies", "peerDependencies"])
def test_vitest_in_package_json_is_intent(tmp_path, section):
    (tmp_path / "package.json").write_text(json.dumps({section: {"vitest": "^5"}}))

    assert detect_javascript(tmp_path).vitest_intent is True


@pytest.mark.parametrize("name", ["vitest.config.ts", "vitest.config.mjs", "vitest.config.js"])
def test_vitest_config_without_package_json_is_intent(tmp_path, name):
    (tmp_path / name).write_text("export default {};\n")

    assert detect_javascript(tmp_path).vitest_intent is True


@pytest.mark.parametrize("framework", ["jest", "mocha"])
def test_other_frameworks_are_unsupported(tmp_path, framework):
    (tmp_path / "package.json").write_text(json.dumps({"devDependencies": {framework: "1"}}))

    detection = detect_javascript(tmp_path)

    assert detection.framework == framework and detection.vitest_intent is False


def test_malformed_or_oversized_package_json_is_no_intent(tmp_path):
    (tmp_path / "package.json").write_text("{not json")
    assert detect_javascript(tmp_path).framework is None
    (tmp_path / "package.json").write_text('{"x": "' + "a" * (js_detect.MAX_PACKAGE_JSON_BYTES + 1) + '"}')
    assert detect_javascript(tmp_path).framework is None


def test_vitest_project_in_a_subdirectory_is_found(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))

    detection = detect_javascript(tmp_path)

    assert detection.vitest_intent and detection.js_dir == str(web)


def test_root_project_wins_over_subdirectory(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))

    assert detect_javascript(tmp_path).js_dir == str(tmp_path)


def test_subdirectory_symlinked_outside_the_project_is_ignored(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))
    project = tmp_path / "p"
    project.mkdir()
    (project / "web").symlink_to(outside, target_is_directory=True)

    assert detect_javascript(project).vitest_intent is False


@pytest.mark.parametrize("folder", ["agents", ".agents", ".claude", "htmlcov", "playwright-report", "test-results"])
def test_detection_does_not_pick_a_vitest_project_inside_agent_or_output_folders(tmp_path, folder):
    inside = tmp_path / folder
    inside.mkdir()
    (inside / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "^5"}}))

    assert detect_javascript(tmp_path).vitest_intent is False


def test_worker_files_need_strict_names_and_regular_files(tmp_path):
    cov = tmp_path / "cov"
    cov.mkdir()
    (cov / "123-abcdef.json").write_text("{}")
    (cov / "123-abcdef.json.tmp").write_text("{}")
    (cov / "evil.json").write_text("{}")
    (cov / "123-ABC.json").write_text("{}")
    (cov / "9-aa.json").symlink_to(cov / "evil.json")

    assert count_worker_files(tmp_path) == 1
