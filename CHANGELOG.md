# Changelog

All notable changes to `wcagward` are documented here. This project follows semantic versioning.

## [1.0.0] - 2026-12-30

### Added

- Offline HTML accessibility auditor built on a small, tolerant standard-library tree builder (`html.parser`), with line and column positions for every finding.
- 14 static rules mapped to WCAG 2.2 success criteria: `html-lang`, `img-alt`, `input-label`, `button-name`, `link-name`, `document-title`, `frame-title`, `viewport-zoom`, `positive-tabindex`, `aria-hidden-focus`, `video-captions`, `table-header`, `heading-order` and `aria-ref`.
- Accessible-name heuristics for buttons, links, frames and form controls: visible text, descendant image `alt`, `aria-label`, `aria-labelledby`, wrapping/`for` labels and `title`.
- Severity levels (`critical`, `serious`, `moderate`), stable 16-hex SHA-256 fingerprints and deterministic ordering.
- `scan` command for files, directories and stdin (`-`), with ignore globs, binary/large-file skipping and `.wcagward.json` config (`ignore`, `disable_rules`, `fail_on`).
- Text, JSON and SARIF 2.1.0 reports, including rule metadata, WCAG criteria and partial fingerprints; exit codes 0 clean, 1 findings at or above the threshold, 2 usage/config error.
- `rules` and `init` commands, composite GitHub Action, CI workflow (Linux 3.11-3.14, Windows 3.12), synthetic broken-page example and README research notes with sources.

### Quality

- Automated unittest suite covering the tree builder, every rule (positive and negative cases), config validation, glob matching, scans, reports, SARIF shape and CLI exit codes.
- Runtime dependency: Python 3.11+ standard library only.
- MIT license.
