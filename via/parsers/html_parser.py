"""Passively index authored HTML tags in `.html` and `.htm` files."""

import re
from collections import Counter
from html.parser import HTMLParser as _HTMLParser
from pathlib import PurePath

from .base import ElementEntity, ParseResult, ParserABC

MAX_SOURCE_BYTES = 2 * 1024 * 1024
_MAX_ELEMENTS = 10_000
_TOKEN = re.compile(r'[^\s\x00-\x1f\x7f{}<>\\]{1,256}\Z')
_CLASS_SPACE = re.compile(r'[\t\n\f\r ]+')
_CONTROL_TAGS = {'button', 'select', 'textarea', 'summary'}
_CONTROL_ROLES = {
    'button', 'checkbox', 'combobox', 'link', 'listbox', 'menuitem', 'menuitemcheckbox',
    'menuitemradio', 'option', 'radio', 'searchbox', 'slider', 'spinbutton', 'switch', 'tab', 'textbox',
}
_LANDMARK_TAGS = {'aside', 'footer', 'form', 'header', 'main', 'nav', 'search'}
_LANDMARK_ROLES = {'banner', 'complementary', 'contentinfo', 'form', 'main', 'navigation', 'region', 'search'}
_RAW_TEXT = {'iframe', 'noembed', 'noframes', 'style', 'script', 'textarea', 'title', 'xmp'}


class _OccurrenceLimit(ValueError):
    pass


class _Occurrences(_HTMLParser):
    def __init__(self, document: str, body: str, byte_base: int, line_base: int):
        super().__init__(convert_charrefs=True)
        self.document = document
        self.lines = body.split('\n')
        self.line_base = line_base
        self.byte_base = byte_base
        self.physical_line = 1
        self.column = 0
        self.elements: list[ElementEntity] = []
        self.ids: Counter[str] = Counter()
        self.in_template = 0
        self.in_raw_text: str | None = None

    def _byte_offset(self, line: int, column: int) -> int:
        for index in range(self.physical_line, line):
            self.byte_base += len(self.lines[index - 1][self.column:].encode()) + 1
            self.column = 0
        self.byte_base += len(self.lines[line - 1][self.column:column].encode())
        self.physical_line, self.column = line, column
        return self.byte_base

    def _start(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.in_raw_text:
            return
        values = {}
        for name, val in attrs:
            values.setdefault(name, val or '')  # HTML keeps the first duplicate attribute
        ident = values.get('id', '')
        class_value = values.get('class', '')
        roles = values.get('role', '').lower().split()
        control = (
            tag in _CONTROL_TAGS or (tag in {'a', 'area'} and 'href' in values)
            or (tag == 'input' and values.get('type', '').lower() != 'hidden')
            or any(role in _CONTROL_ROLES for role in roles)
        )
        tokens = [('id', ident)] if _TOKEN.fullmatch(ident) else []
        if tokens:
            self.ids[ident] += 1
        classes = dict.fromkeys(_CLASS_SPACE.split(class_value)) if not {'{', '}'} & set(class_value) else {}
        tokens.extend(('class', token) for token in classes if _TOKEN.fullmatch(token))
        landmark = tag in _LANDMARK_TAGS or any(role in _LANDMARK_ROLES for role in roles)
        if ident or class_value.strip() or control or landmark:
            if len(self.elements) >= _MAX_ELEMENTS or len(tokens) > 256:
                raise _OccurrenceLimit('HTML element index exceeds occurrence or token limit')
            raw = self.get_starttag_text()
            line, column = self.getpos()
            offset = self._byte_offset(line, column)
            source_line = self.line_base + line - 1
            key = f'{self.document}#{ident}' if tokens and tokens[0][0] == 'id' and not self.in_template else ''
            self.elements.append(ElementEntity(
                tag, key, source_line, source_line + raw.count('\n'), offset, len(raw.encode()), tuple(tokens),
            ))

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs)
        if self.in_raw_text is None:
            if tag in _RAW_TEXT:
                self.in_raw_text = tag
            elif tag == 'template':
                self.in_template += 1

    def handle_startendtag(self, tag, attrs):
        if tag in _RAW_TEXT or tag == 'template':
            self.handle_starttag(tag, attrs)
        else:
            self._start(tag, attrs)

    def handle_endtag(self, tag):
        if self.in_raw_text:
            if tag == self.in_raw_text:
                self.in_raw_text = None
        elif tag == 'template' and self.in_template:
            self.in_template -= 1

    def get_elements(self) -> list[ElementEntity]:
        for element in self.elements:
            if not element.target_key or self.ids[element.tokens[0][1]] != 1:
                element.target_key = f'{self.document}@{element.byte_offset}'
        return self.elements


def _parse_elements(result: ParseResult, content: bytes) -> None:
    if len(content) > MAX_SOURCE_BYTES:
        result.parse_error = 'HTML element index exceeds source size limit'
        return
    try:
        body = content.decode('utf-8')
        parser = _Occurrences(result.file_path, body, 0, 1)
        parser.feed(body)
        parser.close()
    except (UnicodeError, ValueError, AssertionError) as exc:
        result.parse_error = str(exc)
        return
    result.elements = parser.get_elements()


class HTMLParser(ParserABC):
    symbol_version = 2
    language_name = 'html'

    def can_parse(self, file_path: str) -> bool:
        return PurePath(file_path).suffix.lower() in self.get_supported_extensions()

    def get_supported_extensions(self) -> set[str]:
        return {'.html', '.htm'}

    def parse(self, file_path: str, content: bytes) -> ParseResult:
        result = ParseResult(file_path, self.language_name)
        _parse_elements(result, content)
        return result
