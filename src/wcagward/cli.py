"""Command line interface for wcagward."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Sequence

from . import WATERMARK, __version__
from .config import (
    CONFIG_NAME,
    ConfigError,
    default_config,
    load_config,
)
from .report import FORMATS, render, version_line
from .rules import FAIL_ON_VALUES, RULES, SEVERITIES, SEVERITY_RANK
from .scanner import Finding, ScanResult, scan_files, scan_text, summary_counts


def _build_report(
    result: ScanResult,
    *,
    mode: str,
    fail_on: str,
    disabled_rules: list[str],
) -> dict[str, Any]:
    counts = summary_counts(result.findings)
    return {
        "tool": "wcagward",
        "version": __version__,
        "watermark": WATERMARK,
        "mode": mode,
        "standards": ["WCAG 2.2"],
        "fail_on": fail_on,
        "disabled_rules": disabled_rules,
        "findings": [finding.as_dict() for finding in result.findings],
        "summary": {
            "total": len(result.findings),
            "by_severity": counts,
            "files_scanned": result.files_scanned,
            "bytes_scanned": result.bytes_scanned,
            "skipped": [
                {"path": path, "reason": reason} for path, reason in result.skipped
            ],
        },
        "disclaimer": (
            "Static analysis only. Color contrast, computed styles, focus order, "
            "motion and custom widgets require manual testing."
        ),
    }


def _emit(text: str, out: str | None) -> None:
    if out:
        target = Path(out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)


def _fails(findings: list[Finding], fail_on: str) -> bool:
    if fail_on == "none":
        return False
    threshold = SEVERITY_RANK[fail_on]
    return any(SEVERITY_RANK[finding.severity] >= threshold for finding in findings)


def _cmd_scan(args: argparse.Namespace) -> int:
    raw_paths = list(args.paths or [])
    if raw_paths and raw_paths[0] == "-":
        if len(raw_paths) > 1:
            raise ValueError("stdin ('-') cannot be combined with other paths")
        base = Path.cwd()
    elif raw_paths:
        first = Path(raw_paths[0])
        base = first if first.is_dir() else first.parent
        if not first.exists():
            raise FileNotFoundError(f"path not found: {raw_paths[0]}")
    else:
        base = Path.cwd()
    config = load_config(args.config, base=base)
    fail_on = args.fail_on or config["fail_on"]
    disabled = frozenset(config["disable_rules"])
    ignores = [*config["ignore"], *(args.exclude or [])]

    if raw_paths == ["-"]:
        result = scan_text(sys.stdin.read(), path="<stdin>", disabled=disabled)
        mode = "stdin"
    else:
        paths = raw_paths or ["."]
        total = ScanResult()
        for raw in paths:
            candidate = Path(raw)
            if not candidate.exists():
                raise FileNotFoundError(f"path not found: {raw}")
            if candidate.is_dir():
                piece = scan_files(candidate, ignores=ignores, disabled=disabled)
            else:
                piece = scan_files(
                    candidate.parent,
                    target_paths=[candidate.name],
                    ignores=ignores,
                    disabled=disabled,
                )
            total.extend(piece)
        total.findings.sort(
            key=lambda item: (
                -SEVERITY_RANK[item.severity],
                item.path,
                item.line,
                item.column,
                item.rule,
            )
        )
        result = total
        mode = "files"

    report = _build_report(
        result,
        mode=mode,
        fail_on=fail_on,
        disabled_rules=list(config["disable_rules"]),
    )
    _emit(render(report, args.format), args.out)
    return 1 if _fails(result.findings, fail_on) else 0


def _cmd_rules(args: argparse.Namespace) -> int:
    if args.json:
        payload = [
            {
                "id": rule.id,
                "title": rule.title,
                "severity": rule.severity,
                "wcag": list(rule.wcag),
                "description": rule.description,
            }
            for rule in RULES
        ]
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return 0
    lines = [f"wcagward rules ({len(RULES)})"]
    for severity in SEVERITIES:
        for rule in RULES:
            if rule.severity != severity:
                continue
            wcag = ", ".join(f"SC {code}" for code in rule.wcag)
            lines.append(
                f"  [{rule.severity.upper():8s}] {rule.id} — {rule.title} ({wcag})"
            )
            lines.append(f"           {rule.description}")
    return _print_lines(lines)


def _print_lines(lines: list[str]) -> int:
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    target_dir = Path(args.repo)
    if not target_dir.is_dir():
        raise ConfigError(f"repository directory not found: {target_dir}")
    target = target_dir / CONFIG_NAME
    if target.exists() and not args.force:
        raise ConfigError(f"{target} already exists (use --force to overwrite)")
    target.write_text(
        json.dumps(default_config(), indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    sys.stdout.write(f"wrote {target}\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wcagward",
        description=(
            "Offline static accessibility auditor for HTML pages: 14 rules mapped "
            "to WCAG 2.2 success criteria."
        ),
    )
    parser.add_argument("--version", action="version", version=version_line())
    sub = parser.add_subparsers(dest="command")

    scan = sub.add_parser("scan", help="scan HTML files or a directory")
    scan.add_argument("paths", nargs="*", help="files/directories, or - for stdin")
    scan.add_argument("--format", choices=FORMATS, default="text")
    scan.add_argument("--out", help="write the report to a file")
    scan.add_argument("--fail-on", choices=FAIL_ON_VALUES, default=None)
    scan.add_argument("--config", help=f"path to a config file (default {CONFIG_NAME})")
    scan.add_argument(
        "--exclude", action="append", default=[], help="glob to skip (repeatable)"
    )
    scan.set_defaults(func=_cmd_scan)

    rules = sub.add_parser("rules", help="list rules")
    rules.add_argument("--json", action="store_true")
    rules.set_defaults(func=_cmd_rules)

    init = sub.add_parser("init", help=f"write a starter {CONFIG_NAME}")
    init.add_argument("--repo", default=".")
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=_cmd_init)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args))
    except (ConfigError, ValueError, OSError) as exc:
        sys.stderr.write(f"wcagward: error: {exc}\n")
        return 2


def version() -> str:
    return f"wcagward {__version__} ({WATERMARK})"
