"""Constrói EPUBs de exemplo pequenos e válidos, para testes e exemplos.

Não faz nenhuma chamada externa: os EPUBs são gerados em memória.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

CONTAINER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""


def _chapter(part: int, title: str, body: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head>
  <title>{title}</title>
  <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
  <h1 id="ch{part}">{title}</h1>
  {body}
</body>
</html>
"""


CHAPTER1_BODY = """<p>Alice was beginning to get very tired of sitting by her sister on the bank.</p>
<p>She thought, "What is the use of a book <em>without</em> pictures?"</p>
<ul>
  <li>First item</li>
  <li>Second item</li>
</ul>
<img src="image.png" alt="Alice and the White Rabbit"/>
<pre>do_not_translate_this = True</pre>"""

CHAPTER2_BODY = """<p>There was nothing so very remarkable in that; nor did Alice think it so very much out of the way.</p>
<p>So she was considering, <strong>as well as she could</strong>, whether to make a daisy-chain.</p>
<p>And here is a non-breaking&nbsp;space.</p>"""


def build_epub3(
    path: str | Path,
    *,
    language: str = "en",
    title: str = "Sample Book",
    translate_chapters: bool = True,
) -> Path:
    """Gera um EPUB 3 com nav.xhtml e dois capítulos."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    opf = _build_opf3(title=title, language=language)
    nav = _build_nav(title=title)
    style = b"body { font-family: serif; }\n"
    image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32  # PNG mágico + padding

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", CONTAINER_XML)
        zf.writestr("OEBPS/content.opf", opf)
        zf.writestr("OEBPS/nav.xhtml", nav)
        zf.writestr("OEBPS/chapter1.xhtml", _chapter(1, "Down the Rabbit-Hole", CHAPTER1_BODY))
        zf.writestr("OEBPS/chapter2.xhtml", _chapter(2, "The Pool of Tears", CHAPTER2_BODY))
        zf.writestr("OEBPS/style.css", style)
        zf.writestr("OEBPS/image.png", image)
    return path


def _build_opf3(*, title: str, language: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">urn:uuid:00000000-0000-0000-0000-000000000001</dc:identifier>
    <dc:title>{title}</dc:title>
    <dc:language>{language}</dc:language>
    <meta property="dcterms:modified">2024-01-01T00:00:00Z</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="ch1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch2" href="chapter2.xhtml" media-type="application/xhtml+xml"/>
    <item id="css" href="style.css" media-type="text/css"/>
    <item id="img" href="image.png" media-type="image/png"/>
  </manifest>
  <spine>
    <itemref idref="nav"/>
    <itemref idref="ch1"/>
    <itemref idref="ch2"/>
  </spine>
</package>
"""


def _build_nav(*, title: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>{title}</title></head>
<body>
  <nav epub:type="toc">
    <h1>Contents</h1>
    <ol>
      <li><a href="chapter1.xhtml">Down the Rabbit-Hole</a></li>
      <li><a href="chapter2.xhtml">The Pool of Tears</a></li>
    </ol>
  </nav>
</body>
</html>
"""


def build_epub2(path: str | Path) -> Path:
    """Gera um EPUB 2 com toc.ncx (sem nav.xhtml)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    opf = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="bookid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    <dc:identifier id="bookid">urn:uuid:00000000-0000-0000-0000-000000000002</dc:identifier>
    <dc:title>Sample Book 2</dc:title>
    <dc:language>en</dc:language>
  </metadata>
  <manifest>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
    <item id="ch1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch2" href="chapter2.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine toc="ncx">
    <itemref idref="ch1"/>
    <itemref idref="ch2"/>
  </spine>
</package>
"""
    ncx = """<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head><meta name="dtb:uid" content="urn:uuid:00000000-0000-0000-0000-000000000002"/></head>
  <docTitle><text>Sample Book 2</text></docTitle>
  <navMap>
    <navPoint id="np1" playOrder="1"><navLabel><text>Down the Rabbit-Hole</text></navLabel><content src="chapter1.xhtml"/></navPoint>
    <navPoint id="np2" playOrder="2"><navLabel><text>The Pool of Tears</text></navLabel><content src="chapter2.xhtml"/></navPoint>
  </navMap>
</ncx>
"""

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", CONTAINER_XML)
        zf.writestr("OEBPS/content.opf", opf)
        zf.writestr("OEBPS/toc.ncx", ncx)
        zf.writestr("OEBPS/chapter1.xhtml", _chapter(1, "Down the Rabbit-Hole", CHAPTER1_BODY))
        zf.writestr("OEBPS/chapter2.xhtml", _chapter(2, "The Pool of Tears", CHAPTER2_BODY))
    return path
