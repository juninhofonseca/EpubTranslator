"""Leitura de arquivos EPUB em um modelo em memória.

O modelo preserva os bytes originais de todos os arquivos do zip, para que a
escrita possa reproduzir um EPUB equivalente sem alterar nada além do que foi
explicitamente traduzido.
"""

from __future__ import annotations

import posixpath
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from lxml import etree

from ._xml import CONTAINER_NS, XHTML_MEDIA_TYPES, find_local, findall_local

_CONTAINER_PATH = "META-INF/container.xml"


@dataclass
class ManifestItem:
    """Item do ``<manifest>`` do OPF."""

    id: str
    href: str
    media_type: str
    properties: list[str] = field(default_factory=list)


@dataclass
class Book:
    """Modelo em memória de um EPUB aberto."""

    files: dict[str, bytes]  # nome exato do arquivo -> bytes originais
    opf_path: str  # caminho do OPF dentro do zip (ex.: "OEBPS/content.opf")
    opf: etree._Element  # OPF parseado
    version: str  # "2" ou "3"
    manifest: dict[str, ManifestItem]  # id -> item
    spine: list[str]  # idrefs na ordem da <spine>
    title: str
    language: str | None

    @property
    def opf_dir(self) -> str:
        """Diretório (dentro do zip) onde o OPF está localizado."""
        return posixpath.dirname(self.opf_path)

    @property
    def nav_path(self) -> str | None:
        """Caminho resolvido do documento de navegação EPUB3 (nav.xhtml)."""
        for item in self.manifest.values():
            if "nav" in item.properties:
                return self.resolve(item.href)
        return None

    @property
    def ncx_path(self) -> str | None:
        """Caminho resolvido do NCX (EPUB2), se houver."""
        # O NCX é indicado pelo atributo toc em <spine>, ou pelo media type.
        for item in self.manifest.values():
            if item.media_type == "application/x-dtbncx+xml":
                return self.resolve(item.href)
        return None

    def resolve(self, href: str) -> str:
        """Resolve um href do manifesto (relativo ao OPF) para um caminho no zip."""
        return resolve_href(self.opf_dir, href)

    def find_file(self, path: str) -> str | None:
        """Encontra o nome exato de um arquivo no zip, ignorando diferenças de caixa."""
        return find_file_casefold(self.files, path)

    def spine_paths(self) -> list[str]:
        """Caminhos (resolvidos) dos itens de conteúdo na ordem da spine."""
        result: list[str] = []
        for idref in self.spine:
            item = self.manifest.get(idref)
            if item is not None and item.media_type in XHTML_MEDIA_TYPES:
                result.append(self.resolve(item.href))
        return result


def resolve_href(base_dir: str, href: str) -> str:
    """Resolve um href (possivelmente URL-encoded e/ou com fragmento) contra ``base_dir``."""
    href = href.split("#", 1)[0]
    href = unquote(href)
    if base_dir:
        href = posixpath.join(base_dir, href)
    return posixpath.normpath(href)


def find_file_casefold(files: dict[str, bytes], path: str) -> str | None:
    """Retorna a chave exata de ``files`` que corresponde a ``path`` (caixa-insensível)."""
    if path in files:
        return path
    lowered = path.lower()
    for name in files:
        if name.lower() == lowered:
            return name
    return None


def read_epub(path: str | Path) -> Book:
    """Abre um arquivo EPUB e retorna o modelo ``Book``."""
    path = Path(path)
    with zipfile.ZipFile(path) as zf:
        files = {name: zf.read(name) for name in zf.namelist() if not name.endswith("/")}

    opf_path = _find_opf_path(files)
    opf_bytes = files[opf_path]
    try:
        opf = etree.fromstring(opf_bytes)
    except etree.XMLSyntaxError as exc:
        raise ValueError(f"OPF inválido ({opf_path}): {exc}") from exc

    version = opf.get("version", "2.0").split(".")[0]
    manifest = _parse_manifest(opf)
    spine = _parse_spine(opf)
    title = _parse_title(opf)
    language = _parse_language(opf)

    return Book(
        files=files,
        opf_path=opf_path,
        opf=opf,
        version=version,
        manifest=manifest,
        spine=spine,
        title=title,
        language=language,
    )


def _find_opf_path(files: dict[str, bytes]) -> str:
    """Localiza o caminho do OPF a partir do container.xml."""
    container_name = find_file_casefold(files, _CONTAINER_PATH)
    if container_name is None:
        raise ValueError("EPUB inválido: META-INF/container.xml não encontrado.")

    try:
        container = etree.fromstring(files[container_name])
    except etree.XMLSyntaxError as exc:
        raise ValueError(f"container.xml inválido: {exc}") from exc

    rootfile = container.find(f".//{{{CONTAINER_NS}}}rootfile")
    if rootfile is None:
        # Tenta por nome local, para tolerar namespaces divergentes.
        rootfiles = findall_local(container, "rootfile")
        if not rootfiles:
            raise ValueError("EPUB inválido: container.xml sem <rootfile>.")
        rootfile = rootfiles[0]

    href = rootfile.get("full-path")
    if not href:
        raise ValueError("EPUB inválido: <rootfile> sem full-path.")

    opf_path = resolve_href("", href)
    exact = find_file_casefold(files, opf_path)
    if exact is None:
        raise ValueError(f"EPUB inválido: OPF '{opf_path}' não encontrado no arquivo.")
    return exact


def _parse_manifest(opf: etree._Element) -> dict[str, ManifestItem]:
    manifest: dict[str, ManifestItem] = {}
    manifest_el = find_local(opf, "manifest")
    if manifest_el is None:
        return manifest
    for item_el in findall_local(manifest_el, "item"):
        item_id = item_el.get("id")
        href = item_el.get("href")
        media_type = item_el.get("media-type", "")
        properties = (item_el.get("properties") or "").split()
        if item_id and href:
            manifest[item_id] = ManifestItem(
                id=item_id, href=href, media_type=media_type, properties=properties
            )
    return manifest


def _parse_spine(opf: etree._Element) -> list[str]:
    spine_el = find_local(opf, "spine")
    if spine_el is None:
        return []
    return [
        itemref.get("idref")
        for itemref in findall_local(spine_el, "itemref")
        if itemref.get("idref")
    ]


def _parse_title(opf: etree._Element) -> str:
    title_el = find_local(opf, "title")
    if title_el is None:
        return ""
    return (title_el.text or "").strip()


def _parse_language(opf: etree._Element) -> str | None:
    lang_el = find_local(opf, "language")
    if lang_el is None or not (lang_el.text or "").strip():
        return None
    return lang_el.text.strip()
