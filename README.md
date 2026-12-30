<p align="center">
  <img src="assets/banner.svg" alt="wcagward banner" width="100%">
</p>

<div align="center">

[![CI](https://github.com/llnzfr/wcagward/actions/workflows/ci.yml/badge.svg)](https://github.com/llnzfr/wcagward/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-2dd4bf.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-38bdf8.svg)](pyproject.toml)
[![WCAG 2.2](https://img.shields.io/badge/WCAG-2.2-0f766e.svg)](https://www.w3.org/TR/WCAG22/)
[![Version](https://img.shields.io/badge/version-1.0.0-0f766e.svg)](CHANGELOG.md)

</div>

# wcagward

`wcagward` is an offline, dependency-free static accessibility auditor for HTML
pages. It reads HTML files with a small tolerant parser, runs 14 checks mapped to
WCAG 2.2 success criteria, and reports findings with stable fingerprints in text,
JSON or SARIF 2.1.0. It is a fast first pass for CI and pull requests — not a
replacement for manual testing with assistive technology.

```text
HTML files ──▶ tolerant tree builder ──▶ 14 rule checks ──▶ findings + fingerprints
                                                             ├── text
                                                             ├── JSON
                                                             └── SARIF 2.1.0
```

## Why this exists

The WebAIM Million 2026 report audited 1,000,000 home pages and detected
56,114,377 accessibility errors — an average of **56.1 errors per page**, 10.1%
more than in 2025. Six issue types accounted for 96% of all errors:

| Issue detected by WebAIM Million 2026 | Pages affected |
| --- | ---: |
| Low contrast text | 83.9% (up from 79.1% in 2025) |
| Missing alternative text for images | 53.1% |
| Missing form labels | 51.0% |
| Empty links | 46.3% |
| Empty buttons | 30.6% |
| Missing document language | 13.5% |

The report also found that 16.2% of all home page images (10.8 per page on
average) had no alternative text, 87.3% of pages declared a document language,
and 82.7% of pages used ARIA — with 133,589,803 ARIA attributes in total (more
than 133 per page). Pages that used ARIA averaged 59.1 errors versus 42 on pages
without ARIA.

Most of those errors are structural and can be found without a browser.
`wcagward` targets the static subset: missing `alt`, missing form labels, empty
buttons and links, missing language and title, ARIA references to missing ids,
focusable content inside `aria-hidden`, zoom-blocking viewport tags, positive
`tabindex`, missing captions tracks, tables without headers and skipped heading
levels. Low contrast needs computed colors and CSS, so v1.0.0 deliberately does
not report contrast findings. See [Limits](#design-and-limits).

The 2026 audits and legal context also matter:

- **WCAG 2.2** became a W3C Recommendation on 12 December 2024. It removes
  Success Criterion 4.1.1 Parsing and adds 2.4.11, 2.4.12, 2.4.13, 2.5.7,
  2.5.8 (Target Size Minimum, 24×24 CSS px), 3.2.6, 3.3.7, 3.3.8 and 3.3.9.
  `wcagward` maps each rule to the relevant criteria; target size needs layout
  geometry, so it is not checked in this release.
- **European Accessibility Act (EAA)**: the European Commission page notes that
  Member States had to incorporate the Act into national law by June 2022. This
  tool does not decide legal compliance; use it as one input to an accessibility
  program.
- **ARIA in HTML** (W3C) describes when ARIA attributes are appropriate. That
  is why `wcagward` treats `aria-hidden="true"` as an exemption for decorative
  images, but still flags focusable descendants inside `aria-hidden` containers.

Sources and access dates are in [Research notes](#research-notes).

## What it checks

| Rule | Severity | WCAG 2.2 SC | Triggers | Exemptions / notes |
| --- | --- | --- | --- | --- |
| `html-lang` | critical | 3.1.1 | No `<html>` element, or `lang` missing/empty | Any non-empty `lang` value passes |
| `img-alt` | critical | 1.1.1 | `<img>` has no `alt` attribute | `alt=""` passes; hidden elements, `aria-hidden="true"` and `role="presentation"`/`"none"` are skipped |
| `input-label` | critical | 3.3.2, 4.1.2 | `input` (not hidden/submit/button/reset/image), `select` or `textarea` has no label | `<label for>`, wrapping `<label>`, `aria-label`, `aria-labelledby`, or `title` passes |
| `button-name` | critical | 4.1.2 | `<button>` has no accessible name | Text, descendant image `alt`, `aria-label`, `aria-labelledby` or `title` passes |
| `link-name` | critical | 2.4.4, 4.1.2 | `<a href>` has no accessible name | Same name sources as buttons; hidden links skipped |
| `document-title` | serious | 2.4.2 | No `<title>` or empty `<title>` | First `<title>` is checked |
| `frame-title` | serious | 4.1.2 | `<iframe>` has no accessible name | `title`, `aria-label`, `aria-labelledby` or text passes |
| `viewport-zoom` | serious | 1.4.4 | Viewport meta has `user-scalable=no`/`0`/`none`/`false` or `maximum-scale` below 2 | `maximum-scale=2` or more passes |
| `positive-tabindex` | serious | 2.4.3 | Any `tabindex` integer greater than 0 | `0`, `-1` and non-integers are ignored |
| `aria-hidden-focus` | serious | 4.1.2 | `aria-hidden="true"` contains a focusable descendant | Hidden/disabled controls, `tabindex="-1"`, non-editable `contenteditable="false"` pass |
| `video-captions` | moderate | 1.2.2 | `<video>` has no descendant `<track kind="captions">` | `kind="subtitles"` alone does not pass |
| `table-header` | moderate | 1.3.1 | Table has `<td>` cells but no `<th>` cells | Tables with `role="presentation"`/`"none"` skipped |
| `heading-order` | moderate | 1.3.1 | Heading level jumps by more than one (for example h1 → h3) | Hidden headings ignored; decreasing levels allowed |
| `aria-ref` | moderate | 1.3.1, 4.1.2 | `aria-labelledby`, `aria-describedby`, `aria-controls`, `aria-owns` or `aria-activedescendant` references a missing id | Existing ids in the same document pass |

All 14 rules are static heuristics. Check the [design and limits](#design-and-limits)
before treating a clean report as proof of accessibility.

## Install

`wcagward` needs Python 3.11 or newer and has **no runtime dependencies**.

```bash
git clone https://github.com/llnzfr/wcagward.git
cd wcagward
python -m pip install .
wcagward --version
# wcagward 1.0.0 (llnzfr)
```

From a checkout without installing:

```bash
PYTHONPATH=src python -m wcagward --version
```

## Quick start

```bash
# Scan a directory
wcagward scan examples/broken_page

# Machine-readable reports
wcagward scan examples/broken_page --format json --out wcagward.json --fail-on none
wcagward scan examples/broken_page --format sarif --out wcagward.sarif --fail-on none

# Scan HTML from stdin
cat page.html | wcagward scan - --format json

# List rules and create a config
wcagward rules
wcagward rules --json
wcagward init --repo .
```

The included example has 10 intentional findings (4 critical, 3 serious,
3 moderate), so `wcagward scan examples/broken_page` exits with code 1:

```text
wcagward 1.0.0 (llnzfr)
mode: files · files scanned: 1 · findings: 10 (4 critical, 3 serious, 3 moderate)

FINDINGS (10)
  [CRITICAL] img-alt — index.html:16:5 — <img> — SC 1.1.1
           Image has no alt attribute; add alt text, or alt="" when the image is decorative.
  [CRITICAL] input-label — index.html:18:7 — <input> — SC 3.3.2, 4.1.2
           <input> has no associated label, aria-label, aria-labelledby or title.
  ...
NOTE: Static checks only. Color contrast, focus order, motion and custom widgets still need manual testing with assistive technology.
```

## Configuration

Create `.wcagward.json` in the scanned directory (or pass `--config path`):

```json
{
  "ignore": ["dist/**", "vendor/**", "**/legacy/**"],
  "disable_rules": ["heading-order"],
  "fail_on": "serious"
}
```

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `ignore` | list of glob strings | `[]` | Paths skipped during directory scans; matched against the relative path and the basename. `dir` matches `dir/...`, `dir/**` matches its contents, and `*` matches across `/`. |
| `disable_rules` | list of rule ids | `[]` | Rules not evaluated. Unknown ids are rejected. |
| `fail_on` | `critical`, `serious`, `moderate`, `none` | `serious` | Lowest severity that makes the command exit 1. |

Precedence and lookup:

- `--config PATH` loads an explicit file and fails with exit code 2 if missing or invalid.
- Without `--config`, `wcagward` looks for `.wcagward.json` in the base directory:
  the scanned directory, the parent directory of a scanned file, or the current
  directory for stdin / no paths.
- `--fail-on` overrides the config value.
- `--exclude GLOB` adds ignore patterns (repeatable).

## Reports and exit codes

| Format | Contents |
| --- | --- |
| `text` (default) | Human-readable summary, findings with severity, rule, path:line:column, element and WCAG criteria, skipped files and a manual-testing note |
| `json` | `tool`, `version`, `watermark`, `mode`, `standards`, `fail_on`, `disabled_rules`, `findings[]`, `summary` (`total`, `by_severity`, `files_scanned`, `bytes_scanned`, `skipped`), `disclaimer` |
| `sarif` | SARIF 2.1.0 with all rule definitions, WCAG tags, locations, levels (`error` for critical/serious, `warning` for moderate) and `partialFingerprints.wcagwardFingerprint` |

Each finding has `rule`, `title`, `severity`, `wcag`, `path`, `line`, `column`,
`element`, `message` and a 16-hex SHA-256 `fingerprint` derived from the rule,
path, position and element tag.

| Exit code | Meaning |
| ---: | --- |
| 0 | Scan completed and no finding is at or above `fail_on` (or `fail_on` is `none`) |
| 1 | At least one finding is at or above `fail_on` |
| 2 | Usage, config, or file error |

`--out FILE` writes the report to a file (creating parent directories) and
prints nothing to stdout. Findings are sorted by severity, then path, line,
column and rule id. Files with a NUL byte in the first 8 KiB are reported as
skipped (`binary`); HTML files above 2 MiB are skipped (`too large`).

## GitHub Actions

Use the composite action in a workflow:

```yaml
name: Accessibility
on: [pull_request]
permissions:
  contents: read
jobs:
  wcagward:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - uses: llnzfr/wcagward@v1
        with:
          path: public
          format: sarif
          output: wcagward.sarif
          fail-on: serious
```

The repository's [CI workflow](.github/workflows/ci.yml) runs the unittest
suite on Linux with Python 3.11–3.14 plus Windows with Python 3.12, and a CLI
smoke test against `examples/broken_page`.

## Design and limits

- **No browser and no JavaScript.** HTML is parsed by a small tolerant tree
  builder on top of `html.parser`. It handles void elements, unclosed list
  items, paragraphs, table cells and mismatched end tags, but it is not a full
  HTML5 tree-construction implementation and does not run scripts.
- **No computed styles.** Color contrast (the top WebAIM issue), focus
  indicators, visibility from CSS, reflow, text spacing, motion and target size
  are not evaluated. An element hidden only through CSS is still analyzed.
- **Accessible-name checks are presence checks.** `aria-label`, `aria-labelledby`
  (resolved against ids in the document), visible text, descendant image `alt`
  and `title` are accepted. The exact name, duplicate names and label quality
  are not judged.
- **`input-label` accepts `title`.** Some audit tools do not. This is a
  deliberate lenient choice for legacy pages; remove that fallback in your
  process if your policy requires a visible label.
- **ARIA checks are structural.** `aria-hidden-focus` checks standard focusable
  elements plus non-negative `tabindex` and editable `contenteditable`.
  `aria-ref` checks five id-reference attributes. Full ARIA role/state
  validation is out of scope.
- **Video captions are assumed from `<track kind="captions">`.** Caption
  quality, live audio, audio descriptions and transcripts are not checked.
- **Heading order is a heuristic in document order.** Hidden headings are
  skipped and the first heading may be any level. Layout headings and multiple
  sections can produce false positives or negatives.
- **Tables:** nested tables can affect the `<th>`/`<td>` heuristic; give layout
  tables `role="presentation"` when appropriate.
- **Not legal advice or certification.** Automated tools detect only part of
  accessibility barriers. Test with a keyboard, screen reader and zoom, and
  include people with disabilities.

## Development

Requirements: Python 3.11+ only (standard library at runtime and for tests).

```bash
# Run the test suite (123 tests)
PYTHONPATH=src python -m unittest discover -s tests -v

# Run the CLI without installing
PYTHONPATH=src python -m wcagward scan examples/broken_page --fail-on none
PYTHONPATH=src python -m wcagward rules --json

# Build a wheel/sdist if you have build tooling
python -m pip install build
python -m build
```

Project layout:

```text
wcagward/
├── action.yml                 composite GitHub Action
├── examples/broken_page/      intentional 10-finding demo page
├── src/wcagward/
│   ├── cli.py                 scan, rules, init and exit codes
│   ├── config.py              .wcagward.json validation and glob matching
│   ├── dom.py                 tolerant HTML tree builder and text helpers
│   ├── report.py              text, JSON and SARIF 2.1.0 rendering
│   ├── rules.py               14-rule catalog
│   └── scanner.py             rule checks and file scanning
└── tests/                     unittest suite
```

## Research notes

Research collected on **2026-12-30** from these primary sources:

1. **WebAIM — The WebAIM Million (2026 report)**
   <https://webaim.org/projects/million/> (accessed 2026-12-30).
   Reported 1,000,000 home pages, 56,114,377 errors, 56.1 errors per page
   (+10.1% vs 2025); low contrast 83.9% (up from 79.1%); missing image alt
   53.1%; missing form labels 51.0%; empty links 46.3%; empty buttons 30.6%;
   missing document language 13.5%; 16.2% of images (10.8/page) missing alt;
   87.3% of pages with language; 82.7% using ARIA with 133,589,803 ARIA
   attributes (133/page); 59.1 average errors on ARIA pages vs 42 without.
   *Design use:* chose static rules for the top structural errors. Contrast was
   left out because it needs rendered CSS colors.
2. **W3C — Web Content Accessibility Guidelines (WCAG) 2.2**, W3C
   Recommendation 12 December 2024, <https://www.w3.org/TR/WCAG22/> and
   <https://www.w3.org/TR/2024/REC-WCAG22-20241212/> (accessed 2026-12-30).
   *Design use:* criterion mapping per rule; 4.1.1 Parsing is removed in WCAG
   2.2; new criteria 2.4.11–2.4.13, 2.5.7, 2.5.8, 3.2.6, 3.3.7–3.3.9 were
   reviewed. 2.5.8 (Target Size Minimum, 24×24 CSS px) is not checked in v1.0.0
   because it needs layout geometry.
3. **W3C — ARIA in HTML**, <https://www.w3.org/TR/html-aria/> (accessed
   2026-12-30). *Design use:* guidance for ARIA usage and why decorative
   `aria-hidden` images are exempt from `img-alt` while focusable descendants
   of `aria-hidden` containers are flagged.
4. **European Commission — European Accessibility Act (EAA)**,
   <https://commission.europa.eu/strategy-and-policy/policies/justice-and-fundamental-rights/disability/european-accessibility-act-eaa_en>
   (accessed 2026-12-30). The page states that Member States had to incorporate
   the Act into national law by June 2022 and that the Commission monitors
   transposition. *Design use:* context for why teams need an accessibility
   gate; no legal conclusions are drawn and no application date is asserted
   here beyond the cited transposition statement.

No third-party code, datasets or rules were copied. The rule set and messages
are original implementations of publicly documented WCAG success criteria.

## Roadmap

- [ ] Optional color-contrast heuristic (clearly marked as non-authoritative,
      since computed CSS and cascade are out of scope)
- [ ] Duplicate `id` detection and more ARIA state checks
- [ ] Baseline / fingerprint suppression file for gradual adoption
- [ ] Per-rule severity overrides in `.wcagward.json`
- [ ] HTML report output and a pre-commit hook helper
- [ ] More WCAG 2.2 criteria where static HTML evidence is reliable

## Support

If `wcagward` saves you time, you can support development at
[7owy.fun](https://7owy.fun) or send crypto to:

- **BTC:** `bc1qnj5js9852vjmumhcdaha4mnhc7xts35s72cgwj`
- **ETH:** `0x4d294f2d6Aa0561c57BaBF7Bb232F51cC478Ccbe`
- **SOL:** `2td52UovFixDkG745QpEkVZaACpBnH1EdDWKej9oihLy`

## Links

- Repository: <https://github.com/llnzfr/wcagward>
- Issues: <https://github.com/llnzfr/wcagward/issues>
- Changelog: [CHANGELOG.md](CHANGELOG.md)
- License: [MIT](LICENSE)

Built by **llnzfr** · watermark `llnzfr` · v1.0.0
