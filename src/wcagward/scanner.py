"""HTML scanning and accessibility rule checks for wcagward."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re

from .config import is_ignored
from .dom import Node, is_hidden, iter_elements, parse_html, text_content
from .rules import RULES_BY_ID, SEVERITIES, SEVERITY_RANK

MAX_FILE_BYTES = 2 * 1024 * 1024
HTML_EXTENSIONS = {".html", ".htm"}
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".tox",
}
CONTROL_INPUT_SKIP = {"hidden", "submit", "button", "reset", "image"}
HEADING_TAGS = {f"h{level}": level for level in range(1, 7)}
ARIA_REF_ATTRS = (
    "aria-labelledby",
    "aria-describedby",
    "aria-controls",
    "aria-owns",
    "aria-activedescendant",
)
ZOOM_BLOCKED = {"no", "0", "none", "false"}


@dataclass(frozen=True)
class Finding:
    rule: str
    title: str
    severity: str
    wcag: tuple[str, ...]
    path: str
    line: int
    column: int
    element: str
    message: str
    fingerprint: str

    def as_dict(self) -> dict[str, object]:
        return {
            "rule": self.rule,
            "title": self.title,
            "severity": self.severity,
            "wcag": list(self.wcag),
            "path": self.path,
            "line": self.line,
            "column": self.column,
            "element": self.element,
            "message": self.message,
            "fingerprint": self.fingerprint,
        }


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    bytes_scanned: int = 0
    skipped: list[tuple[str, str]] = field(default_factory=list)

    def extend(self, other: "ScanResult") -> None:
        self.findings.extend(other.findings)
        self.files_scanned += other.files_scanned
        self.bytes_scanned += other.bytes_scanned
        self.skipped.extend(other.skipped)


def _fingerprint(rule_id: str, path: str, line: int, column: int, element: str) -> str:
    raw = f"{rule_id}\n{path}\n{line}:{column}\n{element}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _ref_text(id_map: dict[str, Node], raw_ids: str) -> str:
    parts: list[str] = []
    for token in raw_ids.split():
        target = id_map.get(token)
        if target is not None:
            parts.append(text_content(target, include_alt=True, skip_hidden=True))
    return " ".join(parts).strip()


def accessible_name(node: Node, id_map: dict[str, Node]) -> str:
    """Best-effort accessible name; checks for presence, not exact spelling."""
    label = node.get("aria-label").strip()
    if label:
        return label
    labelledby = node.get("aria-labelledby").strip()
    if labelledby:
        text = _ref_text(id_map, labelledby)
        if text:
            return text
    text = text_content(node, include_alt=True, skip_hidden=True).strip()
    if text:
        return text
    return node.get("title").strip()


def _label_texts(root: Node) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for label in iter_elements(root, "label"):
        target = label.get("for").strip()
        text = text_content(label, include_alt=True).strip()
        if target and text:
            mapping.setdefault(target, []).append(text)
    return mapping


def _has_form_label(
    node: Node, id_map: dict[str, Node], for_labels: dict[str, list[str]]
) -> bool:
    ident = node.get("id").strip()
    if ident and ident in for_labels:
        return True
    parent = node.parent
    while parent is not None and parent.tag != "#document":
        if parent.tag == "label" and text_content(parent, include_alt=True).strip():
            return True
        parent = parent.parent
    if node.get("aria-label").strip():
        return True
    if _ref_text(id_map, node.get("aria-labelledby")):
        return True
    return bool(node.get("title").strip())


def _is_focusable(node: Node) -> bool:
    if node.has("hidden") or node.has("disabled"):
        return False
    if node.tag == "a":
        return node.has("href")
    if node.tag in {"button", "select", "textarea", "iframe", "summary"}:
        return True
    if node.tag == "input":
        return node.get("type", "text").strip().lower() != "hidden"
    if node.has("tabindex"):
        try:
            return int(node.get("tabindex").strip()) >= 0
        except ValueError:
            return False
    if node.has("contenteditable"):
        return node.get("contenteditable").strip().lower() != "false"
    return False


def _zoom_restriction(content: str) -> str:
    for part in re.split(r"[,;]", content):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip().lower()
        value = value.strip().lower()
        if key == "user-scalable" and value in ZOOM_BLOCKED:
            return f"user-scalable={value}"
        if key == "maximum-scale":
            try:
                scale = float(value)
            except ValueError:
                continue
            if scale < 2:
                return f"maximum-scale={value}"
    return ""


def audit_document(source: str, path: str = "<stdin>") -> list[Finding]:
    """Run all static accessibility checks against one HTML document."""
    root = parse_html(source)
    elements = list(iter_elements(root))
    id_map: dict[str, Node] = {}
    for element in elements:
        ident = element.get("id").strip()
        if ident and ident not in id_map:
            id_map[ident] = element
    all_ids = set(id_map)
    for_labels = _label_texts(root)
    findings: list[Finding] = []

    def add(
        rule_id: str, line: int, column: int, element: str, message: str
    ) -> None:
        rule = RULES_BY_ID[rule_id]
        line = max(1, line)
        column = max(1, column)
        findings.append(
            Finding(
                rule.id,
                rule.title,
                rule.severity,
                rule.wcag,
                path,
                line,
                column,
                element,
                message,
                _fingerprint(rule.id, path, line, column, element),
            )
        )

    # Document-level checks: html-lang and document-title.
    html_nodes = list(iter_elements(root, "html"))
    html_node = html_nodes[0] if html_nodes else None
    if html_node is None:
        add(
            "html-lang",
            1,
            1,
            "html",
            "Document has no <html> element with a lang attribute.",
        )
    elif not html_node.get("lang").strip():
        add(
            "html-lang",
            html_node.line,
            html_node.column,
            "html",
            "The <html> element has no non-empty lang attribute (for example lang=\"en\").",
        )
    title_nodes = list(iter_elements(root, "title"))
    if not title_nodes:
        add(
            "document-title",
            1,
            1,
            "title",
            "Document has no <title> element.",
        )
    elif not text_content(title_nodes[0]).strip():
        node = title_nodes[0]
        add(
            "document-title",
            node.line,
            node.column,
            "title",
            "The <title> element is empty; describe the page topic or purpose.",
        )

    # Images.
    for img in iter_elements(root, "img"):
        if is_hidden(img):
            continue
        if img.get("role").strip().lower() in {"presentation", "none"}:
            continue
        if not img.has("alt"):
            add(
                "img-alt",
                img.line,
                img.column,
                "img",
                "Image has no alt attribute; add alt text, or alt=\"\" when the image is decorative.",
            )

    # Form controls.
    for element in elements:
        if element.tag == "input":
            kind = element.get("type", "text").strip().lower() or "text"
            if kind in CONTROL_INPUT_SKIP:
                continue
        elif element.tag not in {"select", "textarea"}:
            continue
        if is_hidden(element):
            continue
        if not _has_form_label(element, id_map, for_labels):
            add(
                "input-label",
                element.line,
                element.column,
                element.tag,
                f"<{element.tag}> has no associated label, aria-label, aria-labelledby or title.",
            )

    # Buttons, links and frames.
    for button in iter_elements(root, "button"):
        if is_hidden(button):
            continue
        if not accessible_name(button, id_map):
            add(
                "button-name",
                button.line,
                button.column,
                "button",
                "Button has no accessible name; add text content, aria-label or aria-labelledby.",
            )
    for link in iter_elements(root, "a"):
        if is_hidden(link) or not link.has("href"):
            continue
        if not accessible_name(link, id_map):
            add(
                "link-name",
                link.line,
                link.column,
                "a",
                "Link has no accessible name; add link text, aria-label or visually hidden text.",
            )
    for frame in iter_elements(root, "iframe"):
        if is_hidden(frame):
            continue
        if not accessible_name(frame, id_map):
            add(
                "frame-title",
                frame.line,
                frame.column,
                "iframe",
                "Frame has no accessible name; add a descriptive title attribute.",
            )

    # Viewport zoom restriction.
    for meta in iter_elements(root, "meta"):
        if meta.get("name").strip().lower() != "viewport":
            continue
        reason = _zoom_restriction(meta.get("content"))
        if reason:
            add(
                "viewport-zoom",
                meta.line,
                meta.column,
                "meta",
                f"Viewport meta tag restricts zoom ({reason}); allow user-scalable yes and maximum-scale 2 or more.",
            )

    # Positive tabindex.
    for element in elements:
        raw = element.get("tabindex").strip()
        if not raw:
            continue
        try:
            value = int(raw)
        except ValueError:
            continue
        if value > 0:
            add(
                "positive-tabindex",
                element.line,
                element.column,
                element.tag,
                f"tabindex=\"{raw}\" places <{element.tag}> ahead of natural focus order; use tabindex=\"0\" or source order.",
            )

    # aria-hidden containers holding focusable descendants.
    for element in elements:
        if element.get("aria-hidden").strip().lower() != "true":
            continue
        focusable = next(
            (child for child in iter_elements(element) if _is_focusable(child)),
            None,
        )
        if focusable is not None:
            add(
                "aria-hidden-focus",
                element.line,
                element.column,
                element.tag,
                f"Element with aria-hidden=\"true\" contains focusable <{focusable.tag}>; keyboard users can focus it but screen readers cannot see it.",
            )

    # Videos need a captions track.
    for video in iter_elements(root, "video"):
        if is_hidden(video):
            continue
        has_captions = any(
            track.get("kind").strip().lower() == "captions"
            for track in iter_elements(video, "track")
        )
        if not has_captions:
            add(
                "video-captions",
                video.line,
                video.column,
                "video",
                "Video has no <track kind=\"captions\"> element; captions are needed for prerecorded audio.",
            )

    # Data tables need header cells.
    for table in iter_elements(root, "table"):
        if table.get("role").strip().lower() in {"presentation", "none"}:
            continue
        has_rows = next(iter_elements(table, "tr"), None) is not None
        has_cells = next(iter_elements(table, "td"), None) is not None
        has_headers = next(iter_elements(table, "th"), None) is not None
        if has_rows and has_cells and not has_headers:
            add(
                "table-header",
                table.line,
                table.column,
                "table",
                "Data table has <td> cells but no <th> header cells; add headers or mark a layout table role=\"presentation\".",
            )

    # Heading order heuristic.
    previous = 0
    for element in elements:
        level = HEADING_TAGS.get(element.tag, 0)
        if not level or is_hidden(element):
            continue
        if previous and level > previous + 1:
            add(
                "heading-order",
                element.line,
                element.column,
                element.tag,
                f"Heading level jumps from h{previous} to h{level}; do not skip heading levels.",
            )
        previous = level

    # ARIA id references.
    for element in elements:
        missing: list[str] = []
        for attr in ARIA_REF_ATTRS:
            value = element.get(attr).strip()
            if not value:
                continue
            for token in value.split():
                if token not in all_ids:
                    missing.append(f"{attr}={token}")
        if missing:
            preview = ", ".join(missing[:3])
            if len(missing) > 3:
                preview += ", ..."
            add(
                "aria-ref",
                element.line,
                element.column,
                element.tag,
                f"ARIA reference points to missing id(s): {preview}.",
            )

    return sorted(
        findings,
        key=lambda item: (
            -SEVERITY_RANK[item.severity],
            item.path,
            item.line,
            item.column,
            item.rule,
        ),
    )


def scan_text(
    source: str, path: str = "<stdin>", disabled: frozenset[str] = frozenset()
) -> ScanResult:
    findings = [
        finding for finding in audit_document(source, path) if finding.rule not in disabled
    ]
    return ScanResult(
        findings=findings,
        files_scanned=1,
        bytes_scanned=len(source.encode("utf-8")),
    )


def _iter_targets(
    root: Path, targets: list[str] | None, ignores: list[str]
) -> list[tuple[Path, str]]:
    root = root.resolve()
    results: list[tuple[Path, str]] = []
    if targets:
        for raw in targets:
            candidate = Path(raw)
            if not candidate.is_absolute():
                candidate = root / candidate
            if not candidate.is_file():
                raise FileNotFoundError(f"file not found: {raw}")
            candidate = candidate.resolve()
            try:
                rel = candidate.relative_to(root).as_posix()
            except ValueError:
                rel = candidate.name
            results.append((candidate, rel))
        return results
    for dirpath, dirnames, filenames in os.walk(root):
        dirpath_obj = Path(dirpath)
        try:
            rel_dir = dirpath_obj.relative_to(root).as_posix()
        except ValueError:
            rel_dir = ""
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in SKIP_DIRS
            and not is_ignored(f"{rel_dir}/{name}" if rel_dir else name, ignores)
        )
        for filename in sorted(filenames):
            if Path(filename).suffix.lower() in HTML_EXTENSIONS:
                rel = f"{rel_dir}/{filename}" if rel_dir and rel_dir != "." else filename
                results.append((dirpath_obj / filename, rel))
    return results


def scan_files(
    root: Path | str,
    target_paths: list[str] | None = None,
    ignores: list[str] | None = None,
    disabled: frozenset[str] = frozenset(),
) -> ScanResult:
    root_path = Path(root)
    if not root_path.exists():
        raise FileNotFoundError(f"path not found: {root}")
    ignore_list = list(ignores or [])
    result = ScanResult()
    seen: set[Path] = set()
    for file_path, rel in _iter_targets(root_path, target_paths, ignore_list):
        if file_path in seen:
            continue
        seen.add(file_path)
        if is_ignored(rel, ignore_list):
            continue
        if file_path.suffix.lower() not in HTML_EXTENSIONS:
            result.skipped.append((rel, "not html"))
            continue
        try:
            data = file_path.read_bytes()
        except OSError as exc:
            result.skipped.append((rel, f"unreadable: {exc}"))
            continue
        if len(data) > MAX_FILE_BYTES:
            result.skipped.append((rel, "too large"))
            continue
        if b"\x00" in data[:8192]:
            result.skipped.append((rel, "binary"))
            continue
        source = data.decode("utf-8", errors="replace")
        result.files_scanned += 1
        result.bytes_scanned += len(data)
        result.findings.extend(
            finding
            for finding in audit_document(source, rel)
            if finding.rule not in disabled
        )
    result.findings.sort(
        key=lambda item: (
            -SEVERITY_RANK[item.severity],
            item.path,
            item.line,
            item.column,
            item.rule,
        )
    )
    return result


def summary_counts(findings: list[Finding]) -> dict[str, int]:
    counts = {severity: 0 for severity in SEVERITIES}
    for finding in findings:
        counts[finding.severity] += 1
    return counts
