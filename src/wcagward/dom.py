"""Tolerant HTML tree builder used by wcagward.

It is not a browser-grade HTML5 parser. It builds a small element tree that is
good enough for static checks, tolerates unclosed tags and keeps source
positions for reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser

VOID_ELEMENTS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
BLOCK_ELEMENTS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "details",
        "dialog",
        "div",
        "dl",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hgroup",
        "hr",
        "main",
        "menu",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "ul",
    }
)
SKIP_TEXT = frozenset({"script", "style", "template", "noscript"})


@dataclass
class Node:
    """One element (or the ``#document`` root) in the parsed tree."""

    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    line: int = 1
    column: int = 1
    parent: Node | None = None
    children: list[Node] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    items: list[Node | str] = field(default_factory=list)

    def get(self, name: str, default: str = "") -> str:
        return self.attrs.get(name.lower(), default)

    def has(self, name: str) -> bool:
        return name.lower() in self.attrs

    def classes(self) -> set[str]:
        return set(self.get("class").split())


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", line=1, column=1)
        self.stack: list[Node] = [self.root]

    def _current(self) -> Node:
        return self.stack[-1]

    def _pop_until_one_of(self, targets: set[str], stops: set[str]) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            tag = self.stack[index].tag
            if tag in stops:
                return
            if tag in targets:
                del self.stack[index:]
                return

    def _implicit_close(self, tag: str) -> None:
        if tag in BLOCK_ELEMENTS:
            for index in range(len(self.stack) - 1, 0, -1):
                current = self.stack[index].tag
                if current == "p":
                    del self.stack[index:]
                    break
                if current in {"table", "td", "th", "li", "button", "a"}:
                    break
        if tag == "li":
            self._pop_until_one_of({"li"}, {"ul", "ol", "menu"})
        elif tag in {"dt", "dd"}:
            self._pop_until_one_of({"dt", "dd"}, {"dl"})
        elif tag == "tr":
            self._pop_until_one_of({"tr"}, {"table", "thead", "tbody", "tfoot"})
        elif tag in {"td", "th"}:
            self._pop_until_one_of({"td", "th"}, {"tr", "table"})
        elif tag == "option":
            self._pop_until_one_of({"option"}, {"select", "datalist", "optgroup"})

    def _make_node(self, tag: str, attrs: list[tuple[str, str | None]]) -> Node:
        tag = tag.lower()
        line, offset = self.getpos()
        clean: dict[str, str] = {}
        for name, value in attrs:
            clean[name.lower()] = "" if value is None else value
        node = Node(tag, clean, line, offset + 1, self._current())
        self._current().children.append(node)
        self._current().items.append(node)
        return node

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        self._implicit_close(tag)
        node = self._make_node(tag, attrs)
        if tag not in VOID_ELEMENTS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        self._implicit_close(tag)
        self._make_node(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in VOID_ELEMENTS:
            return
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if not data:
            return
        current = self._current()
        if current.tag not in SKIP_TEXT:
            current.texts.append(data)
            current.items.append(data)


def parse_html(source: str) -> Node:
    """Parse HTML text into a tree and return the ``#document`` root."""
    builder = _TreeBuilder()
    builder.feed(source)
    builder.close()
    return builder.root


def walk(node: Node):
    """Yield every descendant element in document order."""
    for child in node.children:
        yield child
        yield from walk(child)


def iter_elements(root: Node, tag: str | None = None):
    """Yield descendant elements, optionally filtered by lowercase tag name."""
    wanted = tag.lower() if tag else None
    for node in walk(root):
        if wanted is None or node.tag == wanted:
            yield node


def text_content(
    node: Node, *, include_alt: bool = False, skip_hidden: bool = False
) -> str:
    """Return text below ``node``.

    With ``include_alt`` an ``img`` contributes its ``alt`` value. With
    ``skip_hidden`` elements marked ``hidden`` or ``aria-hidden="true"`` are
    ignored.
    """
    if node.tag in SKIP_TEXT:
        return ""
    if skip_hidden and (
        node.has("hidden") or node.get("aria-hidden").strip().lower() == "true"
    ):
        return ""
    if include_alt and node.tag == "img":
        return node.get("alt")
    parts: list[str] = []
    for item in node.items:
        if isinstance(item, str):
            parts.append(item)
        else:
            parts.append(
                text_content(item, include_alt=include_alt, skip_hidden=skip_hidden)
            )
    return "".join(parts)


def is_hidden(node: Node) -> bool:
    """True when the node or an ancestor is hidden or aria-hidden."""
    current: Node | None = node
    while current is not None and current.tag != "#document":
        if (
            current.has("hidden")
            or current.get("aria-hidden").strip().lower() == "true"
        ):
            return True
        current = current.parent
    return False
