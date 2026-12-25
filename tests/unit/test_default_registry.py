"""Every indexing entry point uses the one default parser set, HTML included."""

from via.parsers.default_registry import build_default_registry


def _languages(registry):
    return sorted({parser.language_name for parser in registry.get_all_parsers()})


def test_default_registry_has_every_builtin_language():
    assert _languages(build_default_registry()) == ["dart", "html", "javascript", "markdown", "python"]


def test_default_registry_returns_a_fresh_registry_each_time():
    assert build_default_registry() is not build_default_registry()
