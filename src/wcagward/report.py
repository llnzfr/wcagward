"""Text, JSON and SARIF report rendering for wcagward."""

from __future__ import annotations

import json
from typing import Any

from . import WATERMARK, __version__
from .rules import RULES, SEVERITIES

FORMATS = ("text", "json", "sarif")
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_LEVELS = {
    "critical": "error",
    "serious": "error",
    "moderate": "warning",
}


def _sarif_level(severity: str) -> str:
    return SARIF_LEVELS.get(severity, "note")


def render_text(report: dict[str, Any]) -> str:
    summary = report["summary"]
    counts = summary["by_severity"]
    detail = ", ".join(f"{counts[sev]} {sev}" for sev in SEVERITIES)
    lines = [
        f"wcagward {report['version']} ({report['watermark']})",
        f"mode: {report['mode']} · files scanned: {summary['files_scanned']} · "
        f"findings: {summary['total']} ({detail})",
    ]
    disabled = report.get("disabled_rules") or []
    if disabled:
        lines.append(f"disabled rules: {', '.join(disabled)}")
    lines.append("")
    findings = report["findings"]
    if not findings:
        lines.append("No findings.")
    else:
        lines.append(f"FINDINGS ({len(findings)})")
        for finding in findings:
            wcag = ", ".join(f"SC {code}" for code in finding["wcag"])
            lines.append(
                f"  [{finding['severity'].upper():8s}] {finding['rule']} — "
                f"{finding['path']}:{finding['line']}:{finding['column']} — "
                f"<{finding['element']}> — {wcag}"
            )
            lines.append(f"           {finding['message']}")
    skipped = summary.get("skipped") or []
    if skipped:
        lines.append("")
        lines.append(f"SKIPPED ({len(skipped)})")
        for item in skipped:
            lines.append(f"  {item['path']} — {item['reason']}")
    lines.append("")
    lines.append(
        "NOTE: Static checks only. Color contrast, focus order, motion and custom "
        "widgets still need manual testing with assistive technology."
    )
    return "\n".join(lines) + "\n"


def render_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def render_sarif(report: dict[str, Any]) -> str:
    rules = []
    for rule in RULES:
        rules.append(
            {
                "id": rule.id,
                "name": rule.title,
                "shortDescription": {"text": rule.title},
                "fullDescription": {"text": rule.description},
                "helpUri": "https://www.w3.org/TR/WCAG22/",
                "properties": {
                    "severity": rule.severity,
                    "wcag": list(rule.wcag),
                    "tags": [
                        "accessibility",
                        "wcag22",
                        *(f"wcag-{code}" for code in rule.wcag),
                    ],
                },
            }
        )
    results = []
    for finding in report["findings"]:
        results.append(
            {
                "ruleId": finding["rule"],
                "level": _sarif_level(finding["severity"]),
                "message": {"text": finding["message"]},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": finding["path"]},
                            "region": {
                                "startLine": finding["line"],
                                "startColumn": finding["column"],
                            },
                        }
                    }
                ],
                "partialFingerprints": {
                    "wcagwardFingerprint": finding["fingerprint"]
                },
                "properties": {
                    "severity": finding["severity"],
                    "wcag": finding["wcag"],
                    "element": finding["element"],
                },
            }
        )
    sarif = {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "wcagward",
                        "version": report["version"],
                        "informationUri": "https://github.com/llnzfr/wcagward",
                        "rules": rules,
                    }
                },
                "results": results,
                "properties": {
                    "watermark": WATERMARK,
                    "standards": report.get("standards", ["WCAG 2.2"]),
                },
            }
        ],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False) + "\n"


def render(report: dict[str, Any], fmt: str) -> str:
    if fmt == "text":
        return render_text(report)
    if fmt == "json":
        return render_json(report)
    if fmt == "sarif":
        return render_sarif(report)
    raise ValueError(f"unknown format: {fmt}")


def version_line() -> str:
    return f"wcagward {__version__} ({WATERMARK})"
