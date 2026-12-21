"""Extração e reinserção de texto traduzível em XHTML.

A estratégia:

* Segmentos são "blocos-folha": elementos de bloco sem elementos de bloco
  filhos (ex.: ``<p>``, ``<h1>``, ``<li>``, ``<td>``).
* Tags inline (``<em>``, ``<strong>``, ``<a>``, ``<span>``, ...) são
  substituídas por marcadores numerados ``[[0]]`` / ``[[/0]]`` antes de ir à API
  e restauradas depois.
* ``<code>`` e ``<pre>`` são protegidos: o elemento inteiro vira um marcador
  literal e nunca é traduzido.
* ``<script>``, ``<style>``, ``<math>``, ``<svg>`` e elementos com
  ``translate="no"`` são ignorados por completo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.sax.saxutils import escape as xml_escape

from lxml import etree

from ._xml import localname

# Marcador de tag inline: [[0]] abre, [[/0]] fecha.
_OPEN = "[["
_CLOSE = "]]"
_MARKER_RE = re.compile(r"\[\[/?(?:[0-9]+)\]\]")
_MARKER_SPLIT_RE = re.compile(r"(\[\[/?(?:[0-9]+)\]\])")

BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "body",
    "caption",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "figure",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "li",
    "main",
    "nav",
    "ol",
    "p",
    "section",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "ul",
}

INLINE_TAGS = {
    "a",
    "abbr",
    "b",
    "bdi",
    "bdo",
    "cite",
    "dfn",
    "em",
    "i",
    "kbd",
    "mark",
    "q",
    "rp",
    "rt",
    "ruby",
    "s",
    "samp",
    "small",
    "span",
    "strong",
    "sub",
    "sup",
    "time",
    "u",
    "var",
}

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

PROTECT_TAGS = {"code", "pre"}
SKIP_TAGS = {"script", "style", "math", "svg", "head"}


@dataclass
class Segment:
    """Um bloco de texto traduzível, com a referência ao elemento para reinserção.

    Os campos ``chapter``, ``translation``, ``from_cache`` e ``failed`` são estado
    de runtime preenchido pelo orquestrador de tradução (``translator.py``).
    """

    id: str = ""
    source: str = ""  # texto com marcadores (o que vai para a API)
    markers: list[str] = field(default_factory=list)  # marcador n -> tag de abertura/protegido
    closers: list[str | None] = field(default_factory=list)  # marcador n -> tag de fechamento
    element: etree._Element | None = None  # elemento de bloco a atualizar
    chapter: str = ""  # capítulo (para o relatório)
    translation: str | None = None  # resultado traduzido (com marcadores)
    from_cache: bool = False
    failed: bool = False

    def __repr__(self) -> str:  # pragma: no cover - legibilidade
        return f"Segment(id={self.id!r}, source={self.source!r})"


def _open_marker(n: int) -> str:
    return f"{_OPEN}{n}{_CLOSE}"


def _close_marker(n: int) -> str:
    return f"{_OPEN}/{n}{_CLOSE}"


def _is_skip(el: etree._Element) -> bool:
    if localname(el.tag) in SKIP_TAGS:
        return True
    return (el.get("translate") or "").strip().lower() == "no"


def _has_block_child(el: etree._Element) -> bool:
    return any(localname(c.tag) in BLOCK_TAGS and not _is_skip(c) for c in el.iterchildren())


def _has_visible(text: str) -> bool:
    return bool(_MARKER_RE.sub("", text).strip())


def split_markers(text: str) -> list[str]:
    """Divide ``text`` em tokens alternando texto e marcadores (``[[0]]``/``[[/0]]``).

    Útil para provedores que não seguem a instrução de preservar marcadores
    (ex.: Google Translate): traduz-se apenas os trechos de texto e os marcadores
    são mantidos intactos.
    """
    return [t for t in _MARKER_SPLIT_RE.split(text) if t != ""]


def is_marker(token: str) -> bool:
    """Indica se ``token`` é um marcador inline (ex.: ``[[0]]``)."""
    return _MARKER_SPLIT_RE.fullmatch(token) is not None


def _serialize_open(el: etree._Element) -> str:
    """Tag de abertura com namespaces/atributos preservados."""
    full = etree.tostring(el, encoding="unicode", with_tail=False)
    return full.split(">", 1)[0] + ">"


def _serialize_close(el: etree._Element) -> str:
    return f"</{localname(el.tag)}>"


def _serialize_node(el: etree._Element) -> str:
    """Elemento completo (para blocos protegidos como <code>/<pre>)."""
    return etree.tostring(el, encoding="unicode", with_tail=False)


def extract_marked(element: etree._Element) -> tuple[str, list[str], list[str | None]]:
    """Extrai o texto de ``element`` substituindo tags inline por marcadores.

    Retorna ``(texto, markers, closers)``, onde ``markers[n]`` é a tag de abertura
    (ou o elemento protegido completo) do marcador ``n`` e ``closers[n]`` é a tag de
    fechamento correspondente (``None`` para void/protegido).
    """
    markers: list[str] = []
    closers: list[str | None] = []
    buf: list[str] = []

    def emit(text: str | None) -> None:
        if text:
            buf.append(text)

    def walk(node: etree._Element) -> None:
        emit(node.text)
        for child in node.iterchildren():
            name = localname(child.tag)
            if name in PROTECT_TAGS or name in SKIP_TAGS:
                # Blocos protegidos (code/pre) e não traduzíveis (svg/math/script/style):
                # o elemento inteiro vira um marcador literal, sem recursão.
                n = len(markers)
                markers.append(_serialize_node(child))
                closers.append(None)
                buf.append(_open_marker(n))
            elif name in VOID_TAGS:
                n = len(markers)
                markers.append(_serialize_open(child))
                closers.append(None)
                buf.append(_open_marker(n))
            else:
                # Inline (ou elemento desconhecido).
                is_empty = len(child) == 0 and not (child.text or "").strip()
                n = len(markers)
                markers.append(_serialize_open(child))
                closers.append(None if is_empty else _serialize_close(child))
                buf.append(_open_marker(n))
                if not is_empty:
                    walk(child)
                    buf.append(_close_marker(n))
            emit(child.tail)

    walk(element)
    return "".join(buf), markers, closers


def extract_segments(root: etree._Element, id_prefix: str = "") -> list[Segment]:
    """Retorna os segmentos traduzíveis de um documento XHTML, em ordem."""
    if _is_skip(root):
        return []

    segments: list[Segment] = []

    def walk(el: etree._Element) -> None:
        for child in el.iterchildren():
            if _is_skip(child):
                continue
            if localname(child.tag) in PROTECT_TAGS:
                continue  # <code>/<pre> em nível de bloco: não traduzir
            if localname(child.tag) in BLOCK_TAGS:
                if _has_block_child(child):
                    walk(child)
                else:
                    source, markers, closers = extract_marked(child)
                    if _has_visible(source):
                        segments.append(
                            Segment(
                                source=source,
                                markers=markers,
                                closers=closers,
                                element=child,
                            )
                        )
            # inline solto fora de bloco: ignora (raro em EPUB válido)

    walk(root)

    for i, seg in enumerate(segments):
        seg.id = f"{id_prefix}#{i}" if id_prefix else str(i)
    return segments


def validate_markers(text: str, markers: list[str], closers: list[str | None]) -> bool:
    """Verifica se todos os marcadores esperados voltaram, sem duplicatas."""
    seen: set[str] = set()
    for m in _MARKER_RE.finditer(text):
        token = m.group()
        if token in seen:
            return False
        seen.add(token)
    for i in range(len(markers)):
        if _open_marker(i) not in seen:
            return False
        if closers[i] is not None and _close_marker(i) not in seen:
            return False
    return True


def restore_markers(text: str, markers: list[str], closers: list[str | None]) -> str:
    """Substitui marcadores pelos tags originais, escapando o texto ao redor."""
    parts: list[str] = []
    last = 0
    for m in _MARKER_RE.finditer(text):
        parts.append(xml_escape(text[last : m.start()]))
        token = m.group()
        body = token[len(_OPEN) : -len(_CLOSE)]
        if body.startswith("/"):
            idx = int(body[1:])
            parts.append(closers[idx] or "")
        else:
            idx = int(body)
            parts.append(markers[idx])
        last = m.end()
    parts.append(xml_escape(text[last:]))
    return "".join(parts)


def reinsert(element: etree._Element, translated_text: str, segment: Segment) -> None:
    """Atualiza o conteúdo de ``element`` com o texto traduzido, restaurando tags."""
    html = restore_markers(translated_text, segment.markers, segment.closers)
    fragment = etree.fromstring(f"<div>{html}</div>")
    element.text = fragment.text
    element[:] = list(fragment)


def apply_translation(segment: Segment, *, bilingual: bool = False) -> None:
    """Reinsere a tradução do segmento no elemento.

    Se ``segment.translation`` for ``None`` (falha), mantém o texto original.
    Em modo bilíngue, o original é seguido da tradução na mesma linha/parágrafo.
    """
    if segment.translation is None or segment.element is None:
        return

    translated = restore_markers(segment.translation, segment.markers, segment.closers)
    if bilingual:
        original = restore_markers(segment.source, segment.markers, segment.closers)
        html = f"{original}<br/>{translated}"
    else:
        html = translated

    fragment = etree.fromstring(f"<div>{html}</div>")
    segment.element.text = fragment.text
    segment.element[:] = list(fragment)


def serialize_xhtml(root: etree._Element) -> bytes:
    """Serializa uma árvore XHTML para bytes, com declaração XML UTF-8."""
    return etree.tostring(root, encoding="utf-8", xml_declaration=True, method="xml")
