"""safe_display escapes terminal-injection characters and bounds output (C24)."""

import pytest

from via.core.safe_display import TOTAL_LIMIT, safe_display, safe_display_list


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("a\x1b[31mb", "a\\x1b[31mb"),          # Cc: ANSI escape
        ("x\ry", "x\\x0dy"),                      # Cc: carriage return
        ("l1\nl2", "l1\\x0al2"),                  # newline collapsed to an escape
        ("a\x7fb", "a\\x7fb"),                    # DEL
        ("a‮b", "a\\u202eb"),                # Cf: bidi override
        ("a​b", "a\\u200bb"),                # Cf: zero-width space
        ("a b", "a\\u2028b"),                # Zl
        ("a b", "a\\u2029b"),                # Zp
        ("a\x00b", "a\\x00b"),                    # NUL
        ("bad\udcffname", "bad\\udcffname"),       # Cs: lone surrogate (invalid UTF-8 file name)
        ("a\ue000b", "a\\ue000b"),                # Co: private use
        ("a\u0378b", "a\\u0378b"),                # Cn: unassigned
        ("plain/Path_é.py", "plain/Path_é.py"),   # printable text is untouched
    ],
)
def test_escapes_each_category(raw, expected):
    assert safe_display(raw) == expected


def test_truncates_to_limit_with_ellipsis():
    out = safe_display("a" * 500)

    assert out == "a" * 197 + "..."
    assert len(out) == 200


def test_escape_expansion_counts_toward_limit():
    out = safe_display("\x1b" * 100, limit=20)

    assert out == "\\x1b" * 4 + "..."
    assert len(out) <= 20


def test_list_caps_items_and_reports_remainder():
    out = safe_display_list([f"p{i}" for i in range(25)])

    assert out.endswith(", +5 more")
    assert out.count("p") == 20


def test_list_total_output_is_bounded():
    out = safe_display_list(["x" * 200] * 60, max_items=60)

    assert len(out) <= TOTAL_LIMIT + 32
    assert "more" in out


def test_result_is_printable_with_a_strict_codec():
    assert safe_display("bad\udcffname").encode("utf-8") == b"bad\\udcffname"


def test_limit_smaller_than_ellipsis_is_still_bounded():
    assert len(safe_display("abcdef", limit=2)) <= 2
