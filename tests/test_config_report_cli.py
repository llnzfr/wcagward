import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wcagward import WATERMARK, __version__  # noqa: E402
from wcagward.cli import build_parser, main  # noqa: E402
from wcagward.config import (  # noqa: E402
    CONFIG_NAME,
    ConfigError,
    default_config,
    glob_match,
    is_ignored,
    load_config,
    validate_config,
)
from wcagward.report import render, render_json, render_sarif, render_text, version_line  # noqa: E402
from wcagward.rules import RULE_IDS, RULES, SEVERITIES  # noqa: E402
from wcagward.scanner import Finding  # noqa: E402

GOOD = "<!doctype html><html lang='en'><head><title>Good</title></head><body><main><h1>Hello</h1></main></body></html>"
BROKEN = "<!doctype html><html lang='en'><head><title>Bad</title><meta name='viewport' content='user-scalable=no'></head><body><img src='x.png'><button></button></body></html>"
MODERATE = "<!doctype html><html lang='en'><head><title>Moderate</title></head><body><video src='v.mp4'></video></body></html>"


def sample_report(findings=None, disabled=None):
    findings = findings or []
    counts = {severity: 0 for severity in SEVERITIES}
    for finding in findings:
        counts[finding["severity"]] += 1
    return {
        "tool": "wcagward",
        "version": __version__,
        "watermark": WATERMARK,
        "mode": "files",
        "standards": ["WCAG 2.2"],
        "fail_on": "serious",
        "disabled_rules": disabled or [],
        "findings": findings,
        "summary": {
            "total": len(findings),
            "by_severity": counts,
            "files_scanned": 1,
            "bytes_scanned": 123,
            "skipped": [],
        },
    }


def sample_finding():
    return {
        "rule": "img-alt",
        "title": "Image has no alt attribute",
        "severity": "critical",
        "wcag": ["1.1.1"],
        "path": "index.html",
        "line": 3,
        "column": 5,
        "element": "img",
        "message": "Image has no alt attribute.",
        "fingerprint": "0123456789abcdef",
    }


class ConfigTests(unittest.TestCase):
    def test_default_config(self):
        self.assertEqual(default_config(), {"ignore": [], "disable_rules": [], "fail_on": "serious"})

    def test_validate_merges_defaults(self):
        self.assertEqual(validate_config({"ignore": ["dist/**"]}), {"ignore": ["dist/**"], "disable_rules": [], "fail_on": "serious"})
        self.assertEqual(validate_config({"fail_on": "none"})["fail_on"], "none")

    def test_validate_trims_ignore(self):
        self.assertEqual(validate_config({"ignore": ["  build  "]})["ignore"], ["build"])

    def test_validate_rejects_non_object(self):
        for value in ([], "x", 3, None):
            with self.assertRaises(ConfigError):
                validate_config(value)

    def test_validate_rejects_unknown_key(self):
        with self.assertRaisesRegex(ConfigError, "unknown config key"):
            validate_config({"ignores": []})

    def test_validate_rejects_bad_ignore(self):
        for value in ("x", [1], [""], ["  "]):
            with self.assertRaises(ConfigError):
                validate_config({"ignore": value})

    def test_validate_rejects_bad_disable_rules(self):
        for value in ("img-alt", ["nope"], [1]):
            with self.assertRaises(ConfigError):
                validate_config({"disable_rules": value})

    def test_validate_rejects_bad_fail_on(self):
        with self.assertRaises(ConfigError):
            validate_config({"fail_on": "fatal"})

    def test_load_config_defaults_when_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_config(base=Path(tmp)), default_config())

    def test_load_config_auto_discovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / CONFIG_NAME).write_text(json.dumps({"fail_on": "moderate"}), encoding="utf-8")
            self.assertEqual(load_config(base=base)["fail_on"], "moderate")

    def test_load_config_explicit_and_missing_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            explicit = base / "custom.json"
            explicit.write_text(json.dumps({"disable_rules": ["img-alt"]}), encoding="utf-8")
            self.assertEqual(load_config(str(explicit), base=base)["disable_rules"], ["img-alt"])
            with self.assertRaises(ConfigError):
                load_config(str(base / "missing.json"), base=base)
            bad = base / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(str(bad), base=base)
            (base / CONFIG_NAME).write_text('{"unknown": 1}', encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(base=base)

    def test_glob_match_variants(self):
        self.assertTrue(glob_match("dist/app.html", "dist"))
        self.assertTrue(glob_match("dist/app.html", "dist/**"))
        self.assertTrue(glob_match("pages/a/index.html", "**/index.html"))
        self.assertTrue(glob_match("pages/a/index.html", "*.html"))
        self.assertTrue(glob_match("index.html", "index.?tml"))
        self.assertTrue(glob_match("a/b/c.html", "a/**/c.html"))
        self.assertTrue(glob_match("./dist/app.html", "./dist"))
        self.assertFalse(glob_match("src/app.html", "dist/**"))
        self.assertFalse(glob_match("application.html", "app.html"))
        self.assertFalse(glob_match("x.html", ""))

    def test_is_ignored(self):
        self.assertTrue(is_ignored("tests/fixtures/a.html", ["tests/**"]))
        self.assertFalse(is_ignored("src/a.html", ["tests/**", "*.tmp"]))


class ReportTests(unittest.TestCase):
    def test_version_line(self):
        self.assertEqual(version_line(), f"wcagward {__version__} ({WATERMARK})")

    def test_render_text_with_findings(self):
        text = render_text(sample_report([sample_finding()]))
        self.assertIn(f"wcagward {__version__} (llnzfr)", text)
        self.assertIn("findings: 1 (1 critical, 0 serious, 0 moderate)", text)
        self.assertIn("[CRITICAL] img-alt — index.html:3:5 — <img> — SC 1.1.1", text)
        self.assertIn("FINDINGS (1)", text)
        self.assertIn("Static checks only", text)

    def test_render_text_no_findings(self):
        text = render_text(sample_report())
        self.assertIn("No findings.", text)
        self.assertNotIn("FINDINGS (", text)

    def test_render_text_skipped_and_disabled(self):
        report = sample_report(disabled=["img-alt"])
        report["summary"]["skipped"] = [{"path": "big.html", "reason": "too large"}]
        text = render_text(report)
        self.assertIn("disabled rules: img-alt", text)
        self.assertIn("SKIPPED (1)", text)
        self.assertIn("big.html — too large", text)

    def test_render_json_is_valid_and_preserves_findings(self):
        data = json.loads(render_json(sample_report([sample_finding()])))
        self.assertEqual(data["tool"], "wcagward")
        self.assertEqual(data["findings"][0]["rule"], "img-alt")

    def test_render_sarif_shape(self):
        sarif = json.loads(render_sarif(sample_report([sample_finding()])))
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertIn("sarif-2.1.0", sarif["$schema"])
        run = sarif["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "wcagward")
        self.assertEqual(len(run["tool"]["driver"]["rules"]), len(RULES))
        result = run["results"][0]
        self.assertEqual(result["ruleId"], "img-alt")
        self.assertEqual(result["level"], "error")
        self.assertEqual(result["partialFingerprints"]["wcagwardFingerprint"], "0123456789abcdef")
        self.assertEqual(result["locations"][0]["physicalLocation"]["region"], {"startLine": 3, "startColumn": 5})

    def test_render_sarif_level_mapping(self):
        report = sample_report()
        for severity, level in (("critical", "error"), ("serious", "error"), ("moderate", "warning")):
            finding = sample_finding()
            finding["severity"] = severity
            report["findings"] = [finding]
            sarif = json.loads(render_sarif(report))
            self.assertEqual(sarif["runs"][0]["results"][0]["level"], level)

    def test_render_dispatch_and_unknown_format(self):
        report = sample_report()
        self.assertEqual(render(report, "json"), render_json(report))
        with self.assertRaises(ValueError):
            render(report, "xml")

    def test_render_sarif_empty_results(self):
        sarif = json.loads(render_sarif(sample_report()))
        self.assertEqual(sarif["runs"][0]["results"], [])


class CliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text=None):
        out, err = io.StringIO(), io.StringIO()
        old_stdin = sys.stdin
        if stdin_text is not None:
            sys.stdin = io.StringIO(stdin_text)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(argv)
        finally:
            sys.stdin = old_stdin
        return code, out.getvalue(), err.getvalue()

    def write(self, directory: Path, name: str, text: str) -> Path:
        path = directory / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_parser_builds(self):
        parser = build_parser()
        self.assertEqual(parser.prog, "wcagward")
        with self.assertRaises(SystemExit) as ctx:
            with contextlib.redirect_stdout(io.StringIO()):
                parser.parse_args(["--version"])
        self.assertEqual(ctx.exception.code, 0)

    def test_rules_text_and_json(self):
        code, out, _ = self.run_cli(["rules"])
        self.assertEqual(code, 0)
        self.assertIn("wcagward rules (14)", out)
        self.assertIn("img-alt", out)
        code, out, _ = self.run_cli(["rules", "--json"])
        data = json.loads(out)
        self.assertEqual(len(data), len(RULES))
        self.assertEqual({item["id"] for item in data}, set(RULE_IDS))
        self.assertEqual(set(SEVERITIES), {item["severity"] for item in data})

    def test_init_writes_config_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.run_cli(["init", "--repo", tmp])
            self.assertEqual(code, 0)
            config_path = Path(tmp) / CONFIG_NAME
            self.assertEqual(json.loads(config_path.read_text(encoding="utf-8")), default_config())
            self.assertIn("wrote", out)
            code, _, err = self.run_cli(["init", "--repo", tmp])
            self.assertEqual(code, 2)
            self.assertIn("already exists", err)
            config_path.write_text('{"fail_on": "none"}', encoding="utf-8")
            code, _, _ = self.run_cli(["init", "--repo", tmp, "--force"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(config_path.read_text(encoding="utf-8")), default_config())
            code, _, err = self.run_cli(["init", "--repo", str(Path(tmp) / "missing")])
            self.assertEqual(code, 2)

    def test_scan_clean_file_exit_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), "good.html", GOOD)
            code, out, _ = self.run_cli(["scan", str(Path(tmp) / "good.html")])
            self.assertEqual(code, 0)
            self.assertIn("No findings.", out)
            self.assertIn("files scanned: 1", out)

    def test_scan_broken_file_exit_one_and_critical_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), "bad.html", BROKEN)
            code, out, _ = self.run_cli(["scan", tmp])
            self.assertEqual(code, 1)
            self.assertIn("img-alt", out)
            self.assertIn("button-name", out)
            self.assertIn("viewport-zoom", out)

    def test_scan_fail_on_thresholds(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), "mod.html", MODERATE)
            code, out, _ = self.run_cli(["scan", tmp])
            self.assertEqual(code, 0)
            self.assertIn("video-captions", out)
            code, _, _ = self.run_cli(["scan", tmp, "--fail-on", "moderate"])
            self.assertEqual(code, 1)
            code, _, _ = self.run_cli(["scan", tmp, "--fail-on", "none"])
            self.assertEqual(code, 0)

    def test_scan_json_and_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), "bad.html", BROKEN)
            target = Path(tmp) / "reports" / "out.json"
            code, out, _ = self.run_cli(["scan", tmp, "--format", "json", "--out", str(target)])
            self.assertEqual(code, 1)
            self.assertEqual(out, "")
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(data["tool"], "wcagward")
            self.assertEqual(data["mode"], "files")
            self.assertEqual(data["fail_on"], "serious")
            self.assertEqual(data["summary"]["total"], len(data["findings"]))
            self.assertTrue(any(item["rule"] == "img-alt" for item in data["findings"]))

    def test_scan_sarif(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), "bad.html", BROKEN)
            code, out, _ = self.run_cli(["scan", tmp, "--format", "sarif"])
            self.assertEqual(code, 1)
            sarif = json.loads(out)
            self.assertEqual(sarif["version"], "2.1.0")

    def test_scan_config_disable_rules_and_ignore(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.write(base, "a.html", BROKEN)
            (base / "ignored").mkdir()
            self.write(base / "ignored", "b.html", BROKEN)
            (base / CONFIG_NAME).write_text(json.dumps({"ignore": ["ignored/**"], "disable_rules": ["img-alt", "button-name", "viewport-zoom"], "fail_on": "none"}), encoding="utf-8")
            code, out, _ = self.run_cli(["scan", tmp, "--format", "json"])
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["findings"], [])
            self.assertEqual(data["summary"]["files_scanned"], 1)
            self.assertEqual(data["disabled_rules"], ["img-alt", "button-name", "viewport-zoom"])

    def test_scan_explicit_config_and_exclude(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.write(base, "keep.html", BROKEN)
            self.write(base, "skip.html", BROKEN)
            config = self.write(base, "custom.json", json.dumps({"fail_on": "none"}))
            code, out, _ = self.run_cli(["scan", tmp, "--config", str(config), "--exclude", "skip.html", "--format", "json"])
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["summary"]["files_scanned"], 1)
            self.assertTrue(data["findings"])
            self.assertTrue(all(item["path"] != "skip.html" for item in data["findings"]))

    def test_scan_stdin_text_and_json(self):
        code, out, _ = self.run_cli(["scan", "-", "--format", "json"], stdin_text=BROKEN)
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["mode"], "stdin")
        self.assertEqual(data["findings"][0]["path"], "<stdin>")
        code, _, err = self.run_cli(["scan", "-", str(Path("x.html"))], stdin_text=BROKEN)
        self.assertEqual(code, 2)
        self.assertIn("cannot be combined", err)

    def test_scan_errors_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            code, _, err = self.run_cli(["scan", str(base / "missing.html")])
            self.assertEqual(code, 2)
            self.assertIn("path not found", err)
            config = self.write(base, "bad.json", "{oops")
            code, _, err = self.run_cli(["scan", tmp, "--config", str(config)])
            self.assertEqual(code, 2)
            self.assertIn("invalid JSON", err)
            code, _, err = self.run_cli(["scan", tmp, "--config", str(base / "nope.json")])
            self.assertEqual(code, 2)
            self.assertIn("config file not found", err)

    def test_scan_no_paths_defaults_to_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            try:
                import os

                os.chdir(tmp)
                self.write(Path(tmp), "good.html", GOOD)
                code, out, _ = self.run_cli(["scan"])
                self.assertEqual(code, 0)
                self.assertIn("files scanned: 1", out)
            finally:
                os.chdir(old)

    def test_scan_stdin_with_default_config_from_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            try:
                import os

                os.chdir(tmp)
                (Path(tmp) / CONFIG_NAME).write_text(json.dumps({"fail_on": "none"}), encoding="utf-8")
                code, _, _ = self.run_cli(["scan", "-"], stdin_text=BROKEN)
                self.assertEqual(code, 0)
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
