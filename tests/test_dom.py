import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wcagward.dom import (  # noqa: E402
    is_hidden,
    iter_elements,
    parse_html,
    text_content,
    walk,
)


class DomTests(unittest.TestCase):
    def test_builds_basic_tree_and_text(self):
        root = parse_html("<html lang='en'><head><title>Hi</title></head><body><p>Hello</p></body></html>")
        self.assertEqual([node.tag for node in walk(root)][:4], ["html", "head", "title", "body"])
        self.assertEqual(text_content(next(iter_elements(root, "title"))), "Hi")
        self.assertEqual(text_content(next(iter_elements(root, "p"))), "Hello")

    def test_attribute_names_are_lowercased_and_valueless_is_empty(self):
        root = parse_html("<input DISABLED type=text>")
        node = next(iter_elements(root, "input"))
        self.assertTrue(node.has("disabled"))
        self.assertEqual(node.get("disabled"), "")
        self.assertEqual(node.get("type"), "text")
        self.assertFalse(node.has("missing"))

    def test_void_elements_do_not_capture_following_elements(self):
        root = parse_html("<div><img src='a.png'><p>after</p><br><span>x</span></div>")
        body = next(iter_elements(root, "div"))
        self.assertEqual([child.tag for child in body.children], ["img", "p", "br", "span"])
        self.assertIsNone(next(iter_elements(root, "p")).children[0].parent.tag if next(iter_elements(root, "p")).children else None)

    def test_self_closing_tags_are_supported(self):
        root = parse_html("<div><img src='a.png' /><p>x</p></div>")
        div = next(iter_elements(root, "div"))
        self.assertEqual([child.tag for child in div.children], ["img", "p"])

    def test_unclosed_list_items_close_implicitly(self):
        root = parse_html("<ul><li>one<li>two</ul>")
        items = list(iter_elements(root, "li"))
        self.assertEqual(len(items), 2)
        self.assertIsNone(items[0].children[0].parent if items[0].children else None)
        self.assertEqual([text_content(item) for item in items], ["one", "two"])

    def test_unclosed_paragraph_closes_before_block(self):
        root = parse_html("<div><p>one<p>two</div>")
        paragraphs = list(iter_elements(root, "p"))
        self.assertEqual([text_content(p) for p in paragraphs], ["one", "two"])
        self.assertEqual(len(paragraphs[0].children), 0)

    def test_table_cells_close_implicitly(self):
        root = parse_html("<table><tr><td>a<td>b<tr><td>c</table>")
        self.assertEqual(len(list(iter_elements(root, "tr"))), 2)
        self.assertEqual(len(list(iter_elements(root, "td"))), 3)

    def test_unclosed_tags_tolerated_and_mismatched_end_tags_ignored(self):
        root = parse_html("<div><span>text</div></b></span>")
        div = next(iter_elements(root, "div"))
        self.assertEqual(div.children[0].tag, "span")
        self.assertEqual(text_content(span := div.children[0]), "text")

    def test_nested_text_preserves_document_order(self):
        root = parse_html("<body><p>Hello <b>big</b> world</p></body>")
        self.assertEqual(text_content(next(iter_elements(root, "p"))), "Hello big world")

    def test_script_style_template_text_is_ignored(self):
        root = parse_html("<div><script>bad()</script><style>.x{}</style><template>T</template>ok</div>")
        self.assertEqual(text_content(next(iter_elements(root, "div"))), "ok")

    def test_entities_are_decoded(self):
        root = parse_html("<p>&amp; &lt;tag&gt; &#39;x&#39;</p>")
        self.assertEqual(text_content(next(iter_elements(root, "p"))), "& <tag> 'x'")

    def test_text_content_include_alt(self):
        root = parse_html("<button><img src='x.png' alt='Save'></button>")
        button = next(iter_elements(root, "button"))
        self.assertEqual(text_content(button, include_alt=True), "Save")
        self.assertEqual(text_content(button, include_alt=False), "")

    def test_text_content_skip_hidden(self):
        root = parse_html("<button><span hidden>H</span><span aria-hidden='true'>A</span>OK</button>")
        button = next(iter_elements(root, "button"))
        self.assertEqual(text_content(button, skip_hidden=True), "OK")

    def test_is_hidden_checks_self_and_ancestors(self):
        root = parse_html("<div hidden><p><span id='a'>x</span></p></div><div aria-hidden='true'><b id='b'>y</b></div><i id='c'>z</i>")
        by_id = {node.get("id"): node for node in walk(root) if node.get("id")}
        self.assertTrue(is_hidden(by_id["a"]))
        self.assertTrue(is_hidden(by_id["b"]))
        self.assertFalse(is_hidden(by_id["c"]))

    def test_lines_and_columns_are_one_based(self):
        root = parse_html("<html>\n  <body>\n    <img src='x'>\n  </body>\n</html>")
        img = next(iter_elements(root, "img"))
        self.assertEqual((img.line, img.column), (3, 5))

    def test_classes_helper(self):
        root = parse_html("<div class='a  b'>x</div>")
        self.assertEqual(next(iter_elements(root, "div")).classes(), {"a", "b"})

    def test_iter_elements_with_tag_filter_is_case_insensitive(self):
        root = parse_html("<DIV><IMG src='x'></DIV>")
        self.assertEqual(len(list(iter_elements(root, "img"))), 1)
        self.assertEqual(len(list(iter_elements(root, "IMG"))), 1)

    def test_parent_links_point_to_containing_element(self):
        root = parse_html("<main><section><a href='/'>x</a></section></main>")
        link = next(iter_elements(root, "a"))
        self.assertEqual(link.parent.tag, "section")
        self.assertEqual(link.parent.parent.tag, "main")


if __name__ == "__main__":
    unittest.main()
