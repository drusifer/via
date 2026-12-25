"""The one parser set every indexing entry point uses.

TLDR:
    `build_default_registry()` returns a ParserRegistry with every built-in parser registered.
    `via index`, watch mode, the MCP server and the coverage importers all call it, so a language
    can never be indexed by one command and skipped by another.
    Role: single source of truth for which parsers are registered.

License: GPL-3.0
"""
from .dart_parser import DartParser
from .html_parser import HTMLParser
from .javascript_parser import JavaScriptParser
from .markdown_parser import MarkdownParser
from .python_parser import PythonParser
from .registry import ParserRegistry


def build_default_registry() -> ParserRegistry:
    """A new registry holding Python, Markdown, JavaScript, Dart and HTML parsers."""
    registry = ParserRegistry()
    registry.register(PythonParser())
    registry.register(MarkdownParser())
    registry.register(JavaScriptParser())
    registry.register(DartParser())
    registry.register(HTMLParser())
    return registry
