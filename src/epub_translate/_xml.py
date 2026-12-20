"""Helpers de XML/namespaces compartilhados pelos módulos do projeto."""

from __future__ import annotations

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
