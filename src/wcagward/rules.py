"""Rule catalog for wcagward."""

from __future__ import annotations

from typing import NamedTuple


class Rule(NamedTuple):
    id: str
    title: str
    severity: str
    wcag: tuple[str, ...]
    description: str


SEVERITIES = ("critical", "serious", "moderate")
SEVERITY_RANK = {name: rank for rank, name in enumerate(reversed(SEVERITIES))}
FAIL_ON_VALUES = (*SEVERITIES, "none")

RULES: tuple[Rule, ...] = (
    Rule(
        "html-lang",
        "Page language is missing",
        "critical",
        ("3.1.1",),
        "The <html> element needs a non-empty lang attribute so screen readers "
        "pronounce the page in the right language.",
    ),
    Rule(
        "img-alt",
        "Image has no alt attribute",
        "critical",
        ("1.1.1",),
        "Every <img> needs an alt attribute. Use alt=\"\" for purely decorative "
        "images, or role=\"presentation\" / aria-hidden=\"true\".",
    ),
    Rule(
        "input-label",
        "Form control has no accessible label",
        "critical",
        ("3.3.2", "4.1.2"),
        "Inputs, selects and textareas need an associated <label>, aria-label, "
        "aria-labelledby or title.",
    ),
    Rule(
        "button-name",
        "Button has no accessible name",
        "critical",
        ("4.1.2",),
        "A <button> needs visible text, an aria-label, aria-labelledby or title "
        "so assistive technology can announce what it does.",
    ),
    Rule(
        "link-name",
        "Link has no accessible name",
        "critical",
        ("2.4.4", "4.1.2"),
        "A link (<a href>) needs text or another accessible name that describes "
        "its destination. Icon-only links need aria-label or visually hidden text.",
    ),
    Rule(
        "document-title",
        "Document title is missing or empty",
        "serious",
        ("2.4.2",),
        "Each page needs a non-empty <title> element that describes its topic or "
        "purpose.",
    ),
    Rule(
        "frame-title",
        "Frame has no accessible name",
        "serious",
        ("4.1.2",),
        "An <iframe> needs a descriptive title (or aria-label / aria-labelledby).",
    ),
    Rule(
        "viewport-zoom",
        "Viewport meta tag restricts zoom",
        "serious",
        ("1.4.4",),
        "Do not disable pinch zoom with user-scalable=no or maximum-scale below 2; "
        "users must be able to zoom text to 200%.",
    ),
    Rule(
        "positive-tabindex",
        "Positive tabindex changes focus order",
        "serious",
        ("2.4.3",),
        "tabindex values greater than 0 create a brittle focus order. Use tabindex="
        "\"0\" or rely on source order instead.",
    ),
    Rule(
        "aria-hidden-focus",
        "Focusable element inside aria-hidden",
        "serious",
        ("4.1.2",),
        "Content hidden with aria-hidden=\"true\" must not contain focusable "
        "controls; keyboard users can reach them while screen readers cannot.",
    ),
    Rule(
        "video-captions",
        "Video has no captions track",
        "moderate",
        ("1.2.2",),
        "A <video> element should include a <track kind=\"captions\"> (or a "
        "subtitle/caption alternative) for prerecorded audio.",
    ),
    Rule(
        "table-header",
        "Data table has no header cells",
        "moderate",
        ("1.3.1",),
        "A table with data cells (<td>) but no header cells (<th>) loses its "
        "structure for screen readers. Mark layout tables with role=\"presentation\".",
    ),
    Rule(
        "heading-order",
        "Heading levels are skipped",
        "moderate",
        ("1.3.1",),
        "Headings should not jump more than one level at a time (for example h1 "
        "to h3). Choose heading levels by structure, not by visual size.",
    ),
    Rule(
        "aria-ref",
        "ARIA reference points to a missing id",
        "moderate",
        ("1.3.1", "4.1.2"),
        "aria-labelledby, aria-describedby, aria-controls, aria-owns and "
        "aria-activedescendant must reference ids that exist in the same page.",
    ),
)

RULES_BY_ID = {rule.id: rule for rule in RULES}
RULE_IDS = frozenset(RULES_BY_ID)


def rule_list() -> tuple[Rule, ...]:
    return RULES
