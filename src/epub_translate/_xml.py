"""Helpers de XML/namespaces compartilhados pelos módulos do projeto."""

from __future__ import annotations

import re
from html.entities import html5

from lxml import etree

# Namespaces comuns em EPUB.
OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
XHTML_NS = "http://www.w3.org/1999/xhtml"
CONTAINER_NS = "urn:oasis:names:tc:opendocument:xmlns:container"
NCX_NS = "http://www.daisy.org/z3986/2005/ncx/"

# Media types que consideramos conteúdo traduzível.
XHTML_MEDIA_TYPES = {
    "application/xhtml+xml",
    "application/x-dtbook+xml",
    "text/html",
}


def localname(tag: str) -> str:
    """Retorna o nome local (sem namespace) de uma tag no formato lxml.

    ``tag`` pode ser uma string como ``{http://...}p`` ou apenas ``p``.
    """
    if isinstance(tag, str):
        return tag.rsplit("}", 1)[-1]
    return etree.QName(tag).localname


def findall_local(root: etree._Element, name: str) -> list[etree._Element]:
    """Busca descendentes por nome local (ignorando namespace)."""
    return root.xpath(f".//*[local-name()='{name}']")


def find_local(root: etree._Element, name: str) -> etree._Element | None:
    """Retorna o primeiro descendente por nome local, ou ``None``."""
    result = findall_local(root, name)
    return result[0] if result else None


_XML_PREDEFINED = frozenset({"amp", "lt", "gt", "quot", "apos"})
_NAMED_ENTITY_RE = re.compile(r"&([a-zA-Z][a-zA-Z0-9]+);")
_ENCODING_RE = re.compile(r'encoding\s*=\s*["\']([^"\']+)["\']')


def resolve_html_entities(text: str) -> str:
    """Substitui entidades HTML nomeadas (ex.: ``&nbsp;``) por seus caracteres.

    Entidades XML pré-definidas (``&amp;``, ``&lt;``, ...) e entidades desconhecidas
    são mantidas intactas.
    """

    def _repl(match: re.Match) -> str:
        name = match.group(1)
        if name in _XML_PREDEFINED:
            return match.group(0)
        return html5.get(name + ";", html5.get(name, match.group(0)))

    return _NAMED_ENTITY_RE.sub(_repl, text)


def _detect_encoding(data: bytes) -> str:
    head = data[:256].decode("ascii", errors="ignore")
    match = _ENCODING_RE.search(head)
    return match.group(1) if match else "utf-8"


def parse_xhtml(data: bytes) -> etree._Element:
    """Parseia XHTML resolvendo entidades HTML nomeadas.

    Muitos EPUBs reais usam entidades como ``&nbsp;`` sem declará-las via DTD,
    o que o parser XML estrito do lxml rejeita. Aqui resolvemos essas entidades
    antes de parsear.
    """
    encoding = _detect_encoding(data)
    try:
        text = data.decode(encoding)
    except (LookupError, UnicodeDecodeError):
        text = data.decode("utf-8", errors="replace")
    text = resolve_html_entities(text)
    return etree.fromstring(text.encode("utf-8"))
