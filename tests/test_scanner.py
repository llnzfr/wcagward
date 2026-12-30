import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wcagward.dom import iter_elements, parse_html  # noqa: E402
from wcagward.scanner import (  # noqa: E402
    Finding,
    _is_focusable,
    _zoom_restriction,
    accessible_name,
    audit_document,
    scan_files,
    scan_text,
    summary_counts,
)

PAGE = "<!doctype html><html lang='en'><head><title>Test</title></head><body>{}</body></html>"


def scan(body: str, head: str = ""):
    html = f"<!doctype html><html lang='en'><head><title>Test</title>{head}</head><body>{body}</body></html>"
    return audit_document(html, "page.html")


def rule_ids(findings):
    return [finding.rule for finding in findings]


def first(findings, rule):
    return next(finding for finding in findings if finding.rule == rule)


class DocumentRuleTests(unittest.TestCase):
    def test_valid_minimal_page_has_no_findings(self):
        self.assertEqual(scan("<main><h1>Hello</h1><p>Text</p></main>"), [])

    def test_missing_html_element(self):
        findings = audit_document("<body><p>x</p></body>", "x.html")
        finding = first(findings, "html-lang")
        self.assertEqual((finding.line, finding.column, finding.element, finding.severity), (1, 1, "html", "critical"))

    def test_missing_and_empty_lang(self):
        for html in ("<html><head><title>T</title></head></html>", "<html lang=''><head><title>T</title></head></html>"):
            self.assertIn("html-lang", rule_ids(audit_document(html, "x.html")))

    def test_valid_lang_and_other_attributes_do_not_flag(self):
        findings = audit_document("<html lang='es' dir='ltr'><head><title>T</title></head></html>", "x.html")
        self.assertNotIn("html-lang", rule_ids(findings))

    def test_missing_title(self):
        finding = first(audit_document("<html lang='en'></html>", "x.html"), "document-title")
        self.assertEqual((finding.line, finding.column, finding.element), (1, 1, "title"))
        self.assertEqual(finding.severity, "serious")

    def test_empty_or_whitespace_title(self):
        for title in ("<title></title>", "<title>   </title>"):
            source = f"<html lang='en'><head>{title}</head></html>"
            finding = first(audit_document(source, "x.html"), "document-title")
            self.assertEqual(finding.element, "title")
            self.assertIn("<title>", finding.message)

    def test_valid_title_no_finding(self):
        self.assertNotIn("document-title", rule_ids(scan("<p>x</p>")))


class MediaAndFormRuleTests(unittest.TestCase):
    def test_img_missing_alt_flags(self):
        finding = first(scan("<img src='hero.png'>"), "img-alt")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("img", "critical", ("1.1.1",)))
        self.assertIn("alt", finding.message)

    def test_img_empty_alt_is_allowed(self):
        self.assertEqual(scan("<img src='decor.png' alt=''>"), [])

    def test_img_with_alt_text_is_allowed(self):
        self.assertEqual(scan("<img src='logo.png' alt='Company logo'>"), [])

    def test_img_aria_hidden_or_presentation_is_exempt(self):
        self.assertEqual(scan("<img src='a.png' aria-hidden='true'><img src='b.png' role='presentation'><img src='c.png' role='none'>"), [])

    def test_img_inside_hidden_ancestor_is_exempt(self):
        self.assertEqual(scan("<div hidden><img src='a.png'></div><div aria-hidden='true'><img src='b.png'></div>"), [])

    def test_img_inside_button_contributes_name(self):
        findings = scan("<button><img src='save.png' alt='Save'></button>")
        self.assertNotIn("button-name", rule_ids(findings))

    def test_unlabeled_input_flags(self):
        finding = first(scan("<input type='email' name='email'>"), "input-label")
        self.assertEqual((finding.element, finding.severity), ("input", "critical"))
        self.assertEqual(finding.wcag, ("3.3.2", "4.1.2"))

    def test_input_with_label_for_is_labeled(self):
        self.assertEqual(scan("<label for='email'>Email</label><input id='email' type='email'>"), [])

    def test_input_wrapped_in_label_is_labeled(self):
        self.assertEqual(scan("<label>Name <input name='name'></label>"), [])

    def test_input_with_aria_label_or_labelledby_or_title(self):
        self.assertEqual(scan("<input aria-label='Search'><span id='lbl'>City</span><input aria-labelledby='lbl'><input title='Zip'>"), [])

    def test_empty_label_does_not_label_control(self):
        self.assertIn("input-label", rule_ids(scan("<label for='x'></label><input id='x'>")))

    def test_label_for_different_id_does_not_label_control(self):
        self.assertIn("input-label", rule_ids(scan("<label for='other'>Name</label><input id='name'>")))

    def test_hidden_input_and_button_like_inputs_skipped(self):
        self.assertEqual(scan("<input type='hidden' name='csrf'><input type='submit'><input type='button'><input type='reset'><input type='image' alt='Go'>"), [])

    def test_select_and_textarea_need_labels(self):
        findings = scan("<select><option>A</option></select><textarea></textarea>")
        self.assertEqual(rule_ids(findings).count("input-label"), 2)

    def test_hidden_control_is_skipped(self):
        self.assertEqual(scan("<div hidden><input type='text'></div><input type='text' aria-hidden='true'>"), [])

    def test_empty_button_flags(self):
        finding = first(scan("<button></button>"), "button-name")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("button", "critical", ("4.1.2",)))

    def test_button_with_only_hidden_span_flags(self):
        self.assertIn("button-name", rule_ids(scan("<button><span aria-hidden='true'>X</span></button>")))

    def test_button_name_sources(self):
        body = (
            "<button>Save</button>"
            "<button aria-label='Close'></button>"
            "<span id='b'>Delete</span><button aria-labelledby='b'></button>"
            "<button title='Menu'><svg></svg></button>"
            "<button><img src='i.png' alt='Print'></button>"
        )
        self.assertNotIn("button-name", rule_ids(scan(body)))

    def test_hidden_button_is_skipped(self):
        self.assertEqual(scan("<button hidden></button><button aria-hidden='true'></button>"), [])

    def test_link_without_name_flags(self):
        finding = first(scan("<a href='/home'><svg></svg></a>"), "link-name")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("a", "critical", ("2.4.4", "4.1.2")))

    def test_link_without_href_is_not_flagged_as_link(self):
        self.assertEqual(scan("<a name='anchor'></a><a></a>"), [])

    def test_link_name_sources(self):
        body = (
            "<a href='/'>Home</a>"
            "<a href='/x' aria-label='Open settings'></a>"
            "<a href='/y'><img src='x.png' alt='Docs'></a>"
            "<a href='/z' title='Profile'><i></i></a>"
        )
        self.assertNotIn("link-name", rule_ids(scan(body)))

    def test_hidden_link_is_skipped(self):
        self.assertEqual(scan("<a href='/' hidden></a><a href='/' aria-hidden='true'></a>"), [])

    def test_iframe_without_name_flags(self):
        finding = first(scan("<iframe src='https://example.test'></iframe>"), "frame-title")
        self.assertEqual((finding.element, finding.severity), ("iframe", "serious"))

    def test_iframe_name_sources(self):
        self.assertEqual(scan("<iframe title='Map' src='x'></iframe><iframe aria-label='Video' src='y'></iframe>"), [])

    def test_hidden_iframe_is_skipped(self):
        self.assertEqual(scan("<iframe src='x' hidden></iframe>"), [])

    def test_video_without_captions_flags(self):
        finding = first(scan("<video src='v.mp4'></video>"), "video-captions")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("video", "moderate", ("1.2.2",)))

    def test_video_with_captions_track_is_allowed(self):
        self.assertEqual(scan("<video src='v.mp4'><track kind='captions' src='c.vtt'></video>"), [])

    def test_video_with_only_subtitles_track_flags(self):
        self.assertIn("video-captions", rule_ids(scan("<video><track kind='subtitles' src='s.vtt'></video>")))

    def test_hidden_video_is_skipped(self):
        self.assertEqual(scan("<div hidden><video></video></div>"), [])

    def test_data_table_without_th_flags(self):
        finding = first(scan("<table><tr><td>1</td><td>2</td></tr></table>"), "table-header")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("table", "moderate", ("1.3.1",)))

    def test_table_with_th_is_allowed(self):
        self.assertEqual(scan("<table><tr><th>Name</th></tr><tr><td>A</td></tr></table>"), [])

    def test_layout_table_role_presentation_is_skipped(self):
        self.assertEqual(scan("<table role='presentation'><tr><td>layout</td></tr></table><table role='none'><tr><td>x</td></tr></table>"), [])

    def test_empty_table_is_ignored(self):
        self.assertEqual(scan("<table></table>"), [])


class OtherRuleTests(unittest.TestCase):
    def test_missing_viewport_meta_is_not_flagged(self):
        self.assertNotIn("viewport-zoom", rule_ids(scan("<p>x</p>")))

    def test_zoom_restriction_variants_flag(self):
        for content in ("width=device-width, user-scalable=no", "user-scalable=0", "maximum-scale=1", "maximum-scale=1.5", "initial-scale=1; maximum-scale=1.0"):
            findings = scan("", f"<meta name='viewport' content='{content}'>")
            self.assertIn("viewport-zoom", rule_ids(findings), content)

    def test_permissive_viewport_is_allowed(self):
        for content in ("width=device-width, initial-scale=1", "maximum-scale=2", "user-scalable=yes, maximum-scale=5"):
            findings = scan("", f"<meta name='viewport' content='{content}'>")
            self.assertNotIn("viewport-zoom", rule_ids(findings), content)

    def test_non_viewport_meta_is_ignored_and_helper_works(self):
        self.assertEqual(scan("", "<meta name='description' content='user-scalable=no'>"), [])
        self.assertEqual(_zoom_restriction("user-scalable=YES"), "")
        self.assertEqual(_zoom_restriction("maximum-scale=abc"), "")
        self.assertEqual(_zoom_restriction("maximum-scale=1"), "maximum-scale=1")

    def test_positive_tabindex_flags(self):
        finding = first(scan("<div tabindex='2'>x</div>"), "positive-tabindex")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("div", "serious", ("2.4.3",)))

    def test_zero_negative_and_invalid_tabindex_are_allowed(self):
        self.assertEqual(scan("<div tabindex='0'>a</div><span tabindex='-1'>b</span><i tabindex='abc'>c</i>"), [])

    def test_aria_hidden_with_focusable_descendant_flags(self):
        finding = first(scan("<div aria-hidden='true'><button>Go</button></div>"), "aria-hidden-focus")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("div", "serious", ("4.1.2",)))
        self.assertIn("button", finding.message)

    def test_aria_hidden_with_focusable_variants(self):
        for inner in ("<a href='/'>x</a>", "<input type='text'>", "<span tabindex='0'>x</span>", "<div contenteditable>x</div>", "<iframe title='f'></iframe>"):
            findings = scan(f"<section aria-hidden='true'>{inner}</section>")
            self.assertIn("aria-hidden-focus", rule_ids(findings), inner)

    def test_aria_hidden_with_non_focusable_or_disabled_is_allowed(self):
        body = (
            "<div aria-hidden='true'><span>text</span><button disabled>x</button>"
            "<a>x</a><input type='hidden'><span tabindex='-1'>x</span>"
            "<span contenteditable='false'>x</span></div>"
        )
        self.assertEqual(scan(body), [])

    def test_is_focusable_helper(self):
        root = parse_html("<a href='/'>a</a><a>b</a><input type='hidden'><input disabled><button tabindex='0'>c</button>")
        nodes = list(iter_elements(root))
        self.assertEqual([_is_focusable(node) for node in nodes], [True, False, False, False, True])

    def test_heading_order_jump_flags(self):
        finding = first(scan("<h1>Title</h1><h3>Skip</h3>"), "heading-order")
        self.assertEqual((finding.element, finding.severity, finding.wcag), ("h3", "moderate", ("1.3.1",)))
        self.assertIn("h1 to h3", finding.message)

    def test_heading_order_valid_and_going_back_up(self):
        self.assertEqual(scan("<h1>A</h1><h2>B</h2><h3>C</h3><h2>D</h2><h1>E</h1>"), [])

    def test_heading_order_ignores_hidden_headings(self):
        self.assertEqual(scan("<h1>A</h1><div hidden><h3>Hidden</h3></div><h2>B</h2>"), [])

    def test_heading_first_at_h2_is_not_flagged(self):
        self.assertEqual(scan("<h2>Section</h2><h3>Sub</h3>"), [])

    def test_aria_ref_missing_id_flags(self):
        finding = first(scan("<div aria-labelledby='nope'>x</div>"), "aria-ref")
        self.assertEqual((finding.element, finding.severity), ("div", "moderate"))
        self.assertIn("aria-labelledby=nope", finding.message)

    def test_aria_ref_other_attributes_and_multiple_missing(self):
        body = (
            "<div aria-describedby='a b'>x</div>"
            "<div aria-controls='c'></div>"
            "<div aria-owns='d'></div>"
            "<div aria-activedescendant='e'></div>"
        )
        self.assertEqual(rule_ids(scan(body)).count("aria-ref"), 4)

    def test_aria_ref_existing_ids_allowed(self):
        body = "<span id='a'>A</span><span id='b'>B</span><p aria-labelledby='a b' aria-describedby='a'>x</p>"
        self.assertEqual(scan(body), [])

    def test_accessible_name_helper(self):
        root = parse_html("<span id='l'>Label</span><button aria-labelledby='l'>Ignored</button><button>Visible</button><iframe title='Frame'></iframe>")
        elements = list(iter_elements(root))
        id_map = {node.get("id"): node for node in elements if node.get("id")}
        button_labelled, button_visible, iframe = elements[1], elements[2], elements[3]
        self.assertEqual(accessible_name(button_labelled, id_map), "Label")
        self.assertEqual(accessible_name(button_visible, id_map), "Visible")
        self.assertEqual(accessible_name(iframe, id_map), "Frame")


class ScanningTests(unittest.TestCase):
    def test_findings_are_sorted_by_severity_then_position_and_have_fingerprints(self):
        findings = scan("<div tabindex='1'>x</div><img src='a.png'><button></button>")
        self.assertEqual(findings[0].severity, "critical")
        self.assertEqual(findings[-1].severity, "serious")
        for finding in findings:
            self.assertEqual(len(finding.fingerprint), 16)
            int(finding.fingerprint, 16)
        again = scan("<div tabindex='1'>x</div><img src='a.png'><button></button>")
        self.assertEqual([f.fingerprint for f in findings], [f.fingerprint for f in again])

    def test_finding_as_dict_contains_expected_keys(self):
        finding = scan("<img src='a.png'>")[0]
        payload = finding.as_dict()
        self.assertEqual(payload["rule"], "img-alt")
        self.assertEqual(payload["wcag"], ["1.1.1"])
        self.assertEqual(payload["path"], "page.html")
        self.assertEqual(payload["severity"], "critical")

    def test_summary_counts(self):
        findings = scan("<img src='a.png'><button></button><div tabindex='1'>x</div>")
        counts = summary_counts(findings)
        self.assertEqual(counts["critical"], 2)
        self.assertEqual(counts["serious"], 1)
        self.assertEqual(counts["moderate"], 0)

    def test_scan_text_filters_disabled_rules_and_tracks_bytes(self):
        source = "<html lang='en'><head><title>T</title></head><body><img src='a.png'><div tabindex='1'>x</div></body></html>"
        result = scan_text(source, "x.html", disabled=frozenset({"img-alt"}))
        self.assertEqual([f.rule for f in result.findings], ["positive-tabindex"])
        self.assertEqual(result.files_scanned, 1)
        self.assertEqual(result.bytes_scanned, len(source.encode("utf-8")))

    def test_scan_text_default_path_is_stdin(self):
        result = scan_text("<html lang='en'><head><title>T</title></head><body><img src='x'></body></html>")
        self.assertEqual(result.findings[0].path, "<stdin>")

    def test_scan_files_directory_filters_extensions_skips_dirs_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "good.html").write_text(PAGE.format("<main><h1>Ok</h1></main>"), encoding="utf-8")
            (root / "bad.htm").write_text(PAGE.format("<img src='x.png'>"), encoding="utf-8")
            (root / "notes.txt").write_text("<img src='ignored'>", encoding="utf-8")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "dep.html").write_text("<img src='x'>", encoding="utf-8")
            nested = root / "pages" / "sub"
            nested.mkdir(parents=True)
            (nested / "index.html").write_text(PAGE.format("<button></button>"), encoding="utf-8")
            (root / "binary.html").write_bytes(b"\x00\x01\x02")
            (root / "huge.html").write_bytes(b"a" * (2 * 1024 * 1024 + 5))
            result = scan_files(root)
            self.assertEqual(result.files_scanned, 3)
            self.assertEqual(sorted(f.path for f in result.findings), ["bad.htm", "pages/sub/index.html"])
            reasons = dict(result.skipped)
            self.assertEqual(reasons["binary.html"], "binary")
            self.assertEqual(reasons["huge.html"], "too large")
            self.assertNotIn("notes.txt", reasons)
            self.assertFalse(any("node_modules" in f.path for f in result.findings))

    def test_scan_files_applies_ignore_patterns_and_disabled_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "keep.html").write_text(PAGE.format("<img src='x'><div tabindex='1'>x</div>"), encoding="utf-8")
            (root / "skip.html").write_text(PAGE.format("<img src='y'>"), encoding="utf-8")
            (root / "generated").mkdir()
            (root / "generated" / "g.html").write_text(PAGE.format("<img src='z'>"), encoding="utf-8")
            result = scan_files(root, ignores=["skip.html", "generated/**"], disabled=frozenset({"img-alt"}))
            self.assertEqual(result.files_scanned, 1)
            self.assertEqual([f.rule for f in result.findings], ["positive-tabindex"])

    def test_scan_files_explicit_target_and_non_html_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.html").write_text(PAGE.format("<img src='x'>"), encoding="utf-8")
            (root / "readme.txt").write_text("x", encoding="utf-8")
            result = scan_files(root, target_paths=["a.html", "readme.txt"])
            self.assertEqual(result.files_scanned, 1)
            self.assertEqual(result.skipped, [("readme.txt", "not html")])
            self.assertEqual(result.findings[0].rule, "img-alt")

    def test_scan_files_missing_paths_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                scan_files(Path(tmp) / "missing")
            with self.assertRaises(FileNotFoundError):
                scan_files(Path(tmp), target_paths=["missing.html"])

    def test_scan_files_ignores_directory_by_name_and_accepts_absolute_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dist").mkdir()
            (root / "dist" / "app.html").write_text(PAGE.format("<img src='x'>"), encoding="utf-8")
            (root / "app.html").write_text(PAGE.format("<img src='x'>"), encoding="utf-8")
            result = scan_files(root, ignores=["dist"])
            self.assertEqual([f.path for f in result.findings], ["app.html"])
            target = (root / "app.html").resolve()
            result2 = scan_files(root, target_paths=[str(target)])
            self.assertEqual([f.path for f in result2.findings], ["app.html"])


if __name__ == "__main__":
    unittest.main()
