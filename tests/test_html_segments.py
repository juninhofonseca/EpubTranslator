"""Fase 2: extração e reinserção de HTML preservando tags e atributos."""

from __future__ import annotations

from lxml import etree

from epub_translate.html_segments import (
    apply_translation,
    extract_segments,
    reinsert,
    restore_markers,
    validate_markers,
)

XHTML = "http://www.w3.org/1999/xhtml"


def parse_body(body_html: str) -> etree._Element:
    return etree.fromstring(f'<html xmlns="{XHTML}"><body>{body_html}</body></html>')


def serialize_body(root: etree._Element) -> str:
    """Serializa o documento e retorna só o HTML interno do <body>."""
    html = etree.tostring(root, encoding="unicode")
    start = html.index("<body")
    start = html.index(">", start) + 1
    end = html.index("</body>")
    return html[start:end]


def test_extract_single_segment():
    segs = extract_segments(parse_body("<p>Hello world</p>"))
    assert len(segs) == 1
    assert segs[0].source == "Hello world"
    assert segs[0].markers == []


def test_inline_tags_preserved_roundtrip():
    body = '<p>Hello <em>world</em> and <a href="http://x.com">link</a></p>'
    root = parse_body(body)
    segs = extract_segments(root)
    assert len(segs) == 1
    seg = segs[0]
    assert "[[0]]world[[/0]]" in seg.source
    assert "[[1]]link[[/1]]" in seg.source

    reinsert(seg.element, seg.source, seg)
    out = serialize_body(root)
    assert "<em>world</em>" in out
    assert 'href="http://x.com"' in out


def test_nested_inline_tags():
    body = "<p>A <em><strong>bold</strong></em> B</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    reinsert(seg.element, seg.source, seg)
    assert serialize_body(root) == "<p>A <em><strong>bold</strong></em> B</p>"


def test_trailing_text_after_inline():
    body = "<p>Hello <em>world</em> end</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    reinsert(seg.element, seg.source, seg)
    assert serialize_body(root) == "<p>Hello <em>world</em> end</p>"


def test_void_element_br_preserved():
    body = "<p>line one<br/>line two</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    assert "[[0]]" in seg.source
    reinsert(seg.element, seg.source, seg)
    out = serialize_body(root)
    assert "<br" in out and "line one" in out and "line two" in out


def test_attributes_preserved():
    body = '<p><span class="highlight" id="x">text</span></p>'
    root = parse_body(body)
    seg = extract_segments(root)[0]
    reinsert(seg.element, seg.source, seg)
    out = serialize_body(root)
    assert 'class="highlight"' in out
    assert 'id="x"' in out


def test_code_protected_inline():
    body = "<p>Use <code>print()</code> now</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    # <code> vira marcador protegido, conteúdo não aparece como texto traduzível
    assert "print()" not in seg.source
    assert "[[0]]" in seg.source
    reinsert(seg.element, seg.source, seg)
    out = serialize_body(root)
    assert "<code>print()</code>" in out


def test_pre_block_is_not_a_segment():
    root = parse_body("<p>text</p><pre>keep = True</pre>")
    segs = extract_segments(root)
    assert len(segs) == 1
    assert segs[0].source == "text"


def test_translate_no_skipped():
    root = parse_body('<p>a</p><p translate="no">b</p>')
    segs = extract_segments(root)
    assert [s.source for s in segs] == ["a"]


def test_list_items_extracted():
    root = parse_body("<ul><li>first</li><li>second</li></ul>")
    segs = extract_segments(root)
    assert [s.source for s in segs] == ["first", "second"]


def test_figure_without_caption_is_not_a_segment():
    root = parse_body('<figure><img src="x.png" alt="fig"/></figure>')
    segs = extract_segments(root)
    assert segs == []


def test_reinsert_translated_text_with_markers():
    body = "<p>I <em>love</em> it</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    translated = "Eu [[0]]amo[[/0]] isso"
    assert validate_markers(translated, seg.markers, seg.closers)
    reinsert(seg.element, translated, seg)
    assert serialize_body(root) == "<p>Eu <em>amo</em> isso</p>"


def test_validate_markers_missing_close_fails():
    seg = extract_segments(parse_body("<p>a <em>b</em></p>"))[0]
    assert not validate_markers("a [[0]]b", seg.markers, seg.closers)
    assert validate_markers("a [[0]]b[[/0]]", seg.markers, seg.closers)


def test_restore_markers_escapes_special_chars():
    seg = extract_segments(parse_body("<p>a <em>b</em> c</p>"))[0]
    restored = restore_markers("Tom & Jerry [[0]]x[[/0]]", seg.markers, seg.closers)
    assert "Tom &amp; Jerry" in restored
    assert "<em" in restored


def test_reinsert_escapes_ampersand():
    body = "<p>Tom &amp; Jerry</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    reinsert(seg.element, "Tom & Jerry", seg)  # modelo devolve '&' cru
    out = serialize_body(root)
    assert "Tom &amp; Jerry" in out


def test_apply_translation_bilingual():
    body = "<p>I <em>love</em> it</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    seg.translation = "Eu [[0]]amo[[/0]] isso"
    apply_translation(seg, bilingual=True)
    out = serialize_body(root)
    assert "I <em>love</em> it" in out  # original preservado
    assert "Eu <em>amo</em> isso" in out  # tradução adicionada
    assert "<br" in out


def test_apply_translation_keeps_original_on_failure():
    body = "<p>original text</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    seg.translation = None
    apply_translation(seg)
    assert serialize_body(root) == "<p>original text</p>"


def test_parse_xhtml_resolves_named_entities():
    from epub_translate._xml import parse_xhtml, resolve_html_entities

    assert resolve_html_entities("a &nbsp; b &mdash; c") == "a \u00a0 b \u2014 c"
    # entidades XML pré-definidas ficam intactas
    assert resolve_html_entities("&amp; &lt;") == "&amp; &lt;"
    # entidade desconhecida fica intacta
    assert resolve_html_entities("&unknown;") == "&unknown;"

    root = parse_xhtml(
        f'<html xmlns="{XHTML}"><body><p>Hello&nbsp;world</p></body></html>'.encode()
    )
    p = root.find(f".//{{{XHTML}}}p")
    assert p.text == "Hello\u00a0world"


def test_split_markers():
    from epub_translate.html_segments import is_marker, split_markers

    assert split_markers("I [[0]]love[[/0]] it") == ["I ", "[[0]]", "love", "[[/0]]", " it"]
    assert is_marker("[[0]]") is True
    assert is_marker("[[/0]]") is True
    assert is_marker("love") is False


def test_inline_svg_is_protected():
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><image width="10" href="x.png"/></svg>'
    body = f"<p>Text {svg} end</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    # o svg vira um único marcador protegido (não é texto traduzível)
    assert seg.source == "Text [[0]] end"
    reinsert(seg.element, seg.source, seg)
    out = serialize_body(root)
    assert "<svg" in out
    assert "<image" in out


def test_empty_unknown_element_treated_as_void():
    body = "<p>A <x-custom/> B</p>"
    root = parse_body(body)
    seg = extract_segments(root)[0]
    assert seg.source == "A [[0]] B"
    reinsert(seg.element, seg.source, seg)
    assert "<x-custom" in serialize_body(root)
