"""
Entry point for the VIA CLI.

TLDR:
    Implements main(), the top-level dispatch function invoked by `python -m via`
    or the installed `via` console script. On startup it inspects argv to choose
    between two execution paths: pipeline syntax (flags like -mg, -tc trigger
    PipelineParser + PipelineExecutor) and subcommand syntax, which dispatches
    through COMMAND_REGISTRY to one handler class per command. Verbosity
    (-v through -vvvv) is forwarded to setup_logging() before any command runs.

Author: Drew Gutstein
------------------------------------------------------------------------------
$Id$

License: GPL-3.0
"""

import argparse
import logging
import shlex
import sys
from pathlib import Path

from via.canned import expand_canned_query
from via.core.constants import (
    DEFAULT_DB_NAME,
    DEFAULT_INDEX_DIR,
    EXIT_ERROR,
    EXIT_KEYBOARD_INTERRUPT,
    EXIT_SUCCESS,
    VERBOSITY_DEBUG,
    VERBOSITY_NORMAL,
    VERBOSITY_QUIET,
    VERBOSITY_TRACE,
    VERBOSITY_VERBOSE,
    VERSION,
)
from via.core.logging import setup_logging
from via.core.utils import safe_print
from via.db.store import DatabaseStore
from via.pipeline.parser import PipelineParseError, PipelineParser

from via.commands import (
    IndexCommandHandler,
    StatsCommandHandler,
    McpCommandHandler,
    InstallCommandHandler,
    CoverageCommandHandler,
    AskCommandHandler,
)

COMMAND_REGISTRY = {
    "index": IndexCommandHandler,
    "i": IndexCommandHandler,
    "stats": StatsCommandHandler,
    "s": StatsCommandHandler,
    "mcp": McpCommandHandler,
    "install": InstallCommandHandler,
    "uninstall": InstallCommandHandler,
    "status": InstallCommandHandler,
    "coverage": CoverageCommandHandler,
    "ask": AskCommandHandler,
    "q": AskCommandHandler,
}


def _build_pipeline_help() -> str:
    """Build pipeline help dynamically from flag groups.

    Uses the new flag groups for consistent prefix-based CLI:
    - Match: -mg (glob), -mr (regex), -ms (sql)
    - Type: -tc (class), -tf (function), -tm (method), etc.
    - Output: -oL (list), -oT (table), -oD (diagram), etc.
    - Format: -fa (ascii), -fm (markdown), -fh (html), -fp (png)
    - Relationship: --via/-V (positive), --sans/-S (negative), --not (negation)
    """
    from via.core.flag_groups import (
        FORMAT_FLAGS,
        MATCH_FLAGS,
        OUTPUT_FLAGS,
        TYPE_FLAGS,
    )

    match_help = "\n".join(f"  {f.short}, {f.long:20} {f.help}" for f in MATCH_FLAGS)
    type_help = "\n".join(f"  {f.short}, {f.long:20} {f.help}" for f in TYPE_FLAGS)
    output_help = "\n".join(f"  {f.short}, {f.long:20} {f.help}" for f in OUTPUT_FLAGS)
    format_help = "\n".join(f"  {f.short}, {f.long:20} {f.help}" for f in FORMAT_FLAGS)

    return f"""\
Pipeline Syntax (alternative to subcommands):
  via <match stage> [--via|--sans REL <relationship stage>] [OPTIONS]
  For common relationship tasks, prefer --canned shortcuts such as callers and inheritors.
  Use one match flag (-mg, -mr, or -ms) per stage; combine type flags when needed.

Match Syntax Flags (-m<X>):
{match_help}

Symbol Type Flags (-t<X>):
{type_help}

Options:
  -n, --limit N         Limit results to N matches
  -I, --case-insensitive  Case-insensitive matching (all -m<X> patterns are case-sensitive by default)
  -Q, --qualified       Match against qualified_name (full relative path for -tF, fully-qualified name for symbols)
  --not                 Negate the match pattern (return non-matching symbols)
  --newerthan DURATION  Filter: symbols from files modified within DURATION (e.g. 1h, 2d, 1w)
  --olderthan DURATION  Filter: symbols from files NOT modified within DURATION (e.g. 1h, 2d)
  --lang LANG           Filter by language: py/python, js/javascript, ts/typescript, dart, md/markdown, html
  --subtype TYPE        Filter by symbol subtype (e.g. interface, enum, arrow_function).
                        Case-sensitive; unknown values return no results.
  --contains PATTERN    Filter matched symbols by whether their source body contains PATTERN
  --canned NAME         Expand and run a named canned query from built-ins or .via/canned/*.json
  --args KEY=VAL,...    Arguments for --canned template expansion
  --show-expanded       With --canned, print the expanded via command without running it

Relationship Flags:
  --via REL, -V REL     Advanced relationship filter; prefer --canned for common tasks
  --sans REL, -S REL    Advanced negative relationship filter
                        REL is one of: inherits-from, calls, imports, references, declares, covered-by, http-calls
  --stale               Filter: results older than their related filter-stage record
                        Example: via -mg '*' -tc --via inherits-from -mg 'test_*' -tf --stale

Output Flags (-o<X>):
{output_help}

Format Flags (-f<X>):
{format_help}

Context Lines (for -oR, -oF):
  -A N                  Show N lines after match
  -B N                  Show N lines before match
  -C N                  Show N lines before and after

Examples:
  via index .                                          # Index current directory
  via -mg '*Test*' -tc                                 # Classes matching *Test* (case-sensitive)
  via -mg '*test*' -tc -I                              # Classes matching *test* (case-insensitive)
  via -mg 'parse' -tf -n 10                            # First 10 functions with 'parse'
  via -mg '*' -tc -oT                                  # All classes as table
  via -mg 'main' -tf -oR -C 3                          # Function source with context
  via --not -mg '_*' -tm                               # Methods NOT starting with underscore
  via -mg '*Controller' -tc --contains 'rate_limit'    # Matching classes whose body contains text
  via stats                                            # Database statistics

Common Tasks:
  via --canned callers --args symbol=parse_args         # Find functions that call parse_args
  via --canned symbol-body --args symbol=parse_args     # Read a function/method/class body
  via --canned docs-headers --args pattern='*Install*'  # Find markdown headers; use uppercase -tH
  via -mr '^get_' -tm                                   # Regex method-name search
  via -mg 'parse*' -tf -tm                              # Multi-type search (function OR method)
  via --canned paged-scan --args pattern='*',slice=0:20 -tc  # Paged broad scan

Advanced Relationship Queries:
  Prefer canned shortcuts for callers/subclasses unless you need raw relationship filters.
  Current runtime positive relationship lookups use the known anchor before --via.
  Valid REL types: inherits-from, calls, imports, references, declares, covered-by, http-calls

  # Subclasses of Base:
  via -mg 'Base' -tc --via inherits-from -mg '*' -tc

  # Functions that call parse_args:
  via -mg 'parse_args' -tf --via calls -mg '*' -tf

  # Functions never called (potentially unused):
  via -mg '*' -tf --sans calls -mg '*' -tf

  # Files that declare a matching class:
  via -mg 'Controller' -tc --via declares -mg '*' -tF
"""


def _create_parser() -> argparse.ArgumentParser:
    """
    Create the argument parser for the CLI.

    Returns:
        Configured ArgumentParser
    """
    parser = argparse.ArgumentParser(
        prog="via",
        description="VIA - Python codebase indexing and querying tool",
        epilog=_build_pipeline_help(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"via {VERSION}",
    )

    # Verbosity flags
    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        dest="verbosity",
        help="Increase verbosity (-v, -vv, -vvv, -vvvv for more detail)",
    )

    # Subcommands
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # --- Index subcommand ---
    index_parser = subparsers.add_parser(
        "index",
        aliases=["i"],
        help="Index a directory tree",
        description=IndexCommandHandler.get_help(),
    )
    IndexCommandHandler.add_arguments(index_parser)

    # --- Stats subcommand ---
    stats_parser = subparsers.add_parser(
        "stats",
        aliases=["s"],
        help="Show database statistics",
        description=StatsCommandHandler.get_help(),
    )
    StatsCommandHandler.add_arguments(stats_parser)

    # --- Install / Uninstall / Status subcommands ---
    from via.commands.install import INSTALL_TARGETS
    target_choices = list(INSTALL_TARGETS.keys())

    install_parser = subparsers.add_parser("install", help="Install a VIA integration")
    install_parser.add_argument("target", nargs="?", choices=target_choices, default="coverage",
                                help="Integration to install (default: coverage)")
    install_parser.add_argument("--global", dest="global_install", action="store_true",
                                help="Install globally (~/.claude.json)")

    uninstall_parser = subparsers.add_parser("uninstall", help="Uninstall a VIA integration")
    uninstall_parser.add_argument("target", choices=target_choices)
    uninstall_parser.add_argument("--global", dest="global_install", action="store_true",
                                  help="Uninstall from global config")

    status_parser = subparsers.add_parser("status", help="Show VIA integration status")
    status_parser.add_argument("target", choices=target_choices)

    # --- Coverage subcommand ---
    coverage_parser = subparsers.add_parser(
        "coverage",
        help="Coverage import commands",
        description=CoverageCommandHandler.get_help(),
    )
    CoverageCommandHandler.add_arguments(coverage_parser)

    # --- MCP subcommand ---
    mcp_parser = subparsers.add_parser(
        "mcp",
        help="MCP server commands",
        description=McpCommandHandler.get_help(),
    )
    McpCommandHandler.add_arguments(mcp_parser)

    # --- Ask / Q subcommand ---
    ask_parser = subparsers.add_parser(
        "ask",
        aliases=["q"],
        help="Query the codebase using natural language",
        description=AskCommandHandler.get_help(),
    )
    AskCommandHandler.add_arguments(ask_parser)

    return parser


def _print_pipeline_results(result, stages: list) -> None:
    """Print streaming pipeline records and emit a warning if capped by limit."""
    count = 0
    total_matches = None
    for record in result:
        safe_print(str(record))
        count += 1
        if total_matches is None:
            total_matches = record.total_matches

    # Warn when results were capped by the limit
    raw_limit = getattr(stages[-1].args, 'limit', None)
    limit = raw_limit if raw_limit is not None else 10
    if limit > 0 and total_matches is not None and total_matches > limit:
        print(
            f"results 1-{count} of {total_matches} matches returned "
            f"(--limit={limit}) use --slice 0:{total_matches} or -n 0 for all results",
            file=sys.stderr,
        )


def _run_pipeline_command(argv: list, directory: str = ".") -> int:
    """
    Execute a pipeline command.

    Args:
        argv: Command line arguments for the pipeline
        directory: Working directory for database lookup

    Returns:
        Exit code
    """
    # Resolve directory
    target_dir = Path(directory).resolve()

    # Determine database path
    index_dir = target_dir / DEFAULT_INDEX_DIR
    db_path = index_dir / DEFAULT_DB_NAME

    if not db_path.exists():
        print(f"Error: Database not found: {db_path}", file=sys.stderr)
        print(f"Run 'via index' first to create the index.", file=sys.stderr)
        return EXIT_ERROR

    try:
        # Parse pipeline stages
        pipeline_parser = PipelineParser()
        stages = pipeline_parser.parse(argv)

        if not stages:
            print("Error: No pipeline stages specified", file=sys.stderr)
            return EXIT_ERROR

        # Open database and execute pipeline
        with DatabaseStore(str(db_path), str(target_dir)) as db_store:
            from via.api.query_builder import ViaRunner
            runner = ViaRunner(db_store)
            result = runner.run_cli_args(argv)

            # If executor returns iterator (no render stage), print results
            if result is not None:
                _print_pipeline_results(result, stages)

        return EXIT_SUCCESS

    except PipelineParseError as e:
        print(f"Error: {e}", file=sys.stderr)
        if e.hint:
            print(f"Hint: {e.hint}", file=sys.stderr)
        return EXIT_ERROR

    except KeyboardInterrupt:
        print("\n\nPipeline interrupted by user", file=sys.stderr)
        return EXIT_KEYBOARD_INTERRUPT

    except Exception as e:
        logging.exception("Pipeline execution failed")
        print(f"\nError: Pipeline failed: {e}", file=sys.stderr)
        return EXIT_ERROR


def _is_pipeline_syntax(argv: list) -> bool:
    """
    Check if argv uses pipeline syntax (vs subcommand syntax).

    Pipeline syntax starts with flags like -mg, -tc, -tm, etc.
    Subcommand syntax starts with 'index', 'match', etc.

    Args:
        argv: Command line arguments (without program name)

    Returns:
        True if pipeline syntax detected
    """
    if not argv:
        return False

    first_arg = argv[0]

    # Known subcommands use subcommand syntax
    if first_arg in ('index', 'i', 'stats', 's', 'mcp', 'install', 'uninstall', 'status', '--help', '-h', '--version'):
        return False

    # Verbosity flags are ambiguous - check what follows
    if first_arg in ('-v', '-vv', '-vvv', '-vvvv'):
        # Check if next arg is a subcommand
        if len(argv) > 1 and argv[1] in ('index', 'i'):
            return False
        # Otherwise treat as pipeline (could be stats verbose)
        return True

    # New flag groups: -m<X> match, -t<X> type, -o<X> output, -f<X> format
    # Check for any flag in argv that matches our flag groups
    from via.core.flag_groups import get_match_short_flags, get_type_short_flags
    match_flags = get_match_short_flags()  # {'-mg', '-mr', '-ms'}
    type_flags = get_type_short_flags()    # {'-tc', '-tf', '-tm', ...}

    for arg in argv:
        if arg in match_flags or arg in type_flags:
            return True
        # Also check long forms
        if arg.startswith('--match-') or arg.startswith('--type-'):
            return True

    # Stats command can also be pipeline
    if first_arg == 'stats':
        return True

    return False


def _run_canned_command(argv: list) -> int:
    """Expand and execute a --canned query."""
    canned_index = argv.index('--canned')
    if canned_index + 1 >= len(argv):
        print("Error: --canned requires a query name", file=sys.stderr)
        return EXIT_ERROR
    canned_name = argv[canned_index + 1]
    raw_args = None
    extras = argv[:canned_index] + argv[canned_index + 2:]
    show_expanded = False
    if '--show-expanded' in extras:
        extras.remove('--show-expanded')
        show_expanded = True
    if '--args' in extras:
        args_index = extras.index('--args')
        if args_index + 1 >= len(extras):
            print("Error: --args requires key=value pairs", file=sys.stderr)
            return EXIT_ERROR
        raw_args = extras[args_index + 1]
        del extras[args_index:args_index + 2]
    try:
        expanded = expand_canned_query(str(Path('.').resolve()), canned_name, raw_args, extras)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return EXIT_ERROR
    if show_expanded:
        command = " ".join(["via", *(shlex.quote(token) for token in expanded)])
        print(command)
        return EXIT_SUCCESS
    return _run_pipeline_command(expanded)


def _dispatch_subcommand(args, parser) -> int:
    """Dispatch parsed args to the appropriate subcommand handler."""
    if args.command is None:
        parser.print_help()
        return EXIT_SUCCESS

    handler_cls = COMMAND_REGISTRY.get(args.command)
    if handler_cls:
        return handler_cls().run(args)

    print(f"Error: Unknown command: {args.command}", file=sys.stderr)
    return EXIT_ERROR


def main() -> int:
    """
    Main entry point for VIA command-line interface.

    Returns:
        Exit code (0 for success, non-zero for error)
    """
    argv = sys.argv[1:]

    if '--canned' in argv:
        return _run_canned_command(argv)

    if _is_pipeline_syntax(argv):
        return _run_pipeline_command(argv)

    parser = _create_parser()
    args = parser.parse_args()
    verbosity = {
        0: VERBOSITY_QUIET, 1: VERBOSITY_NORMAL, 2: VERBOSITY_VERBOSE,
        3: VERBOSITY_DEBUG, 4: VERBOSITY_TRACE,
    }.get(args.verbosity, VERBOSITY_TRACE)
    setup_logging(verbosity)
    return _dispatch_subcommand(args, parser)


if __name__ == "__main__":
    sys.exit(main())
